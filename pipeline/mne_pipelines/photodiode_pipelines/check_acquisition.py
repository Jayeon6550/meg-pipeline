#!/usr/bin/env python3
"""
Pre-flight / post-flight acceptance check for a photodiode .con recording.

Run this on the FIRST short test recording, before committing to 1000 trials.
It answers the only three questions that can silently ruin the session:

  1. Is anything clipping?        A clipped plateau cannot be normalised later,
                                  and that is what caused the 15.3 ms width
                                  mismatch in the 27-07-2026 data.
  2. Do the pulse widths match?   Every channel fed the same 1 s command must
                                  report 1000 ms. A channel reporting 1013 ms is
                                  thresholding at a different point on its ramp.
  3. Is the trial count right?    Trigger count and photodiode transition count.

Usage:
    python check_acquisition.py path/to/recording.con
    python check_acquisition.py path/to/recording.con --expect-trials 20
"""
from __future__ import annotations

import argparse
import sys

import numpy as np

NOMINAL_WIDTH_MS = 1000.0
WIDTH_TOL_MS = 3.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("con")
    ap.add_argument("--expect-trials", type=int, default=None)
    args = ap.parse_args()

    import mne
    raw = mne.io.read_raw_kit(args.con, preload=False, verbose="error")
    sf = float(raw.info["sfreq"])
    types = raw.get_channel_types()
    aux = [i for i, t in enumerate(types) if t == "misc"]
    n = raw.n_times
    print(f"file      {args.con}")
    print(f"sfreq     {sf:g} Hz   duration {n / sf:.1f} s")
    print(f"timing resolution {1000.0 / sf:g} ms\n")

    data = raw.get_data(picks=aux)
    verdicts = []

    print(f"{'ch':>4s} {'name':<10s} {'kind':<12s} {'min':>7s} {'max':>7s} "
          f"{'codes':>6s} {'sat':>6s} {'edges':>6s} {'width_ms':>9s} {'verdict':<26s}")
    active, counts = [], {}
    for j, i in enumerate(aux):
        x = data[j]
        if np.ptp(x) < 0.5:
            continue
        active.append(i)

        # A square wave's percentiles ARE its two levels, so reference the
        # threshold to them. A channel that rests at one value with rare pulses
        # has its percentiles sitting on the noise, so reference the resting
        # level instead; otherwise every wiggle counts as an edge.
        rng = x.max() - x.min()
        rest = float((np.abs(x - np.median(x)) < 0.10 * rng).mean())
        square = rest <= 0.75
        if square:
            lo, hi = np.percentile(x, [1, 99])
        else:
            lo, hi = float(np.median(x)), float(x.max())
        thr = lo + 0.5 * (hi - lo)

        top = x[x > lo + 0.9 * (hi - lo)]
        sat = float(np.isclose(top, x.max(), rtol=0, atol=1e-9).mean()) if top.size else 0.0
        codes = int(np.unique(top).size)

        ab = x > thr
        r = np.flatnonzero(ab[1:] & ~ab[:-1]) + 1
        f = np.flatnonzero(~ab[1:] & ab[:-1]) + 1
        if f.size and r.size and f[0] < r[0]:
            f = f[1:]
        k = min(r.size, f.size)
        w = (f[:k] - r[:k]) / sf * 1000.0 if k else np.array([])
        wmed = float(np.median(w)) if w.size else float("nan")

        msgs = []
        if square:
            counts[i] = r.size
            if sat > 0.9:
                msgs.append("CLIPPED")
                verdicts.append(f"ch {i} is clipped (plateau on {codes} code(s)) "
                                f"-> widen the input range")
            if w.size and abs(wmed - NOMINAL_WIDTH_MS) > WIDTH_TOL_MS:
                msgs.append(f"WIDTH {wmed - NOMINAL_WIDTH_MS:+.1f}")
                verdicts.append(f"ch {i} reports a {wmed:.1f} ms pulse for a "
                                f"{NOMINAL_WIDTH_MS:.0f} ms command -> mis-thresholded")
        else:
            msgs.append(f"marker, {r.size} pulse(s)")
        print(f"{i:>4d} {raw.ch_names[i]:<10s} "
              f"{('square' if square else 'marker'):<12s} {x.min():7.3f} {x.max():7.3f} "
              f"{codes:6d} {sat:6.3f} {r.size:6d} {wmed:9.2f} "
              f"{('  '.join(msgs) if msgs else 'ok'):<26s}")

    print(f"\nsquare-wave channels: {sorted(counts)}   "
          f"marker channels: {sorted(set(active) - set(counts))}")
    if len(set(counts.values())) > 1:
        print(f"edge counts: {counts}")
        print("  (photodiodes carry one extra: the single-frame start flash)")
    if args.expect_trials:
        for i, c in counts.items():
            if c not in (args.expect_trials, args.expect_trials + 1):
                verdicts.append(f"ch {i} has {c} edges, expected "
                                f"{args.expect_trials} or {args.expect_trials + 1}")

    # The comparison that actually matters: do the square channels agree on width?
    if len(counts) > 1:
        ws = {}
        for j, i in enumerate(aux):
            if i not in counts:
                continue
            x = data[j]
            lo, hi = np.percentile(x, [1, 99])
            ab = x > lo + 0.5 * (hi - lo)
            r = np.flatnonzero(ab[1:] & ~ab[:-1]) + 1
            f = np.flatnonzero(~ab[1:] & ab[:-1]) + 1
            if f.size and r.size and f[0] < r[0]:
                f = f[1:]
            k = min(r.size, f.size)
            ws[i] = float(np.median((f[:k] - r[:k]) / sf * 1000.0))
        spread = max(ws.values()) - min(ws.values())
        print(f"\npulse-width spread across square channels: {spread:.2f} ms")
        if spread > WIDTH_TOL_MS:
            verdicts.append(f"channels disagree on pulse width by {spread:.1f} ms -> "
                            f"they are not thresholding at the same point on their ramps, "
                            f"so their lags are biased in opposite directions")

    print()
    if verdicts:
        print("FAIL")
        for v in verdicts:
            print("  -", v)
        print("\nDo not run the full session until these are fixed. Widen the input")
        print("range until 'codes' is in the hundreds and 'sat' is near zero; then")
        print("every channel should report a width of 1000 ms.")
        sys.exit(1)
    print("PASS: nothing clipped, widths match the 1 s command, counts consistent.")
    print("Safe to run the full session.")


if __name__ == "__main__":
    main()
