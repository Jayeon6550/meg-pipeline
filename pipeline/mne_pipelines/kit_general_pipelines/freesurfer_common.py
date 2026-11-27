"""Shared FreeSurfer conventions for stages 13, 14 and 15, and the file-identity helpers of every stage.

Standard library only. Stage 13 runs inside WSL/Linux where neither MNE nor
the pipeline package is installed, so it loads this file by path; the other
stages import it normally (``utilities`` re-exports the identity helpers).

Stage order (anatomy first, coregistration last):
    10  13-freesurfer_reconstruction.py  recon-all + mkheadsurf scalp (Linux/WSL)
    11  14-freesurfer_qc.py              reconstruction QC, human verdict (Windows/MNE)
    12  15-kit_mri_coreg.py              manual MEG-MRI coregistration (Windows/MNE)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def _console_utf8_tolerant():
    """Never let a progress message kill a stage.

    When stdout is redirected to a file or the console code page is not UTF-8
    (cp1252 on most Windows installs), Python's text streams raise
    UnicodeEncodeError on the arrows and symbols the stages print. Keep the
    stream's encoding but replace what it cannot encode (``\\u2192`` style),
    so logs stay readable and the stage keeps running. Set PYTHONUTF8=1 (or
    PYTHONIOENCODING=utf-8) in the environment to get the symbols themselves.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None and hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
                stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


_console_utf8_tolerant()


def replace_file(source, destination, attempts: int = 6, delay: float = 0.5):
    """``os.replace`` with retries: Box Drive, OneDrive and antivirus scanners
    hold a just-written file or its destination open for a moment, and the
    atomic rename then raises PermissionError on Windows. Retry with a short
    back-off, then fall back to copying over the destination and removing the
    temporary file (no longer atomic, but the result is complete). Returns the
    destination path."""
    import os, shutil, time
    source, destination = Path(source), Path(destination)
    last = None
    for attempt in range(attempts):
        try:
            os.replace(source, destination)
            return destination
        except PermissionError as exc:
            last = exc
            time.sleep(delay * (attempt + 1))
    try:
        shutil.copyfile(source, destination)
    except OSError as exc:
        raise PermissionError(
            f"could not replace {destination} (locked by another program, e.g. Box Drive or "
            f"antivirus); close it and rerun. First error: {last}; copy error: {exc}"
        ) from exc
    try:
        source.unlink(missing_ok=True)
    except OSError as exc:  # the content is in place; only the temporary file is left behind
        print(f"warning: {destination} written, but its temporary copy {source} could not be removed ({exc})")
    return destination

RECON_STAGE = "13-freesurfer_reconstruction"
MRI_QC_STAGE = "14-freesurfer_qc"
MRI_QC_DESC = "reconqc"
COREG_STAGE = "15-kit_mri_coreg"
# Folder names used before the 2026-11-25, 2026-10-20 and 2026-10-07 renumberings (read-only fallbacks,
# most recent first).
LEGACY_RECON_STAGES = ("10-freesurfer_reconstruction", "7-freesurfer_reconstruction",
                       "8-freesurfer_reconstruction_script")
LEGACY_COREG_STAGES = ("12-kit_mri_coreg", "8-kit_mri_coreg", "7-kit_mri_coreg")

# mkheadsurf intensity threshold; 20 is MNE's make_scalp_surfaces default.
SCALP_THRESHOLD_DEFAULT = 20

# QC verdicts a reviewer can give in stage 14.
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

    Uses ``derivatives/13-freesurfer_reconstruction/subjects``; a dataset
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
        return False, "surf/lh.seghead missing (run stage 13 to create the scalp surface)"
    try:
        if t1.is_file() and seghead.stat().st_mtime < t1.stat().st_mtime:
            return False, "surf/lh.seghead is older than mri/T1.mgz (rerun stage 13)"
    except OSError as exc:
        return False, f"cannot stat scalp surface: {exc}"
    return True, "surf/lh.seghead present and newer than mri/T1.mgz"


BEM_SURFACE_NAMES = ("brain", "inner_skull", "outer_skull", "outer_skin")


def watershed_status(subject_dir: str | Path, subject: str) -> tuple[bool, str]:
    """True when mri_watershed's four surfaces (bem/watershed/<subject>_<name>_surface)
    or their finalized copies (bem/<name>.surf) exist and are not older than mri/T1.mgz."""
    subject_dir = Path(subject_dir)
    t1 = subject_dir / "mri" / "T1.mgz"
    try:
        t1_time = t1.stat().st_mtime if t1.is_file() else 0.0
        for name in BEM_SURFACE_NAMES:
            raw = subject_dir / "bem" / "watershed" / f"{subject}_{name}_surface"
            final = subject_dir / "bem" / f"{name}.surf"
            present = [path for path in (final, raw) if _nonempty_file(path)]
            if not present:
                return False, f"bem/watershed/{subject}_{name}_surface missing (stage 13 runs mri_watershed)"
            if max(path.stat().st_mtime for path in present) < t1_time:
                return False, f"the {name} BEM surface is older than mri/T1.mgz (rerun stage 13)"
    except OSError as exc:
        return False, f"cannot stat the BEM surfaces: {exc}"
    return True, "watershed BEM surfaces present and newer than mri/T1.mgz"


