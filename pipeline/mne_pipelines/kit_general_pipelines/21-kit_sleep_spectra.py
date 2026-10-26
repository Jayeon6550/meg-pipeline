# 21-kit_sleep_spectra.py
# Stage 21: spectral analysis of long recordings (sleep, rest): the power
# spectrum of the whole recording and the band powers (delta, theta, alpha, ...)
# over time, per recording and over the whole session.
#
# Per recording of ``spectra.tasks`` (the stage-7 filtered FIF, or the stage-2
# FIF with ``spectra.input: raw``; the 207 KIT gradiometers, bad channels
# dropped):
#   1. Whole-recording spectrum: Welch PSD (``raw.compute_psd``) per sensor,
#      ``fmin``..``fmax`` (``fmin`` is raised to the high-pass of the input
#      when the data were filtered above it, so the filter roll-off is not
#      counted as power); the band power of every band per sensor (absolute,
#      and relative to the total power in fmin..fmax); the mean spectrum over
#      sensors and its alpha peak. Band powers integrate the closed interval
#      [lo, hi] with the trapezoid rule, so adjacent bands share their edge
#      bin (half weight each) and tile the total exactly. The relative band
#      power of a recording is the band power of the sensor-mean spectrum over
#      the total power of that spectrum (the same definition as the time
#      course); the per-sensor relative powers (topomaps) are per sensor.
#      The alpha peak is a local maximum of the spectrum strictly inside the
#      alpha band after removing the 1/f trend (a straight line in log-log);
#      without one it is NaN (most of sleep has no alpha peak).
#   2. Over time: the recording is cut into windows of ``window_s`` every
#      ``step_s`` (its own events + ``mne.Epochs``, so step_s may exceed
#      window_s), one Welch PSD per window and sensor; per window the absolute
#      and relative power of every band of the sensor-mean spectrum, the alpha
#      peak, and the alpha/delta ratio (rises when the subject is awake and
#      relaxed, falls in deep sleep).
#   3. Over the session: the windows of all the selected recordings of a
#      session placed on one clock (``scans.tsv`` acq_time, otherwise the FIF's
#      meas_date), so the bands can be read across the runs of a sleep block.
#
# Outputs, under derivatives/21-kit_sleep_spectra/sub-<label>/[ses-<label>/]:
#   <recording>_desc-psd.tsv                  mean spectrum over sensors (freq, power) + per band columns
#   <recording>_desc-psd_sensors.npz          the per-sensor PSD (freqs, ch_names, psd)
#   <recording>_desc-bandpower_sensors.tsv    per sensor: absolute and relative power of every band
#   <recording>_desc-bandpower_timecourse.tsv per window: time, bands (abs, rel), peak alpha, alpha/delta
#   <recording>_desc-spectra.json             provenance and the numbers of the summary
#   <recording>_desc-spectrogram.npz          time_s, freqs, power (window x frequency), behind the spectrogram figure
#   figures/<recording>_desc-spectrum.png     mean spectrum (log), band shading
#   figures/<recording>_desc-bandtopo.png     relative band power per sensor, one topomap per band
#   figures/<recording>_desc-spectrogram.png  time x frequency of the mean PSD (log power)
#   figures/<recording>_desc-bandtime.png     band powers and alpha/delta ratio over time
#   sub-<label>[_ses-<label>]_task-<task>_desc-session_bandtime.png / .tsv   the session clock
#   spectra_summary.csv                       one row per recording
#
# Units: the KIT gradiometers are typed ``mag`` (tesla), so the PSD is in
# T^2/Hz; the tables and figures use fT^2/Hz (x 1e30).

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Mapping

import numpy as np

import mne

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    load_config,
    natural_key,
    now_iso,
    recording_key,
    recording_stem,
    resolve_bids_root,
    save_figure,
    select_subjects,
    snapshot_config,
    stage_root,
    strip_sub,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    file_identity,
    load_summary_rows,
    merge_summary_rows,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
    same_identity,
    scans_tsv_path,
)

STAGE_SPECTRA = "21-kit_sleep_spectra"
# Bumped when the analysis changes so existing records are recomputed:
# 2: band powers over the closed band interval and from the sensor-mean
#    spectrum; alpha peak as a prominent local maximum of the detrended
#    spectrum; fmin raised to the high-pass; spectrogram saved as npz.
SPECTRA_VERSION = 2
STAGE_FILTERS = "7-kit_apply_filters"
FT2 = 1e30  # T^2/Hz -> fT^2/Hz
DEFAULT_BANDS = {"delta": [1.0, 4.0], "theta": [4.0, 8.0], "alpha": [8.0, 12.0], "sigma": [12.0, 16.0], "beta": [16.0, 30.0]}
SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "acq", "run", "split", "proc", "input", "input_fif", "n_channels",
    "duration_s", "n_windows", "window_s", "step_s", "peak_alpha_hz", "bands", "status", "warning", "message",
    "psd_tsv", "timecourse_tsv", "mne_version",
]


