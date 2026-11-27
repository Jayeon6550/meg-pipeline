#!/usr/bin/env python3
"""
apply_correction.py  --  shift MEG trigger events to when the participant
actually saw the stimulus (the projector), for epoching.

The projector photodiode is the ground truth of stimulus visibility. The MEG
trigger on channel 224 fires BEFORE the projector shows the frame, by a
measured, stable amount:

    trigger 224  ->  projector (participant sees it)  :  +8.36 ms
    trigger 224  ->  stimulus monitor                 :  +2.05 ms
    stimulus monitor -> projector                     :  +6.31 ms

Because both onsets were jitter-free and did not drift across the session, a
CONSTANT shift is accurate. Use PROJECTOR_MS for the number that matters
(participant perception).

Typical use in a pipeline:

    import mne
    from apply_correction import correct_events, PROJECTOR_MS

    raw = mne.io.read_raw_kit("sub-XX_task.con", preload=True)
    events = mne.find_events(raw, stim_channel="MISC 001")   # trigger 224
    events = correct_events(events, raw.info["sfreq"], PROJECTOR_MS)
    epochs = mne.Epochs(raw, events, tmin=-0.2, tmax=0.8, baseline=(None, 0))

If a projector photodiode was recorded ALONGSIDE the data (recommended for real
sessions), prefer measured per-trial correction with `correct_events_photodiode`,
which is immune to any future drift or projector change.
"""
from __future__ import annotations
import numpy as np

# Measured 2026-07 from sub-photodiode_01/02, low-sensitivity channel, n=1000 each.
PROJECTOR_MS = 8.36      # trigger 224 -> participant sees stimulus (USE THIS)
STIMULUS_MS = 2.05       # trigger 224 -> stimulus monitor
STIM_TO_PROJECTOR_MS = 6.31   # stimulus monitor photodiode -> projector


def correct_events(events, sfreq, offset_ms=PROJECTOR_MS, verbose=True):
    """Return a copy of `events` with sample column shifted later by offset_ms."""
    events = np.asarray(events).copy()
    shift = int(round(offset_ms / 1000.0 * sfreq))
    events[:, 0] += shift
    if verbose:
        resid = offset_ms - shift / sfreq * 1000.0
        print(f"[apply_correction] shifted {len(events)} events by "
              f"{offset_ms:+.2f} ms = {shift:+d} samples at {sfreq:g} Hz"
              + (f"  (residual {resid:+.2f} ms from sample grid)"
                 if abs(resid) > 0.05 else ""))
    return events


def correct_events_photodiode(events, raw, photodiode_ch, sfreq=None,
                              frac=0.5, max_lag_ms=60.0, verbose=True):
    """Per-trial correction: snap each event to the next photodiode onset.

    Preferred when a projector photodiode is recorded with the data. Immune to
    drift, warm-up and dropped frames. Events with no photodiode onset within
    max_lag_ms are dropped rather than left on the trigger time base.
    """
    if sfreq is None:
        sfreq = raw.info["sfreq"]
    x = raw.get_data(picks=[photodiode_ch])[0].astype(float)
    lo, hi = np.percentile(x, [1, 99])
    if hi - lo < 1e-6:
        raise ValueError(f"channel {photodiode_ch!r} looks flat")
    above = x > lo + frac * (hi - lo)
    onsets = np.flatnonzero(above[1:] & ~above[:-1]) + 1
    max_lag = max_lag_ms / 1000.0 * sfreq
    out, lags = [], []
    for ev in np.asarray(events):
        later = onsets[onsets >= ev[0]]
        if later.size and (later[0] - ev[0]) <= max_lag:
            e = ev.copy(); e[0] = later[0]; out.append(e)
            lags.append((later[0] - ev[0]) / sfreq * 1000.0)
    out = np.array(out)
    if verbose:
        lags = np.asarray(lags)
        print(f"[apply_correction] per-trial: {len(out)}/{len(events)} events "
              f"snapped to {photodiode_ch}; dropped {len(events)-len(out)}")
        if lags.size:
            print(f"                   measured lag mean {lags.mean():+.2f} ms, "
                  f"sd {lags.std(ddof=1):.2f}")
    return out


if __name__ == "__main__":
    import argparse, mne
    ap = argparse.ArgumentParser(description="Shift KIT trigger events to projector time.")
    ap.add_argument("con")
    ap.add_argument("--trigger", default="MISC 001", help="trigger channel (224)")
    ap.add_argument("--photodiode", default=None,
                    help="projector photodiode channel for per-trial mode, e.g. 'MISC 010'")
    ap.add_argument("--offset-ms", type=float, default=PROJECTOR_MS)
    args = ap.parse_args()
    raw = mne.io.read_raw_kit(args.con, preload=(args.photodiode is not None),
                              verbose="error")
    x = raw.get_data(picks=[args.trigger])[0]
    lo, hi = np.percentile(x, [1, 99]); ab = x > lo + 0.5 * (hi - lo)
    idx = np.flatnonzero(ab[1:] & ~ab[:-1]) + 1
    ev = np.column_stack([idx, np.zeros_like(idx), np.ones_like(idx)])
    print(f"{len(ev)} trigger events on {args.trigger}")
    if args.photodiode:
        correct_events_photodiode(ev, raw, args.photodiode)
    else:
        correct_events(ev, raw.info["sfreq"], args.offset_ms)
