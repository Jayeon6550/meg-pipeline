# 23-kit_photodiode_timing.py
# Photodiode timing: measure, in every recording, the delay between the trigger
# pulses and the light of the screen (the photodiode patch), report it for the
# dataset, and write event files in which the VISUAL events are moved to the
# moment the screen actually lit up.
#
# Runs after stage 8 (single-channel or multi-channel events) and before stage 9 (epochs).
# The events.json field TriggerMode of a recording says which stage 8 it reads:
#   single_channel  one trigger line per event; an event is identified by its line
#   binary_coded    one code (1-255) per event, written on the eight lines together;
#                   an event is identified by its code
#
# Input
#   - the raw .con of each recording (the photodiode channel)
#   - the stage-8 detail table of the recording
#       derivatives/8-kit_compute_events_single_channel/sub-*/[ses-*/]*_desc-<desc>_events_detail.tsv
#       derivatives/8-kit_compute_events_multi_channel/sub-*/[ses-*/]*_desc-<desc>_events_detail.tsv
#   - the events.json sidecars of the dataset (BIDS inheritance: dataset root,
#     then subject / session, then the recording; the more specific file wins):
#       "Photodiode": {"Used": true, "Channel": "KIT232", "MNEChannel": "MISC 009", ...}
#     single_channel:
#       "TriggerChannels": {"KIT224": {"Modality": "visual", "PhotodiodePatch": true, ...}, ...}
#     binary_coded:
#       "TriggerCodes": {"25": {"TrialType": "fixation", "Modality": "visual", "PhotodiodePatch": true}, ...}
#     Modality says what the event is: only "visual" events are moved.
#     PhotodiodePatch says that the patch flashes with the pulse of that line or
#     code: only those pulses are used to measure the delay (a response can
#     flash the patch without being a visual event).
#   - the YAML configuration, block "photodiode" (config_template.yml)
#
# Output (derivatives/23-kit_photodiode_timing/)
#   configs/config_<timestamp>.yml                 the configuration of the run
#   photodiode_summary.csv                         one row per recording (kept across runs)
#   photodiode_dataset_summary.csv                 the delay over the whole dataset and per trigger line
#                                                  (binary_coded: per event name)
#   figures/dataset_desc-photodiodelag.png         the delay per recording and pooled
#   sub-*/[ses-*/]<recording>_desc-<desc>_events.eve          events with the visual events corrected
#   sub-*/[ses-*/]<recording>_desc-<desc>_events_detail.tsv   the stage-8 table + the measurement of every event
#   sub-*/[ses-*/]<recording>_desc-photodiodetiming.json      settings, statistics, files of the recording
#   sub-*/[ses-*/]figures/<recording>_desc-photodiodelag.png  signal, single trials, delays
#
# Sign: delay = photodiode onset - trigger pulse onset (positive: the light comes after the pulse).

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
import mne

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mne_bids import get_entity_vals
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    parse_bids_entities_from_name,
    merge_summary_rows,
    load_summary_rows,
)

STAGE8_SINGLE_CHANNEL = "8-kit_compute_events_single_channel"
STAGE8_MULTI_CHANNEL = "8-kit_compute_events_multi_channel"
# TriggerMode values of a binary-coded recording (the names 8-kit_compute_events_multi_channel.py accepts).
MULTI_CHANNEL_MODES = {
    "multi_channel", "multi_channel_trigger", "multi_channel_trigger_mode", "multi_channels",
    "multiple_channel", "multiple_channels", "multiple_channel_trigger_mode",
    "binary_coded", "binary_coded_trigger", "binary_coded_trigger_mode",
    "multichannel", "binarycoded", "binarycodedtriggermode",
}
ALL_CODES = "all"   # photodiode.visual_codes / measure_codes: every code of the recording
SUMMARY_NAME = "photodiode_summary.csv"
DATASET_SUMMARY_NAME = "photodiode_dataset_summary.csv"
RECORD_DESC = "photodiodetiming"
FIGURE_DESC = "photodiodelag"
SUMMARY_COLUMNS = [
    "subject", "session", "task", "run", "file", "status",
    "photodiode_channel", "polarity", "n_patch_pulses", "n_flashes", "n_outliers",
    "lag_mean_ms", "lag_sd_ms", "lag_median_ms", "lag_mad_ms", "lag_iqr_ms", "lag_min_ms", "lag_max_ms",
    "flash_amplitude", "noise_sd", "snr",
    "correction", "visual_lines", "n_events", "n_visual_events", "n_corrected",
    "shift_mean_ms", "shift_min_ms", "shift_max_ms",
    "events_eve", "detail_tsv", "record_json", "figure", "comments", "mne_version",
    "trigger_mode", "visual_codes",
]
DATASET_COLUMNS = [
    "scope", "n_recordings", "n_flashes", "n_outliers",
    "lag_mean_ms", "lag_sd_ms", "lag_sem_ms", "lag_median_ms", "lag_mad_ms", "lag_iqr_ms",
    "lag_min_ms", "lag_max_ms",
    "recording_means_sd_ms", "recording_mean_min_ms", "recording_mean_max_ms",
]
# Settings of the "photodiode" block and their defaults (config_template.yml documents each).
DEFAULTS = {
    "enabled": None,               # null: follow the sidecars; true / false: force
    "channel": None,               # null: the sidecars' Photodiode.MNEChannel / Channel
    "visual_channels": None,       # null: lines whose sidecar Modality is "visual"
    "measure_channels": None,      # null: lines whose sidecar PhotodiodePatch is true (else the visual lines)
    "visual_codes": None,          # binary_coded; null: codes whose sidecar Modality is "visual"
    "measure_codes": None,         # binary_coded; null: codes whose sidecar PhotodiodePatch is true (else the visual codes)
    "events_desc": None,           # null: events.desc
    "polarity": "auto",            # auto | positive | negative (brighter = higher or lower voltage)
    "search_window_ms": [-5.0, 60.0],
    "baseline_ms": [-100.0, -5.0],
    "threshold_frac": 0.5,
    "min_snr": 10.0,
    "min_detected_frac": 0.8,
    "outlier_ms": 4.0,
    "correction": "per_event",     # per_event | recording_median | constant | none
    "constant_ms": None,
    "fallback_ms": None,
    "save_plots": True,
}
CORRECTIONS = ("per_event", "recording_median", "constant", "none")
# Statuses of a recording whose outputs are complete (it is not measured again without --overwrite).
DONE_STATUSES = ("created", "computed", "created_fallback", "created_constant_no_signal")
# Statuses of a recording whose delays enter the dataset statistics.
MEASURED_STATUSES = ("created", "computed")
_DERIVED_ENTITIES = re.compile(r"_(proc|rec|space|desc)-[^_]+")
_RECORDING_ENTITIES = ("subject", "session", "task", "acq", "run", "proc", "rec", "space", "split")