# -------------------------------
# Settings
# -------------------------------
def spectra_settings(cfg) -> dict:
    block = cfg.get("spectra") or {}
    bands_cfg = block.get("bands") or DEFAULT_BANDS
    bands = {}
    for name, lims in bands_cfg.items():
        lo, hi = float(lims[0]), float(lims[1])
        if hi <= lo:
            raise ValueError(f"spectra.bands.{name} must be [low, high] with high > low")
        bands[str(name)] = [lo, hi]
    settings = {
        "enabled": truthy(block.get("enabled", True), True),
        "tasks": [str(t) for t in (block.get("tasks") or [])],
        "input": str(block.get("input") or "filtered").lower(),
        "bands": bands,
        "fmin": float(block.get("fmin", 0.5)),
        "fmax": float(block.get("fmax", 40.0)),
        "window_s": float(block.get("window_s", 30.0)),
        "step_s": float(block.get("step_s", 15.0)),
        "welch_segment_s": float(block.get("welch_segment_s", 4.0)),
        "alpha_band": [float(v) for v in (block.get("alpha_band") or bands.get("alpha") or [8.0, 12.0])],
        "ratio": [str(v) for v in (block.get("ratio") or ["alpha", "delta"])],
        "save_plots": truthy(block.get("save_plots", True), True),
        "n_jobs": int(block.get("n_jobs", 1)),
    }
    if settings["input"] not in ("filtered", "raw"):
        raise ValueError("spectra.input must be filtered or raw")
    if settings["step_s"] <= 0 or settings["window_s"] <= 0:
        raise ValueError("spectra.window_s and spectra.step_s must be positive")
    return settings


# -------------------------------
# Inputs
# -------------------------------
def _recordings(bids_root: Path, cfg: Mapping, settings: dict) -> list[dict]:
    """FIFs to analyse: stage-7 outputs (valid rows) or the stage-2 FIFs, filtered by tasks and bids_selection."""
    selection = BidsSelection.from_config(cfg)
    out = []
    if settings["input"] == "filtered":
        rows = load_summary_rows(stage_root(bids_root, STAGE_FILTERS, create=False) / "filter_summary.csv")
        for row in rows:
            if row.get("status") not in ("success", "skipped"):
                continue
            path = Path(row.get("out_fif") or "")
            if not str(path) or str(path) == "." or not path.is_file():
                continue
            out.append(path)
    else:
        root = resolve_kit2fiff_derivative_root(bids_root, cfg)
        rows = load_summary_rows(Path(root) / "kit2fiff_summary.csv")
        for row in rows:
            if row.get("status") not in ("success", "skipped"):
                continue
            path = Path(row.get("fif_out") or "")
            if path.is_file():
                out.append(path)
    recordings = []
    for path in sorted(set(out), key=lambda p: natural_key(p.name)):
        if path.stem.rsplit("-", 1)[-1].isdigit():
            continue  # split parts load through the base file
        ent = parse_bids_entities_from_name(path)
        if settings["tasks"] and str(ent.get("task") or "") not in settings["tasks"]:
            continue
        if not selection.matches(ent):
            continue
        recordings.append({"fif": path, "entities": ent, "key": recording_key(ent), "stem": recording_stem(ent),
                           "subject": strip_sub(ent.get("subject", ""))})
    return recordings


