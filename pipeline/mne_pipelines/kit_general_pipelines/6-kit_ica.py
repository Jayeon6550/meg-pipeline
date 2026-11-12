# 6-kit_ica.py
# Independent component analysis (ICA) of each stage-2 KIT recording, the way
# the COGNESTIC course (08_EEG_MEG/A_1_Artifact_Correction.ipynb, after the
# MNE-Python ICA tutorial) does it:
#
#   1. fit the ICA on a copy of the data band-pass filtered 1-40 Hz in one
#      zero-phase FIR pass (raw.filter(l_freq, h_freq)): the 1 Hz high-pass
#      because slow drifts are detrimental to the decomposition (COGNESTIC),
#      the 40 Hz low-pass because broadband KIT sensor noise would otherwise
#      eat the components (COGNESTIC's sample data was already 0-40 Hz)
#      (ICA(n_components=0.90, method="fastica", max_iter="auto",
#      random_state=97); fit with decim for speed);
#   2. look at the solution: plot_sources, plot_components, plot_properties,
#      plot_overlay, the explained variance;
#   3. let the data propose artefact components: find_bads_ecg (correlation
#      with a synthetic ECG built from the MEG channels, threshold "auto"),
#      find_bads_eog when an EOG or proxy channel is configured, optionally
#      find_bads_muscle; plot_scores and the ECG-evoked sources show why;
#   4. set ica.exclude and apply the solution to the *unfiltered* data.
#
# As in stage 5, NOTHING is excluded without a human: the automatic matches
# are proposals, pre-marked in MNE's source browser together with the score,
# component, property and overlay figures. The reviewer keeps or drops them
# (and can add others) and closes the browser; what is excluded at that moment
# is the decision. --no-gui only fits and proposes (review_status "pending").
#
# Channels: the 207 KIT head gradiometers (MNE type 'mag'), minus the bad
# channels decided by stage 5. The reference magnetometers (ref_meg,
# including MEG 092) never enter the decomposition.
#
# Outputs, under derivatives/6-kit_ica/:
#   sub-*/<entities>_desc-ica_ica.fif          the ICA solution incl. exclude
#   sub-*/<entities>_desc-ica.json             proposals, review, settings, provenance
#   sub-*/<entities>_desc-ica_scores.tsv       one row per component
#   sub-*/figures/<entities>_desc-ica_*.png    components, scores, properties, overlay, ECG sources
#   sub-*/<entities>_desc-icaclean_raw.fif     only with --save-cleaned (large)
#   ica_summary.csv                            one row per recording (merged across runs)
# Stage 7 reads the record through utilities.final_ica_for_recording and
# applies the reviewed exclusions before filtering, so every later stage
# works on the cleaned data without a second copy of the raw recording.

from __future__ import annotations

import argparse
import gc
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


def _in_worker_process() -> bool:
    """True inside a spawned worker process (also while it re-imports this module)."""
    process = multiprocessing.current_process()
    return multiprocessing.parent_process() is not None or bool(getattr(process, "_inheriting", False))


GUI_REQUESTED = (
    "--no-gui" not in sys.argv[1:] and "-h" not in sys.argv[1:] and "--help" not in sys.argv[1:]
    and not _in_worker_process()
)
GUI_AVAILABLE = False
if GUI_REQUESTED:
    try:
        matplotlib.use("QtAgg")
        import matplotlib.backends.backend_qtagg  # noqa: F401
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
    ICA_DESC,
    config_copy_dir,
    ICA_STAGE,
    BidsSelection,
    build_fif_output_name_from_entities,
    current_summary_output_paths,
    file_identity,
    same_identity,
    load_summary_rows,
    final_bad_channels_for_recording,
    ica_record_path,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

warnings.filterwarnings("ignore", category=RuntimeWarning)

PROPOSERS = ("ecg", "eog", "muscle")

SUMMARY_COLUMNS = (
    "timestamp", "subject", "session", "task", "run", "split", "proc",
    "in_fif", "n_channels_fit", "bad_channels", "bad_channel_status",
    "fit_duration_s", "n_components", "explained_variance",
    "ecg_candidates", "eog_candidates", "muscle_candidates", "candidates",
    "manual_exclude", "review_status", "excluded", "n_excluded",
    "ica_fif", "record_json", "scores_tsv", "cleaned_fif", "status", "error",
    "mne_version",
)
SUMMARY_KEY = ("subject", "session", "task", "run", "split", "proc")

SCORE_COLUMNS = (
    "component", "variance_ratio", "ecg_score", "eog_score", "muscle_score",
    "ecg_candidate", "eog_candidate", "muscle_candidate", "candidate",
    "manual", "excluded",
)


# -------------------------------
# Small helpers (shared pattern with stage 5)
# -------------------------------
def _ts():
    return datetime.now().isoformat(timespec="seconds")


def _short_label(prefix: str) -> str:
    """'sub-Y0312_task-kidlang_split-1_proc-..._desc-ica' -> 'sub-Y0312 split-1' (figure titles)."""
    parts = prefix.split("_")
    keep = [parts[0]] + [part for part in parts[1:] if part.startswith(("ses-", "run-", "split-"))]
    return " ".join(keep)


def _mmss(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _append_subject_log(sub_log_path: Path, lines):
    sub_log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sub_log_path, "a", encoding="utf-8") as handle:
        for line in lines:
            handle.write(line.rstrip() + "\n")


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


def _component_list(value) -> list[int]:
    if value is None or value == "":
        return []
    if isinstance(value, (int, np.integer)):
        return [int(value)]
    out = []
    for item in value:
        try:
            out.append(int(item))
        except (TypeError, ValueError):
            continue
    return sorted(set(out))


def _subject_component_map(value) -> dict[str, list[int]]:
    mapping = {}
    if isinstance(value, dict):
        for key, components in value.items():
            label = str(key)
            if label.startswith("sub-"):
                label = label[4:]
            mapping[label] = _component_list(components)
    return mapping


def _summary_key(row: dict) -> tuple:
    return tuple("" if row.get(key) is None else str(row.get(key)) for key in SUMMARY_KEY)


def _load_summary_rows(summary_csv: Path) -> list[dict]:
    """Strict: the summary is rewritten after every recording, so a momentarily
    unreadable file (a Box lock) stops the run instead of losing its rows."""
    return load_summary_rows(summary_csv, strict=True)


def _write_summary(summary_csv: Path, rows: list[dict], row: dict | None = None) -> None:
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
    """Background report renders after each recording (see stage 5)."""

    def __init__(self, cfg, cfg_path: Path, script_name: str):
        self._args = (cfg, cfg_path, script_name)
        self._lock = threading.Lock()
        self._pending = False
        self._thread = None

    def request(self) -> None:
        with self._lock:
            self._pending = True
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="report-refresh", daemon=False)
                self._thread.start()

    def _loop(self) -> None:
        while True:
            with self._lock:
                if not self._pending:
                    return
                self._pending = False
            try:
                render_pipeline_report(*self._args)
            except Exception as exc:
                print(f"[reports] background refresh failed: {exc}")

    def finish(self) -> None:
        thread = self._thread
        if thread is not None and thread.is_alive():
            print("[reports] waiting for the background render to finish...")
            thread.join()
        render_pipeline_report(*self._args)


