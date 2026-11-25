# 11-kit_time_frequency.py
# Stage 11: time-frequency decomposition of the stage-10 epochs: event-related
# spectral power (induced + evoked, "total" power) and inter-trial coherence
# per recording and condition, at the sensor level.
#
# What the evoked response (stage 10) does not show: oscillatory activity that
# is not phase-locked to the stimulus (alpha suppression over visual cortex,
# beta rebound after a movement, gamma bursts) averages out in the time
# domain. Power is averaged over trials in the time-frequency plane instead,
# so it survives.
#
# Per recording and condition (``mne.Epochs.compute_tfr(method="morlet")``):
#   1. Morlet wavelets at ``freqs`` (``fmin``..``fmax``, ``n_freqs`` centre
#      frequencies, log- or linearly spaced) with ``n_cycles`` cycles each
#      (a number, or ``freqs / 2`` style scaling through ``cycles_per_hz``:
#      n_cycles = cycles_per_hz * freq). Longer wavelets give a sharper
#      frequency resolution and a blunter time resolution.
#   2. The power of every trial, averaged over trials (``average=True``;
#      ``decim`` keeps the files small) and, with ``itc: true``, the
#      inter-trial coherence (ITC: 0 = random phase across trials, 1 = the
#      same phase in every trial; high where the response is evoked).
#   3. Baseline correction of the power for the figures and the band time
#      courses (``baseline.mode``: logratio (log10 of power / baseline,
#      0 = no change), percent, ratio, zscore, mean) over ``baseline.window``
#      (null = the epoch's own baseline window of stage 10). The saved power
#      file is NOT baseline-corrected (so any baseline can be applied later).
#   4. Edge effects: a wavelet of n_cycles at frequency f spans about
#      5 * n_cycles / (2 pi f) s on each side; the lowest frequencies whose
#      wavelet does not fit into the epoch are dropped with a note.
#   5. Band time courses: the baseline-corrected power averaged over sensors
#      and over the frequencies of every ``bands`` entry, with its peak.
#
# Outputs, under derivatives/11-kit_time_frequency/sub-<label>/:
#   <recording>_cond-<name>_desc-power_tfr.npz     the power (sensors x freqs x times), not baseline-corrected,
#                                                  with freqs, times, ch_names, nave (+ _desc-power_tfr.h5, MNE's own
#                                                  AverageTFR file, when h5io is installed) and _desc-tfr-info.fif
#   <recording>_cond-<name>_desc-itc_tfr.npz       the inter-trial coherence (+ .h5 likewise)
#   <recording>_cond-<name>_desc-bandpower.tsv     time x bands (baseline-corrected, mean over sensors)
#   <recording>_desc-timefrequency.json            provenance and the peaks
#   figures/<recording>_cond-<name>_desc-tfr.png      power (mean over sensors), baseline-corrected
#   figures/<recording>_cond-<name>_desc-itc.png      inter-trial coherence (mean over sensors)
#   figures/<recording>_cond-<name>_desc-tfrtopo.png  one topomap per band at the band's peak
#   figures/<recording>_cond-<name>_desc-tfrbands.png band time courses
#   time_frequency_summary.csv                     one row per recording and condition
#
# Usage:
#   python 11-kit_time_frequency.py -c pipeline_config_files/<project>_config.yml [--overwrite] [--no-plots]

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Mapping

import numpy as np

import mne

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    ConditionCatalog,
    load_config,
    natural_key,
    now_iso,
    read_json,
    resolve_bids_root,
    save_figure,
    select_available_subjects,
    snapshot_config,
    stage6_recordings,
    stage6_subjects,
    stage_root,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    RECORDING_KEY_COLUMNS,
    file_identity,
    identities_match,
    merge_summary_rows,
)

