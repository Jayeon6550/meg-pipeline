# 3-kit_compute_events_STI014.py
# Stage 3, binary-coded branch: events from the composite STI 014 channel of
# the stage-2 FIF files with MNE's find_events. Reads its settings from the
# YAML config (under `events` -> `find_events`).

import argparse
import os
import sys
from pathlib import Path
import json
import pandas as pd
import yaml
import mne
import re
from datetime import datetime
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

# from mne_bids import find_matching_paths, get_entity_vals

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    NYUAD_KIT_CONSTANTS as C,
    BidsSelection,
    current_summary_output_paths,
    merge_summary_rows,
    resolve_kit2fiff_derivative_root,
)

def _safe_int(x, default=0):
    try:
        if x is None:
            return default
        return int(str(x))
    except Exception:
        return default

def main():
    parser = argparse.ArgumentParser(
        description="Compute MNE events from FIF files using generic find_events."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    parser.add_argument(
        "--desc", type=str, default=None,
        help="BIDS 'desc' tag for outputs (default: events.desc from YAML, then 'sti014')."
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Overwrite existing event files."
    )
    args = parser.parse_args()

    # --- Load config ---
    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    
    with open(config_path, "r") as f:
        CFG = yaml.safe_load(f) or {}
    output_desc = args.desc or str((CFG.get("events") or {}).get("desc") or "sti014")
    selection = BidsSelection.from_config(CFG)

    # --- Resolve BIDS Root ---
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

    # --- Input / Output Directors ---
    # Select automatic/manual KIT-to-FIFF derivatives from the shared config.
    input_root = resolve_kit2fiff_derivative_root(bids_root, CFG)
    current_inputs = current_summary_output_paths(
        input_root, "kit2fiff_summary.csv", "fif_out"
    )
    
    # Output: derivatives/<script_name>
    script_name = Path(__file__).stem
    output_root = bids_root / "derivatives" / script_name
    output_root.mkdir(parents=True, exist_ok=True)

    # Save config copy
    datetime_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    with open(config_copy_dir(output_root) / f"config_{datetime_str}.yml", "w") as f:
        yaml.dump(CFG, f)

    # --- Subjects ---
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])
    
    # Get subjects from the input derivative folder to avoid processing empty subjects
    # But get_entity_vals typically works on raw BIDS. 
    # Let's trust the config or scan the input directory.
    if include:
        subjects = sorted(s for s in include if s not in exclude)
    else:
        # Scan input dir for sub-*
        found_subs = []
        if input_root.exists():
            for p in input_root.iterdir():
                if p.is_dir() and p.name.startswith("sub-"):
                    found_subs.append(p.name.replace("sub-", ""))
        subjects = sorted(s for s in found_subs if s not in exclude)
    subjects = selection.filter_subjects(subjects)

    print(f"Subjects to process: {subjects}")

    # --- Event Params ---
    events_cfg = CFG.get("events", {}) or {}
    find_events_kwargs = events_cfg.get("find_events", {})
    print(f"Using find_events kwargs: {find_events_kwargs}")

    summary_rows = []

    for sub in subjects:
        print(f"\nSubject: {sub}")
        
        # We manually walk the directory structure or use simple glob since we know where they are
        # structure: derivatives/<selected-step-2>/sub-X/[ses-Y]/...fif
        sub_dir = input_root / f"sub-{sub}"
        if not sub_dir.exists():
            print(f"  Input directory not found: {sub_dir}")
            continue

        # Find .fif files recursively
        fif_files = sorted(
            path for path in sub_dir.rglob("*.fif")
            if selection.matches(path)
            and (current_inputs is None or path.resolve() in current_inputs)
        )
        
        if not fif_files:
            print(f"  No FIF files found in {sub_dir}")
            continue

        for fif_path in fif_files:
            # Check for MNE split file naming convention: ends with -<digit>.fif
            # e.g., ..._raw-1.fif
            if re.search(r'-\d+\.fif$', fif_path.name):
                # We assume the base file (without -1) exists and will be processed (or has been).
                # The base file usually ends in _raw.fif or _meg.fif without the -<digit>.
                print(f"  Skipping split part file: {fif_path.name}")
                continue

            print(f"  Processing: {fif_path.name}")
            raw = None
            try:
                # Read raw
                raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
                
                # Find events
                # Pass kwargs dynamically. If stim_channel is not in raw, this might error or return empty.
                events = mne.find_events(raw, **find_events_kwargs)
                
                if len(events) == 0:
                    print("    No events found; leaving the event output unwritten.")
                    summary_rows.append({
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                        "subject": sub,
                        "input_file": str(fif_path),
                        "events_found": 0,
                        "output_eve": "",
                        "status": "no_events",
                    })
                    continue
                else:
                    print(f"    Found {len(events)} events.")

                # Construct output path
                # Replicate entity structure
                # We can try to parse entities from filename or relative path
                # Relative path from input root: sub-X/ses-Y/filename.fif
                rel_path = fif_path.relative_to(input_root)
                
                # Create corresponding output dir
                out_dir = output_root / rel_path.parent
                out_dir.mkdir(parents=True, exist_ok=True)
                
                # Preserve the source entity order while replacing its
                # derivative description and raw suffix.
                parts = fif_path.stem.split("_")
                while parts and parts[-1] in {"meg", "raw"}:
                    parts.pop()
                parts = [part for part in parts if not part.startswith("desc-")]
                base = "_".join([*parts, f"desc-{output_desc}", "events"])
                
                eve_path = out_dir / f"{base}.eve"
                tsv_path = out_dir / f"{base}_detail.tsv"
                existing_pair = (eve_path.exists(), tsv_path.exists())
                complete_pair = all(
                    path.is_file() and path.stat().st_size > 0
                    for path in (eve_path, tsv_path)
                ) if any(existing_pair) else False
                if any(existing_pair) and not args.overwrite:
                    status = "skipped_existing_output" if complete_pair else "incomplete_existing_output"
                    print(f"    {status} for {fif_path.name}; use --overwrite to rebuild.")
                    summary_rows.append({
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                        "subject": sub,
                        "input_file": str(fif_path),
                        "events_found": "",
                        "output_eve": str(eve_path) if eve_path.is_file() else "",
                        "status": status,
                    })
                    continue
                
                # Write
                mne.write_events(eve_path, events, overwrite=args.overwrite)
                
                # Create detail TSV
                # columns: sample, onset, duration unused, value
                # We can add more if needed
                df = pd.DataFrame(events, columns=["sample", "prev", "event_id"])
                df["onset"] = (df["sample"] - raw.first_samp) / raw.info["sfreq"]
                df.to_csv(tsv_path, sep="\t", index=False)
                
                summary_rows.append({
                
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "subject": sub,
                    "input_file": str(fif_path),
                    "events_found": len(events),
                    "output_eve": str(eve_path),
                    "status": "success"
                })
                
            except Exception as e:
                print(f"    Failed to process {fif_path.name}: {e}")
                summary_rows.append({
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "subject": sub,
                    "input_file": str(fif_path),
                    "events_found": 0,
                    "output_eve": "",
                    "status": f"error: {e}"
                })
            finally:
                if raw is not None:
                    raw.close()

    # Saving summary: rows of the recordings processed now replace their
    # previous rows, the other recordings keep theirs (stage 10 only epochs
    # events listed here).
    for row in summary_rows:
        row["mne_version"] = mne.__version__
    sum_path = output_root / "events_summary.csv"
    merged = merge_summary_rows(sum_path, summary_rows, ("subject", "input_file"), [
        "timestamp", "subject", "input_file", "events_found", "output_eve", "status", "mne_version",
    ])
    print(f"\nSummary saved to: {sum_path} ({len(merged)} rows, {len(summary_rows)} from this run)")
    render_pipeline_report(CFG, config_path, Path(__file__).stem)

if __name__ == "__main__":
    main()
