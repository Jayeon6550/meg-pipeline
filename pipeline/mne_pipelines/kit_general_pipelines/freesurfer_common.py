"""Shared FreeSurfer conventions for stages 10, 11 and 8.

Standard library only. Stage 10 runs inside WSL/Linux where neither MNE nor
the pipeline package is installed, so it loads this file by path; stages 11
and 12 import it normally.

Stage order (anatomy first, coregistration last):
    7    10-freesurfer_reconstruction.py  recon-all + mkheadsurf scalp (Linux/WSL)
    11  11-freesurfer_qc.py            reconstruction QC, human verdict (Windows/MNE)
    8    12-kit_mri_coreg.py              manual MEG-MRI coregistration (Windows/MNE)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

RECON_STAGE = "10-freesurfer_reconstruction"
MRI_QC_STAGE = "11-freesurfer_qc"
MRI_QC_DESC = "reconqc"
COREG_STAGE = "12-kit_mri_coreg"
# Folder names used before the 2026-10-07 and 2026-10-20 renumberings (read-only fallbacks).
LEGACY_RECON_STAGES = ("7-freesurfer_reconstruction", "8-freesurfer_reconstruction_script")
LEGACY_COREG_STAGES = ("8-kit_mri_coreg", "7-kit_mri_coreg")

# mkheadsurf intensity threshold; 20 is MNE's make_scalp_surfaces default.
SCALP_THRESHOLD_DEFAULT = 20

# QC verdicts a reviewer can give in stage 11.
QC_VERDICTS = ("pass", "pass_with_note", "fail_needs_edit", "use_fsaverage")
QC_ACCEPTED = ("pass", "pass_with_note")

SUCCESS_RE = re.compile(r"recon-all.*(?:finished without error|exited without errors)", re.I)
RECON_TERMINAL_RE = re.compile(
    r"recon-all.*(?:exited with ERRORS|finished without error|exited without errors)", re.I
)
REQUIRED_OUTPUTS = (
    "mri/orig/001.mgz",
    "mri/T1.mgz",
    "mri/brain.mgz",
    "mri/aseg.mgz",
    "surf/lh.white",
    "surf/rh.white",
    "surf/lh.pial",
    "surf/rh.pial",
    "label/lh.aparc.annot",
    "label/rh.aparc.annot",
    "stats/aseg.stats",
)


def default_subjects_dir(bids_root: str | Path) -> Path:
    """FreeSurfer SUBJECTS_DIR when the config leaves it null.

    Uses ``derivatives/10-freesurfer_reconstruction/subjects``; a dataset
    reconstructed before the renumbering keeps working from the legacy folder
    as long as the new one does not exist yet.
    """
    derivatives = Path(bids_root) / "derivatives"
    current = derivatives / RECON_STAGE / "subjects"
    if current.exists():
        return current
    for legacy in LEGACY_RECON_STAGES:
        candidate = derivatives / legacy / "subjects"
        if candidate.exists():
            return candidate
    return current


def _nonempty_file(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def completion_status(subject_dir: str | Path) -> tuple[bool, str]:
    """recon-all completion evidence: done marker, success log line, outputs."""
    subject_dir = Path(subject_dir)
    scripts = subject_dir / "scripts"
    issues: list[str] = []
    if not (scripts / "recon-all.done").is_file():
        issues.append("missing scripts/recon-all.done")
    if (scripts / "recon-all.error").exists():
        issues.append("scripts/recon-all.error exists")
    try:
        lines = (scripts / "recon-all.log").read_text(
            encoding="utf-8", errors="replace"
        ).splitlines()[-100:]
    except OSError:
        lines = []
    last_terminal = next((line for line in reversed(lines) if RECON_TERMINAL_RE.search(line)), None)
    if last_terminal is None or not SUCCESS_RE.search(last_terminal):
        issues.append("latest recon-all terminal log line is not successful")
    for relative in REQUIRED_OUTPUTS:
        if not _nonempty_file(subject_dir / relative):
            issues.append(f"missing or empty {relative}")
    if issues:
        return False, "; ".join(issues)
    return True, "done marker, successful final log line, no error marker, and all required outputs verified"


def seghead_path(subject_dir: str | Path) -> Path:
    """Dense scalp surface written by FreeSurfer's mkheadsurf."""
    return Path(subject_dir) / "surf" / "lh.seghead"


