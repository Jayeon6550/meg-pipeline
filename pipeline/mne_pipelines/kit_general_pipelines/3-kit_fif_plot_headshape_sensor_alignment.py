import argparse
import os
import sys
from pathlib import Path
import yaml
import mne
import matplotlib.pyplot as plt
import pyvista
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

# Ensure we can import from the pipeline package if needed, 
# but we'll try to keep this standalone or use relative imports if the package is installed.
# For now, we'll rely on standard libraries and mne.

def main():
    parser = argparse.ArgumentParser(
        description="Generate sensor alignment plots from FIFF files."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="pipeline_config_files/config_template.yml",
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    parser.add_argument(
        "--show", action="store_true",
        help="Show interactive 3D plots. Default is to save only (silent)."
    )
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        # Try resolving relative to current working directory if default failed
        if not config_path.is_absolute():
             # Assuming script is run from kit_general_pipelines or similar
             # Try looking up one level if we are in report_generation
             pass 
        
        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r") as f:
        CFG = yaml.safe_load(f) or {}
    print(f"Loaded config from: {config_path.resolve()}")
    selection = BidsSelection.from_config(CFG)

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

    # Input: automatic or manual KIT-to-FIFF derivatives, selected by config.
    kit2fiff_dir = resolve_kit2fiff_derivative_root(bids_root, CFG)

    if not kit2fiff_dir.exists():
        print(f"No kit2fiff derivatives found at {kit2fiff_dir}")
        return

    # Output: sensor_digitization_coregistration
    # "make sure ur saving in the derivatives that is under the dataset path"
    script_name = Path(__file__).stem
    out_dir = bids_root / "derivatives" / script_name
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Output directory: {out_dir}")

    # Save a copy of the config file with timestamp
    from datetime import datetime
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = out_dir / f"config_{timestamp_str}.yml"
    with open(config_save_path, 'w') as f:
        yaml.dump(CFG, f, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    # Apply the same top-level subject selection as the other MEG stages.
    subject_cfg = CFG.get("subjects", {}) or {}
    include = {str(value) for value in subject_cfg.get("include") or []}
    exclude = {str(value) for value in subject_cfg.get("exclude") or []}
    fif_files = []
    for path in kit2fiff_dir.rglob("*.fif"):
        subject = parse_bids_entities_from_name(path).get("subject")
        if (selection.matches(path) and (not include or subject in include)
                and subject not in exclude):
            fif_files.append(path)
    
    if not fif_files:
        print("No .fif files found to plot.")
        return

    print(f"Found {len(fif_files)} .fif files.")

    # Setup 3D backend if possible (pyvistaqt)
    # Setup 3D backend if possible (pyvistaqt)
    if not args.show:
        pyvista.OFF_SCREEN = True

    # Force pyvistaqt backend. Do not fallback to notebook which crashes in terminal.
    mne.viz.set_3d_backend("pyvistaqt")

    import re
    # Regex for split files: ends with hyphen then digit(s)
    split_pattern = re.compile(r'-\d+$')

    for fif_path in fif_files:
        # Skip split files (only process the base .fif)
        if split_pattern.search(fif_path.stem):
            print(f"Skipping split file: {fif_path.name}")
            continue

        print(f"Processing {fif_path.name}...")
        
        # Construct output path to mirror structure
        # e.g. derivatives/kit2fiff/sub-01/ses-01/file.fif -> derivatives/sensor_digitization_coregistration/sub-01/ses-01/file.png
        rel_path = fif_path.relative_to(kit2fiff_dir)
        save_path = out_dir / rel_path.with_suffix('.png')
        
        if save_path.exists():
            print(f"  Skipping (already exists): {save_path}")
            continue

        save_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)

            # Audit the device->head transform stored in the FIF.
            # This is the SAME transform written by the selected step-2 coreg
            # optimizer wrote (or, if the optimizer failed, MNE's own
            # read_raw_kit fit). plot_alignment with trans=None uses this
            # transform to position the headshape relative to the sensors,
            # so the alignment shown below reflects the optimized fit.
            dev_head_t = raw.info.get("dev_head_t")
            if dev_head_t is not None:
                import numpy as _np
                T = dev_head_t["trans"]
                # Identity = no real transform applied (a red flag).
                is_identity = _np.allclose(T, _np.eye(4), atol=1e-8)
                # Translation magnitude in mm gives a quick sanity check
                # (typical values are 30-150 mm for KIT subjects).
                tx_mm = _np.linalg.norm(T[:3, 3]) * 1000.0
                print(
                    f"  dev_head_t : "
                    f"{'IDENTITY (no coreg applied!)' if is_identity else 'set'} | "
                    f"|translation| = {tx_mm:.1f} mm"
                )
            else:
                print("  dev_head_t : MISSING from FIF info")

            if raw.info['dig'] is None or len(raw.info['dig']) == 0:
                print(f"  Warning: No digitization data found for {fif_path.name}. Plotting sensors only.")
                curr_dig = False
            else:
                curr_dig = True

            # Render the alignment.
            # `trans=None` (default) -> plot_alignment uses raw.info['dev_head_t'],
            # i.e. the automatic or manually accepted transform from step 2.
            # `coord_frame='meg'` -> render in the MEG device frame; the headshape
            # gets pushed into device space via inv(dev_head_t), so any drift
            # between headshape and sensors here is the residual of the optimized
            # fit (not a re-computation).
            fig = mne.viz.plot_alignment(
                raw.info,
                meg=["helmet", "sensors"],
                dig=curr_dig,
                show_axes=True,
                subject=None,
                surfaces=[],
                coord_frame='meg',
                interaction='terrain',
            )
            
            # Save plot
            # Check if fig is a PyVistaFigure (it usually is with pyvista backend)
            if hasattr(fig, 'plotter'):
                # Set a nice view if possible? Default is usually top-down or isometric.
                # We can just screenshot.
                fig.plotter.screenshot(str(save_path))
                fig.plotter.close()
            else:
                # Fallback for matplotlib backend (unlikely for plot_alignment but possible)
                try:
                    fig.savefig(str(save_path))
                    if hasattr(fig, 'close'):
                        fig.close()
                except AttributeError:
                    print(f" Could not save figure for {fif_path.name}: Unknown figure type {type(fig)}")

            print(f"  Saved plot: {save_path}")
            
        except Exception as e:
            print(f" Error processing {fif_path.name}: {e}")
            # Continue to next file

    render_pipeline_report(CFG, config_path, Path(__file__).stem)
    print("Done.")

if __name__ == "__main__":
    main()