STAGE_TFR = "11-kit_time_frequency"
# 2: a frequency is kept when 6 sigma_t of its wavelet fits the epoch (was 10
#    sigma_t, which refused every short epoch); the edge stretch (3 sigma_t) is
#    excluded from the peak search, hatched in the figures and recorded as
#    edge_s; conditions with fewer than min_epochs trials are skipped; an
#    epoch shorter than the wavelet is mirrored at both ends for the
#    convolution (pad_s).
TFR_VERSION = 2
DEFAULT_BANDS = {"theta": [4.0, 8.0], "alpha": [8.0, 13.0], "beta": [15.0, 30.0]}
BASELINE_MODES = ("logratio", "percent", "ratio", "zscore", "mean", "zlogratio")
SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "run", "split", "proc", "condition", "code", "status", "action",
    "n_epochs", "n_channels", "fmin", "fmax", "n_freqs", "n_cycles", "decim", "baseline_mode", "baseline_window",
    "freqs_dropped", "edge_s", "pad_s", "peak_band", "peak_time_s", "peak_value", "itc_peak", "itc_peak_time_s", "itc_peak_freq_hz",
    "power_npz", "power_h5", "itc_npz", "itc_h5", "info_fif", "bandpower_tsv", "figure", "message", "mne_version",
]


# -------------------------------
# Settings
# -------------------------------
def tfr_settings(cfg: Mapping) -> dict:
    block = cfg.get("time_frequency") or {}
    freqs_cfg = block.get("freqs") or {}
    bands_cfg = block.get("bands") or DEFAULT_BANDS
    bands = {}
    for name, lims in bands_cfg.items():
        lo, hi = float(lims[0]), float(lims[1])
        if hi <= lo:
            raise ValueError(f"time_frequency.bands.{name} must be [low, high] with high > low")
        bands[str(name)] = [lo, hi]
    baseline = block.get("baseline") or {}
    mode = baseline.get("mode", "logratio")
    mode = None if mode in (None, "", "null", "none", False) else str(mode)
    if mode is not None and mode not in BASELINE_MODES:
        raise ValueError(f"time_frequency.baseline.mode must be one of {BASELINE_MODES} or null")
    window = baseline.get("window")
    window = None if window in (None, "", []) else [float(v) for v in window]
    settings = {
        "enabled": truthy(block.get("enabled", True), True),
        "tasks": [str(t) for t in (block.get("tasks") or [])],
        "conditions": [str(c) for c in (block.get("conditions") or [])],
        "fmin": float(freqs_cfg.get("fmin", 4.0)),
        "fmax": float(freqs_cfg.get("fmax", 40.0)),
        "n_freqs": int(freqs_cfg.get("n_freqs", 20)),
        "spacing": str(freqs_cfg.get("spacing", "log")),
        "n_cycles": block.get("n_cycles"),                 # a number: the same for every frequency
        "cycles_per_hz": float(block.get("cycles_per_hz", 0.5)),   # else n_cycles = cycles_per_hz * freq
        "min_cycles": float(block.get("min_cycles", 2.0)),
        "decim": int(block.get("decim", 4) or 1),
        "baseline_mode": mode,
        "baseline_window": window,
        "bands": bands,
        "itc": truthy(block.get("itc", True), True),
        "max_epochs": int(block.get("max_epochs", 0) or 0),
        "min_epochs": int(block.get("min_epochs", 5) or 0),   # fewer trials: skipped (status skipped_few_epochs)
        "n_jobs": int(block.get("n_jobs", 1) or 1),
        "save_plots": truthy(block.get("save_plots", True), True),
        "seed": int(block.get("seed", 0) or 0),
    }
    if settings["spacing"] not in ("log", "linear"):
        raise ValueError("time_frequency.freqs.spacing must be log or linear")
    if settings["fmax"] <= settings["fmin"] or settings["n_freqs"] < 2:
        raise ValueError("time_frequency.freqs needs fmax > fmin and n_freqs >= 2")
    return settings


def _frequencies(settings: dict) -> np.ndarray:
    if settings["spacing"] == "log":
        return np.logspace(np.log10(settings["fmin"]), np.log10(settings["fmax"]), settings["n_freqs"])
    return np.linspace(settings["fmin"], settings["fmax"], settings["n_freqs"])