# -------------------------------
# Settings
# -------------------------------
def _ica_settings(cfg) -> dict:
    """Read ica.* from the YAML (defaults follow the COGNESTIC notebook)."""
    block = (cfg or {}).get("ica", {}) or {}
    fit = block.get("fit", {}) or {}
    ecg = block.get("ecg", {}) or {}
    eog = block.get("eog", {}) or {}
    muscle = block.get("muscle", {}) or {}
    review = block.get("review", {}) or {}
    n_components = fit.get("n_components", 0.9)
    try:
        n_components = float(n_components)
        if n_components >= 1.0:
            n_components = int(n_components)
    except (TypeError, ValueError):
        n_components = 0.9
    max_iter = fit.get("max_iter", "auto")
    if max_iter != "auto":
        max_iter = max(1, _as_int(max_iter, 500))
    # COGNESTIC fits on 1 Hz high-passed data that was already low-passed at
    # 40 Hz (MNE sample data). KIT raw is broadband at 1000 Hz: without a
    # low-pass the sensor noise costs ~90 components for 90 % variance and
    # the fit takes >15 min; band-passed 1-40 Hz it is ~23 components in 43 s.
    h_freq = fit.get("h_freq", 40.0)
    h_freq = None if h_freq in (None, "", "null", "none", 0) else _as_float(h_freq, 40.0)
    reject_t = fit.get("reject_t", None)
    reject_t = None if reject_t in (None, "", "null", "none", 0) else _as_float(reject_t, 5e-12)
    eog_channels = eog.get("channels") or []
    if isinstance(eog_channels, str):
        eog_channels = [eog_channels]
    return {
        "enabled": bool(block.get("enabled", True)),
        "fit": {
            "l_freq": _as_float(fit.get("l_freq", 1.0), 1.0),
            "h_freq": h_freq,
            "n_components": n_components,
            "method": str(fit.get("method", "fastica")),
            "max_iter": max_iter,
            "random_state": _as_int(fit.get("random_state", 97), 97),
            "decim": max(1, _as_int(fit.get("decim", 5), 5)),
            "max_duration_s": max(0.0, _as_float(fit.get("max_duration_s", 0.0), 0.0)),
            "reject_t": reject_t,
        },
        "ecg": {
            "enabled": bool(ecg.get("enabled", True)),
            "method": str(ecg.get("method", "correlation")),
            "measure": str(ecg.get("measure", "zscore")),
            "threshold": ecg.get("threshold", "auto"),
            "ch_name": ecg.get("ch_name") or None,
        },
        "eog": {
            "enabled": bool(eog.get("enabled", False)) and bool(eog_channels),
            "channels": [str(name) for name in eog_channels],
            "threshold": _as_float(eog.get("threshold", 3.0), 3.0),
        },
        "muscle": {
            "enabled": bool(muscle.get("enabled", False)),
            "threshold": _as_float(muscle.get("threshold", 0.5), 0.5),
        },
        "manual_exclude": _subject_component_map(block.get("manual_exclude")),
        "review": {
            "cut_duration_s": max(5.0, _as_float(review.get("cut_duration_s", 30.0), 30.0)),
            "n_cuts": max(1, _as_int(review.get("n_cuts", 8), 8)),
            "skip_edges_s": max(0.0, _as_float(review.get("skip_edges_s", 5.0), 5.0)),
            "resample_hz": max(0.0, _as_float(review.get("resample_hz", 150.0), 150.0)),
            "window_s": max(2.0, _as_float(review.get("window_s", 10.0), 10.0)),
            "antialiasing": bool(review.get("antialiasing", False)),
            "use_opengl": bool(review.get("use_opengl", False)),
            "whole_recording": bool(review.get("whole_recording", False)),
            "max_properties": max(0, _as_int(review.get("max_properties", 8), 8)),
        },
        "save_plots": bool(block.get("save_plots", True)),
        "save_cleaned": bool(block.get("save_cleaned", False)),
    }


def _detection_settings(settings: dict) -> dict:
    """The settings whose change invalidates a saved solution and its scores."""
    return {key: settings[key] for key in ("fit", "ecg", "eog", "muscle")}


# -------------------------------
# Data preparation
# -------------------------------
def _fit_picks(raw, bads: list[str]) -> tuple[list[int], list[str]]:
    """The KIT head gradiometers minus the bad channels (ref_meg never)."""
    picks = mne.pick_types(raw.info, meg=True, ref_meg=False, exclude=[])
    names = [raw.ch_names[index] for index in picks if raw.ch_names[index] not in bads]
    picks = [raw.ch_names.index(name) for name in names]
    return picks, names


def _aux_channels(raw, settings: dict) -> list[str]:
    """EOG / proxy channels configured for the EOG proposal, if present."""
    return [name for name in settings["eog"]["channels"] if name in raw.ch_names] if settings["eog"]["enabled"] else []


def _load_fit_raw(raw, names: list[str], aux: list[str], settings: dict):
    """
    COGNESTIC step 1: a copy of the data band-pass filtered between
    ``fit.l_freq`` and ``fit.h_freq`` in one call (``raw.filter``; a plain
    high-pass when ``h_freq`` is null), restricted to the channels the ICA is
    fitted on plus the EOG/proxy channels used for proposals.
    """
    fit_raw = raw.copy()
    fit_raw.info["bads"] = []
    fit_raw.pick(names + aux)
    max_duration = settings["fit"]["max_duration_s"]
    if max_duration and max_duration < fit_raw.times[-1]:
        fit_raw.crop(tmax=max_duration)
    fit_raw.load_data(verbose=False)
    fit_raw.filter(l_freq=settings["fit"]["l_freq"], h_freq=settings["fit"]["h_freq"],
                   picks=names, verbose=False)
    return fit_raw


MIN_FIT_S = 10.0  # the ICA needs at least this much data (COGNESTIC crops its demo to 60 s)


