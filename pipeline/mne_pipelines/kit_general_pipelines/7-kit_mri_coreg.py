import argparse
import os
from pathlib import Path
import yaml
import mne
from mne_bids import get_entity_vals
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    resolve_kit2fiff_derivative_root,
)

def _none_if_empty(x):
    if x in (None, "", [], {}):
        return None
    return x

def main():
    parser = argparse.ArgumentParser(
        description="Launch MNE Coregistration GUI for a BIDS project."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="pipeline_config_files/config_template.yml",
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
        root = Path(root_override).expanduser()
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val)

    project_name = proj_cfg["name"]
    bids_root = root / project_name
    print(f"Resolved BIDS root: {bids_root}")

    # Resolve SUBJECTS_DIR
    # We look for it in the config first, then default to a BIDS-standard derivatives location
    coreg_cfg = CFG.get("coregistration", {}) or {}
    subjects_dir_override = coreg_cfg.get("subjects_dir")
    
    if subjects_dir_override:
        subjects_dir = Path(subjects_dir_override).expanduser()
    else:
        # Default fallback: bids_root/derivatives/freesurfer/subjects
        subjects_dir = bids_root / "derivatives" / "freesurfer" / "subjects"
        
    if not subjects_dir.exists():
        print(f"WARNING: SUBJECTS_DIR does not exist: {subjects_dir}")
        print("MNE Coregistration might fail to find your MRI data.")
    else:
        print(f"Using SUBJECTS_DIR: {subjects_dir}")

    # Set the MNE config permanently for this session (it uses the environment if set_env=True)
    mne.utils.set_config("SUBJECTS_DIR", str(subjects_dir), set_env=True)

    # Subjects: empty include => ALL
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])

    all_subjects = get_entity_vals(str(bids_root), entity_key="subject")
    subjects = sorted(s for s in (include or all_subjects) if s not in exclude)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    # Optional selections
    sel = CFG.get("bids_selection", {}) or {}
    sessions_sel = _none_if_empty(sel.get("sessions"))

    # Use the automatic/manual step-2 derivative selected by this config.
    previous_step_root = resolve_kit2fiff_derivative_root(bids_root, CFG)
    if not previous_step_root.exists():
        raise FileNotFoundError(
            f"KIT-to-FIFF derivatives not found: {previous_step_root}"
        )
    
    for sub in subjects:
        print(f"\nProcessing sub-{sub}...")
        
        # Find a converted FIF to use as ``inst`` in the selected derivative.
        subject_root = previous_step_root / f"sub-{sub}"
        fif_files = sorted(subject_root.rglob("*.fif")) if subject_root.exists() else []
        if sessions_sel:
            wanted_sessions = {f"ses-{session}" for session in sessions_sel}
            fif_files = [
                path for path in fif_files
                if any(part in wanted_sessions for part in path.parts)
            ]
        
        if not fif_files:
            print(f"No .fif files found for sub-{sub} in {previous_step_root}. Skipping.")
            continue
            
        # Take the first one found
        inst_path = fif_files[0]
        print(f"Using instance file: {inst_path}")

        try:
            # Launch the GUI
            print(f"Launching MNE Coregistration for {sub}...")
            # Note: head_high_res=True is often desired if available
            mne.gui.coregistration(
                inst=str(inst_path),
                subject=f"sub-{sub}",
                subjects_dir=str(subjects_dir),
                # If the subject folder in subjects_dir is just "fsaverage" or something else, 
                # you might need to adjust the 'subject' parameter accordingly.
            )
            print("To coregister the next subject, please close the GUI.")
        except Exception as e:
            print(f"Error launching coregistration for sub-{sub}: {e}")

    render_pipeline_report(CFG, config_path, Path(__file__).stem)
    print("\nAll subjects processed.")

if __name__ == "__main__":
    main()