def _cycles(freqs: np.ndarray, settings: dict) -> np.ndarray:
    if settings["n_cycles"] not in (None, "", "auto"):
        return np.full(len(freqs), float(settings["n_cycles"]))
    return np.maximum(settings["min_cycles"], settings["cycles_per_hz"] * freqs)


def _record_settings(settings: dict) -> dict:
    return {k: v for k, v in settings.items() if k not in ("save_plots", "n_jobs", "tasks", "conditions")}


# -------------------------------
# Computation
# -------------------------------
def _wavelet_sigma_t(freqs: np.ndarray, n_cycles: np.ndarray) -> np.ndarray:
    """Temporal standard deviation of each Morlet wavelet's Gaussian envelope (s)."""
    return np.asarray(n_cycles, float) / (2.0 * np.pi * np.asarray(freqs, float))


def _usable_frequencies(freqs: np.ndarray, n_cycles: np.ndarray, epoch_duration: float) -> tuple[np.ndarray, np.ndarray, list[float], float]:
    """Keep the frequencies whose wavelet envelope (6 sigma_t, 99.7 % of it) fits into the epoch.

    Returns (freqs, n_cycles, dropped, edge_s): ``edge_s`` is 3 sigma_t of the
    widest kept wavelet, the stretch at each end of the epoch where the
    estimate still mixes with the zero padding (edge effect).
    """
    sigma_t = _wavelet_sigma_t(freqs, n_cycles)
    keep = 6.0 * sigma_t <= epoch_duration
    dropped = [float(f) for f in freqs[~keep]]
    edge_s = float(3.0 * sigma_t[keep].max()) if keep.any() else float("nan")
    return freqs[keep], n_cycles[keep], dropped, edge_s


def _pad_for_wavelets(epochs, freqs: np.ndarray, n_cycles: np.ndarray) -> tuple:
    """Extend the epochs by reflection so that MNE's wavelets (10 sigma_t long) fit.

    ``compute_tfr`` refuses a wavelet longer than the signal. The data is
    mirrored at both ends up to that length (plus 2 samples); the result is
    cropped back to the original times afterwards. Returns (epochs, pad_s).
    """
    sfreq = float(epochs.info["sfreq"])
    needed = float(10.0 * _wavelet_sigma_t(freqs, n_cycles).max())
    duration = float(epochs.times[-1] - epochs.times[0])
    if needed <= duration:
        return epochs, 0.0
    n_pad = int(np.ceil((needed - duration) / 2.0 * sfreq)) + 2
    data = np.pad(epochs.get_data(copy=False), ((0, 0), (0, 0), (n_pad, n_pad)), mode="reflect")
    padded = mne.EpochsArray(data, epochs.info.copy(), events=epochs.events, event_id=epochs.event_id,
                             tmin=float(epochs.tmin) - n_pad / sfreq, baseline=None, verbose=False)
    return padded, n_pad / sfreq


def _peak_window(times: np.ndarray, edge_s: float) -> np.ndarray:
    """Samples where a peak is searched: after the event and outside the trailing edge; the whole
    post-event window when the edge leaves nothing."""
    post = times >= 0
    inside = post & (times <= times[-1] - edge_s)
    if inside.any():
        return inside
    return post if post.any() else np.ones(len(times), bool)


