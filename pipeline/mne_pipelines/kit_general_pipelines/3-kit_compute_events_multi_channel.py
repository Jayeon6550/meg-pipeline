"""Build MNE events from simultaneous binary-coded KIT trigger channels."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mne
import numpy as np
import pandas as pd
import yaml
from mne_bids import get_entity_vals
mne.viz.set_browser_backend("matplotlib")

from pipeline.mne_pipelines.kit_general_pipelines.multi_channel_events import (
    combine_binary_channel_intervals,
    max_onset_skew_ms_from_config,
)
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (
    render_pipeline_report,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    replace_file,
    config_copy_dir,
    merge_summary_rows,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    resolve_events_json_with_fallback,
)


# Keep detection thresholds aligned with 1-kit_count_sanity_check_multi_channel.py.
_ABSOLUTE_FLOOR = 0.3
_MAD_MULTIPLIER = 12.0
_HYSTERESIS_FRACTION = 0.8
_MIN_WIDTH_MS = 3.0
_MIN_DISTANCE_MS = 6.0


def _normalise_trigger_mode(value) -> str:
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


def _detect_channel_intervals(raw, channel: str, sfreq: float):
    """Detect hysteretic amplitude excursions and return [start, end) intervals."""
    picks = mne.pick_channels(raw.ch_names, [channel])
    if len(picks) == 0:
        raise ValueError(f"Channel {channel!r} is not present in the raw recording")

    x = np.asarray(raw.get_data(picks=picks)[0], dtype=float)
    if x.size == 0:
        return [], np.nan, np.nan, 0

    finite = np.isfinite(x)
    invalid_n = int(x.size - finite.sum())
    if not finite.any():
        return [], np.nan, np.nan, invalid_n
    if invalid_n:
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

    return intervals, high, low, invalid_n


def _build_output_entities(raw_match):
    entities = {k: v for k, v in (getattr(raw_match, "entities", None) or {}).items() if v}

    def set_if(value, key):
        if value not in (None, "", "n/a"):
            entities[key] = value

    set_if(getattr(raw_match, "task", None), "task")
    set_if(getattr(raw_match, "run", None), "run")
    set_if(getattr(raw_match, "acquisition", None), "acq")
    set_if(getattr(raw_match, "processing", None), "proc")
    set_if(getattr(raw_match, "space", None), "space")
    set_if(getattr(raw_match, "split", None), "split")
    set_if(getattr(raw_match, "recording", None), "rec")
    entities.pop("processing", None)
    return entities


def _output_base(entities, desc: str):
    key_order = ["subject", "session", "task", "acq", "run", "proc", "rec", "space", "split"]
    prefixes = {
        "subject": "sub", "session": "ses", "task": "task", "acq": "acq",
        "run": "run", "proc": "proc", "rec": "rec", "space": "space", "split": "split",
    }
    parts = [
        f"{prefixes[key]}-{entities[key]}"
        for key in key_order
        if entities.get(key) not in (None, "", "n/a")
    ]
    parts.append(f"desc-{desc}_events")
    return "_".join(parts)


def main():
    parser = argparse.ArgumentParser(
        description="Build MNE events from binary/multi-channel KIT trigger pulses."
    )
    parser.add_argument(
        "--config", "-c", type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument(
        "--desc", type=str, default=None,
        help="BIDS 'desc' tag for outputs (default: events.desc from YAML, then 'autopulses').",
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Overwrite existing event files.",
    )
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    max_onset_skew_ms = max_onset_skew_ms_from_config(cfg)
    print(f"Maximum multi-channel onset delay: {max_onset_skew_ms:g} ms")
    args.desc = args.desc or str((cfg.get("events") or {}).get("desc") or "autopulses")

    project_cfg = cfg.get("project", {}) or {}
    root_override = project_cfg.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = config_path.resolve().parent / root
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

    plot_cfg = cfg.get("plots", {}) or {}
    save_stim_plots = bool(plot_cfg.get("save_stim_plots", True))
    stim_plot_format = str(plot_cfg.get("format", "pdf")).lower().lstrip(".")
    if stim_plot_format not in {"pdf", "png", "svg"}:
        print(f"Unsupported plot format {stim_plot_format!r}; using PDF.")
        stim_plot_format = "pdf"
    stim_plot_duration = float(plot_cfg.get("duration_s", getattr(C, "DEFAULT_TIME_SCALE", 10.0)))
    stim_plot_scaling = plot_cfg.get(
        "misc_scaling", getattr(C, "DEFAULT_MISC_CHANNELS_AMPLITUDE_SCALE", 1.0)
    )
    stim_plot_channels = plot_cfg.get("channels_mne", getattr(C, "trigger_channels_MNE", [])) or []
    stim_plot_subdir = str(plot_cfg.get("subdir", "figures"))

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
    print(f"Saved copy of config to: {config_save_path}")

    index_rows = []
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
            index_rows.append({
                "subject": subject, "file": "", "status": "failed_search",
                "n_events": 0, "comments": f"{type(exc).__name__}: {exc}",
            })
            continue
        if not raw_matches:
            print(f"No MEG files found for sub-{subject}.")
            index_rows.append({
                "subject": subject, "file": "", "status": "no_meg_files",
                "n_events": 0, "comments": "No MEG files found for selected subject",
            })
            continue

        for raw_match in raw_matches:
            entities = getattr(raw_match, "entities", None) or {}
            raw_path = Path(raw_match.fpath)
            print(f"\n--- Processing: {raw_path}")
            record = {
                "subject": subject,
                "file": str(raw_path),
                "status": "failed",
                "events_eve": "",
                "detail_tsv": "",
                "n_events": 0,
                "stim_plot": "",
                "warnings": "",
                "comments": "",
            }
            warnings = []

            try:
                json_path, scope = resolve_events_json_with_fallback(
                    raw_match=raw_match, bids_root=str(bids_root)
                )
                if not json_path:
                    record["status"] = "skipped_missing_events_json"
                    record["comments"] = "No matching events JSON metadata was found"
                    print(f"{record['comments']} — skipping.")
                    index_rows.append(record)
                    continue
                with open(json_path, "r", encoding="utf-8") as jf:
                    metadata = json.load(jf)
                if not isinstance(metadata, dict):
                    raise ValueError("Events JSON must contain a JSON object")

                trigger_mode_raw = metadata.get("TriggerMode", "")
                trigger_mode = _normalise_trigger_mode(trigger_mode_raw)
                record["trigger_mode"] = trigger_mode
                if not _is_multi_channel_mode(trigger_mode_raw):
                    record["status"] = "skipped_wrong_trigger_mode"
                    record["comments"] = (
                        f"TriggerMode={trigger_mode or '<missing>'} is not multi-channel"
                    )
                    print(f"{record['comments']} — skipping.")
                    index_rows.append(record)
                    continue

                raw = mne.io.read_raw_kit(str(raw_path), preload=False, verbose=False)
                sfreq = float(raw.info.get("sfreq", 0.0))
                if not np.isfinite(sfreq) or sfreq <= 0:
                    raise ValueError(f"Invalid sampling frequency: {sfreq!r}")

                missing_channels = [
                    channel for channel in C.trigger_channels_MNE if channel not in raw.ch_names
                ]
                if missing_channels:
                    record["status"] = "skipped_missing_trigger_channels"
                    record["comments"] = (
                        "Cannot build complete binary event codes; missing trigger channels: "
                        + ", ".join(missing_channels)
                    )
                    warnings.append(record["comments"])
                    print(f"WARNING: {record['comments']}")
                    record["warnings"] = " | ".join(warnings)
                    index_rows.append(record)
                    continue

                # Save the same trigger-channel overview plot as the single-channel stage.
                if save_stim_plots:
                    plot_dir = derivative_root / f"sub-{subject}"
                    if entities.get("session"):
                        plot_dir /= f"ses-{entities['session']}"
                    plot_dir /= stim_plot_subdir
                    plot_dir.mkdir(parents=True, exist_ok=True)
                    out_entities = _build_output_entities(raw_match)
                    plot_base = _output_base(out_entities, "stimplot").replace(
                        "desc-stimplot_events", "desc-stimplot"
                    )
                    plot_path = plot_dir / f"{plot_base}.{stim_plot_format}"
                    picks = [channel for channel in stim_plot_channels if channel in raw.ch_names]
                    if not picks:
                        warnings.append("No requested trigger channels were available for plotting.")
                    else:
                        try:
                            browser = raw.plot(
                                picks=picks,
                                block=False,
                                show=False,
                                scalings={"misc": stim_plot_scaling},
                                duration=stim_plot_duration,
                            )
                            fig = getattr(browser, "fig", browser)
                            fig.savefig(plot_path, dpi=300, bbox_inches="tight")
                            plt.close(fig)
                            record["stim_plot"] = str(plot_path)
                            print(f"Saved trigger plot: {plot_path}")
                        except Exception as exc:
                            warnings.append(
                                f"Trigger plot failed ({type(exc).__name__}): {exc}"
                            )

                channel_intervals = []
                threshold_rows = []
                invalid_samples_total = 0
                for channel in C.trigger_channels_MNE:
                    intervals, high, low, invalid_n = _detect_channel_intervals(
                        raw, channel, sfreq
                    )
                    channel_intervals.append(intervals)
                    invalid_samples_total += invalid_n
                    threshold_rows.append({
                        "channel_mne": channel,
                        "channel_kit": C.KIT_from_MNE[channel],
                        "thr_hi": high,
                        "thr_lo": low,
                        "detected_pulses": len(intervals),
                        "invalid_samples": invalid_n,
                    })
                    if invalid_n:
                        warnings.append(
                            f"{channel} has {invalid_n} non-finite samples; they were interpolated."
                        )

                if invalid_samples_total:
                    record["status"] = "skipped_invalid_trigger_data"
                    record["comments"] = (
                        "Trigger data contains non-finite samples; refusing to write potentially "
                        "incomplete event codes."
                    )
                    warnings.append(record["comments"])
                    print(f"WARNING: {record['comments']}")
                    record["warnings"] = " | ".join(warnings)
                    index_rows.append(record)
                    continue

                detected_events, _ = combine_binary_channel_intervals(
                    channel_intervals, int(raw.n_times), sfreq, max_onset_skew_ms
                )
                for event in detected_events:
                    event_code = event.pop("code")
                    start, end = event["sample"], event["end_sample"]
                    contributing_intervals = [
                        interval
                        for intervals in channel_intervals
                        for interval in intervals
                        if interval["start"] < end and interval["end"] > start
                    ]
                    event["event_id"] = event_code
                    event["trigger_channels"] = ",".join(
                        channel for index, channel in enumerate(C.trigger_channels_MNE)
                        if event_code & (1 << index)
                    )
                    event["amp_max"] = max(
                        (interval["amp_max"] for interval in contributing_intervals),
                        default=0.0,
                    )
                    event["amp_mean"] = (
                        float(np.mean([interval["amp_mean"] for interval in contributing_intervals]))
                        if contributing_intervals else 0.0
                    )
                    # MNE event samples include the Raw sample offset. Keep
                    # onset_s relative to the beginning of this recording.
                    event["sample"] += raw.first_samp
                    event["end_sample"] += raw.first_samp
                if not detected_events:
                    record["status"] = "no_triggers_detected"
                    record["comments"] = (
                        "No trigger events detected; no empty or fabricated event file was written."
                    )
                    warnings.append(record["comments"])
                    print(f"WARNING: {record['comments']}")
                    record["warnings"] = " | ".join(warnings)
                    index_rows.append(record)
                    continue

                if all(event["active_channels"] == 1 for event in detected_events):
                    warnings.append(
                        "All detected events use one trigger bit; data may be single-channel "
                        "despite multi-channel metadata. Event generation continued."
                    )
                if any(event["n_codes_during_event"] > 1 for event in detected_events):
                    warnings.append(
                        "Some events contained transient code changes across channel edges; "
                        "the code was built from channels that rose within each onset group."
                    )
                held_onset_events = sum(
                    event["held_channels_at_onset"] > 0 for event in detected_events
                )
                noncoactive_event_codes = sum(
                    event["grouped_bits_never_coactive"] for event in detected_events
                )
                late_falling_transitions = sum(
                    event["late_falling_code_transitions"] for event in detected_events
                )
                if held_onset_events:
                    warnings.append(
                        f"{held_onset_events} event(s) began while an earlier trigger "
                        "channel remained high; review their codes in the raw signals."
                    )
                if late_falling_transitions:
                    warnings.append(
                        f"{late_falling_transitions} late code transition(s) had no new "
                        "rising edge; these may be offset skew or unresolved events."
                    )
                if noncoactive_event_codes:
                    warnings.append(
                        f"{noncoactive_event_codes} grouped event code(s) were never "
                        "simultaneously present in the channels; review the onset delay."
                    )

                events_array = np.asarray([
                    [event["sample"], 0, event["event_id"]] for event in detected_events
                ], dtype=int)
                out_entities = _build_output_entities(raw_match)
                base = _output_base(out_entities, args.desc)
                out_dir = derivative_root / (
                    f"sub-{entities['subject']}" if entities.get("subject") else ""
                )
                if entities.get("session"):
                    out_dir /= f"ses-{entities['session']}"
                out_dir.mkdir(parents=True, exist_ok=True)
                eve_path = out_dir / f"{base}.eve"
                tsv_path = out_dir / f"{base}_detail.tsv"
                existing_pair = (eve_path.exists(), tsv_path.exists())
                complete_pair = all(
                    path.is_file() and path.stat().st_size > 0
                    for path in (eve_path, tsv_path)
                ) if any(existing_pair) else False
                if any(existing_pair) and not args.overwrite:
                    record["status"] = (
                        "skipped_existing_output" if complete_pair else "incomplete_existing_output"
                    )
                    record["events_eve"] = str(eve_path) if eve_path.is_file() else ""
                    record["detail_tsv"] = str(tsv_path) if tsv_path.is_file() else ""
                    record["n_events"] = ""
                    record["comments"] = (
                        "Complete output pair already exists; pass --overwrite to apply "
                        "the current onset-delay setting"
                        if complete_pair else "Partial or empty output pair; pass --overwrite to rebuild it"
                    )
                    record["warnings"] = " | ".join(warnings)
                    print(f"{record['comments']}.")
                    index_rows.append(record)
                    continue

                detail_df = pd.DataFrame(detected_events)
                detail_df.insert(0, "sfreq", sfreq)
                detail_df.insert(0, "max_onset_skew_ms", max_onset_skew_ms)
                detail_df["trigger_code_binary"] = detail_df["event_id"].map(
                    lambda code: format(int(code), f"0{len(C.trigger_channels_MNE)}b")
                )
                detail_df["trigger_code_bit_order"] = "MISC 001 is least significant bit"
                temp_eve = eve_path.with_name(eve_path.stem + ".tmp.eve")
                temp_tsv = tsv_path.with_name(tsv_path.stem + ".tmp.tsv")
                try:
                    mne.write_events(str(temp_eve), events_array, overwrite=True)
                    detail_df.to_csv(temp_tsv, sep="\t", index=False)
                    replace_file(temp_eve, eve_path)
                    replace_file(temp_tsv, tsv_path)
                finally:
                    for temp_path in (temp_eve, temp_tsv):
                        if temp_path.exists():
                            temp_path.unlink()

                event_id = {
                    f"binary_{format(code, f'0{len(C.trigger_channels_MNE)}b')}": int(code)
                    for code in sorted({event["event_id"] for event in detected_events})
                }
                print(f"Wrote MNE events: {eve_path} (n={len(events_array)})")
                print(f"Wrote event details: {tsv_path}")
                print("Event ID mapping:")
                print(event_id)
                for warning in warnings:
                    print(f"WARNING: {warning}")

                record.update({
                    "status": (
                        "created_review_required"
                        if held_onset_events or noncoactive_event_codes or late_falling_transitions
                        else "created"
                    ),
                    "events_eve": str(eve_path),
                    "detail_tsv": str(tsv_path),
                    "n_events": len(events_array),
                    "applied_max_onset_skew_ms": max_onset_skew_ms,
                    "held_onset_events": held_onset_events,
                    "noncoactive_event_codes": noncoactive_event_codes,
                    "late_falling_code_transitions": late_falling_transitions,
                    "event_id_mapping": json.dumps(event_id, sort_keys=True),
                    "warnings": " | ".join(warnings),
                    "comments": (
                        "Events created; ambiguous trigger codes or falling-only "
                        "changes require review before downstream use"
                        if held_onset_events or noncoactive_event_codes or late_falling_transitions
                        else "Events created from combined binary trigger states"
                    ),
                })
                index_rows.append(record)

            except Exception as exc:
                record["status"] = "failed"
                record["comments"] = f"{type(exc).__name__}: {exc}"
                record["warnings"] = " | ".join(warnings)
                print(f"Failed to process {raw_path}: {record['comments']}")
                index_rows.append(record)

    index_path = derivative_root / "auto_events_index.csv"
    for record in index_rows:
        record["configured_max_onset_skew_ms"] = max_onset_skew_ms
        record["mne_version"] = mne.__version__
    # The recordings processed now replace their rows; every other recording keeps its row.
    merged = merge_summary_rows(index_path, index_rows, ("subject", "file"))
    print(f"\nWrote events index: {index_path} ({len(merged)} rows, {len(index_rows)} from this run)")
    render_pipeline_report(cfg, config_path, script_name)
    print("Done.")


if __name__ == "__main__":
    main()
