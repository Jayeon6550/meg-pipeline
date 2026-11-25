import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
import yaml
import mne
import matplotlib.pyplot as plt
import pandas as pd
import pyvista
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    merge_summary_rows,
    replace_file,
    file_identity,
    same_identity,
    BidsSelection,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

# Bump when the look of the figure changes, so existing images are redrawn.
# 2: MNE's alignment scene rendered off-screen with plain PyVista (front, left and
#    top views); MNE's Qt plotter screenshots black when hidden.
PLOT_VERSION = 5  # 5: same framing in every view (bounding sphere)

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
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    root = root.resolve()

    project_name = proj_cfg["name"]
    bids_root = root / project_name
    print(f"Resolved BIDS root: {bids_root}")

    # Output: sensor_digitization_coregistration
    # "make sure ur saving in the derivatives that is under the dataset path"
    script_name = Path(__file__).stem
    out_dir = bids_root / "derivatives" / script_name
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Output directory: {out_dir}")

    # Save a copy of the config file with timestamp
    from datetime import datetime
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(out_dir) / f"config_{timestamp_str}.yml"
    with open(config_save_path, 'w') as f:
        yaml.dump(CFG, f, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    # Input: automatic or manual KIT-to-FIFF derivatives, selected by config.
    kit2fiff_dir = resolve_kit2fiff_derivative_root(bids_root, CFG)
    summary_rows = []
    summary_columns = [
        "timestamp", "input_fif", "output_png", "status", "error",
        "mne_version", "source_size", "source_mtime_ns",
    ]
    summary_path = out_dir / "alignment_summary.csv"

    def write_summary():
        # Recordings plotted now replace their previous rows, the others stay.
        merged = merge_summary_rows(summary_path, summary_rows, ("input_fif",), summary_columns)
        print(f"Wrote alignment summary: {summary_path} ({len(merged)} rows, "
              f"{len(summary_rows)} from this run)")

    if not kit2fiff_dir.exists():
        print(f"No kit2fiff derivatives found at {kit2fiff_dir}")
        write_summary()
        render_pipeline_report(CFG, config_path, Path(__file__).stem)
        return

    # Apply the same top-level subject selection as the other MEG stages.
    subject_cfg = CFG.get("subjects", {}) or {}
    include = {str(value) for value in subject_cfg.get("include") or []}
    exclude = {str(value) for value in subject_cfg.get("exclude") or []}
    stage2_summary = kit2fiff_dir / "kit2fiff_summary.csv"
    current_outputs = None
    if stage2_summary.is_file():
        try:
            conversion_rows = pd.read_csv(stage2_summary)
            if "fif_out" not in conversion_rows.columns or "status" not in conversion_rows.columns:
                raise ValueError("Stage-2 summary lacks fif_out or status")
            current_outputs = {
                str(Path(path).resolve())
                for path in conversion_rows.loc[
                    conversion_rows["status"].isin(("success", "skipped")),
                    "fif_out",
                ].dropna().astype(str)
                if path.strip()
            }
        except Exception as exc:
            print(f"Could not read current stage-2 summary: {type(exc).__name__}: {exc}")
            current_outputs = set()
    fif_files = []
    for path in sorted(kit2fiff_dir.rglob("*.fif")):
        subject = parse_bids_entities_from_name(path).get("subject")
        if (selection.matches(path) and (not include or subject in include)
                and subject not in exclude
                and (current_outputs is None or str(path.resolve()) in current_outputs)):
            fif_files.append(path)
    
    if not fif_files:
        print("No .fif files found to plot.")
        write_summary()
        render_pipeline_report(CFG, config_path, Path(__file__).stem)
        return

    print(f"Found {len(fif_files)} .fif files.")

    # Setup 3D backend if possible (pyvistaqt)
    # Setup 3D backend if possible (pyvistaqt)
    if not args.show:
        pyvista.OFF_SCREEN = True

    # Force pyvistaqt backend. Record backend failures for each selected FIF.
    backend_error = None
    try:
        mne.viz.set_3d_backend("pyvistaqt")
    except Exception as exc:
        backend_error = f"3D backend unavailable: {type(exc).__name__}: {exc}"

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
        save_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path = save_path.with_suffix(save_path.suffix + ".json")
        temporary_path = save_path.with_name(save_path.stem + ".pending.png")
        source_path = str(fif_path.resolve())
        try:
            source_stat = fif_path.stat()
        except OSError as exc:
            summary_rows.append({
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "input_fif": source_path,
                "output_png": str(save_path.resolve()),
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
                "mne_version": mne.__version__,
                "source_size": None,
                "source_mtime_ns": None,
            })
            continue
        row = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "input_fif": source_path,
            "output_png": str(save_path.resolve()),
            "status": "error",
            "error": "",
            "mne_version": mne.__version__,
            "source_size": source_stat.st_size,
            "source_mtime_ns": source_stat.st_mtime_ns,
        }

        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            metadata = {}
        if not isinstance(metadata, dict):
            metadata = {}
        # The saved image is current when the source FIF is the same file (size and
        # mtime, else the content digest: a synced copy with a new mtime still counts)
        # and it was drawn by this MNE and plot version.
        saved_identity = {"size": metadata.get("source_size"), "mtime_ns": metadata.get("source_mtime_ns"),
                          "digest": metadata.get("source_digest")}
        if (
            save_path.is_file()
            and metadata.get("input_fif") == source_path
            and same_identity(saved_identity, file_identity(fif_path, digest=False))
            and metadata.get("mne_version") == mne.__version__
            and metadata.get("plot_version") == PLOT_VERSION
        ):
            print(f"  Up to date: {save_path}")
            row["status"] = "up_to_date"
            summary_rows.append(row)
            continue

        raw = None
        try:
            if backend_error:
                raise RuntimeError(backend_error)
            raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)

            # Audit the device->head transform stored in the FIF: the fit of the
            # HPI marker coils made in the KIT GUI of stage 2 (or MNE's own
            # read_raw_kit fit when the GUI was not used). plot_alignment with
            # trans=None uses this transform to position the head shape
            # relative to the sensors, so the picture shows that fit.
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
                if is_identity:
                    raise ValueError("Identity device-to-head transform; alignment cannot be validated")
            else:
                raise ValueError("Device-to-head transform is missing from FIF info")

            if raw.info['dig'] is None or len(raw.info['dig']) == 0:
                raise ValueError(f"No digitization data found for {fif_path.name}")
            else:
                curr_dig = True

            # Render the alignment.
            # `trans=None` (default) -> plot_alignment uses raw.info['dev_head_t'],
            # the device-to-head transform of the marker-coil fit (stage 2).
            # `coord_frame='meg'` -> render in the MEG device frame; the head shape
            # is pushed into device space via inv(dev_head_t), so any drift
            # between head shape and sensors here is the residual of that fit.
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
            
            # Save plot: MNE's plotter screenshots black when hidden, so its actors
            # are rendered by a plain off-screen PyVista plotter (three views).
            if hasattr(fig, 'plotter'):
                from pipeline.mne_pipelines.kit_general_pipelines.brain_render import screenshot_mne_3d
                try:
                    image = screenshot_mne_3d(fig, temporary_path, views=("front", "left", "top"))
                finally:
                    fig.plotter.close()
                if float(image.std()) < 1.0:
                    raise RuntimeError("the rendered alignment image is blank")
            else:
                # Fallback for matplotlib backend (unlikely for plot_alignment but possible)
                try:
                    fig.savefig(str(temporary_path))
                    plt.close(fig)
                except AttributeError:
                    raise TypeError(
                        f"Unknown figure type for {fif_path.name}: {type(fig)}"
                    )

            if not temporary_path.is_file():
                raise RuntimeError(f"Plot was not saved: {temporary_path}")
            replace_file(temporary_path, save_path)   # retried: a Box/antivirus lock is not an error

            # Store the source signature so a later stage-2 rerun invalidates
            # this image even when its output path is unchanged.
            identity = file_identity(fif_path)
            metadata_path.write_text(
                json.dumps({
                    "mne_version": mne.__version__,
                    "plot_version": PLOT_VERSION,
                    "input_fif": source_path,
                    "input_fif_relative": rel_path.as_posix(),
                    "source_size": identity["size"],
                    "source_mtime_ns": identity["mtime_ns"],
                    "source_digest": identity.get("digest", ""),
                }, indent=2) + "\n",
                encoding="utf-8",
            )
            row["status"] = "success"
            print(f"  Saved plot: {save_path}")
            
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {e}"
            print(f" Error processing {fif_path.name}: {e}")
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as cleanup_exc:
                print(f" Warning: could not remove temporary plot: {cleanup_exc}")
        finally:
            if raw is not None:
                try:
                    raw.close()
                except Exception as exc:
                    print(f" Warning: could not close {fif_path.name}: {exc}")
            summary_rows.append(row)

    write_summary()
    render_pipeline_report(CFG, config_path, Path(__file__).stem)
    print("Done.")

if __name__ == "__main__":
    main()
