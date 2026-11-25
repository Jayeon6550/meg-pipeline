# 15-kit_mri_coreg.py
# Stage 15: manual MEG-MRI coregistration in the MNE GUI, one subject at a time,
# on the anatomy prepared and reviewed by stages 13 and 14.
#
# MRI used per subject:
#   - individual reconstruction (stage 13) when stage 14 recorded a verdict of
#     pass or pass_with_note for the current reconstruction and scalp files
#     (coregistration.require_mri_qc, default true);
#   - fsaverage when the subject has no T1w and freesurfer.missing_anat is
#     fsaverage, or when the stage 14 verdict is use_fsaverage;
#   - otherwise the subject is skipped with the reason (recon incomplete,
#     verdict pending/stale, fail_needs_edit).
#
# In the GUI (the steps are printed in the console and shown in a help window
# beside the GUI, with the exact transform path and live save status):
#   individual MRI: unlock fiducials, place LPA / Nasion / RPA, lock them and
#     press "Save MRI Fid." (written to bem/<subject>-fiducials.fif);
#   fsaverage: keep the template fiducials and leave the scaling mode at None
#     (the transform file stores rotation and translation only);
#   then "Fit fiducials", "Fit ICP" (repeat until stable) and, under
#   "HEAD <> MRI Transform", "Save..." (the dialog is pre-filled with
#   <derivatives>/15-kit_mri_coreg/sub-XX/sub-XX-trans.fif), and close the GUI.
# A transform is reused (no GUI) while its provenance matches: the coreg
# instance FIF, the MRI (T1.mgz), recon-all.done, the scalp surface and the
# 11 verdict. --redo opens the GUI anyway.
#
# Quality assurance after each saved or reused transform (no decision is made
# by it): distances from every digitised head-shape point to the scalp
# (mne.dig_mri_distances; MNE notes ~2-3 mm on average for a good fit), the
# distances between the digitised fiducials and the saved MRI fiducials, and a
# 3-D figure of the scalp with the points coloured by distance and the MEG
# sensors. Results go to the provenance sidecar and coreg_summary.csv (one
# row per subject, merged across runs); the report adds cohort statistics.

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import mne
import numpy as np
import yaml
from mne.bem import get_fitting_dig
from mne.io.constants import FIFF
from mne.surface import get_head_surf
from mne.transforms import apply_trans, combine_transforms, invert_transform
from mne_bids import get_entity_vals

from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import (
    COREG_STAGE,
    completion_status,
    default_subjects_dir,
    file_identity as fs_file_identity,
    head_surface_paths,
    mri_fiducials_path,
    read_mri_qc,
    scalp_surface_status,
)
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    replace_file,
    config_copy_dir,
    BidsSelection,
    current_summary_output_paths,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

_FSAVERAGE_REQUIRED_OUTPUTS = (
    "mri/T1.mgz",
    "surf/lh.white",
    "surf/rh.white",
    "surf/lh.pial",
    "surf/rh.pial",
    "bem/fsaverage-fiducials.fif",
    "bem/fsaverage-head.fif",
    "bem/outer_skin.surf",
)

SUMMARY_FIELDS = (
    "timestamp", "subject", "mri_source", "mri_subject", "mri_qc_status", "mri_qc_verdict",
    "inst_fif", "trans_fif", "status", "action", "message", "mri_fiducials",
    "n_headshape_points", "dist_mean_mm", "dist_median_mm", "dist_p95_mm", "dist_max_mm",
    "n_points_over_5mm", "nasion_err_mm", "lpa_err_mm", "rpa_err_mm", "qa_figure",
    "mne_version", "config_snapshot", "trans_provenance",
)


def _resolve_config_path(value, relative_to):
    if value in (None, ""):
        return None
    path = Path(os.path.expandvars(os.path.expanduser(str(value))))
    if not path.is_absolute():
        path = relative_to / path
    return path.resolve()


def _fsaverage_status(subjects_dir):
    """Check that MNE can read the template from this machine."""
    template_dir = subjects_dir / "fsaverage"
    issues = []
    for relative_path in _FSAVERAGE_REQUIRED_OUTPUTS:
        output = template_dir / relative_path
        try:
            valid = output.is_file() and output.stat().st_size > 0
        except OSError:
            valid = False
        if not valid:
            issues.append(f"missing or inaccessible {relative_path}")
    return not issues, "; ".join(issues)


def _transform_status(path):
    """Require a nonempty participant transform that MNE can read."""
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False, "file is missing or empty"
        mne.read_trans(str(path))
    except Exception as exc:
        return False, f"MNE cannot read the transform: {exc}"
    return True, "readable head-to-MRI transform"


