# 7-kit_detect_bad_channels.py
# Audit every KIT sensor of each stage-2 recording with the bad-channel checks
# MNE-Python offers, and record the resulting bad-channel list so that later
# stages (9-kit_apply_filters, ICA, epoching, the report) all use the same one.
#
# Channel conventions on the NYUAD KIT system (as read by MNE):
#   - the 207 head sensors are KIT axial gradiometers; MNE types them 'mag'
#     (coil FIFFV_COIL_KIT_GRAD, unit T). These are the channels audited here.
#   - the 16 reference magnetometers, and MEG 092 (a broken sensor retyped as a
#     reference), are 'ref_meg' (coil FIFFV_COIL_KIT_REF_MAG). They are never
#     part of the analysis and are excluded from every pick in this script.
#
# Checks (all on evenly spaced segments of the recording, see bad_channels.*):
#   flat / peak   mne.preprocessing.annotate_amplitude: consecutive-sample
#                 peak-to-peak below `flat` or above `peak` for more than
#                 bad_percent of a segment.
#   variance      robust z-score (median/MAD) of log10 channel standard
#                 deviation on the 1-40 Hz band-passed segment.
#   psd           robust z-score of mean log power in [psd.fmin, psd.fmax].
#   line_noise    power at the mains frequency relative to neighbouring bands
#                 (dB), robust z-score across channels.
#   lof           mne.preprocessing.find_bad_channels_lof (Local Outlier
#                 Factor across channels, MNE >= 1.7).
#   maxwell       mne.preprocessing.find_bad_channels_maxwell (opt-in, off by
#                 default: SSS based, experimental on KIT data (no fine
#                 calibration, reference sensors ignored) and ~40 s/segment).
#   rank          mne.compute_rank of the band-passed segment (information).
#
# Decision: NOTHING is labelled bad without a human. Per recording the stage
# runs three passes, in this order:
#   1. Inspection (GUI): MNE's raw-data browser opens on the 207 gradiometers
#      with only human-provided marks pre-set (info['bads'] of the stage-2 FIF
#      and the YAML `manual` list). Click a channel name to toggle it bad;
#      close the browser to continue. This pass is deliberately unbiased: the
#      automatic checks have not run yet.
#   2. Automatic checks: the detectors above produce *candidates* (flat, or at
#      least bad_channels.decision.min_detectors agreeing checks), minus the
#      YAML `ignore_detected` list. In an interactive run they are computed in
#      a separate process while the inspection browser is open.
#   3. Confirmation (GUI): when there are candidates the reviewer has not
#      already marked, the PSD, metric and trace figures and an interactive
#      PSD open beside the browser, which is pre-marked with the reviewer's
#      marks plus the candidates. Whatever is still marked when the browser
#      closes is the decision; unmarked candidates are recorded as rejected.
# The final list is the reviewer's decision plus the YAML `manual` channels.
# With --no-gui the stage only computes and stores the candidates
# (review_status "pending"): final_bads then holds human-provided channels
# only, and stage 9 warns that proposals are waiting for review. Reviews are
# kept across reruns until --review-all (redo) or --reset-review (discard).
# Everything is written per recording as
#   <entities>_desc-badchannels.json          decision + review + settings + provenance
#   <entities>_desc-badchannels_metrics.tsv   one row per channel, all metrics
#   figures/<entities>_desc-badchannels_{psd,metrics,sensors,traces}.png
#                                             example traces
# and summarised in bad_channels_summary.csv. Stage 9 reads the JSON through
# utilities.final_bad_channels_for_recording and writes info['bads'] into the
# filtered FIF, so every later stage inherits the list.

from __future__ import annotations

import argparse
import importlib
import json
import multiprocessing
import os
import threading
import warnings
from datetime import datetime
from pathlib import Path

import sys
import time

import matplotlib

# Interactive by default (inspection and confirmation in MNE's browser);
# --no-gui computes the candidates headlessly without labelling anything.


def _in_worker_process() -> bool:
    """True inside the spawned pass-2 worker (also while it re-imports this module)."""
    process = multiprocessing.current_process()
    return multiprocessing.parent_process() is not None or bool(getattr(process, "_inheriting", False))


GUI_REQUESTED = (
    "--no-gui" not in sys.argv[1:] and "-h" not in sys.argv[1:] and "--help" not in sys.argv[1:]
    and not _in_worker_process()  # the pass-2 worker process never draws
)
GUI_AVAILABLE = False
if GUI_REQUESTED:
    try:
        matplotlib.use("QtAgg")
        import matplotlib.backends.backend_qtagg  # noqa: F401  (verifies a Qt binding exists)
        GUI_AVAILABLE = True
    except Exception as exc:  # pragma: no cover - no Qt binding on this machine
        print(f"[gui] Qt backend unavailable ({exc}).")
        matplotlib.use("Agg")
else:
    matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import mne  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (  # noqa: E402
    render_pipeline_report,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    replace_file,  # noqa: E402
    config_copy_dir,
    BAD_CHANNELS_DESC,
    BAD_CHANNELS_STAGE,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    bad_channel_record_path,
    build_fif_output_name_from_entities,
    current_summary_output_paths,
    file_identity,
    same_identity,
    load_summary_rows,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

warnings.filterwarnings("ignore", category=RuntimeWarning)

DETECTORS = ("flat", "peak", "variance", "psd", "line_noise", "lof", "maxwell")

SUMMARY_COLUMNS = (
    "timestamp", "subject", "session", "task", "run", "split", "proc",
    "in_fif", "n_channels", "estimated_rank", "n_segments",
    "n_flat", "n_peak", "n_variance", "n_psd", "n_line_noise", "n_lof",
    "n_maxwell", "pre_existing_bads", "manual", "ignored",
    "inspection_bads", "candidates", "confirmed", "rejected", "review_status",
    "final_bads", "n_final_bads", "record_json", "metrics_tsv", "status", "error",
    "mne_version",
)
# One summary row per recording; a rerun replaces the row with the same key
# and keeps every other row, so the summary always covers the whole cohort.
SUMMARY_KEY = ("subject", "session", "task", "run", "split", "proc")

METRIC_COLUMNS = (
    "ch_name", "pre_existing_bad", "flat_fraction", "peak_fraction",
    "std_log10", "std_z", "psd_db", "psd_z", "line_noise_db", "line_noise_z",
    "lof_score", "maxwell_noisy_fraction", "maxwell_flat_fraction",
    "detectors", "n_detectors", "candidate", "manual", "ignored",
    "inspection_bad", "confirmed_bad", "rejected_candidate", "final_bad",
)


# -------------------------------
# Helpers
# -------------------------------
def _ts():
    return datetime.now().isoformat(timespec="seconds")


def _append_subject_log(sub_log_path: Path, lines):
    sub_log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sub_log_path, "a", encoding="utf-8") as handle:
        for line in lines:
            handle.write(line.rstrip() + "\n")


def _summary_key(row: dict) -> tuple:
    return tuple("" if row.get(key) is None else str(row.get(key)) for key in SUMMARY_KEY)


def _load_summary_rows(summary_csv: Path) -> list[dict]:
    """Rows already in bad_channels_summary.csv (earlier runs, other subjects).

    Strict: the summary is rewritten after every recording, so a file that is
    momentarily unreadable (a Box lock) must stop the run rather than be
    replaced by a table holding this run's rows only.
    """
    return load_summary_rows(summary_csv, strict=True)


def _write_summary(summary_csv: Path, rows: list[dict], row: dict | None = None) -> None:
    """Insert or replace ``row`` (by recording key) and rewrite the CSV."""
    if row is not None:
        key = _summary_key(row)
        rows[:] = [existing for existing in rows if _summary_key(existing) != key]
        rows.append(dict(row))
    rows.sort(key=_summary_key)
    frame = pd.DataFrame(rows, columns=list(SUMMARY_COLUMNS))
    tmp_path = summary_csv.with_suffix(".csv.tmp")
    frame.to_csv(tmp_path, index=False)
    replace_file(tmp_path, summary_csv)


class _ReportRefresher:
    """
    Re-render the pipeline report in the background after each recording, so
    the report follows the reviews without waiting for the whole cohort and
    without delaying the next browser window. Requests that arrive while a
    render runs are coalesced into one more render; the runner's lock and
    convergence loop handle a watcher rendering at the same time.
    """

    def __init__(self, cfg, cfg_path: Path, script_name: str):
        self._args = (cfg, cfg_path, script_name)
        self._lock = threading.Lock()
        self._pending = False
        self._thread = None

    def request(self) -> None:
        with self._lock:
            self._pending = True
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._loop, name="report-refresh", daemon=False,
                )
                self._thread.start()

    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._pending:
                    return
                self._pending = False
            try:
                render_pipeline_report(*self._args)
            except Exception as exc:  # the report must never stop the review
                print(f"[reports] background refresh failed: {exc}")

    def finish(self) -> None:
        """Wait for a running background render, then render once more if needed."""
        thread = self._thread
        if thread is not None and thread.is_alive():
            print("[reports] waiting for the background render to finish...")
            thread.join()
        render_pipeline_report(*self._args)


