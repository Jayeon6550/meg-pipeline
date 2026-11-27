# 3-kit_compute_events_single_channel.py
# Create MNE events (N x 3) from detected trigger pulses and save with mne.write_events

import argparse
import os
import re
from pathlib import Path
import json
import numpy as np
import pandas as pd
import yaml
import mne

# --- ADDED: headless plotting backend for saving figures without GUI
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


from mne_bids import get_entity_vals
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
mne.viz.set_browser_backend("matplotlib")


from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    bids_name_from_entities,
    parse_bids_entities_from_name,
    merge_summary_rows,
    resolve_events_pair_with_joint_fallback,
    detect_pulses_on_channel, resolve_events_json_with_fallback,
)

parser = argparse.ArgumentParser(
    description="Build MNE events from detected single-channel trigger pulses."
)
parser.add_argument(
    "--config", "-c",
    type=str,
    default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
    help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
)
parser.add_argument(
    "--desc", type=str, default=None,
    help="BIDS 'desc' tag for outputs (default: events.desc from YAML, then 'autopulses')."
)
parser.add_argument(
    "--overwrite", action="store_true",
    help="Overwrite existing event files."
)
args = parser.parse_args()

# --- Load config / resolve BIDS root ---
config_path = Path(args.config).expanduser()
if not config_path.exists():
    raise FileNotFoundError(f"Config file not found: {config_path}")
with open(config_path, "r") as f:
    CFG = yaml.safe_load(f) or {}
args.desc = args.desc or str((CFG.get("events") or {}).get("desc") or "autopulses")
# BIDS events.tsv files of the lab's stimulus scripts carry, per event, the
# delay between the event (sound start, button read) and the video frame
# that carried its trigger (column trigger_delay, s; the events.json
# OnsetRule: onset = pulse time - trigger_delay). Applied when present.
APPLY_TRIGGER_DELAY = str((CFG.get("events") or {}).get("apply_trigger_delay", True)).strip().lower() not in (
    "false", "0", "no", "off")


_DERIVED_ENTITIES = re.compile(r"_(proc|rec|space|desc)-[^_]+")