# ---------------------------------------------------------------------------
# Settings and sidecars
# ---------------------------------------------------------------------------
def photodiode_settings(cfg: dict) -> dict:
    """The "photodiode" block of the configuration with its defaults, checked."""
    block = cfg.get("photodiode") or {}
    if not isinstance(block, dict):
        raise ValueError("photodiode must be a YAML mapping")
    unknown = sorted(set(block) - set(DEFAULTS))
    if unknown:
        raise ValueError("Unknown photodiode settings: " + ", ".join(unknown))
    settings = {**DEFAULTS, **block}
    settings["correction"] = str(settings["correction"] or "none").strip().lower()
    if settings["correction"] not in CORRECTIONS:
        raise ValueError(f"photodiode.correction must be one of {', '.join(CORRECTIONS)}")
    if settings["correction"] == "constant" and settings["constant_ms"] is None:
        raise ValueError("photodiode.correction: constant needs photodiode.constant_ms")
    settings["polarity"] = str(settings["polarity"] or "auto").strip().lower()
    if settings["polarity"] not in ("auto", "positive", "negative"):
        raise ValueError("photodiode.polarity must be auto, positive or negative")
    for key in ("search_window_ms", "baseline_ms"):
        window = settings[key]
        if not (isinstance(window, (list, tuple)) and len(window) == 2 and float(window[0]) < float(window[1])):
            raise ValueError(f"photodiode.{key} must be [start, end] in ms with start < end")
        settings[key] = [float(window[0]), float(window[1])]
    if not 0.0 < float(settings["threshold_frac"]) < 1.0:
        raise ValueError("photodiode.threshold_frac must be between 0 and 1")
    return settings


def tri_state(value):
    """None, True or False from a YAML value (null, true/false, "auto")."""
    if value is None or str(value).strip().lower() in ("", "auto", "null", "none"):
        return None
    return str(value).strip().lower() in ("true", "1", "yes", "on")


def sidecar_candidates(bids_root, entities: dict, raw_path) -> list:
    """Every events.json that applies to a recording, least specific first."""
    root, raw_path = Path(bids_root), Path(raw_path)
    sub, ses, task = entities.get("subject"), entities.get("session"), entities.get("task")
    out = [root / "events.json"]
    if task:
        out.append(root / f"task-{task}_events.json")
    meg_dir = None
    if sub:
        folder, prefix = root / f"sub-{sub}", f"sub-{sub}"
        levels = [(folder, prefix)]
        if ses:
            folder, prefix = folder / f"ses-{ses}", f"{prefix}_ses-{ses}"
            levels.append((folder, prefix))
        meg_dir = folder / C.DATATYPE
        levels.append((meg_dir, prefix))
        for directory, name in levels:
            out.append(directory / f"{name}_events.json")
            if task:
                out.append(directory / f"{name}_task-{task}_events.json")
    stem = raw_path.name.split(".")[0]
    if stem.endswith("_meg"):
        stem = stem[: -len("_meg")]
    base = _DERIVED_ENTITIES.sub("", stem)
    if meg_dir is not None:
        out.append(meg_dir / f"{base}_events.json")   # a derived CON under derivatives/: the dataset's own sidecar
    out += [raw_path.with_name(base + "_events.json"), raw_path.with_name(stem + "_events.json")]
    seen, unique = set(), []
    for path in out:
        if str(path) not in seen:
            seen.add(str(path))
            unique.append(path)
    return unique


def merged_sidecar(bids_root, entities: dict, raw_path):
    """The events.json fields of a recording after inheritance, and the files they came from.

    A more specific file replaces the fields of a less specific one;
    ``TriggerChannels`` (per line), ``TriggerCodes`` (per code) and ``Photodiode`` are merged field by field,
    so the dataset-level sidecar can declare the photodiode once for every run."""
    merged, used = {}, []
    for path in sidecar_candidates(bids_root, entities, raw_path):
        if not path.is_file():
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            print(f"  Unreadable sidecar {path}: {exc}")
            continue
        if not isinstance(data, dict):
            continue
        used.append(str(path))
        for key, value in data.items():
            if key in ("TriggerChannels", "TriggerCodes") and isinstance(value, dict) and isinstance(merged.get(key), dict):
                lines = dict(merged[key])
                for line, info in value.items():
                    if isinstance(info, dict) and isinstance(lines.get(line), dict):
                        lines[line] = {**lines[line], **info}
                    else:
                        lines[line] = info
                merged[key] = lines
            elif key == "Photodiode" and isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = {**merged[key], **value}
            else:
                merged[key] = value
    return merged, used


def kit_number(value):
    """224 from 224, "224", "KIT224" or "MISC 001"; None when the text is not a KIT line."""
    text = str(value).strip().upper()
    if text.startswith("MISC"):
        digits = re.sub(r"\D", "", text)
        return 223 + int(digits) if digits else None
    digits = re.sub(r"^KIT\s*", "", text)
    return int(digits) if digits.isdigit() else None


def mne_channel_name(value, ch_names):
    """The MNE channel of a photodiode given as "MISC 009", "KIT232" or 232 (KIT n = MISC n-223)."""
    if value is None:
        return None
    text = str(value).strip()
    if text in ch_names:
        return text
    number = kit_number(text)
    if number is not None and number > 223:
        name = f"MISC {number - 223:03d}"
        if name in ch_names:
            return name
    return None


def trigger_lines(meta: dict) -> dict:
    """{224: {"name": "prime", "modality": "visual", "patch": True}} from the sidecar's TriggerChannels."""
    lines = {}
    for key, info in (meta.get("TriggerChannels") or {}).items():
        number = kit_number(key)
        if number is None:
            continue
        info = info if isinstance(info, dict) else {}
        patch = info.get("PhotodiodePatch")
        lines[number] = {
            "name": str(info.get("TrialType") or f"KIT{number}"),
            "modality": str(info.get("Modality") or "").strip().lower(),
            "patch": None if patch is None else bool(patch),
        }
    return lines


def lines_from_setting(setting, lines: dict):
    """A configured list of lines (224, "KIT224", "MISC 001" or a TrialType name) as KIT numbers."""
    if setting is None:
        return None
    by_name = {info["name"].lower(): number for number, info in lines.items()}
    out = set()
    for item in (setting if isinstance(setting, (list, tuple)) else [setting]):
        number = kit_number(item)
        if number is None:
            number = by_name.get(str(item).strip().lower())
        if number is None:
            raise ValueError(f"photodiode: '{item}' is not a trigger line of this recording")
        out.add(number)
    return out