def _save_tfr(tfr, base: Path, info_path: Path) -> tuple[str, str]:
    """Write a TFR as npz (always; readable without h5io) and as MNE's HDF5 file when h5io is
    installed; the measurement info goes to a FIF next to them. Returns (npz, h5 or '')."""
    npz = base.with_name(base.name + "_tfr.npz")
    np.savez_compressed(npz, data=tfr.get_data().astype(np.float32), freqs=tfr.freqs, times=tfr.times,
                        ch_names=np.array(tfr.ch_names), nave=int(getattr(tfr, "nave", 0) or 0),
                        comment=str(tfr.comment or ""), method=str(getattr(tfr, "method", "") or ""))
    if not info_path.is_file():
        mne.io.write_info(str(info_path), tfr.info)
    h5 = base.with_name(base.name + "_tfr.h5")
    try:
        tfr.save(str(h5), overwrite=True, verbose=False)
    except Exception as exc:  # noqa: BLE001  (h5io missing: the npz is the file of record)
        if h5.is_file():
            h5.unlink()
        print(f"    (MNE's HDF5 TFR file not written: {type(exc).__name__}: {str(exc).splitlines()[0]})")
        return str(npz), ""
    return str(npz), str(h5)


def _band_time_courses(power, bands: dict) -> dict[str, np.ndarray]:
    """Mean over sensors and the frequencies of every band of a (baseline-corrected) AverageTFR."""
    data = power.get_data()  # channels x freqs x times
    mean_over_sensors = data.mean(axis=0)
    out = {}
    for name, (lo, hi) in bands.items():
        sel = (power.freqs >= lo - 1e-9) & (power.freqs <= hi + 1e-9)
        out[name] = mean_over_sensors[sel].mean(axis=0) if sel.any() else np.full(len(power.times), np.nan)
    return out


def _unit(mode) -> str:
    return {"logratio": "log10(power / baseline)", "percent": "% change from baseline", "ratio": "power / baseline",
            "zscore": "z (baseline)", "zlogratio": "z of log ratio", "mean": "power - baseline (T^2)"}.get(mode or "", "power (T^2)")


def _shade_edges(ax, times: np.ndarray, edge_s: float):
    """Hatch the first and last ``edge_s`` seconds of the epoch (wavelet edge effects)."""
    if not np.isfinite(edge_s) or edge_s <= 0:
        return
    t0, t1 = float(times[0]), float(times[-1])
    for lo, hi in ((t0, min(t0 + edge_s, t1)), (max(t1 - edge_s, t0), t1)):
        ax.axvspan(lo, hi, facecolor="none", edgecolor="0.5", hatch="//", lw=0, alpha=0.35, zorder=5)


def _plot_tfr(tfr, path: Path, title: str, unit: str, vlim=(None, None), cmap=None, edge_s: float = 0.0):
    plt = use_agg()
    figs = tfr.plot(picks="mag", combine="mean", show=False, title=title, vlim=vlim, cmap=cmap, yscale="auto")
    fig = figs[0] if isinstance(figs, (list, tuple)) else figs
    if len(fig.axes) > 1:
        fig.axes[-1].set_ylabel(unit)   # the colour bar
    _shade_edges(fig.axes[0], tfr.times, edge_s)
    return save_figure(fig, path)


def _plot_bands(times: np.ndarray, courses: dict[str, np.ndarray], path: Path, title: str, unit: str, edge_s: float = 0.0):
    plt = use_agg()
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    for name, values in courses.items():
        ax.plot(times, values, lw=1.3, label=name)
    ax.axhline(0.0, color="k", lw=0.6)
    ax.axvline(0.0, color="k", lw=0.6, ls="--")
    _shade_edges(ax, times, edge_s)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel(unit)
    ax.set_title(title, fontsize=10)
    ax.legend(fontsize=8, ncol=min(4, len(courses)), frameon=False)
    fig.tight_layout()
    return save_figure(fig, path)