def _events_tsv_for(raw_path) -> Path | None:
    """The BIDS ``*_events.tsv`` of a ``*_meg.<ext>`` recording.

    A derived variant of the recording (stage 0's ``proc-CALMnoisereduction``
    CON) shares the events table of the original: ``proc``/``rec``/``space``/
    ``desc`` are dropped from the name before looking next to the file, then
    in the raw dataset folder of the same subject/session.
    """
    raw_path = Path(raw_path)
    stem = raw_path.name.split(".")[0]
    if stem.endswith("_meg"):
        stem = stem[: -len("_meg")]
    base = _DERIVED_ENTITIES.sub("", stem)
    candidates = [raw_path.with_name(stem + "_events.tsv"), raw_path.with_name(base + "_events.tsv")]
    # a derived CON lives under derivatives/...: look in the dataset's own meg folder as well
    ent = parse_bids_entities_from_name(raw_path)
    if ent.get("subject"):
        folder = Path(bids_root) / f"sub-{ent['subject']}"   # bids_root: module global, set before any call
        if ent.get("session"):
            folder = folder / f"ses-{ent['session']}"
        candidates.append(folder / C.DATATYPE / (base + "_events.tsv"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _apply_trigger_delays(detail_rows, raw_path, sfreq):
    """Move every detected pulse to the event it marks (pulse - trigger_delay).

    Pulses of one trigger channel are matched in order with the events.tsv
    rows of that channel (``channel`` column, else ``value``); a channel whose
    counts differ is left uncorrected and reported. Returns a note for the
    index table ('' when nothing applied)."""
    if not APPLY_TRIGGER_DELAY:
        return "trigger_delay correction disabled (events.apply_trigger_delay: false)"
    tsv = _events_tsv_for(raw_path)
    if tsv is None:
        return "no events.tsv for this recording; trigger_delay not applied"
    try:
        table = pd.read_csv(tsv, sep="\t", dtype=str, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001
        return f"events.tsv unreadable ({type(exc).__name__}); no trigger_delay correction"
    if "trigger_delay" not in table.columns:
        return ""
    key_col, detail_key = ("channel", "channel_kit") if "channel" in table.columns else ("value", "event_id")
    keys = table[key_col].astype(str).str.replace("KIT", "", regex=False).str.strip()
    by_key = {}
    for row in sorted(detail_rows, key=lambda r: r["sample"]):
        by_key.setdefault(str(row[detail_key]).replace("KIT", "").strip(), []).append(row)
    corrected, mismatched, shifts = 0, [], []
    for key, rows in by_key.items():
        delays = table.loc[keys == key, "trigger_delay"].tolist()
        if len(delays) != len(rows):
            mismatched.append(f"{key}: {len(rows)} pulses vs {len(delays)} events.tsv rows")
            continue
        for row, text in zip(rows, delays):
            try:
                delay = float(text)
            except ValueError:
                delay = 0.0  # n/a: no measured delay (treated as 0, as the events.json says)
            shift = int(round(delay * sfreq))
            row["sample_pulse"] = row["sample"]
            row["trigger_delay_ms"] = round(delay * 1000.0, 3)
            row["sample"] = int(row["sample"]) - shift
            row["onset_s"] = float(row["onset_s"]) - shift / sfreq
            corrected += 1
            shifts.append(delay * 1000.0)
    parts = []
    if corrected:
        parts.append(f"trigger_delay applied to {corrected} events (median {np.median(shifts):.1f} ms, "
                     f"range {min(shifts):.1f} to {max(shifts):.1f} ms)")
    if mismatched:
        parts.append("not corrected: " + "; ".join(mismatched))
    return "; ".join(parts)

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
bids_root = str(root / project_name)
print(f"Resolved BIDS root: {bids_root}")



# --- ADDED: plotting configuration (with sensible defaults)
plot_cfg = (CFG.get("plots") or {})
SAVE_STIM_PLOTS: bool = plot_cfg.get("save_stim_plots", True)
STIM_PLOT_FORMAT: str = str(plot_cfg.get("format", "pdf")).lower()  # 'pdf' by default
STIM_PLOT_DURATION: float = float(plot_cfg.get("duration_s", getattr(C, "DEFAULT_TIME_SCALE", 10.0)))
STIM_PLOT_SCALING_MISC = plot_cfg.get("misc_scaling", getattr(C, "DEFAULT_MISC_CHANNELS_AMPLITUDE_SCALE", 1.0))
STIM_PLOT_CHANNELS = plot_cfg.get("channels_mne", getattr(C, "trigger_channels_MNE", []))
STIM_PLOT_SUBDIR = plot_cfg.get("subdir", "figures")  # keep under derivatives/.../figures


# Subjects
sub_cfg = CFG.get("subjects", {}) or {}
include = sub_cfg.get("include") or []
exclude = set(sub_cfg.get("exclude") or [])
all_subjects = get_entity_vals(bids_root, entity_key="subject")
subjects = sorted(s for s in (include or all_subjects) if s not in exclude)

# Optional filters
selection = BidsSelection.from_config(CFG)
subjects = selection.filter_subjects(subjects)
print(f"Subjects to process ({len(subjects)}): {subjects}")

# Output root
script_name = Path(__file__).stem
DERIV_ROOT = Path(bids_root) / "derivatives" / script_name
DERIV_ROOT.mkdir(parents=True, exist_ok=True)


from datetime import datetime

# Save a copy of the config file with timestamp
timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
config_save_path = config_copy_dir(DERIV_ROOT) / f"config_{timestamp_str}.yml"
with open(config_save_path, 'w') as f:
    yaml.dump(CFG, f, default_flow_style=False)
print(f"Saved copy of config to: {config_save_path}")

# Event ID mapping: use KIT channel number as event code (224..231)
KIT_EVENT_CODE = {kit: kit for kit in C.trigger_channels_KIT}

index_rows = []

for sub in subjects:
    print("\n" + "="*70)
    print(f"Subject: {sub}")
    print("="*70)

    try:
        raw_matches = selection.find_matching_paths(
            bids_root,
            datatypes=C.DATATYPE,
            subjects=sub,
            extensions=tuple(C.MEG_EXTENSIONS),
        )
    except Exception as exc:
        index_rows.append({
            "subject": sub, "file": "", "status": "failed_searching_raw",
            "n_events": 0, "comments": f"{type(exc).__name__}: {exc}",
        })
        print(f"Could not search MEG files for sub-{sub}: {exc}")
        continue
    if not raw_matches:
        print(f"No MEG files found for sub-{sub}.")
        continue

    for raw_match in raw_matches:
        entities = raw_match.entities or {}
        raw_path = raw_match.fpath
        print(f"\n--- Processing: {raw_path}")
        stim_plot_path = None

        # Use the *paired* selection (JSON+table) from your sanity checker
        json_path, scope = resolve_events_json_with_fallback(raw_match=raw_match,
                                                                             bids_root=bids_root)
        if not json_path:
            print(f" Missing events.json file for {raw_path} — skipping.")
            index_rows.append({
                "subject": sub, "file": str(raw_path), "status": "skipped_missing_events_json",
                "n_events": 0, "comments": "No matching events JSON metadata was found",
            })
            continue

        try:
            with open(json_path, "r", encoding="utf-8") as jf:
                meta = json.load(jf)
            if not isinstance(meta, dict):
                raise ValueError("Events JSON must contain an object")
        except (OSError, ValueError, TypeError) as exc:
            index_rows.append({
                "subject": sub, "file": str(raw_path),
                "status": "invalid_events_json", "n_events": 0,
                "comments": f"{type(exc).__name__}: {exc}",
            })
            print(f"Invalid events JSON for {raw_path}: {exc}")
            continue
        trig_mode = str(meta.get("TriggerMode", "")).strip().lower().replace("-", "_").replace(" ", "_")
        if trig_mode != "single_channel":
            print(f" TriggerMode='{trig_mode}' → not single_channel; skipping.")
            index_rows.append({
                "subject": sub, "file": str(raw_path), "status": "skipped_wrong_trigger_mode",
                "n_events": 0, "comments": f"TriggerMode={trig_mode or '<missing>'}",
            })
            continue

        try:
            raw = mne.io.read_raw_kit(raw_path, preload=False, verbose=False)
        except Exception as exc:
            index_rows.append({
                "subject": sub, "file": str(raw_path),
                "status": "failed_reading_raw", "n_events": 0,
                "comments": f"{type(exc).__name__}: {exc}",
            })
            print(f"Could not read KIT data for {raw_path}: {exc}")
            continue
        sfreq = raw.info["sfreq"]

        if SAVE_STIM_PLOTS:
            # Make per-file output directories consistent with your derivatives layout
            out_dir = DERIV_ROOT / (f"sub-{entities.get('subject')}" if entities.get("subject") else "")
            if entities.get("session"):
                out_dir = out_dir / f"ses-{entities['session']}"
            fig_dir = out_dir / STIM_PLOT_SUBDIR
            fig_dir.mkdir(parents=True, exist_ok=True)

            # Build a base name consistent with events files below
            out_entities = {k: v for k, v in (entities or {}).items() if v}

            def set_if(val, key):
                if val not in (None, "", "n/a"):
                    out_entities[key] = val

            set_if(getattr(raw_match, "task", None),        "task")
            set_if(getattr(raw_match, "run", None),         "run")
            set_if(getattr(raw_match, "acquisition", None), "acq")
            set_if(getattr(raw_match, "processing", None),  "proc")
            set_if(getattr(raw_match, "space", None),       "space")
            set_if(getattr(raw_match, "split", None),       "split")
            set_if(getattr(raw_match, "recording", None),   "rec")
            if "processing" in out_entities and "proc" in out_entities:
                out_entities.pop("processing", None)

            key_order = ["subject", "session", "task", "acq", "run", "proc", "rec", "space", "split"]
            prefix = {"subject": "sub", "session": "ses", "task": "task", "acq": "acq",
                      "run": "run", "proc": "proc", "rec": "rec", "space": "space", "split": "split"}

            parts = []
            for k in key_order:
                v = out_entities.get(k, None)
                if v not in (None, "", "n/a"):
                    parts.append(f"{prefix[k]}-{v}")
            # Keep parallel naming with events (but use 'stimplot' descriptor)
            parts.append("desc-stimplot")
            base_plot = "_".join(parts)

            # Final path
            stim_plot_path = fig_dir / f"{base_plot}.{STIM_PLOT_FORMAT}"

            # Choose channels to plot: default to your trigger MNE names
            picks = [ch for ch in (STIM_PLOT_CHANNELS or []) if ch in raw.ch_names]
            if not picks:
                print("  [PLOT] No requested stim/trigger channels present — skipping plot save.")
            else:
                print(f"  [PLOT] Saving stimulus/trigger channels plot → {stim_plot_path.name}")
                try:
                    # Use non-interactive browser; save the figure
                    browser = raw.plot(
                        picks=picks,
                        block=False,   # do not block execution
                        show=False,    # do not open a GUI window
                        scalings={"misc": STIM_PLOT_SCALING_MISC},
                        duration=STIM_PLOT_DURATION,
                    )
                    # mne's browser object has a `.fig` attribute; be defensive
                    fig = getattr(browser, "fig", browser)
                    fig.savefig(stim_plot_path, dpi=300, bbox_inches="tight")
                    # Explicit close to free memory in batch runs
                    import matplotlib.pyplot as plt
                    plt.close(fig)
                except Exception as err:
                    print(f"  [PLOT] Failed to save stim plot ({type(err).__name__}): {err}")
                    stim_plot_path = None


        # Detect pulses on each trigger channel and assemble events array
        events_list = []
        detail_rows = []

        try:
            for ch_mne in C.trigger_channels_MNE:
                if ch_mne not in raw.ch_names:
                    print(f"Warning: {ch_mne} missing; skipping.")
                    continue

                pulses, thr_hi, thr_lo, metrics = detect_pulses_on_channel(
                    raw, ch_mne, baseline_s=(0.0, 10.0)
                )
                kit_ch = C.KIT_from_MNE[ch_mne]
                event_code = KIT_EVENT_CODE.get(kit_ch, 0)

                for m in metrics:
                    smp = int(m["start"])
                    event_sample = raw.first_samp + smp
                    events_list.append([event_sample, 0, int(event_code)])
                    detail_rows.append({
                        "sample": event_sample,
                        "onset_s": smp / sfreq,
                        "channel_mne": ch_mne,
                        "channel_kit": kit_ch,
                        "event_id": int(event_code),
                        "width_ms": m["width_ms"],
                        "amp_max": m["amp_max"],
                        "amp_mean": m["amp_mean"],
                    })
        except Exception as exc:
            index_rows.append({
                "subject": sub, "file": str(raw_path),
                "status": "failed_detecting_pulses", "n_events": 0,
                "comments": f"{type(exc).__name__}: {exc}",
            })
            print(f"Pulse detection failed for {raw_path}: {exc}")
            raw.close()
            continue

        if not events_list:
            print(f"  No pulses detected for {raw_path} — skipping output.")
            index_rows.append({
                "subject": sub, "file": str(raw_path), "status": "no_triggers_detected",
                "n_events": 0, "comments": "No pulses detected; no event file was written",
                "stim_plot": str(stim_plot_path) if stim_plot_path and stim_plot_path.is_file() else "",
            })
            raw.close()
            continue

        delay_note = _apply_trigger_delays(detail_rows, raw_path, sfreq)
        if delay_note:
            print("  " + delay_note)
        events = np.asarray(sorted(([int(r["sample"]), 0, int(r["event_id"])] for r in detail_rows),
                                   key=lambda r: r[0]), dtype=int)


        # --- Build a fully disambiguating entity set for the output basename
        out_entities = {k: v for k, v in (entities or {}).items() if v}

        def set_if(val, key):
            if val not in (None, "", "n/a"):
                out_entities[key] = val

        # Normalize BIDSPath attrs into canonical BIDS entity keys
        set_if(getattr(raw_match, "task", None),        "task")
        set_if(getattr(raw_match, "run", None),         "run")
        set_if(getattr(raw_match, "acquisition", None), "acq")    # acq-*
        set_if(getattr(raw_match, "processing", None),  "proc")   # proc-*
        set_if(getattr(raw_match, "space", None),       "space")  # space-*
        set_if(getattr(raw_match, "split", None),       "split")  # split-*
        set_if(getattr(raw_match, "recording", None),   "rec")    # rec-*
        # Prefer "proc" over "processing" if both exist to avoid duplicates
        if "processing" in out_entities and "proc" in out_entities:
            out_entities.pop("processing", None)

        # --- Debug: show how we got here
        print("[DEBUG] raw_match.fpath:", raw_path)
        print("[DEBUG] raw_match fields:",
              "task=", getattr(raw_match, "task", None),
              "run=", getattr(raw_match, "run", None),
              "acq=", getattr(raw_match, "acquisition", None),
              "proc=", getattr(raw_match, "processing", None),
              "rec=", getattr(raw_match, "recording", None),
              "split=", getattr(raw_match, "split", None))
        print("[DEBUG] entities (original):", entities)
        print("[DEBUG] out_entities (used for naming):", out_entities)

        # --- Build basename manually (don’t rely on bids_name_from_entities)
        key_order = ["subject", "session", "task", "acq", "run", "proc", "rec", "space", "split"]
        prefix = {
            "subject": "sub",
            "session": "ses",
            "task": "task",
            "acq": "acq",
            "run": "run",
            "proc": "proc",
            "rec": "rec",
            "space": "space",
            "split": "split",
        }
        parts = []
        for k in key_order:
            v = out_entities.get(k, None)
            if v not in (None, "", "n/a"):
                parts.append(f"{prefix[k]}-{v}")

        # Add desc + “events” tag to the basename (mirrors prior behavior)
        parts.append(f"desc-{args.desc}_events")
        base = "_".join(parts)

        # Output paths (BIDS-ish names in derivatives)
        out_dir = DERIV_ROOT / (f"sub-{entities.get('subject')}" if entities.get("subject") else "")
        if entities.get("session"):
            out_dir = out_dir / f"ses-{entities['session']}"
        out_dir.mkdir(parents=True, exist_ok=True)

        eve_path = out_dir / (base + ".eve")        # text events file
        tsv_path = out_dir / (base + "_detail.tsv") # optional richer table
        print("[DEBUG] output base:", base)
        print("[DEBUG] will write:", "eve=", eve_path, "tsv=", tsv_path)

        # Optional guard so re-runs don’t crash if you didn’t pass --overwrite
        existing_pair = (eve_path.exists(), tsv_path.exists())
        complete_pair = all(
            path.is_file() and path.stat().st_size > 0 for path in (eve_path, tsv_path)
        ) if any(existing_pair) else False
        if any(existing_pair) and not args.overwrite:
            status = "skipped_existing_output" if complete_pair else "incomplete_existing_output"
            message = (
                "Complete output pair already exists"
                if complete_pair else "Partial or empty output pair; pass --overwrite to rebuild it"
            )
            print(f"  {message} for {base}.")
            index_rows.append({
                "subject": sub, "file": str(raw_path), "status": status,
                "events_eve": str(eve_path) if eve_path.is_file() else "",
                "detail_tsv": str(tsv_path) if tsv_path.is_file() else "",
                "n_events": "", "comments": message,
                "stim_plot": str(stim_plot_path) if stim_plot_path and stim_plot_path.is_file() else "",
            })
            raw.close()
            continue

        try:
            # Write the canonical MNE events file and its audit table.
            mne.write_events(str(eve_path), events, overwrite=args.overwrite)
            print(f"Wrote MNE events: {eve_path} (n={len(events)})")
            pd.DataFrame(detail_rows).sort_values("sample").to_csv(
                tsv_path, sep="\t", index=False
            )
            print(f"Wrote detail TSV: {tsv_path}")
        except Exception as exc:
            index_rows.append({
                "subject": sub, "file": str(raw_path),
                "status": "failed_writing_output", "n_events": 0,
                "events_eve": str(eve_path) if eve_path.is_file() else "",
                "detail_tsv": str(tsv_path) if tsv_path.is_file() else "",
                "comments": f"{type(exc).__name__}: {exc}",
            })
            print(f"Could not save event outputs for {raw_path}: {exc}")
            raw.close()
            continue


        index_rows.append({
            "subject": entities.get("subject"),
            "file": str(raw_path),
            "status": "created",
            "events_eve": str(eve_path),
            "detail_tsv": str(tsv_path),
            "n_events": int(len(events)),
            "stim_plot": str(stim_plot_path) if stim_plot_path and stim_plot_path.is_file() else "",
            "comments": delay_note,
        })
        raw.close()

# Write the index: the recordings processed now replace their rows, every other
# recording keeps its row (a run on one subject does not drop the others).
idx_path = DERIV_ROOT / "auto_events_index.csv"
for record in index_rows:
    record["mne_version"] = mne.__version__
merged = merge_summary_rows(idx_path, index_rows, ("subject", "file"), [
    "subject", "file", "status", "events_eve", "detail_tsv", "n_events",
    "stim_plot", "comments", "mne_version",
])
print(f"\nWrote events index: {idx_path} ({len(merged)} rows, {len(index_rows)} from this run)")

render_pipeline_report(CFG, config_path, Path(__file__).stem)
