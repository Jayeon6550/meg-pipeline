# 14-freesurfer_qc.py
# Quality control of the FreeSurfer reconstructions made by stage 13, before
# stage 15 (MEG-MRI coregistration) may use them.
#
# Nothing is accepted by an algorithm. Per subject the stage
#   1. checks recon-all completion (same evidence as stage 13) and the scalp
#      surface surf/lh.seghead (FreeSurfer mkheadsurf, made by stage 13);
#   2. builds MNE's scalp tessellations bem/<subject>-head-{dense,medium,sparse}.fif
#      from lh.seghead with MNE's surface tools (the steps of
#      mne.bem.make_scalp_surfaces after mkheadsurf, without its FREESURFER_HOME
#      check, so FreeSurfer is not needed on Windows); the coregistration GUI
#      and mne.dig_mri_distances read these files;
#   3. computes QC metrics from the FreeSurfer outputs:
#        surface holes before topology fixing (aseg.stats; Euler = 2 - 2*holes),
#        Talairach QA (talairach_avi_QA.log; FreeSurfer's own z-score against
#        buckner40, mean 0.9781, SD 0.0044, recon-all fails below z = -9),
#        volumes (eTIV, BrainSeg, cortex, cerebral WM, subcortical GM),
#        mean cortical thickness and white surface area (?h.aparc.stats),
#        gray/white contrast (?h.w-g.pct.stats, vertex-weighted mean),
#        white-matter SNR (norm.mgz inside the eroded aseg WM),
#        scalp field-of-view clipping (fraction of lh.seghead vertices on each
#        face of the conformed volume; recon-all -cw256 crops to 256 mm and
#        a clipped nose or vertex biases the head-shape fit in stage 15),
#        minimum scalp-to-pial distance and scalp mesh topology;
#   4. flags *candidates* for a closer look: robust z-scores (median/MAD)
#      within this cohort only (children: adult norms do not apply), plus the
#      absolute rules above (Talairach z, FOV clipping, scalp distance and
#      topology). Flags never decide anything;
#   5. draws the evidence: white/pial/scalp contours on T1 in coronal, axial and
#      sagittal mosaics, full-FOV head coverage, brain mask, aseg overlay and a
#      3-D scalp/pial rendering;
#   6. (GUI, default) walks the reviewer through the checks in order, each
#      with its figures and written instructions: head coverage and brain
#      mask, surfaces on the T1, segmentation and 3-D surfaces, metrics and
#      flags, then a visual check in freeview (opened automatically, WSL on
#      Windows; "All good" / "Not good" + comment, recorded as visual_check),
#      then the verdict:
#         pass | pass_with_note | fail_needs_edit | use_fsaverage
#      and a note (required for everything but pass). A failed visual check
#      forces fail_needs_edit. The time each step was confirmed is recorded.
#
# The verdict is valid only for the files it was given on: recon-all.done,
# T1.mgz, lh.seghead and the dense head surface. If any of them changes the
# verdict becomes stale and the subject is reviewed again. A verdict can also
# be given in the YAML (freesurfer_qc.override), which counts as a human
# decision. Stage 15 coregisters a subject with an individual MRI only when its
# verdict is pass or pass_with_note; use_fsaverage sends it to the template.
#
# Outputs (derivatives/14-freesurfer_qc):
#   sub-X/sub-X_desc-reconqc.json        metrics, flags, verdict, provenance
#   sub-X/figures/sub-X_desc-reconqc_<view>.png
#   freesurfer_qc_summary.csv            one row per subject (merged across runs)
#   freesurfer_qc_metrics.tsv            cohort metrics with robust z-scores
#   config_<timestamp>.yml               config snapshot

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shlex
import subprocess
import time
import sys
import threading
import warnings
from datetime import datetime
from pathlib import Path

import matplotlib

GUI_REQUESTED = "--no-gui" not in sys.argv[1:] and "-h" not in sys.argv[1:] and "--help" not in sys.argv[1:]
GUI_AVAILABLE = False
if GUI_REQUESTED:
    try:
        matplotlib.use("QtAgg")
        import matplotlib.backends.backend_qtagg  # noqa: F401  (verifies a Qt binding exists)
        GUI_AVAILABLE = True
    except Exception as exc:  # pragma: no cover - no Qt binding on this machine
        print(f"[gui] Qt backend unavailable ({exc}).")
        matplotlib.use("Agg")
else:
    matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
import mne  # noqa: E402
import nibabel as nib  # noqa: E402
from mne.bem import write_bem_surfaces  # noqa: E402
from mne.surface import decimate_surface  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from scipy import ndimage  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import (  # noqa: E402
    replace_file,
    MRI_QC_DESC,
    MRI_QC_STAGE,
    QC_ACCEPTED,
    QC_VERDICTS,
    completion_status,
    default_subjects_dir,
    head_surface_paths,
    mri_qc_record_path,
    qc_inputs,
    qc_inputs_match,
    scalp_surface_status,
    seghead_path,
)
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (  # noqa: E402
    render_pipeline_report,
)

SCRIPT_NAME = Path(__file__).stem
METRICS_VERSION = 1  # bump when a metric definition changes (forces recompute)

# FreeSurfer's Talairach QA reference (recon-all, buckner40).
TAL_QA_MEAN = 0.9781
TAL_QA_SD = 0.0044

FACES = ("left", "right", "posterior", "anterior", "inferior", "superior")
# Face -> (RAS axis, use the minimum bound?). RAS: +x right, +y anterior, +z superior.
FACE_AXES = {
    "left": (0, True), "right": (0, False), "posterior": (1, True),
    "anterior": (1, False), "inferior": (2, True), "superior": (2, False),
}
# The neck is always cut by the inferior FOV edge; that face is reported, not flagged.
FLAGGED_FACES = ("left", "right", "posterior", "anterior", "superior")

# Metric -> (label, unit, cohort-z direction: "both", "high" or "low", or None for no z).
METRICS = {
    "etiv_cm3": ("Estimated total intracranial volume", "cm3", "both"),
    "brainseg_cm3": ("Brain segmentation volume", "cm3", "both"),
    "brainseg_to_etiv": ("BrainSeg / eTIV", "", "both"),
    "cortex_cm3": ("Cortical grey matter volume", "cm3", "both"),
    "cerebral_wm_cm3": ("Cerebral white matter volume", "cm3", "both"),
    "subcort_gray_cm3": ("Subcortical grey matter volume", "cm3", "both"),
    "lh_thickness_mm": ("Mean cortical thickness, left", "mm", "both"),
    "rh_thickness_mm": ("Mean cortical thickness, right", "mm", "both"),
    "lh_white_area_cm2": ("White surface area, left", "cm2", "both"),
    "rh_white_area_cm2": ("White surface area, right", "cm2", "both"),
    "lh_holes": ("Surface holes before fixing, left", "", "high"),
    "rh_holes": ("Surface holes before fixing, right", "", "high"),
    "surface_holes": ("Surface holes before fixing, total", "", "high"),
    "lh_euler": ("Euler number, left (2 - 2*holes)", "", None),
    "rh_euler": ("Euler number, right (2 - 2*holes)", "", None),
    "talairach_qa": ("Talairach QA (TalAviQA)", "", "low"),
    "talairach_qa_z_fs": ("Talairach QA z vs buckner40 (FreeSurfer)", "", None),
    "lh_wg_contrast": ("Grey/white contrast, left (w-g.pct)", "%", "both"),
    "rh_wg_contrast": ("Grey/white contrast, right (w-g.pct)", "%", "both"),
    "wm_snr": ("White-matter SNR (norm.mgz)", "", "low"),
    "source_fov_mm": ("Largest field of view of the source T1w", "mm", None),
    "used_cw256": ("recon-all ran with -cw256 (crop to 256 mm)", "", None),
    "scalp_vertices": ("Scalp surface vertices (lh.seghead)", "", None),
    "scalp_euler_characteristic": ("Scalp mesh Euler characteristic (2 = sphere-like; handles lower it)", "", None),
    "scalp_boundary_edges": ("Scalp mesh open (boundary) edges", "", None),
    "scalp_brain_min_mm": ("Minimum scalp-to-pial distance", "mm", None),
    "scalp_brain_p1_mm": ("1st percentile scalp-to-pial distance", "mm", None),
    **{f"fov_clip_{face}": (f"Scalp vertices on the {face} FOV face", "fraction", None) for face in FACES},
}

SUMMARY_COLUMNS = (
    "timestamp", "subject", "mri_source", "status", "review_status", "verdict",
    "verdict_note", "visual_check", "visual_check_comment", "reviewed_at", "review_source",
    "n_flags", "flags",
    "used_cw256", "surface_holes", "lh_euler", "rh_euler", "talairach_qa",
    "talairach_qa_z_fs", "etiv_cm3", "lh_thickness_mm", "rh_thickness_mm",
    "lh_wg_contrast", "rh_wg_contrast", "wm_snr", "scalp_brain_min_mm",
    "fov_clip_anterior", "fov_clip_superior", "fov_clip_max_flagged_face",
    "scalp_files", "record_json", "status_message", "error", "mne_version",
)

FIGURES = (
    ("coverage", "Head coverage (full field of view)"),
    ("surfaces_coronal", "Surfaces on T1, coronal"),
    ("surfaces_axial", "Surfaces on T1, axial"),
    ("surfaces_sagittal", "Surfaces on T1, sagittal"),
    ("skullstrip", "Brain mask"),
    ("aseg", "Subcortical segmentation (aseg)"),
    ("scalp_3d", "Scalp and pial surfaces, 3-D"),
)
SURFACE_COLORS = {"white": "#3d9bff", "pial": "#ff4040", "scalp": "#ffd000"}

VIEW_AXES = {  # view -> (slice RAS axis, horizontal RAS axis, vertical RAS axis)
    "coronal": (1, 0, 2),
    "axial": (2, 0, 1),
    "sagittal": (0, 1, 2),
}
AXIS_LETTERS = ("x", "y", "z")