def _file_identity(path, *, hash_content=False):
    """Record enough file identity to invalidate stale coregistration inputs."""
    path = Path(path)
    if not path.is_file():
        return None
    stat = path.stat()
    identity = {
        "path": str(path.resolve()),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }
    if hash_content:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        identity["sha256"] = digest.hexdigest()
    return identity


def _read_sidecar(sidecar_path):
    try:
        saved = json.loads(sidecar_path.read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def _matching_transform_provenance(saved, inputs, transform_identity):
    if transform_identity is None:
        return False
    return saved.get("inputs") == inputs and saved.get("transform") == transform_identity


def _write_sidecar(sidecar_path, payload):
    temporary = sidecar_path.with_name(f"{sidecar_path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        replace_file(temporary, sidecar_path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def _temporary_subjects_dir_env(subjects_dir):
    """Set SUBJECTS_DIR for MNE calls without changing the user's config."""
    previous = os.environ.get("SUBJECTS_DIR")
    os.environ["SUBJECTS_DIR"] = str(subjects_dir)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("SUBJECTS_DIR", None)
        else:
            os.environ["SUBJECTS_DIR"] = previous


def _coreg_steps(sub, mri_subject, use_fsaverage, trans_path, fid_path):
    """Ordered (title, detail) steps for the coregistration GUI of one subject."""
    if use_fsaverage:
        anatomy = [(
            "Template MRI (fsaverage)",
            "Keep the template fiducials: do not press 'Save MRI Fid.' and do not save a scaled "
            "subject. Leave 'Scaling Mode' at None: the transform file stores rotation and "
            "translation only, so a scaled fit would not be used downstream.",
        )]
    else:
        state = "found and loaded" if fid_path.is_file() else "not saved yet (MNE estimated them)"
        anatomy = [
            (
                "Place the MRI fiducials",
                f"MRI fiducials for {mri_subject}: {state}. In 'MRI Fiducials', untick 'Lock fiducials', "
                "pick LPA, Nasion and RPA in turn and click on the scalp at the landmark used during "
                "head digitisation (LPA and RPA in front of the ears, Nasion at the bridge of the "
                "nose). Rotate and zoom to check each point.",
            ),
            (
                "Lock and save the fiducials",
                f"Tick 'Lock fiducials', then press 'Save MRI Fid.'. It writes {fid_path}. "
                "Fitting stays disabled while the fiducials are unlocked.",
            ),
        ]
    fitting = [
        (
            "Fit the head shape",
            "In 'Fit', press 'Fit fiducials', then 'Fit ICP'; press 'Fit ICP' again until the "
            "parameters stop changing. Optional: set 'Omit Distance (mm)' (e.g. 10) and press 'Omit' "
            "to drop stray points far from the scalp, then 'Fit ICP' again. Omit as few as possible.",
        ),
        (
            "Check the fit",
            "Most head-shape points should touch the scalp (the status bar shows the mean distance; "
            "a few mm is good), the nose and ears should line up, and the MEG helmet should surround "
            "the head without crossing it.",
        ),
        (
            "Save the head-to-MRI transform",
            f"Under 'HEAD <> MRI Transform' press 'Save...'. The file name is pre-filled; keep it: "
            f"{trans_path}",
        ),
        (
            "Close the GUI window",
            "The pipeline then checks the transform, computes the fit quality (distances and "
            "fiducial errors), writes the provenance file and the summary row, and moves to the next subject.",
        ),
    ]
    return anatomy + fitting


def _print_coreg_steps(sub, steps):
    print(f"\n--- Coregistration steps for sub-{sub} (also shown in the help window) ---")
    for index, (title, detail) in enumerate(steps, 1):
        print(f"{index}. {title}: {detail}")
    print("---")


def _show_coreg_help(parent, sub, steps, trans_path, fid_path, use_fsaverage):
    """Non-modal help window beside the coregistration GUI, with live save status."""
    from html import escape

    from qtpy import QtCore, QtGui, QtWidgets

    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle(f"Coregistration help: sub-{sub}")
    dialog.setModal(False)
    layout = QtWidgets.QVBoxLayout(dialog)
    items = "".join(f"<li><b>{escape(title)}</b><br>{escape(detail)}</li>" for title, detail in steps)
    browser = QtWidgets.QTextBrowser(dialog)
    browser.setHtml(f"<h3>sub-{sub}: MEG-MRI coregistration</h3><ol>{items}</ol>")
    layout.addWidget(browser)

    status = QtWidgets.QLabel(dialog)
    status.setTextFormat(QtCore.Qt.RichText)
    layout.addWidget(status)

    row = QtWidgets.QHBoxLayout()
    copy_button = QtWidgets.QPushButton("Copy transform path", dialog)
    copy_button.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(str(trans_path)))
    row.addWidget(copy_button)
    row.addStretch(1)
    layout.addLayout(row)

    def _mtime(path):
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return None

    start = {"trans": _mtime(trans_path), "fid": _mtime(fid_path)}

    def _refresh():
        trans_now, fid_now = _mtime(trans_path), _mtime(fid_path)
        if trans_now is None:
            trans_text = "<span style='color:#b00'>transform: not saved yet</span>"
        elif trans_now != start["trans"]:
            trans_text = "<span style='color:#070'>transform: saved in this session</span>"
        else:
            trans_text = "transform: an earlier file exists (save again to replace it)"
        if use_fsaverage:
            fid_text = "fiducials: template"
        elif fid_now is None:
            fid_text = "<span style='color:#b00'>MRI fiducials: not saved</span>"
        elif fid_now != start["fid"]:
            fid_text = "<span style='color:#070'>MRI fiducials: saved in this session</span>"
        else:
            fid_text = "MRI fiducials: saved earlier"
        status.setText(f"{trans_text}<br>{fid_text}")

    _refresh()
    timer = QtCore.QTimer(dialog)
    timer.timeout.connect(_refresh)
    timer.start(1000)

    dialog.resize(460, 620)
    try:
        geometry = parent.frameGeometry()
        screen = QtGui.QGuiApplication.screenAt(geometry.center()) or QtGui.QGuiApplication.primaryScreen()
        available = screen.availableGeometry()
        x = min(geometry.right() + 8, available.right() - dialog.width())
        dialog.move(max(available.left(), x), max(available.top(), geometry.top()))
    except Exception:  # placement is cosmetic
        pass
    dialog.show()
    return dialog


@contextmanager
def _prefilled_transform_dialogs(trans_path):
    """Pre-fill the GUI's transform Save/Load dialogs with the pipeline's file name.

    MNE's coregistration GUI opens its file dialogs next to the MEG file with an
    empty name; the file name the pipeline reads is put in instead (Qt selects
    it when the directory argument is a file path).
    """
    try:
        from mne.viz.backends import _qt as qt_backend
        original = qt_backend.QFileDialog
    except Exception as exc:  # GUI still works, only without the pre-filled name
        print(f"(Could not pre-fill the transform file name: {exc})")
        yield
        return
    target = str(trans_path)

    def _with_target(kwargs, must_exist):
        if "trans" in str(kwargs.get("filter") or "") and (not must_exist or Path(target).is_file()):
            kwargs["directory"] = target
        return kwargs

    class _PrefilledFileDialog(original):
        @staticmethod
        def getSaveFileName(*args, **kwargs):
            return original.getSaveFileName(*args, **_with_target(kwargs, must_exist=False))

        @staticmethod
        def getOpenFileName(*args, **kwargs):
            return original.getOpenFileName(*args, **_with_target(kwargs, must_exist=True))

    qt_backend.QFileDialog = _PrefilledFileDialog
    try:
        yield
    finally:
        qt_backend.QFileDialog = original


def _run_coreg_gui(coreg_kwargs, sub, steps, trans_path, fid_path, use_fsaverage):
    """Open the MNE coregistration GUI with the help window; return when it closes."""
    _print_coreg_steps(sub, steps)
    with _prefilled_transform_dialogs(trans_path):
        ui = mne.gui.coregistration(**{**coreg_kwargs, "block": False})
        renderer = getattr(ui, "_renderer", None)
        window = getattr(getattr(renderer, "plotter", None), "app_window", None)
        if getattr(renderer, "_kind", None) != "qt" or window is None:
            # Non-Qt backend: no help window; block the way MNE does.
            if window is not None:
                from mne.viz.backends._utils import _qt_block
                _qt_block(window)
            return
        help_window = None
        try:
            help_window = _show_coreg_help(window, sub, steps, trans_path, fid_path, use_fsaverage)
        except Exception as exc:  # the console steps above remain
            print(f"(Help window unavailable: {exc})")
        from mne.viz.backends._utils import _qt_block
        try:
            _qt_block(window)
        finally:
            if help_window is not None:
                help_window.close()
                help_window.deleteLater()


def _remove_staging_dir(staging_dir, subjects_dir):
    """Remove only the temporary download directory created beside fsaverage."""
    if staging_dir is None or not staging_dir.exists():
        return
    resolved_parent = subjects_dir.resolve()
    resolved_staging = staging_dir.resolve()
    if resolved_staging.parent != resolved_parent or not staging_dir.name.startswith(".fsaverage-staging-"):
        raise RuntimeError(f"Refusing to remove unexpected fsaverage staging path: {staging_dir}")
    shutil.rmtree(staging_dir)


def _ensure_fsaverage(fs_subjects_dir, template_subjects_dir):
    """Find or install a template for the MNE GUI without changing FreeSurfer."""
    ready, fs_issues = _fsaverage_status(fs_subjects_dir)
    if ready:
        return fs_subjects_dir / "fsaverage"

    ready, template_issues = _fsaverage_status(template_subjects_dir)
    if ready:
        return template_subjects_dir / "fsaverage"

    template_subjects_dir.mkdir(parents=True, exist_ok=True)
    template_dir = template_subjects_dir / "fsaverage"
    staging_dir = Path(tempfile.mkdtemp(prefix=".fsaverage-staging-", dir=template_subjects_dir))
    backup_dir = None
    try:
        print(
            "No complete fsaverage is accessible to MNE on this machine "
            f"(FreeSurfer copy: {fs_issues}; stage 15 copy: {template_issues}). "
            f"Fetching a separate copy under {template_subjects_dir}..."
        )
        with _temporary_subjects_dir_env(staging_dir):
            mne.datasets.fetch_fsaverage(subjects_dir=str(staging_dir))
        staged_template = staging_dir / "fsaverage"
        staged_ready, staged_issues = _fsaverage_status(staging_dir)
        if not staged_ready:
            raise RuntimeError(f"Downloaded fsaverage is incomplete: {staged_issues}")

        # Preserve any incomplete stage 15 copy. Leave the FreeSurfer subjects
        # directory, including a WSL-only fsaverage link, untouched.
        if os.path.lexists(template_dir):
            suffix = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup_dir = template_subjects_dir / f"fsaverage.backup-{suffix}-{uuid4().hex[:8]}"
            template_dir.rename(backup_dir)
        try:
            staged_template.rename(template_dir)
            installed_ready, installed_issues = _fsaverage_status(template_subjects_dir)
            if not installed_ready:
                raise RuntimeError(f"Installed fsaverage is inaccessible: {installed_issues}")
        except Exception:
            try:
                if os.path.lexists(template_dir):
                    template_dir.rename(staged_template)
                if backup_dir is not None:
                    backup_dir.rename(template_dir)
            except OSError as restore_error:
                raise RuntimeError(
                    f"Could not restore the previous fsaverage entry at {backup_dir} "
                    f"after installation failed: {restore_error}"
                ) from restore_error
            raise

        print(f"Installed fsaverage at {template_dir}")
        if backup_dir is not None:
            print(f"Preserved the previous fsaverage entry at {backup_dir}")
        return template_dir
    finally:
        try:
            _remove_staging_dir(staging_dir, template_subjects_dir)
        except OSError as cleanup_error:
            print(f"WARNING: Could not remove fsaverage staging directory {staging_dir}: {cleanup_error}")


# -------------------------------
# Coregistration QA (information only)
# -------------------------------
def _coreg_qa(inst_path, trans_path, mri_subject, gui_subjects_dir, figure_path, save_plots):
    """Head-shape-to-scalp distances, fiducial errors and an off-screen 3-D figure."""
    info = mne.io.read_info(str(inst_path), verbose=False)
    trans = mne.read_trans(str(trans_path))
    if trans["from"] == FIFF.FIFFV_COORD_MRI:
        trans = invert_transform(trans)  # head -> MRI
    distances = mne.dig_mri_distances(
        info, trans, mri_subject, subjects_dir=str(gui_subjects_dir),
        dig_kinds="auto", exclude_frontal=False, on_defects="warn", verbose=False,
    ) * 1000.0
    qa = {
        "n_headshape_points": int(len(distances)),
        "dist_mean_mm": float(np.mean(distances)),
        "dist_median_mm": float(np.median(distances)),
        "dist_p95_mm": float(np.percentile(distances, 95)),
        "dist_max_mm": float(np.max(distances)),
        "n_points_over_5mm": int(np.sum(distances > 5.0)),
    }
    # Digitised fiducials (head) -> MRI, against the MRI fiducials file.
    fid_file = mri_fiducials_path(gui_subjects_dir, mri_subject)
    names = {1: "lpa", 2: "nasion", 3: "rpa"}
    if fid_file.is_file():
        try:
            mri_fids, _ = mne.io.read_fiducials(str(fid_file))
            mri_points = {names.get(int(item["ident"])): np.asarray(item["r"]) for item in mri_fids}
            for item in info["dig"] or []:
                if int(item["kind"]) == FIFF.FIFFV_POINT_CARDINAL:
                    name = names.get(int(item["ident"]))
                    if name in mri_points:
                        in_mri = apply_trans(trans, np.asarray(item["r"]))
                        qa[f"{name}_err_mm"] = float(np.linalg.norm(in_mri - mri_points[name]) * 1000.0)
        except Exception as exc:
            qa["fiducial_error"] = f"{type(exc).__name__}: {exc}"
    if save_plots:
        try:
            qa["qa_figure"] = str(_coreg_figure(info, trans, mri_subject, gui_subjects_dir, figure_path))
        except Exception as exc:
            qa["qa_figure_error"] = f"{type(exc).__name__}: {exc}"
            print(f"  QA figure skipped ({qa['qa_figure_error']})")
    return qa


def _coreg_figure(info, head_to_mri, mri_subject, subjects_dir, figure_path):
    import pyvista as pv

    head = get_head_surf(mri_subject, ("head-dense", "head", "bem"), subjects_dir=str(subjects_dir),
                         on_defects="warn", verbose=False)
    faces = np.hstack([np.full((len(head["tris"]), 1), 3), head["tris"]]).astype(np.int64).ravel()
    scalp = pv.PolyData(head["rr"] * 1000.0, faces)
    points = apply_trans(head_to_mri, get_fitting_dig(info, "auto", exclude_frontal=False))
    distances = mne.dig_mri_distances(info, invert_transform(head_to_mri), mri_subject,
                                      subjects_dir=str(subjects_dir), on_defects="warn", verbose=False) * 1000.0
    cloud = pv.PolyData(points * 1000.0)
    cloud["distance (mm)"] = distances
    sensors = None
    picks = mne.pick_types(info, meg=True, ref_meg=False, exclude=[])
    if len(picks) and info.get("dev_head_t") is not None:
        device = np.array([info["chs"][pick]["loc"][:3] for pick in picks])
        to_mri = combine_transforms(info["dev_head_t"], head_to_mri, "meg", "mri")
        sensors = pv.PolyData(apply_trans(to_mri, device) * 1000.0)
    plotter = pv.Plotter(off_screen=True, shape=(2, 2), window_size=(1300, 1100), border=False)
    views = (("front", (0, 1, 0), (0, 0, 1)), ("left", (-1, 0, 0), (0, 0, 1)),
             ("right", (1, 0, 0), (0, 0, 1)), ("top", (0, 0, 1), (0, 1, 0)))
    for index, (name, vector, up) in enumerate(views):
        plotter.subplot(index // 2, index % 2)
        plotter.add_mesh(scalp, color="#f2c9a0", opacity=0.9, smooth_shading=True)
        plotter.add_mesh(cloud, scalars="distance (mm)", cmap="viridis", clim=(0, 10), point_size=5,
                         render_points_as_spheres=True, show_scalar_bar=index == 0)
        if sensors is not None:
            plotter.add_mesh(sensors, color="#4060ff", point_size=4, render_points_as_spheres=True)
        plotter.view_vector(vector, viewup=up)
        plotter.add_text(f"{mri_subject} {name}", font_size=10)
    figure_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = figure_path.with_name(figure_path.stem + ".pending.png")
    plotter.screenshot(str(temporary))
    plotter.close()
    replace_file(temporary, figure_path)
    return figure_path


# -------------------------------
# Summary (one row per subject, merged across runs)
# -------------------------------
def _load_summary(path):
    if not path.is_file():
        return {}
    with path.open("r", encoding="utf-8", newline="") as stream:
        return {row.get("subject", ""): row for row in csv.DictReader(stream)}


def _write_summary(path, rows):
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(SUMMARY_FIELDS), extrasaction="ignore")
        writer.writeheader()
        for subject in sorted(rows):
            writer.writerow(rows[subject])
    replace_file(temporary, path)


def main():
    parser = argparse.ArgumentParser(
        description="Stage 15: manual MEG-MRI coregistration (MNE GUI) on the stage 13/14 anatomy."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    parser.add_argument("--redo", action="store_true",
                        help="Open the GUI even for subjects whose transform is verified (it is preloaded).")
    parser.add_argument("--qa-only", action="store_true",
                        help="Never open the GUI; recompute QA and figures for verified transforms.")
    parser.add_argument("--no-plots", action="store_true", help="Skip the QA figures.")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        CFG = yaml.safe_load(f) or {}
    print(f"Loaded config from: {config_path.resolve()}")

    # Resolve dataset root
    proj_cfg = CFG.get("project", {}) or {}
    root_override = proj_cfg.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = config_path.resolve().parent / root
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    root = root.resolve()

    project_name = proj_cfg["name"]
    bids_root = root / project_name
    print(f"Resolved BIDS root: {bids_root}")

    # Same FreeSurfer directory as stages 13 and 14.
    fs_cfg = CFG.get("freesurfer", {}) or {}
    missing_anat_policy = str(fs_cfg.get("missing_anat") or "fsaverage").strip().lower()
    if missing_anat_policy not in {"error", "fsaverage"}:
        raise ValueError("freesurfer.missing_anat must be 'error' or 'fsaverage'")
    coreg_cfg = CFG.get("coregistration", {}) or {}
    require_mri_qc = str(coreg_cfg.get("require_mri_qc", True)).strip().lower() not in {"0", "false", "no", "off"}
    save_plots = str(coreg_cfg.get("save_plots", True)).strip().lower() not in {"0", "false", "no", "off"} \
        and not args.no_plots
    subjects_dir_value = (
        fs_cfg.get("subjects_dir")
        or coreg_cfg.get("subjects_dir")  # Legacy config location.
        or os.environ.get("FREESURFER_SUBJECTS_DIR")
    )
    subjects_dir = _resolve_config_path(subjects_dir_value, bids_root)
    if subjects_dir is None:
        subjects_dir = default_subjects_dir(bids_root)
    stage_root = bids_root / "derivatives" / COREG_STAGE
    template_subjects_dir = stage_root / "subjects"
    print(f"Using SUBJECTS_DIR: {subjects_dir}")
    print(f"Stage 14 verdict required for individual MRIs: {require_mri_qc}")

    # Subjects: empty include => ALL
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])

    all_subjects = get_entity_vals(str(bids_root), entity_key="subject")
    subjects = sorted(s for s in (include or all_subjects) if s not in exclude)

    # Optional selections
    selection = BidsSelection.from_config(CFG)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    # Use the automatic/manual step-2 derivative selected by this config.
    previous_step_root = resolve_kit2fiff_derivative_root(bids_root, CFG)
    if not previous_step_root.exists():
        raise FileNotFoundError(
            f"KIT-to-FIFF derivatives not found: {previous_step_root}"
        )
    current_step2_outputs = current_summary_output_paths(
        previous_step_root, "kit2fiff_summary.csv", "fif_out"
    )

    stage_root.mkdir(parents=True, exist_ok=True)
    config_snapshot = config_copy_dir(stage_root) / (
        "config_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "_" + uuid4().hex[:8] + ".yml"
    )
    shutil.copy2(config_path, config_snapshot)
    summary_path = stage_root / "coreg_summary.csv"
    summary_rows = _load_summary(summary_path)
    incomplete_coregs = []
    for sub in subjects:
        print(f"\nProcessing sub-{sub}...")
        trans_path = stage_root / f"sub-{sub}" / f"sub-{sub}-trans.fif"
        sidecar_path = trans_path.with_suffix(".json")
        figure_path = stage_root / f"sub-{sub}" / "figures" / f"sub-{sub}_desc-coregqa.png"
        row = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "subject": sub,
            "mri_source": "",
            "mri_subject": "",
            "inst_fif": "",
            "trans_fif": str(trans_path),
            "status": "incomplete",
            "action": "",
            "message": "",
            "mne_version": mne.__version__,
            "config_snapshot": str(config_snapshot),
            "trans_provenance": str(sidecar_path),
        }

        def skip(message, status="incomplete"):
            print(message)
            incomplete_coregs.append(message)
            row["status"] = status
            row["message"] = message
            summary_rows[sub] = row
            _write_summary(summary_path, summary_rows)

        bids_subject_dir = bids_root / f"sub-{sub}"
        t1_files = sorted({
            *bids_subject_dir.glob("anat/*_T1w.nii"),
            *bids_subject_dir.glob("anat/*_T1w.nii.gz"),
            *bids_subject_dir.glob("ses-*/anat/*_T1w.nii"),
            *bids_subject_dir.glob("ses-*/anat/*_T1w.nii.gz"),
        })
        fs_subject_dir = subjects_dir / f"sub-{sub}"
        reconstruction_complete, completion_message = completion_status(fs_subject_dir)

        # ---- Which MRI: individual (QC-approved), fsaverage, or none.
        qc = {"status": "not_required", "verdict": ""}
        if t1_files or reconstruction_complete:
            if not reconstruction_complete:
                skip(f"sub-{sub}: FreeSurfer reconstruction is incomplete or unverified "
                     f"({completion_message}). Complete stage 13 first.")
                continue
            if require_mri_qc:
                qc = read_mri_qc(bids_root, subjects_dir, f"sub-{sub}")
                row["mri_qc_status"], row["mri_qc_verdict"] = qc["status"], qc["verdict"]
                if qc["status"] != "reviewed":
                    reason = {
                        "no_record": "stage 14 has not checked this reconstruction",
                        "pending": "the stage 14 verdict is still pending",
                        "stale": "the stage 14 verdict was given on different reconstruction or scalp files",
                    }.get(qc["status"], qc["status"])
                    skip(f"sub-{sub}: {reason}. Run 14-freesurfer_qc.py and record a verdict.")
                    continue
                if qc["verdict"] == "fail_needs_edit":
                    skip(f"sub-{sub}: stage 14 verdict is fail_needs_edit ({qc['note']}). Fix the "
                         "reconstruction (stage 13), review it again in stage 14, then coregister.", status="blocked")
                    continue
            use_fsaverage = qc["verdict"] == "use_fsaverage"
        elif missing_anat_policy == "fsaverage":
            use_fsaverage = True
        else:
            skip(f"sub-{sub}: no T1w image and freesurfer.missing_anat is 'error'.")
            continue

        if not use_fsaverage:
            scalp_ok, scalp_message = scalp_surface_status(fs_subject_dir)
            dense = head_surface_paths(subjects_dir, f"sub-{sub}")["dense"]
            if not scalp_ok:
                skip(f"sub-{sub}: {scalp_message}")
                continue
            if not dense.is_file():
                skip(f"sub-{sub}: {dense.name} is missing; run 14-freesurfer_qc.py to build the MNE scalp surfaces.")
                continue

        # Find a converted FIF to use as ``inst`` in the selected derivative.
        subject_root = previous_step_root / f"sub-{sub}"
        fif_files = (
            sorted(
                path for path in subject_root.rglob("*.fif")
                if not path.stem.rsplit("-", 1)[-1].isdigit()
                and selection.matches(path)
                and (current_step2_outputs is None or path.resolve() in current_step2_outputs)
            )
            if subject_root.exists() else []
        )
        if not fif_files:
            skip(f"No selected .fif files found for sub-{sub} in {previous_step_root}.")
            continue
        selected_sessions = {
            parse_bids_entities_from_name(path).get("session")
            for path in fif_files
        }
        if len(selected_sessions) > 1:
            skip(f"Multiple MEG sessions are selected for sub-{sub}; set "
                 "bids_selection.sessions to choose the coregistration instance.")
            continue
        if len(fif_files) > 1:
            print(
                f"WARNING: {len(fif_files)} FIF files match sub-{sub}; using "
                f"the first ({fif_files[0].name}) as the coregistration instance."
            )
        inst_path = fif_files[0]
        row["inst_fif"] = str(inst_path)
        print(f"Using instance file: {inst_path}")

        try:
            if use_fsaverage:
                template_path = _ensure_fsaverage(subjects_dir, template_subjects_dir)
                mri_subject = "fsaverage"
                gui_subjects_dir = template_path.parent
                mri_image = template_path / "mri" / "T1.mgz"
                head_surface = template_path / "bem" / "fsaverage-head.fif"
                recon_done = None
                row["mri_source"] = "fsaverage"
            else:
                mri_subject = f"sub-{sub}"
                gui_subjects_dir = subjects_dir
                mri_image = fs_subject_dir / "mri" / "T1.mgz"
                head_surface = head_surface_paths(subjects_dir, mri_subject)["dense"]
                recon_done = fs_subject_dir / "scripts" / "recon-all.done"
                row["mri_source"] = "individual"
            row["mri_subject"] = mri_subject
            trans_path.parent.mkdir(parents=True, exist_ok=True)

            def current_inputs():
                return {
                    "inst_fif": _file_identity(inst_path),
                    "mri_subject": mri_subject,
                    "mri_image": _file_identity(mri_image),
                    "head_surface": _file_identity(head_surface),
                    "recon_done": _file_identity(recon_done) if recon_done else None,
                    "mri_qc": {"verdict": qc.get("verdict", ""),
                               "reviewed_at": ((qc.get("record") or {}).get("review") or {}).get("reviewed_at", "")},
                    "source_t1w": [_file_identity(path) for path in t1_files],
                }

            inputs = current_inputs()
            saved = _read_sidecar(sidecar_path)
            before_transform = _file_identity(trans_path, hash_content=True)
            existing_ready, existing_issue = _transform_status(trans_path)
            verified = existing_ready and _matching_transform_provenance(saved, inputs, before_transform)
            open_gui = not args.qa_only and (args.redo or not verified)

            if open_gui:
                gui_fid_path = mri_fiducials_path(gui_subjects_dir, mri_subject)
                if use_fsaverage:
                    print(
                        f"sub-{sub} uses fsaverage ({'stage 14 verdict' if qc['verdict'] == 'use_fsaverage' else 'no T1w MRI'}). "
                        "Fit this participant's digitised head to the template without scaling; "
                        "keep the template fiducials and do not overwrite fsaverage files."
                    )
                else:
                    print(f"MRI: {mri_subject}.")
                print(f"Save the head-MRI transform as: {trans_path}")
                coreg_kwargs = {
                    "inst": str(inst_path),
                    "subject": mri_subject,
                    "subjects_dir": str(gui_subjects_dir),
                }
                if existing_ready and (verified or args.redo):
                    coreg_kwargs["trans"] = str(trans_path)
                elif os.path.lexists(trans_path):
                    print(
                        f"WARNING: Existing transform at {trans_path} cannot be reused "
                        f"({existing_issue if not existing_ready else 'input provenance changed or is missing'}). "
                        "Save a new transform in the GUI."
                    )
                steps = _coreg_steps(sub, mri_subject, use_fsaverage, trans_path, gui_fid_path)
                with _temporary_subjects_dir_env(gui_subjects_dir):
                    _run_coreg_gui(coreg_kwargs, sub, steps, trans_path, gui_fid_path, use_fsaverage)
                print(f"Coregistration GUI closed for sub-{sub}.")
                saved_ready, saved_issue = _transform_status(trans_path)
                after_transform = _file_identity(trans_path, hash_content=True)
                if not saved_ready:
                    skip(f"sub-{sub}: participant transform at {trans_path} is incomplete ({saved_issue}). "
                         "Save it under exactly that name (the GUI's Save dialog is pre-filled) and rerun.")
                    continue
                if current_inputs() != inputs:
                    skip(f"sub-{sub}: coregistration inputs changed while the GUI was open")
                    continue
                if after_transform == before_transform and not verified:
                    skip(f"sub-{sub}: existing transform was unchanged and its input provenance "
                         "does not match; save a new transform")
                    continue
                row["action"] = "gui_saved" if after_transform != before_transform else "gui_kept"
            elif verified:
                after_transform = before_transform
                row["action"] = "qa_only" if args.qa_only else "reused"
                print("Verified transform with matching provenance; not opening the GUI (use --redo to adjust).")
            else:
                skip(f"sub-{sub}: no verified transform ({existing_issue if not existing_ready else 'provenance changed'}); "
                     "run without --qa-only to coregister.")
                continue

            # MRI fiducials used (individual MRI only).
            fid_path = mri_fiducials_path(gui_subjects_dir, mri_subject)
            if use_fsaverage:
                row["mri_fiducials"] = "template"
            else:
                row["mri_fiducials"] = "saved" if fid_path.is_file() else "estimated (not saved)"

            # QA (recomputed when the transform or its inputs changed, or on request).
            previous_qa = saved.get("qa") if isinstance(saved.get("qa"), dict) else None
            qa_valid = (
                previous_qa and saved.get("transform") == after_transform and saved.get("inputs") == inputs
                and (not save_plots or Path(previous_qa.get("qa_figure", "")).is_file())
            )
            if qa_valid and not args.qa_only:
                qa = previous_qa
            else:
                print("Computing coregistration QA...")
                qa = _coreg_qa(inst_path, trans_path, mri_subject, gui_subjects_dir, figure_path, save_plots)
            print(
                f"  head shape to scalp: median {qa['dist_median_mm']:.1f} mm, 95th pct "
                f"{qa['dist_p95_mm']:.1f} mm, max {qa['dist_max_mm']:.1f} mm "
                f"({qa['n_headshape_points']} points, {qa['n_points_over_5mm']} > 5 mm)"
            )
            for name in ("nasion", "lpa", "rpa"):
                if f"{name}_err_mm" in qa:
                    print(f"  {name}: {qa[f'{name}_err_mm']:.1f} mm from the MRI fiducial")
            _write_sidecar(sidecar_path, {
                "inputs": inputs,
                "transform": after_transform,
                "mri_fiducials": fs_file_identity(fid_path),
                "mri_qc": {"status": qc.get("status"), "verdict": qc.get("verdict"), "note": qc.get("note", "")},
                "qa": qa,
                "saved_at_utc": (saved.get("saved_at_utc") if row["action"] in {"reused", "qa_only", "gui_kept"}
                                 and saved.get("saved_at_utc") else
                                 datetime.now(timezone.utc).isoformat(timespec="seconds")),
                "mne_version": mne.__version__,
            })
            row.update({key: value for key, value in qa.items() if key in SUMMARY_FIELDS})
            row["status"] = "complete"
            row["message"] = {
                "gui_saved": "saved new transform with matching input provenance",
                "gui_kept": "reviewed in the GUI; verified transform kept",
                "reused": "reused verified transform with matching input provenance",
                "qa_only": "QA recomputed for the verified transform",
            }[row["action"]]
        except Exception as e:
            message = f"Error in coregistration for sub-{sub}: {type(e).__name__}: {e}"
            print(message)
            incomplete_coregs.append(message)
            row["status"] = "failed"
            row["message"] = message
        summary_rows[sub] = row
        _write_summary(summary_path, summary_rows)

    _write_summary(summary_path, summary_rows)
    print(f"\nWrote coregistration summary: {summary_path}")
    done = [row for row in summary_rows.values() if row.get("status") == "complete" and row.get("dist_median_mm")]
    if done:
        medians = np.array([float(row["dist_median_mm"]) for row in done])
        print(f"Cohort head-shape-to-scalp median distance: {medians.mean():.2f} +/- {medians.std(ddof=1) if len(medians) > 1 else 0:.2f} mm "
              f"(mean +/- SD over {len(medians)} subject(s))")
    render_pipeline_report(CFG, config_path, Path(__file__).stem)
    if incomplete_coregs:
        raise RuntimeError(
            "Coregistration incomplete for:\n" + "\n".join(incomplete_coregs)
        )
    print("\nFinished the coregistration pass.")


if __name__ == "__main__":
    main()