def _plan_cuts(raw, settings: dict) -> list[tuple[float, float]]:
    """Review cuts (tmin, tmax), all within the recording (see stage 5's segment plan)."""
    total = float(raw.times[-1])  # last valid time, so every tmax can be cropped
    rv = settings["review"]
    skip, duration, count = rv["skip_edges_s"], rv["cut_duration_s"], rv["n_cuts"]
    available = total - 2 * skip
    if available < 1.0:
        skip, available = 0.0, total
    if available <= duration:
        return [(skip, skip + available)]
    count = max(1, min(count, int(available // duration)))
    if count == 1:
        start = skip + (available - duration) / 2
        return [(start, start + duration)]
    starts = np.linspace(skip, skip + available - duration, count)
    return [(float(start), float(start + duration)) for start in starts]


def _build_review_raw(fit_raw, settings: dict):
    """
    The data shown in the browser and used by the property/overlay figures:
    evenly spaced cuts of the (already filtered) fit copy, resampled, with
    an annotation at the start of each cut. The whole recording with
    ``ica.review.whole_recording: true``.
    """
    sfreq = float(fit_raw.info["sfreq"])
    if settings["review"]["whole_recording"]:
        return fit_raw, {"mode": "whole_recording", "cuts": [], "sfreq": sfreq}
    cuts = _plan_cuts(fit_raw, settings)
    resample = settings["review"]["resample_hz"]
    pieces = []
    for index, (tmin, tmax) in enumerate(cuts, start=1):
        piece = fit_raw.copy().crop(tmin=tmin, tmax=tmax)
        piece.set_annotations(None)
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
        "sfreq": float(review.info["sfreq"]),
    }


def _fit_band_text(settings: dict) -> str:
    """'1-40 Hz band-passed' or '1 Hz high-passed' (when fit.h_freq is null)."""
    l_freq, h_freq = settings["fit"]["l_freq"], settings["fit"]["h_freq"]
    if h_freq:
        return f"{l_freq:g}-{h_freq:g} Hz band-passed"
    return f"{l_freq:g} Hz high-passed"


def _describe_review_data(info: dict, settings: dict) -> str:
    info = info or {}
    cuts = info.get("cuts") or []
    if info.get("mode") == "cuts" and cuts:
        return (f"{len(cuts)} cuts of {cuts[0]['tmax'] - cuts[0]['tmin']:g} s "
                f"({_mmss(info.get('total_s', 0.0))} in total) of the {_fit_band_text(settings)} "
                f"fit copy at {info.get('sfreq', 0.0):g} Hz")
    return f"the whole {_fit_band_text(settings)} recording"


# -------------------------------
# Fit and proposals (COGNESTIC steps 1 and 3)
# -------------------------------
def _fit_ica(fit_raw, names: list[str], settings: dict):
    from mne.preprocessing import ICA
    fit = settings["fit"]
    ica = ICA(
        n_components=fit["n_components"], method=fit["method"], max_iter=fit["max_iter"],
        random_state=fit["random_state"], verbose=False,
    )
    reject = {"mag": fit["reject_t"]} if fit["reject_t"] else None
    try:
        ica.fit(fit_raw, picks=names, decim=fit["decim"], reject=reject, verbose=False)
    except RuntimeError as exc:
        if "PCA component" not in str(exc):
            raise
        # A variance threshold that resolves to a single component (one
        # dominant source): fall back to a fixed, small number of components.
        fallback = max(2, min(15, len(names) - 1))
        print(f"    variance threshold {fit['n_components']} gives one component ({exc}); "
              f"refitting with n_components={fallback}.", flush=True)
        ica = ICA(n_components=fallback, method=fit["method"], max_iter=fit["max_iter"],
                  random_state=fit["random_state"], verbose=False)
        ica.fit(fit_raw, picks=names, decim=fit["decim"], reject=reject, verbose=False)
    return ica


def _explained_variance(ica, fit_raw, names: list[str]) -> tuple[float, list[float]]:
    """Total and per-component fraction of variance explained (on a 60 s crop)."""
    crop = fit_raw.copy().pick(names).crop(tmin=0.0, tmax=min(60.0, fit_raw.times[-1]))
    try:
        total = float(ica.get_explained_variance_ratio(crop, ch_type="mag")["mag"])
    except Exception:
        total = float("nan")
    per_component = []
    for component in range(ica.n_components_):
        try:
            per_component.append(float(
                ica.get_explained_variance_ratio(crop, components=[component], ch_type="mag")["mag"]
            ))
        except Exception:
            per_component.append(float("nan"))
    return total, per_component


def _propose(ica, fit_raw, aux: list[str], settings: dict) -> dict:
    """COGNESTIC step 3: the data proposes ECG (and EOG, muscle) components."""
    n = ica.n_components_
    out = {}
    if settings["ecg"]["enabled"]:
        try:
            threshold = settings["ecg"]["threshold"]
            if threshold != "auto":
                threshold = float(threshold)
            indices, scores = ica.find_bads_ecg(
                fit_raw, ch_name=settings["ecg"]["ch_name"], method=settings["ecg"]["method"],
                threshold=threshold, measure=settings["ecg"]["measure"], verbose=False,
            )
            scores = np.asarray(np.atleast_1d(scores), dtype=float)
            order = np.argsort(-np.abs(np.nan_to_num(scores)))[:3]
            out["ecg"] = {"indices": sorted(int(i) for i in indices),
                          "scores": [float(s) for s in scores],
                          "top": [[int(i), float(scores[i])] for i in order],
                          "method": settings["ecg"]["method"], "measure": settings["ecg"]["measure"],
                          "threshold": str(threshold),
                          "channel": settings["ecg"]["ch_name"] or "synthetic (MEG average)"}
        except Exception as exc:
            out["ecg"] = {"indices": [], "scores": [float("nan")] * n, "error": f"{type(exc).__name__}: {exc}"}
    if settings["eog"]["enabled"] and aux:
        try:
            indices, scores = ica.find_bads_eog(
                fit_raw, ch_name=aux, threshold=settings["eog"]["threshold"], verbose=False,
            )
            scores = np.atleast_2d(np.asarray(scores, dtype=float))
            out["eog"] = {"indices": sorted(int(i) for i in indices),
                          "scores": [float(s) for s in np.nanmax(np.abs(scores), axis=0)],
                          "channels": aux, "threshold": settings["eog"]["threshold"]}
        except Exception as exc:
            out["eog"] = {"indices": [], "scores": [float("nan")] * n, "error": f"{type(exc).__name__}: {exc}"}
    if settings["muscle"]["enabled"]:
        try:
            indices, scores = ica.find_bads_muscle(
                fit_raw, threshold=settings["muscle"]["threshold"], verbose=False,
            )
            out["muscle"] = {"indices": sorted(int(i) for i in indices),
                             "scores": [float(s) for s in np.atleast_1d(scores)],
                             "threshold": settings["muscle"]["threshold"]}
        except Exception as exc:
            out["muscle"] = {"indices": [], "scores": [float("nan")] * n, "error": f"{type(exc).__name__}: {exc}"}
    return out


def _ecg_evoked(ica, inst):
    """Average synthetic-ECG epochs (for plot_sources of the evoked response)."""
    try:
        from mne.preprocessing import create_ecg_epochs
        epochs = create_ecg_epochs(inst, picks=ica.ch_names, verbose=False)
        if len(epochs) == 0:
            return None
        return epochs.average()
    except Exception as exc:
        print(f"  ECG epochs unavailable: {exc}")
        return None


def _score_table(ica, proposals: dict, variance: list[float], manual: list[int],
                 excluded: list[int]) -> pd.DataFrame:
    n = ica.n_components_
    table = pd.DataFrame({"component": list(range(n))})
    table["variance_ratio"] = (variance + [float("nan")] * n)[:n]
    candidates = set()
    for key in PROPOSERS:
        proposal = proposals.get(key)
        scores = proposal.get("scores", []) if proposal else []
        table[f"{key}_score"] = (list(scores) + [float("nan")] * n)[:n]
        indices = set(proposal.get("indices", [])) if proposal else set()
        table[f"{key}_candidate"] = table["component"].isin(indices)
        candidates |= indices
    table["candidate"] = table["component"].isin(candidates)
    table["manual"] = table["component"].isin(manual)
    table["excluded"] = table["component"].isin(excluded)
    return table[list(SCORE_COLUMNS)]


# -------------------------------
# Figures (COGNESTIC step 2)
# -------------------------------
def _save_fig(fig, path: Path) -> Path | None:
    try:
        fig.savefig(path, dpi=130)
        return path
    except Exception as exc:
        print(f"  Could not save {path.name}: {exc}")
        return None
    finally:
        plt.close(fig)


def _label_scores_figure(fig, scores, highlight=None, n_label: int = 6, hover: bool = False):
    """
    Make a `plot_scores` figure readable: one tick per component (the index,
    every component when there are few, every 5th otherwise, with minor ticks
    for the rest), the proposed and the ``n_label`` largest |score| bars
    labelled ICAnnn with their value, and, for a live figure, a hover
    annotation naming the bar under the mouse.
    """
    try:
        scores = np.asarray(scores, dtype=float)
        n = len(scores)
        if n == 0 or fig is None:
            return
        axes = [ax for ax in fig.axes if len(ax.patches) >= n]
        if not axes:
            return
        ax = axes[0]
        bars = [patch for patch in ax.patches if hasattr(patch, "get_x")][:n]
        step = 1 if n <= 40 else 5
        ax.set_xticks(np.arange(0, n, step))
        ax.set_xticks(np.arange(n), minor=True)
        ax.tick_params(axis="x", which="major", labelsize=7, rotation=90 if n > 25 else 0)
        ax.tick_params(axis="x", which="minor", length=2)
        ax.set_xlim(-0.8, n - 0.2)
        ax.grid(axis="x", which="both", alpha=0.15)
        order = np.argsort(-np.abs(np.nan_to_num(scores)))
        to_label = set(int(i) for i in (highlight or []))
        to_label |= {int(i) for i in order[:n_label]}
        span = float(np.nanmax(np.abs(scores))) if np.isfinite(scores).any() else 1.0
        previous = None
        for index in sorted(to_label):
            if index >= n or not np.isfinite(scores[index]):
                continue
            value = scores[index]
            lift = 16 if (previous is not None and index - previous <= 1 and np.sign(scores[previous]) == np.sign(value)) else 0
            previous = index if lift == 0 else None  # alternate neighbours
            ax.annotate(f"ICA{index:03d}\n{value:+.2f}", (index, value),
                        xytext=(0, (4 + lift) if value >= 0 else -(4 + lift)), textcoords="offset points",
                        ha="center", va="bottom" if value >= 0 else "top", fontsize=7,
                        color="#b91c1c" if index in set(int(i) for i in (highlight or [])) else "#111827")
        ax.margins(y=0.15)
        if not hover:
            return
        tip = ax.annotate("", xy=(0, 0), xytext=(12, 12), textcoords="offset points",
                          bbox=dict(boxstyle="round", fc="#fffbeb", ec="#92400e"), fontsize=9, zorder=10)
        tip.set_visible(False)

        def _on_move(event):
            if event.inaxes is not ax or event.xdata is None:
                if tip.get_visible():
                    tip.set_visible(False); fig.canvas.draw_idle()
                return
            index = int(round(event.xdata))
            if 0 <= index < n and abs(event.xdata - index) <= 0.5:
                tip.xy = (index, scores[index] if np.isfinite(scores[index]) else 0.0)
                tip.set_text(f"ICA{index:03d}: {scores[index]:+.3f}")
                tip.set_visible(True)
            else:
                tip.set_visible(False)
            fig.canvas.draw_idle()

        fig.canvas.mpl_connect("motion_notify_event", _on_move)
    except Exception as exc:  # cosmetics only
        print(f"  (score labels unavailable: {exc})")


def _save_figures(ica, review_raw, ecg_evoked, proposals: dict, highlight: list[int],
                  figure_dir: Path, prefix: str, settings: dict, keys=None) -> dict:
    """Components, scores, properties of the highlighted components, overlay, ECG sources."""
    figure_dir.mkdir(parents=True, exist_ok=True)
    keys = set(keys or ("components", "scores", "properties", "overlay", "ecg_sources"))
    paths: dict = {}
    if "components" in keys:
        try:
            figs = ica.plot_components(show=False, title=f"{_short_label(prefix)}: ICA components")
            figs = figs if isinstance(figs, (list, tuple)) else [figs]
            paths["components"] = []
            for index, fig in enumerate(figs, start=1):
                saved = _save_fig(fig, figure_dir / f"{prefix}_components-{index}.png")
                if saved:
                    paths["components"].append(str(saved))
        except Exception as exc:
            print(f"  Component figure failed: {exc}")
    if "scores" in keys:
        for key in PROPOSERS:
            proposal = proposals.get(key)
            if not proposal or not proposal.get("scores") or all(np.isnan(proposal["scores"])):
                continue
            try:
                fig = ica.plot_scores(
                    np.asarray(proposal["scores"], dtype=float), exclude=proposal.get("indices", []),
                    title=f"{_short_label(prefix)}: {key.upper()} match scores", show=False,
                )
                _label_scores_figure(fig, proposal["scores"], proposal.get("indices", []))
                saved = _save_fig(fig, figure_dir / f"{prefix}_scores-{key}.png")
                if saved:
                    paths[f"scores_{key}"] = str(saved)
            except Exception as exc:
                print(f"  Score figure ({key}) failed: {exc}")
    if "properties" in keys and highlight:
        limit = settings["review"]["max_properties"]
        paths["properties"] = {}
        for component in highlight[:limit] if limit else highlight:
            try:
                figs = ica.plot_properties(review_raw, picks=[component], show=False, verbose=False)
                fig = figs[0] if isinstance(figs, (list, tuple)) else figs
                saved = _save_fig(fig, figure_dir / f"{prefix}_properties-ICA{component:03d}.png")
                if saved:
                    paths["properties"][f"ICA{component:03d}"] = str(saved)
            except Exception as exc:
                print(f"  Property figure (ICA{component:03d}) failed: {exc}")
    if "overlay" in keys:
        try:
            fig = ica.plot_overlay(review_raw, exclude=highlight, picks="mag", show=False,
                                   title=f"{_short_label(prefix)}: before (red) / after (black) excluding {highlight or 'nothing'}")
            saved = _save_fig(fig, figure_dir / f"{prefix}_overlay.png")
            if saved:
                paths["overlay"] = str(saved)
        except Exception as exc:
            print(f"  Overlay figure failed: {exc}")
    if "ecg_sources" in keys and ecg_evoked is not None:
        try:
            fig = ica.plot_sources(ecg_evoked, show=False, title=f"{_short_label(prefix)}: sources of the ECG-locked average")
            saved = _save_fig(fig, figure_dir / f"{prefix}_ecg_sources.png")
            if saved:
                paths["ecg_sources"] = str(saved)
        except Exception as exc:
            print(f"  ECG-sources figure failed: {exc}")
    return paths


# -------------------------------
# The automatic part of one recording (runs inline or in a worker process)
# -------------------------------
def _automatic_part(fif_path: str, names: list[str], aux: list[str], settings: dict,
                    ica_path: str, scores_path: str, review_path: str, figure_dir: str,
                    prefix: str, manual: list[int], refit: bool, save_plots: bool,
                    tag: str = "") -> dict:
    """
    Fit (or reload) the ICA, compute the proposals and the figures, and write
    the solution and the score table. Returns what the review needs; never
    decides anything.
    """
    from mne.preprocessing import read_ica
    t0 = time.perf_counter()
    raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
    if len(names) < 2:
        raise ValueError(f"only {len(names)} channel(s) left to decompose (all others bad?)")
    if float(raw.times[-1]) < MIN_FIT_S:
        raise ValueError(f"recording too short for an ICA ({raw.times[-1]:.1f} s < {MIN_FIT_S:g} s)")
    print(f"    {tag}loading and filtering ({_fit_band_text(settings)}) {len(names)} channels "
          f"({raw.times[-1] / 60:.1f} min)...", flush=True)
    fit_raw = _load_fit_raw(raw, names, aux, settings)
    raw.close()
    ica_file = Path(ica_path)
    if not refit and ica_file.is_file():
        ica = read_ica(ica_file, verbose=False)
        fitted = False
        print(f"    {tag}ICA solution reloaded from {ica_file.name}.", flush=True)
    else:
        print(f"    {tag}fitting ICA ({settings['fit']['method']}, n_components="
              f"{settings['fit']['n_components']}, decim={settings['fit']['decim']})...", flush=True)
        t_fit = time.perf_counter()
        ica = _fit_ica(fit_raw, names, settings)
        fitted = True
        print(f"    {tag}fitted {ica.n_components_} components in {time.perf_counter() - t_fit:.0f} s.", flush=True)
    total_var, per_component = _explained_variance(ica, fit_raw, names)
    print(f"    {tag}proposals (ECG{', EOG' if aux else ''}"
          f"{', muscle' if settings['muscle']['enabled'] else ''})...", flush=True)
    proposals = _propose(ica, fit_raw, aux, settings)
    candidates = sorted({index for key in PROPOSERS for index in proposals.get(key, {}).get("indices", [])})
    review_raw, review_info = _build_review_raw(fit_raw, settings)
    del fit_raw
    # The review data is kept on disk so the GUI run (or a later --review-all)
    # does not load and filter the whole recording again. The output folder may
    # not exist yet when this runs in the background for the *next* recording.
    try:
        Path(review_path).parent.mkdir(parents=True, exist_ok=True)
        review_raw.save(review_path, overwrite=True, verbose=False)
    except Exception as exc:
        print(f"    {tag}could not save the review data ({exc}).")
    ecg_evoked = _ecg_evoked(ica, review_raw)
    figures = {}
    if save_plots:
        figures = _save_figures(ica, review_raw, ecg_evoked, proposals,
                                sorted(set(candidates) | set(manual)), Path(figure_dir), prefix, settings)
    ica.exclude = []
    ica.save(ica_file, overwrite=True, verbose=False)
    table = _score_table(ica, proposals, per_component, manual, [])
    table.to_csv(scores_path, sep="\t", index=False, float_format="%.4f")
    return {
        "fitted": fitted, "n_components": int(ica.n_components_), "explained_variance": total_var,
        "variance_per_component": per_component, "proposals": proposals, "candidates": candidates,
        "figures": figures, "review_info": review_info, "duration_s": time.perf_counter() - t0,
    }


def _automatic_worker(kwargs: dict, conn) -> None:
    try:
        conn.send({"result": _automatic_part(**kwargs)})
    except Exception as exc:
        try:
            conn.send({"error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
    finally:
        conn.close()


def _start_automatic_process(kwargs: dict):
    """Run the automatic part of the *next* recording while the reviewer works."""
    n_threads = str(max(1, min(8, (os.cpu_count() or 2) // 2)))
    keys = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")
    previous = {key: os.environ.get(key) for key in keys}
    for key in keys:
        os.environ[key] = n_threads
    try:
        ctx = multiprocessing.get_context("spawn")
        parent_conn, child_conn = ctx.Pipe(duplex=False)
        proc = ctx.Process(target=_automatic_worker, name="ica-automatic", daemon=True,
                           args=(dict(kwargs, tag="[next] "), child_conn))
        proc.start()
        child_conn.close()
        return proc, parent_conn
    except Exception as exc:
        print(f"  Could not start the background process ({exc}); fitting inline.")
        return None
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _collect_automatic(worker) -> dict | None:
    proc, conn = worker
    if proc.is_alive():
        print("  Waiting for the background fit of this recording to finish...", flush=True)
    try:
        message = conn.recv()
    except EOFError:
        message = {"error": "the background process ended without a result"}
    proc.join()
    if "error" in message:
        print(f"  Background fit failed ({message['error']}); fitting now.")
        return None
    return message["result"]


# -------------------------------
# Review (GUI)
# -------------------------------
def _apply_browser_drawing_settings(fig, settings: dict) -> None:
    wanted = bool(settings["review"]["antialiasing"])
    try:
        current = bool(getattr(fig.mne, "antialiasing", wanted))
        if current != wanted:
            fig._toggle_antialiasing()
        print(f"  Browser drawing: antialiasing {'on' if wanted else 'off'}, "
              f"OpenGL {'on' if getattr(fig.mne, 'use_opengl', False) else 'off'}.", flush=True)
    except Exception as exc:  # pragma: no cover
        print(f"  (could not apply the browser drawing settings: {exc})")


def _block_browser(fig) -> None:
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


def _open_live_figures(ica, review_raw, ecg_evoked, proposals: dict, candidates: list[int],
                       prefix: str, settings: dict) -> list:
    """The COGNESTIC inspection figures, live (click a topography for its properties)."""
    figures = []

    def keep(fig_or_list):
        items = fig_or_list if isinstance(fig_or_list, (list, tuple)) else [fig_or_list]
        for fig in items:
            try:
                fig.show()
            except Exception:
                pass
            figures.append(fig)

    for key in PROPOSERS:
        proposal = proposals.get(key)
        if not proposal or not proposal.get("scores") or all(np.isnan(proposal["scores"])):
            continue
        try:
            fig = ica.plot_scores(np.asarray(proposal["scores"], dtype=float), exclude=proposal.get("indices", []),
                                  title=f"{_short_label(prefix)}: {key.upper()} match scores (red = proposed; hover a bar for its number)",
                                  show=False)
            _label_scores_figure(fig, proposal["scores"], proposal.get("indices", []), hover=True)
            keep(fig)
        except Exception as exc:
            print(f"  Score figure ({key}) unavailable: {exc}")
    try:
        keep(ica.plot_components(inst=review_raw, show=False, title=f"{_short_label(prefix)}: components (click one for its properties)"))
    except Exception as exc:
        print(f"  Component figure unavailable: {exc}")
    limit = settings["review"]["max_properties"]
    for component in (candidates[:limit] if limit else candidates):
        try:
            keep(ica.plot_properties(review_raw, picks=[component], show=False, verbose=False))
        except Exception as exc:
            print(f"  Properties of ICA{component:03d} unavailable: {exc}")
    if ecg_evoked is not None:
        try:
            keep(ica.plot_sources(ecg_evoked, show=False, title=f"{_short_label(prefix)}: sources of the ECG-locked average"))
        except Exception as exc:
            print(f"  ECG-sources figure unavailable: {exc}")
    if candidates:
        try:
            keep(ica.plot_overlay(review_raw, exclude=candidates, picks="mag", show=False,
                                 title=f"{_short_label(prefix)}: before (red) / after (black) excluding the proposals"))
        except Exception as exc:
            print(f"  Overlay figure unavailable: {exc}")
    return figures


def _close_figures(figures) -> None:
    for fig in figures:
        try:
            plt.close(fig)
        except Exception:
            pass


def _settle_qt() -> None:
    """
    Finish the previous review's Qt clean-up before anything new is created.

    Closed browser windows and figures are deleted by Qt *later*, on the next
    event-loop pass. If the next browser is created first, its own garbage
    collection (mne-qt-browser calls ``gc.collect()`` in ``__init__``) frees
    Python wrappers of Qt objects that are being deleted at the same time;
    on 2026-10-12 that ended a KidLang run with "Windows fatal exception:
    code 0xc0000374" (heap corruption) in ``_init_precompute``. So: run the
    deferred deletions now, then collect, at a point where no Qt call is in
    progress.
    """
    try:
        from qtpy.QtCore import QCoreApplication, QEvent
        app = QCoreApplication.instance()
        if app is not None:
            for _ in range(3):
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
                app.processEvents()
    except Exception:
        pass
    gc.collect()


def _review_components(ica, review_raw, review_info: dict, ecg_evoked, proposals: dict,
                       candidates: list[int], start_exclude: list[int], prefix: str,
                       settings: dict) -> dict:
    """
    Open the inspection figures and MNE's source browser with
    ``start_exclude`` pre-marked; click a component name to toggle it, close
    the browser to decide. Returns the decision.
    """
    print("\n" + "-" * 70)
    print(f"Review: {prefix}")
    print(f"Shown: {_describe_review_data(review_info, settings)}")
    for key in PROPOSERS:
        proposal = proposals.get(key)
        if proposal and proposal.get("indices"):
            scores = proposal.get("scores", [])
            detail = ", ".join(f"ICA{i:03d} ({scores[i]:.2f})" if i < len(scores) else f"ICA{i:03d}"
                               for i in proposal["indices"])
            print(f"  {key.upper()} proposals: {detail}")
    top = (proposals.get("ecg") or {}).get("top") or []
    if top:
        print("  Highest ECG correlations (hints, not proposals): "
              + ", ".join(f"ICA{int(i):03d} ({r:.2f})" for i, r in top))
    print(f"Pre-marked for exclusion: {[f'ICA{i:03d}' for i in start_exclude] or 'none'}")
    print("In the browser: click a component NAME to toggle its exclusion (grey = excluded),")
    print("right-click a name for its properties, arrow keys scroll, close the window to decide.", flush=True)
    print("-" * 70, flush=True)
    backend = "matplotlib"
    try:
        mne.viz.set_browser_backend("qt", verbose=False)
        backend = "qt"
    except Exception:
        mne.viz.set_browser_backend("matplotlib", verbose=False)
    _settle_qt()
    # While the figures and the browser are being built, no garbage collection
    # may touch what already exists (see _settle_qt): freeze the survivors.
    gc.freeze()
    frozen = True
    fig = None
    figures = []
    ica.exclude = list(start_exclude)
    rv = settings["review"]
    try:
        figures = _open_live_figures(ica, review_raw, ecg_evoked, proposals, candidates, prefix, settings)
        if backend == "qt":
            fig = ica.plot_sources(review_raw, start=0.0, stop=rv["window_s"], title=f"Review ICA: {_short_label(prefix)}",
                                   show_scrollbars=True, block=False, show=True, use_opengl=rv["use_opengl"],
                                   precompute=False)
            _apply_browser_drawing_settings(fig, settings)
            gc.unfreeze()
            frozen = False
            _block_browser(fig)
        else:
            ica.plot_sources(review_raw, start=0.0, stop=rv["window_s"], title=f"Review ICA: {_short_label(prefix)}",
                             show_scrollbars=True, block=True)
    finally:
        if frozen:
            gc.unfreeze()
        _close_figures(figures)
        fig = None
        _settle_qt()
    excluded = sorted(int(i) for i in ica.exclude)
    print(f"Decision: excluded {[f'ICA{i:03d}' for i in excluded] or 'nothing'}", flush=True)
    return {"reviewed_at": _ts(), "backend": backend, "pre_marked": sorted(start_exclude),
            "candidates": sorted(candidates), "excluded": excluded, "data_shown": review_info}


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="ICA artefact decomposition of KIT recordings (COGNESTIC recipe) with human review."
    )
    parser.add_argument(
        "--config", "-c",
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument("--overwrite", action="store_true",
                        help="Refit the ICA even when a solution with the same input and settings exists.")
    parser.add_argument("--no-plots", action="store_true", help="Skip the saved figures.")
    parser.add_argument("--no-gui", action="store_true",
                        help="Fit and propose only; exclude nothing (review_status 'pending').")
    parser.add_argument("--review-all", action="store_true",
                        help="Redo the review of recordings already reviewed (starts from the previous decision).")
    parser.add_argument("--reset-review", action="store_true",
                        help="Discard saved reviews; recordings become 'pending' again.")
    parser.add_argument("--save-cleaned", action="store_true",
                        help="Also write <entities>_desc-icaclean_raw.fif (the unfiltered recording with the "
                             "reviewed components removed; large). Stage 7 does not need it.")
    args = parser.parse_args()
    if not args.no_gui and not GUI_AVAILABLE:
        raise SystemExit(
            "Interactive mode needs a desktop session with a Qt binding. Run on a machine with a "
            "display, or pass --no-gui to fit and propose only."
        )
    if not args.no_gui and ("debugpy" in sys.modules or "pydevd" in sys.modules or sys.gettrace() is not None):
        print("=" * 70)
        print("WARNING: running under a debugger; the browsers become several times slower.")
        print("Start the stage with 'Run Without Debugging' (Ctrl+F5) or from a terminal.")
        print("=" * 70, flush=True)
    if not args.no_gui:
        try:
            importlib.import_module("mne_qt_browser")
        except Exception:
            print("WARNING: mne-qt-browser is not installed in this interpreter; MNE's matplotlib "
                  "browser will be used, which is very slow. Install it with 'pip install mne-qt-browser'.",
                  flush=True)

    cfg_path = Path(args.config).expanduser()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with open(cfg_path, "r", encoding="utf-8") as handle:
        CFG = yaml.safe_load(handle) or {}
    print(f"Loaded config from: {cfg_path.resolve()}")
    mne.set_log_level("WARNING")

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
    bids_root = root / proj_cfg["name"]
    print(f"Resolved BIDS root: {bids_root}")

    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])
    selection = BidsSelection.from_config(CFG)
    settings = _ica_settings(CFG)
    save_plots = settings["save_plots"] and not args.no_plots
    save_cleaned = settings["save_cleaned"] or args.save_cleaned

    SRC_ROOT = resolve_kit2fiff_derivative_root(bids_root, CFG)
    if not SRC_ROOT.exists():
        raise FileNotFoundError(f"Source derivatives not found: {SRC_ROOT}")
    current_inputs = current_summary_output_paths(SRC_ROOT, "kit2fiff_summary.csv", "fif_out")

    OUT_ROOT = bids_root / "derivatives" / ICA_STAGE
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    config_save_path = config_copy_dir(OUT_ROOT) / f"config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yml"
    with open(config_save_path, "w", encoding="utf-8") as handle:
        yaml.dump(CFG, handle, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")
    if not settings["enabled"]:
        print("ica.enabled is false; nothing to do.")
        return

    subjects_all = sorted(p.name.replace("sub-", "") for p in SRC_ROOT.glob("sub-*") if p.is_dir())
    subjects = sorted(s for s in (include or subjects_all) if s not in exclude)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    # ---- Plan every recording first, so the automatic part of the next one
    #      can run in a background process while the reviewer works.
    jobs = []
    for sub in subjects:
        sub_src = SRC_ROOT / f"sub-{sub}"
        if not sub_src.exists():
            print(f"No kit2fiff outputs for sub-{sub}; skipping.")
            continue
        fif_files = sorted(
            path for path in sub_src.rglob("*.fif")
            if current_inputs is None or path.resolve() in current_inputs
        )
        for fif_path in fif_files:
            if fif_path.stem.rsplit("-", 1)[-1].isdigit():
                continue  # split parts are read through the base FIF
            ent = parse_bids_entities_from_name(fif_path)
            if not selection.matches(ent):
                continue
            jobs.append((sub, fif_path, ent))
    print(f"Recordings to process: {len(jobs)}")

    summary_csv = OUT_ROOT / "ica_summary.csv"
    summary_rows = _load_summary_rows(summary_csv)
    if summary_rows:
        print(f"Existing summary: {summary_csv} ({len(summary_rows)} rows; rows of the recordings "
              "processed now are replaced, the others are kept)")
    refresher = _ReportRefresher(CFG, cfg_path, Path(__file__).stem)

    prepared = {}  # job index -> what the automatic part needs (computed up front)
    for index, (sub, fif_path, ent) in enumerate(jobs):
        record_path = ica_record_path(bids_root, ent)
        out_dir = record_path.parent
        prefix = build_fif_output_name_from_entities(ent, ICA_DESC)[: -len("_raw.fif")]
        manual = settings["manual_exclude"].get(ent.get("subject", sub), [])
        prepared[index] = {
            "record_path": record_path, "out_dir": out_dir, "prefix": prefix,
            "ica_path": out_dir / f"{prefix}_ica.fif", "scores_path": out_dir / f"{prefix}_scores.tsv",
            "review_path": out_dir / f"{prefix.replace('_desc-ica', '_desc-icareview')}_raw.fif",
            "figure_dir": out_dir / "figures", "cleaned_path": out_dir / f"{prefix.replace('_desc-ica', '_desc-icaclean')}_raw.fif",
            "manual": manual,
        }

    def _automatic_kwargs(index: int, names, aux, refit: bool) -> dict:
        info = prepared[index]
        return dict(
            fif_path=str(jobs[index][1]), names=list(names), aux=list(aux), settings=settings,
            ica_path=str(info["ica_path"]), scores_path=str(info["scores_path"]),
            review_path=str(info["review_path"]), figure_dir=str(info["figure_dir"]),
            prefix=info["prefix"], manual=list(info["manual"]), refit=refit, save_plots=save_plots,
        )

    def _needs_automatic(index: int, identity: dict, bads: list[str]) -> tuple[bool, dict]:
        """(must run the automatic part?, saved record)"""
        info = prepared[index]
        saved = {}
        if info["record_path"].is_file():
            try:
                saved = json.loads(info["record_path"].read_text(encoding="utf-8")) or {}
            except Exception:
                saved = {}
        reusable = (
            bool(saved) and not args.overwrite and info["ica_path"].is_file() and info["scores_path"].is_file()
            and same_identity(saved.get("input"), identity)
            and saved.get("detection_settings") == _detection_settings(settings)
            and sorted(saved.get("bad_channels", {}).get("names", [])) == sorted(bads)
        )
        return (not reusable), saved

    def _refit_needed(index: int, saved: dict, identity: dict, bads: list[str]) -> bool:
        """Must the ICA be fitted again (new components)? Only then is a saved review invalid.

        A change of the ECG/EOG/muscle thresholds recomputes the proposals on
        the same solution and keeps the reviewer's decision (its component
        indices are still the same components).
        """
        info = prepared[index]
        return (args.overwrite or not info["ica_path"].is_file()
                or not same_identity(saved.get("input"), identity)
                or saved.get("fit_settings") != settings["fit"]
                or sorted(saved.get("bad_channels", {}).get("names", [])) != sorted(bads))

    def _recording_inputs(index: int):
        sub, fif_path, ent = jobs[index]
        raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
        bads, bads_status, bads_record = final_bad_channels_for_recording(bids_root, ent, fif_path)
        # The FIF's own info['bads'] are human marks (stage 2 or stage 5 wrote them)
        # and stay out of the decomposition whatever the stage-5 record says.
        bads = sorted({name for name in bads if name in raw.ch_names} | set(raw.info["bads"]))
        picks, names = _fit_picks(raw, bads)
        aux = _aux_channels(raw, settings)
        raw.close()
        return ent, bads, bads_status, bads_record, names, aux

    background = {}  # job index -> (process, connection)
    n_processed = 0
    for index, (sub, fif_path, ent) in enumerate(jobs):
        info = prepared[index]
        record_path, prefix = info["record_path"], info["prefix"]
        info["out_dir"].mkdir(parents=True, exist_ok=True)
        sub_log = OUT_ROOT / f"sub-{sub}" / "ica_log.txt"
        print("\n" + "=" * 70)
        print(f"Recording {index + 1}/{len(jobs)}: {prefix}")
        print("=" * 70)
        print(f"IN : {fif_path}\nOUT: {record_path}")
        row = {
            "timestamp": _ts(), "subject": ent.get("subject", sub), "session": ent.get("session", ""),
            "task": ent.get("task", ""), "run": ent.get("run", ""), "split": ent.get("split", ""),
            "proc": ent.get("proc", ""), "in_fif": str(fif_path), "record_json": str(record_path),
            "ica_fif": str(info["ica_path"]), "scores_tsv": str(info["scores_path"]),
            "manual_exclude": ";".join(str(i) for i in info["manual"]), "cleaned_fif": "",
            "status": "success", "error": "", "mne_version": mne.__version__,
        }
        try:
            ent, bads, bads_status, bads_record, names, aux = _recording_inputs(index)
            identity = file_identity(fif_path)
            if bads_status == "pending_review":
                print("  WARNING: stage 5 has unconfirmed bad-channel candidates for this recording; "
                      "only human-provided bad channels are excluded from the fit.")
            elif bads_status == "no_record":
                print("  NOTE: no stage 5 record; the FIF's own info['bads'] are used.")
            elif bads_status == "stale_input":
                print("  WARNING: the stage 5 record was made on a different version of this FIF.")
            print(f"  Fit channels: {len(names)} gradiometers (bad: {bads or 'none'}; "
                  f"EOG/proxy: {aux or 'none'})")
            row.update({"n_channels_fit": len(names), "bad_channels": ";".join(bads),
                        "bad_channel_status": bads_status})

            needs_auto, saved = _needs_automatic(index, identity, bads)
            refit = needs_auto and _refit_needed(index, saved, identity, bads)
            previous_review = None
            if not args.reset_review and isinstance(saved.get("review"), dict):
                if refit:
                    print("  The ICA is fitted again (new input, fit settings or bad channels): the saved "
                          "review refers to other components and is set aside" +
                          (" (pending until a reviewer confirms the new proposals: --no-gui)." if args.no_gui else "."))
                else:
                    previous_review = saved["review"]
                    if needs_auto:
                        print("  Proposals recomputed on the same solution; the saved review is kept "
                              "(new proposals are put to the reviewer).")
            manual = list(info["manual"])

            # ---- Automatic part: background result, or inline now
            result = None
            if index in background:
                result = _collect_automatic(background.pop(index))
            if needs_auto and result is None:
                print("  Automatic part (" + ("fit, " if refit else "") + "proposals, figures)...")
                result = _automatic_part(**_automatic_kwargs(index, names, aux, refit))
            elif not needs_auto and result is None:
                print("  ICA solution, proposals and figures reused from the existing record "
                      "(same input, settings and bad channels).")
                result = {
                    "fitted": False, "n_components": saved.get("n_components"),
                    "explained_variance": saved.get("explained_variance"),
                    "variance_per_component": saved.get("variance_per_component", []),
                    "proposals": saved.get("proposals", {}), "candidates": saved.get("candidates", []),
                    "figures": saved.get("figures", {}), "review_info": saved.get("review_data"),
                    "duration_s": saved.get("fit_duration_s", 0.0),
                }

            # ---- Start the automatic part of the next recording in the background
            do_review = (not args.no_gui) and (previous_review is None or args.review_all)
            if do_review and index + 1 < len(jobs) and (index + 1) not in background:
                try:
                    ent_n, bads_n, _, _, names_n, aux_n = _recording_inputs(index + 1)
                    identity_n = file_identity(jobs[index + 1][1])
                    needs_n, saved_n = _needs_automatic(index + 1, identity_n, bads_n)
                    if needs_n:
                        refit_n = _refit_needed(index + 1, saved_n, identity_n, bads_n)
                        worker = _start_automatic_process(_automatic_kwargs(index + 1, names_n, aux_n, refit_n))
                        if worker is not None:
                            background[index + 1] = worker
                            print(f"  Background: fitting the next recording ({prepared[index + 1]['prefix']}) "
                                  "while you review this one.")
                except Exception as exc:
                    print(f"  (could not prepare the next recording in the background: {exc})")

            candidates = sorted(set(result["candidates"]))
            proposals = result["proposals"]
            print(f"  Automatic proposals: {[f'ICA{i:03d}' for i in candidates] or 'none'}"
                  + (f"   manual: {[f'ICA{i:03d}' for i in manual]}" if manual else ""))

            # ---- Review
            from mne.preprocessing import read_ica
            ica = read_ica(info["ica_path"], verbose=False)
            review = previous_review
            unseen = []
            if previous_review is not None and not do_review:
                seen = set(previous_review.get("candidates", [])) | set(previous_review.get("excluded", []))
                unseen = [i for i in candidates if i not in seen]
            review_raw = None
            if do_review or (unseen and not args.no_gui):
                review_info = result.get("review_info")
                if info["review_path"].is_file() and review_info:
                    review_raw = mne.io.read_raw_fif(info["review_path"], preload=True, verbose=False)
                else:
                    raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
                    print("  Building the review data (loading and filtering the recording)...", flush=True)
                    fit_raw = _load_fit_raw(raw, names, aux, settings)
                    raw.close()
                    review_raw, review_info = _build_review_raw(fit_raw, settings)
                    del fit_raw
                ecg_evoked = _ecg_evoked(ica, review_raw)
                if do_review:
                    start = sorted(set(candidates) | set(manual))
                    if previous_review is not None:
                        start = sorted(set(previous_review.get("excluded", [])) | set(manual))
                else:
                    print(f"  New proposal(s) since the last review: {[f'ICA{i:03d}' for i in unseen]}; "
                          "opening the review for them.")
                    start = sorted(set(previous_review.get("excluded", [])) | set(unseen) | set(manual))
                decision = _review_components(ica, review_raw, review_info, ecg_evoked, proposals,
                                              candidates, start, prefix, settings)
                review = {
                    "status": "reviewed", **decision,
                    "started_from": "previous_review" if previous_review is not None else "fresh",
                }
                unseen = []
            elif unseen:
                print(f"  NOTE: {len(unseen)} new proposal(s) since the last review are NOT applied until "
                      f"a reviewer sees them (run without --no-gui): {[f'ICA{i:03d}' for i in unseen]}")

            if review is not None and review.get("status") == "reviewed":
                final_exclude = sorted(set(review["excluded"]) | set(manual))
                review_status = "reviewed"
            else:
                final_exclude = sorted(manual)
                review_status = "pending"
                if candidates:
                    print(f"  PENDING REVIEW: {len(candidates)} proposal(s) are NOT applied until a "
                          "reviewer confirms them (run without --no-gui).")
            ica.exclude = list(final_exclude)
            ica.save(info["ica_path"], overwrite=True, verbose=False)

            # Scores table with the decision, final overlay figure
            table = _score_table(ica, proposals, result.get("variance_per_component", []), manual, final_exclude)
            table.to_csv(info["scores_path"], sep="\t", index=False, float_format="%.4f")
            figures = dict(result.get("figures") or {})
            if save_plots and review_status == "reviewed" and review_raw is not None:
                try:
                    info["figure_dir"].mkdir(parents=True, exist_ok=True)
                    fig = ica.plot_overlay(review_raw, exclude=final_exclude, picks="mag", show=False,
                                           title=f"{_short_label(prefix)}: before (red) / after (black) with the reviewed exclusions")
                    saved_fig = _save_fig(fig, info["figure_dir"] / f"{prefix}_overlay-final.png")
                    if saved_fig:
                        figures["overlay_final"] = str(saved_fig)
                except Exception as exc:
                    print(f"  Final overlay figure failed: {exc}")
            if review_raw is not None:
                del review_raw
            if review_status == "reviewed" and info["review_path"].is_file():
                try:
                    info["review_path"].unlink()  # only needed until the review is done
                except OSError:
                    pass

            cleaned_path = ""
            if save_cleaned and review_status == "reviewed":
                try:
                    print("  Writing the cleaned recording (--save-cleaned)...", flush=True)
                    clean = mne.io.read_raw_fif(fif_path, preload=True, verbose=False)
                    clean.info["bads"] = sorted(set(clean.info["bads"]) | set(bads))
                    ica.apply(clean, verbose=False)
                    clean.save(info["cleaned_path"], overwrite=True, verbose=False)
                    cleaned_path = str(info["cleaned_path"])
                    del clean
                except Exception as exc:
                    print(f"  Cleaned recording failed: {exc}")

            record = {
                "stage": ICA_STAGE, "timestamp": _ts(), "input": identity,
                "subject": ent.get("subject", sub),
                "entities": {key: value for key, value in ent.items() if value not in (None, "")},
                "channels_fit": names, "n_channels_fit": len(names),
                "bad_channels": {"names": bads, "status": bads_status,
                                 "record": str(bads_record) if bads_status != "no_record" else ""},
                "eog_channels": aux,
                "fit_settings": settings["fit"], "detection_settings": _detection_settings(settings),
                "n_components": result["n_components"], "explained_variance": result["explained_variance"],
                "variance_per_component": result.get("variance_per_component", []),
                "proposals": proposals, "candidates": candidates, "manual_exclude": manual,
                "unseen_candidates": unseen, "review_status": review_status, "review": review,
                "exclude": final_exclude, "ica_fif": str(info["ica_path"]), "scores_tsv": str(info["scores_path"]),
                "cleaned_fif": cleaned_path, "figures": figures, "fit_duration_s": result.get("duration_s", 0.0),
                "review_data": result.get("review_info"),
                "mne_version": mne.__version__,
            }
            record_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            row.update({
                "fit_duration_s": f"{result.get('duration_s', 0.0):.0f}",
                "n_components": result["n_components"],
                "explained_variance": "" if result["explained_variance"] is None else f"{result['explained_variance']:.3f}",
                **{f"{key}_candidates": ";".join(str(i) for i in proposals.get(key, {}).get("indices", []))
                   for key in PROPOSERS},
                "candidates": ";".join(str(i) for i in candidates),
                "review_status": review_status,
                "excluded": ";".join(str(i) for i in final_exclude), "n_excluded": len(final_exclude),
                "cleaned_fif": cleaned_path,
            })
            print(f"  final exclusions ({review_status}): {[f'ICA{i:03d}' for i in final_exclude] or 'none'}")
        except Exception as exc:
            row["status"] = "error"
            row["error"] = f"{type(exc).__name__}: {exc}"
            print(f"  ERROR: {row['error']}")
        _write_summary(summary_csv, summary_rows, row)
        n_processed += 1
        _append_subject_log(sub_log, [
            f"[{row['timestamp']}] sub={row['subject']} ses={row['session']} run={row['run']} "
            f"split={row['split']} proc={row['proc']}",
            f"  IN   : {fif_path}",
            f"  JSON : {record_path}",
            f"  PROPOSALS: {row.get('candidates', '')}   manual: {row.get('manual_exclude', '')}",
            f"  REVIEW   : {row.get('review_status', '')}   EXCLUDED: {row.get('excluded', '')}",
            f"  STATUS: {row['status']}{'  ERR: ' + row['error'] if row['error'] else ''}",
            "",
        ])
        refresher.request()

    for worker in background.values():  # a run that stopped early
        proc, conn = worker
        try:
            conn.close()
            proc.terminate()
        except Exception:
            pass
    if not summary_csv.is_file():
        _write_summary(summary_csv, summary_rows)
    print(f"\nSummary table: {summary_csv} ({len(summary_rows)} rows, {n_processed} recording(s) processed in this run)")
    refresher.finish()
    print("Done.")


if __name__ == "__main__":
    # Exit diagnostics (2026-10-12): interactive runs have ended silently with
    # exit code 1 while opening the next review. Every way the process can end
    # is logged to %TEMP%/6-kit_ica_exit_diagnostic_<timestamp>.log (the path
    # is printed first); send that file when a run stops without a message.
    if "--no-gui" not in sys.argv[1:] and "-h" not in sys.argv[1:] and "--help" not in sys.argv[1:]:
        try:
            from pipeline.mne_pipelines.kit_general_pipelines.diagnose_exit import install_exit_diagnostics
            install_exit_diagnostics(Path(__file__).stem, note=f"argv={sys.argv[1:]}", dump_interval=5.0)
        except Exception as exc:  # pragma: no cover
            print(f"[exit diagnostics] not installed: {exc}")
    try:
        main()
    except SystemExit as exc:
        if exc.code not in (None, 0):
            import traceback
            print(f"[exit diagnostics] SystemExit({exc.code!r}) reached the top level:", flush=True)
            traceback.print_exc()
        raise
