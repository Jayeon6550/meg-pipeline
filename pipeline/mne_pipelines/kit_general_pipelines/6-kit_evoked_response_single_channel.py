# kit_epochs_evoked_from_config.py
# Build epochs & evoked from FIFF and .eve (from triggers_to_events), configurable via YAML.
# Supports per-event-type epoch windows via epoching.windows in config.

import argparse
import csv
import os
from pathlib import Path
from datetime import datetime
import yaml
import pandas as pd
import numpy as np
import mne
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    current_summary_output_paths,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

DESC_EPOCHS = "epo"   # desc-epo in output epochs names
DESC_EVOKED = "evk"   # desc-evk in output evoked names

# ------------------------------- helpers -------------------------------
def _ts():
    return datetime.now().isoformat(timespec="seconds")

def _append_subject_log(sub_log_path: Path, lines: list[str]):
    sub_log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sub_log_path, "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln.rstrip() + "\n")

def _events_basename_from_entities(ent: dict, events_desc: str) -> str:
    # replicate triggers_to_events filename assembly (ordering & prefixes)
    key_order = ["subject", "session", "task", "acq", "run", "proc", "rec", "split"]
    prefix = {"subject": "sub", "session": "ses", "task": "task", "acq": "acq",
              "run": "run", "proc": "proc", "rec": "rec", "split": "split"}
    parts = []
    for k in key_order:
        v = ent.get(k)
        if v not in (None, "", "n/a"):
            parts.append(f"{prefix[k]}-{v}")
    parts.append(f"desc-{events_desc}_events")
    return "_".join(parts)


_RECORDING_ENTITIES = (
    "subject", "session", "task", "acq", "run", "proc", "rec", "space", "split"
)


def _same_recording(candidate: Path, input_entities: dict, events_desc: str) -> bool:
    """Match BIDS entities without depending on the filename entity order."""
    event_entities = parse_bids_entities_from_name(candidate)
    return (
        event_entities.get("description") == events_desc
        and all(
            event_entities.get(key) == input_entities.get(key)
            for key in _RECORDING_ENTITIES
        )
    )

def _normalize_windows_dict(wins_cfg):
    """Return a dict {event_code_str: {'tmin': float, 'tmax': float, 'baseline': (a,b)|None}}"""
    if not wins_cfg:
        return {}
    out = {}
    for k, v in wins_cfg.items():
        code_str = str(k)
        tmin = float(v.get("tmin"))
        tmax = float(v.get("tmax"))
        bl = v.get("baseline", None)
        baseline = None if bl in (None, "", [], "null") else (float(bl[0]), float(bl[1]))
        out[code_str] = {"tmin": tmin, "tmax": tmax, "baseline": baseline}
    return out

