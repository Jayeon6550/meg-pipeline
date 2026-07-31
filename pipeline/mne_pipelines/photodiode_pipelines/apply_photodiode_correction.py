#!/usr/bin/env python3
"""
Apply the display-latency correction to MEG events before epoching.

WHY THIS EXISTS
---------------
A trigger in the .con file marks when PsychToolbox *asked* for a frame, not when
the participant *saw* it. Epoching on the raw trigger therefore time-locks every
evoked response to an event that had not happened yet. The correction below moves
each event to the measured photon arrival time.

The photodiode characterisation of 27-07-2026 (see
docs/source/2-meg-kit-system/8-display-and-trigger-timing.rst) measured:

    trigger -> stimulus monitor     +4.4 ms   (stable, sd 0.49 ms)
    trigger -> projector           +11.6 ms   (varies +/- 3 ms between sessions)

TWO MODES, AND THEY ARE NOT EQUIVALENT
--------------------------------------
`measured` uses a photodiode recorded alongside the data and corrects every trial
individually. It is immune to session-to-session drift, to projector warm-up, and
to dropped frames. Use it.

`constant` adds a fixed offset. It is a fallback for data already acquired
without a photodiode. The projector lag was measured at 8.5, 7.0 and 5.5 ms on
three separate occasions and drifted within a single session, so a constant
carries several milliseconds of irreducible error. That is acceptable at frame
resolution and not acceptable if you are making claims about latencies finer than
about 10 ms.

USAGE
-----
    from apply_photodiode_correction import correct_events

    events = mne.find_events(raw, stim_channel='MISC 001')

    # preferred: a photodiode was recorded
    events, report = correct_events(events, raw, photodiode='MISC 010')

    # fallback: no photodiode in this recording
    events, report = correct_events(events, raw, offset_ms=PROJECTOR_MS)

    print(report)
    epochs = mne.Epochs(raw, events, tmin=-0.2, tmax=0.8, baseline=(None, 0))
"""
from __future__ import annotations

import numpy as np

__all__ = [
    "STIM_MONITOR_MS", "PROJECTOR_MS",
    "photodiode_onsets", "correct_events",
]

# Measured 27-07-2026, n = 1000 trials each. See the docs page for uncertainties.
STIM_MONITOR_MS = 4.4
PROJECTOR_MS = 11.6

# Beyond this, a trigger and a photodiode transition are not the same event.
DEFAULT_MAX_LAG_MS = 60.0


def photodiode_onsets(raw, channel, frac=0.5, refractory_s=0.10):
    """Sample indices where the photodiode channel crosses `frac` of its range.

    Threshold is referenced to the channel's own 1st and 99th percentiles rather
    than min/max, so a single noise spike cannot move it.

    A word on `frac`: this is only meaningful if the channel is NOT clipped. If
    the plateau has collapsed onto one ADC code, 50 percent of the observed range
    is not 50 percent of the real signal and the onsets will be biased. Check
    with check_acquisition.py before trusting the output.
    """
    x = raw.get_data(picks=[channel])[0].astype(float)
    lo, hi = np.percentile(x, [1, 99])
    span = hi - lo
    if span <= 0:
        raise ValueError(f"channel {channel!r} is flat; is it the right channel?")
    above = x > lo + frac * span
    cand = np.flatnonzero(above[1:] & ~above[:-1]) + 1
    if cand.size == 0:
        return cand
    refr = refractory_s * raw.info["sfreq"]
    keep = [cand[0]]
    for i in cand[1:]:
        if i - keep[-1] > refr:
            keep.append(i)
    return np.asarray(keep, dtype=int)


