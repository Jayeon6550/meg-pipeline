"""Fill onset/sample in an events.tsv from the KIT recording.

The stimulus computer writes ``onset`` and ``sample`` as ``n/a`` because it
cannot know the MEG file's first sample.  This script detects the trigger
pulses in the recording (KIT 224-231 = MNE ``MISC 001``-``MISC 008``), checks
that their order matches the logged events exactly, and writes a copy of the
events table with ``onset`` (s from the first sample) and ``sample`` filled.
If the table has a ``trigger_delay`` column (seconds from the true event to
its pulse, measured on the stimulus computer), it is subtracted:
``onset = pulse time - trigger_delay``.

Usage (from the repository root, lab environment active):

    python experiments/psychtoolbox/auditory_two_tones/fill_events_onsets.py \
        --events  .../meg/sub-P01_ses-01_task-twotones_run-01_events.tsv \
        --raw     .../sub-P01_ses-01_task-twotones_run-01_meg.con \
        --out     <BIDS>/sub-P01/ses-01/meg/sub-P01_ses-01_task-twotones_run-01_events.tsv

``--raw`` accepts a KIT ``.con``/``.sqd`` file or a ``.fif`` that still holds
the ``MISC 00x`` trigger channels.  The run is refused (nothing written) if
the recorded pulse sequence differs from the log; the message names the first
mismatch.  Onsets mark trigger (scan-out) time: add the measured projector
lag (about +8.36 ms, see "Display and trigger timing") when epoching.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

KIT_TO_MNE = {224 + k: f"MISC {k + 1:03d}" for k in range(8)}
MAX_DIFF_WARN_MS = 2.0


def _lab_detector():
    """Return the lab's pulse detector (same one the sanity check uses)."""
    repo_root = Path(__file__).resolve().parents[3]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    try:
        from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
            detect_pulses_on_channel,
        )
        return detect_pulses_on_channel
    except Exception:  # pragma: no cover - fallback outside the lab repo
        return None


def _simple_detector(raw, ch_name, min_distance_ms=6.0):
    """Rising edges above half of the channel's robust range."""
    x = raw.get_data(picks=[ch_name], reject_by_annotation="omit")[0]
    lo, hi = np.percentile(x, 1), np.max(x)
    if hi - lo <= 0:
        return np.array([], int), None, None, []
    above = x > lo + 0.5 * (hi - lo)
    starts = np.flatnonzero(above[1:] & ~above[:-1]) + 1
    gap = max(1, int(round(min_distance_ms / 1000 * raw.info["sfreq"])))
    keep = []
    for s in starts:
        if not keep or s - keep[-1] >= gap:
            keep.append(s)
    return np.asarray(keep, int), None, None, []


def detect_events(raw, channels, detector=None):
    """Return (sample, kit_channel) pairs sorted by time.

    Samples index the data array, i.e. 0 is the first sample of the file.
    """
    detector = detector or _lab_detector() or _simple_detector
    found = []
    for ch in channels:
        name = KIT_TO_MNE[ch]
        if name not in raw.ch_names:
            raise ValueError(f"Trigger channel {name} (KIT {ch}) not in recording.")
        pulses = detector(raw, name)[0]
        found += [(int(s), ch) for s in pulses]
    found.sort()
    return found


def fill_onsets(events: pd.DataFrame, recorded, sfreq: float):
    """Return (filled table, report).  Raises ValueError on any mismatch."""
    events = events.copy()
    emitted = events["hardware_emitted"].astype(str).str.strip() == "1"
    expected = events.loc[emitted, "value"].astype(int).to_list()
    got = [ch for _, ch in recorded]
    if got != expected:
        n = min(len(got), len(expected))
        first = next((i for i in range(n) if got[i] != expected[i]), n)
        raise ValueError(
            f"Recorded trigger sequence does not match the log: {len(got)} "
            f"recorded vs {len(expected)} logged pulses; first difference at "
            f"event {first} (logged {expected[first:first + 3]}, recorded "
            f"{got[first:first + 3]}). Counts recorded "
            f"{pd.Series(got).value_counts().to_dict()}, logged "
            f"{pd.Series(expected).value_counts().to_dict()}.")
    samples = np.array([s for s, _ in recorded], float)
    pulse_times = samples / sfreq
    idx = events.index[emitted]
    if "trigger_delay" in events.columns:
        delay = pd.to_numeric(events.loc[idx, "trigger_delay"], errors="coerce")
        delay = delay.fillna(0.0).to_numpy()
    else:
        delay = np.zeros(len(idx))
    onsets = pulse_times - delay
    events.loc[idx, "onset"] = [f"{v:.6f}" for v in onsets]
    events.loc[idx, "sample"] = [str(int(round(v * sfreq))) for v in onsets]

    # Cross-check against the stimulus computer's flip clock.
    logged = pd.to_numeric(events.loc[idx, "onset_from_run_start"], errors="coerce")
    rec_rel = pulse_times - pulse_times[0]
    diff_ms = 1000 * (rec_rel - (logged.to_numpy() - logged.to_numpy()[0]))
    report = {
        "n_events": int(len(idx)),
        "max_abs_diff_ms": float(np.nanmax(np.abs(diff_ms))) if len(idx) else 0.0,
        "median_diff_ms": float(np.nanmedian(diff_ms)) if len(idx) else 0.0,
        "n_not_emitted": int((~emitted).sum()),
    }
    return events, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True, type=Path)
    ap.add_argument("--raw", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)

    import mne
    if args.raw.suffix.lower() in (".con", ".sqd"):
        raw = mne.io.read_raw_kit(args.raw, preload=False, verbose="ERROR")
    else:
        raw = mne.io.read_raw(args.raw, preload=False, verbose="ERROR")
    events = pd.read_csv(args.events, sep="\t", dtype=str, keep_default_na=False)
    channels = sorted(set(events["value"].astype(int)))
    recorded = detect_events(raw, channels)
    filled, report = fill_onsets(events, recorded, raw.info["sfreq"])
    if args.out.resolve() == args.events.resolve():
        raise SystemExit("--out must differ from --events (keep the original log).")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    filled.to_csv(args.out, sep="\t", index=False)
    print(f"Filled {report['n_events']} events -> {args.out}")
    print(f"Recorded vs logged timing: max |diff| {report['max_abs_diff_ms']:.2f} ms, "
          f"median {report['median_diff_ms']:.2f} ms")
    if report["max_abs_diff_ms"] > MAX_DIFF_WARN_MS:
        print(f"WARNING: timing differs by more than {MAX_DIFF_WARN_MS} ms; "
              "inspect the trigger channels before analysis.")
    if report["n_not_emitted"]:
        print(f"Note: {report['n_not_emitted']} logged events had no hardware "
              "trigger (rehearsal) and stay n/a.")


if __name__ == "__main__":
    main()