def _plot_band_topomaps(power, bands: dict, courses: dict[str, np.ndarray], baseline, mode, path: Path, title: str,
                        edge_s: float = 0.0):
    """One topomap per band over a 100 ms window around the band's peak (|value| largest after t=0, edges excluded)."""
    plt = use_agg()
    fig, axes = plt.subplots(1, len(bands), figsize=(3.2 * len(bands), 3.4), squeeze=False)
    post = _peak_window(power.times, edge_s)
    for ax, (name, (lo, hi)) in zip(axes[0], bands.items()):
        values = courses[name]
        if post.any() and np.isfinite(values[post]).any():
            index = int(np.flatnonzero(post)[np.nanargmax(np.abs(values[post]))])
        else:
            index = int(np.nanargmax(np.abs(values)))
        t = float(power.times[index])
        tmin, tmax = max(power.times[0], t - 0.05), min(power.times[-1], t + 0.05)
        try:
            power.plot_topomap(tmin=tmin, tmax=tmax, fmin=lo, fmax=hi, ch_type="mag",
                               baseline=None if mode is None else baseline, mode=mode or "mean",
                               axes=ax, show=False, colorbar=True, cmap="RdBu_r" if mode else None,
                               units=_unit(mode).split(" (")[0], cbar_fmt="%.2g")
        except Exception as exc:  # noqa: BLE001
            ax.text(0.5, 0.5, f"{name}: {type(exc).__name__}", ha="center", va="center", fontsize=8, transform=ax.transAxes)
        ax.set_title(f"{name} {lo:g}-{hi:g} Hz\n{tmin * 1000:.0f} to {tmax * 1000:.0f} ms", fontsize=9)
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return save_figure(fig, path)


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 11: time-frequency power and inter-trial coherence of the epochs.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--overwrite", action="store_true", help="Recompute conditions whose outputs exist.")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = tfr_settings(cfg)
    if not settings["enabled"]:
        print("time_frequency.enabled is false; nothing to do.")
        return
    bids_root = resolve_bids_root(cfg, config_path)
    out_root = stage_root(bids_root, STAGE_TFR)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    catalog = ConditionCatalog(cfg, bids_root)
    freqs_all = _frequencies(settings)
    cycles_all = _cycles(freqs_all, settings)
    bands = settings["bands"]
    subjects = select_available_subjects(cfg, stage6_subjects(bids_root), "stage-10 epochs")
    print(f"Time-frequency: {len(subjects)} subject(s); {settings['n_freqs']} {settings['spacing']} frequencies "
          f"{settings['fmin']:g}-{settings['fmax']:g} Hz; decim {settings['decim']}; baseline {settings['baseline_mode']} "
          f"{settings['baseline_window'] or '(epoch baseline)'}; bands {bands}")
    wanted_conditions = set(catalog.expand(settings["conditions"])) if settings["conditions"] else None
    rng = np.random.default_rng(settings["seed"])

    rows = []
    for subject in subjects:
        print(f"\nsub-{subject}")
        sub_dir = out_root / f"sub-{subject}"
        fig_dir = sub_dir / "figures"
        for rec in stage6_recordings(bids_root, cfg, subject):
            ent = rec["entities"]
            if settings["tasks"] and str(ent.get("task") or "") not in settings["tasks"]:
                continue
            base = {"timestamp": now_iso(), "subject": subject, "session": ent.get("session") or "",
                    "task": ent.get("task") or "", "run": ent.get("run") or "", "split": ent.get("split") or "",
                    "proc": ent.get("processing") or ent.get("proc") or "", "status": "incomplete", "action": "",
                    "message": "", "mne_version": mne.__version__}
            record_path = sub_dir / f"{rec['stem']}_desc-timefrequency.json"
            saved = read_json(record_path) or {}
            saved_conditions = {str(c.get("code")): c for c in saved.get("conditions", [])}
            conditions_out = []
            for code, cond in sorted(rec["conditions"].items(), key=lambda kv: natural_key(kv[0])):
                name = catalog.name(code, rec)
                if wanted_conditions is not None and name not in wanted_conditions and code not in wanted_conditions:
                    continue
                epochs_path = Path(cond.get("epochs_fif") or "")
                if not epochs_path.is_file():
                    rows.append({**base, "condition": name, "code": code, "status": "missing_epochs",
                                 "message": f"no stage-10 epochs file for code {code}"})
                    continue
                inputs = {"epochs_fif": file_identity(epochs_path), "settings": _record_settings(settings),
                          "version": TFR_VERSION}
                power_base = sub_dir / f"{rec['stem']}_cond-{name}_desc-power"
                itc_base = sub_dir / f"{rec['stem']}_cond-{name}_desc-itc"
                power_path = power_base.with_name(power_base.name + "_tfr.npz")
                itc_path = itc_base.with_name(itc_base.name + "_tfr.npz")
                info_path = sub_dir / f"{rec['stem']}_desc-tfr-info.fif"
                tsv_path = sub_dir / f"{rec['stem']}_cond-{name}_desc-bandpower.tsv"
                prev = saved_conditions.get(str(code))
                if (not args.overwrite and prev and identities_match(prev.get("inputs"), inputs) and prev.get("condition") == name
                        and power_path.is_file() and tsv_path.is_file() and (not settings["itc"] or itc_path.is_file())
                        and (not save_plots or Path(prev.get("figure") or "").is_file())):
                    rows.append({**base, **{k: prev.get(k) for k in SUMMARY_COLUMNS if k in prev},
                                 "status": "skipped_existing_output", "action": "reused", "message": "up to date"})
                    conditions_out.append(prev)
                    print(f"  {rec['stem']} {name}: up to date")
                    continue
                try:
                    epochs = mne.read_epochs(str(epochs_path), preload=True, verbose=False)
                    epochs.pick("meg", exclude="bads")   # the KIT gradiometers (typed mag), bad channels out
                    if len(epochs) < settings["min_epochs"]:
                        rows.append({**base, "condition": name, "code": code, "status": "skipped_few_epochs",
                                     "n_epochs": int(len(epochs)),
                                     "message": f"{len(epochs)} epochs < time_frequency.min_epochs {settings['min_epochs']}"})
                        print(f"  {rec['stem']} {name}: {len(epochs)} epochs < min_epochs {settings['min_epochs']}; skipped")
                        continue
                    if settings["max_epochs"] and len(epochs) > settings["max_epochs"]:
                        keep = np.sort(rng.choice(len(epochs), settings["max_epochs"], replace=False))
                        epochs = epochs[keep]
                    duration = float(epochs.times[-1] - epochs.times[0])
                    freqs, n_cycles, dropped, edge_s = _usable_frequencies(freqs_all, cycles_all, duration)
                    if len(freqs) < 2:
                        lengths = 6.0 * _wavelet_sigma_t(freqs_all, cycles_all)
                        raise RuntimeError(f"the epoch ({duration:.2f} s) is shorter than the wavelets ({lengths.min():.2f} to "
                                           f"{lengths.max():.2f} s for {freqs_all[0]:g} to {freqs_all[-1]:g} Hz); lengthen "
                                           f"the epochs (epoching.tasks) or lower time_frequency.cycles_per_hz / min_cycles")
                    source_epochs, pad_s = _pad_for_wavelets(epochs, freqs, n_cycles)
                    result = source_epochs.compute_tfr(method="morlet", freqs=freqs, n_cycles=n_cycles, use_fft=True,
                                                       return_itc=settings["itc"], average=True, decim=settings["decim"],
                                                       n_jobs=settings["n_jobs"], verbose=False)
                    power, itc = result if settings["itc"] else (result, None)
                    if pad_s:
                        # back to the epoch's own times (the mirrored stretch only served the convolution)
                        power.crop(tmin=float(epochs.times[0]), tmax=float(epochs.times[-1]), include_tmax=True)
                        if itc is not None:
                            itc.crop(tmin=float(epochs.times[0]), tmax=float(epochs.times[-1]), include_tmax=True)
                    sub_dir.mkdir(parents=True, exist_ok=True)
                    power.comment = name
                    power_npz, power_h5 = _save_tfr(power, power_base, info_path)
                    itc_npz, itc_h5 = "", ""
                    if itc is not None:
                        itc.comment = name
                        itc_npz, itc_h5 = _save_tfr(itc, itc_base, info_path)
                    # baseline for the figures and the band courses: the epoch's own baseline
                    # (stage-10 record) unless the YAML gives a window; the last sample before 0
                    # keeps the edge of the lowest wavelet out when the baseline is long enough
                    if settings["baseline_window"] is not None:
                        baseline = tuple(settings["baseline_window"])
                    else:
                        stage9_baseline = cond.get("baseline")
                        baseline = (tuple(float(v) if v is not None else (epochs.times[0] if i == 0 else 0.0)
                                          for i, v in enumerate(stage9_baseline))
                                    if isinstance(stage9_baseline, (list, tuple)) and len(stage9_baseline) == 2
                                    else (float(epochs.times[0]), 0.0))
                    mode = settings["baseline_mode"]
                    corrected = power.copy()
                    if mode is not None:
                        corrected.apply_baseline(baseline, mode=mode, verbose=False)
                    courses = _band_time_courses(corrected, bands)
                    header = "time\t" + "\t".join(bands)
                    np.savetxt(str(tsv_path), np.column_stack([corrected.times] + [courses[b] for b in bands]),
                               delimiter="\t", header=header, comments="", fmt="%.6g")
                    post = _peak_window(corrected.times, edge_s)
                    peaks = {}
                    for band_name, values in courses.items():
                        sel = post
                        if np.isfinite(values[sel]).any():
                            k = int(np.flatnonzero(sel)[np.nanargmax(np.abs(values[sel]))])
                            peaks[band_name] = {"time_s": round(float(corrected.times[k]), 4), "value": round(float(values[k]), 4)}
                    peak_band = max(peaks, key=lambda b: abs(peaks[b]["value"])) if peaks else ""
                    itc_peak = {}
                    if itc is not None:
                        itc_mean = itc.get_data().mean(axis=0)   # freqs x times
                        sel_t = _peak_window(itc.times, edge_s)
                        fi, ti = np.unravel_index(int(np.argmax(itc_mean[:, sel_t])), itc_mean[:, sel_t].shape)
                        itc_peak = {"value": round(float(itc_mean[fi, np.flatnonzero(sel_t)[ti]]), 4),
                                    "time_s": round(float(itc.times[np.flatnonzero(sel_t)[ti]]), 4),
                                    "freq_hz": round(float(itc.freqs[fi]), 2)}
                    figures = {}
                    if save_plots:
                        fig_dir.mkdir(parents=True, exist_ok=True)
                        unit = _unit(mode)
                        try:
                            figures["tfr"] = str(_plot_tfr(
                                corrected, fig_dir / f"{rec['stem']}_cond-{name}_desc-tfr.png",
                                f"{rec['stem']} {name}: power, mean over sensors ({len(epochs)} epochs)", unit,
                                cmap="RdBu_r" if mode in ("logratio", "percent", "zscore", "zlogratio", "mean") else None,
                                edge_s=edge_s))
                        except Exception as exc:  # noqa: BLE001
                            print(f"    TFR figure skipped: {type(exc).__name__}: {exc}")
                        if itc is not None:
                            try:
                                figures["itc"] = str(_plot_tfr(
                                    itc, fig_dir / f"{rec['stem']}_cond-{name}_desc-itc.png",
                                    f"{rec['stem']} {name}: inter-trial coherence, mean over sensors", "ITC", vlim=(0, None),
                                    edge_s=edge_s))
                            except Exception as exc:  # noqa: BLE001
                                print(f"    ITC figure skipped: {type(exc).__name__}: {exc}")
                        try:
                            figures["bands"] = str(_plot_bands(
                                corrected.times, courses, fig_dir / f"{rec['stem']}_cond-{name}_desc-tfrbands.png",
                                f"{rec['stem']} {name}: band power over time (mean over sensors; hatched: wavelet edges)", unit,
                                edge_s=edge_s))
                        except Exception as exc:  # noqa: BLE001
                            print(f"    band figure skipped: {type(exc).__name__}: {exc}")
                        try:
                            figures["topomaps"] = str(_plot_band_topomaps(
                                power, bands, courses, baseline, mode, fig_dir / f"{rec['stem']}_cond-{name}_desc-tfrtopo.png",
                                f"{rec['stem']} {name}: band power on the helmet at each band's peak", edge_s=edge_s))
                        except Exception as exc:  # noqa: BLE001
                            print(f"    topomap figure skipped: {type(exc).__name__}: {exc}")
                    cond_record = {
                        "condition": name, "code": str(code), "inputs": inputs, "n_epochs": int(len(epochs)),
                        "n_channels": int(len(epochs.ch_names)), "fmin": round(float(freqs[0]), 3),
                        "fmax": round(float(freqs[-1]), 3), "n_freqs": int(len(freqs)),
                        "n_cycles": f"{n_cycles[0]:g}-{n_cycles[-1]:g}" if len(set(np.round(n_cycles, 6))) > 1 else f"{n_cycles[0]:g}",
                        "decim": settings["decim"], "baseline_mode": mode or "none",
                        "baseline_window": f"{baseline[0]:g} to {baseline[1]:g} s",
                        "freqs_dropped": ";".join(f"{f:.2f}" for f in dropped), "edge_s": round(edge_s, 4),
                        "pad_s": round(float(pad_s), 4),
                        "bands": bands, "peaks": peaks,
                        "peak_band": peak_band,
                        "peak_time_s": peaks[peak_band]["time_s"] if peak_band else "",
                        "peak_value": peaks[peak_band]["value"] if peak_band else "",
                        "itc_peak": itc_peak.get("value", ""), "itc_peak_time_s": itc_peak.get("time_s", ""),
                        "itc_peak_freq_hz": itc_peak.get("freq_hz", ""),
                        "power_npz": power_npz, "power_h5": power_h5, "itc_npz": itc_npz, "itc_h5": itc_h5,
                        "info_fif": str(info_path),
                        "bandpower_tsv": str(tsv_path), "figure": figures.get("tfr", ""), "figures": figures,
                        "unit": _unit(mode),
                    }
                    conditions_out.append(cond_record)
                    rows.append({**base, **{k: cond_record.get(k) for k in SUMMARY_COLUMNS if k in cond_record},
                                 "status": "created", "action": "computed",
                                 "message": "; ".join(m for m in (
                                     f"{len(dropped)} low frequencies dropped (epoch too short)" if dropped else "",
                                     f"epoch mirrored by {pad_s:.3f} s at each end for the convolution" if pad_s else "") if m)})
                    print(f"  {rec['stem']} {name}: {len(epochs)} epochs, {len(freqs)} freqs "
                          f"{freqs[0]:.1f}-{freqs[-1]:.1f} Hz; peak {peak_band} {cond_record['peak_value']} at "
                          f"{cond_record['peak_time_s']} s" + (f"; ITC peak {itc_peak['value']:.2f} at {itc_peak['time_s']} s, "
                                                                 f"{itc_peak['freq_hz']} Hz" if itc_peak else ""))
                except Exception as exc:  # noqa: BLE001
                    rows.append({**base, "condition": name, "code": code, "status": "failed",
                                 "message": f"{type(exc).__name__}: {exc}"})
                    print(f"  {rec['stem']} {name}: FAILED {type(exc).__name__}: {exc}")
            if conditions_out:
                write_json(record_path, {
                    "stage": STAGE_TFR, "timestamp": now_iso(), "subject": subject,
                    "entities": {k: v for k, v in ent.items() if v not in (None, "")},
                    "settings": _record_settings(settings), "conditions": conditions_out, "mne_version": mne.__version__,
                })

    summary = out_root / "time_frequency_summary.csv"
    # One row per recording and condition, reused or recomputed condition by
    # condition, so the merge key carries the condition: a reused condition's
    # placeholder must not displace the created rows of its recording.
    merged = merge_summary_rows(summary, rows, list(RECORDING_KEY_COLUMNS) + ["condition"], SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
