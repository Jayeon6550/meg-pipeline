# 1-kit_count_sanity_check_single_channel.py
# Run a sanity single-channel trigger count check for an NYUAD-KIT MEG dataset.
#
# Per recording, ``status`` in sanity_check_overview.csv is one of
#   pass       counts per trigger channel and the row order match the events table
#   fail       they do not (the comment names the channels; pulses that were
#              recorded but shorter than the detector's minimum width are listed
#              with their time, width and height)
#   no_events  the recording has no events table or JSON at all (rest, sleep,
#              artefact or empty-room recordings): nothing to check, pass is empty
#   skipped    the events JSON declares another TriggerMode
#   error      the files could not be read
#
# Timing constraints between events (events.json TimingConstraints, see
# trigger_timing.py) are checked on the recordings whose counts and order
# match: timing_status is pass, violations, invalid, not_defined or not_checked,
# and timing_check_overview.csv has one row per recording and constraint.
# Violations are reported; they make the recording fail only with
# trigger_timing.on_violation: fail in the configuration.
#
# The duration of every pulse is also compared with the duration the dataset
# declares (events.json TriggerDuration) and with the one the stimulus computer
# logged (trigger_duration column of the events table). The result is in
# trigger_duration_status (pass, warning, invalid or not_declared) and in the
# timing table; a difference is a warning and never changes the PASS.

import argparse
import os

from pathlib import Path
import json
import yaml
import pandas as pd
import numpy as np

import mne
from mne_bids import get_entity_vals
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    detect_pulses_on_channel,
    resolve_events_pair_with_joint_fallback,
    _glyph,
    bids_name_from_entities,
    merge_summary_rows,
    write_run_log )
from pipeline.mne_pipelines.kit_general_pipelines import trigger_timing


# -------------------------------
# CLI: which config to use
# -------------------------------
parser = argparse.ArgumentParser(
    description="Run sanity single-channel trigger count check for MEG dataset."
)
parser.add_argument(
    "--config", "-c",
    type=str,
    default="pipeline_config_files/config_template.yml",
    help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
)
parser.add_argument("--overwrite", action="store_true", help="Check every selected recording again. Without it, a recording that already has a pass or fail result is skipped unless its recording, events table or events.json changed since.")
args = parser.parse_args()

config_path = Path(args.config).expanduser()
if not config_path.exists():
    raise FileNotFoundError(f"Config file not found: {config_path}")

with open(config_path, "r") as f:
    CFG = yaml.safe_load(f) or {}

print(f"Loaded config from: {config_path.resolve()}")

# -------------------------------
# Resolve dataset root
# -------------------------------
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
bids_root = str(root / project_name)
print(f"Resolved BIDS root: {bids_root}")

# -------------------------------
# Subjects: empty include => ALL
# -------------------------------
sub_cfg = CFG.get("subjects", {}) or {}
include = sub_cfg.get("include") or []
exclude = set(sub_cfg.get("exclude") or [])

all_subjects = get_entity_vals(bids_root, entity_key="subject")
subjects = sorted(s for s in (include or all_subjects) if s not in exclude)

# -------------------------------
# Optional BIDS selections
# -------------------------------
selection = BidsSelection.from_config(CFG)
subjects = selection.filter_subjects(subjects)
print(f"Subjects to process ({len(subjects)}): {subjects}")

# -------------------------------
# Derivatives / logging setup
# -------------------------------
# Derivatives / logging setup
# -------------------------------
script_name = Path(__file__).stem
DERIV_ROOT = Path(bids_root) / "derivatives" / script_name
DERIV_ROOT.mkdir(parents=True, exist_ok=True)

# Import datetime if not already imported (it's not in the original imports)
from datetime import datetime

# Save a copy of the config file with timestamp
timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")


config_save_path = config_copy_dir(DERIV_ROOT) / f"config_{timestamp_str}.yml"
with open(config_save_path, 'w') as f:
    yaml.dump(CFG, f, default_flow_style=False)
print(f"Saved copy of config to: {config_save_path}")