def finalize_watershed_bem(subjects_dir: str | Path, subject: str, *, overwrite: bool = False) -> list[str]:
    """MNE's last step of ``mne.bem.make_watershed_bem``, run on the MNE side:
    give every watershed surface the volume header of mri/T1.mgz and copy it to
    ``bem/<name>.surf``. Returns the names written (empty when all exist)."""
    import mne
    from mne.bem import _extract_volume_info  # the helper make_watershed_bem uses
    subject_dir = Path(subjects_dir) / subject
    bem_dir = subject_dir / "bem"
    t1 = subject_dir / "mri" / "T1.mgz"
    new_info = _extract_volume_info(str(t1)) if t1.is_file() else {}
    written = []
    for name in BEM_SURFACE_NAMES:
        target = bem_dir / f"{name}.surf"
        source = bem_dir / "watershed" / f"{subject}_{name}_surface"
        # A new mri_watershed run (after a new reconstruction) replaces the
        # finalized copy; an up-to-date copy is left alone.
        if target.is_file() and not overwrite and (
                not source.is_file() or target.stat().st_mtime >= source.stat().st_mtime):
            continue
        if not source.is_file():
            raise FileNotFoundError(f"{source} missing: run stage 13 (mri_watershed) for {subject}")
        rr, tris, volume_info = mne.read_surface(str(source), read_metadata=True)
        volume_info.update(new_info or {})
        mne.write_surface(str(target), rr, tris, volume_info=volume_info, overwrite=True)
        written.append(name)
    return written


def head_surface_paths(subjects_dir: str | Path, subject: str) -> dict[str, Path]:
    """MNE scalp tessellations written by make_scalp_surfaces (stage 14)."""
    bem = Path(subjects_dir) / subject / "bem"
    return {level: bem / f"{subject}-head-{level}.fif" for level in ("dense", "medium", "sparse")}


def mri_fiducials_path(subjects_dir: str | Path, subject: str) -> Path:
    return Path(subjects_dir) / subject / "bem" / f"{subject}-fiducials.fif"


# ---------------------------------------------------------------------------
# File identity (shared by every stage; `utilities.file_identity` delegates here
# because this module has no MNE dependency and is also loaded by path in WSL)
# ---------------------------------------------------------------------------
# A stage records the identity of the files it read ({"path", "size",
# "mtime_ns", "digest"}) and later decides whether an output is still current
# by comparing it with the file on disk. The modification time alone is not a
# safe key: Box Drive (and other sync clients) rewrite mtimes when they sync a
# file whose content did not change, which used to drop ICA reviews and flag
# filtered outputs as unverified. The digest covers the size and the first and
# last MiB of the content (cheap on a multi-GB FIF, and the same on every
# machine); ``same_identity`` takes the mtime as a fast path and falls back to
# the digest, so a synced copy still matches and a rewritten file does not.
IDENTITY_SAMPLE_BYTES = 1 << 20


def content_digest(path: str | Path, size: int | None = None) -> str:
    """sha256 (32 hex chars) of the size and the first and last MiB of a file."""
    import hashlib
    path = Path(path)
    if size is None:
        size = path.stat().st_size
    digest = hashlib.sha256(str(size).encode("ascii"))
    with open(path, "rb") as stream:
        digest.update(stream.read(IDENTITY_SAMPLE_BYTES))
        if size > 2 * IDENTITY_SAMPLE_BYTES:
            stream.seek(size - IDENTITY_SAMPLE_BYTES)
            digest.update(stream.read(IDENTITY_SAMPLE_BYTES))
        elif size > IDENTITY_SAMPLE_BYTES:
            digest.update(stream.read())
    return digest.hexdigest()[:32]


def file_identity(path: str | Path, *, digest: bool = True) -> dict | None:
    """Path, size, mtime and content digest of a file (None when it does not exist)."""
    path = Path(path)
    try:
        stat = path.stat()
    except OSError:
        return None
    if not path.is_file():
        return None
    identity = {"path": str(path.resolve()), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    if digest:
        try:
            identity["digest"] = content_digest(path, stat.st_size)
        except OSError:
            pass
    return identity


def same_identity(saved: dict | None, current: dict | None) -> bool:
    """Whether a recorded identity still describes the file.

    Same size and mtime: yes (fast path). Same size, other mtime: compare the
    content digests, reading the file now when ``current`` has none; a record
    written before digests existed cannot be verified and counts as changed.
    Paths are not compared (they differ between Windows and WSL views).
    """
    if not saved or not current:
        return saved == current
    if saved.get("size") != current.get("size"):
        return False
    if saved.get("mtime_ns") == current.get("mtime_ns"):
        return True
    saved_digest = saved.get("digest")
    if not saved_digest:
        return False
    current_digest = current.get("digest")
    if not current_digest and current.get("path"):
        try:
            current_digest = content_digest(current["path"], current.get("size"))
        except OSError:
            return False
    return current_digest == saved_digest


def identities_match(saved, current) -> bool:
    """``same_identity`` applied through nested dicts and lists of identities (plain values compare equal)."""
    if isinstance(saved, dict) and isinstance(current, dict):
        if "size" in current and "mtime_ns" in current:
            return same_identity(saved, current)
        if set(saved) != set(current):
            return False
        return all(identities_match(saved[key], current[key]) for key in current)
    if isinstance(saved, (list, tuple)) and isinstance(current, (list, tuple)):
        return len(saved) == len(current) and all(identities_match(a, b) for a, b in zip(saved, current))
    if saved is None or current is None:
        return saved is None and current is None
    return saved == current


def qc_inputs(subjects_dir: str | Path, subject: str) -> dict:
    """Files a stage 14 verdict is valid for; any change makes it stale."""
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
    """``derivatives/14-freesurfer_qc/sub-X/sub-X_desc-reconqc.json``."""
    subject = subject if subject.startswith("sub-") else f"sub-{subject}"
    return Path(bids_root) / "derivatives" / MRI_QC_STAGE / subject / f"{subject}_desc-{MRI_QC_DESC}.json"


def read_mri_qc(bids_root: str | Path, subjects_dir: str | Path, subject: str) -> dict:
    """The stage 14 decision for one subject, checked against the current files.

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