# ------------------------------- main -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Compute epochs and evoked from FIFF + .eve created by triggers_to_events; supports per-event windows."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Overwrite existing epochs/evoked files."
    )
    args = parser.parse_args()

    cfg_path = Path(args.config).expanduser()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with open(cfg_path, "r") as f:
        CFG = yaml.safe_load(f) or {}
    print(f"Loaded config from: {cfg_path.resolve()}")

    # Project root
    proj = CFG.get("project", {}) or {}
    root_override = proj.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = cfg_path.resolve().parent / root
    else:
        env_name = proj.get("root_env", "MEG_DATA")
        env_val = os.getenv(env_name)
        if not env_val:
            raise EnvironmentError(f"{env_name} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = cfg_path.resolve().parent / root
    root = root.resolve()
    project_name = proj["name"]
    bids_root = str(root / project_name)
    print(f"Resolved BIDS root: {bids_root}")

    # Subject selection
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []   # [] => all subjects found under derivatives
    exclude = set(sub_cfg.get("exclude") or [])

    # Optional BIDS selectors
    selection = BidsSelection.from_config(CFG)

    # Events desc used when writing .eve
    events_cfg = CFG.get("events", {}) or {}
    events_desc = str(
        events_cfg.get("desc")
        or ("sti014" if events_cfg.get("source") == "sti014" else "autopulses")
    )

    # Epoching parameters
    ep_cfg = CFG.get("epoching", {}) or {}
    # Global defaults (used when code not in windows)
    tmin_def = float(ep_cfg.get("tmin", -0.2))
    tmax_def = float(ep_cfg.get("tmax", 0.8))
    bl_def   = ep_cfg.get("baseline", [-0.2, 0.0])
    baseline_def = None if bl_def in (None, "", [], "null") else (float(bl_def[0]), float(bl_def[1]))
    preload = bool(ep_cfg.get("preload", True))
    decim = ep_cfg.get("decim") or 1
    reject = ep_cfg.get("reject", None)
    flat = ep_cfg.get("flat", None)
    picks = ep_cfg.get("picks") or None  # An empty YAML list means MNE's default data picks.

    # Per-event windows
    windows_cfg = _normalize_windows_dict(ep_cfg.get("windows", {}))

    # Input roots: prefer filtered → fallback to kit2fiff
    # Look for renamed folders first
    SRC_FILTERED = Path(bids_root) / "derivatives" / "4-kit_apply_filters"
    if not SRC_FILTERED.exists():
        SRC_FILTERED = Path(bids_root) / "derivatives" / "filtered_data"

    SRC_KIT2FIFF = resolve_kit2fiff_derivative_root(bids_root, CFG)
    current_filtered_outputs = current_summary_output_paths(
        SRC_FILTERED, "filter_summary.csv", "out_fif"
    )
    current_step2_outputs = current_summary_output_paths(
        SRC_KIT2FIFF, "kit2fiff_summary.csv", "fif_out"
    )
    failed_filter_sources = set()
    filter_summary_path = SRC_FILTERED / "filter_summary.csv"
    if filter_summary_path.is_file():
        try:
            with filter_summary_path.open("r", newline="", encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream):
                    if row.get("status") == "error" and row.get("in_fif"):
                        failed_filter_sources.add(Path(row["in_fif"]).resolve())
        except (OSError, csv.Error) as exc:
            print(f"Could not inspect filter failures in {filter_summary_path}: {exc}")

    # The single-channel, multi-channel, and STI014 branches each write their
    # own event tree. Resolve the matching recording, and reject ambiguity.
    event_sources = {
        "single_channel": "5-kit_compute_events_single_channel",
        "multi_channel": "5-kit_compute_events_multi_channel",
        "sti014": "5-a-kit_compute_events_STI014",
        "legacy": "triggers_to_events",
    }
    requested_source = events_cfg.get("source")
    if requested_source is not None and requested_source not in event_sources:
        raise ValueError(
            f"events.source must be one of {', '.join(event_sources)} or null"
        )
    source_names = (
        [event_sources[requested_source]] if requested_source is not None
        else list(event_sources.values())
    )
    event_roots = [Path(bids_root) / "derivatives" / name for name in source_names]

    # Output root
    script_name = Path(__file__).stem
    OUT_ROOT = Path(bids_root) / "derivatives" / script_name
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    # Save a copy of the config file with timestamp
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(OUT_ROOT) / f"config_{timestamp_str}.yml"
    with open(config_save_path, 'w') as f:
        yaml.dump(CFG, f, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    # Discover subjects from available FIFFs
    sub_dirs = []
    if SRC_FILTERED.exists():
        sub_dirs += [p for p in SRC_FILTERED.glob("sub-*") if p.is_dir()]
    if SRC_KIT2FIFF.exists():
        sub_dirs += [p for p in SRC_KIT2FIFF.glob("sub-*") if p.is_dir()]
    subjects_all = sorted({p.name.replace("sub-", "") for p in sub_dirs})
    subjects = sorted(s for s in (include or subjects_all) if s not in exclude)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    summary_rows = []

    for sub in subjects:
        print("\n" + "=" * 70)
        print(f"Subject: {sub}")
        print("=" * 70)

        # Pick each selected recording once. A filtered copy takes precedence
        # over its KIT-to-FIFF source; other selected recordings still fall back.
        filtered_subject = SRC_FILTERED / f"sub-{sub}"
        kit_subject = SRC_KIT2FIFF / f"sub-{sub}"
        selected_files = {}
        for source_root in (kit_subject, filtered_subject):
            if not source_root.exists():
                continue
            allowed = (
                current_filtered_outputs if source_root == filtered_subject
                else current_step2_outputs
            )
            for path in sorted(source_root.rglob("*.fif")):
                if allowed is not None and path.resolve() not in allowed:
                    continue
                if path.stem.rsplit("-", 1)[-1].isdigit() or not selection.matches(path):
                    continue  # MNE reads split part files through the base FIF.
                if source_root == kit_subject and path.resolve() in failed_filter_sources:
                    print(f"Skipping unfiltered fallback after failed filtering: {path}")
                    summary_rows.append({
                        "timestamp": _ts(), "subject": sub, "raw_in": str(path),
                        "status": "blocked_failed_filter",
                        "message": "Stage 4 reported a filtering error; rerun stage 4 with --overwrite",
                    })
                    continue
                entities = parse_bids_entities_from_name(path)
                recording_key = tuple(
                    entities.get(key)
                    for key in _RECORDING_ENTITIES
                )
                selected_files[recording_key] = path
        fif_files = sorted(selected_files.values())
        if not fif_files:
            print(f"No FIFF files matching bids_selection for sub-{sub}; skipping.")
            continue

        sub_out_root = OUT_ROOT / f"sub-{sub}"
        sub_log = sub_out_root / "epochs_evoked_log.txt"

        for fif_path in fif_files:
            ent = parse_bids_entities_from_name(fif_path)

            out_dir = sub_out_root
            if ent.get("session"):
                out_dir = out_dir / f"ses-{ent['session']}"
            out_dir.mkdir(parents=True, exist_ok=True)

            event_candidates = []
            for event_root in event_roots:
                eve_dir = event_root / f"sub-{sub}"
                if ent.get("session"):
                    eve_dir /= f"ses-{ent['session']}"
                event_candidates.extend(
                    candidate for candidate in eve_dir.glob("*_events.eve")
                    if _same_recording(candidate, ent, events_desc)
                )
            if len(event_candidates) != 1:
                if event_candidates:
                    message = (
                        f"Ambiguous events: {', '.join(map(str, event_candidates))}; "
                        "set events.source in the config to choose one."
                    )
                    status = "ambiguous_events"
                else:
                    message = f"Missing desc-{events_desc} events"
                    status = "missing_events"
                print(f"{message} for {fif_path.name} — skipping.")
                summary_rows.append({
                    "timestamp": _ts(), "subject": ent.get("subject", sub),
                    "session": ent.get("session", ""), "task": ent.get("task", ""),
                    "run": ent.get("run", ""), "split": ent.get("split", ""),
                    "proc": ent.get("proc", ""), "raw_in": str(fif_path),
                    "status": status, "message": message,
                })
                continue
            eve_path = event_candidates[0]

            # Base output names (we'll add _ev<code> for epochs files when windows differ)
            ent_for_names = ent.copy()
            base_epochs_fname = build_fif_output_name_from_entities(ent_for_names, DESC_EPOCHS).replace(".fif", "_epo.fif")
            evoked_fname = build_fif_output_name_from_entities(ent_for_names, DESC_EVOKED).replace(".fif", "_ave.fif")
            evoked_out = out_dir / evoked_fname
            if evoked_out.exists() and not args.overwrite:
                print(f"Existing evoked output for {fif_path.name}; skipping (use --overwrite).")
                summary_rows.append({
                    "timestamp": _ts(), "subject": ent.get("subject", sub),
                    "session": ent.get("session", ""), "task": ent.get("task", ""),
                    "run": ent.get("run", ""), "split": ent.get("split", ""),
                    "proc": ent.get("proc", ""), "raw_in": str(fif_path),
                    "eve_in": str(eve_path), "evoked_out": str(evoked_out),
                    "status": "skipped_existing_output",
                    "message": "Complete evoked output already exists",
                })
                continue

            # Load raw and all events
            raw = None
            try:
                raw = mne.io.read_raw_fif(fif_path, preload=True, verbose=False)
                events_all = mne.read_events(str(eve_path))
            except Exception as e:
                if raw is not None:
                    raw.close()
                print(f"Error loading inputs for {fif_path.name}: {e}")
                summary_rows.append({
                    "timestamp": _ts(), "subject": ent.get("subject", sub),
                    "session": ent.get("session", ""), "task": ent.get("task", ""),
                    "run": ent.get("run", ""), "split": ent.get("split", ""),
                    "proc": ent.get("proc", ""), "raw_in": str(fif_path),
                    "eve_in": str(eve_path), "status": "failed_loading_input",
                    "message": str(e),
                })
                continue

            # Group by event code (3rd column)
            codes_present = np.unique(events_all[:, 2]).tolist()

            evokeds_for_file = []
            per_code_info = []

            for code in codes_present:
                code_str = str(int(code))

                # Window for this code
                if code_str in windows_cfg:
                    cfg = windows_cfg[code_str]
                    tmin = cfg["tmin"]; tmax = cfg["tmax"]; baseline = cfg["baseline"]
                else:
                    tmin = tmin_def; tmax = tmax_def; baseline = baseline_def

                # Select events for this code
                ev_code = events_all[events_all[:, 2] == code]

                if ev_code.size == 0:
                    continue

                # Build epochs for this event type
                try:
                    epochs = mne.Epochs(
                        raw,
                        ev_code,
                        event_id=None,  # event codes are embedded in events
                        tmin=tmin,
                        tmax=tmax,
                        baseline=baseline,
                        preload=True if preload else False,
                        picks=picks,
                        decim=decim,
                        reject=reject,
                        flat=flat,
                        verbose=False,
                    )
                    # MNE applies the configured baseline in the Epochs constructor.
                    epochs.drop_bad()
                    if len(epochs) == 0:
                        print(f"No usable epochs for code {code_str} in {fif_path.name}; skipping.")
                        summary_rows.append({
                            "timestamp": _ts(), "subject": ent.get("subject", sub),
                            "session": ent.get("session", ""), "task": ent.get("task", ""),
                            "run": ent.get("run", ""), "split": ent.get("split", ""),
                            "proc": ent.get("proc", ""), "raw_in": str(fif_path),
                            "eve_in": str(eve_path), "ev_code": code_str,
                            "status": "no_usable_epochs",
                            "message": "All candidate epochs were rejected or fell outside the recording",
                        })
                        continue

                    # Average this condition
                    evk = epochs.average()
                    # Label it with the code in the comment so it's easy to spot later
                    evk.comment = f"code-{code_str}"

                    evokeds_for_file.append(evk)

                    # Save epochs per-condition (so mixed windows are allowed)
                    # Append _ev<code> before _epo.fif
                    epochs_fname = base_epochs_fname.replace("_epo.fif", f"_ev{code_str}_epo.fif")
                    epochs_out = out_dir / epochs_fname
                    if epochs_out.exists() and not args.overwrite:
                        print(f"  Exists → {epochs_out.name} (skip; use --overwrite)")
                    else:
                        epochs.save(str(epochs_out), overwrite=True)
                        print(f"✓ Saved epochs: {epochs_out}  (n={len(epochs)})")

                    per_code_info.append({
                        "code": code_str, "tmin": tmin, "tmax": tmax,
                        "baseline": "" if baseline is None else f"{baseline}",
                        "n_epochs": int(len(epochs)),
                        "epochs_out": str(epochs_out),
                    })

                except Exception as e:
                    print(f"Epoching failed for code {code_str} in {fif_path.name}: {e}")
                    summary_rows.append({
                        "timestamp": _ts(), "subject": ent.get("subject", sub),
                        "session": ent.get("session", ""), "task": ent.get("task", ""),
                        "run": ent.get("run", ""), "split": ent.get("split", ""),
                        "proc": ent.get("proc", ""), "raw_in": str(fif_path),
                        "eve_in": str(eve_path), "ev_code": code_str,
                        "status": "failed_epoching", "message": str(e),
                    })

            # Save all evokeds (one file containing multiple conditions)
            evoked_error = ""
            if evokeds_for_file:
                if evoked_out.exists() and not args.overwrite:
                    print(f"Exists → {evoked_out.name} (skip; use --overwrite)")
                    evoked_error = "Evoked output appeared during processing and was not overwritten"
                else:
                    try:
                        mne.write_evokeds(str(evoked_out), evokeds_for_file, overwrite=True)
                        print(f"Saved evoked: {evoked_out}  (n={len(evokeds_for_file)})")
                    except Exception as exc:
                        evoked_error = str(exc)
                        print(f"Failed to save evoked for {fif_path.name}: {exc}")

            # Log & summary
            for info in per_code_info:
                row = {
                    "timestamp": _ts(),
                    "subject": ent.get("subject", sub),
                    "session": ent.get("session", ""),
                    "task": ent.get("task", ""),
                    "run": ent.get("run", ""),
                    "split": ent.get("split", ""),
                    "proc": ent.get("proc", ""),
                    "raw_in": str(fif_path),
                    "eve_in": str(eve_path),
                    "ev_code": info["code"],
                    "tmin": info["tmin"],
                    "tmax": info["tmax"],
                    "baseline": info["baseline"],
                    "n_epochs": info["n_epochs"],
                    "epochs_out": info["epochs_out"],
                    "evoked_out": str(evoked_out),
                    "status": "failed_evoked" if evoked_error else "created",
                    "message": evoked_error,
                }
                summary_rows.append(row)

                _append_subject_log(sub_log, [
                    f"[{row['timestamp']}] sub={row['subject']} ses={row['session']} run={row['run']} split={row['split']} code={row['ev_code']}",
                    f"  RAW : {row['raw_in']}",
                    f"  EVE : {row['eve_in']}",
                    f"  OUT : epochs={row['epochs_out']}  evoked={row['evoked_out']}",
                    f"  WIN : tmin={row['tmin']}, tmax={row['tmax']}, baseline={row['baseline']}",
                    f"  N   : epochs={row['n_epochs']}",
                    ""
                ])

            # free memory
            try:
                raw.close()
            except Exception:
                pass

    # Root summary
    summary_csv = OUT_ROOT / "epochs_evoked_summary.csv"
    summary_df = pd.DataFrame(summary_rows, columns=[
        "timestamp", "subject", "session", "task", "run", "split", "proc",
        "raw_in", "eve_in", "ev_code", "tmin", "tmax", "baseline",
        "n_epochs", "epochs_out", "evoked_out", "status", "message",
    ])
    summary_df["mne_version"] = mne.__version__
    summary_df.to_csv(summary_csv, index=False)
    print(f"\nWrote summary table: {summary_csv} ({len(summary_rows)} rows)")

    render_pipeline_report(CFG, cfg_path, Path(__file__).stem)
    print("Done.")


if __name__ == "__main__":
    main()