MIN_WIDTH_MS = 3.0  # detect_pulses_on_channel default, as stage 3
TIMING = trigger_timing.timing_settings(CFG)
timing_rows, timing_files = [], []
n_skipped_existing = 0


def _own_events_files(raw_path) -> list[Path]:
    """Events table / JSON written for this recording itself (same BIDS stem)."""
    raw_path = Path(raw_path)
    stem = raw_path.name.rsplit("_", 1)[0]  # drop the _meg.con suffix
    return [raw_path.with_name(f"{stem}_events{ext}") for ext in (".tsv", ".csv", ".json")
            if raw_path.with_name(f"{stem}_events{ext}").is_file()]


# -------------------------------
# Main loop
# -------------------------------
summary_records = []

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
        summary_records.append({
            "subject": sub, "file": "", "status": "error", "pass": False,
            "comments": f"MEG file search failed: {type(exc).__name__}: {exc}",
        })
        print(f"Could not search MEG files for sub-{sub}: {exc}")
        continue
    if not raw_matches:
        print(f"No MEG files found for sub-{sub}.")
        summary_records.append({
            "subject": sub, "file": "", "status": "error", "pass": False,
            "comments": "No MEG files found for selected subject",
        })
        continue

    for raw_match in raw_matches:
        entities = raw_match.entities
        raw_path = raw_match.fpath
        print(f"\n--- Processing: {raw_path}")

        # Resolve a PAIRED table+json with safe fallback
        events_table_path, events_json_path, scope = resolve_events_pair_with_joint_fallback(raw_match, bids_root)

        # A recording checked by an earlier run keeps its result (and its rows of the two
        # tables) unless --overwrite is given or one of its input files changed since.
        if not args.overwrite:
            current, reason = trigger_timing.already_checked(
                DERIV_ROOT / "sanity_check_overview.csv", sub, raw_path,
                [raw_path, events_table_path, events_json_path], bids_root, entities.get("task"))
            if current:
                print(f"Already checked ({reason}); skipped. Pass --overwrite to check it again.")
                n_skipped_existing += 1
                continue
            if reason != "no earlier result":
                print(f"Checked again: {reason}.")

        if not events_json_path and not events_table_path and not _own_events_files(raw_path):
            print(f"No events table or JSON for: {raw_path}; nothing to check (no stimulus events).")
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "no_events", "pass": "",
                "comments": "No events table or JSON for this recording (rest, sleep, artefact or "
                            "empty-room recording): no triggers to check",
            })
            continue

        if not events_json_path:
            print(f"No suitable events JSON (paired) for: {raw_path} — skipping.")
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "fail", "pass": False,
                "comments": "Events table without a paired events JSON (no paired scope)"
            })
            continue

        if not events_table_path:
            print(f"Single-channel requires events table, but none found (paired) for: {raw_path}")
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "fail", "pass": False,
                "comments": "Missing events table (no paired scope)"
            })
            continue

        # Load TriggerMode from the EXACT SAME scope JSON
        try:
            with open(events_json_path, "r", encoding="utf-8") as jf:
                metadata_events = json.load(jf)
            if not isinstance(metadata_events, dict):
                raise ValueError("Events JSON must contain an object")
        except (OSError, ValueError, TypeError) as exc:
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "error", "pass": False,
                "comments": f"Invalid events JSON: {type(exc).__name__}: {exc}",
            })
            print(f"Could not read events JSON for {raw_path}: {exc}")
            continue

        trigger_mode = str(metadata_events.get("TriggerMode", "")).strip().lower().replace("-", "_").replace(" ", "_")
        if trigger_mode != "single_channel":
            print(f"TriggerMode='{trigger_mode}' → not single_channel; skipping run.")
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "skipped", "pass": "",
                "trigger_mode": trigger_mode,
                "comments": f"Skipped: TriggerMode={trigger_mode or '<missing>'} is not single_channel "
                            "(see the multi-channel sanity check)"
            })
            continue


        print("Sanity check of data with single-channel trigger.")

        try:
            RAW_DATA = mne.io.read_raw_kit(raw_path, preload=False, verbose=False)
        except Exception as exc:
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "error", "pass": False,
                "comments": f"Could not read KIT data: {type(exc).__name__}: {exc}",
            })
            print(f"Could not read KIT data for {raw_path}: {exc}")
            continue
        sep = "\t" if str(events_table_path).lower().endswith(".tsv") else ","
        try:
            events_data = pd.read_csv(events_table_path, sep=sep)
        except pd.errors.EmptyDataError:
            events_data = pd.DataFrame(columns=["channel"])
        except (OSError, ValueError, pd.errors.ParserError) as exc:
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "error", "pass": False,
                "comments": f"Could not read events table: {type(exc).__name__}: {exc}",
            })
            RAW_DATA.close()
            continue
        if "channel" not in events_data.columns:
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "error", "pass": False,
                "comments": "Events table is missing the required channel column",
            })
            print("Events table is missing the required channel column; skipping run.")
            RAW_DATA.close()
            continue

        # The channel column may spell the KIT index as 224, "KIT224" or "224.0", and
        # rows that carry no trigger (channel n/a: a response read without a pulse)
        # are not events to count. Normalise once; membership is tested on the rest.
        channel_text = events_data["channel"].astype(str).str.strip().str.replace("KIT", "", regex=False)
        channel_number = pd.to_numeric(channel_text, errors="coerce")
        not_whole = channel_number.notna() & (channel_number != channel_number.round())
        if not_whole.any():
            first = int(np.flatnonzero(not_whole.to_numpy())[0])
            message = (f"Events table channel column holds {int(not_whole.sum())} value(s) that are not a KIT "
                       f"channel number (first: row {first + 1}, '{channel_text.iloc[first]}')")
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "error", "pass": False, "comments": message,
            })
            print(message + "; skipping run.")
            RAW_DATA.close()
            continue
        events_data["channel"] = channel_number.round().astype("Int64")
        n_no_channel = int(events_data["channel"].isna().sum())
        if n_no_channel:
            print(f"{n_no_channel} events table row(s) without a trigger channel (n/a) are not counted.")
            events_data = events_data[events_data["channel"].notna()].copy()
        ok_channels = bool(events_data["channel"].isin(C.trigger_channels_KIT).all())
        if not ok_channels:
            print("Events table contains a channel outside the configured KIT trigger channels.")
        print(f"Events channel membership OK: {ok_channels}")

        # Detect pulses
        sfreq = RAW_DATA.info['sfreq']
        detected_rows, threshold_log, short_rows = [], [], []
        try:
            for ch_mne in C.trigger_channels_MNE:
                if ch_mne not in RAW_DATA.ch_names:
                    print(f"Warning: {ch_mne} missing; skipping.")
                    continue

                pulses, thr_hi, thr_lo, metrics, rejected = detect_pulses_on_channel(
                    RAW_DATA, ch_mne, baseline_s=(0.0, 10.0), min_width_ms=MIN_WIDTH_MS, return_rejected=True
                )
                threshold_log.append({"channel_mne": ch_mne, "thr_hi": thr_hi, "thr_lo": thr_lo, "n": len(pulses),
                                      "n_too_short": len(rejected)})
                for r in rejected:
                    short_rows.append({"channel": C.KIT_from_MNE[ch_mne], "channel_mne": ch_mne,
                                       "onset": r["start"] / sfreq, "width_ms": r["width_ms"],
                                       "amp_max": r["amp_max"]})

                for m in metrics:
                    detected_rows.append({
                        "sample": m["start"],
                        "onset": m["start"] / sfreq,
                        "end_sample": m["end"],
                        "width_samp": m["width_samp"],
                        "width_ms": m["width_ms"],
                        "amp_max": m["amp_max"],
                        "amp_mean": m["amp_mean"],
                        "channel_mne": ch_mne,
                        "channel": C.KIT_from_MNE[ch_mne],
                    })
        except Exception as exc:
            summary_records.append({
                "subject": sub, "file": str(raw_path), "status": "error", "pass": False,
                "comments": f"Pulse detection failed: {type(exc).__name__}: {exc}",
            })
            print(f"Pulse detection failed for {raw_path}: {exc}")
            RAW_DATA.close()
            continue

        detected_columns = [
            "sample", "onset", "end_sample", "width_samp", "width_ms",
            "amp_max", "amp_mean", "channel_mne", "channel",
        ]
        detected_df = pd.DataFrame(detected_rows, columns=detected_columns)
        detected_df = detected_df.sort_values("sample").reset_index(drop=True)
        thr_df = pd.DataFrame(threshold_log)
        print("\nThreshold summary per channel (hi/lo & detections):")
        print(thr_df)
        print(f"\nDetected {len(detected_df)} pulses total across 8 trigger channels.")

        # -----------------------------------------
        # Reference events (CSV row order as time)
        # -----------------------------------------
        events_ref = events_data.copy()
        events_ref = events_ref[events_ref["channel"].isin(C.trigger_channels_KIT)].copy()
        events_ref["channel_mne"] = events_ref["channel"].map(C.MNE_from_KIT)

        # -----------------------------
        # Compare
        # -----------------------------
        # 1) Counts per channel
        counts_ref = events_ref["channel"].value_counts().sort_index().reindex(C.trigger_channels_KIT, fill_value=0)
        counts_det = detected_df["channel"].value_counts().sort_index().reindex(C.trigger_channels_KIT, fill_value=0)
        counts_compare = pd.DataFrame({
            "csv_count": counts_ref, "detected_count": counts_det,
            "diff": counts_det - counts_ref
        })
        print("\n=== Count comparison per KIT channel (224–231) ===")
        print(counts_compare)

        # 2) Sequence check (CSV row order vs detected chronological)
        seq_ref_row = events_ref["channel"].to_numpy()
        seq_det_time = detected_df.sort_values("sample")["channel"].to_numpy()
        row_order_ok = (len(seq_ref_row) == len(seq_det_time)) and np.array_equal(seq_ref_row, seq_det_time)

        print("\n=== Sequence check (CSV row order vs detected chronological) ===")
        print(f"CSV events:      {len(seq_ref_row)}")
        print(f"Detected events: {len(seq_det_time)}")
        print(f"{_glyph(row_order_ok)} Sequence matches exactly." if row_order_ok
              else f"{_glyph(False)} Sequence mismatch (or different lengths).")

        # Final PASS/FAIL: both counts and row-order sequence must match
        counts_ok = (counts_compare["diff"] == 0).all()
        # Pulses that crossed the threshold but were too short to count, on a
        # channel that misses pulses: recorded, but cut short (not absent).
        short_df = pd.DataFrame(short_rows, columns=["channel", "channel_mne", "onset", "width_ms", "amp_max"])
        problem_notes = []
        trial_types = {}
        for key, value in ((metadata_events.get("TriggerChannels") or {}).items()):
            digits = "".join(ch for ch in str(key) if ch.isdigit())
            if digits and isinstance(value, dict) and value.get("TrialType"):
                trial_types[int(digits)] = str(value["TrialType"])
        for channel, row in counts_compare[counts_compare["diff"] != 0].iterrows():
            label = f"KIT {channel}" + (f" ({trial_types[int(channel)]})" if int(channel) in trial_types else "")
            note = f"{label}: {int(row['csv_count'])} expected, {int(row['detected_count'])} detected"
            short_here = short_df[short_df["channel"] == channel]
            if int(row["diff"]) < 0 and len(short_here):
                pieces = [f"{r.onset:.3f} s ({r.width_ms:.0f} ms, {r.amp_max:.2f} V)" for r in short_here.itertuples()]
                note += (f"; {len(short_here)} pulse(s) recorded but shorter than the {MIN_WIDTH_MS:g} ms minimum, "
                         f"so not counted: {', '.join(pieces[:5])}{' ...' if len(pieces) > 5 else ''}")
            problem_notes.append(note)
        if not ok_channels:
            problem_notes.append("the events table uses a channel outside the KIT trigger channels")
        pass_flag = (
            bool(ok_channels)
            and len(events_ref) > 0
            and len(detected_df) > 0
            and bool(counts_ok)
            and bool(row_order_ok)
        )
        # Timing constraints: the detected pulses, in time order, are the rows of the
        # events table when (and only when) counts and order match.
        timing_dir = DERIV_ROOT / f"sub-{sub}"
        if entities.get("session"):
            timing_dir = timing_dir / f"ses-{entities['session']}"
        timing = trigger_timing.run_for_recording(
            subject=sub, raw_path=raw_path, table=events_ref, onsets_s=detected_df["onset"].to_numpy(),
            metadata=metadata_events, bids_root=bids_root, task=entities.get("task"), settings=TIMING,
            line_names=trial_types, code_column="channel",
            comparable=bool(ok_channels) and bool(counts_ok) and bool(row_order_ok) and len(events_ref) > 0,
            widths_ms=detected_df["width_ms"].to_numpy(dtype=float),
            pairs_path=timing_dir / bids_name_from_entities(entities, 'desc-timingcheck', '_intervals.tsv'),
        )
        timing_rows += timing["overview"]
        timing_files.append(str(raw_path))
        problem_notes += timing["notes"]
        if timing["fails"]:
            pass_flag = False
        print("\n=== Timing constraints ===")
        print("\n".join(timing["log"][2:]) if len(timing["log"]) > 2 else f"{timing['summary']['timing_status'] or 'off'}")
        print(f"\n=== FINAL RESULT: {'PASS ' + _glyph(True) if pass_flag else 'FAIL ' + _glyph(False)} ===")

        # -----------------------------
        # Per-channel & overall pulse stats (amplitude/width)
        # -----------------------------
        if not detected_df.empty:
            per_ch_stats = detected_df.groupby("channel").agg(
                n_pulses=("sample", "count"),
                amp_max_mean=("amp_max", "mean"),
                amp_max_var=("amp_max", "var"),
                amp_mean_mean=("amp_mean", "mean"),
                amp_mean_var=("amp_mean", "var"),
                width_ms_mean=("width_ms", "mean"),
                width_ms_var=("width_ms", "var"),
                width_ms_min=("width_ms", "min"),
                width_ms_max=("width_ms", "max"),
            ).reindex(C.trigger_channels_KIT, fill_value=0)
            overall_stats = detected_df.agg({
                "amp_max": ["mean", "var", "max"],
                "amp_mean": ["mean", "var"],
                "width_ms": ["mean", "var", "min", "max"],
            })
        else:
            per_ch_stats = pd.DataFrame(columns=[
                "n_pulses","amp_max_mean","amp_max_var","amp_mean_mean","amp_mean_var",
                "width_ms_mean","width_ms_var","width_ms_min","width_ms_max"
            ], index=C.trigger_channels_KIT)
            overall_stats = None

        # -----------------------------
        # Build logfile text
        # -----------------------------
        sub_dir = DERIV_ROOT / f"sub-{sub}"
        if entities.get("session"):
            sub_dir = sub_dir / f"ses-{entities['session']}"
        sub_dir.mkdir(parents=True, exist_ok=True)
        log_file = sub_dir / f"{bids_name_from_entities(entities, 'desc-sanitycheck', '_log.txt')}"

        log_lines = [
            f"Raw: {raw_path}",
            f"Events CSV: {events_table_path}",
            f"Events JSON: {events_json_path}",
            f"TriggerMode: {trigger_mode}",
            "",
            "[Thresholds per channel]",
            thr_df.to_string(index=False),
            "",
            "[Counts per KIT channel]",
            counts_compare.to_string(),
        ]
        if not short_df.empty:
            log_lines += [
                "",
                f"[Threshold crossings shorter than {MIN_WIDTH_MS:g} ms (not counted)]",
                short_df.round(4).to_string(index=False),
            ]
        if problem_notes:
            log_lines += ["", "[Problems]"] + [f"- {note}" for note in problem_notes]

        if not counts_ok:
            correct_count_chs = counts_compare[counts_compare["diff"] == 0].index.tolist()
            incorrect_count_df = counts_compare[counts_compare["diff"] != 0].copy()
            log_lines += [
                "",
                "[Counts check details]",
                f"Correct count channels: {correct_count_chs if correct_count_chs else 'None'}",
            ]
            if not incorrect_count_df.empty:
                log_lines += [
                    "Incorrect count channels (csv_count / detected_count / diff):",
                    incorrect_count_df.to_string(),
                ]

        # Sequence section
        log_lines += [
            "",
            "[Sequence check: CSV row order vs detected chronological]",
            f"match={row_order_ok} | CSV n={len(seq_ref_row)} | Detected n={len(seq_det_time)}",
        ]
        if not row_order_ok:
            csv_seq_str = ", ".join(map(str, seq_ref_row.tolist()))
            det_seq_str = ", ".join(map(str, seq_det_time.tolist()))
            log_lines += [
                "CSV channel sequence (row order):",
                csv_seq_str,
                "Detected channel sequence (chronological):",
                det_seq_str,
            ]

        # Pulse stats
        log_lines += [
            "",
            "[Pulse amplitude & width stats per KIT channel]",
            per_ch_stats.round(6).to_string(),
        ]
        if overall_stats is not None:
            log_lines += [
                "",
                "[Overall pulse stats (all trigger channels combined)]",
                overall_stats.round(6).to_string(),
            ]

        log_lines += timing["log"]

        # Final flag
        log_lines += [
            "",
            f"Final result: {'PASS ' + _glyph(True) if pass_flag else 'FAIL ' + _glyph(False)}"
        ]

        write_run_log(log_file, "\n".join(log_lines))

        # -----------------------------
        # Add to summary
        # -----------------------------
        summary_records.append({
            "subject": sub,
            "file": str(raw_path),
            "status": "pass" if pass_flag else "fail",
            "trigger_mode": trigger_mode,
            "csv_events": int(len(seq_ref_row)),
            "detected_events": int(len(seq_det_time)),
            "counts_match": bool(counts_ok),
            "row_order_match": bool(row_order_ok),
            "reference_channels_valid": bool(ok_channels),
            "pass": bool(pass_flag),
            **timing["summary"],
            "log_file": str(log_file),
            "comments": "; ".join(problem_notes),
        })
        RAW_DATA.close()