def scalp_surface_status(subject_dir: str | Path) -> tuple[bool, str]:
    """True when lh.seghead exists and is not older than mri/T1.mgz."""
    subject_dir = Path(subject_dir)
    seghead = seghead_path(subject_dir)
    t1 = subject_dir / "mri" / "T1.mgz"
    if not _nonempty_file(seghead):
        return False, "surf/lh.seghead missing (run stage 10 to create the scalp surface)"
    try:
        if t1.is_file() and seghead.stat().st_mtime < t1.stat().st_mtime:
            return False, "surf/lh.seghead is older than mri/T1.mgz (rerun stage 10)"
    except OSError as exc:
        return False, f"cannot stat scalp surface: {exc}"
    return True, "surf/lh.seghead present and newer than mri/T1.mgz"


def head_surface_paths(subjects_dir: str | Path, subject: str) -> dict[str, Path]:
    """MNE scalp tessellations written by make_scalp_surfaces (stage 11)."""
    bem = Path(subjects_dir) / subject / "bem"
    return {level: bem / f"{subject}-head-{level}.fif" for level in ("dense", "medium", "sparse")}


def mri_fiducials_path(subjects_dir: str | Path, subject: str) -> Path:
    return Path(subjects_dir) / subject / "bem" / f"{subject}-fiducials.fif"


def file_identity(path: str | Path) -> dict | None:
    """Path, size and mtime of a file (None when it does not exist)."""
    path = Path(path)
    try:
        stat = path.stat()
    except OSError:
        return None
    if not path.is_file():
        return None
    return {"path": str(path.resolve()), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def same_identity(saved: dict | None, current: dict | None) -> bool:
    """Size and mtime equality; paths may differ between Windows and WSL."""
    if not saved or not current:
        return saved == current
    return saved.get("size") == current.get("size") and saved.get("mtime_ns") == current.get("mtime_ns")


def qc_inputs(subjects_dir: str | Path, subject: str) -> dict:
    """Files a stage 11 verdict is valid for; any change makes it stale."""
    subject_dir = Path(subjects_dir) / subject
    return {
        "recon_done": file_identity(subject_dir / "scripts" / "recon-all.done"),
        "t1_mgz": file_identity(subject_dir / "mri" / "T1.mgz"),
        "seghead": file_identity(seghead_path(subject_dir)),
        "head_dense": file_identity(head_surface_paths(subjects_dir, subject)["dense"]),
    }


def qc_inputs_match(saved: dict | None, current: dict) -> bool:
    saved = saved or {}
    return all(same_identity(saved.get(key), current.get(key)) for key in current)


def mri_qc_record_path(bids_root: str | Path, subject: str) -> Path:
    """``derivatives/11-freesurfer_qc/sub-X/sub-X_desc-reconqc.json``."""
    subject = subject if subject.startswith("sub-") else f"sub-{subject}"
    return Path(bids_root) / "derivatives" / MRI_QC_STAGE / subject / f"{subject}_desc-{MRI_QC_DESC}.json"


def read_mri_qc(bids_root: str | Path, subjects_dir: str | Path, subject: str) -> dict:
    """The stage 11 decision for one subject, checked against the current files.

    Returns a dict with ``status`` one of ``no_record``, ``pending`` (no human
    verdict yet), ``stale`` (verdict given on different reconstruction or scalp
    files) or ``reviewed``; plus ``verdict``, ``note``, ``record_path``.
    """
    subject = subject if subject.startswith("sub-") else f"sub-{subject}"
    record_path = mri_qc_record_path(bids_root, subject)
    result = {"status": "no_record", "verdict": "", "note": "", "record_path": record_path, "record": None}
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return result
    if not isinstance(record, dict):
        return result
    result["record"] = record
    result["verdict"] = str(record.get("verdict") or "")
    result["note"] = str(record.get("verdict_note") or "")
    if record.get("review_status") != "reviewed" or result["verdict"] not in QC_VERDICTS:
        result["status"] = "pending"
        return result
    if not qc_inputs_match(record.get("inputs"), qc_inputs(subjects_dir, subject)):
        result["status"] = "stale"
        return result
    result["status"] = "reviewed"
    return result
