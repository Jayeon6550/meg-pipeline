"""Count and sanity-check binary/multi-channel KIT trigger events.

Each non-zero combination of MISC 001--008 is treated as one trigger code: the
pulses of the eight lines that rise together are one event. The reference is
the paired BIDS events table, one row per event:

- the number of events must equal the number of non-empty rows;
- when the table has a code column (``value``, else ``code``, ``trigger`` or
  ``event_id``) holding the code of each row (1--255, KIT 224 = bit 0), the
  count of every code and the order of the codes must match too, as the
  single-channel checker does per trigger line;
- without such a column only the number of events is compared, and the result
  says that the codes were not compared;
- a code column that cannot be read (a row that is empty, ``n/a``, text, 0 or
  above 255) is a FAIL: the codes were declared and could not be checked.

A recording whose events all have a single active line is taken for a
single-channel recording labelled as multi-channel, unless the codes of the
events table were compared and match (a design that uses the codes 1, 2, 4,
... on purpose).

The duration of every code is also compared with the duration the dataset
declares (events.json ``TriggerDuration``) and with the one the stimulus
computer logged (``trigger_duration`` column); a difference is a warning and
never changes the PASS (see trigger_timing.py).
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path

import mne
import numpy as np
import pandas as pd
import yaml
from mne_bids import get_entity_vals

from pipeline.mne_pipelines.kit_general_pipelines.multi_channel_events import (
    CODE_COLUMNS,
    code_labels,
    code_name,
    combine_binary_channel_intervals,
    compare_event_codes,
    find_code_column,
    max_onset_skew_ms_from_config,
    table_event_codes,
)
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (
    render_pipeline_report,
)
from pipeline.mne_pipelines.kit_general_pipelines import trigger_timing
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    _glyph,
    merge_summary_rows,
    resolve_events_pair_with_joint_fallback,
    write_run_log,
)


# These values match the pulse detector used by the single-channel checker.
_ABSOLUTE_FLOOR = 0.3
_MAD_MULTIPLIER = 12.0
_HYSTERESIS_FRACTION = 0.8
_MIN_WIDTH_MS = 3.0
_MIN_DISTANCE_MS = 6.0


def _normalise_trigger_mode(value) -> str:
    """Normalise common metadata spellings without guessing unknown values."""
    text = str(value or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return re.sub(r"_+", "_", text)


def _is_multi_channel_mode(value) -> bool:
    mode = _normalise_trigger_mode(value)
    return mode in {
        "multi_channel",
        "multi_channel_trigger",
        "multi_channel_trigger_mode",
        "multi_channels",
        "multiple_channel",
        "multiple_channels",
        "multiple_channel_trigger_mode",
        "binary_coded",
        "binary_coded_trigger",
        "binary_coded_trigger_mode",
        "multichannel",
        "binarycoded",
        "binarycodedtriggermode",
    }


def _read_event_table(path: str | Path) -> pd.DataFrame:
    """Read a CSV/TSV reference table; an empty file means zero reference rows."""
    path = Path(path)
    sep = "\t" if path.suffix.lower() == ".tsv" else ","
    try:
        table = pd.read_csv(path, sep=sep)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    # Completely blank rows are not event records.
    return table.dropna(how="all").reset_index(drop=True)


def _detect_channel_intervals(raw, channel: str, sfreq: float):
    """Find robust hysteretic high/low excursions on one trigger channel.

    Thresholds are estimated from the lower-amplitude part of the first ten
    seconds, so a small number of trigger pulses does not inflate the baseline.
    The returned intervals are half-open sample ranges [start, end).
    """
    picks = mne.pick_channels(raw.ch_names, [channel])
    if len(picks) == 0:
        raise ValueError(f"Channel {channel!r} is not present in the raw recording")

    x = np.asarray(raw.get_data(picks=picks)[0], dtype=float)
    if x.size == 0:
        return [], np.nan, np.nan, {"n": 0, "invalid_samples": 0}

    finite = np.isfinite(x)
    invalid_n = int(x.size - finite.sum())
    if not finite.any():
        return [], np.nan, np.nan, {"n": 0, "invalid_samples": invalid_n}
    if invalid_n:
        # Interpolate isolated invalid samples rather than allowing NaNs to
        # fragment or conceal otherwise valid pulses.
        sample_idx = np.arange(x.size)
        x = np.interp(sample_idx, sample_idx[finite], x[finite])

    baseline_stop = min(x.size, max(1, int(round(10.0 * sfreq))))
    baseline = x[:baseline_stop]
    center = float(np.median(baseline))
    deviation = np.abs(x - center)
    baseline_deviation = deviation[:baseline_stop]

    q = float(np.quantile(baseline_deviation, 0.7))
    pool = baseline_deviation[baseline_deviation <= q]
    if pool.size < min(256, baseline_deviation.size):
        q = float(np.quantile(baseline_deviation, 0.9))
        pool = baseline_deviation[baseline_deviation <= q]
    if pool.size == 0:
        pool = baseline_deviation

    med = float(np.median(pool))
    mad = float(np.median(np.abs(pool - med)))
    high = max(_ABSOLUTE_FLOOR, med + _MAD_MULTIPLIER * mad + 1e-12)
    low = _HYSTERESIS_FRACTION * high

    min_width = max(1, int(round(_MIN_WIDTH_MS * sfreq / 1000.0)))
    min_distance = max(1, int(round(_MIN_DISTANCE_MS * sfreq / 1000.0)))
    intervals = []
    active = False
    start = 0
    last_accepted = -10**12

    for sample, value in enumerate(deviation):
        if not active and value >= high:
            active = True
            start = sample
        elif active and value < low:
            end = sample
            if end - start >= min_width and start - last_accepted >= min_distance:
                segment = deviation[start:end]
                intervals.append({
                    "start": int(start),
                    "end": int(end),
                    "width_samp": int(end - start),
                    "width_ms": float((end - start) * 1000.0 / sfreq),
                    "amp_max": float(np.max(segment)) if segment.size else 0.0,
                    "amp_mean": float(np.mean(segment)) if segment.size else 0.0,
                })
                last_accepted = start
            active = False

    if active:
        end = x.size
        if end - start >= min_width and start - last_accepted >= min_distance:
            segment = deviation[start:end]
            intervals.append({
                "start": int(start),
                "end": int(end),
                "width_samp": int(end - start),
                "width_ms": float((end - start) * 1000.0 / sfreq),
                "amp_max": float(np.max(segment)) if segment.size else 0.0,
                "amp_mean": float(np.mean(segment)) if segment.size else 0.0,
            })

    return intervals, high, low, {"n": len(intervals), "invalid_samples": invalid_n}


def _own_events_files(raw_path) -> list[Path]:
    """Events table / JSON written for this recording itself (same BIDS stem)."""
    raw_path = Path(raw_path)
    stem = raw_path.name.rsplit("_", 1)[0]  # drop the _meg.con suffix
    return [raw_path.with_name(f"{stem}_events{ext}") for ext in (".tsv", ".csv", ".json")
            if raw_path.with_name(f"{stem}_events{ext}").is_file()]


def main():
    parser = argparse.ArgumentParser(
        description="Run a sanity multi-channel trigger count check for a KIT MEG dataset."
    )
    parser.add_argument(
        "--config", "-c", type=str,
        default="pipeline_config_files/config_template.yml",
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument("--overwrite", action="store_true", help="Check every selected recording again. Without it, a recording that already has a pass or fail result is skipped unless its recording, events table or events.json changed since.")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    max_onset_skew_ms = max_onset_skew_ms_from_config(cfg)
    timing_settings = trigger_timing.timing_settings(cfg)
    timing_rows, timing_files = [], []
    n_skipped_existing = 0
    print(f"Loaded config from: {config_path.resolve()}")
    print(f"Maximum multi-channel onset delay: {max_onset_skew_ms:g} ms")

    project_cfg = cfg.get("project", {}) or {}
    root_override = project_cfg.get("root_override")
    if root_override:
        root = Path(root_override).expanduser()
    else:
        root_env = project_cfg.get("root_env", "MEG_DATA")
        env_value = os.getenv(root_env)
        if not env_value:
            raise EnvironmentError(
                f"{root_env} is not set and project.root_override was not provided."
            )
        root = Path(env_value).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    root = root.resolve()

    project_name = project_cfg.get("name")
    if not project_name:
        raise ValueError("The config must define project.name.")
    bids_root = root / str(project_name)
    if not bids_root.exists():
        raise FileNotFoundError(f"BIDS root does not exist: {bids_root}")
    print(f"Resolved BIDS root: {bids_root}")

    subjects_cfg = cfg.get("subjects", {}) or {}
    include = subjects_cfg.get("include") or []
    exclude = set(subjects_cfg.get("exclude") or [])
    all_subjects = get_entity_vals(str(bids_root), entity_key="subject") or []
    subjects = sorted(s for s in (include or all_subjects) if s not in exclude)

    selection = BidsSelection.from_config(cfg)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    script_name = Path(__file__).stem
    derivative_root = bids_root / "derivatives" / script_name
    derivative_root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(derivative_root) / f"config_{timestamp}.yml"
    with config_save_path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False)
    print(f"Saved copy of the config to: {config_save_path}")

    summary_records = []
    for subject in subjects:
        print("\n" + "=" * 70)
        print(f"Subject: {subject}")
        print("=" * 70)

        try:
            raw_matches = selection.find_matching_paths(
                str(bids_root),
                datatypes=C.DATATYPE,
                subjects=subject,
                extensions=tuple(C.MEG_EXTENSIONS),
            ) or []
        except Exception as exc:
            print(f"Could not search MEG files for sub-{subject}: {type(exc).__name__}: {exc}")
            summary_records.append({
                "subject": subject, "file": "", "status": "error", "pass": False,
                "comments": f"MEG file search failed: {type(exc).__name__}: {exc}",
            })
            continue

        if not raw_matches:
            print(f"No MEG files found for sub-{subject}.")
            summary_records.append({
                "subject": subject, "file": "", "status": "error", "pass": False,
                "comments": "No MEG files found for selected subject",
            })
            continue

        for raw_match in raw_matches:
            entities = getattr(raw_match, "entities", None) or {}
            raw_path = Path(raw_match.fpath)
            print(f"\n--- Processing: {raw_path}")
            warnings = []
            log_lines = [f"Raw: {raw_path}"]
            result = {
                "subject": subject,
                "file": str(raw_path),
                "trigger_mode": "",
                "expected_events": None,
                "detected_events": None,
                "max_onset_skew_ms": max_onset_skew_ms,
                "held_onset_events": 0,
                "noncoactive_event_codes": 0,
                "late_falling_code_transitions": 0,
                "count_match": False,
                "code_column": "",
                "code_counts_match": "",
                "code_order_match": "",
                "status": "error",
                "pass": False,
                "warnings": "",
                "comments": "",
                "log_file": "",
            }

            try:
                events_table_path, events_json_path, scope = (
                    resolve_events_pair_with_joint_fallback(raw_match, str(bids_root))
                )
                # A recording checked by an earlier run keeps its result (and its rows of the
                # tables) unless --overwrite is given or one of its input files changed since.
                if not args.overwrite:
                    current, reason = trigger_timing.already_checked(
                        derivative_root / "sanity_check_overview.csv", subject, raw_path,
                        [raw_path, events_table_path, events_json_path], bids_root, entities.get("task"))
                    if current:
                        print(f"Already checked ({reason}); skipped. Pass --overwrite to check it again.")
                        n_skipped_existing += 1
                        continue
                    if reason != "no earlier result":
                        print(f"Checked again: {reason}.")
                if not events_json_path and not events_table_path and not _own_events_files(raw_path):
                    message = ("No events table or JSON for this recording (rest, sleep, artefact or "
                               "empty-room recording): no triggers to check")
                    print(message)
                    result.update(status="no_events", comments=message)
                    result["pass"] = ""
                    result["count_match"] = ""
                    summary_records.append(result)
                    continue
                if not events_json_path:
                    raise FileNotFoundError("No paired events JSON was found for this recording")
                if not events_table_path:
                    raise FileNotFoundError("No paired events table was found for this recording")

                with open(events_json_path, "r", encoding="utf-8") as jf:
                    metadata = json.load(jf)
                if not isinstance(metadata, dict):
                    raise ValueError("Events JSON must contain a JSON object")

                trigger_mode_raw = metadata.get("TriggerMode", "")
                trigger_mode = _normalise_trigger_mode(trigger_mode_raw)
                result["trigger_mode"] = trigger_mode
                if not _is_multi_channel_mode(trigger_mode_raw):
                    message = (f"Skipped: TriggerMode={trigger_mode or '<missing>'} is not multi-channel "
                               "(see the single-channel sanity check)")
                    print(message)
                    result.update(status="skipped", comments=message)
                    result["pass"] = ""
                    result["count_match"] = ""
                    summary_records.append(result)
                    continue

                events_table = _read_event_table(events_table_path)
                expected_count = int(len(events_table))
                result["expected_events"] = expected_count
                if expected_count == 0:
                    warnings.append("Events table contains no event rows; a PASS is not possible.")

                print("Sanity check of data with binary/multi-channel triggers.")
                print(f"Reference events table: {events_table_path} ({expected_count} non-empty rows)")
                raw = mne.io.read_raw_kit(str(raw_path), preload=False, verbose=False)
                sfreq = float(raw.info.get("sfreq", 0.0))
                if not np.isfinite(sfreq) or sfreq <= 0:
                    raise ValueError(f"Invalid sampling frequency: {sfreq!r}")

                available_channels = [ch for ch in C.trigger_channels_MNE if ch in raw.ch_names]
                missing_channels = [ch for ch in C.trigger_channels_MNE if ch not in raw.ch_names]
                if missing_channels:
                    warnings.append(
                        "Missing trigger channels: " + ", ".join(missing_channels)
                        + "; event codes may be incomplete."
                    )
                if not available_channels:
                    raise ValueError("None of the configured KIT trigger channels are present")

                # Keep empty slots for missing channels so the bit weights
                # always remain tied to KIT channel numbers 224--231.
                channel_intervals = []
                threshold_rows = []
                invalid_samples_total = 0
                for channel in C.trigger_channels_MNE:
                    if channel not in available_channels:
                        channel_intervals.append([])
                        continue
                    intervals, high, low, metrics = _detect_channel_intervals(raw, channel, sfreq)
                    channel_intervals.append(intervals)
                    invalid_samples_total += int(metrics["invalid_samples"])
                    kit_channel = C.KIT_from_MNE[channel]
                    threshold_rows.append({
                        "channel_mne": channel,
                        "channel_kit": kit_channel,
                        "thr_hi": high,
                        "thr_lo": low,
                        "detected_pulses": len(intervals),
                        "invalid_samples": metrics["invalid_samples"],
                    })
                    if metrics["invalid_samples"]:
                        warnings.append(
                            f"{channel} contains {metrics['invalid_samples']} non-finite samples; "
                            "they were interpolated for detection."
                        )
                threshold_df = pd.DataFrame(threshold_rows)
                detected_events, _ = combine_binary_channel_intervals(
                    channel_intervals,
                    int(raw.n_times),
                    sfreq,
                    max_onset_skew_ms,
                )
                detected_count = int(len(detected_events))
                result["detected_events"] = detected_count
                result["held_onset_events"] = sum(
                    event["held_channels_at_onset"] > 0 for event in detected_events
                )
                result["noncoactive_event_codes"] = sum(
                    event["grouped_bits_never_coactive"] for event in detected_events
                )
                result["late_falling_code_transitions"] = sum(
                    event["late_falling_code_transitions"] for event in detected_events
                )
                result["count_match"] = bool(detected_count == expected_count)

                if detected_count == 0:
                    warnings.append(
                        "No trigger events were detected in the raw recording; a PASS is not possible."
                    )
                if expected_count > 0 and detected_count == 0:
                    warnings.append(f"Expected {expected_count} events but detected none.")

                event_df = pd.DataFrame(detected_events, columns=[
                    "sample", "end_sample", "onset_s", "width_ms", "code",
                    "active_channels", "n_codes_during_event", "held_channels_at_onset",
                    "observed_code_at_last_onset", "grouped_bits_never_coactive",
                    "late_falling_code_transitions",
                ])

                # Codes of the table rows against the codes of the detected events:
                # count per code, and row i against event i when the totals are equal.
                code_column = find_code_column(events_table.columns)
                code_check, labels = None, {}
                code_column_unreadable = False
                if expected_count > 0 and code_column is None:
                    warnings.append(
                        "The events table has no code column (" + ", ".join(CODE_COLUMNS) + "): "
                        "only the number of events was compared, not their codes."
                    )
                elif expected_count > 0:
                    result["code_column"] = code_column
                    expected_codes, problem = table_event_codes(
                        events_table, code_column, len(C.trigger_channels_MNE)
                    )
                    if expected_codes is None:
                        # The table declares codes that cannot be read: not a PASS on the
                        # number of events alone.
                        code_column_unreadable = True
                        warnings.append(
                            f"Codes not compared: {problem}. Correct the events table; "
                            "the recording cannot pass while its code column cannot be read."
                        )
                    else:
                        labels = code_labels(events_table, expected_codes)
                        code_check = compare_event_codes(
                            expected_codes, event_df["code"].to_numpy(dtype=np.int64), labels,
                            n_bits=len(C.trigger_channels_MNE),
                            max_listed=int(timing_settings.get("max_listed", 10)),
                        )
                        result["code_counts_match"] = bool(code_check["counts_match"])
                        if code_check["order_match"] is not None:
                            result["code_order_match"] = bool(code_check["order_match"])
                        if not code_check["counts_match"]:
                            warnings.append(
                                "Code counts differ from the events table: " + code_check["count_mismatches"]
                            )
                        if code_check["order_match"] is False:
                            first = code_check["order_mismatches"][0]
                            warnings.append(
                                f"{code_check['n_order_mismatches']} row(s) of the events table have a code "
                                f"that differs from the event detected at that position; first: row {first['row']}, "
                                f"{code_name(first['expected'], labels)} expected, code {first['detected']} "
                                f"detected at {float(event_df['onset_s'].iloc[first['index']]):.3f} s"
                            )
                codes_ok = not code_column_unreadable and (
                    code_check is None
                    or (code_check["counts_match"] and code_check["order_match"] is True)
                )

                if result["held_onset_events"]:
                    warnings.append(
                        f"{result['held_onset_events']} event(s) began while an earlier trigger "
                        "channel remained high; review their codes in the raw signals."
                    )
                if result["late_falling_code_transitions"]:
                    warnings.append(
                        f"{result['late_falling_code_transitions']} late code transition(s) "
                        "had no new rising edge; these may be offset skew or unresolved events."
                    )
                if result["noncoactive_event_codes"]:
                    warnings.append(
                        f"{result['noncoactive_event_codes']} grouped event code(s) were "
                        "never simultaneously present in the channels; review the onset delay."
                    )
                # Single-line codes are a valid design when the events table lists them and
                # they match; without that confirmation they suggest the wrong TriggerMode.
                if (code_check is None and detected_events
                        and all(event["active_channels"] == 1 for event in detected_events)):
                    warnings.append(
                        "Every detected event has only one active trigger bit; this may be a "
                        "single-channel recording labelled as multi-channel."
                    )

                # A zero-event reference is never treated as corroborating a
                # zero-event recording, and incomplete channel coverage cannot
                # validate a full binary code.
                has_mode_warning = any("single-channel recording labelled" in w for w in warnings)
                pass_flag = (
                    expected_count > 0
                    and detected_count > 0
                    and detected_count == expected_count
                    and codes_ok
                    and not missing_channels
                    and not has_mode_warning
                    and invalid_samples_total == 0
                    and result["held_onset_events"] == 0
                    and result["noncoactive_event_codes"] == 0
                    and result["late_falling_code_transitions"] == 0
                )
                # Timing constraints (events.json TimingConstraints, trigger_timing.py): the detected
                # events, in time order, are the rows of the events table when the counts match and,
                # where the codes could be compared, every row has the code of its event.
                timing_dir = derivative_root / f"sub-{subject}"
                if entities.get("session"):
                    timing_dir /= f"ses-{entities['session']}"
                timing = trigger_timing.run_for_recording(
                    subject=subject, raw_path=raw_path, table=events_table, onsets_s=event_df["onset_s"].to_numpy(),
                    metadata=metadata, bids_root=bids_root, task=entities.get("task"), settings=timing_settings,
                    line_names=None,
                    code_column=code_column,
                    comparable=expected_count > 0 and detected_count == expected_count
                    and (code_check is None or code_check["order_match"] is True),
                    widths_ms=event_df["width_ms"].to_numpy(dtype=float),
                    pairs_path=timing_dir / f"{raw_path.stem}_desc-timingcheck_intervals.tsv",
                )
                timing_rows += timing["overview"]
                timing_files.append(str(raw_path))
                result.update(timing["summary"])
                warnings += timing["notes"]
                if timing["fails"]:
                    pass_flag = False
                result["pass"] = bool(pass_flag)
                result["status"] = "pass" if pass_flag else "fail"
                result["warnings"] = " | ".join(warnings)
                result["comments"] = (
                    "; ".join(warnings)
                    if warnings
                    else (
                        ("Event count and codes match reference" if code_check is not None
                         else "Event count matches reference")
                        if pass_flag else "Event count mismatch"
                    )
                )

                print("\nThreshold summary per channel:")
                print(threshold_df.to_string(index=False))
                print(f"\nDetected {detected_count} combined trigger events.")
                if code_check is not None:
                    print(f"Codes, events table (column '{code_column}') against recording "
                          "(MISC 001 is least significant bit):")
                    print(code_check["counts"].to_string(index=False))
                elif detected_count:
                    code_counts = event_df["code"].value_counts().sort_index()
                    print("Detected binary codes (MISC 001 is least significant bit):")
                    print(code_counts.rename_axis("code").to_frame("detected_count"))
                print(
                    f"\n=== COUNT CHECK: expected={expected_count}, detected={detected_count} "
                    f"({'MATCH' if result['count_match'] else 'MISMATCH'}) ==="
                )
                if code_check is None:
                    print("=== CODE CHECK: not done (see the warning: no usable code column) ===")
                else:
                    order_text = {True: "MATCH", False: "MISMATCH", None: "not compared (different totals)"}
                    print(
                        f"=== CODE CHECK: count per code {'MATCH' if code_check['counts_match'] else 'MISMATCH'}, "
                        f"order {order_text[code_check['order_match']]} ==="
                    )
                for warning in warnings:
                    print(f"WARNING: {warning}")
                print(
                    f"\n=== FINAL RESULT: {'PASS ' + _glyph(True) if pass_flag else 'FAIL ' + _glyph(False)} ==="
                )

                sub_dir = derivative_root / f"sub-{subject}"
                if entities.get("session"):
                    sub_dir /= f"ses-{entities['session']}"
                sub_dir.mkdir(parents=True, exist_ok=True)
                log_file = sub_dir / f"{raw_path.stem}_desc-sanitycheck_log.txt"
                result["log_file"] = str(log_file)
                log_lines.extend([
                    f"Events table: {events_table_path}",
                    f"Events JSON: {events_json_path}",
                    f"Events scope: {scope}",
                    f"TriggerMode: {trigger_mode_raw}",
                    f"Sampling frequency: {sfreq}",
                    f"Maximum multi-channel onset delay (ms): {max_onset_skew_ms}",
                    f"Expected events (non-empty table rows): {expected_count}",
                    f"Detected combined events: {detected_count}",
                    f"Events starting with held channels: {result['held_onset_events']}",
                    f"Grouped codes never simultaneously observed: {result['noncoactive_event_codes']}",
                    f"Late falling-only code transitions: {result['late_falling_code_transitions']}",
                    f"Count match: {result['count_match']}",
                    f"Code column of the events table: {code_column or 'none'}",
                    f"Count per code matches: {result['code_counts_match'] if code_check is not None else 'not compared'}",
                    "Code order matches (row i against event i): "
                    + (str(code_check["order_match"]) if code_check is not None and code_check["order_match"] is not None
                       else "not compared"),
                    "",
                    "[Codes: events table against recording]",
                    code_check["counts"].to_string(index=False) if code_check is not None
                    else "Not compared (no usable code column in the events table)",
                    *(
                        ["", f"[Rows whose code differs from the detected event: {code_check['n_order_mismatches']}]"]
                        + [
                            f"row {m['row']}: {code_name(m['expected'], labels)} expected, code {m['detected']} "
                            f"detected at {float(event_df['onset_s'].iloc[m['index']]):.3f} s"
                            for m in code_check["order_mismatches"]
                        ]
                        if code_check is not None and code_check["order_match"] is False else []
                    ),
                    "",
                    "[Thresholds and pulse counts by channel]",
                    threshold_df.to_string(index=False),
                    "",
                    "[Detected combined events]",
                    event_df.to_string(index=False) if not event_df.empty else "No events detected",
                    "",
                    "[Warnings]",
                    "\n".join(warnings) if warnings else "None",
                    *timing["log"],
                    "",
                    f"Final result: {'PASS ' + _glyph(True) if pass_flag else 'FAIL ' + _glyph(False)}",
                ])
                write_run_log(log_file, "\n".join(log_lines))
                summary_records.append(result)

            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                print(f"Could not validate {raw_path}: {message}")
                result["comments"] = message
                result["warnings"] = message
                summary_records.append(result)

    summary_columns = [
        "subject", "file", "status", "trigger_mode", "expected_events",
        "detected_events", "max_onset_skew_ms", "held_onset_events",
        "noncoactive_event_codes",
        "late_falling_code_transitions", "count_match",
        "code_column", "code_counts_match", "code_order_match", "pass", *trigger_timing.SUMMARY_COLUMNS,
        *trigger_timing.DURATION_SUMMARY_COLUMNS,
        "warnings", "comments",
        "log_file", "mne_version",
    ]
    summary_out = derivative_root / "sanity_check_overview.csv"
    for record in summary_records:
        record["max_onset_skew_ms"] = max_onset_skew_ms
        record["mne_version"] = mne.__version__
        for column in ("expected_events", "detected_events"):   # whole numbers, blank when not counted
            value = pd.to_numeric(pd.Series([record.get(column)]), errors="coerce").iloc[0]
            record[column] = "" if pd.isna(value) else int(value)
    # The recordings checked now replace their rows; every other recording keeps its row.
    merged = merge_summary_rows(summary_out, summary_records, ("subject", "file"), summary_columns)
    print(f"\nWrote summary table: {summary_out} ({len(merged)} rows, {len(summary_records)} from this run)")
    if n_skipped_existing:
        print(f"{n_skipped_existing} recording(s) already checked were skipped and keep their rows "
              "(--overwrite checks them again).")
    timing_out = trigger_timing.write_overview(derivative_root, timing_rows, timing_files)
    if timing_rows:
        print(f"Wrote timing table: {timing_out} ({len(timing_rows)} constraint rows from this run)")
    render_pipeline_report(cfg, config_path, script_name)
    print("Done.")


if __name__ == "__main__":
    main()