def code_number(value):
    """25 from 25, "25", "25.0" or "code_25" (a name MATLAB can use as a field); None when it is not a code."""
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        number = int(value)
    else:
        text = str(value).strip()
        try:
            number = float(text)
        except ValueError:
            match = re.fullmatch(r"[A-Za-z_]*?(\d+)", text)
            if not match:
                return None
            number = int(match.group(1))
        if number != int(number):
            return None
        number = int(number)
    return number if number > 0 else None


def trigger_codes(meta: dict) -> dict:
    """{25: {"name": "fixation", "modality": "visual", "patch": True}} from the sidecar's TriggerCodes."""
    codes = {}
    for key, info in (meta.get("TriggerCodes") or {}).items():
        number = code_number(key)
        if number is None:
            continue
        info = info if isinstance(info, dict) else {}
        patch = info.get("PhotodiodePatch")
        codes[number] = {
            "name": str(info.get("TrialType") or number),
            "modality": str(info.get("Modality") or "").strip().lower(),
            "patch": None if patch is None else bool(patch),
        }
    return codes


def codes_from_setting(setting, codes: dict):
    """A configured list of codes (25, "25" or a TrialType name: every code of that name) as numbers.

    ``all`` (every code of the recording) is returned as ALL_CODES: the codes of a
    recording are known once its events are read."""
    if setting is None:
        return None
    if isinstance(setting, str) and setting.strip().lower() == ALL_CODES:
        return ALL_CODES
    by_name = {}
    for number, info in codes.items():
        by_name.setdefault(info["name"].lower(), set()).add(number)
    out = set()
    for item in (setting if isinstance(setting, (list, tuple)) else [setting]):
        named = by_name.get(str(item).strip().lower())
        if named:
            out |= named
            continue
        number = code_number(item)
        if number is None:
            raise ValueError(f"photodiode: '{item}' is not a trigger code or an event name of this recording "
                             "(events.json TriggerCodes)")
        out.add(number)
    return out


def codes_text(numbers, codes: dict) -> str:
    """"fixation (25, 41); stimuli (73, 137)": the codes of a set, gathered by event name."""
    by_name = {}
    for number in sorted(numbers):
        name = codes.get(number, {}).get("name", "")
        by_name.setdefault(name if name != str(number) else "", []).append(number)
    parts = [f"{name} ({', '.join(map(str, numbers))})" for name, numbers in by_name.items() if name]
    parts += [str(number) for number in by_name.get("", [])]
    return "; ".join(parts)