# -------------------------------
# Root-level summary table
# -------------------------------
summary_columns = [
    "subject", "file", "status", "trigger_mode", "csv_events", "detected_events",
    "counts_match", "row_order_match", "reference_channels_valid", "pass",
    *trigger_timing.SUMMARY_COLUMNS,
    *trigger_timing.DURATION_SUMMARY_COLUMNS,
    "log_file", "comments", "mne_version",
]
summary_out = DERIV_ROOT / "sanity_check_overview.csv"
for record in summary_records:
    record["mne_version"] = mne.__version__
    for column in ("csv_events", "detected_events"):   # whole numbers, blank when not counted
        value = record.get(column)
        record[column] = "" if value is None or value == "" or (isinstance(value, float) and value != value) else int(value)
# The recordings checked now replace their rows; every other recording keeps its row,
# so a run on one subject does not drop the others from the table.
merged = merge_summary_rows(summary_out, summary_records, ("subject", "file"), summary_columns)
print(f"\nWrote summary table: {summary_out} ({len(merged)} rows, {len(summary_records)} from this run)")
if n_skipped_existing:
    print(f"{n_skipped_existing} recording(s) already checked were skipped and keep their rows (--overwrite checks them again).")
timing_out = trigger_timing.write_overview(DERIV_ROOT, timing_rows, timing_files)
if timing_rows:
    print(f"Wrote timing table: {timing_out} ({len(timing_rows)} constraint rows from this run)")
render_pipeline_report(CFG, config_path, Path(__file__).stem)
print("Done.")
