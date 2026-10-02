import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import yaml
import mne
from mne_bids import get_entity_vals
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    current_summary_output_paths,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

_RECON_SUCCESS_RE = re.compile(
    r"recon-all.*(?:finished without error|exited without errors)", re.IGNORECASE
)
_RECON_TERMINAL_RE = re.compile(
    r"recon-all.*(?:exited with ERRORS|finished without error|exited without errors)",
    re.IGNORECASE,
)
_REQUIRED_RECON_OUTPUTS = (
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


def _resolve_config_path(value, relative_to):
    if value in (None, ""):
        return None
    path = Path(os.path.expandvars(os.path.expanduser(str(value))))
    if not path.is_absolute():
        path = relative_to / path
    return path.resolve()


def _reconstruction_status(subject_dir):
    """Check the same completion evidence required by the FreeSurfer stage."""
    scripts_dir = subject_dir / "scripts"
    issues = []
    if not (scripts_dir / "recon-all.done").is_file():
        issues.append("missing scripts/recon-all.done")
    if (scripts_dir / "recon-all.error").exists():
        issues.append("scripts/recon-all.error exists")

    try:
        log_lines = (scripts_dir / "recon-all.log").read_text(
            encoding="utf-8", errors="replace"
        ).splitlines()[-100:]
    except OSError:
        log_lines = []
    last_terminal = next(
        (line for line in reversed(log_lines) if _RECON_TERMINAL_RE.search(line)), None
    )
    if last_terminal is None or not _RECON_SUCCESS_RE.search(last_terminal):
        issues.append("latest recon-all terminal log line is not successful")

    for relative_path in _REQUIRED_RECON_OUTPUTS:
        output = subject_dir / relative_path
        try:
            valid = output.is_file() and output.stat().st_size > 0
        except OSError:
            valid = False
        if not valid:
            issues.append(f"missing or empty {relative_path}")

    if issues:
        return False, "; ".join(issues)
    return True, "recon-all completion marker, success log, and required outputs verified"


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


def _matching_transform_provenance(sidecar_path, inputs, transform_identity):
    if transform_identity is None:
        return False
    try:
        saved = json.loads(sidecar_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        saved.get("inputs") == inputs
        and saved.get("transform") == transform_identity
    )


def _write_transform_provenance(sidecar_path, inputs, transform_identity):
    payload = {
        "inputs": inputs,
        "transform": transform_identity,
        "saved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    temporary = sidecar_path.with_name(f"{sidecar_path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, sidecar_path)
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
            f"(FreeSurfer copy: {fs_issues}; stage 7 copy: {template_issues}). "
            f"Fetching a separate copy under {template_subjects_dir}..."
        )
        with _temporary_subjects_dir_env(staging_dir):
            mne.datasets.fetch_fsaverage(subjects_dir=str(staging_dir))
        staged_template = staging_dir / "fsaverage"
        staged_ready, staged_issues = _fsaverage_status(staging_dir)
        if not staged_ready:
            raise RuntimeError(f"Downloaded fsaverage is incomplete: {staged_issues}")

        # Preserve any incomplete stage 7 copy. Leave the FreeSurfer subjects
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


def main():
    parser = argparse.ArgumentParser(
        description="Launch MNE Coregistration GUI for a BIDS project."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r") as f:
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

    # Keep the FreeSurfer directory consistent with stage 8.
    fs_cfg = CFG.get("freesurfer", {}) or {}
    missing_anat_policy = str(fs_cfg.get("missing_anat") or "fsaverage").strip().lower()
    if missing_anat_policy not in {"error", "fsaverage"}:
        raise ValueError("freesurfer.missing_anat must be 'error' or 'fsaverage'")
    coreg_cfg = CFG.get("coregistration", {}) or {}
    subjects_dir_value = (
        fs_cfg.get("subjects_dir")
        or coreg_cfg.get("subjects_dir")  # Legacy config location.
        or os.environ.get("FREESURFER_SUBJECTS_DIR")
    )
    subjects_dir = _resolve_config_path(subjects_dir_value, bids_root)
    if subjects_dir is None:
        subjects_dir = (
            bids_root
            / "derivatives"
            / "8-freesurfer_reconstruction_script"
            / "subjects"
        )
    template_subjects_dir = bids_root / "derivatives" / "7-kit_mri_coreg" / "subjects"

    print(f"Using SUBJECTS_DIR: {subjects_dir}")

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
    
    stage_root = bids_root / "derivatives" / "7-kit_mri_coreg"
    stage_root.mkdir(parents=True, exist_ok=True)
    config_snapshot = stage_root / (
        "config_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "_" + uuid4().hex[:8] + ".yml"
    )
    shutil.copy2(config_path, config_snapshot)
    incomplete_coregs = []
    summary_rows = []
    for sub in subjects:
        print(f"\nProcessing sub-{sub}...")
        trans_path = stage_root / f"sub-{sub}" / f"sub-{sub}-trans.fif"
        sidecar_path = trans_path.with_suffix(".json")
        row = {
            "subject": sub,
            "mri_subject": "",
            "inst_fif": "",
            "trans_fif": str(trans_path),
            "status": "incomplete",
            "message": "",
            "mne_version": mne.__version__,
            "config_snapshot": str(config_snapshot),
            "trans_provenance": str(sidecar_path),
        }

        bids_subject_dir = bids_root / f"sub-{sub}"
        t1_files = sorted({
            *bids_subject_dir.glob("anat/*_T1w.nii"),
            *bids_subject_dir.glob("anat/*_T1w.nii.gz"),
            *bids_subject_dir.glob("ses-*/anat/*_T1w.nii"),
            *bids_subject_dir.glob("ses-*/anat/*_T1w.nii.gz"),
        })
        fs_subject_dir = subjects_dir / f"sub-{sub}"
        reconstruction_complete, completion_message = _reconstruction_status(
            fs_subject_dir
        )
        use_fsaverage = (
            missing_anat_policy == "fsaverage"
            and not t1_files
            and not reconstruction_complete
        )
        if not use_fsaverage:
            if not reconstruction_complete:
                message = (
                    f"FreeSurfer reconstruction is incomplete or unverified for sub-{sub}: "
                    f"{completion_message}. Skipping; complete stage 8 first."
                )
                print(message)
                incomplete_coregs.append(message)
                row["message"] = message
                summary_rows.append(row)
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
            message = f"No selected .fif files found for sub-{sub} in {previous_step_root}."
            print(message)
            incomplete_coregs.append(message)
            row["message"] = message
            summary_rows.append(row)
            continue
        selected_sessions = {
            parse_bids_entities_from_name(path).get("session")
            for path in fif_files
        }
        if len(selected_sessions) > 1:
            message = (
                f"Multiple MEG sessions are selected for sub-{sub}; set "
                "bids_selection.sessions to choose the coregistration instance."
            )
            print(message)
            incomplete_coregs.append(message)
            row["message"] = message
            summary_rows.append(row)
            continue
        if len(fif_files) > 1:
            print(
                f"WARNING: {len(fif_files)} FIF files match sub-{sub}; using "
                f"the first ({fif_files[0].name}) as the coregistration instance."
            )
            
        # Take the first one found
        inst_path = fif_files[0]
        row["inst_fif"] = str(inst_path)
        print(f"Using instance file: {inst_path}")

        try:
            if use_fsaverage:
                template_path = _ensure_fsaverage(subjects_dir, template_subjects_dir)
                mri_subject = "fsaverage"
                gui_subjects_dir = template_path.parent
                trans_path.parent.mkdir(parents=True, exist_ok=True)
                print(
                    f"No T1w MRI found for sub-{sub}; using fsaverage. "
                    "Fit this participant's digitized head to the template."
                )
                print(f"Template MRI: {template_path}")
                print(
                    "Use the template fiducials; do not overwrite the shared "
                    "fsaverage fiducials. Save this participant's head-to-MRI "
                    f"transform as: {trans_path}"
                )
            else:
                mri_subject = f"sub-{sub}"
                gui_subjects_dir = subjects_dir
                trans_path.parent.mkdir(parents=True, exist_ok=True)
            row["mri_subject"] = mri_subject
            mri_image = (
                template_path / "mri" / "T1.mgz" if use_fsaverage
                else fs_subject_dir / "mri" / "T1.mgz"
            )
            inputs = {
                "inst_fif": _file_identity(inst_path),
                "mri_subject": mri_subject,
                "mri_image": _file_identity(mri_image),
                "source_t1w": [_file_identity(path) for path in t1_files],
            }
            before_transform = _file_identity(trans_path, hash_content=True)
            existing_trans_ready, existing_trans_issue = _transform_status(trans_path)
            reuse_allowed = existing_trans_ready and _matching_transform_provenance(
                sidecar_path, inputs, before_transform
            )

            # This is user-guided coregistration, not an automatic fit. Wait for
            # this subject's GUI to close before launching the next subject.
            print(f"Launching MNE Coregistration for {sub}...")
            if not use_fsaverage:
                print(
                    "In the GUI, set the MRI fiducials, align the head shape, "
                    "save the MRI fiducials, and save the MRI-head transform "
                    f"as {trans_path} before closing."
                )
            coreg_kwargs = {
                "inst": str(inst_path),
                "subject": mri_subject,
                "subjects_dir": str(gui_subjects_dir),
                "block": True,
            }
            if reuse_allowed:
                coreg_kwargs["trans"] = str(trans_path)
            elif os.path.lexists(trans_path):
                print(
                    f"WARNING: Existing transform at {trans_path} cannot be reused "
                    f"({existing_trans_issue if not existing_trans_ready else 'input provenance changed or is missing'}). "
                    "Save a new transform in the GUI."
                )
            with _temporary_subjects_dir_env(gui_subjects_dir):
                mne.gui.coregistration(**coreg_kwargs)
            saved_trans_ready, saved_trans_issue = _transform_status(trans_path)
            after_transform = _file_identity(trans_path, hash_content=True)
            current_inputs = {
                "inst_fif": _file_identity(inst_path),
                "mri_subject": mri_subject,
                "mri_image": _file_identity(mri_image),
                "source_t1w": [_file_identity(path) for path in t1_files],
            }
            if not saved_trans_ready:
                message = (
                    f"sub-{sub}: participant transform at {trans_path} is incomplete "
                    f"({saved_trans_issue})"
                )
                incomplete_coregs.append(message)
                row["message"] = message
                print(f"INCOMPLETE: {message}")
            elif current_inputs != inputs:
                message = f"sub-{sub}: coregistration inputs changed while the GUI was open"
                incomplete_coregs.append(message)
                row["message"] = message
                print(f"INCOMPLETE: {message}")
            elif after_transform == before_transform and not reuse_allowed:
                message = (
                    f"sub-{sub}: existing transform was unchanged and its input "
                    "provenance does not match; save a new transform"
                )
                incomplete_coregs.append(message)
                row["message"] = message
                print(f"INCOMPLETE: {message}")
            else:
                if after_transform != before_transform:
                    _write_transform_provenance(sidecar_path, inputs, after_transform)
                    completion_message = "saved new transform with matching input provenance"
                else:
                    completion_message = "reused verified transform with matching input provenance"
                row["status"] = "complete"
                row["message"] = completion_message
            print(f"Coregistration GUI closed for sub-{sub}; continuing.")
        except Exception as e:
            message = f"Error launching coregistration for sub-{sub}: {e}"
            print(message)
            incomplete_coregs.append(message)
            row["status"] = "failed"
            row["message"] = message
        summary_rows.append(row)

    summary_path = stage_root / "coreg_summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "subject", "mri_subject", "inst_fif", "trans_fif", "status", "message",
            "mne_version", "config_snapshot", "trans_provenance",
        ])
        writer.writeheader()
        writer.writerows(summary_rows)
    print(f"Wrote coregistration summary: {summary_path}")
    render_pipeline_report(CFG, config_path, Path(__file__).stem)
    if incomplete_coregs:
        raise RuntimeError(
            "Coregistration incomplete for:\n" + "\n".join(incomplete_coregs)
        )
    print("\nFinished the coregistration GUI pass.")

if __name__ == "__main__":
    main()