# ---------------------------------------------------------------------------
# Measurement
# ---------------------------------------------------------------------------
def describe(values) -> dict:
    """Mean and spread of a list of delays (ms)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return {"n": 0}
    q25, q75 = np.percentile(v, [25, 75])
    median = float(np.median(v))
    return {
        "n": int(v.size),
        "mean": float(v.mean()),
        "sd": float(v.std(ddof=1)) if v.size > 1 else float("nan"),
        "sem": float(v.std(ddof=1) / np.sqrt(v.size)) if v.size > 1 else float("nan"),
        "median": median,
        "mad": float(1.4826 * np.median(np.abs(v - median))),
        "iqr": float(q75 - q25),
        "min": float(v.min()),
        "max": float(v.max()),
    }


def measure_flashes(signal, sfreq, pulses, settings) -> dict:
    """Onset of the photodiode flash after each trigger pulse.

    For every pulse the signal is referred to its own baseline (the median of
    ``baseline_ms`` before the pulse: a median ignores a short earlier flash).
    The typical flash amplitude is the median, over pulses, of the largest
    deviation inside ``search_window_ms``; the onset of a flash is the first
    sample of the search window at ``threshold_frac`` of that amplitude above
    the pulse's own baseline, and before the search window of the next pulse.
    Returns per-pulse arrays (``lag_ms`` is NaN where
    no flash was found, ``state`` says why) and the amplitude, noise and SNR."""
    x = np.asarray(signal, dtype=float)
    pulses = np.asarray(pulses, dtype=int)
    to_samples = sfreq / 1000.0
    b0, b1 = (int(round(v * to_samples)) for v in settings["baseline_ms"])
    s0, s1 = (int(round(v * to_samples)) for v in settings["search_window_ms"])
    width = s1 - s0 + 1
    n = len(pulses)
    segments = np.full((n, width), np.nan)
    baseline = np.full(n, np.nan)
    noise_pool = []
    state = np.array(["outside_recording"] * n, dtype=object)
    for i, p in enumerate(pulses):
        if p + min(b0, s0) < 0 or p + max(b1, s1) + 1 > len(x):
            continue
        ref = x[p + b0:p + b1]
        baseline[i] = np.median(ref)
        noise_pool.append(ref - baseline[i])
        segments[i] = x[p + s0:p + s1 + 1] - baseline[i]
        state[i] = "no_flash"
    inside = np.isfinite(baseline)
    # A flash belongs to the pulse just before it: the search of a pulse stops where the
    # search of the next pulse begins (prime and target can be 33 ms apart).
    order = np.argsort(pulses, kind="stable")
    gap = np.full(n, width, dtype=int)
    gap[order[:-1]] = np.minimum(np.diff(pulses[order]), width)
    searched = segments.copy()   # what the measurement looks at; "segments" stays whole for the figure
    for i in range(n):
        searched[i, max(int(gap[i]), 1):] = np.nan
    out = {"lag_ms": np.full(n, np.nan), "onset": np.full(n, -1, dtype=int), "state": state,
           "segments": segments, "window_start": s0, "polarity": 0, "amplitude": float("nan"),
           "noise_sd": float("nan"), "snr": float("nan"), "threshold": float("nan")}
    if not inside.any():
        return out
    residual = np.concatenate(noise_pool)
    noise_sd = float(1.4826 * np.median(np.abs(residual - np.median(residual)))) or float(residual.std())
    if settings["polarity"] == "positive":
        polarity = 1
    elif settings["polarity"] == "negative":
        polarity = -1
    else:
        # The side on which the pulses deviate most, pulse by pulse. (Not the average
        # trace: a projector seen by a high-gain photodiode is a train of short light
        # pulses whose timing varies, and averages to almost nothing.)
        up = float(np.nanmedian(np.nanmax(searched[inside], axis=1)))
        down = float(np.nanmedian(np.nanmax(-searched[inside], axis=1)))
        polarity = 1 if up >= down else -1
    signed = polarity * searched
    amplitude = float(np.nanmedian(np.nanmax(signed[inside], axis=1)))
    snr = amplitude / noise_sd if noise_sd > 0 else float("inf")
    threshold = float(settings["threshold_frac"]) * amplitude
    out.update(polarity=polarity, amplitude=amplitude, noise_sd=noise_sd, snr=float(snr), threshold=threshold)
    if not (amplitude > 0 and snr >= float(settings["min_snr"])):
        return out
    for i in np.flatnonzero(inside):
        above = np.nan_to_num(signed[i], nan=-np.inf) >= threshold
        if above[0]:
            state[i] = "bright_before_pulse"   # the patch was already lit when the search window opened
            continue
        hits = np.flatnonzero(above)
        if hits.size:
            out["onset"][i] = pulses[i] + s0 + int(hits[0])
            out["lag_ms"][i] = (s0 + int(hits[0])) / to_samples
            state[i] = "ok"
    found = state == "ok"
    if found.any():
        median = np.median(out["lag_ms"][found])
        late = found & (np.abs(out["lag_ms"] - median) > float(settings["outlier_ms"]))
        state[late] = "outlier"
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
_LINE_COLOURS = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b", "#17becf", "#7f7f7f"]
# Further colours for a binary-coded recording with more event names than trigger lines.
_MORE_COLOURS = ["#e377c2", "#bcbd22", "#000000", "#aec7e8", "#ff9896", "#98df8a", "#c5b0d5", "#ffbb78"]


def recording_figure(path, title, measure, line_of_pulse, line_names, pulse_times_s, sfreq, settings, unit="V"):
    """Signal around the pulses, single trials, histogram of the delays and the delay over the recording."""
    segments, s0 = measure["segments"], measure["window_start"]
    polarity = measure["polarity"] or 1
    t_ms = (s0 + np.arange(segments.shape[1])) * 1000.0 / sfreq
    lines = sorted(set(line_of_pulse))
    palette = _LINE_COLOURS if len(lines) <= len(_LINE_COLOURS) else _LINE_COLOURS + _MORE_COLOURS
    colour = {line: palette[i % len(palette)] for i, line in enumerate(lines)}
    found = np.isin(measure["state"], ("ok", "outlier"))
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.2))
    ax = axes[0, 0]
    for line in lines:
        rows = np.flatnonzero((np.asarray(line_of_pulse) == line) & np.isfinite(segments[:, 0]))
        if not rows.size:
            continue
        seg = polarity * segments[rows]
        ax.plot(t_ms, np.mean(seg, axis=0), color=colour[line], lw=1.6,
                label=f"{line} {line_names.get(line, '')}".strip() + f" (n={rows.size})")
        ax.fill_between(t_ms, np.percentile(seg, 5, axis=0), np.percentile(seg, 95, axis=0),
                        color=colour[line], alpha=0.15, lw=0)
    ax.axvline(0.0, color="k", lw=0.8, ls=":")
    if np.isfinite(measure["threshold"]):
        ax.axhline(measure["threshold"], color="0.4", lw=0.8, ls="--", label="onset threshold")
    if found.any():
        ax.axvline(float(np.median(measure["lag_ms"][found])), color="k", lw=0.9, label="median onset")
    ax.set(xlabel="time from the trigger pulse (ms)", ylabel=f"photodiode, baseline removed ({unit})",
           title="Mean signal (band: 5th to 95th percentile of the pulses)")
    ax.legend(fontsize=8, loc="best")

    ax = axes[0, 1]
    order = np.argsort(pulse_times_s)
    image = polarity * segments[order]
    finite = image[np.isfinite(image)]
    vmax = float(np.percentile(np.abs(finite), 99.5)) if finite.size else 1.0
    ax.imshow(image, aspect="auto", origin="lower", cmap="gray", vmin=-0.1 * vmax, vmax=vmax or 1.0,
              extent=[t_ms[0], t_ms[-1], 0, len(order)], interpolation="nearest")
    ax.axvline(0.0, color="tab:red", lw=0.8, ls=":")
    ax.set(xlabel="time from the trigger pulse (ms)", ylabel="pulse (in order of time)",
           title="Every pulse (white = light)")

    ax = axes[1, 0]
    if found.any():
        lags = measure["lag_ms"]
        step = max(1000.0 / sfreq, 0.5)
        lo, hi = np.floor(np.nanmin(lags[found])) - 1.0, np.ceil(np.nanmax(lags[found])) + 1.0
        bins = np.arange(lo - step / 2, hi + step, step)
        ax.hist([lags[found & (np.asarray(line_of_pulse) == line)] for line in lines], bins=bins, stacked=True,
                color=[colour[line] for line in lines],
                label=[f"{line} {line_names.get(line, '')}".strip() for line in lines])
        ax.legend(fontsize=8)
    else:
        ax.text(0.5, 0.5, "no flash found", ha="center", va="center", transform=ax.transAxes)
    ax.set(xlabel="delay: photodiode onset - trigger pulse (ms)", ylabel="pulses", title="Delays")

    ax = axes[1, 1]
    if found.any():
        for line in lines:
            rows = found & (np.asarray(line_of_pulse) == line)
            ax.plot(np.asarray(pulse_times_s)[rows], measure["lag_ms"][rows], ".", ms=4, color=colour[line])
        rows = measure["state"] == "outlier"
        ax.plot(np.asarray(pulse_times_s)[rows], measure["lag_ms"][rows], "o", ms=7, mfc="none", mec="k",
                label=f"outlier (> {settings['outlier_ms']:g} ms from the median)")
        ax.axhline(float(np.median(measure["lag_ms"][found])), color="k", lw=0.8)
        if rows.any():
            ax.legend(fontsize=8)
    else:
        ax.text(0.5, 0.5, "no flash found", ha="center", va="center", transform=ax.transAxes)
    ax.set(xlabel="time in the recording (s)", ylabel="delay (ms)", title="Delay over the recording")
    fig.suptitle(title, fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def dataset_figure(path, per_recording: dict, project_name: str):
    """Delay of every recording (mean and SD) and the pooled histogram."""
    labels = sorted(per_recording)
    fig, axes = plt.subplots(1, 2, figsize=(12.5, max(3.6, 0.32 * len(labels) + 2.2)),
                             gridspec_kw={"width_ratios": [1.3, 1.0]})
    ax = axes[0]
    means = [np.mean(per_recording[k]) for k in labels]
    sds = [np.std(per_recording[k], ddof=1) if len(per_recording[k]) > 1 else 0.0 for k in labels]
    y = np.arange(len(labels))
    ax.errorbar(means, y, xerr=sds, fmt="o", color="#1f77b4", ecolor="0.5", capsize=3)
    pooled = np.concatenate([np.asarray(per_recording[k], dtype=float) for k in labels])
    ax.axvline(float(pooled.mean()), color="k", lw=0.8, ls="--", label=f"dataset mean {pooled.mean():.2f} ms")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=7)
    ax.set(xlabel="delay: photodiode onset - trigger pulse (ms)", title="Mean and SD per recording")
    ax.legend(fontsize=8)
    ax = axes[1]
    lo, hi = np.floor(pooled.min()) - 1.0, np.ceil(pooled.max()) + 1.0
    ax.hist(pooled, bins=np.arange(lo - 0.5, hi + 1.0, 1.0), color="#1f77b4")
    ax.set(xlabel="delay (ms)", ylabel="flashes", title=f"All flashes (n={pooled.size})")
    fig.suptitle(f"{project_name}: trigger to photodiode delay", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
def resolve_bids_root(cfg: dict, config_path: Path) -> str:
    """<project.root_override or $project.root_env> / project.name, as every stage resolves it."""
    project = cfg.get("project", {}) or {}
    override = project.get("root_override")
    if override:
        root = Path(os.path.expandvars(str(override))).expanduser()
    else:
        env_name = project.get("root_env", "MEG_DATA")
        value = os.getenv(env_name)
        if not value:
            raise EnvironmentError(f"{env_name} is not set and project.root_override not provided.")
        root = Path(value).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    return str(root.resolve() / project["name"])


def recording_base(raw_path) -> str:
    """sub-01_ses-01_task-x_run-01 from sub-01_ses-01_task-x_run-01_meg.con."""
    stem = Path(raw_path).name.split(".")[0]
    return stem[: -len("_meg")] if stem.endswith("_meg") else stem


def stage8_detail_for(bids_root, raw_path, desc: str, stage: str = STAGE8_SINGLE_CHANNEL):
    """The stage-8 detail table of a recording (same entities, desc-<desc>), or None; and the candidates seen.

    ``stage`` is the stage-8 folder read: single-channel events by default,
    STAGE8_MULTI_CHANNEL for a binary-coded recording."""
    entities = parse_bids_entities_from_name(raw_path)
    folder = Path(bids_root) / "derivatives" / stage
    if entities.get("subject"):
        folder = folder / f"sub-{entities['subject']}"
    if entities.get("session"):
        folder = folder / f"ses-{entities['session']}"
    matches = []
    for candidate in sorted(folder.glob("*_events_detail.tsv")):
        found = parse_bids_entities_from_name(candidate)
        if found.get("description") == desc and all(
                found.get(key) == entities.get(key) for key in _RECORDING_ENTITIES):
            matches.append(candidate)
    return (matches[0] if len(matches) == 1 else None), matches


def json_ready(value):
    """Plain Python for json.dump: numpy numbers converted, NaN and infinity written as null."""
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_ready(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if np.isfinite(value) else None
    if value is None or isinstance(value, str):
        return value
    return str(value)


def fmt(value, digits=3):
    """A number for the summary table ('' for NaN / None)."""
    if value is None:
        return ""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return str(value)
    return "" if not np.isfinite(value) else f"{value:.{digits}f}"


# ---------------------------------------------------------------------------
# One recording
# ---------------------------------------------------------------------------
def process_recording(raw_match, bids_root, deriv_root, cfg, settings, args, events_desc) -> dict:
    """Measure the photodiode delay of one recording and write its corrected events. Returns its summary row."""
    raw_path = Path(raw_match.fpath)
    entities = parse_bids_entities_from_name(raw_path)
    base = recording_base(raw_path)
    row = {"subject": entities.get("subject", ""), "session": entities.get("session", ""),
           "task": entities.get("task", ""), "run": entities.get("run", ""), "file": str(raw_path),
           "correction": settings["correction"]}

    def done(status, comments="", **extra):
        row.update(status=status, comments=comments, **extra)
        print(f"  -> {status}" + (f": {comments}" if comments else ""))
        return row

    meta, sidecars = merged_sidecar(bids_root, entities, raw_path)
    if not sidecars:
        return done("skipped_missing_events_json", "No events.json applies to this recording")
    mode = str(meta.get("TriggerMode", "")).strip().lower().replace("-", "_").replace(" ", "_")
    binary = mode in MULTI_CHANNEL_MODES
    if mode != "single_channel" and not binary:
        return done("skipped_wrong_trigger_mode",
                    f"TriggerMode={mode or '<missing>'} (this stage reads single_channel and binary_coded events)")
    row["trigger_mode"] = "binary_coded" if binary else "single_channel"
    stage8 = STAGE8_MULTI_CHANNEL if binary else STAGE8_SINGLE_CHANNEL
    declared = meta.get("Photodiode") if isinstance(meta.get("Photodiode"), dict) else {}
    forced = tri_state(settings["enabled"])
    used = bool(declared.get("Used")) if forced is None else forced
    if not used:
        return done("not_required", "The sidecars do not declare a photodiode (events.json: Photodiode.Used)")

    # "lines" is what identifies an event: the trigger line (single_channel) or the code (binary_coded).
    if binary:
        lines = trigger_codes(meta)
        visual = codes_from_setting(settings["visual_codes"], lines)
        measured = codes_from_setting(settings["measure_codes"], lines)
    else:
        lines = trigger_lines(meta)
        visual = lines_from_setting(settings["visual_channels"], lines)
        measured = lines_from_setting(settings["measure_channels"], lines)
    if visual is None:
        visual = {number for number, info in lines.items() if info["modality"] == "visual"}
    if measured is None:
        measured = {number for number, info in lines.items() if info["patch"]}
        if not measured:   # no PhotodiodePatch flag anywhere: the patch marks the visual events
            measured = visual if visual == ALL_CODES else set(visual)
    if not binary:
        row["visual_lines"] = ";".join(f"{n} {lines.get(n, {}).get('name', '')}".strip() for n in sorted(visual))
    if settings["correction"] != "none" and not visual:
        if binary:
            return done("missing_visual_codes",
                        "No trigger code is labelled visual (events.json TriggerCodes.<code>.Modality: visual, "
                        "or photodiode.visual_codes)")
        return done("missing_visual_lines",
                    "No trigger line is labelled visual (events.json TriggerChannels.<line>.Modality: visual, "
                    "or photodiode.visual_channels)")
    if not measured:
        if binary:
            return done("missing_patch_codes",
                        "No trigger code flashes the photodiode patch (TriggerCodes.<code>.PhotodiodePatch, "
                        "or photodiode.measure_codes)")
        return done("missing_patch_lines",
                    "No trigger line flashes the photodiode patch (TriggerChannels.<line>.PhotodiodePatch, "
                    "or photodiode.measure_channels)")

    detail_path, candidates = stage8_detail_for(bids_root, raw_path, events_desc, stage8)
    if detail_path is None:
        if candidates:
            return done("ambiguous_events", "Several stage-8 detail tables match: " + ", ".join(map(str, candidates)))
        return done("missing_events", f"No stage-8 desc-{events_desc} detail table: run "
                                      f"{stage8}.py on this recording first")

    out_dir = Path(deriv_root)
    if entities.get("subject"):
        out_dir = out_dir / f"sub-{entities['subject']}"
    if entities.get("session"):
        out_dir = out_dir / f"ses-{entities['session']}"
    eve_path = out_dir / detail_path.name.replace("_events_detail.tsv", "_events.eve")
    tsv_path = out_dir / detail_path.name
    record_path = out_dir / f"{base}_desc-{RECORD_DESC}.json"
    figure_path = out_dir / "figures" / f"{base}_desc-{FIGURE_DESC}.png"
    if record_path.is_file() and tsv_path.is_file() and not args.overwrite:
        # A recording measured by an earlier run keeps its outputs and its row of the summary
        # table; one that could not be measured then (no signal, ...) is tried again.
        try:
            with open(record_path, "r", encoding="utf-8") as handle:
                earlier = str(json.load(handle).get("status", ""))
        except (OSError, ValueError):
            earlier = ""
        if earlier in DONE_STATUSES:
            print(f"  -> existing outputs kept ({earlier}); pass --overwrite to measure again")
            return None

    try:
        raw = mne.io.read_raw_kit(raw_path, preload=False, verbose=False)
    except Exception as exc:  # noqa: BLE001
        return done("failed_reading_raw", f"{type(exc).__name__}: {exc}")
    sfreq = float(raw.info["sfreq"])
    channel = mne_channel_name(settings["channel"], raw.ch_names) if settings["channel"] is not None else (
        mne_channel_name(declared.get("MNEChannel"), raw.ch_names)
        or mne_channel_name(declared.get("Channel"), raw.ch_names))
    if channel is None:
        raw.close()
        wanted = settings["channel"] if settings["channel"] is not None else (
            declared.get("MNEChannel") or declared.get("Channel"))
        return done("missing_photodiode_channel",
                    f"Photodiode channel {wanted!r} is not in the recording" if wanted else
                    "No photodiode channel given (events.json Photodiode.MNEChannel or photodiode.channel)")
    row["photodiode_channel"] = channel

    try:
        detail = pd.read_csv(detail_path, sep="\t")
        signal = raw.get_data(picks=[channel])[0]
    except Exception as exc:  # noqa: BLE001
        raw.close()
        return done("failed_reading_input", f"{type(exc).__name__}: {exc}")
    first_samp = int(raw.first_samp)
    raw.close()

    # The pulse itself (before stage 8 moved the event by trigger_delay) is what the patch follows.
    detail = detail.sort_values("sample", kind="stable").reset_index(drop=True)
    sample_stage8 = detail["sample"].astype(int).to_numpy()
    pulse = sample_stage8.copy()
    if "sample_pulse" in detail.columns:
        known = detail["sample_pulse"].notna().to_numpy()
        pulse[known] = detail.loc[known, "sample_pulse"].astype(int).to_numpy()
    if binary:
        kit_line = detail["event_id"].astype(int).to_numpy()   # the code of every event
        present = {int(code) for code in kit_line}
        visual = present if visual == ALL_CODES else visual
        measured = present if measured == ALL_CODES else measured
        row["visual_codes"] = codes_text(visual & present, lines)
    else:
        kit_line = detail["channel_kit"].map(kit_number).to_numpy()
    is_measured = np.array([line in measured for line in kit_line])
    is_visual = np.array([line in visual for line in kit_line])
    row.update(n_events=int(len(detail)), n_visual_events=int(is_visual.sum()),
               n_patch_pulses=int(is_measured.sum()))
    if not is_measured.any():
        return done("no_patch_pulses", "The recording has no pulse on the "
                    + ("codes" if binary else "lines") + " that flash the patch")

    rows_measured = np.flatnonzero(is_measured)
    measure = measure_flashes(signal, sfreq, pulse[rows_measured] - first_samp, settings)
    found = np.isin(measure["state"], ("ok", "outlier"))
    stats = describe(measure["lag_ms"][found])
    n_outliers = int((measure["state"] == "outlier").sum())
    row.update(polarity={1: "positive", -1: "negative"}.get(measure["polarity"], ""),
               n_flashes=int(found.sum()), n_outliers=n_outliers,
               flash_amplitude=fmt(measure["amplitude"], 4), noise_sd=fmt(measure["noise_sd"], 4),
               snr=fmt(measure["snr"], 1))
    for key in ("mean", "sd", "median", "mad", "iqr", "min", "max"):
        row[f"lag_{key}_ms"] = fmt(stats.get(key))
    line_names = {number: info["name"] for number, info in lines.items()}
    per_line = {}
    for line in sorted(measured if not binary else measured & present):
        rows = found & (kit_line[rows_measured] == line)
        per_line[str(line)] = {"name": line_names.get(line, ""), **describe(measure["lag_ms"][rows]),
                               "n_pulses": int((kit_line[rows_measured] == line).sum())}
    # binary_coded: several codes can be one event (fixation of condition 1 and of condition 2):
    # the figure and the statistics per event go by the event name, and by the code where it has no name.
    event_name = np.array([line_names.get(line, str(line)) for line in kit_line], dtype=object)
    per_event = {}
    if binary:
        for name in sorted(set(event_name[rows_measured])):
            of_name = event_name[rows_measured] == name
            per_event[name] = {"codes": sorted({int(code) for code in kit_line[rows_measured][of_name]}),
                               **describe(measure["lag_ms"][found & of_name]), "n_pulses": int(of_name.sum())}

    detected_frac = found.sum() / float(len(rows_measured))
    usable = bool(found.any()) and detected_frac >= float(settings["min_detected_frac"])
    if usable:
        problem = ""
    elif not np.isfinite(measure["snr"]) or measure["snr"] < float(settings["min_snr"]):
        problem = (f"no photodiode signal on {channel}: largest deviation after the pulses "
                   f"{measure['amplitude']:.4g} V for a noise of {measure['noise_sd']:.4g} V "
                   f"(SNR {measure['snr']:.1f}, needed {float(settings['min_snr']):g})")
    else:
        problem = (f"a flash was found after {found.sum()} of {len(rows_measured)} pulses "
                   f"({100 * detected_frac:.0f} %, needed {100 * float(settings['min_detected_frac']):.0f} %)")

    if settings["save_plots"] and not args.no_plots:
        try:
            title = (f"{base}   {channel}   " + (
                f"delay {stats['mean']:.2f} ms (SD {stats['sd']:.2f}, median {stats['median']:.1f}, n={stats['n']})"
                if stats.get("n") else "no flash found") + ("   NOT USABLE" if problem else ""))
            recording_figure(figure_path, title, measure,
                             event_name[rows_measured] if binary else kit_line[rows_measured],
                             {} if binary else line_names,
                             (pulse[rows_measured] - first_samp) / sfreq, sfreq, settings)
            row["figure"] = str(figure_path)
        except Exception as exc:  # noqa: BLE001
            print(f"  [PLOT] failed ({type(exc).__name__}): {exc}")

    # ---- shift of every event (samples) ----
    shift = np.zeros(len(detail), dtype=int)
    source = np.array([""] * len(detail), dtype=object)
    correction = settings["correction"]
    status = "created"
    if correction == "constant":
        shift[is_visual] = int(round(float(settings["constant_ms"]) * sfreq / 1000.0))
        source[is_visual] = "constant"
        if problem:
            status = "created_constant_no_signal"
    elif correction == "none":
        status = "computed" if usable else ("no_photodiode_signal" if "no photodiode signal" in problem else "too_few_flashes")
    elif not usable:
        if settings["fallback_ms"] is None:
            status = "no_photodiode_signal" if "no photodiode signal" in problem else "too_few_flashes"
            correction = "none"   # nothing is written for this recording
        else:
            shift[is_visual] = int(round(float(settings["fallback_ms"]) * sfreq / 1000.0))
            source[is_visual] = "fallback"
            status = "created_fallback"
    else:
        median_shift = int(round(stats["median"] * sfreq / 1000.0))
        shift[is_visual] = median_shift
        source[is_visual] = "recording_median"
        if correction == "per_event":
            own = np.zeros(len(detail), dtype=bool)
            own[rows_measured[found]] = True
            own &= is_visual
            lag_samples = np.zeros(len(detail), dtype=int)
            lag_samples[rows_measured[found]] = measure["onset"][found] - (pulse[rows_measured[found]] - first_samp)
            shift[own] = lag_samples[own]
            source[own] = "own_flash"

    detail_out = detail.copy()
    detail_out["sample_stage8"] = sample_stage8
    lag_column = np.full(len(detail), np.nan)
    lag_column[rows_measured] = measure["lag_ms"]
    state_column = np.array([""] * len(detail), dtype=object)
    state_column[rows_measured] = measure["state"]
    onset_column = np.full(len(detail), np.nan)
    onset_column[rows_measured[found]] = measure["onset"][found] + first_samp
    if binary:
        detail_out["trial_type"] = event_name
    detail_out["modality"] = [lines.get(line, {}).get("modality", "") for line in kit_line]
    detail_out["visual"] = is_visual
    detail_out["photodiode_sample"] = pd.array(onset_column, dtype="Float64").astype("Int64")
    detail_out["photodiode_lag_ms"] = np.round(lag_column, 3)
    detail_out["photodiode_state"] = state_column
    detail_out["shift_samples"] = shift
    detail_out["shift_source"] = source
    detail_out["sample"] = sample_stage8 + shift
    detail_out["onset_s"] = detail["onset_s"].astype(float).to_numpy() + shift / sfreq

    out_dir.mkdir(parents=True, exist_ok=True)
    written_eve = ""
    try:
        detail_out.sort_values("sample", kind="stable").to_csv(tsv_path, sep="\t", index=False)
        if correction != "none":
            events = np.column_stack([detail_out["sample"].to_numpy(), np.zeros(len(detail_out), dtype=int),
                                      detail_out["event_id"].astype(int).to_numpy()]).astype(int)
            events = events[np.argsort(events[:, 0], kind="stable")]
            mne.write_events(str(eve_path), events, overwrite=True)
            written_eve = str(eve_path)
        elif eve_path.is_file():
            eve_path.unlink()   # an event file of an earlier run must not outlive a recording that is not corrected now
    except Exception as exc:  # noqa: BLE001
        return done("failed_writing_output", f"{type(exc).__name__}: {exc}")

    moved = shift[is_visual]
    shift_ms = moved * 1000.0 / sfreq
    if correction != "none" and moved.size:
        row.update(n_corrected=int(moved.size), shift_mean_ms=fmt(shift_ms.mean()),
                   shift_min_ms=fmt(shift_ms.min()), shift_max_ms=fmt(shift_ms.max()))
    record = {
        "recording": str(raw_path), "entities": entities, "status": status, "problem": problem,
        "sidecars": sidecars, "photodiode": declared, "photodiode_channel": channel, "sfreq": sfreq,
        "settings": settings, "events_desc": events_desc, "stage8_detail": str(detail_path),
        "trigger_mode": row["trigger_mode"], "stage8": stage8,
        "visual_lines": [] if binary else sorted(int(n) for n in visual),
        "patch_lines": [] if binary else sorted(int(n) for n in measured),
        "visual_codes": sorted(int(n) for n in visual & present) if binary else [],
        "patch_codes": sorted(int(n) for n in measured & present) if binary else [],
        "polarity": row["polarity"], "flash_amplitude": measure["amplitude"], "noise_sd": measure["noise_sd"],
        "snr": measure["snr"], "threshold": measure["threshold"],
        "n_patch_pulses": int(len(rows_measured)), "n_flashes": int(found.sum()), "n_outliers": n_outliers,
        "states": {str(k): int(v) for k, v in zip(*np.unique(measure["state"].astype(str), return_counts=True))},
        "lag_ms": stats, "lag_ms_per_line": {} if binary else per_line,
        "lag_ms_per_code": per_line if binary else {}, "lag_ms_per_event": per_event,
        "correction": correction, "n_visual_events": int(is_visual.sum()),
        "shift_sources": {str(k): int(v) for k, v in zip(*np.unique(source[is_visual].astype(str), return_counts=True))},
        "events_eve": written_eve, "detail_tsv": str(tsv_path),
        "figures": {"photodiodelag": row.get("figure", "")},
        "mne_version": mne.__version__, "created": datetime.now().isoformat(timespec="seconds"),
    }
    with open(record_path, "w", encoding="utf-8") as handle:
        json.dump(json_ready(record), handle, indent=2)
    row.update(events_eve=written_eve, detail_tsv=str(tsv_path), record_json=str(record_path))

    if stats.get("n"):
        print(f"  {channel}: flash after {found.sum()} of {len(rows_measured)} pulses; delay mean "
              f"{stats['mean']:.2f} ms, SD {stats['sd']:.2f}, median {stats['median']:.1f}, "
              f"range {stats['min']:.1f} to {stats['max']:.1f} ms; {n_outliers} outlier(s); SNR {measure['snr']:.0f}")
    if correction != "none" and moved.size:
        print(f"  {moved.size} visual events moved by {shift_ms.mean():.2f} ms on average "
              f"({shift_ms.min():.1f} to {shift_ms.max():.1f} ms); other events unchanged -> {eve_path.name}")
    notes = [problem] if problem else []
    if n_outliers:
        notes.append(f"{n_outliers} flash(es) more than {settings['outlier_ms']:g} ms from the median")
    if status == "created_fallback":
        notes.append(f"visual events moved by photodiode.fallback_ms = {settings['fallback_ms']} ms")
    return done(status, "; ".join(notes))


# ---------------------------------------------------------------------------
# Dataset summary
# ---------------------------------------------------------------------------
def write_dataset_summary(deriv_root: Path, merged_rows: list, project_name: str, save_plots: bool) -> None:
    """Pool the delays of every measured recording of the summary table (also those of earlier runs)."""
    per_recording, per_line, outliers = {}, {}, 0
    for row in merged_rows:
        if str(row.get("status", "")) not in MEASURED_STATUSES:
            continue
        path = Path(str(row.get("detail_tsv", "")))
        if not path.is_file():   # the table was written on another machine: same file under this dataset
            relative = str(row.get("detail_tsv", "")).replace("\\", "/").split(f"/{deriv_root.name}/")[-1]
            path = deriv_root / relative
        if not path.is_file():
            continue
        try:
            table = pd.read_csv(path, sep="\t")
        except Exception:  # noqa: BLE001
            continue
        table = table[table["photodiode_state"].isin(["ok", "outlier"])]
        if table.empty:
            continue
        label = recording_base(row.get("file", path.name))
        per_recording[label] = table["photodiode_lag_ms"].astype(float).tolist()
        outliers += int((table["photodiode_state"] == "outlier").sum())
        if "channel_kit" in table.columns:
            groups = [(f"line {line}", group) for line, group in table.groupby("channel_kit")]
        else:   # binary-coded recording: per event name (the code where the sidecar names none)
            column = "trial_type" if "trial_type" in table.columns else "event_id"
            groups = [(f"event {name}", group) for name, group in table.groupby(column)]
        for scope, group in groups:
            per_line.setdefault(scope, {})[label] = group["photodiode_lag_ms"].astype(float).tolist()
    target = deriv_root / DATASET_SUMMARY_NAME
    if not per_recording:
        if target.is_file():
            target.unlink()
        print("No recording with a measured photodiode delay: no dataset summary.")
        return

    def scope_row(scope, groups, n_out):
        pooled = describe(np.concatenate([np.asarray(v, dtype=float) for v in groups.values()]))
        means = np.array([np.mean(v) for v in groups.values()])
        return {"scope": scope, "n_recordings": len(groups), "n_flashes": pooled["n"], "n_outliers": n_out,
                **{f"lag_{key}_ms": fmt(pooled.get(key)) for key in ("mean", "sd", "sem", "median", "mad", "iqr", "min", "max")},
                "recording_means_sd_ms": fmt(means.std(ddof=1)) if means.size > 1 else "",
                "recording_mean_min_ms": fmt(means.min()), "recording_mean_max_ms": fmt(means.max())}

    rows = [scope_row("dataset (all patch lines)", per_recording, outliers)]
    for scope in sorted(per_line):
        rows.append(scope_row(scope, per_line[scope], ""))
    pd.DataFrame(rows, columns=DATASET_COLUMNS).to_csv(target, index=False)
    top = rows[0]
    print(f"\nDataset: delay {top['lag_mean_ms']} ms (SD {top['lag_sd_ms']}, median {top['lag_median_ms']}, "
          f"IQR {top['lag_iqr_ms']}) over {top['n_flashes']} flashes of {top['n_recordings']} recording(s)"
          + (f"; SD of the recording means {top['recording_means_sd_ms']} ms" if top["recording_means_sd_ms"] else ""))
    print(f"Wrote dataset summary: {target}")
    if save_plots:
        try:
            dataset_figure(deriv_root / "figures" / f"dataset_desc-{FIGURE_DESC}.png", per_recording, project_name)
        except Exception as exc:  # noqa: BLE001
            print(f"[PLOT] dataset figure failed ({type(exc).__name__}): {exc}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Measure the trigger-to-photodiode delay and move the visual events to the photodiode onset."
    )
    parser.add_argument(
        "--config", "-c", type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument("--overwrite", action="store_true", help="Measure again recordings that have outputs.")
    parser.add_argument("--no-plots", action="store_true", help="Tables and event files only, no figures.")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r") as handle:
        cfg = yaml.safe_load(handle) or {}
    settings = photodiode_settings(cfg)
    if tri_state(settings["enabled"]) is False:
        print("photodiode.enabled is false: nothing to do.")
        return
    events_cfg = cfg.get("events") or {}
    events_desc = str(settings["events_desc"] or events_cfg.get("desc") or "autopulses")

    bids_root = resolve_bids_root(cfg, config_path)
    print(f"Resolved BIDS root: {bids_root}")
    sub_cfg = cfg.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])
    all_subjects = get_entity_vals(bids_root, entity_key="subject")
    selection = BidsSelection.from_config(cfg)
    subjects = selection.filter_subjects(sorted(s for s in (include or all_subjects) if s not in exclude))
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    deriv_root = Path(bids_root) / "derivatives" / Path(__file__).stem
    deriv_root.mkdir(parents=True, exist_ok=True)
    config_copy = config_copy_dir(deriv_root) / f"config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yml"
    with open(config_copy, "w") as handle:
        yaml.dump(cfg, handle, default_flow_style=False)
    print(f"Saved copy of config to: {config_copy}")
    print(f"Correction: {settings['correction']}; stage-8 events: desc-{events_desc}")

    summary_rows = []
    for sub in subjects:
        print("\n" + "=" * 70 + f"\nSubject: {sub}\n" + "=" * 70)
        try:
            raw_matches = selection.find_matching_paths(
                bids_root, datatypes=C.DATATYPE, subjects=sub, extensions=tuple(C.MEG_EXTENSIONS))
        except Exception as exc:  # noqa: BLE001
            summary_rows.append({"subject": sub, "file": "", "status": "failed_searching_raw",
                                 "comments": f"{type(exc).__name__}: {exc}"})
            print(f"Could not search MEG files for sub-{sub}: {exc}")
            continue
        if not raw_matches:
            print(f"No MEG files found for sub-{sub}.")
            continue
        for raw_match in raw_matches:
            print(f"\n--- Processing: {raw_match.fpath}")
            try:
                row = process_recording(raw_match, bids_root, deriv_root, cfg, settings, args, events_desc)
                if row is not None:
                    summary_rows.append(row)
            except Exception as exc:  # noqa: BLE001  (one recording must not stop the others)
                print(f"  -> failed: {type(exc).__name__}: {exc}")
                entities = parse_bids_entities_from_name(raw_match.fpath)
                summary_rows.append({"subject": entities.get("subject", sub), "session": entities.get("session", ""),
                                     "task": entities.get("task", ""), "run": entities.get("run", ""),
                                     "file": str(raw_match.fpath), "status": "failed",
                                     "comments": f"{type(exc).__name__}: {exc}"})

    for record in summary_rows:
        record["mne_version"] = mne.__version__
    summary_path = deriv_root / SUMMARY_NAME
    merged = merge_summary_rows(summary_path, summary_rows, ("subject", "file"), SUMMARY_COLUMNS)
    print(f"\nWrote summary table: {summary_path} ({len(merged)} rows, {len(summary_rows)} from this run)")
    write_dataset_summary(deriv_root, load_summary_rows(summary_path), str((cfg.get("project") or {}).get("name", "")),
                          bool(settings["save_plots"]) and not args.no_plots)

    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