def _as_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _channel_list(value) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value]


def _subject_channel_map(value) -> dict[str, list[str]]:
    """Normalise a YAML mapping subject -> channel list (with/without 'sub-')."""
    mapping = {}
    if isinstance(value, dict):
        for key, channels in value.items():
            label = str(key)
            if label.startswith("sub-"):
                label = label[4:]
            mapping[label] = _channel_list(channels)
    return mapping


def _bad_channel_settings(cfg) -> dict:
    """Read bad_channels.* from the YAML with the defaults documented above."""
    block = (cfg or {}).get("bad_channels", {}) or {}
    segments = block.get("segments", {}) or {}
    flat = block.get("flat", {}) or {}
    peak = block.get("peak", {}) or {}
    variance = block.get("variance", {}) or {}
    psd = block.get("psd", {}) or {}
    line_noise = block.get("line_noise", {}) or {}
    lof = block.get("lof", {}) or {}
    maxwell = block.get("maxwell", {}) or {}
    decision = block.get("decision", {}) or {}
    review = block.get("review", {}) or {}
    return {
        "enabled": bool(block.get("enabled", True)),
        "segments": {
            "count": max(1, _as_int(segments.get("count", 8), 8)),
            "duration_s": max(5.0, _as_float(segments.get("duration_s", 60.0), 60.0)),
            "skip_edges_s": max(0.0, _as_float(segments.get("skip_edges_s", 5.0), 5.0)),
        },
        "resample_hz": max(50.0, _as_float(block.get("resample_hz", 200.0), 200.0)),
        "bandpass": [
            _as_float((block.get("bandpass") or [1.0, 40.0])[0], 1.0),
            _as_float((block.get("bandpass") or [1.0, 40.0])[1], 40.0),
        ],
        "flat": {
            "threshold_t": _as_float(flat.get("threshold_t", 1e-16), 1e-16),
            "bad_percent": _as_float(flat.get("bad_percent", 5.0), 5.0),
            "min_segment_fraction": _as_float(flat.get("min_segment_fraction", 0.5), 0.5),
        },
        "peak": {
            "threshold_t": _as_float(peak.get("threshold_t", 5e-12), 5e-12),
            "bad_percent": _as_float(peak.get("bad_percent", 5.0), 5.0),
            "min_segment_fraction": _as_float(peak.get("min_segment_fraction", 0.5), 0.5),
        },
        "min_duration_s": _as_float(block.get("min_duration_s", 0.005), 0.005),
        "variance": {"z_threshold": _as_float(variance.get("z_threshold", 5.0), 5.0)},
        "psd": {
            "fmin": _as_float(psd.get("fmin", 1.0), 1.0),
            "fmax": _as_float(psd.get("fmax", 40.0), 40.0),
            "z_threshold": _as_float(psd.get("z_threshold", 5.0), 5.0),
        },
        "line_noise": {
            "enabled": bool(line_noise.get("enabled", True)),
            "z_threshold": _as_float(line_noise.get("z_threshold", 5.0), 5.0),
            "min_db": _as_float(line_noise.get("min_db", 10.0), 10.0),
        },
        "lof": {
            "enabled": bool(lof.get("enabled", True)),
            "n_neighbors": max(2, _as_int(lof.get("n_neighbors", 20), 20)),
            "threshold": _as_float(lof.get("threshold", 1.5), 1.5),
        },
        "maxwell": {
            # Off by default: experimental on KIT and about 40 s per segment.
            "enabled": bool(maxwell.get("enabled", False)),
            "limit": _as_float(maxwell.get("limit", 7.0), 7.0),
            "duration": _as_float(maxwell.get("duration", 5.0), 5.0),
            "min_count": max(1, _as_int(maxwell.get("min_count", 5), 5)),
            "min_segment_fraction": _as_float(maxwell.get("min_segment_fraction", 0.5), 0.5),
        },
        "decision": {
            "min_detectors": max(1, _as_int(decision.get("min_detectors", 2), 2)),
        },
        "review": {
            "scaling_t": _as_float(review.get("scaling_t", 2e-12), 2e-12),
            # The browser shows one cut per automatic segment (same positions
            # along the recording), band-passed once and resampled, so it
            # opens in seconds instead of preloading the whole recording.
            "cut_duration_s": max(5.0, _as_float(review.get("cut_duration_s", 20.0), 20.0)),
            "resample_hz": max(0.0, _as_float(review.get("resample_hz", 150.0), 150.0)),
            "whole_recording": bool(review.get("whole_recording", False)),
            # Browser page: what is redrawn on every scroll or key press.
            "window_s": max(2.0, _as_float(review.get("window_s", 10.0), 10.0)),
            "n_channels": max(5, _as_int(review.get("n_channels", 40), 40)),
            # Drawing: antialiased traces cost seconds per redraw with Qt 6
            # software rendering; OpenGL (GPU) makes them cheap again.
            "antialiasing": bool(review.get("antialiasing", False)),
            "use_opengl": bool(review.get("use_opengl", False)),
        },
        "manual": _subject_channel_map(block.get("manual")),
        "ignore_detected": _subject_channel_map(block.get("ignore_detected")),
        "save_plots": bool(block.get("save_plots", True)),
    }


def _detection_settings(settings: dict) -> dict:
    """The subset of settings whose change invalidates saved metrics."""
    keys = (
        "segments", "resample_hz", "bandpass", "flat", "peak", "min_duration_s",
        "variance", "psd", "line_noise", "lof", "maxwell",
    )
    return {key: settings[key] for key in keys}


def _robust_z(values: np.ndarray) -> np.ndarray:
    """(x - median) / (1.4826 * MAD); zeros when MAD is zero."""
    values = np.asarray(values, dtype=float)
    finite = np.isfinite(values)
    z = np.full(values.shape, np.nan)
    if finite.sum() < 3:
        return z
    median = np.median(values[finite])
    mad = np.median(np.abs(values[finite] - median)) * 1.4826
    if mad <= 0:
        std = values[finite].std()
        if std <= 0:
            z[finite] = 0.0
            return z
        z[finite] = (values[finite] - median) / std
        return z
    z[finite] = (values[finite] - median) / mad
    return z


MIN_RECORDING_S = 2.0  # shorter recordings cannot be analysed (no spectrum, no filter)