# -------------------------------
# Small helpers
# -------------------------------
def _ts() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _truthy(value, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _as_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _label(value) -> str:
    text = re.sub(r"\s+", "", str(value))
    return text if text.startswith("sub-") else f"sub-{text}"


def _local_path(value: str) -> Path:
    """Translate a WSL /mnt/<drive>/ path for Windows (and back on Linux)."""
    text = str(value).replace("\\", "/")
    wsl = re.fullmatch(r"/mnt/([A-Za-z])/(.+)", text)
    windows = re.fullmatch(r"([A-Za-z]):/(.+)", text)
    if os.name == "nt" and wsl:
        return Path(f"{wsl.group(1).upper()}:/{wsl.group(2)}")
    if os.name != "nt" and windows and Path(f"/mnt/{windows.group(1).lower()}").is_dir():
        return Path(f"/mnt/{windows.group(1).lower()}/{windows.group(2)}")
    return Path(os.path.expandvars(os.path.expanduser(str(value))))


def _wsl_path(path: Path) -> str:
    text = str(path).replace("\\", "/")
    match = re.fullmatch(r"([A-Za-z]):/(.*)", text)
    return f"/mnt/{match.group(1).lower()}/{match.group(2)}" if match else text


def _clean(value):
    """JSON-safe scalars (NaN -> None, numpy -> python)."""
    if isinstance(value, (np.floating, float)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


def _fmt(value, digits=3) -> str:
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    return f"{float(value):.{digits}g}"


class _ReportRefresher:
    """Re-render the report in the background after each verdict (as stage 7)."""

    def __init__(self, cfg, cfg_path: Path, script_name: str):
        self._args = (cfg, cfg_path, script_name)
        self._lock = threading.Lock()
        self._pending = False
        self._thread = None

    def request(self) -> None:
        with self._lock:
            self._pending = True
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="report-refresh", daemon=False)
                self._thread.start()

    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._pending:
                    return
                self._pending = False
            try:
                render_pipeline_report(*self._args)
            except Exception as exc:  # the report must never stop the review
                print(f"[reports] background refresh failed: {exc}")

    def finish(self) -> None:
        thread = self._thread
        if thread is not None and thread.is_alive():
            print("[reports] waiting for the background render to finish...")
            thread.join()
        render_pipeline_report(*self._args)


# -------------------------------
# Settings
# -------------------------------
def _qc_settings(cfg: dict) -> dict:
    qc = cfg.get("freesurfer_qc") or {}
    fs = cfg.get("freesurfer") or {}
    override = {}
    for key, value in (qc.get("override") or {}).items():
        if isinstance(value, str):
            value = {"verdict": value}
        if not isinstance(value, dict):
            raise ValueError(f"freesurfer_qc.override.{key} must be a mapping with verdict and note")
        verdict = str(value.get("verdict") or "").strip()
        if verdict not in QC_VERDICTS:
            raise ValueError(
                f"freesurfer_qc.override.{key}.verdict must be one of {', '.join(QC_VERDICTS)} (got {verdict!r})"
            )
        note = str(value.get("note") or "").strip()
        if verdict != "pass" and not note:
            raise ValueError(f"freesurfer_qc.override.{key} needs a note for verdict {verdict}")
        override[_label(key)] = {"verdict": verdict, "note": note}
    return {
        "enabled": _truthy(qc.get("enabled"), True),
        "save_plots": _truthy(qc.get("save_plots"), True),
        "outlier_z": _as_float(qc.get("outlier_z"), 3.0),
        "min_cohort": int(_as_float(qc.get("min_cohort"), 5)),
        "talairach_z_min": _as_float(qc.get("talairach_z_min"), -9.0),
        "fov_clip_fraction": _as_float(qc.get("fov_clip_fraction"), 0.002),
        "fov_clip_tolerance_mm": _as_float(qc.get("fov_clip_tolerance_mm"), 3.0),
        "min_scalp_brain_mm": _as_float(qc.get("min_scalp_brain_mm"), 3.0),
        "mosaic_slices": int(_as_float(qc.get("mosaic_slices"), 12)),
        "freeview": _truthy(qc.get("freeview"), True),
        "visual_check_auto": _truthy(qc.get("freeview_auto_open"), True),
        "freeview_executable": str(qc.get("freeview_executable") or ""),
        "wsl_distro": str(qc.get("wsl_distro") or os.environ.get("FREESURFER_WSL_DISTRO") or "Ubuntu-22.04"),
        "freesurfer_home": str(fs.get("freesurfer_home") or ""),
        "missing_anat": str(fs.get("missing_anat") or "fsaverage").strip().lower(),
        "override": override,
    }


def _rule_settings(settings: dict) -> dict:
    """The parts of the settings that change flags (stored with each record)."""
    keys = ("outlier_z", "min_cohort", "talairach_z_min", "fov_clip_fraction",
            "fov_clip_tolerance_mm", "min_scalp_brain_mm")
    return {key: settings[key] for key in keys}


# -------------------------------
# Metrics
# -------------------------------
def _read_measures(path: Path) -> dict:
    """``# Measure a, Key, description, value, unit`` header lines of a FreeSurfer stats file."""
    measures = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return measures
    for line in text.splitlines():
        if not line.startswith("# Measure "):
            continue
        parts = [part.strip() for part in line[len("# Measure "):].split(",")]
        if len(parts) >= 4:
            try:
                measures.setdefault(parts[1], float(parts[3]))
            except ValueError:
                pass
    return measures


def _wg_contrast(path: Path) -> float:
    """Vertex-weighted mean of the per-region Mean column of ?h.w-g.pct.stats."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return float("nan")
    header = next((line for line in lines if line.startswith("# ColHeaders")), None)
    if header is None:
        return float("nan")
    columns = header.split()[2:]
    try:
        i_n, i_name, i_mean = columns.index("NVertices"), columns.index("StructName"), columns.index("Mean")
    except ValueError:
        return float("nan")
    total, weight = 0.0, 0.0
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) <= max(i_n, i_name, i_mean) or fields[i_name] in ("unknown", "Medial_wall"):
            continue
        try:
            n, mean = float(fields[i_n]), float(fields[i_mean])
        except ValueError:
            continue
        if np.isfinite(mean):
            total += n * mean
            weight += n
    return total / weight if weight else float("nan")


def _talairach_qa(subject_dir: Path) -> float:
    path = subject_dir / "mri" / "transforms" / "talairach_avi_QA.log"
    try:
        match = re.search(r"TalAviQA:\s*([0-9.]+)", path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return float("nan")
    return float(match.group(1)) if match else float("nan")


def _used_cw256(subject_dir: Path) -> bool:
    for name in ("recon-all.log", "recon-all.cmd"):
        try:
            if "-cw256" in (subject_dir / "scripts" / name).read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError:
            pass
    return False


def _volume_bounds(header) -> tuple[np.ndarray, np.ndarray]:
    """tkr-RAS extent (outer voxel faces) of a conformed MGH volume."""
    affine = header.get_vox2ras_tkr()
    shape = np.array(header.get_data_shape()[:3])
    corners = np.array([[i, j, k] for i in (0, shape[0] - 1) for j in (0, shape[1] - 1) for k in (0, shape[2] - 1)])
    ras = nib.affines.apply_affine(affine, corners)
    half = np.abs(affine[:3, :3]).sum(axis=1) / 2.0
    return ras.min(axis=0) - half, ras.max(axis=0) + half


def _mesh_euler(tris: np.ndarray, n_vertices: int) -> int:
    edges = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)
    n_edges = len(np.unique(edges, axis=0))
    return int(n_vertices - n_edges + len(tris))


def _compute_metrics(subject_dir: Path) -> dict:
    metrics: dict = {}
    aseg = _read_measures(subject_dir / "stats" / "aseg.stats")
    metrics["etiv_cm3"] = aseg.get("eTIV", np.nan) / 1000.0
    metrics["brainseg_cm3"] = aseg.get("BrainSegVol", np.nan) / 1000.0
    metrics["brainseg_to_etiv"] = aseg.get("BrainSegVol-to-eTIV", np.nan)
    metrics["cortex_cm3"] = aseg.get("CortexVol", np.nan) / 1000.0
    metrics["cerebral_wm_cm3"] = aseg.get("CerebralWhiteMatterVol", np.nan) / 1000.0
    metrics["subcort_gray_cm3"] = aseg.get("SubCortGrayVol", np.nan) / 1000.0
    for hemi in ("lh", "rh"):
        holes = aseg.get(f"{hemi}SurfaceHoles", np.nan)
        metrics[f"{hemi}_holes"] = holes
        metrics[f"{hemi}_euler"] = 2 - 2 * holes if np.isfinite(holes) else np.nan
        aparc = _read_measures(subject_dir / "stats" / f"{hemi}.aparc.stats")
        metrics[f"{hemi}_thickness_mm"] = aparc.get("MeanThickness", np.nan)
        metrics[f"{hemi}_white_area_cm2"] = aparc.get("WhiteSurfArea", np.nan) / 100.0
        metrics[f"{hemi}_wg_contrast"] = _wg_contrast(subject_dir / "stats" / f"{hemi}.w-g.pct.stats")
    metrics["surface_holes"] = aseg.get("SurfaceHoles", metrics["lh_holes"] + metrics["rh_holes"])
    qa = _talairach_qa(subject_dir)
    metrics["talairach_qa"] = qa
    metrics["talairach_qa_z_fs"] = (qa - TAL_QA_MEAN) / TAL_QA_SD if np.isfinite(qa) else np.nan

    # White-matter SNR on the intensity-normalised volume (eroded WM labels 2/41).
    try:
        norm = np.asanyarray(nib.load(str(subject_dir / "mri" / "norm.mgz")).dataobj).astype(np.float32)
        labels = np.asanyarray(nib.load(str(subject_dir / "mri" / "aseg.mgz")).dataobj)
        wm = ndimage.binary_erosion(np.isin(labels, (2, 41)), iterations=1)
        values = norm[wm]
        metrics["wm_snr"] = float(values.mean() / values.std()) if values.size and values.std() > 0 else np.nan
    except Exception:
        metrics["wm_snr"] = np.nan

    try:
        source = nib.load(str(subject_dir / "mri" / "orig" / "001.mgz"))
        metrics["source_fov_mm"] = float(np.max(np.array(source.shape[:3]) * np.array(source.header.get_zooms()[:3])))
    except Exception:
        metrics["source_fov_mm"] = np.nan
    metrics["used_cw256"] = _used_cw256(subject_dir)

    # Scalp surface: FOV clipping, topology, distance to the brain.
    scalp_rr, scalp_tris = nib.freesurfer.read_geometry(str(seghead_path(subject_dir)))
    lower, upper = _volume_bounds(nib.load(str(subject_dir / "mri" / "T1.mgz")).header)
    metrics["scalp_vertices"] = int(len(scalp_rr))
    metrics["scalp_euler_characteristic"] = _mesh_euler(scalp_tris, len(scalp_rr))
    metrics["volume_lower_mm"] = [float(v) for v in lower]
    metrics["volume_upper_mm"] = [float(v) for v in upper]
    pial = np.concatenate([
        nib.freesurfer.read_geometry(str(subject_dir / "surf" / f"{hemi}.pial"))[0] for hemi in ("lh", "rh")
    ])
    distances = cKDTree(scalp_rr).query(pial, k=1)[0]
    metrics["scalp_brain_min_mm"] = float(distances.min())
    metrics["scalp_brain_p1_mm"] = float(np.percentile(distances, 1))
    metrics["metrics_version"] = METRICS_VERSION
    return metrics


def _fov_fractions(subject_dir: Path, metrics: dict, tolerance_mm: float) -> dict:
    """Scalp vertices on each face of the volume, and open edges of the scalp mesh."""
    scalp_rr, scalp_tris = nib.freesurfer.read_geometry(str(seghead_path(subject_dir)))
    lower, upper = np.array(metrics["volume_lower_mm"]), np.array(metrics["volume_upper_mm"])
    edges = np.sort(np.concatenate([scalp_tris[:, [0, 1]], scalp_tris[:, [1, 2]], scalp_tris[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    out = {"scalp_boundary_edges": int(np.sum(counts == 1))}
    for face, (axis, use_min) in FACE_AXES.items():
        if use_min:
            on_face = scalp_rr[:, axis] <= lower[axis] + tolerance_mm
        else:
            on_face = scalp_rr[:, axis] >= upper[axis] - tolerance_mm
        out[f"fov_clip_{face}"] = float(on_face.mean())
    return out


def _robust_z(values: pd.Series) -> pd.Series:
    values = pd.to_numeric(values, errors="coerce")
    finite = values.dropna()
    if finite.empty:
        return values * np.nan
    median = finite.median()
    mad = (finite - median).abs().median() * 1.4826
    if not mad or not np.isfinite(mad):
        return (values - median) * 0.0
    return (values - median) / mad


def _flags(subject: str, metrics: dict, cohort_z: dict, settings: dict, scalp_warnings: list[str]) -> list[dict]:
    flags = []
    threshold = settings["outlier_z"]
    for key, z in cohort_z.items():
        if z is None or not np.isfinite(z):
            continue
        direction = METRICS[key][2]
        if (direction == "both" and abs(z) >= threshold) or (direction == "high" and z >= threshold) or (
            direction == "low" and z <= -threshold
        ):
            flags.append({
                "metric": key, "value": metrics.get(key), "z": z,
                "rule": f"cohort robust |z| >= {threshold:g}" if direction == "both"
                else f"cohort robust z {'>=' if direction == 'high' else '<='} {'' if direction == 'high' else '-'}{threshold:g}",
            })
    tal_z = metrics.get("talairach_qa_z_fs")
    if tal_z is not None and np.isfinite(tal_z) and tal_z < settings["talairach_z_min"]:
        flags.append({"metric": "talairach_qa_z_fs", "value": tal_z, "z": None,
                      "rule": f"FreeSurfer Talairach QA z < {settings['talairach_z_min']:g}"})
    for face in FLAGGED_FACES:
        value = metrics.get(f"fov_clip_{face}")
        if value is not None and value > settings["fov_clip_fraction"]:
            flags.append({"metric": f"fov_clip_{face}", "value": value, "z": None,
                          "rule": f"scalp touches the {face} edge of the volume "
                                  f"(> {settings['fov_clip_fraction']:g} of vertices)"})
    distance = metrics.get("scalp_brain_min_mm")
    if distance is not None and distance < settings["min_scalp_brain_mm"]:
        flags.append({"metric": "scalp_brain_min_mm", "value": distance, "z": None,
                      "rule": f"scalp closer than {settings['min_scalp_brain_mm']:g} mm to the pial surface"})
    if metrics.get("scalp_boundary_edges"):
        flags.append({"metric": "scalp_boundary_edges", "value": metrics.get("scalp_boundary_edges"),
                      "z": None, "rule": "scalp mesh is open (has boundary edges)"})
    # MNE topology warnings: flag those about the dense scalp (it states the
    # vertex count); warnings about the decimated medium/sparse meshes (one
    # or two defective vertices after decimation) are kept as notes.
    dense = f"/ {metrics.get('scalp_vertices')} vertices"
    for message in scalp_warnings:
        if dense in message:
            flags.append({"metric": "scalp_surface", "value": None, "z": None,
                          "rule": f"MNE warning on the dense scalp: {message.splitlines()[0]}"})
    return flags


def _scalp_notes(metrics: dict, scalp_warnings: list[str]) -> list[str]:
    dense = f"/ {metrics.get('scalp_vertices')} vertices"
    return [message.splitlines()[0] for message in scalp_warnings if dense not in message]


# -------------------------------
# Scalp files for MNE
# -------------------------------
# Triangle counts of MNE's medium and sparse scalp tessellations (mne.bem._tri_levels).
_SCALP_LEVELS = (("medium", 30000), ("sparse", 2500))


def _write_scalp_surfaces(subjects_dir: Path, subject: str) -> None:
    """
    Write bem/<subject>-head-{dense,medium,sparse}.fif from the existing
    surf/lh.seghead, the same steps as ``mne.bem.make_scalp_surfaces`` after
    its ``mkheadsurf`` call (dense surface from lh.seghead, then decimation to
    30000 and 2500 triangles). ``make_scalp_surfaces`` itself insists on
    ``FREESURFER_HOME`` even when it reuses lh.seghead, which stage 13 already
    made with mkheadsurf; this version needs no FreeSurfer, so it runs on the
    Windows workstation.
    """
    from mne.bem import _surfaces_to_bem
    try:
        from mne._fiff.constants import FIFF
    except ImportError:  # MNE < 1.6
        from mne.io.constants import FIFF
    paths = head_surface_paths(subjects_dir, subject)
    paths["dense"].parent.mkdir(exist_ok=True)
    seghead = mne.read_surface(str(seghead_path(subjects_dir / subject)), return_dict=True)[-1]
    dense = _surfaces_to_bem([seghead], [FIFF.FIFFV_BEM_SURF_ID_HEAD], [1], incomplete="warn")[0]
    write_bem_surfaces(str(paths["dense"]), dense, overwrite=True)
    for level, n_tri in _SCALP_LEVELS:
        points, tris = decimate_surface(points=dense["rr"], triangles=dense["tris"], n_triangles=n_tri)
        surf = _surfaces_to_bem(
            [dict(rr=points, tris=tris)], [FIFF.FIFFV_BEM_SURF_ID_HEAD], [1], rescale=False, incomplete="warn",
        )
        write_bem_surfaces(str(paths[level]), surf, overwrite=True)


def _ensure_mne_scalp(subjects_dir: Path, subject: str) -> tuple[str, list[str]]:
    """Scalp tessellations from the existing lh.seghead when the .fif files are missing/older."""
    paths = head_surface_paths(subjects_dir, subject)
    seghead_mtime = seghead_path(subjects_dir / subject).stat().st_mtime
    stale = [level for level, path in paths.items() if not path.is_file() or path.stat().st_mtime < seghead_mtime]
    if not stale:
        return "existing", []
    print(f"  Building MNE scalp surfaces ({', '.join(stale)} missing or older than lh.seghead)...")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with mne.use_log_level("warning"):
            _write_scalp_surfaces(subjects_dir, subject)
    messages = sorted({str(item.message).strip() for item in caught if str(item.message).strip()})
    return "created", messages


# -------------------------------
# Figures
# -------------------------------
class _Volume:
    """A conformed MGH volume addressed in tkr-RAS millimetres (surface space)."""

    def __init__(self, path: Path):
        image = nib.load(str(path))
        self.data = np.asanyarray(image.dataobj)
        affine = image.header.get_vox2ras_tkr()
        matrix = affine[:3, :3]
        self.axis = [int(np.argmax(np.abs(matrix[row]))) for row in range(3)]
        self.step = [float(matrix[row, self.axis[row]]) for row in range(3)]
        self.offset = affine[:3, 3]

    def coords(self, ras_axis: int) -> np.ndarray:
        n = self.data.shape[self.axis[ras_axis]]
        return self.offset[ras_axis] + self.step[ras_axis] * np.arange(n)

    def plane(self, view: str, position: float):
        s, h, v = VIEW_AXES[view]
        n = self.data.shape[self.axis[s]]
        index = int(np.clip(round((position - self.offset[s]) / self.step[s]), 0, n - 1))
        section = np.take(self.data, index, axis=self.axis[s])
        remaining = [axis for axis in range(3) if axis != self.axis[s]]
        image = section if remaining == [self.axis[v], self.axis[h]] else section.T
        hc, vc = self.coords(h), self.coords(v)
        extent = (hc[0] - self.step[h] / 2, hc[-1] + self.step[h] / 2,
                  vc[0] - self.step[v] / 2, vc[-1] + self.step[v] / 2)
        self.centres = (hc, vc)  # voxel-centre coordinates of the last plane (columns, rows)
        return image, extent, float(self.offset[s] + self.step[s] * index)


def _plane_segments(rr: np.ndarray, tris: np.ndarray, view: str, position: float) -> np.ndarray:
    """Intersection of a triangle mesh with a slice plane, as 2-D line segments."""
    s, h, v = VIEW_AXES[view]
    signed = rr[tris, s] - position
    straddle = (signed.min(axis=1) < 0) & (signed.max(axis=1) > 0)
    if not straddle.any():
        return np.zeros((0, 2, 2))
    corners = rr[tris[straddle]]
    signed = signed[straddle]
    points, crossing = [], []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        si, sj = signed[:, i], signed[:, j]
        crosses = si * sj < 0
        t = np.where(crosses, si / np.where(crosses, si - sj, 1.0), 0.0)
        points.append(corners[:, i] + t[:, None] * (corners[:, j] - corners[:, i]))
        crossing.append(crosses)
    points, crossing = np.stack(points, axis=1), np.stack(crossing, axis=1)
    keep = crossing.sum(axis=1) == 2
    points, crossing = points[keep], crossing[keep]
    order = np.argsort(~crossing, axis=1, kind="stable")[:, :2]
    segments = np.take_along_axis(points, order[:, :, None], axis=1)
    return segments[:, :, [h, v]]


def _draw_panel(ax, volume: _Volume, view: str, position: float, surfaces: dict, limits, vmax: float,
                overlay=None, title=""):
    image, extent, actual = volume.plane(view, position)
    ax.imshow(image, cmap="gray", origin="lower", extent=extent, vmin=0, vmax=vmax, interpolation="nearest")
    if overlay is not None:
        overlay(ax, view, actual)
    for name, (rr, tris) in surfaces.items():
        segments = _plane_segments(rr, tris, view, actual)
        if len(segments):
            ax.add_collection(LineCollection(segments, colors=SURFACE_COLORS.get(name, "w"), linewidths=0.7))
    s, h, v = VIEW_AXES[view]
    ax.set_xlim(*limits[h])
    ax.set_ylim(*limits[v])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_facecolor("black")
    ax.set_title(title or f"{AXIS_LETTERS[s]} = {actual:.0f} mm", fontsize=8, color="w", pad=2)


def _new_figure(n_rows: int, n_cols: int, title: str, size=(15, 10)):
    """Off-screen Agg figure (no Qt window, also in the interactive run)."""
    fig = Figure(figsize=size, facecolor="black")
    FigureCanvasAgg(fig)
    axes = fig.subplots(n_rows, n_cols)
    fig.suptitle(title, color="w", fontsize=11)
    return fig, np.atleast_1d(axes).ravel()


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.stem + ".pending.png")
    fig.savefig(temporary, dpi=100, facecolor=fig.get_facecolor())
    replace_file(temporary, path)
    return path


def _legend(fig, names):
    from matplotlib.lines import Line2D
    handles = [Line2D([0], [0], color=SURFACE_COLORS[name], lw=2) for name in names]
    labels = {"white": "white", "pial": "pial", "scalp": "scalp (lh.seghead)"}
    fig.legend(handles, [labels[name] for name in names], loc="lower center", ncol=len(names),
               facecolor="black", labelcolor="w", frameon=False)


def _make_figures(subject: str, subject_dir: Path, metrics: dict, settings: dict, figure_dir: Path) -> dict:
    prefix = f"{subject}_desc-{MRI_QC_DESC}"
    paths = {}
    t1 = _Volume(subject_dir / "mri" / "T1.mgz")
    vmax = float(np.percentile(t1.data[t1.data > 0], 99.5)) if np.any(t1.data > 0) else 255.0
    surf = {}
    for name in ("white", "pial"):
        parts = [nib.freesurfer.read_geometry(str(subject_dir / "surf" / f"{hemi}.{name}")) for hemi in ("lh", "rh")]
        surf[name] = (
            np.concatenate([parts[0][0], parts[1][0]]),
            np.concatenate([parts[0][1], parts[1][1] + len(parts[0][0])]),
        )
    surf["scalp"] = nib.freesurfer.read_geometry(str(seghead_path(subject_dir)))
    scalp_rr = surf["scalp"][0]
    pial_rr = surf["pial"][0]
    lower, upper = np.array(metrics["volume_lower_mm"]), np.array(metrics["volume_upper_mm"])
    head_limits = [(max(lower[i], scalp_rr[:, i].min() - 8), min(upper[i], scalp_rr[:, i].max() + 8)) for i in range(3)]
    full_limits = [(lower[i], upper[i]) for i in range(3)]
    n = max(4, settings["mosaic_slices"])

    # Coverage: full FOV, scalp contour, volume edges (flagged faces thick red).
    fig, axes = _new_figure(1, 3, f"{subject}: head coverage in the conformed T1 "
                                  f"({'recon-all -cw256' if metrics.get('used_cw256') else 'no -cw256'}; "
                                  f"source FOV {_fmt(metrics.get('source_fov_mm'))} mm)", size=(16, 6.4))
    centre = (scalp_rr.min(axis=0) + scalp_rr.max(axis=0)) / 2
    for ax, view in zip(axes, ("sagittal", "coronal", "axial")):
        s, h, v = VIEW_AXES[view]
        _draw_panel(ax, t1, view, centre[s], {"scalp": surf["scalp"]}, full_limits, vmax)
        ax.add_patch(Rectangle((lower[h], lower[v]), upper[h] - lower[h], upper[v] - lower[v],
                               fill=False, edgecolor="#808080", lw=1))
        for face, (axis, use_min) in FACE_AXES.items():
            if axis == s:
                continue
            fraction = metrics.get(f"fov_clip_{face}", 0.0) or 0.0
            flagged = face in FLAGGED_FACES and fraction > settings["fov_clip_fraction"]
            bound = lower[axis] if use_min else upper[axis]
            colour, width = ("#ff2020", 3) if flagged else ("#808080", 1)
            label = f"{face} {fraction:.1%}"
            if axis == h:
                ax.plot([bound, bound], [lower[v], upper[v]], color=colour, lw=width)
                ax.text(bound, (lower[v] + upper[v]) / 2, label, color=colour, fontsize=7, rotation=90,
                        ha="left" if use_min else "right", va="center")
            else:
                ax.plot([lower[h], upper[h]], [bound, bound], color=colour, lw=width)
                ax.text((lower[h] + upper[h]) / 2, bound, label, color=colour, fontsize=7,
                        ha="center", va="bottom" if use_min else "top")
        ax.set_title(f"{view} through the head centre", fontsize=9, color="w")
    _legend(fig, ["scalp"])
    paths["coverage"] = _save(fig, figure_dir / f"{prefix}_coverage.png")

    # Surface mosaics.
    for view, count in (("coronal", n), ("axial", max(4, (2 * n) // 3)), ("sagittal", max(4, (2 * n) // 3))):
        s = VIEW_AXES[view][0]
        positions = np.linspace(pial_rr[:, s].min() + 6, pial_rr[:, s].max() - 6, count)
        cols = 4 if count > 6 else count
        rows = int(np.ceil(count / cols))
        fig, axes = _new_figure(rows, cols, f"{subject}: white (blue), pial (red) and scalp (yellow) on T1, {view}",
                                size=(4 * cols, 3.6 * rows + 0.8))
        for ax, position in zip(axes, positions):
            _draw_panel(ax, t1, view, position, surf, head_limits, vmax)
        for ax in axes[len(positions):]:
            ax.axis("off")
        _legend(fig, ["white", "pial", "scalp"])
        paths[f"surfaces_{view}"] = _save(fig, figure_dir / f"{prefix}_surfaces_{view}.png")

    # Brain mask (skull strip) with the pial surface.
    mask = _Volume(subject_dir / "mri" / "brainmask.mgz")

    def mask_overlay(ax, view, position):
        image, _, _ = mask.plane(view, position)
        xs, ys = mask.centres
        inside = (image > 0).astype(float)
        if xs[0] > xs[-1]:
            xs, inside = xs[::-1], inside[:, ::-1]
        if ys[0] > ys[-1]:
            ys, inside = ys[::-1], inside[::-1, :]
        if inside.any():
            ax.contour(xs, ys, inside, levels=[0.5], colors="#00e5ff", linewidths=0.8)

    fig, axes = _new_figure(2, 4, f"{subject}: brain mask (cyan) and pial surface (red)", size=(16, 8.6))
    for row, view in enumerate(("coronal", "axial")):
        s = VIEW_AXES[view][0]
        for ax, position in zip(axes[row * 4:(row + 1) * 4],
                                np.linspace(pial_rr[:, s].min() + 10, pial_rr[:, s].max() - 10, 4)):
            _draw_panel(ax, t1, view, position, {"pial": surf["pial"]}, head_limits, vmax, overlay=mask_overlay)
    paths["skullstrip"] = _save(fig, figure_dir / f"{prefix}_skullstrip.png")

    # aseg overlay.
    aseg = _Volume(subject_dir / "mri" / "aseg.mgz")
    lut, colors = mne.read_freesurfer_lut()
    table = np.zeros((int(max(lut.values())) + 1, 4))
    for name, label in lut.items():
        table[int(label), :3] = np.asarray(colors[name][:3]) / 255.0
        table[int(label), 3] = 0.0 if int(label) == 0 else 0.45

    def aseg_overlay(ax, view, position):
        image, extent, _ = aseg.plane(view, position)
        labels = np.clip(image.astype(int), 0, len(table) - 1)
        ax.imshow(table[labels], origin="lower", extent=extent, interpolation="nearest")

    fig, axes = _new_figure(2, 4, f"{subject}: aseg segmentation on T1, coronal", size=(16, 8.6))
    positions = np.linspace(pial_rr[:, 1].min() + 25, pial_rr[:, 1].max() - 35, 8)
    for ax, position in zip(axes, positions):
        _draw_panel(ax, t1, "coronal", position, {}, head_limits, vmax, overlay=aseg_overlay)
    paths["aseg"] = _save(fig, figure_dir / f"{prefix}_aseg.png")

    # 3-D rendering, off screen.
    try:
        paths["scalp_3d"] = _render_3d(subject, surf, figure_dir / f"{prefix}_scalp_3d.png")
    except Exception as exc:
        print(f"  3-D rendering skipped ({type(exc).__name__}: {exc})")
    return {key: str(path) for key, path in paths.items()}


def _polydata(rr, tris):
    import pyvista as pv
    faces = np.hstack([np.full((len(tris), 1), 3), tris]).astype(np.int64).ravel()
    return pv.PolyData(np.asarray(rr, dtype=float), faces)


def _add_head_meshes(plotter, surf: dict) -> None:
    plotter.add_mesh(_polydata(*surf["pial"]), color="#d9d9d9", smooth_shading=True)
    plotter.add_mesh(_polydata(*surf["scalp"]), color="#f2c9a0", opacity=0.35, smooth_shading=True)


def _render_3d(subject: str, surf: dict, path: Path) -> Path:
    import pyvista as pv
    plotter = pv.Plotter(off_screen=True, shape=(2, 2), window_size=(1300, 1100), border=False)
    views = (("left", (-1, 0, 0), (0, 0, 1)), ("right", (1, 0, 0), (0, 0, 1)),
             ("front", (0, 1, 0), (0, 0, 1)), ("top", (0, 0, 1), (0, 1, 0)))
    for index, (name, vector, up) in enumerate(views):
        plotter.subplot(index // 2, index % 2)
        _add_head_meshes(plotter, surf)
        plotter.view_vector(vector, viewup=up)
        plotter.add_text(f"{subject} {name}", font_size=10)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.stem + ".pending.png")
    plotter.screenshot(str(temporary))
    plotter.close()
    replace_file(temporary, path)
    return path


# -------------------------------
# Review (GUI)
# -------------------------------
_OPEN_WINDOWS: list = []  # keep interactive 3-D windows alive while the dialog runs


def _open_3d_view(subject: str, subject_dir: Path) -> None:
    surf = {}
    for name in ("pial",):
        parts = [nib.freesurfer.read_geometry(str(subject_dir / "surf" / f"{hemi}.{name}")) for hemi in ("lh", "rh")]
        surf[name] = (np.concatenate([parts[0][0], parts[1][0]]),
                      np.concatenate([parts[0][1], parts[1][1] + len(parts[0][0])]))
    surf["scalp"] = nib.freesurfer.read_geometry(str(seghead_path(subject_dir)))
    try:
        from pyvistaqt import BackgroundPlotter
        plotter = BackgroundPlotter(title=f"{subject}: scalp and pial surfaces")
    except Exception:
        import pyvista as pv
        plotter = pv.Plotter(title=f"{subject}: scalp and pial surfaces")
    _add_head_meshes(plotter, surf)
    plotter.view_vector((-1, 0.4, 0.3), viewup=(0, 0, 1))
    _OPEN_WINDOWS.append(plotter)
    if not hasattr(plotter, "app"):  # plain pyvista Plotter blocks until closed
        plotter.show()


FREEVIEW_VOLUMES = ("mri/T1.mgz mri/brainmask.mgz:colormap=heat:opacity=0.25:visible=0 "
                    "mri/aseg.mgz:colormap=lut:opacity=0.25:visible=0")
FREEVIEW_SURFACES = ("surf/lh.white:edgecolor=blue surf/rh.white:edgecolor=blue "
                     "surf/lh.pial:edgecolor=red surf/rh.pial:edgecolor=red surf/lh.seghead:edgecolor=yellow")
FREEVIEW_ARGS = f"-v {FREEVIEW_VOLUMES} -f {FREEVIEW_SURFACES} -viewport coronal"
# Where a native FreeSurfer usually lives (Linux, macOS); the newest version wins.
FREESURFER_SEARCH_GLOBS = ("/usr/local/freesurfer/*/", "/usr/local/freesurfer/", "/opt/freesurfer/*/",
                           "/opt/freesurfer/", "/Applications/freesurfer/*/", "/Applications/freesurfer/",
                           "$HOME/freesurfer/*/", "$HOME/freesurfer/")


def _freeview_script(subject_dir: Path, settings: dict, *, in_wsl: bool) -> str:
    """
    Bash script that opens freeview on the subject: T1 with the white (blue)
    and pial (red) surfaces, the scalp (yellow), and the brain mask and aseg as
    hidden layers to toggle.

    FreeSurfer is found, in this order: ``freesurfer_qc.freeview_executable``
    (used as is, nothing sourced), ``freeview`` already on PATH (a shell whose
    profile sourced SetUpFreeSurfer.sh), ``freesurfer.freesurfer_home``,
    ``FREESURFER_HOME``, then the usual install folders (FREESURFER_SEARCH_GLOBS).
    The script holds no ``%`` or other characters the Windows command line
    rewrites: it is fed to bash through stdin (see _launch_freeview).
    """
    subject_path = _wsl_path(subject_dir) if in_wsl else str(subject_dir)
    executable = settings.get("freeview_executable") or ""
    lines = [f"cd {shlex.quote(subject_path)} || exit 3"]
    if executable:
        lines.append(f"exec {shlex.quote(executable)} {FREEVIEW_ARGS}")
        return "\n".join(lines)
    fs_home = shlex.quote(settings["freesurfer_home"]) if settings["freesurfer_home"] else '""'
    lines += [
        'if command -v freeview >/dev/null 2>&1; then',
        '  echo "freeview on PATH: $(command -v freeview)"',
        f"  exec freeview {FREEVIEW_ARGS}",
        'fi',
        f"FS={fs_home}",
        'if [ -z "$FS" ]; then FS="$FREESURFER_HOME"; fi',
        'if [ -z "$FS" ]; then for d in ' + " ".join(FREESURFER_SEARCH_GLOBS) + '; do',
        '  if [ -f "$d/SetUpFreeSurfer.sh" ]; then FS=$(cd "$d" && pwd); fi',
        'done; fi',
        'if [ -z "$FS" ] || [ ! -f "$FS/SetUpFreeSurfer.sh" ]; then',
        '  echo "FreeSurfer not found: put freeview on PATH, or set freesurfer.freesurfer_home in the YAML'
        ' or FREESURFER_HOME in the environment" >&2; exit 2',
        'fi',
        'export FREESURFER_HOME="$FS"',
        'source "$FS/SetUpFreeSurfer.sh" >/dev/null',
        'echo "FREESURFER_HOME=$FREESURFER_HOME DISPLAY=$DISPLAY WAYLAND_DISPLAY=$WAYLAND_DISPLAY"',
        f"exec freeview {FREEVIEW_ARGS}",
    ]
    return "\n".join(lines)


def _freeview_command(settings: dict) -> list[str]:
    """The shell that runs the script: bash in WSL on Windows, the local bash elsewhere."""
    if os.name == "nt":
        return ["wsl.exe", "-d", settings["wsl_distro"], "--", "bash", "-s"]
    return ["bash", "-s"]


# wsl.exe errors worth a retry (the service was busy or shutting down); a
# missing distribution or a FreeSurfer problem is not.
_WSL_TRANSIENT = ("Wsl/Service/E_UNEXPECTED", "Catastrophic failure", "Wsl/Service/CreateInstance",
                  "WSL_E_VM_MODE", "HCS_E_")


def _launch_freeview(subject_dir: Path, settings: dict, log_path: Path, attempts: int = 3):
    """
    Start freeview and return the process. Its output goes to ``log_path`` so
    a failure can be read (``_freeview_failure``). On Windows the WSL service
    occasionally refuses a new session for a second or two (``Wsl/Service/
    E_UNEXPECTED``, typically right after another WSL process ended); such a
    start is retried up to ``attempts`` times.
    """
    command = _freeview_command(settings)
    script = _freeview_script(subject_dir, settings, in_wsl=os.name == "nt")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["WSL_UTF8"] = "1"  # wsl.exe otherwise writes UTF-16 into a redirected stdout
    for attempt in range(1, attempts + 1):
        log = log_path.open("w", encoding="utf-8")
        log.write(f"$ {' '.join(command)}  (attempt {attempt})\n--- script ---\n{script}\n--- output ---\n")
        log.flush()
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                                   env=env, cwd=str(log_path.parent))
        process._nw_log = log  # closed by _freeview_failure / _stop_freeview
        try:
            process.stdin.write(script.encode("utf-8"))
            process.stdin.close()
        except OSError:
            pass
        print(f"  freeview: {' '.join(command)} (attempt {attempt}, log: {log_path})")
        # Give wsl.exe a moment: a session that is refused dies within a second.
        try:
            process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            return process
        error = _freeview_failure(process, log_path)
        if process.returncode == 0 or not any(marker in error for marker in _WSL_TRANSIENT) or attempt == attempts:
            return process
        print(f"  freeview: {error}; retrying in 3 s")
        time.sleep(3.0)
    return process


def _freeview_failure(process, log_path: Path) -> str:
    """'' while freeview runs or exited cleanly; otherwise the error text from its log."""
    if process is None:
        return "freeview was not started"
    if process.poll() is None:
        return ""
    try:
        process._nw_log.close()
    except Exception:
        pass
    if process.returncode == 0:
        return ""
    try:
        text = log_path.read_bytes()
        try:
            decoded = text.decode("utf-8")
        except UnicodeDecodeError:
            decoded = text.decode("utf-8", errors="replace")
        if "\x00" in decoded:  # UTF-16 output of wsl.exe mixed into a UTF-8 log
            head, _, tail = text.partition(b"--- output ---")
            decoded = head.decode("utf-8", errors="replace") + "--- output ---" + tail.decode("utf-16-le", errors="replace")
        output = decoded.split("--- output ---", 1)[-1]
        lines = [line.strip() for line in output.splitlines() if line.strip()]
    except OSError:
        lines = []
    code = process.returncode if process.returncode < 2 ** 31 else process.returncode - 2 ** 32
    return f"freeview exited with code {code}: " + (" | ".join(lines[-4:]) or f"see {log_path}")


def _stop_freeview(process, settings: dict) -> None:
    """End a freeview started by this stage (when the window closes or is relaunched)."""
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
    except OSError:
        pass
    if os.name == "nt":
        try:  # terminating wsl.exe does not always end the Linux process
            subprocess.run(["wsl.exe", "-d", settings["wsl_distro"], "--", "pkill", "-x", "freeview"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                           env={**os.environ, "WSL_UTF8": "1"})
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        process._nw_log.close()
    except Exception:
        pass


# Review steps: (key, title, which figures, instructions). The reviewer goes
# through them in order; the window records when each step was confirmed.
REVIEW_STEPS = (
    ("coverage", "1. Head coverage and brain mask", ("coverage", "skullstrip"),
     "<b>What to check.</b> In the coverage view the whole head must be inside the volume: "
     "nose, chin and vertex should not touch the edges. A cut vertex or nose (recon-all -cw256 "
     "crops to 256 mm) biases the head-shape fit of stage 15.<br><br>"
     "In the brain mask view the coloured mask must include all cortex and the cerebellum and "
     "exclude skull, eyes, neck and dura. Missing cortex at the top or the temporal poles, or "
     "skull left in the mask, means the surfaces of the next step will be wrong there.<br><br>"
     "<b>When done</b> press <i>Checked, next</i>. The flags on the right are candidates only."),
    ("surfaces", "2. Surfaces on the T1", ("surfaces_coronal", "surfaces_axial", "surfaces_sagittal"),
     "<b>Colours.</b> <span style='color:#3d9bff'>blue</span> = white surface (grey/white boundary), "
     "<span style='color:#ff4040'>red</span> = pial surface (outer cortex), "
     "<span style='color:#c8a000'>yellow</span> = scalp.<br><br>"
     "<b>What to check</b>, slice by slice in the three mosaics: the blue line must sit on the "
     "grey/white boundary everywhere (not cutting into white matter, not bulging into grey "
     "matter); the red line must follow the outer cortex without including dura, vessels or "
     "skull, and without skipping gyri (look at the temporal poles, the orbitofrontal cortex "
     "and the occipital pole); the yellow line must follow the skin and be closed.<br><br>"
     "Dark or bright patches between the lines (motion, signal dropout) are worth a note."),
    ("segmentation", "3. Subcortical segmentation and 3-D surfaces", ("aseg", "scalp_3d"),
     "<b>What to check.</b> In the aseg view the ventricles, hippocampi, thalami and the "
     "cerebellum must each carry their own colour and not run into their neighbours; lesions, "
     "large dropouts or a cyst show as mislabelled patches.<br><br>"
     "In the 3-D view look for holes, spikes or folds in the scalp (yellow) and in the pial "
     "surface, and for a scalp that touches the brain. <i>Open 3-D view</i> gives the same scene "
     "interactively."),
    ("metrics", "4. Metrics and automatic flags", (),
     "<b>What to check.</b> The table lists the subject's metrics and, when the cohort is "
     "large enough, its robust z against the other subjects. Flagged rows are highlighted. "
     "A Talairach z below the limit, many surface holes, a low grey/white contrast or a low "
     "white-matter SNR usually go with something visible in steps 2 and 3; if nothing was "
     "visible, say so in the note.<br><br>"
     "Flags never decide: they tell you where to look. Your verdict in the last step does."),
    ("freeview", "5. Visual check in freeview", (),
     "<b>freeview</b> opens the T1 with the white (blue) and pial (red) surfaces, the scalp "
     "(yellow), and the brain mask and aseg as hidden layers.<br><br>"
     "<b>What to do.</b> Scroll through the coronal slices (Page Up / Page Down or the arrow "
     "keys), switch to the axial and sagittal views (View menu or the layout buttons), zoom "
     "with the mouse wheel, and toggle the brainmask and aseg layers in the layer panel. Check "
     "the same things as in steps 1 to 3, now on every slice.<br><br>"
     "<b>Then</b> close freeview, answer <i>All good</i> or <i>Not good</i> below and add a "
     "comment (required for <i>Not good</i>, optional otherwise). <i>Not good</i> fails the QC."),
    ("verdict", "6. Verdict", (),
     "<b>pass</b>: the reconstruction is usable as it is. <b>pass_with_note</b>: usable, with a "
     "remark worth keeping (a small clipped region, a minor dura inclusion). "
     "<b>fail_needs_edit</b>: not usable without FreeSurfer edits or a new T1w; stage 15 will "
     "not use it. <b>use_fsaverage</b>: coregister this subject to the template instead.<br><br>"
     "A failed visual check sets <b>fail_needs_edit</b>. A note is required for everything "
     "but <b>pass</b>. The verdict is tied to the current reconstruction files and is asked "
     "again if they change."),
)


def _review_dialog(subject: str, subject_dir: Path, entry: dict, settings: dict, previous: dict | None,
                   freeview_log: Path | None = None) -> dict:
    """
    One guided window per subject: the review steps of REVIEW_STEPS in order,
    each with its figures and written instructions, the freeview visual check,
    then the verdict. Returns {'action', 'verdict', 'note', 'visual_check', 'checks'}.
    """
    from matplotlib.backends.qt_compat import QtCore, QtGui, QtWidgets

    def flag(group, name):
        """Qt enum member for PyQt5/PySide2 (flat) and PyQt6/PySide6 (scoped)."""
        member = getattr(QtCore.Qt, name, None)
        return member if member is not None else getattr(getattr(QtCore.Qt, group), name)

    policy = getattr(QtWidgets.QSizePolicy, "Ignored", None)
    if policy is None:
        policy = QtWidgets.QSizePolicy.Policy.Ignored

    class ScaledImage(QtWidgets.QLabel):
        def __init__(self, path):
            super().__init__()
            self._pixmap = QtGui.QPixmap(str(path))
            self.setAlignment(flag("AlignmentFlag", "AlignCenter"))
            self.setMinimumSize(300, 200)
            self.setSizePolicy(policy, policy)

        def resizeEvent(self, event):  # noqa: N802 (Qt API)
            if not self._pixmap.isNull():
                self.setPixmap(self._pixmap.scaled(
                    self.size(), flag("AspectRatioMode", "KeepAspectRatio"),
                    flag("TransformationMode", "SmoothTransformation")))
            super().resizeEvent(event)

    def instruction_label(html):
        label = QtWidgets.QLabel(html)
        label.setWordWrap(True)
        label.setTextFormat(flag("TextFormat", "RichText"))
        label.setStyleSheet("background: #fff8dc; border: 1px solid #e0c060; padding: 8px;")
        return label

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    dialog = QtWidgets.QDialog()
    dialog.setWindowTitle(f"Stage 14 reconstruction QC: {subject}")
    screen = app.primaryScreen().availableGeometry() if app.primaryScreen() else None
    if screen is not None:
        dialog.resize(int(screen.width() * 0.92), int(screen.height() * 0.9))
        dialog.move(screen.x() + int(screen.width() * 0.04), screen.y() + int(screen.height() * 0.04))
    else:
        dialog.resize(1400, 900)
    dialog.setModal(False)
    outer = QtWidgets.QVBoxLayout(dialog)

    metrics = entry.get("metrics", {})
    flags = entry.get("flags", [])
    figures = entry.get("figures", {})
    titles = dict(FIGURES)
    header = QtWidgets.QLabel(
        f"<b>{subject}</b> &nbsp; recon-all -cw256: {'yes' if metrics.get('used_cw256') else 'no'}; "
        f"source FOV {_fmt(metrics.get('source_fov_mm'))} mm; scalp files: {entry.get('scalp_files_status', '')}; "
        f"{len(flags)} automatic flag(s)"
        + "".join(f"<br><i>Decimated scalp note: {note}</i>" for note in entry.get("scalp_notes", []))
    )
    header.setWordWrap(True)
    outer.addWidget(header)

    progress = QtWidgets.QLabel()
    progress.setStyleSheet("font-weight: bold;")
    outer.addWidget(progress)

    stack = QtWidgets.QStackedWidget()
    outer.addWidget(stack, 1)

    result = {"action": "skip", "verdict": "", "note": "", "visual_check": None, "checks": {}}
    state = {"freeview": None, "visual": (previous or {}).get("visual_check") if previous else None}
    freeview_log = freeview_log or (subject_dir / "freeview_log.txt")

    # --- per-step pages -----------------------------------------------------
    pages = {}
    for key, title, figure_keys, instructions in REVIEW_STEPS:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(page)
        side = QtWidgets.QVBoxLayout()
        side.addWidget(QtWidgets.QLabel(f"<h3>{title}</h3>"))
        side.addWidget(instruction_label(instructions))

        if figure_keys:
            tabs = QtWidgets.QTabWidget()
            for fkey in figure_keys:
                path = figures.get(fkey)
                if path and Path(path).is_file():
                    tabs.addTab(ScaledImage(path), titles.get(fkey, fkey))
            if tabs.count() == 0:
                tabs.addTab(QtWidgets.QLabel("No figure for this step (run without --no-plots)."), "Figures")
            layout.addWidget(tabs, 3)
            if key == "segmentation":
                button_3d = QtWidgets.QPushButton("Open 3-D view")
                button_3d.clicked.connect(lambda: _safe_call(_open_3d_view, subject, subject_dir))
                side.addWidget(button_3d)

        if key == "coverage" or key == "metrics":
            flag_text = "<br>".join(
                f"&bull; <b>{item['metric']}</b> = {_fmt(item.get('value'))}"
                + (f" (z {item['z']:.1f})" if item.get("z") is not None else "")
                + f": {item['rule']}" for item in flags
            ) or "No automatic flags. The figures still need a look."
            flag_label = QtWidgets.QLabel(f"<b>Automatic flags (candidates only)</b><br>{flag_text}")
            flag_label.setWordWrap(True)
            flag_label.setStyleSheet("color: #b00000;" if flags else "")
            side.addWidget(flag_label)

        if key == "metrics":
            table = QtWidgets.QTableWidget()
            rows = [mkey for mkey in METRICS if mkey in metrics]
            table.setColumnCount(3)
            table.setRowCount(len(rows))
            table.setHorizontalHeaderLabels(["metric", "value", "cohort z"])
            flagged_metrics = {item["metric"] for item in flags}
            for index, mkey in enumerate(rows):
                label, unit, _ = METRICS[mkey]
                cells = [f"{label}{f' ({unit})' if unit else ''}", _fmt(metrics.get(mkey), 4),
                         _fmt(entry.get("cohort_z", {}).get(mkey), 2)]
                for column, text in enumerate(cells):
                    item = QtWidgets.QTableWidgetItem(text)
                    if mkey in flagged_metrics:
                        item.setBackground(QtGui.QColor("#ffd6d6"))
                    table.setItem(index, column, item)
            table.resizeColumnsToContents()
            table.verticalHeader().setVisible(False)
            layout.addWidget(table, 3)

        if key == "freeview":
            box = QtWidgets.QGroupBox("Visual check")
            box_layout = QtWidgets.QVBoxLayout(box)
            status = QtWidgets.QLabel("freeview has not been opened yet.")
            status.setWordWrap(True)
            box_layout.addWidget(status)
            open_button = QtWidgets.QPushButton("Open freeview" + (" (WSL)" if os.name == "nt" else ""))
            box_layout.addWidget(open_button)
            good = QtWidgets.QRadioButton("All good: white and pial surfaces follow the anatomy on every slice")
            bad = QtWidgets.QRadioButton("Not good: the reconstruction needs edits or a new T1w (fails the QC)")
            box_layout.addWidget(good)
            box_layout.addWidget(bad)
            comment = QtWidgets.QPlainTextEdit()
            comment.setPlaceholderText("Comment on the visual check (required for 'Not good'): what, where.")
            comment.setMaximumHeight(90)
            box_layout.addWidget(comment)
            box_layout.addStretch(1)
            previous_visual = state["visual"] or {}
            if previous_visual.get("result") == "pass":
                good.setChecked(True)
            elif previous_visual.get("result") == "fail":
                bad.setChecked(True)
            comment.setPlainText(previous_visual.get("comment", ""))
            layout.addWidget(box, 3)
            pages["_freeview_widgets"] = (status, open_button, good, bad, comment)

            timer = QtCore.QTimer(dialog)

            def poll():
                process = state["freeview"]
                if process is None:
                    return
                error = _freeview_failure(process, freeview_log)
                if process.poll() is None:
                    status.setText("freeview is running. Inspect the slices, close freeview, then answer below.")
                elif error:
                    status.setText(f"<span style='color:#b00000'>{error}</span><br>Log: {freeview_log}")
                    timer.stop()
                else:
                    status.setText("freeview was closed. Answer below.")
                    timer.stop()

            timer.timeout.connect(poll)

            def launch():
                process = state["freeview"]
                if process is not None and process.poll() is None:
                    status.setText("freeview is already running (look for its window).")
                    return
                try:
                    state["freeview"] = _launch_freeview(subject_dir, settings, freeview_log)
                except OSError as exc:
                    status.setText(f"<span style='color:#b00000'>Could not start freeview: {exc}</span>")
                    return
                status.setText("Starting freeview...")
                timer.start(1000)

            open_button.clicked.connect(launch)
            pages["_freeview_launch"] = launch

        if key == "verdict":
            box = QtWidgets.QGroupBox("Verdict")
            box_layout = QtWidgets.QVBoxLayout(box)
            summary = QtWidgets.QLabel()
            summary.setWordWrap(True)
            box_layout.addWidget(summary)
            descriptions = {
                "pass": "pass: surfaces, mask and scalp look right",
                "pass_with_note": "pass_with_note: usable, with a remark",
                "fail_needs_edit": "fail_needs_edit: needs FreeSurfer edits / rerun",
                "use_fsaverage": "use_fsaverage: coregister to the template instead",
            }
            buttons = {}
            for verdict in QC_VERDICTS:
                buttons[verdict] = QtWidgets.QRadioButton(descriptions[verdict])
                box_layout.addWidget(buttons[verdict])
            note = QtWidgets.QPlainTextEdit()
            note.setPlaceholderText("Note (required except for pass): what you checked, what is wrong, where.")
            note.setMaximumHeight(90)
            box_layout.addWidget(note)
            box_layout.addStretch(1)
            if previous:
                if previous.get("verdict") in buttons:
                    buttons[previous["verdict"]].setChecked(True)
                note.setPlainText(previous.get("note", ""))
            layout.addWidget(box, 3)
            pages["_verdict_widgets"] = (summary, buttons, note)

        side.addStretch(1)
        side_widget = QtWidgets.QWidget()
        side_widget.setLayout(side)
        side_widget.setMinimumWidth(380)
        side_widget.setMaximumWidth(520)
        layout.addWidget(side_widget, 0)
        pages[key] = page
        stack.addWidget(page)

    # --- navigation ---------------------------------------------------------
    nav = QtWidgets.QHBoxLayout()
    back = QtWidgets.QPushButton("Back")
    nxt = QtWidgets.QPushButton("Checked, next")
    save = QtWidgets.QPushButton("Save verdict and continue")
    skip = QtWidgets.QPushButton("Skip subject (leave pending)")
    stop = QtWidgets.QPushButton("Stop reviewing")
    for widget in (back, nxt, save, skip, stop):
        nav.addWidget(widget)
    outer.addLayout(nav)
    steps = [key for key, *_ in REVIEW_STEPS]
    checks = {}

    def visual_answer():
        status, _open, good, bad, comment = pages["_freeview_widgets"]
        text = comment.toPlainText().strip()
        process = state["freeview"]
        error = _freeview_failure(process, freeview_log) if process is not None else "freeview was not opened"
        if good.isChecked():
            return {"result": "pass", "comment": text, "checked_at": _ts(), "tool": "freeview",
                    "reviewer": getpass.getuser(), "error": ""}
        if bad.isChecked():
            return {"result": "fail", "comment": text, "checked_at": _ts(), "tool": "freeview",
                    "reviewer": getpass.getuser(), "error": ""}
        return {"result": "not_performed", "comment": text, "checked_at": _ts(), "tool": "freeview",
                "reviewer": getpass.getuser(), "error": error}

    def show(index):
        key = steps[index]
        stack.setCurrentIndex(index)
        progress.setText(f"Step {index + 1} of {len(steps)}: {REVIEW_STEPS[index][1]}   "
                         f"(checked: {', '.join(k for k in steps if k in checks) or 'none yet'})")
        back.setEnabled(index > 0)
        nxt.setVisible(index < len(steps) - 1)
        save.setVisible(index == len(steps) - 1)
        if key == "freeview" and settings["freeview"] and state["freeview"] is None and settings.get("visual_check_auto", True):
            pages["_freeview_launch"]()
        if key == "verdict":
            summary, buttons, note = pages["_verdict_widgets"]
            visual = visual_answer()
            lines = [f"Steps checked: {', '.join(k for k in steps if k in checks)}."]
            if visual["result"] == "pass":
                lines.append("Visual check in freeview: <b>all good</b>"
                             + (f" ({visual['comment']})" if visual["comment"] else "") + ".")
                if not any(b.isChecked() for b in buttons.values()):
                    buttons["pass_with_note" if visual["comment"] else "pass"].setChecked(True)
                    if visual["comment"] and not note.toPlainText().strip():
                        note.setPlainText(visual["comment"])
                for b in buttons.values():
                    b.setEnabled(True)
            elif visual["result"] == "fail":
                lines.append("Visual check in freeview: <b style='color:#b00000'>not good</b>"
                             + (f" ({visual['comment']})" if visual["comment"] else "")
                             + ". The verdict is fail_needs_edit.")
                buttons["fail_needs_edit"].setChecked(True)
                for v, b in buttons.items():
                    b.setEnabled(v == "fail_needs_edit")
                if visual["comment"] and not note.toPlainText().strip():
                    note.setPlainText(visual["comment"])
            else:
                lines.append("Visual check in freeview: <b style='color:#b00000'>not performed</b>"
                             + (f" ({visual['error']})" if visual["error"] else "")
                             + ". Go back and answer it, or explain in the note why it was skipped.")
                for b in buttons.values():
                    b.setEnabled(True)
            summary.setText("<br>".join(lines))

    def on_next():
        index = stack.currentIndex()
        key = steps[index]
        if key == "freeview":
            _status, _open, good, bad, comment = pages["_freeview_widgets"]
            if settings["freeview"] and not (good.isChecked() or bad.isChecked()) and not comment.toPlainText().strip():
                QtWidgets.QMessageBox.warning(dialog, "Visual check", "Answer 'All good' or 'Not good' first. "
                                              "If freeview could not be used, write why in the comment; "
                                              "the verdict step will then ask for a note.")
                return
            if bad.isChecked() and not comment.toPlainText().strip():
                QtWidgets.QMessageBox.warning(dialog, "Visual check", "A comment is required for 'Not good'.")
                return
        checks[key] = _ts()
        show(index + 1)

    def on_back():
        show(max(0, stack.currentIndex() - 1))

    def on_save():
        _summary, buttons, note = pages["_verdict_widgets"]
        chosen = next((verdict for verdict, button in buttons.items() if button.isChecked()), "")
        text = note.toPlainText().strip()
        visual = visual_answer()
        if not chosen:
            QtWidgets.QMessageBox.warning(dialog, "Verdict", "Choose a verdict first.")
            return
        if visual["result"] == "fail" and chosen != "fail_needs_edit":
            QtWidgets.QMessageBox.warning(dialog, "Verdict", "The visual check failed: the verdict is fail_needs_edit.")
            return
        if visual["result"] == "not_performed" and settings["freeview"] and not text:
            QtWidgets.QMessageBox.warning(dialog, "Verdict", "The visual check was not performed: say why in the note.")
            return
        if chosen != "pass" and not text:
            QtWidgets.QMessageBox.warning(dialog, "Verdict", f"A note is required for '{chosen}'.")
            return
        checks["verdict"] = _ts()
        result.update(action="save", verdict=chosen, note=text, visual_check=visual, checks=dict(checks))
        dialog.close()

    def on_skip():
        result.update(action="skip")
        dialog.close()

    def on_stop():
        result.update(action="stop")
        dialog.close()

    back.clicked.connect(on_back)
    nxt.clicked.connect(on_next)
    save.clicked.connect(on_save)
    skip.clicked.connect(on_skip)
    stop.clicked.connect(on_stop)
    show(0)

    loop = QtCore.QEventLoop()
    dialog.finished.connect(loop.quit)
    dialog.destroyed.connect(loop.quit)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    (getattr(loop, "exec", None) or loop.exec_)()
    _stop_freeview(state["freeview"], settings)
    app.processEvents()
    return result


def _safe_call(function, *args):
    try:
        function(*args)
    except Exception as exc:
        print(f"  {function.__name__} failed: {type(exc).__name__}: {exc}")


# -------------------------------
# Records and summary
# -------------------------------
def _load_record(path: Path) -> dict:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(_clean(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    replace_file(temporary, path)


def _load_summary(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False).to_dict("records")
    except Exception as exc:
        print(f"Existing summary unreadable ({exc}); starting a new one.")
        return []


def _write_summary(path: Path, rows: list[dict], row: dict | None = None) -> None:
    if row is not None:
        rows[:] = [existing for existing in rows if existing.get("subject") != row["subject"]]
        rows.append({key: _clean(value) for key, value in row.items()})
    rows.sort(key=lambda item: str(item.get("subject")))
    temporary = path.with_suffix(".csv.tmp")
    pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS)).to_csv(temporary, index=False)
    replace_file(temporary, path)


def _summary_row(subject: str, entry: dict, record_path: Path) -> dict:
    metrics = entry.get("metrics", {})
    review = entry.get("review") or {}
    flagged_faces = [metrics.get(f"fov_clip_{face}") or 0.0 for face in FLAGGED_FACES]
    row = {
        "timestamp": _ts(), "subject": subject, "mri_source": entry.get("mri_source", ""),
        "status": entry.get("status", ""), "review_status": entry.get("review_status", ""),
        "verdict": entry.get("verdict", ""), "verdict_note": entry.get("verdict_note", ""),
        "visual_check": (review.get("visual_check") or {}).get("result", ""),
        "visual_check_comment": (review.get("visual_check") or {}).get("comment", ""),
        "reviewed_at": review.get("reviewed_at", ""), "review_source": review.get("source", ""),
        "n_flags": len(entry.get("flags", [])),
        "flags": ";".join(sorted({item["metric"] for item in entry.get("flags", [])})),
        "fov_clip_max_flagged_face": max(flagged_faces) if metrics else "",
        "scalp_files": entry.get("scalp_files_status", ""), "record_json": str(record_path),
        "status_message": entry.get("status_message", ""), "error": entry.get("error", ""),
        "mne_version": mne.__version__,
    }
    for key in SUMMARY_COLUMNS:
        if key in metrics and key not in row:
            row[key] = metrics[key]
    return row


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Stage 14: quality control of FreeSurfer reconstructions, with a human verdict per subject."
    )
    parser.add_argument(
        "--config", "-c",
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument("--no-gui", action="store_true",
                        help="Compute metrics, flags and figures only; verdicts stay 'pending'.")
    parser.add_argument("--review-all", action="store_true",
                        help="Show subjects that already have a valid verdict again (starts from it).")
    parser.add_argument("--reset-review", action="store_true",
                        help="Discard saved GUI verdicts; subjects become 'pending' again.")
    parser.add_argument("--overwrite", action="store_true",
                        help="Recompute metrics and figures even when the inputs are unchanged.")
    parser.add_argument("--no-plots", action="store_true", help="Skip the figures (faster).")
    args = parser.parse_args()
    if not args.no_gui and not GUI_AVAILABLE:
        raise SystemExit(
            "Interactive review needs a desktop session with a Qt binding. Run on a machine with a "
            "display, or pass --no-gui to compute the metrics and figures only."
        )

    cfg_path = Path(args.config).expanduser()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with open(cfg_path, "r", encoding="utf-8") as handle:
        CFG = yaml.safe_load(handle) or {}
    print(f"Loaded config from: {cfg_path.resolve()}")

    proj_cfg = CFG.get("project", {}) or {}
    root_override = proj_cfg.get("root_override")
    if root_override:
        root = _local_path(root_override)
        if not root.is_absolute():
            root = cfg_path.resolve().parent / root
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = _local_path(env_val)
    bids_root = (root / proj_cfg["name"]).resolve()
    print(f"Resolved BIDS root: {bids_root}")

    settings = _qc_settings(CFG)
    save_plots = settings["save_plots"] and not args.no_plots
    fs_cfg = CFG.get("freesurfer", {}) or {}
    configured = fs_cfg.get("subjects_dir") or os.environ.get("FREESURFER_SUBJECTS_DIR")
    if configured:
        subjects_dir = _local_path(configured)
        if not subjects_dir.is_absolute():
            subjects_dir = bids_root / subjects_dir
    else:
        subjects_dir = default_subjects_dir(bids_root)
    subjects_dir = subjects_dir.resolve()
    print(f"FreeSurfer SUBJECTS_DIR: {subjects_dir}")

    out_root = bids_root / "derivatives" / MRI_QC_STAGE
    out_root.mkdir(parents=True, exist_ok=True)
    snapshot = out_root / "configs" / f"config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yml"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    with open(snapshot, "w", encoding="utf-8") as handle:
        yaml.dump(CFG, handle, default_flow_style=False)
    print(f"Saved copy of config to: {snapshot}")
    if not settings["enabled"]:
        print("freesurfer_qc.enabled is false; nothing to do.")
        return

    sub_cfg = CFG.get("subjects", {}) or {}
    include = [_label(value) for value in (sub_cfg.get("include") or [])]
    exclude = {_label(value) for value in (sub_cfg.get("exclude") or [])}
    candidates = include or sorted(path.name for path in bids_root.glob("sub-*") if path.is_dir())
    subjects = [subject for subject in dict.fromkeys(candidates) if subject not in exclude]
    print(f"Subjects ({len(subjects)}): {', '.join(subjects)}")

    # ---- Pass 1: classify, build MNE scalp files, compute (or reuse) metrics.
    entries: dict[str, dict] = {}
    for subject in subjects:
        print(f"\n[{subject}]")
        subject_dir = subjects_dir / subject
        record_path = mri_qc_record_path(bids_root, subject)
        saved = _load_record(record_path)
        entry = {"subject": subject, "saved": saved, "record_path": record_path, "metrics": {},
                 "flags": [], "figures": {}, "scalp_warnings": [], "error": ""}
        entries[subject] = entry
        anat = bids_root / subject
        t1_files = sorted({*anat.glob("anat/*_T1w.nii*"), *anat.glob("ses-*/anat/*_T1w.nii*")})
        complete, completion_message = completion_status(subject_dir)
        entry["mri_source"] = "individual" if (t1_files or complete) else "none"
        if not complete:
            if not t1_files and settings["missing_anat"] == "fsaverage":
                entry.update(status="template_fsaverage", mri_source="fsaverage",
                             status_message="No T1w image; stage 15 coregisters to fsaverage.")
            else:
                entry.update(status="recon_incomplete",
                             status_message=f"Reconstruction not verified: {completion_message}. Run stage 13.")
            print(f"  {entry['status_message']}")
            continue
        scalp_ok, scalp_message = scalp_surface_status(subject_dir)
        if not scalp_ok:
            entry.update(status="no_scalp_surface", status_message=scalp_message)
            print(f"  {scalp_message}")
            continue
        try:
            entry["scalp_files_status"], entry["scalp_warnings"] = _ensure_mne_scalp(subjects_dir, subject)
            for message in entry["scalp_warnings"]:
                print(f"  scalp surface warning: {message}")
            entry["inputs"] = qc_inputs(subjects_dir, subject)
            reusable = (
                not args.overwrite and saved.get("metrics")
                and saved["metrics"].get("metrics_version") == METRICS_VERSION
                and qc_inputs_match(saved.get("inputs"), entry["inputs"])
            )
            if reusable:
                entry["metrics"] = dict(saved["metrics"])
                entry["scalp_warnings"] = entry["scalp_warnings"] or list(saved.get("scalp_warnings") or [])
                print("  Metrics reused (inputs unchanged).")
            else:
                print("  Computing metrics...")
                entry["metrics"] = _compute_metrics(subject_dir)
            entry["metrics"].update(_fov_fractions(subject_dir, entry["metrics"], settings["fov_clip_tolerance_mm"]))
            entry["reused"] = bool(reusable)
            entry.update(status="ok", status_message=completion_message)
        except Exception as exc:
            entry.update(status="error", error=f"{type(exc).__name__}: {exc}",
                         status_message="QC could not be computed")
            print(f"  ERROR: {entry['error']}")

    # ---- Pass 2: cohort z-scores (this run plus earlier records) and flags.
    cohort = {subject: entry["metrics"] for subject, entry in entries.items() if entry.get("status") == "ok"}
    for record_file in out_root.glob(f"sub-*/sub-*_desc-{MRI_QC_DESC}.json"):
        other = record_file.parent.name
        if other not in cohort and other not in exclude:
            record = _load_record(record_file)
            if record.get("status") == "ok" and record.get("metrics"):
                cohort[other] = record["metrics"]
    frame = pd.DataFrame.from_dict(cohort, orient="index")
    z_frame = pd.DataFrame(index=frame.index)
    if len(frame) >= settings["min_cohort"]:
        for key, (_, _, direction) in METRICS.items():
            if direction and key in frame.columns:
                z_frame[key] = _robust_z(frame[key])
    else:
        print(f"\nCohort of {len(frame)} reconstruction(s) is below freesurfer_qc.min_cohort="
              f"{settings['min_cohort']}; no cohort z-score flags.")
    if len(frame):
        table = frame[[key for key in METRICS if key in frame.columns]].copy()
        for key in z_frame.columns:
            table[f"{key}_z"] = z_frame[key]
        table.index.name = "subject"
        table.sort_index().to_csv(out_root / "freesurfer_qc_metrics.tsv", sep="\t", float_format="%.5g")
    for subject, entry in entries.items():
        if entry.get("status") != "ok":
            continue
        entry["cohort_z"] = {key: float(z_frame.at[subject, key]) for key in z_frame.columns
                             if subject in z_frame.index and pd.notna(z_frame.at[subject, key])}
        entry["flags"] = _flags(subject, entry["metrics"], entry["cohort_z"], settings, entry["scalp_warnings"])
        entry["scalp_notes"] = _scalp_notes(entry["metrics"], entry["scalp_warnings"])

    # ---- Pass 3: figures, review, records.
    summary_path = out_root / "freesurfer_qc_summary.csv"
    summary_rows = _load_summary(summary_path)
    refresher = _ReportRefresher(CFG, cfg_path, SCRIPT_NAME)
    stop_review = False
    for subject, entry in entries.items():
        saved, record_path = entry["saved"], entry["record_path"]
        subject_dir = subjects_dir / subject
        figure_dir = record_path.parent / "figures"
        if entry.get("status") == "ok" and save_plots:
            old = {key: value for key, value in (saved.get("figures") or {}).items() if Path(value).is_file()}
            if entry.get("reused") and not args.overwrite and all(key in old for key, _ in FIGURES[:-1]):
                entry["figures"] = old
            else:
                print(f"\n[{subject}] Drawing figures...")
                try:
                    entry["figures"] = _make_figures(subject, subject_dir, entry["metrics"], settings, figure_dir)
                except Exception as exc:
                    entry["error"] = f"figures: {type(exc).__name__}: {exc}"
                    print(f"  ERROR drawing figures: {exc}")
        elif entry.get("status") == "ok":
            entry["figures"] = {key: value for key, value in (saved.get("figures") or {}).items()
                                if Path(value).is_file()}

        # Review state
        previous = saved.get("review") if isinstance(saved.get("review"), dict) else None
        if args.reset_review and previous and previous.get("source") == "gui":
            previous = None
        if previous and previous.get("source") == "yaml_override" and subject not in settings["override"]:
            previous = None  # the YAML verdict was removed
        previous_valid = bool(previous) and qc_inputs_match(saved.get("inputs"), entry.get("inputs") or {})
        override = settings["override"].get(subject)
        review = None
        entry["previous_review"] = None
        if entry.get("status") != "ok":
            entry["review_status"] = "not_applicable"
            if entry.get("status") == "template_fsaverage":
                entry["verdict"] = "use_fsaverage"
            elif previous:
                # The QC could not be computed this run (an unreadable file, a
                # Box hiccup). Nothing here invalidates the saved verdict, so
                # keep it in the record and the summary instead of overwriting
                # it with an empty review; the next good run checks it against
                # the reconstruction files as usual.
                entry["review"] = previous
                entry["verdict"] = previous.get("verdict", "")
                entry["verdict_note"] = previous.get("note", "")
                # keep the inputs the verdict was given on: recording the new
                # files here would make the old verdict look valid for them
                entry["inputs"] = saved.get("inputs")
                print(f"[{subject}] QC not computed this run ({entry.get('status')}); "
                      f"the saved verdict ({previous.get('verdict')}) is kept.")
        elif override:
            review = {"verdict": override["verdict"], "note": override["note"], "source": "yaml_override",
                      "reviewed_at": previous.get("reviewed_at") if previous and previous.get("source") == "yaml_override"
                      and previous.get("verdict") == override["verdict"] else _ts(),
                      "reviewer": "freesurfer_qc.override"}
            print(f"[{subject}] Verdict from freesurfer_qc.override: {override['verdict']}")
        else:
            needs_review = not previous_valid or args.review_all
            if previous and not previous_valid:
                entry["previous_review"] = previous
                print(f"[{subject}] The saved verdict ({previous.get('verdict')}) was given on different "
                      "reconstruction or scalp files; it must be reviewed again.")
            if needs_review and not args.no_gui and not stop_review:
                print(f"[{subject}] Opening the review window "
                      f"({len(entry['flags'])} automatic flag(s)).")
                answer = _review_dialog(subject, subject_dir, entry, settings, previous,
                                        freeview_log=record_path.parent / "freeview_log.txt")
                if answer["action"] == "save":
                    review = {"verdict": answer["verdict"], "note": answer["note"], "source": "gui",
                              "reviewed_at": _ts(), "reviewer": getpass.getuser(),
                              "visual_check": answer.get("visual_check"), "checks": answer.get("checks", {})}
                    visual = answer.get("visual_check") or {}
                    print(f"[{subject}] Verdict: {review['verdict']}"
                          + (f" ({review['note']})" if review["note"] else "")
                          + (f"; visual check in freeview: {visual.get('result')}" if visual else ""))
                elif answer["action"] == "stop":
                    stop_review = True
                    print("Review stopped; the remaining subjects keep their current state.")
                if review is None and previous_valid:
                    review = previous
            elif previous_valid:
                review = previous
        if entry.get("status") == "ok":
            entry["review"] = review
            entry["review_status"] = "reviewed" if review else "pending"
            entry["verdict"] = review["verdict"] if review else ""
            entry["verdict_note"] = review.get("note", "") if review else ""

        record = {
            "stage": MRI_QC_STAGE, "timestamp": _ts(), "subject": subject,
            "mri_source": entry.get("mri_source", ""), "status": entry.get("status", ""),
            "status_message": entry.get("status_message", ""), "error": entry.get("error", ""),
            "subjects_dir": str(subjects_dir), "inputs": entry.get("inputs"),
            "scalp_files_status": entry.get("scalp_files_status", ""),
            "scalp_files": {key: str(path) for key, path in head_surface_paths(subjects_dir, subject).items()},
            "scalp_warnings": entry.get("scalp_warnings", []),
            "scalp_notes": entry.get("scalp_notes", []),
            "metrics": entry.get("metrics", {}), "cohort_z": entry.get("cohort_z", {}),
            "flags": entry.get("flags", []), "figures": entry.get("figures", {}),
            "review": entry.get("review"), "previous_review": entry.get("previous_review"),
            "visual_check": (entry.get("review") or {}).get("visual_check"),
            "review_status": entry.get("review_status", ""), "verdict": entry.get("verdict", ""),
            "verdict_note": entry.get("verdict_note", ""), "accepted_verdicts": list(QC_ACCEPTED),
            "rule_settings": _rule_settings(settings), "mne_version": mne.__version__,
        }
        _write_json(record_path, record)
        _write_summary(summary_path, summary_rows, _summary_row(subject, entry, record_path))
        if not args.no_gui and entry.get("review_status") == "reviewed":
            refresher.request()

    # ---- Cohort overview on the console.
    print("\n" + "=" * 78)
    print(f"{'subject':<12}{'status':<20}{'review':<10}{'verdict':<17}{'flags'}")
    for subject, entry in entries.items():
        flags = sorted({item['metric'] for item in entry.get('flags', [])})
        print(f"{subject:<12}{entry.get('status', ''):<20}{entry.get('review_status', ''):<10}"
              f"{entry.get('verdict', ''):<17}{', '.join(flags)}")
    pending = [subject for subject, entry in entries.items() if entry.get("review_status") == "pending"]
    if pending:
        print(f"\n{len(pending)} reconstruction(s) await a verdict (run without --no-gui): {', '.join(pending)}")
    print(f"\nSummary: {summary_path}")
    refresher.finish()
    print("Done.")


if __name__ == "__main__":
    main()