def correct_events(events, raw, photodiode=None, offset_ms=None,
                   max_lag_ms=DEFAULT_MAX_LAG_MS, verbose=True):
    """Move each event to the moment the stimulus actually appeared.

    Exactly one of `photodiode` (per-trial, preferred) or `offset_ms` (constant,
    fallback) must be given.

    Returns
    -------
    corrected : ndarray, same shape as `events`
        Only column 0 changes. Events that could not be matched to a photodiode
        transition are DROPPED in measured mode, because silently leaving them
        uncorrected would mix two different time bases in one Epochs object.
    report : str
    """
    if (photodiode is None) == (offset_ms is None):
        raise ValueError("give exactly one of photodiode= or offset_ms=")

    events = np.asarray(events)
    sfreq = raw.info["sfreq"]
    out = events.copy()
    lines = []

    if offset_ms is not None:
        shift = int(round(offset_ms / 1000.0 * sfreq))
        out[:, 0] += shift
        lines.append("mode           : CONSTANT offset (fallback)")
        lines.append(f"offset applied : {offset_ms:+.2f} ms "
                     f"= {shift:+d} samples at {sfreq:g} Hz")
        if abs(offset_ms / 1000.0 * sfreq - shift) > 0.1:
            lines.append(f"  NOTE rounded to the sample grid; residual "
                         f"{offset_ms - shift / sfreq * 1000:+.2f} ms")
        lines.append(f"events         : {len(out)} shifted, none dropped")
        lines.append("")
        lines.append("A constant cannot track projector drift or dropped frames.")
        lines.append("Record a photodiode in future sessions and use measured mode.")
    else:
        onsets = photodiode_onsets(raw, photodiode)
        max_lag = max_lag_ms / 1000.0 * sfreq
        keep, lags = [], []
        for k, ev in enumerate(events):
            later = onsets[onsets >= ev[0]]
            if later.size and (later[0] - ev[0]) <= max_lag:
                out[k, 0] = later[0]
                lags.append((later[0] - ev[0]) / sfreq * 1000.0)
                keep.append(k)
        out = out[keep]
        lags = np.asarray(lags)
        n_drop = len(events) - len(keep)
        lines.append("mode           : MEASURED per-trial (preferred)")
        lines.append(f"photodiode     : {photodiode}")
        lines.append(f"transitions    : {onsets.size} found")
        lines.append(f"events         : {len(events)} in, {len(keep)} corrected, "
                     f"{n_drop} dropped")
        if lags.size:
            lines.append(f"measured lag   : mean {lags.mean():+.2f} ms, "
                         f"sd {lags.std(ddof=1):.2f}, "
                         f"range [{lags.min():+.1f}, {lags.max():+.1f}]")
            if lags.std(ddof=1) > 3.0:
                lines.append("  WARNING lag sd above 3 ms. Check for dropped "
                             "frames or a clipped photodiode channel.")
            drift = (np.mean(lags[-len(lags) // 4:]) -
                     np.mean(lags[:len(lags) // 4])) if lags.size >= 8 else 0.0
            if abs(drift) > 2.0:
                lines.append(f"  WARNING lag drifted {drift:+.2f} ms from the "
                             f"first quarter of the session to the last.")
        if n_drop:
            lines.append(f"  {n_drop} event(s) had no photodiode transition "
                         f"within {max_lag_ms:g} ms and were dropped rather than "
                         f"left on the uncorrected time base.")

    report = "\n".join(lines)
    if verbose:
        print(report)
    return out, report


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("raw", help=".con or .fif file")
    ap.add_argument("--trigger", default="MISC 001", help="trigger channel")
    ap.add_argument("--photodiode", default=None,
                    help="photodiode channel, e.g. 'MISC 010' for the projector")
    ap.add_argument("--offset-ms", type=float, default=None,
                    help=f"constant fallback, e.g. {PROJECTOR_MS} for the projector")
    args = ap.parse_args()

    import mne
    if args.raw.endswith(".con"):
        raw = mne.io.read_raw_kit(args.raw, preload=False, verbose="error")
    else:
        raw = mne.io.read_raw_fif(args.raw, preload=False, verbose="error")

    x = raw.get_data(picks=[args.trigger])[0]
    lo, hi = np.percentile(x, [1, 99])
    ab = x > lo + 0.5 * (hi - lo)
    idx = np.flatnonzero(ab[1:] & ~ab[:-1]) + 1
    events = np.column_stack([idx, np.zeros_like(idx), np.ones_like(idx)])
    print(f"{len(events)} triggers on {args.trigger}\n")
    correct_events(events, raw, photodiode=args.photodiode,
                   offset_ms=args.offset_ms)