def _utc_naive(value: datetime) -> datetime:
    """A datetime on the UTC clock without tzinfo (naive values are taken as UTC, as mne-bids writes them)."""
    from datetime import timezone
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def _acq_time(bids_root: Path, ent: dict, raw: mne.io.BaseRaw):
    """Start of the recording, UTC: scans.tsv acq_time of this recording (matched on its
    BIDS entities), otherwise the FIF meas_date. Only differences between runs are used."""
    subject, session = ent.get("subject"), ent.get("session")

    def _key(entities):
        return recording_key(entities) + (str(entities.get("acquisition") or entities.get("acq") or ""),)

    key = _key(ent)
    try:
        path = scans_tsv_path(bids_root, subject, session)
        if path.is_file():
            import csv
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle, delimiter="\t"):
                    name = Path(str(row.get("filename") or "")).name
                    if not name or _key(parse_bids_entities_from_name(name)) != key:
                        continue
                    value = str(row.get("acq_time") or "").strip()
                    if value and value != "n/a":
                        return _utc_naive(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except Exception as exc:  # noqa: BLE001
        print(f"  scans.tsv could not be used for the session clock ({type(exc).__name__}: {exc}); "
              "falling back to the FIF's meas_date")
    meas = raw.info.get("meas_date")
    if meas is None:
        return None
    return _utc_naive(meas)


# -------------------------------
# Spectra
# -------------------------------
def _band_power(freqs: np.ndarray, psd: np.ndarray, band) -> np.ndarray:
    """Integrated power over the closed band [lo, hi] (trapezoid over frequency); psd (..., n_freq).

    The closed interval keeps the band's top bin: with the half-open set the
    trapezoid rule integrated [lo, hi - df] and every band lost one bin width
    (6-8 % of a 4 Hz band at 0.25 Hz resolution). Adjacent bands share their
    edge bin with half weight each, so the bands tile the total exactly.
    """
    sel = (freqs >= band[0] - 1e-9) & (freqs <= band[1] + 1e-9)
    if sel.sum() < 2:
        return np.full(psd.shape[:-1], np.nan)
    integrate = getattr(np, "trapezoid", None) or np.trapz
    return integrate(psd[..., sel], freqs[sel], axis=-1)


# A local maximum counts as the alpha peak when it rises at least this much (log10
# power, 0.1 = 26 %) above the 1/f trend between it and the band edges.
ALPHA_PEAK_MIN_PROMINENCE = 0.1


def _peak_frequency(freqs: np.ndarray, spectrum: np.ndarray, band) -> float:
    """Frequency of the alpha peak: the largest local maximum of the spectrum strictly
    inside the band after removing the 1/f trend (a line fitted to log power vs log
    frequency over the whole spectrum). NaN when the band holds no local maximum (the
    argmax of a 1/f spectrum is the band edge, which is not a peak)."""
    sel = np.flatnonzero((freqs >= band[0]) & (freqs <= band[1]))
    if sel.size < 3:
        return float("nan")
    with np.errstate(divide="ignore", invalid="ignore"):
        log_power = np.log10(np.where(spectrum > 0, spectrum, np.nan))
        log_freq = np.log10(np.where(freqs > 0, freqs, np.nan))
    valid = np.isfinite(log_power) & np.isfinite(log_freq)
    if valid.sum() >= 3:
        slope, intercept = np.polyfit(log_freq[valid], log_power[valid], 1)
        residual = log_power - (intercept + slope * log_freq)
    else:
        residual = log_power
    # a 3-bin moving average takes single-bin noise out of the maxima search
    filled = np.where(np.isfinite(residual), residual, 0.0)
    residual = np.convolve(filled, np.ones(3) / 3.0, mode="same")
    inner = sel[1:-1]
    lo, hi = sel[0], sel[-1]

    def prominence(i):
        # height above the lower of the two valleys between the peak and the band edges
        left = np.nanmin(residual[lo:i + 1])
        right = np.nanmin(residual[i:hi + 1])
        return residual[i] - max(left, right)

    candidates = [i for i in inner
                  if np.isfinite(residual[i]) and residual[i] > residual[i - 1] and residual[i] >= residual[i + 1]
                  and prominence(i) >= ALPHA_PEAK_MIN_PROMINENCE]
    if not candidates:
        return float("nan")
    return float(freqs[max(candidates, key=lambda i: residual[i])])


def _record_settings(settings: dict) -> dict:
    """The settings a recording's result depends on (not the task list, plots or jobs)."""
    return {**{k: v for k, v in settings.items() if k not in ("save_plots", "n_jobs", "tasks")},
            "version": SPECTRA_VERSION}


def _analyse(raw: mne.io.BaseRaw, settings: dict) -> dict:
    sfreq = float(raw.info["sfreq"])
    n_fft = int(round(settings["welch_segment_s"] * sfreq))
    picks = mne.pick_types(raw.info, meg=True, ref_meg=False, exclude="bads")
    names = [raw.ch_names[i] for i in picks]
    fmin, fmax = settings["fmin"], min(settings["fmax"], sfreq / 2.0 - 1.0)
    highpass = float(raw.info.get("highpass") or 0.0)
    fmin_note = ""
    if highpass > fmin:
        # the data carry no power below their high-pass (the stage-7 band-pass or
        # the acquisition filter); its roll-off would otherwise count as "total"
        fmin_note = f"fmin raised from {fmin:g} to the input's high-pass {highpass:g} Hz"
        fmin = highpass
    bands = settings["bands"]

    # 1. whole recording
    spectrum = raw.compute_psd(method="welch", fmin=fmin, fmax=fmax, picks=picks, n_fft=n_fft,
                               n_overlap=n_fft // 2, n_jobs=settings["n_jobs"], verbose=False)
    psd, freqs = spectrum.get_data(return_freqs=True)  # (n_ch, n_freq) in T^2/Hz
    psd = psd * FT2
    total = _band_power(freqs, psd, [fmin, fmax])
    per_sensor = {}
    for name, band in bands.items():
        absolute = _band_power(freqs, psd, band)
        per_sensor[name] = {"abs": absolute, "rel": absolute / np.where(total > 0, total, np.nan)}
    mean_spectrum = psd.mean(axis=0)
    mean_total = float(_band_power(freqs, mean_spectrum, [fmin, fmax]))
    whole = {
        "freqs": freqs, "psd_sensors": psd, "ch_names": names, "mean_spectrum": mean_spectrum,
        "band_abs_mean": {b: float(_band_power(freqs, mean_spectrum, band)) for b, band in bands.items()},
        # relative power of the recording: band power of the sensor-mean spectrum
        # over its total (the time course uses the same definition per window)
        "band_rel_mean": {b: float(_band_power(freqs, mean_spectrum, band) / mean_total) if mean_total > 0 else float("nan")
                          for b, band in bands.items()},
        "per_sensor": per_sensor,
        "peak_alpha_hz": _peak_frequency(freqs, mean_spectrum, settings["alpha_band"]),
        "fmin_used": float(fmin), "fmax_used": float(fmax), "fmin_note": fmin_note,
    }

    # 2. over time: a window of window_s starting every step_s (step_s may be
    # larger than window_s: gaps between windows); windows overlapping a BAD
    # annotation are dropped
    n_win_samples = int(round(settings["window_s"] * sfreq))
    step_samples = max(1, int(round(settings["step_s"] * sfreq)))
    starts = np.arange(raw.first_samp, raw.last_samp + 2 - n_win_samples, step_samples, dtype=int)
    events = np.column_stack([starts, np.zeros_like(starts), np.ones_like(starts)]).astype(int)
    if len(events) == 0:
        # shorter than one window: the whole-recording spectrum is still valid
        empty = np.array([])
        course = {"time_s": empty, "abs": {b: empty for b in bands}, "rel": {b: empty for b in bands},
                  "peak_alpha_hz": empty, "ratio": empty, "spectrogram": np.zeros((0, len(freqs))), "freqs": freqs}
        return {"whole": whole, "course": course, "n_channels": len(names), "duration_s": float(raw.times[-1]),
                "sfreq": sfreq, "n_windows": 0,
                "warning": f"shorter than spectra.window_s ({settings['window_s']:g} s): no time course"}
    epochs = mne.Epochs(raw, events, tmin=0.0, tmax=(n_win_samples - 1) / sfreq, baseline=None, preload=False,
                        reject_by_annotation=True, proj=False, verbose=False)
    win_spec = epochs.compute_psd(method="welch", fmin=fmin, fmax=fmax, picks=picks, n_fft=min(n_fft, len(epochs.times)),
                                  n_overlap=min(n_fft, len(epochs.times)) // 2, n_jobs=settings["n_jobs"], verbose=False)
    wpsd, wfreqs = win_spec.get_data(return_freqs=True)  # (n_win, n_ch, n_freq)
    wpsd = wpsd * FT2
    wmean = wpsd.mean(axis=1)  # (n_win, n_freq): mean over sensors
    wtotal = _band_power(wfreqs, wmean, [fmin, fmax])
    centers = epochs.events[:, 0] / sfreq - raw.first_samp / sfreq + settings["window_s"] / 2.0
    course = {"time_s": centers, "abs": {}, "rel": {}}
    for name, band in bands.items():
        absolute = _band_power(wfreqs, wmean, band)
        course["abs"][name] = absolute
        course["rel"][name] = absolute / np.where(wtotal > 0, wtotal, np.nan)
    course["peak_alpha_hz"] = np.array([_peak_frequency(wfreqs, wmean[k], settings["alpha_band"]) for k in range(len(centers))])
    a, b = settings["ratio"]
    if a in bands and b in bands:
        course["ratio"] = course["abs"][a] / np.where(course["abs"][b] > 0, course["abs"][b], np.nan)
    else:
        course["ratio"] = np.full(len(centers), np.nan)
    course["spectrogram"] = wmean  # (n_win, n_freq)
    course["freqs"] = wfreqs
    return {"whole": whole, "course": course, "n_channels": len(names), "duration_s": float(raw.times[-1]),
            "sfreq": sfreq, "n_windows": int(len(centers))}


# -------------------------------
# Figures
# -------------------------------
def _plot_spectrum(res: dict, bands: dict, out_path: Path, title: str):
    plt = use_agg()
    w = res["whole"]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    lo = np.percentile(w["psd_sensors"], 10, axis=0)
    hi = np.percentile(w["psd_sensors"], 90, axis=0)
    ax.fill_between(w["freqs"], lo, hi, color="#9ecae1", alpha=0.5, label="10th to 90th percentile over sensors")
    ax.plot(w["freqs"], w["mean_spectrum"], color="#08519c", lw=1.6, label="mean over sensors")
    colours = plt.cm.tab10(np.linspace(0, 1, 10))
    for k, (name, band) in enumerate(bands.items()):
        ax.axvspan(band[0], band[1], color=colours[k % 10], alpha=0.08)
        ax.text((band[0] + band[1]) / 2, 0.97, name, ha="center", va="top", fontsize=8, color=colours[k % 10],
                transform=ax.get_xaxis_transform())
    if np.isfinite(w["peak_alpha_hz"]):
        ax.axvline(w["peak_alpha_hz"], color="#e6550d", lw=0.9, ls="--", label=f"alpha peak {w['peak_alpha_hz']:.1f} Hz")
    ax.set_yscale("log")
    ax.set_xlabel("frequency (Hz)")
    ax.set_ylabel("power (fT$^2$/Hz)")
    ax.set_title(title, fontsize=10)
    ax.legend(fontsize=8, frameon=False)
    ax.grid(True, lw=0.3, alpha=0.5)
    fig.tight_layout()
    save_figure(fig, out_path)


def _plot_band_topomaps(res: dict, info, bands: dict, out_path: Path, title: str):
    plt = use_agg()
    w = res["whole"]
    picks = mne.pick_channels(info["ch_names"], w["ch_names"], ordered=True)
    info_sel = mne.pick_info(info, picks)
    fig, axes = plt.subplots(1, len(bands), figsize=(3.0 * len(bands), 3.3))
    for ax, name in zip(np.atleast_1d(axes), bands):
        values = np.nan_to_num(w["per_sensor"][name]["rel"]) * 100.0
        im, _ = mne.viz.plot_topomap(values, info_sel, axes=ax, show=False, cmap="viridis", contours=4,
                                     extrapolate="local", sensors=False)
        ax.set_title(f"{name} ({bands[name][0]:g}-{bands[name][1]:g} Hz)\n{values.mean():.0f} % of power", fontsize=9)
    fig.colorbar(im, ax=list(np.atleast_1d(axes)), shrink=0.7, label="relative power (%)")
    fig.suptitle(title, fontsize=10)
    save_figure(fig, out_path)


def _plot_spectrogram(res: dict, out_path: Path, title: str):
    plt = use_agg()
    c = res["course"]
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    data = np.log10(np.maximum(c["spectrogram"], 1e-12)).T  # (n_freq, n_win)
    t = c["time_s"] / 60.0
    mesh = ax.pcolormesh(t, c["freqs"], data, shading="nearest", cmap="magma")
    fig.colorbar(mesh, ax=ax, label="log10 power (fT$^2$/Hz)")
    ax.set_xlabel("minutes from the start of the recording")
    ax.set_ylabel("frequency (Hz)")
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    save_figure(fig, out_path)


def _plot_band_time(times_min: np.ndarray, rel: dict, ratio: np.ndarray, ratio_name: str, out_path: Path, title: str,
                    boundaries: list | None = None, labels: list | None = None):
    plt = use_agg()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.4), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for name, values in rel.items():
        ax1.plot(times_min, np.asarray(values) * 100.0, lw=1.3, label=name)
    ax1.set_ylabel("relative band power (%)")
    ax1.legend(fontsize=8, frameon=False, ncol=len(rel))
    ax1.grid(True, lw=0.3, alpha=0.5)
    ax2.plot(times_min, ratio, color="#e6550d", lw=1.3)
    ax2.set_ylabel(ratio_name)
    ax2.set_xlabel("minutes")
    ax2.grid(True, lw=0.3, alpha=0.5)
    for ax in (ax1, ax2):
        for k, x in enumerate(boundaries or []):
            ax.axvline(x, color="0.4", lw=0.8, ls=":")
            if labels and ax is ax1:
                ax.text(x, ax.get_ylim()[1] * 0.98, labels[k], fontsize=7, va="top", ha="left", color="0.3")
    ax1.set_title(title, fontsize=10)
    fig.tight_layout()
    save_figure(fig, out_path)


# -------------------------------
# Tables
# -------------------------------
def _write_tables(res: dict, bands: dict, base: Path) -> dict:
    w, c = res["whole"], res["course"]
    psd_tsv = base.with_name(base.name + "_desc-psd.tsv")
    with psd_tsv.open("w", encoding="utf-8") as handle:
        handle.write("freq_hz\tmean_power_ft2_per_hz\n")
        for f, p in zip(w["freqs"], w["mean_spectrum"]):
            handle.write(f"{f:.4f}\t{p:.6g}\n")
    np.savez_compressed(base.with_name(base.name + "_desc-psd_sensors.npz"), freqs=w["freqs"], psd=w["psd_sensors"],
                        ch_names=np.array(w["ch_names"]))
    sensors_tsv = base.with_name(base.name + "_desc-bandpower_sensors.tsv")
    with sensors_tsv.open("w", encoding="utf-8") as handle:
        handle.write("channel\t" + "\t".join(f"{b}_abs_ft2\t{b}_rel" for b in bands) + "\n")
        for k, name in enumerate(w["ch_names"]):
            handle.write(name + "\t" + "\t".join(f"{w['per_sensor'][b]['abs'][k]:.6g}\t{w['per_sensor'][b]['rel'][k]:.4f}"
                                                 for b in bands) + "\n")
    course_tsv = base.with_name(base.name + "_desc-bandpower_timecourse.tsv")
    with course_tsv.open("w", encoding="utf-8") as handle:
        handle.write("time_s\t" + "\t".join(f"{b}_abs_ft2\t{b}_rel" for b in bands) + "\tpeak_alpha_hz\tratio\n")
        for k, t in enumerate(c["time_s"]):
            handle.write(f"{t:.2f}\t" + "\t".join(f"{c['abs'][b][k]:.6g}\t{c['rel'][b][k]:.4f}" for b in bands)
                         + f"\t{c['peak_alpha_hz'][k]:.2f}\t{c['ratio'][k]:.4f}\n")
    # The spectrogram behind the figure (mean over sensors, one spectrum per window), so it
    # can be re-plotted: results.Recording.spectrogram().
    np.savez_compressed(base.with_name(base.name + "_desc-spectrogram.npz"), time_s=np.asarray(c["time_s"], dtype=float),
                        freqs=np.asarray(c["freqs"], dtype=float), power=np.asarray(c["spectrogram"], dtype=np.float32),
                        unit=np.array("fT^2/Hz"))
    return {"psd_tsv": str(psd_tsv), "sensors_tsv": str(sensors_tsv), "timecourse_tsv": str(course_tsv)}


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 21: spectra and band powers over time of long recordings.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--overwrite", action="store_true", help="Recompute recordings whose tables exist.")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = spectra_settings(cfg)
    if not settings["enabled"]:
        print("spectra.enabled is false; nothing to do.")
        return
    bids_root = resolve_bids_root(cfg, config_path)
    out_root = stage_root(bids_root, STAGE_SPECTRA)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    bands = settings["bands"]
    recordings = _recordings(bids_root, cfg, settings)
    subjects = select_subjects(cfg, sorted({r["subject"] for r in recordings}, key=natural_key))
    recordings = [r for r in recordings if r["subject"] in subjects]
    print(f"Input: {settings['input']} FIFs; {len(recordings)} recording(s) of tasks {settings['tasks'] or 'all'}; "
          f"bands {bands}; windows {settings['window_s']:g} s every {settings['step_s']:g} s")

    rows = []
    sessions: dict[tuple, list] = {}
    for rec in recordings:
        ent = rec["entities"]
        row = {"timestamp": now_iso(), "subject": rec["subject"], "session": ent.get("session", ""),
               "task": ent.get("task", ""), "acq": ent.get("acquisition") or ent.get("acq") or "",
               "run": ent.get("run", ""), "split": ent.get("split", ""),
               "proc": ent.get("proc", ""), "input": settings["input"], "input_fif": str(rec["fif"]),
               "window_s": settings["window_s"], "step_s": settings["step_s"], "mne_version": mne.__version__,
               "status": "failed", "warning": "", "message": ""}
        sub_dir = out_root / f"sub-{rec['subject']}" / (f"ses-{ent['session']}" if ent.get("session") else "")
        fig_dir = sub_dir / "figures"
        base = sub_dir / rec["stem"]
        record_path = base.with_name(base.name + "_desc-spectra.json")
        print(f"\n{rec['stem']}")
        try:
            sub_dir.mkdir(parents=True, exist_ok=True)
            # the data are loaded only when the recording is analysed (an hour of
            # sleep at 1 kHz is several GB); the header gives the start time
            raw = mne.io.read_raw_fif(str(rec["fif"]), preload=False, verbose=False)
            start = _acq_time(bids_root, ent, raw)
            identity = file_identity(rec["fif"])
            if record_path.is_file() and not args.overwrite:
                saved = json.loads(record_path.read_text(encoding="utf-8"))
                same = (saved.get("settings") == _record_settings(settings)
                        and same_identity(saved.get("input_identity"), identity))
                if same and Path(saved.get("tables", {}).get("timecourse_tsv", "")).is_file():
                    print("  existing output with the same settings; skipped (use --overwrite)")
                    row.update({k: saved.get(k, "") for k in ("n_channels", "duration_s", "n_windows", "peak_alpha_hz")},
                               bands=";".join(f"{b}={(v.get('rel_mean') or 0) * 100:.1f}%"
                                              for b, v in (saved.get("bands") or {}).items()),
                               status="skipped_existing_output", psd_tsv=saved["tables"]["psd_tsv"],
                               timecourse_tsv=saved["tables"]["timecourse_tsv"])
                    rows.append(row)
                    course = saved.get("course_for_session")
                    if course and start is not None:
                        sessions.setdefault((rec["subject"], ent.get("session", ""), ent.get("task", "")), []).append(
                            {"stem": rec["stem"], "start": start, "time_s": np.array(course["time_s"]),
                             "rel": {b: np.array(v) for b, v in course["rel"].items()}, "ratio": np.array(course["ratio"])})
                    continue
            raw.load_data(verbose=False)
            res = _analyse(raw, settings)
            tables = _write_tables(res, bands, base)
            figures = {}
            if res.get("warning"):
                row["warning"] = res["warning"]
                print("  " + res["warning"])
            if res["whole"].get("fmin_note"):
                print("  " + res["whole"]["fmin_note"])
            if save_plots:
                fig_dir.mkdir(parents=True, exist_ok=True)
                for key, fn, args_ in (
                    ("spectrum", _plot_spectrum, (res, bands, fig_dir / f"{rec['stem']}_desc-spectrum.png",
                                                  f"{rec['stem']}: power spectrum of the whole recording")),
                    ("bandtopo", _plot_band_topomaps, (res, raw.info, bands, fig_dir / f"{rec['stem']}_desc-bandtopo.png",
                                                       f"{rec['stem']}: relative band power per sensor")),
                    ("spectrogram", _plot_spectrogram, (res, fig_dir / f"{rec['stem']}_desc-spectrogram.png",
                                                        f"{rec['stem']}: mean spectrum over time")),
                    ("bandtime", _plot_band_time, (res["course"]["time_s"] / 60.0, res["course"]["rel"],
                                                   res["course"]["ratio"], "/".join(settings["ratio"]) + " ratio",
                                                   fig_dir / f"{rec['stem']}_desc-bandtime.png",
                                                   f"{rec['stem']}: band power over time ({settings['window_s']:g} s windows)")),
                ):
                    if key in ("spectrogram", "bandtime") and not res["n_windows"]:
                        continue
                    try:
                        fn(*args_)
                        figures[key] = str(args_[-2])  # the output path precedes the title in every call above
                    except Exception as exc:  # noqa: BLE001
                        print(f"  {key} figure skipped: {type(exc).__name__}: {exc}")
            w, c = res["whole"], res["course"]
            summary_bands = {b: {"abs_ft2_mean": w["band_abs_mean"][b], "rel_mean": w["band_rel_mean"][b],
                                 "rel_over_time_mean": float(np.nanmean(c["rel"][b])),
                                 "rel_over_time_sd": float(np.nanstd(c["rel"][b]))} for b in bands}
            record = {
                "stage": STAGE_SPECTRA, "timestamp": now_iso(), "subject": rec["subject"], "entities": ent,
                "input": settings["input"], "input_fif": str(rec["fif"]), "input_identity": identity,
                "start_utc": start.isoformat() if start else "",
                "n_channels": res["n_channels"], "duration_s": round(res["duration_s"], 1), "sfreq": res["sfreq"],
                "n_windows": res["n_windows"], "peak_alpha_hz": round(w["peak_alpha_hz"], 2),
                "fmin_used": w["fmin_used"], "fmax_used": w["fmax_used"], "fmin_note": w["fmin_note"],
                "bands": summary_bands,
                "settings": _record_settings(settings),
                "tables": tables, "figures": figures,
                "course_for_session": {"time_s": [float(v) for v in c["time_s"]],
                                       "rel": {b: [None if not np.isfinite(v) else float(v) for v in c["rel"][b]] for b in bands},
                                       "ratio": [None if not np.isfinite(v) else float(v) for v in c["ratio"]]},
                "mne_version": mne.__version__,
            }
            write_json(record_path, record)
            row.update(status="created", n_channels=res["n_channels"], duration_s=round(res["duration_s"], 1),
                       n_windows=res["n_windows"], peak_alpha_hz=round(w["peak_alpha_hz"], 2),
                       bands=";".join(f"{b}={w['band_rel_mean'][b] * 100:.1f}%" for b in bands),
                       psd_tsv=tables["psd_tsv"], timecourse_tsv=tables["timecourse_tsv"])
            print(f"  {res['n_channels']} channels, {res['duration_s']:.0f} s, {res['n_windows']} windows; "
                  f"relative power: {row['bands']}; alpha peak {w['peak_alpha_hz']:.1f} Hz")
            if start is not None:
                sessions.setdefault((rec["subject"], ent.get("session", ""), ent.get("task", "")), []).append(
                    {"stem": rec["stem"], "start": start, "time_s": c["time_s"], "rel": c["rel"], "ratio": c["ratio"]})
            else:
                row["warning"] = "; ".join(w for w in (row.get("warning", ""), "no_acq_time") if w)
        except Exception as exc:  # noqa: BLE001
            row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
            print(f"  FAILED {row['message']}")
        rows.append(row)

    # ---- Session clock: every run of a task placed on one axis
    for (subject, session, task), items in sessions.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda it: it["start"])
        origin = items[0]["start"]
        times, rel, ratio, boundaries, labels = [], {b: [] for b in bands}, [], [], []
        for it in items:
            offset = (it["start"] - origin).total_seconds() / 60.0
            boundaries.append(offset)
            labels.append(it["stem"].split("_task-")[-1])
            times.extend((np.asarray(it["time_s"]) / 60.0 + offset).tolist())
            for b in bands:
                rel[b].extend([np.nan if v is None else v for v in np.asarray(it["rel"][b], dtype=float)])
            ratio.extend([np.nan if v is None else v for v in np.asarray(it["ratio"], dtype=float)])
        stem = f"sub-{subject}" + (f"_ses-{session}" if session else "") + f"_task-{task}_desc-session"
        sub_dir = out_root / f"sub-{subject}" / (f"ses-{session}" if session else "")
        tsv = sub_dir / f"{stem}_bandtime.tsv"
        with tsv.open("w", encoding="utf-8") as handle:
            handle.write("minutes_from_first_run\t" + "\t".join(f"{b}_rel" for b in bands) + "\tratio\n")
            for k, t in enumerate(times):
                handle.write(f"{t:.3f}\t" + "\t".join(f"{rel[b][k]:.4f}" for b in bands) + f"\t{ratio[k]:.4f}\n")
        if save_plots:
            try:
                _plot_band_time(np.array(times), {b: np.array(v) for b, v in rel.items()}, np.array(ratio),
                                "/".join(settings["ratio"]) + " ratio", sub_dir / "figures" / f"{stem}_bandtime.png",
                                f"sub-{subject} {task}: band power over the session ({len(items)} runs)",
                                boundaries=boundaries, labels=labels)
            except Exception as exc:  # noqa: BLE001
                print(f"  session figure skipped: {type(exc).__name__}: {exc}")
        print(f"\nSession clock for sub-{subject} {task}: {len(items)} runs, {times[-1]:.0f} min -> {tsv}")

    summary = out_root / "spectra_summary.csv"
    merged = merge_summary_rows(summary, rows, ("subject", "session", "task", "acq", "run", "split", "proc"),
                                SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