def _plan_segments(raw, settings: dict) -> list[tuple[float, float]]:
    """
    Evenly spaced analysis windows (tmin, tmax) in seconds, all within the
    recording. Edge cases: a recording shorter than 2 x skip_edges_s loses
    the edge skipping; one shorter than a window is analysed as a single
    window; one too short for `count` windows gets as many as fit.
    """
    total = float(raw.times[-1])  # last valid time, so every tmax can be cropped
    if total < MIN_RECORDING_S:
        raise ValueError(f"recording too short to analyse ({total:.2f} s < {MIN_RECORDING_S:g} s)")
    skip = settings["segments"]["skip_edges_s"]
    duration = settings["segments"]["duration_s"]
    count = settings["segments"]["count"]
    available = total - 2 * skip
    if available < MIN_RECORDING_S:
        skip, available = 0.0, total
    if available <= duration:
        return [(skip, skip + available)]
    count = max(1, min(count, int(available // duration)))
    if count == 1:
        start = skip + (available - duration) / 2
        return [(start, start + duration)]
    starts = np.linspace(skip, skip + available - duration, count)
    return [(float(start), float(start + duration)) for start in starts]


def _line_noise_db(psd: np.ndarray, freqs: np.ndarray, line_freq: float):
    """Power at the mains frequency relative to its neighbourhood, in dB."""
    if line_freq <= 0 or freqs[-1] < line_freq + 3:
        return np.full(psd.shape[0], np.nan)
    at_line = (freqs >= line_freq - 1.0) & (freqs <= line_freq + 1.0)
    around = ((freqs >= line_freq - 10.0) & (freqs <= line_freq - 3.0)) | (
        (freqs >= line_freq + 3.0) & (freqs <= line_freq + 10.0)
    )
    if at_line.sum() == 0 or around.sum() == 0:
        return np.full(psd.shape[0], np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = psd[:, at_line].mean(axis=1) / np.median(psd[:, around], axis=1)
        return 10.0 * np.log10(ratio)


def _analyse_segment(raw, tmin: float, tmax: float, picks, settings: dict) -> dict:
    """Run every detector on one segment and return per-channel arrays."""
    seg = raw.copy().crop(tmin=tmin, tmax=tmax).load_data(verbose=False)
    seg.info["bads"] = []  # evaluate every head sensor, including pre-marked ones
    sfreq = float(seg.info["sfreq"])
    names = [seg.ch_names[index] for index in picks]
    n = len(picks)
    out = {"tmin": tmin, "tmax": tmax}

    # flat / peak (unfiltered data, consecutive-sample peak-to-peak)
    try:
        _, amp_bads = mne.preprocessing.annotate_amplitude(
            seg,
            peak={"mag": settings["peak"]["threshold_t"]},
            flat={"mag": settings["flat"]["threshold_t"]},
            bad_percent=settings["flat"]["bad_percent"],
            min_duration=settings["min_duration_s"],
            picks=picks,
            verbose=False,
        )
    except Exception as exc:  # pragma: no cover - defensive
        amp_bads = []
        out["amplitude_error"] = f"{type(exc).__name__}: {exc}"
    # annotate_amplitude cannot tell us whether a *returned bad* was flat or
    # peaked; derive that from the data directly.
    data = seg.get_data(picks=picks)
    steps = np.abs(np.diff(data, axis=1))
    out["flat_fraction"] = (steps < settings["flat"]["threshold_t"]).mean(axis=1)
    out["peak_fraction"] = (steps > settings["peak"]["threshold_t"]).mean(axis=1)
    out["amplitude_bads"] = list(amp_bads)
    out["flat_flag"] = np.array([
        name in amp_bads and out["flat_fraction"][index] * 100.0 >= settings["flat"]["bad_percent"]
        for index, name in enumerate(names)
    ])
    out["peak_flag"] = np.array([
        name in amp_bads and out["peak_fraction"][index] * 100.0 >= settings["peak"]["bad_percent"]
        for index, name in enumerate(names)
    ])
    del steps

    # PSD on the unfiltered segment (band power and line noise)
    fmax = min(100.0, sfreq / 2.0 - 1.0)
    try:
        spectrum = seg.compute_psd(
            method="welch", picks=picks, fmin=0.5, fmax=fmax,
            n_fft=int(min(seg.n_times, 2 * sfreq)), verbose=False,
        )
        psd, freqs = spectrum.get_data(return_freqs=True)
        band = (freqs >= settings["psd"]["fmin"]) & (freqs <= settings["psd"]["fmax"])
        with np.errstate(divide="ignore"):
            out["psd_db"] = 10.0 * np.log10(np.maximum(psd[:, band].mean(axis=1), 1e-40))
        out["line_noise_db"] = _line_noise_db(psd, freqs, float(C.LINE_FREQUENCY))
        out["psd"] = psd
        out["freqs"] = freqs
    except Exception as exc:  # pragma: no cover - defensive
        out["psd_db"] = np.full(n, np.nan)
        out["line_noise_db"] = np.full(n, np.nan)
        out["psd_error"] = f"{type(exc).__name__}: {exc}"

    # Band-passed, resampled copy for variance, LOF and rank
    l_freq, h_freq = settings["bandpass"]
    h_freq = min(h_freq, sfreq / 2.0 - 1.0)
    segf = seg.copy().pick(picks)
    segf.filter(l_freq=l_freq, h_freq=h_freq, verbose=False)
    if settings["resample_hz"] < sfreq:
        segf.resample(settings["resample_hz"], verbose=False)
    stds = segf.get_data().std(axis=1)
    with np.errstate(divide="ignore"):
        out["std_log10"] = np.log10(np.maximum(stds, 1e-30))

    if settings["lof"]["enabled"]:
        try:
            _, lof_scores = mne.preprocessing.find_bad_channels_lof(
                segf, n_neighbors=min(settings["lof"]["n_neighbors"], n - 1),
                threshold=settings["lof"]["threshold"], return_scores=True,
                verbose=False,
            )
            # MNE flags |negative_outlier_factor| >= threshold; report the
            # positive outlier factor (about 1 for inliers).
            out["lof_score"] = np.abs(np.asarray(lof_scores, dtype=float))
        except Exception as exc:
            out["lof_score"] = np.full(n, np.nan)
            out["lof_error"] = f"{type(exc).__name__}: {exc}"
    else:
        out["lof_score"] = np.full(n, np.nan)

    try:
        rank = mne.compute_rank(segf, rank=None, verbose=False)
        out["rank"] = int(sum(rank.values()))
    except Exception:
        out["rank"] = None
    del segf

    # Maxwell-based detection (optional; experimental on KIT)
    out["maxwell_noisy"] = []
    out["maxwell_flat"] = []
    if settings["maxwell"]["enabled"]:
        maxwell_kwargs = dict(
            limit=settings["maxwell"]["limit"],
            duration=settings["maxwell"]["duration"],
            min_count=settings["maxwell"]["min_count"],
            ignore_ref=True, h_freq=min(40.0, sfreq / 2.0 - 1.0),
            verbose=False,
        )
        attempts = (
            dict(coord_frame="head", origin="auto"),
            dict(coord_frame="meg", origin=(0.0, 0.0, 0.04)),
        )
        last_error = None
        for attempt in attempts:
            try:
                noisy, flat = mne.preprocessing.find_bad_channels_maxwell(
                    seg, **attempt, **maxwell_kwargs
                )
                out["maxwell_noisy"] = [name for name in noisy if name in names]
                out["maxwell_flat"] = [name for name in flat if name in names]
                out["maxwell_frame"] = attempt["coord_frame"]
                last_error = None
                break
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
        if last_error:
            out["maxwell_error"] = last_error
    seg.close()
    return out


def _aggregate(segments: list[dict], names: list[str], settings: dict) -> pd.DataFrame:
    """Combine per-segment arrays into one metrics table (medians, fractions)."""
    n_seg = len(segments)
    n = len(names)

    def median_of(key):
        stack = np.vstack([seg.get(key, np.full(n, np.nan)) for seg in segments])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanmedian(stack, axis=0)

    def fraction_of(key):
        stack = np.vstack([seg.get(key, np.zeros(n, dtype=bool)) for seg in segments])
        return stack.mean(axis=0)

    def fraction_in(key):
        counts = np.zeros(n)
        for seg in segments:
            flagged = set(seg.get(key, []))
            counts += np.array([name in flagged for name in names], dtype=float)
        return counts / n_seg

    table = pd.DataFrame({"ch_name": names})
    table["flat_fraction"] = median_of("flat_fraction")
    table["peak_fraction"] = median_of("peak_fraction")
    table["std_log10"] = median_of("std_log10")
    table["std_z"] = _robust_z(table["std_log10"].to_numpy())
    table["psd_db"] = median_of("psd_db")
    table["psd_z"] = _robust_z(table["psd_db"].to_numpy())
    table["line_noise_db"] = median_of("line_noise_db")
    table["line_noise_z"] = _robust_z(table["line_noise_db"].to_numpy())
    table["lof_score"] = median_of("lof_score")
    table["maxwell_noisy_fraction"] = fraction_in("maxwell_noisy")
    table["maxwell_flat_fraction"] = fraction_in("maxwell_flat")
    flat_fraction_of_segments = fraction_of("flat_flag")
    peak_fraction_of_segments = fraction_of("peak_flag")

    flags = {
        "flat": (flat_fraction_of_segments >= settings["flat"]["min_segment_fraction"])
        | (table["maxwell_flat_fraction"] >= settings["maxwell"]["min_segment_fraction"]),
        "peak": peak_fraction_of_segments >= settings["peak"]["min_segment_fraction"],
        "variance": np.abs(table["std_z"].fillna(0)) >= settings["variance"]["z_threshold"],
        "psd": np.abs(table["psd_z"].fillna(0)) >= settings["psd"]["z_threshold"],
        "line_noise": (
            settings["line_noise"]["enabled"]
            & (table["line_noise_z"].fillna(0) >= settings["line_noise"]["z_threshold"])
            & (table["line_noise_db"].fillna(0) >= settings["line_noise"]["min_db"])
        ),
        "lof": settings["lof"]["enabled"]
        & (table["lof_score"].fillna(0) >= settings["lof"]["threshold"]),
        "maxwell": settings["maxwell"]["enabled"]
        & (table["maxwell_noisy_fraction"] >= settings["maxwell"]["min_segment_fraction"]),
    }
    for key, values in flags.items():
        table[f"flag_{key}"] = np.asarray(values, dtype=bool)
    table["detectors"] = [
        ";".join(key for key in DETECTORS if row[f"flag_{key}"])
        for _, row in table.iterrows()
    ]
    table["n_detectors"] = table[[f"flag_{key}" for key in DETECTORS if key != "flat"]].sum(axis=1)
    table["detected"] = table["flag_flat"] | (
        table["n_detectors"] >= settings["decision"]["min_detectors"]
    )
    return table


def _neighbours(info, picks, target: str, k: int = 3) -> list[str]:
    positions = np.array([info["chs"][index]["loc"][:3] for index in picks])
    names = [info.ch_names[index] for index in picks]
    if target not in names:
        return []
    origin = positions[names.index(target)]
    order = np.argsort(np.linalg.norm(positions - origin, axis=1))
    return [names[index] for index in order if names[index] != target][:k]


def _save_figures(raw, picks, table: pd.DataFrame, segments: list[dict],
                  final_bads: list[str], figure_dir: Path, prefix: str,
                  settings: dict, keys=("psd", "metrics", "sensors", "traces"),
                  marked: list[str] | None = None) -> dict:
    """PSD, metric scatter, sensor map and example traces; returns the paths.

    ``final_bads``: the channels to highlight (candidates and human marks);
    ``marked``: the subset a human marked (legend "marked" vs "candidate";
    defaults to ``final_bads`` when the figures show a final decision).
    """
    figure_dir.mkdir(parents=True, exist_ok=True)
    names = list(table["ch_name"])
    marked = set(final_bads if marked is None else marked)
    highlight = [name for name in names if name in final_bads or table.loc[
        table["ch_name"] == name, "detected"
    ].iloc[0]]
    paths = {}
    colors = plt.cm.tab10.colors
    keys = set(keys)

    # 1) PSD
    spectra = [seg for seg in segments if "psd" in seg]
    if spectra and "psd" in keys:
        psd = np.median(np.stack([seg["psd"] for seg in spectra]), axis=0)
        freqs = spectra[0]["freqs"]
        fig, ax = plt.subplots(figsize=(11, 5.5))
        with np.errstate(divide="ignore"):
            db = 10.0 * np.log10(np.maximum(psd, 1e-40))
        for index, name in enumerate(names):
            if name in highlight:
                continue
            ax.plot(freqs, db[index], color="#9aa3ad", linewidth=0.5, alpha=0.6)
        ax.plot(freqs, np.median(db, axis=0), color="black", linewidth=1.4,
                label="median channel")
        for j, name in enumerate(highlight):
            index = names.index(name)
            is_flat = bool(table.loc[table["ch_name"] == name, "flag_flat"].iloc[0])
            label = f"{name} ({'marked' if name in marked else 'candidate'}"
            label += ", flat: below axis)" if is_flat else ")"
            ax.plot(freqs, db[index], color=colors[j % 10], linewidth=1.4, label=label)
        ax.axvspan(float(C.LINE_FREQUENCY) - 1, float(C.LINE_FREQUENCY) + 1,
                   color="#f59e0b", alpha=0.12, linewidth=0)
        # Keep the axis readable when a flat channel sits far below the others.
        median_db = np.median(db, axis=0)
        plausible = db[np.nanmax(db, axis=1) > np.nanmedian(median_db) - 60.0]
        if plausible.size:
            ax.set_ylim(np.nanmin(plausible) - 5.0, np.nanmax(plausible) + 5.0)
        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel("Power spectral density (dB re 1 T²/Hz)")
        ax.set_title(f"{prefix}: Welch PSD, median over {len(spectra)} segments")
        ax.grid(color="#e5e7eb", linewidth=0.6)
        ax.legend(fontsize=8, loc="upper right", ncol=2 if len(highlight) > 6 else 1)
        fig.tight_layout()
        paths["psd"] = figure_dir / f"{prefix}_psd.png"
        fig.savefig(paths["psd"], dpi=150)
        plt.close(fig)

    # 2) metric scatter (z-scores clipped to +/-15 so one dead channel does
    #    not squash the axis; the TSV keeps the raw values)
    clip = 15.0
    if "metrics" not in keys:
        detected = None
    if "metrics" in keys:
        std_z = table["std_z"].clip(-clip, clip)
        psd_z = table["psd_z"].clip(-clip, clip)
        fig, axes = plt.subplots(1, 2, figsize=(12, 5))
        detected = table["detected"].to_numpy()
        ax = axes[0]
        ax.scatter(std_z, table["lof_score"], s=18, color="#9aa3ad", label="channel")
        ax.scatter(std_z[detected], table["lof_score"][detected], s=36,
                   color="#dc2626", label="candidate")
        ax.axvline(settings["variance"]["z_threshold"], color="#dc2626", linestyle="--", linewidth=0.8)
        ax.axvline(-settings["variance"]["z_threshold"], color="#dc2626", linestyle="--", linewidth=0.8)
        ax.axhline(settings["lof"]["threshold"], color="#2563a6", linestyle="--", linewidth=0.8)
        ax.set_xlabel(f"Variance z-score (log10 std, 1-40 Hz; clipped at ±{clip:g})")
        ax.set_ylabel("LOF outlier factor")
        for name in highlight:
            row = table[table["ch_name"] == name].iloc[0]
            ax.annotate(name, (float(np.clip(row["std_z"], -clip, clip)), row["lof_score"]), fontsize=7,
                        xytext=(3, 3), textcoords="offset points")
        ax.legend(fontsize=8)
        ax.grid(color="#e5e7eb", linewidth=0.6)
        ax = axes[1]
        ax.scatter(psd_z, table["line_noise_db"], s=18, color="#9aa3ad")
        ax.scatter(psd_z[detected], table["line_noise_db"][detected], s=36, color="#dc2626")
        ax.axvline(settings["psd"]["z_threshold"], color="#dc2626", linestyle="--", linewidth=0.8)
        ax.axvline(-settings["psd"]["z_threshold"], color="#dc2626", linestyle="--", linewidth=0.8)
        ax.axhline(settings["line_noise"]["min_db"], color="#f59e0b", linestyle="--", linewidth=0.8)
        ax.set_xlabel(f"Band power z-score ({settings['psd']['fmin']:g}-{settings['psd']['fmax']:g} Hz; clipped at ±{clip:g})")
        ax.set_ylabel(f"Line noise at {C.LINE_FREQUENCY} Hz (dB above neighbours)")
        for name in highlight:
            row = table[table["ch_name"] == name].iloc[0]
            ax.annotate(name, (float(np.clip(row["psd_z"], -clip, clip)), row["line_noise_db"]), fontsize=7,
                        xytext=(3, 3), textcoords="offset points")
        ax.grid(color="#e5e7eb", linewidth=0.6)
        fig.suptitle(f"{prefix}: per-channel metrics (red = automatic candidate)")
        fig.tight_layout()
        paths["metrics"] = figure_dir / f"{prefix}_metrics.png"
        fig.savefig(paths["metrics"], dpi=150)
        plt.close(fig)

    # 3) sensor map with the final bad channels in red
    if "sensors" in keys:
        sensors_path = _save_sensor_map(raw, final_bads, figure_dir, prefix)
        if sensors_path is not None:
            paths["sensors"] = sensors_path

    # 4) example traces of the bad channels against their nearest neighbours
    shown = [name for name in final_bads if name in names][:8]
    if shown and segments and "traces" in keys:
        tmin = segments[0]["tmin"]
        excerpt = raw.copy().crop(tmin=tmin, tmax=min(tmin + 10.0, raw.times[-1])).load_data()
        fig, axes = plt.subplots(len(shown), 1, figsize=(11, 2.2 * len(shown)), squeeze=False)
        times = excerpt.times
        for ax, name in zip(axes[:, 0], shown):
            neighbours = _neighbours(raw.info, picks, name, k=3)
            for j, other in enumerate(neighbours):
                ax.plot(times, excerpt.get_data(picks=[other])[0] * 1e15, color="#9aa3ad",
                        linewidth=0.6, label="neighbour" if j == 0 else None)
            ax.plot(times, excerpt.get_data(picks=[name])[0] * 1e15, color="#dc2626",
                    linewidth=0.8, label=name)
            ax.set_ylabel("fT")
            ax.legend(fontsize=7, loc="upper right")
            ax.grid(color="#e5e7eb", linewidth=0.6)
        axes[-1, 0].set_xlabel(f"Time (s, from {tmin:g} s)")
        fig.suptitle(f"{prefix}: marked channels (red) versus their three nearest neighbours (unfiltered)")
        fig.tight_layout()
        paths["traces"] = figure_dir / f"{prefix}_traces.png"
        fig.savefig(paths["traces"], dpi=150)
        plt.close(fig)
        excerpt.close()
    return paths


def _save_sensor_map(raw, final_bads, figure_dir: Path, prefix: str):
    """Sensor layout with the final bad channels in red; returns the PNG path."""
    figure_dir.mkdir(parents=True, exist_ok=True)
    try:
        info = raw.info.copy()
        info["bads"] = [name for name in final_bads if name in info.ch_names]
        fig = mne.viz.plot_sensors(
            info, kind="topomap", ch_type="mag", show_names=False, show=False,
        )
        fig.set_size_inches(6.5, 6.5)
        fig.suptitle(
            f"{prefix}: final bad channels in red "
            f"({', '.join(final_bads) if final_bads else 'none'})", fontsize=9,
        )
        path = figure_dir / f"{prefix}_sensors.png"
        fig.savefig(path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        return path
    except Exception as exc:
        print(f"  Could not draw the sensor map: {exc}")
        return None


def _open_context_figures(raw, picks, prefix: str, settings: dict, figure_paths: dict,
                          keys=("psd", "metrics", "traces")) -> list:
    """Open the saved evidence figures and an interactive PSD; return the figures."""
    open_figures = []
    for key in keys:
        path = figure_paths.get(key)
        if path and Path(path).is_file():
            try:
                image = plt.imread(str(path))
                height = max(4.0, 11.0 * image.shape[0] / image.shape[1])
                fig, ax = plt.subplots(figsize=(11, height))
                ax.imshow(image)
                ax.axis("off")
                fig.canvas.manager.set_window_title(f"{key}: {prefix}")
                fig.tight_layout()
                fig.show()
                open_figures.append(fig)
            except Exception as exc:
                print(f"  Could not open saved figure {path}: {exc}")
    try:
        tmin, tmax = _plan_segments(raw, settings)[0]
        seg = raw.copy().crop(tmin=tmin, tmax=tmax).load_data()
        seg.info["bads"] = []
        fmax = min(100.0, seg.info["sfreq"] / 2.0 - 1.0)
        spectrum = seg.compute_psd(method="welch", picks=picks, fmin=0.5, fmax=fmax,
                                   n_fft=int(min(seg.n_times, 2 * seg.info["sfreq"])), verbose=False)
        fig = spectrum.plot(picks=picks, exclude=(), show=False, spatial_colors=True)
        fig.suptitle(f"{prefix}: PSD of segment {tmin:g}-{tmax:g} s (click a trace to print its name)")
        fig.canvas.manager.set_window_title(f"interactive PSD: {prefix}")
        fig.show()
        open_figures.append(fig)
        seg.close()
    except Exception as exc:
        print(f"  Interactive PSD unavailable: {exc}")
    return open_figures


def _close_figures(figures) -> None:
    for fig in figures:
        try:
            plt.close(fig)
        except Exception:
            pass


def _mmss(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _review_cuts(plan: list[tuple[float, float]], settings: dict) -> list[tuple[float, float]]:
    """The part of each automatic segment that the browser shows."""
    if settings["review"]["whole_recording"]:
        return []
    duration = settings["review"]["cut_duration_s"]
    return [(tmin, min(tmax, tmin + duration)) for tmin, tmax in plan]


def _build_review_raw(raw, picks, settings: dict, plan: list[tuple[float, float]]):
    """
    The data the reviewer sees in the browser: the KIT gradiometers only, as
    one cut per automatic segment (the first ``review.cut_duration_s`` seconds
    of each), band-passed once with ``bandpass`` and resampled to
    ``review.resample_hz``, then joined end to end. Each cut starts with an
    annotation giving its position in the original recording, and MNE marks
    the joins with ``BAD boundary`` / ``EDGE boundary`` annotations. A few
    minutes of pre-filtered data open in seconds, whereas the whole recording
    would be preloaded and filtered by the browser first.

    With ``review.whole_recording: true`` the browser gets the full
    recording and filters on the fly (slow for long recordings). Returns the
    raw and a description dict for the record.
    """
    cuts = _review_cuts(plan, settings)
    sfreq = float(raw.info["sfreq"])
    l_freq, h_freq = settings["bandpass"]
    h_freq = min(h_freq, sfreq / 2.0 - 1.0)
    if not cuts:
        review = raw.copy().pick(picks)
        review.info["bads"] = []
        return review, {"mode": "whole_recording", "cuts": [], "prefiltered": False,
                        "bandpass": [l_freq, h_freq], "sfreq": sfreq}
    resample = settings["review"]["resample_hz"]
    pieces = []
    for index, (tmin, tmax) in enumerate(cuts, start=1):
        piece = raw.copy().crop(tmin=tmin, tmax=tmax).pick(picks).load_data(verbose=False)
        piece.info["bads"] = []
        piece.set_annotations(None)
        piece.filter(l_freq=l_freq, h_freq=h_freq, verbose=False)
        if 0 < resample < sfreq:
            piece.resample(resample, verbose=False)
        piece.set_annotations(mne.Annotations(
            onset=[0.0], duration=[0.0],
            description=[f"cut {index}/{len(cuts)}: {_mmss(tmin)}-{_mmss(tmax)} of the recording"],
        ))
        pieces.append(piece)
    review = mne.concatenate_raws(pieces, verbose=False)
    return review, {
        "mode": "cuts", "cuts": [{"tmin": tmin, "tmax": tmax} for tmin, tmax in cuts],
        "total_s": float(sum(tmax - tmin for tmin, tmax in cuts)),
        "prefiltered": True, "bandpass": [l_freq, h_freq],
        "sfreq": float(review.info["sfreq"]),
    }


def _browse_for_bads(review_raw, review_info: dict, names, premarked, title: str,
                     settings: dict) -> tuple[list[str], str]:
    """
    Open MNE's raw-data browser (mne-qt-browser when installed) on the review
    data with ``premarked`` channels already bad. Clicking a channel name
    toggles it; closing the window returns. Returns the channels that are
    marked bad when the window closes, and the browser backend used.
    """
    backend = "matplotlib"
    try:
        mne.viz.set_browser_backend("qt", verbose=False)
        backend = "qt"
    except Exception:
        mne.viz.set_browser_backend("matplotlib", verbose=False)
    review_raw.info["bads"] = [name for name in premarked if name in review_raw.ch_names]
    kwargs = dict(
        duration=settings["review"]["window_s"], n_channels=settings["review"]["n_channels"],
        scalings=dict(mag=settings["review"]["scaling_t"]),
        title=title, show_scrollbars=True, verbose=False,
    )
    if not review_info.get("prefiltered"):
        l_freq, h_freq = review_info["bandpass"]
        kwargs.update(highpass=l_freq, lowpass=h_freq, filtorder=4)
    if backend == "qt":
        # Open without blocking, apply the drawing settings (mne-qt-browser
        # restores antialiasing from QSettings, and with Qt 6 software
        # rendering that costs seconds per redraw), then block until closed.
        fig = review_raw.plot(block=False, show=True, use_opengl=settings["review"]["use_opengl"], **kwargs)
        _apply_browser_drawing_settings(fig, settings)
        _block_browser(fig)
    else:
        review_raw.plot(block=True, **kwargs)
    marked = sorted(name for name in review_raw.info["bads"] if name in names)
    return marked, backend


def _apply_browser_drawing_settings(fig, settings: dict) -> None:
    """Force antialiasing to the configured value on an open mne-qt-browser."""
    wanted = bool(settings["review"]["antialiasing"])
    try:
        current = bool(getattr(fig.mne, "antialiasing", wanted))
        if current != wanted:
            fig._toggle_antialiasing()  # redraws; saved to QSettings on close
        print(f"  Browser drawing: antialiasing {'on' if wanted else 'off'}, "
              f"OpenGL {'on' if getattr(fig.mne, 'use_opengl', False) else 'off'}.", flush=True)
    except Exception as exc:  # pragma: no cover - depends on the browser version
        print(f"  (could not apply the browser drawing settings: {exc})")


def _block_browser(fig) -> None:
    """Run the Qt event loop until the browser window is closed."""
    try:
        from mne.viz.utils import _show_browser
        _show_browser(show=False, block=True, fig=fig)
        return
    except Exception:
        pass
    from qtpy.QtWidgets import QApplication
    app = QApplication.instance()
    while not getattr(fig, "_closed", False):
        app.processEvents()
        time.sleep(0.02)


def _describe_review_data(review_info: dict) -> str:
    if review_info.get("mode") == "cuts":
        cuts = review_info["cuts"]
        return (f"{len(cuts)} cuts of {cuts[0]['tmax'] - cuts[0]['tmin']:g} s "
                f"({_mmss(review_info['total_s'])} in total), band-passed "
                f"{review_info['bandpass'][0]:g}-{review_info['bandpass'][1]:g} Hz at "
                f"{review_info['sfreq']:g} Hz; the annotation at the start of each cut "
                "gives its position in the recording")
    return (f"whole recording, filtered on the fly "
            f"{review_info['bandpass'][0]:g}-{review_info['bandpass'][1]:g} Hz")


def _run_detection(fif_path: Path, picks, names, settings: dict,
                   plan: list[tuple[float, float]], result: dict, tag: str = "") -> None:
    """Pass 2 on its own file handle, so it can run while the reviewer inspects."""
    try:
        raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
        segments = []
        for index, (tmin, tmax) in enumerate(plan, start=1):
            print(f"    {tag}segment {index}/{len(plan)}: {tmin:.1f}-{tmax:.1f} s", flush=True)
            segments.append(_analyse_segment(raw, tmin, tmax, picks, settings))
        raw.close()
        result["segments"] = segments
        result["table"] = _aggregate(segments, names, settings)
    except Exception as exc:  # reported by the caller
        result["error"] = exc


def _detection_worker(fif_path: str, picks, names, settings: dict, plan, conn) -> None:
    """Entry point of the pass-2 subprocess; sends the result back over ``conn``."""
    result = {}
    try:
        _run_detection(Path(fif_path), picks, names, settings, plan, result, tag="[2/3] ")
        if "error" in result:
            conn.send({"error": f"{type(result['error']).__name__}: {result['error']}"})
        else:
            conn.send({"segments": result["segments"], "table": result["table"]})
    except Exception as exc:
        try:
            conn.send({"error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
    finally:
        conn.close()


def _start_detection_process(fif_path: Path, picks, names, settings: dict, plan):
    """
    Run pass 2 in a separate process while the reviewer inspects. A process,
    not a thread: the checks are CPU bound and would otherwise share the GIL
    with the browser, which then draws and scrolls sluggishly. The worker's
    BLAS thread count is capped so cores stay free for the GUI. Returns
    ``(process, connection)`` or ``None`` when the process cannot start.
    """
    n_threads = str(max(1, min(8, (os.cpu_count() or 2) // 2)))
    keys = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")
    previous = {key: os.environ.get(key) for key in keys}
    for key in keys:
        os.environ[key] = n_threads  # inherited by the child only
    try:
        ctx = multiprocessing.get_context("spawn")
        parent_conn, child_conn = ctx.Pipe(duplex=False)
        proc = ctx.Process(
            target=_detection_worker, name="bad-channel-detection", daemon=True,
            args=(str(fif_path), list(map(int, picks)), list(names), settings, list(plan), child_conn),
        )
        proc.start()
        child_conn.close()
        return proc, parent_conn
    except Exception as exc:
        print(f"  [2/3] Could not start the background process ({exc}); "
              "the checks will run after the inspection.")
        return None
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _print_browser_help() -> None:
    print("In the browser: click a channel NAME to toggle bad/good (bad = grey),")
    print("arrow keys scroll channels/time, 'home'/'end' change the window length,")
    print("'+'/'-' change the scaling, 'a' opens the annotation tool.")
    print("Close the browser window to continue.", flush=True)


def _inspect_recording(review_raw, review_info: dict, names, human_marks: list[str],
                       prefix: str, settings: dict) -> dict:
    """Pass 1: unbiased inspection with only human-provided marks pre-set."""
    print("\n" + "-" * 70)
    print(f"[1/3] Manual inspection: {prefix}")
    print(f"Shown: {_describe_review_data(review_info)}")
    print(f"Pre-marked (human sources only, no automatic check yet): {human_marks or 'none'}")
    _print_browser_help()
    print("-" * 70, flush=True)
    marked, backend = _browse_for_bads(
        review_raw, review_info, names, human_marks, f"[1/3] Inspection: {prefix}", settings,
    )
    print(f"Marked after inspection: {marked or 'none'}", flush=True)
    return {"inspected_at": _ts(), "backend": backend, "pre_marked": sorted(human_marks),
            "bads": marked, "data_shown": review_info}


def _confirm_candidates(raw, picks, review_raw, review_info: dict, names, table: pd.DataFrame,
                        inspection_bads: list[str], candidates: list[str], prefix: str,
                        settings: dict, figure_paths: dict,
                        prompt_only: list[str] | None = None) -> dict:
    """
    Pass 3: show the evidence for the automatic candidates; the reviewer decides.

    ``prompt_only`` restricts the candidates put to the reviewer (used when new
    candidates appear after a review); ``candidates`` is always recorded in full.
    """
    to_prompt = candidates if prompt_only is None else prompt_only
    new_candidates = [name for name in to_prompt if name not in inspection_bads]
    print("\n" + "-" * 70)
    print(f"[3/3] Confirmation of automatic candidates: {prefix}")
    if not new_candidates:
        print("No automatic candidate beyond what you already marked; nothing to confirm.")
        print("-" * 70, flush=True)
        return {
            "confirmed_at": _ts(), "backend": "", "shown": False,
            "candidates": sorted(candidates), "pre_marked": sorted(inspection_bads),
            "bads": sorted(inspection_bads), "confirmed": [], "rejected": [],
        }
    print("Candidates proposed by the automatic checks (pre-marked in the browser):")
    for name in new_candidates:
        row = table.loc[table["ch_name"] == name].iloc[0]
        print(f"  {name}: {row['detectors']}  | std z {row['std_z']:.1f}, psd z {row['psd_z']:.1f}, "
              f"line {row['line_noise_db']:.1f} dB, lof {row['lof_score']:.2f}, "
              f"flat {row['flat_fraction']:.2f}, peak {row['peak_fraction']:.2f}")
    print("Keep a candidate marked to confirm it, click its name to reject it.")
    _print_browser_help()
    print("-" * 70, flush=True)
    figures = _open_context_figures(raw, picks, prefix, settings, figure_paths)
    premarked = sorted(set(inspection_bads) | set(new_candidates))
    try:
        marked, backend = _browse_for_bads(
            review_raw, review_info, names, premarked, f"[3/3] Confirm candidates: {prefix}",
            settings,
        )
    finally:
        _close_figures(figures)
    confirmed = sorted(name for name in new_candidates if name in marked)
    rejected = sorted(name for name in new_candidates if name not in marked)
    print(f"Decision: bad = {marked or 'none'} (confirmed {confirmed or 'none'}, rejected {rejected or 'none'})",
          flush=True)
    return {
        "confirmed_at": _ts(), "backend": backend, "shown": True,
        "candidates": sorted(candidates), "pre_marked": premarked,
        "bads": marked, "confirmed": confirmed, "rejected": rejected,
        "data_shown": review_info,
    }


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Audit KIT sensors for flat, noisy and outlying channels and record the bad-channel list."
    )
    parser.add_argument(
        "--config", "-c",
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Recompute metrics even when a record with the same input and detection settings exists.",
    )
    parser.add_argument(
        "--no-plots", action="store_true", help="Skip the figures (faster).",
    )
    parser.add_argument(
        "--no-gui", action="store_true",
        help="Compute the automatic candidates only; label nothing. Records get "
             "review_status 'pending' until the stage is run with the GUI.",
    )
    parser.add_argument(
        "--review-all", action="store_true",
        help="Redo the inspection and confirmation for recordings already reviewed "
             "(the browser starts from the previous decision).",
    )
    parser.add_argument(
        "--reset-review", action="store_true",
        help="Discard saved reviews; recordings become 'pending' again.",
    )
    args = parser.parse_args()
    if not args.no_gui and not GUI_AVAILABLE:
        raise SystemExit(
            "Interactive mode needs a desktop session with a Qt binding (PySide6 is in the "
            "neurowaves environment). Run on a machine with a display, or pass --no-gui to "
            "compute the automatic candidates only."
        )
    if not args.no_gui and ("debugpy" in sys.modules or "pydevd" in sys.modules or sys.gettrace() is not None):
        print("=" * 70)
        print("WARNING: running under a debugger. The raw-data browser is pure Python and")
        print("becomes several times slower when traced. Start the stage with")
        print("'Run Without Debugging' (Ctrl+F5 in VS Code) or from a terminal.")
        print("=" * 70, flush=True)
    if not args.no_gui:
        try:
            importlib.import_module("mne_qt_browser")
        except Exception:
            print("WARNING: mne-qt-browser is not installed in this interpreter; MNE's matplotlib "
                  "browser will be used, which is very slow for 207 channels. Install it with "
                  "'pip install mne-qt-browser'.", flush=True)

    cfg_path = Path(args.config).expanduser()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with open(cfg_path, "r", encoding="utf-8") as handle:
        CFG = yaml.safe_load(handle) or {}
    print(f"Loaded config from: {cfg_path.resolve()}")

    # Resolve dataset root (same rule as every other stage)
    proj_cfg = CFG.get("project", {}) or {}
    root_override = proj_cfg.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = cfg_path.resolve().parent / root
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = cfg_path.resolve().parent / root
    root = root.resolve()
    project_name = proj_cfg["name"]
    bids_root = root / project_name
    print(f"Resolved BIDS root: {bids_root}")

    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])
    selection = BidsSelection.from_config(CFG)
    settings = _bad_channel_settings(CFG)
    save_plots = settings["save_plots"] and not args.no_plots

    SRC_ROOT = resolve_kit2fiff_derivative_root(bids_root, CFG)
    if not SRC_ROOT.exists():
        raise FileNotFoundError(f"Source derivatives not found: {SRC_ROOT}")
    current_inputs = current_summary_output_paths(SRC_ROOT, "kit2fiff_summary.csv", "fif_out")

    OUT_ROOT = bids_root / "derivatives" / BAD_CHANNELS_STAGE
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(OUT_ROOT) / f"config_{timestamp_str}.yml"
    with open(config_save_path, "w", encoding="utf-8") as handle:
        yaml.dump(CFG, handle, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    if not settings["enabled"]:
        print("bad_channels.enabled is false; nothing to do.")
        return

    subjects_all = sorted(p.name.replace("sub-", "") for p in SRC_ROOT.glob("sub-*") if p.is_dir())
    subjects = sorted(s for s in (include or subjects_all) if s not in exclude)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    # The summary is rewritten after every recording (merged with the rows of
    # earlier runs) and the report is refreshed in the background, so a review
    # shows up in the report as soon as its browser windows close.
    summary_csv = OUT_ROOT / "bad_channels_summary.csv"
    summary_rows = _load_summary_rows(summary_csv)
    if summary_rows:
        print(f"Existing summary: {summary_csv} ({len(summary_rows)} rows; rows of the "
              "recordings processed now are replaced, the others are kept)")
    refresher = _ReportRefresher(CFG, cfg_path, Path(__file__).stem)
    n_processed = 0
    for sub in subjects:
        print("\n" + "=" * 70)
        print(f"Subject: {sub}")
        print("=" * 70)
        sub_src = SRC_ROOT / f"sub-{sub}"
        if not sub_src.exists():
            print(f"No kit2fiff outputs for sub-{sub}; skipping.")
            continue
        fif_files = sorted(
            path for path in sub_src.rglob("*.fif")
            if current_inputs is None or path.resolve() in current_inputs
        )
        if not fif_files:
            print(f"No FIFF files under {sub_src}; skipping.")
            continue
        sub_out_root = OUT_ROOT / f"sub-{sub}"
        sub_log = sub_out_root / "bad_channel_log.txt"
        manual = settings["manual"].get(sub, [])
        ignored = settings["ignore_detected"].get(sub, [])

        for fif_path in fif_files:
            if fif_path.stem.rsplit("-", 1)[-1].isdigit():
                continue  # MNE loads split parts through the base FIF.
            ent = parse_bids_entities_from_name(fif_path)
            if not selection.matches(ent):
                continue
            record_path = bad_channel_record_path(bids_root, ent)
            out_dir = record_path.parent
            out_dir.mkdir(parents=True, exist_ok=True)
            prefix = build_fif_output_name_from_entities(ent, BAD_CHANNELS_DESC)[: -len("_raw.fif")]
            metrics_path = out_dir / f"{prefix}_metrics.tsv"
            figure_dir = out_dir / "figures"

            row = {
                "timestamp": _ts(), "subject": ent.get("subject", sub),
                "session": ent.get("session", ""), "task": ent.get("task", ""),
                "run": ent.get("run", ""), "split": ent.get("split", ""),
                "proc": ent.get("proc", ""), "in_fif": str(fif_path),
                "record_json": str(record_path), "metrics_tsv": str(metrics_path),
                "manual": ";".join(manual), "ignored": ";".join(ignored),
                "status": "success", "error": "",
            }
            print(f"\n--- Bad channel audit ---\nIN : {fif_path}\nOUT: {record_path}")

            raw = None
            table = None
            segments = []
            reused = False
            try:
                raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
                picks = mne.pick_types(raw.info, meg=True, ref_meg=False, exclude=[])
                names = [raw.ch_names[index] for index in picks]
                if len(names) < 3:
                    raise ValueError(f"only {len(names)} KIT gradiometer(s) in this FIF; nothing to audit")
                pre_existing = [name for name in raw.info["bads"] if name in names]
                identity = file_identity(fif_path)
                detection = _detection_settings(settings)

                saved = {}
                if record_path.is_file():
                    try:
                        saved = json.loads(record_path.read_text(encoding="utf-8")) or {}
                    except Exception as exc:
                        print(f"  Existing record unreadable ({exc}).")
                        saved = {}
                previous_review = None
                review_on_other_input = False
                if not args.reset_review and isinstance(saved.get("review"), dict):
                    previous_review = saved["review"]
                    if not same_identity(saved.get("input"), identity):
                        # The FIF content changed since the review (a stage-2 re-save; a
                        # synced copy with a new mtime still matches): the decision is
                        # shown to the reviewer again, preloaded, and is not applied
                        # unconfirmed in a --no-gui run.
                        review_on_other_input = True
                        print("  NOTE: the saved review was made on a different version of this FIF; "
                              "it is reopened for confirmation" + (" (pending until confirmed: --no-gui)."
                                                                   if args.no_gui else "."))
                unknown_manual = sorted(set(manual) - set(names))
                if unknown_manual:
                    print(f"  WARNING: manual bad channels not found in this recording: {unknown_manual}")
                human_marks = sorted((set(pre_existing) | set(manual)) & set(names))

                # Which passes run for this recording
                do_review = (not args.no_gui) and (previous_review is None or args.review_all or review_on_other_input)
                inspection = None
                review_raw = None
                review_info = {}

                # ---- Pass 2 (part 1): can the saved metrics be reused?
                if saved and metrics_path.is_file() and not args.overwrite:
                    try:
                        if (
                            same_identity(saved.get("input"), identity)
                            and saved.get("detection_settings") == detection
                        ):
                            table = pd.read_csv(metrics_path, sep="\t", dtype={"ch_name": str})
                            for key in DETECTORS:
                                table[f"flag_{key}"] = table[f"flag_{key}"].astype(bool)
                            # Re-apply the current decision rule to the saved flags, so a
                            # change of decision.min_detectors needs no recompute.
                            table["n_detectors"] = table[
                                [f"flag_{key}" for key in DETECTORS if key != "flat"]
                            ].sum(axis=1)
                            table["candidate"] = table["flag_flat"] | (
                                table["n_detectors"] >= settings["decision"]["min_detectors"]
                            )
                            reused = True
                            print("  [2/3] Metrics reused from the existing record (same input and settings).")
                    except Exception as exc:
                        print(f"  Existing record not reusable ({exc}); recomputing.")
                        table = None

                if table is None:
                    plan = _plan_segments(raw, settings)
                else:
                    plan = [(seg["tmin"], seg["tmax"]) for seg in saved.get("segments", [])]
                    if not plan:
                        plan = _plan_segments(raw, settings)

                # ---- Pass 2 (part 2): the automatic checks. In an interactive
                # run they are computed in a background thread while the
                # reviewer inspects (pass 1), so there is no wait in between;
                # the reviewer does not see their result until pass 3.
                worker = None
                detection_result = {}
                t_detect = time.perf_counter()
                if table is None:
                    print(f"  [2/3] Automatic checks on {len(plan)} segment(s) of up to "
                          f"{settings['segments']['duration_s']:g} s, {len(picks)} KIT gradiometers "
                          f"(ref_meg excluded){' - running in a background process during the inspection' if do_review else ''}.")
                    if do_review:
                        worker = _start_detection_process(fif_path, picks, names, settings, plan)
                    else:
                        _run_detection(fif_path, picks, names, settings, plan, detection_result)

                if do_review:
                    # ---- Pass 1: unbiased manual inspection (before any automatic result)
                    t_review = time.perf_counter()
                    review_raw, review_info = _build_review_raw(raw, picks, settings, plan)
                    print(f"  Review copy ready in {time.perf_counter() - t_review:.1f} s.", flush=True)
                    start_marks = human_marks
                    if previous_review is not None:
                        start_marks = sorted(set(previous_review.get("bads", [])) | set(human_marks))
                    inspection = _inspect_recording(
                        review_raw, review_info, names, start_marks, prefix, settings,
                    )

                if worker is not None:
                    proc, conn = worker
                    if proc.is_alive():
                        print("  [2/3] Waiting for the automatic checks to finish...", flush=True)
                    try:
                        detection_result = conn.recv()
                    except EOFError:
                        detection_result = {"error": "the background process ended without a result"}
                    proc.join()
                    if "error" in detection_result:
                        print(f"  [2/3] Background checks failed ({detection_result['error']}); "
                              "running them now.")
                        detection_result = {}
                        _run_detection(fif_path, picks, names, settings, plan, detection_result)
                elif table is None and do_review:
                    _run_detection(fif_path, picks, names, settings, plan, detection_result)
                if table is None:
                    if "error" in detection_result:
                        raise detection_result["error"]
                    print(f"  [2/3] Automatic checks done in {time.perf_counter() - t_detect:.0f} s.", flush=True)
                    segments = detection_result["segments"]
                    table = detection_result["table"]
                    table = table.rename(columns={"detected": "candidate"})
                    ranks = [seg["rank"] for seg in segments if seg.get("rank") is not None]
                    estimated_rank = int(np.median(ranks)) if ranks else ""
                    errors = sorted({
                        value for seg in segments for key, value in seg.items() if key.endswith("_error")
                    })
                else:
                    estimated_rank = saved.get("estimated_rank", "")
                    errors = saved.get("detector_errors", [])

                table["pre_existing_bad"] = table["ch_name"].isin(pre_existing)
                table["manual"] = table["ch_name"].isin(manual)
                table["ignored"] = table["ch_name"].isin(ignored)
                # Candidates = automatic detections minus the YAML ignore list.
                # They are proposals only; a human confirms them in pass 3.
                table["candidate"] = table["candidate"] & ~table["ignored"]
                candidates = sorted(table.loc[table["candidate"], "ch_name"])
                by_detector = {
                    key: sorted(table.loc[table[f"flag_{key}"], "ch_name"]) for key in DETECTORS
                }
                print(f"  Automatic candidates: {candidates or 'none'}")
                for key in DETECTORS:
                    if by_detector[key]:
                        print(f"    {key:>10}: {by_detector[key]}")
                if errors:
                    print(f"  detector warnings: {errors}")

                # Evidence figures (drawn with the candidates highlighted)
                ordered = [column for column in METRIC_COLUMNS] + [f"flag_{key}" for key in DETECTORS]
                figure_paths = {
                    key: figure_dir / f"{prefix}_{key}.png"
                    for key in ("psd", "metrics", "sensors", "traces")
                    if (figure_dir / f"{prefix}_{key}.png").is_file()
                }
                need_figures = save_plots and (not reused or not figure_paths.get("psd") or not figure_paths.get("metrics"))
                if need_figures:
                    if not segments:
                        plan_fig = _plan_segments(raw, settings)
                        segments = [_analyse_segment(raw, plan_fig[0][0], plan_fig[0][1], picks, settings)]
                    table["detected"] = table["candidate"]
                    highlight = sorted(set(candidates) | set(human_marks))
                    figure_paths = _save_figures(
                        raw, picks, table, segments, highlight, figure_dir, prefix, settings,
                        marked=human_marks,
                    )

                # ---- Pass 3: human confirmation of the candidates
                review = previous_review
                # Candidates the previous review never saw (new decision rule,
                # shorter ignore list, ...): they must be put to a reviewer too.
                unseen = []
                if previous_review is not None and not do_review:
                    prev_conf = previous_review.get("confirmation") or {}
                    seen = set(prev_conf.get("candidates") or []) | set(previous_review.get("bads") or [])
                    unseen = [name for name in candidates if name not in seen]
                if do_review:
                    confirmation = _confirm_candidates(
                        raw, picks, review_raw, review_info, names, table, inspection["bads"],
                        candidates, prefix, settings, figure_paths,
                    )
                    review = {
                        "status": "reviewed",
                        "inspection": inspection,
                        "confirmation": confirmation,
                        "bads": sorted(set(confirmation["bads"]) | set(manual)),
                        "reviewed_at": confirmation["confirmed_at"],
                        "started_from": "previous_review" if previous_review is not None else "fresh",
                    }
                elif unseen and not args.no_gui:
                    print(f"  New candidate(s) since the last review: {unseen}; "
                          "opening the confirmation pass for them.")
                    prev_conf = previous_review.get("confirmation") or {}
                    previous_bads = sorted(previous_review.get("bads") or [])
                    if review_raw is None:
                        review_raw, review_info = _build_review_raw(raw, picks, settings, plan)
                    confirmation = _confirm_candidates(
                        raw, picks, review_raw, review_info, names, table, previous_bads,
                        candidates, prefix, settings, figure_paths, prompt_only=unseen,
                    )
                    # Keep the earlier confirmations/rejections that still hold.
                    marked = set(confirmation["bads"])
                    confirmation["confirmed"] = sorted(
                        (set(prev_conf.get("confirmed") or []) & marked) | set(confirmation["confirmed"])
                    )
                    confirmation["rejected"] = sorted(
                        (set(prev_conf.get("rejected") or []) - marked) | set(confirmation["rejected"])
                    )
                    review = {
                        "status": "reviewed",
                        "inspection": previous_review.get("inspection"),
                        "confirmation": confirmation,
                        "bads": sorted(marked | set(manual)),
                        "reviewed_at": confirmation["confirmed_at"],
                        "started_from": "previous_review",
                    }
                    unseen = []
                elif unseen:
                    print(f"  NOTE: {len(unseen)} new candidate(s) since the last review are NOT applied "
                          f"until a reviewer sees them (run without --no-gui): {unseen}")
                if review is not None and review.get("status") == "reviewed" and not (
                        review_on_other_input and not do_review and not unseen):
                    final_bads = sorted(set(review["bads"]) | set(manual))
                    review_status = "reviewed"
                elif review is not None and review_on_other_input:
                    # kept for the next GUI session, not applied: the data changed
                    final_bads = human_marks
                    review_status = "pending"
                    print("  PENDING REVIEW: the saved decision was made on another version of this FIF; "
                          "run without --no-gui to confirm it.")
                else:
                    # No human decision yet: only human-provided channels are bad.
                    final_bads = human_marks
                    review_status = "pending"
                    if candidates:
                        print(f"  PENDING REVIEW: {len(candidates)} candidate(s) are NOT applied until "
                              "a reviewer confirms them (run without --no-gui).")
                inspection_bads = (review or {}).get("inspection", {}).get("bads", []) if review else []
                confirmed = (review or {}).get("confirmation", {}).get("confirmed", []) if review else []
                rejected = (review or {}).get("confirmation", {}).get("rejected", []) if review else []
                table["inspection_bad"] = table["ch_name"].isin(inspection_bads)
                table["confirmed_bad"] = table["ch_name"].isin(confirmed)
                table["rejected_candidate"] = table["ch_name"].isin(rejected)
                table["final_bad"] = table["ch_name"].isin(final_bads)
                table["detected"] = table["candidate"]

                record = {
                    "stage": BAD_CHANNELS_STAGE,
                    "timestamp": _ts(),
                    "input": identity,
                    "subject": ent.get("subject", sub),
                    "entities": {key: value for key, value in ent.items() if value not in (None, "")},
                    "channels_evaluated": names,
                    "n_channels": len(names),
                    "estimated_rank": estimated_rank,
                    "duration_s": float(raw.times[-1]),
                    "segments": [{"tmin": tmin, "tmax": tmax} for tmin, tmax in plan],
                    "detection_settings": detection,
                    "decision_settings": settings["decision"],
                    "by_detector": by_detector,
                    "pre_existing_bads": pre_existing,
                    "manual": manual,
                    "ignored": ignored,
                    "unknown_manual": unknown_manual,
                    "candidates": candidates,
                    "unseen_candidates": unseen,
                    "review_status": review_status,
                    "review": review,
                    "final_bads": final_bads,
                    "detector_errors": errors,
                    "metrics_tsv": str(metrics_path),
                    "mne_version": mne.__version__,
                }
                table[ordered].to_csv(metrics_path, sep="\t", index=False, float_format="%.4f")
                if save_plots:
                    # Sensor map and traces always show the final (human) decision.
                    sensors_path = _save_sensor_map(raw, final_bads, figure_dir, prefix)
                    if sensors_path is not None:
                        figure_paths["sensors"] = sensors_path
                    if final_bads != sorted(set(candidates) | set(human_marks)) or not figure_paths.get("traces"):
                        if not segments:
                            plan_fig = _plan_segments(raw, settings)
                            segments = [_analyse_segment(raw, plan_fig[0][0], plan_fig[0][1], picks, settings)]
                        traces = _save_figures(raw, picks, table, segments, final_bads, figure_dir, prefix,
                                               settings, keys=("traces",))
                        figure_paths.update(traces)
                record["figures"] = {key: str(path) for key, path in figure_paths.items()}
                for key in ("psd", "metrics", "sensors", "traces"):
                    legacy = figure_dir / f"{prefix}{key}.png"  # names written before 2026-10-07
                    if key in figure_paths and legacy.is_file():
                        try:
                            legacy.unlink()
                        except OSError:
                            pass
                record_path.write_text(
                    json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
                )
                row.update({
                    "n_channels": len(names), "estimated_rank": estimated_rank,
                    "n_segments": len(plan),
                    **{f"n_{key}": len(by_detector[key]) for key in DETECTORS},
                    "pre_existing_bads": ";".join(pre_existing),
                    "inspection_bads": ";".join(inspection_bads),
                    "candidates": ";".join(candidates),
                    "unseen_candidates": ";".join(unseen),
                    "confirmed": ";".join(confirmed), "rejected": ";".join(rejected),
                    "review_status": review_status,
                    "final_bads": ";".join(final_bads), "n_final_bads": len(final_bads),
                })
                if errors:
                    row["error"] = "; ".join(errors)
                print(f"  final bad channels ({review_status}): {final_bads or 'none'}")
            except Exception as exc:
                row["status"] = "error"
                row["error"] = f"{type(exc).__name__}: {exc}"
                print(f"  ERROR: {row['error']}")
            finally:
                if raw is not None:
                    raw.close()
            row["mne_version"] = mne.__version__
            _write_summary(summary_csv, summary_rows, row)
            n_processed += 1
            _append_subject_log(sub_log, [
                f"[{row['timestamp']}] sub={row['subject']} ses={row['session']} "
                f"run={row['run']} split={row['split']} proc={row['proc']}",
                f"  IN   : {fif_path}",
                f"  JSON : {record_path}",
                f"  INSPECTION: {row.get('inspection_bads', '')}",
                f"  CANDIDATES: {row.get('candidates', '')}   confirmed: {row.get('confirmed', '')}   "
                f"rejected: {row.get('rejected', '')}   unseen: {row.get('unseen_candidates', '')}",
                f"  MANUAL    : {row.get('manual', '')}   IGNORED: {row.get('ignored', '')}",
                f"  REVIEW    : {row.get('review_status', '')}",
                f"  FINAL     : {row.get('final_bads', '')}",
                f"  STATUS: {row['status']}{'  ERR: ' + row['error'] if row['error'] else ''}",
                "",
            ])
            if not args.no_gui:
                # Interactive run: the report follows each reviewed recording.
                refresher.request()
        if args.no_gui and n_processed:
            # Headless run: one refresh per subject is enough.
            refresher.request()

    if not summary_csv.is_file():
        _write_summary(summary_csv, summary_rows)
    print(f"\nSummary table: {summary_csv} ({len(summary_rows)} rows, "
          f"{n_processed} recording(s) processed in this run)")

    refresher.finish()
    print("Done.")


if __name__ == "__main__":
    main()
