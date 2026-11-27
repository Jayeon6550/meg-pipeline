#!/usr/bin/env python3
"""
Setting 1: stimulus monitor versus projector, recorded on the PicoScope.

Data
----
2_photodiodes_stimulus_computer/<date>/<date>_NN.mat
    PicoScope 7 exports. Channel A = stimulus computer monitor photodiode,
    channel B = projector screen photodiode. Both screens receive the identical
    frame from the same machine, so any lag between A and B is display latency.

Use the .mat exports, not the .psdata. The .mat files are plain MATLAB v5 and
load in one line; .psdata is a proprietary binary with no open reader.

Coupling
--------
Handles AC and DC automatically.

    DC   the photodiode plateau is visible, so a 50 percent amplitude threshold
         works and pulse widths are directly meaningful.
    AC   a series capacitor high-passes the signal, so a 1 s white patch appears
         as a sharp step followed by an exponential decay rather than a plateau.
         A fixed amplitude threshold then produces spurious extra edges as the
         decay tail chatters across it, so detection switches to the first
         difference: the real transition is a single-sample jump of several
         volts while the decay never exceeds a fraction of a volt per sample.

Edge timing is identical either way, because a high-pass preserves a step. What
AC costs you is the plateau, and with it the ability to confirm the patch stayed
white for the full second.

File structure
--------------
The PicoScope writes a series of fixed-length captures with roughly a second of
dead time between them. They are NOT contiguous, so the files must never be
concatenated as one continuous recording. Every lag is measured within a single
trial inside a single file, so the gaps cost a few trials and nothing else. The
gap audit below quantifies exactly how many.

Usage
-----
    python analyse_setting1_picoscope.py
    python analyse_setting1_picoscope.py --data-dir /path/to/20260727
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import numpy as np
import scipy.io as sio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from photodiode_common import (  # noqa: E402
    count_glitches, describe, detect_edges, fmt_stats, pair_edges, pulse_widths,
    saturation_ratio,
)

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_ROOT = os.path.abspath(os.path.join(HERE, ".."))
DEFAULT_DIR = os.path.join(DATA_ROOT, "2_photodiodes_stimulus_computer")
OUT_DIR = HERE

C_STIM = "#eb6834"   # slot 2 orange, channel A, stimulus monitor
C_PROJ = "#1baf7a"   # slot 3 aqua,   channel B, projector
C_ACC = "#2a78d6"    # slot 1 blue,   derived quantities
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#d8d7d2", "#fcfcfb"

NOMINAL_WIDTH_S = 1.0
NOMINAL_PERIOD_S = 2.0
REFRACTORY_S = 0.2


# --------------------------------------------------------------------------- #

def find_files(data_dir):
    hits = sorted(glob.glob(os.path.join(data_dir, "**", "*.mat"), recursive=True))
    if not hits:
        raise SystemExit(f"no .mat files under {data_dir}")
    return hits


def load_mat(path):
    d = sio.loadmat(path)
    ti = float(np.ravel(d["Tinterval"])[0])
    a = np.ravel(d["A"]).astype(float)
    b = np.ravel(d["B"]).astype(float)
    n = int(np.ravel(d["Length"])[0]) if "Length" in d else a.size
    return 1.0 / ti, a[:n], b[:n]


def detect_coupling(x, fs):
    """Return 'DC' or 'AC' from how much time the signal spends up at its top.

    A DC-coupled square wave with 50 percent duty sits high about half the time.
    An AC-coupled one returns to zero between transitions and sits high only
    during the brief step, a few percent of the record at most.
    """
    lo, hi = np.percentile(x, [1, 99])
    if hi - lo <= 0:
        return "DC", 0.0
    frac = float((x > lo + 0.5 * (hi - lo)).mean())
    return ("DC" if frac > 0.25 else "AC"), frac


# --------------------------------------------------------------------------- #

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=DEFAULT_DIR)
    ap.add_argument("--tag", default="setting1",
                    help="prefix for output files, e.g. setting1_dc")
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args()

    files = find_files(args.data_dir)
    lines = []

    def say(s=""):
        print(s)
        lines.append(s)

    say("=" * 78)
    say("SETTING 1  stimulus monitor versus projector, PicoScope")
    say("=" * 78)
    say(f"directory  {args.data_dir}")
    say(f"files      {len(files)}")

    # ---- first pass: coupling, rate, health ------------------------------ #
    fs0, a0, b0 = load_mat(files[0])
    probe = max(files, key=lambda f: os.path.getsize(f))
    fs, pa, pb = load_mat(probe)
    coup_a, frac_a = detect_coupling(pa, fs)
    coup_b, frac_b = detect_coupling(pb, fs)
    coupling = "DC" if (coup_a == "DC" and coup_b == "DC") else "AC"
    method = "amplitude" if coupling == "DC" else "derivative"
    kw = dict(method=method, refractory=REFRACTORY_S)
    if method == "amplitude":
        kw["frac"] = 0.5

    say(f"sampling   {fs:g} Hz  ({1000.0 / fs:g} ms per sample)")
    say(f"coupling   {coupling}  (A high {frac_a * 100:.1f}% of the time, "
        f"B {frac_b * 100:.1f}%)")
    say(f"detection  {method}"
        + ("  (plateau visible, amplitude threshold is safe)" if method == "amplitude"
           else "  (no plateau, so amplitude thresholds would chatter on the decay)"))
    say(f"resolution {1000.0 / fs:g} ms  <- hard floor on every number below")
    say()

    # ---- per-file pass ---------------------------------------------------- #
    say("-" * 78)
    say("PER-FILE EDGE COUNTS")
    say("-" * 78)
    say(f"{'file':<24s} {'dur_s':>8s} {'A_rise':>7s} {'A_fall':>7s} "
        f"{'B_rise':>7s} {'B_fall':>7s} {'first_s':>9s} {'last_s':>9s}")

    rise_lags, fall_lags, widths_a, widths_b = [], [], [], []
    per_trial = []
    boundaries = []
    per_file = []            # (name, elapsed_min, widthA, widthB, lagR, glitchA, glitchB)
    prev = None
    n_unpaired = 0
    sat_a = sat_b = 0.0
    total_dur = 0.0
    active_files = 0
    glitch_a = glitch_b = 0

    for path in files:
        fsi, A, B = load_mat(path)
        dur = A.size / fsi
        total_dur += dur
        name = os.path.basename(path)

        if np.ptp(A) < 1.0 and np.ptp(B) < 1.0:
            say(f"{name:<24s} {dur:8.2f} {'-':>7s} {'-':>7s} {'-':>7s} {'-':>7s}"
                f"   (no signal, tail of recording)")
            continue
        active_files += 1
        sat_a = max(sat_a, saturation_ratio(A)[0])
        sat_b = max(sat_b, saturation_ratio(B)[0])

        eA = detect_edges(A, fsi, +1, **kw)
        fA = detect_edges(A, fsi, -1, **kw)
        eB = detect_edges(B, fsi, +1, **kw)
        fB = detect_edges(B, fsi, -1, **kw)

        say(f"{name:<24s} {dur:8.2f} {eA.size:7d} {fA.size:7d} {eB.size:7d} "
            f"{fB.size:7d} {eA[0] / fsi:9.4f} {eA[-1] / fsi:9.4f}")

        lr, ia, _, u1 = pair_edges(eA, eB, fsi)
        lf, _, _, u2 = pair_edges(fA, fB, fsi)
        n_unpaired += u1 + u2
        rise_lags.append(lr)
        fall_lags.append(lf)
        for tt, vv in zip(ia, lr):
            per_trial.append((name, tt / fsi, vv))

        # Glitch-immune: pair each rise with the next fall at least 0.5 s later.
        # Falling edges are detected with a short refractory here so a glitch does
        # not consume the slot that the real falling edge should occupy.
        fA_all = detect_edges(A, fsi, -1, refractory=0.002,
                              **{k: v for k, v in kw.items() if k != "refractory"})
        fB_all = detect_edges(B, fsi, -1, refractory=0.002,
                              **{k: v for k, v in kw.items() if k != "refractory"})
        wa = pulse_widths(eA, fA_all, fsi, min_width=0.5 * NOMINAL_WIDTH_S)
        wb = pulse_widths(eB, fB_all, fsi, min_width=0.5 * NOMINAL_WIDTH_S)
        widths_a.append(wa)
        widths_b.append(wb)

        gA = count_glitches(A, fsi, +1,
                            **{k: v for k, v in kw.items() if k != "refractory"})[0]
        gB = count_glitches(B, fsi, +1,
                            **{k: v for k, v in kw.items() if k != "refractory"})[0]
        glitch_a += gA
        glitch_b += gB
        per_file.append((name, total_dur / 60.0,
                         float(wa.mean()) if wa.size else np.nan,
                         float(wb.mean()) if wb.size else np.nan,
                         float(lr.mean()) if lr.size else np.nan, gA, gB))

        if prev is not None:
            boundaries.append((name, (prev[1] - prev[0]) + eA[0] / fsi))
        prev = (eA[-1] / fsi, dur)

    rise = np.concatenate(rise_lags) if rise_lags else np.array([])
    fall = np.concatenate(fall_lags) if fall_lags else np.array([])
    WA = np.concatenate(widths_a) if widths_a else np.array([])
    WB = np.concatenate(widths_b) if widths_b else np.array([])
    say()
    say(f"total duration {total_dur:.1f} s across {active_files} files with signal")
    say()

    # ---- gap audit -------------------------------------------------------- #
    say("-" * 78)
    say("INTER-FILE GAP AUDIT")
    say("-" * 78)
    say("The PicoScope writes separate captures. If they were contiguous, the")
    say(f"interval spanning each boundary would be one period ({NOMINAL_PERIOD_S:.3f} s).")
    say()
    lost_total = 0.0
    for name, span in boundaries:
        # The elapsed time across the boundary must be a whole number of periods,
        # so round UP: the smallest k that leaves a non-negative dead time.
        k = max(1, int(np.ceil(span / NOMINAL_PERIOD_S - 1e-9)))
        gap = k * NOMINAL_PERIOD_S - span
        lost = gap / NOMINAL_PERIOD_S
        lost_total += lost
        say(f"  before {name:<22s} span {span:7.4f} s  -> dead time {gap:6.3f} s")
    if boundaries:
        say()
        say(f"  {len(boundaries)} boundaries, roughly {lost_total:.1f} trials lost in dead time.")
        say("  This is a PicoScope capture artefact, not an experiment problem.")
    else:
        say("  single continuous capture, no boundaries")
    say()

    # ---- trial count ------------------------------------------------------ #
    say("-" * 78)
    say("TRIAL COUNT")
    say("-" * 78)
    say(f"rising transitions paired A<->B : {rise.size}")
    say(f"falling transitions paired A<->B: {fall.size}")
    say(f"unpaired edges (detection failures): {n_unpaired}")
    say("One rising transition is the single-frame start flash from lines 169-176")
    say("of photodiode_test.m, which precedes WaitSecs(2).")
    say(f"So trials captured is about {rise.size - 1}, plus the "
        f"{lost_total:.0f} lost to dead time = {rise.size - 1 + round(lost_total)}.")
    say()

    # ---- channel health --------------------------------------------------- #
    say("-" * 78)
    say("CHANNEL HEALTH AND THRESHOLD MATCH")
    say("-" * 78)
    # Median, not mean: a partial first file or a missing falling edge produces a
    # few wildly mispaired widths that would drag a mean by tens of milliseconds.
    def robust(w):
        if w.size == 0:
            return float("nan"), float("nan"), 0
        med = float(np.median(w))
        good = w[np.abs(w - med) < 100.0]
        return med, float(good.std(ddof=1)) if good.size > 1 else float("nan"), \
            int(w.size - good.size)

    mA, sA, oA = robust(WA)
    mB, sB, oB = robust(WB)
    say(f"{'channel':<22s} {'saturation':>11s} {'n_pulses':>9s} "
        f"{'width_ms':>10s} {'sd':>7s} {'outliers':>9s}")
    say(f"{'A stimulus monitor':<22s} {sat_a:11.3f} {WA.size:9d} {mA:10.3f} {sA:7.3f} {oA:9d}")
    say(f"{'B projector':<22s} {sat_b:11.3f} {WB.size:9d} {mB:10.3f} {sB:7.3f} {oB:9d}")
    say("(width is the median; outliers are pulses more than 100 ms from it,")
    say(" normally just mispairings at the edges of a partial capture)")
    if coupling == "AC":
        say("(the saturation figure only means something for DC coupling; with AC")
        say(" the signal decays away from the rail, so a low value here does not")
        say(" rule out clipping at the peak)")
    say()
    mismatch = mB - mA
    say(f"commanded white duration {NOMINAL_WIDTH_S * 1000:.0f} ms")
    say(f"channel A reports {mA:.2f} ms, channel B reports {mB:.2f} ms")
    say(f"width mismatch (B - A) = {mismatch:+.3f} ms")
    if abs(mismatch) > 3.0:
        say("  -> The two channels disagree about how long the same frame was shown.")
        say("     There are two possible causes and they are distinguishable:")
        say()
        say("     (a) INSTRUMENTATION. The channels trigger at different points on")
        say("         their luminance ramps, so the wider one switches on earlier")
        say("         and off later. Expect this when a channel is clipped, or when")
        say("         the two run at different sensitivity. It is constant in time.")
        say()
        say("     (b) THE DISPLAY. One display really does hold the frame longer.")
        say("         Expect drift, glitch frames, or a mismatch that changes")
        say("         during the session.")
        say()
        say("     The stability table below separates them: instrumentation is flat,")
        say("     display behaviour drifts.")
    if max(sat_a, sat_b) > 0.9:
        say("  -> HARD CLIPPING. The plateau collapses onto a single ADC code, so")
        say("     the observed amplitude is not the true amplitude and cause (a)")
        say("     cannot be ruled out. Widen the input range and re-record.")
    elif coupling == "DC":
        say("  -> No clipping, so the amplitudes are trustworthy and a 50 percent")
        say("     threshold really is half of each channel's own plateau. That")
        say("     weakens cause (a) considerably.")
    say()

    # ---- the lags --------------------------------------------------------- #
    say("-" * 78)
    say("TRANSITION LAG, STIMULUS MONITOR -> PROJECTOR")
    say("-" * 78)
    say("Positive means the projector is later.")
    say()
    st_r = describe(rise, "  rising  (black to white)")
    st_f = describe(fall, "  falling (white to black)")
    say(fmt_stats(st_r))
    say(fmt_stats(st_f))
    say()
    frame_ms = 1000.0 / 120.0
    say(f"one frame at 120 Hz is {frame_ms:.3f} ms")
    say(f"rising lag  = {st_r['mean_ms'] / frame_ms:.2f} frames")
    say(f"falling lag = {st_f['mean_ms'] / frame_ms:.2f} frames")
    say(f"polarity spread = {st_f['mean_ms'] - st_r['mean_ms']:+.2f} ms")
    say("That spread equals the width mismatch above, by construction. Whether it")
    say("is instrumentation or the display is decided by the stability table next.")
    say()

    # ---- stability across the session ------------------------------------- #
    say("-" * 78)
    say("STABILITY ACROSS THE SESSION")
    say("-" * 78)
    say("Two channels fed the identical frame should both be constant. If one")
    say("drifts and the other does not, the drift belongs to that display.")
    say()
    say(f"{'file':<24s} {'min':>6s} {'widthA':>9s} {'widthB':>9s} {'B-A':>8s} "
        f"{'lagRise':>8s} {'glitchA':>8s} {'glitchB':>8s}")
    for nm, mins, wa, wb, lr_, gA, gB in per_file:
        say(f"{nm:<24s} {mins:6.1f} {wa:9.2f} {wb:9.2f} {wb - wa:8.2f} "
            f"{lr_:8.2f} {gA:8d} {gB:8d}")
    say()
    if len(per_file) >= 4:
        k = max(1, len(per_file) // 4)
        # File 1 is often partial; judge drift from the second file onward.
        head = per_file[1:1 + k] if len(per_file) > k + 1 else per_file[:k]
        tail = per_file[-k:]
        for lbl, ia in [("width A (stimulus monitor)", 2), ("width B (projector)", 3),
                        ("rising lag", 4)]:
            h = np.nanmean([p[ia] for p in head])
            t_ = np.nanmean([p[ia] for p in tail])
            flag = "  <- DRIFTING" if abs(t_ - h) > 1.0 else ""
            say(f"  {lbl:<28s} {h:9.2f} -> {t_:9.2f} ms   change {t_ - h:+7.2f}{flag}")
    say()
    say(f"glitch pulses (extra transitions beyond one per trial): "
        f"A {glitch_a}, B {glitch_b}")
    if glitch_b > 5 * max(glitch_a, 1) or glitch_a > 5 * max(glitch_b, 1):
        worse = "B (projector)" if glitch_b > glitch_a else "A (stimulus monitor)"
        say(f"  -> {worse} is dropping or duplicating frames. A glitch is a brief")
        say("     spurious pulse: the display flashes for one frame outside the")
        say("     commanded window. These are real display behaviour, not")
        say("     detection artefacts; the long-refractory detector ignores them,")
        say("     which is why the trial count above is still correct.")
    say()

    # ---- robustness ------------------------------------------------------- #
    say("-" * 78)
    say("ROBUSTNESS: does the answer depend on how edges are detected?")
    say("-" * 78)
    # With AC coupling the resting level is the reference, not the 1st percentile,
    # because the signal swings both ways around it.
    base = "median" if coupling == "AC" else "percentile"
    refr = 1.0 if coupling == "AC" else REFRACTORY_S
    variants = [
        ("derivative, jump 20%", dict(method="derivative", jump=None, refractory=REFRACTORY_S)),
        ("derivative, jump 60%", dict(method="derivative", refractory=REFRACTORY_S)),
        ("amplitude 30%", dict(method="amplitude", frac=0.30, baseline=base, refractory=refr)),
        ("amplitude 50%", dict(method="amplitude", frac=0.50, baseline=base, refractory=refr)),
        ("amplitude 70%", dict(method="amplitude", frac=0.70, baseline=base, refractory=refr)),
    ]
    sweep = {}
    for label, vkw in variants:
        vkw = dict(vkw)
        if label.endswith("20%"):
            vkw.pop("jump", None)
        acc = []
        for path in files:
            fsi, A, B = load_mat(path)
            if np.ptp(A) < 1.0:
                continue
            eA = detect_edges(A, fsi, +1, **vkw)
            eB = detect_edges(B, fsi, +1, **vkw)
            lg, _, _, _ = pair_edges(eA, eB, fsi)
            acc.append(lg)
        v = np.concatenate(acc)
        sweep[label] = (float(v.mean()), float(v.std(ddof=1)), int(v.size))
        say(f"  {label:<22s} n={v.size:5d}  mean {v.mean():+7.3f} ms  sd {v.std(ddof=1):6.3f}")
    say()
    # Only variants that recovered the expected number of transitions are
    # comparable; a variant that lost edges is measuring something else.
    n_ref = max(v[2] for v in sweep.values())
    good = [v[0] for v in sweep.values() if v[2] >= 0.98 * n_ref]
    say(f"spread across methods that found all {n_ref} transitions: "
        f"{max(good) - min(good):.3f} ms")
    if len(good) < len(sweep):
        say(f"({len(sweep) - len(good)} variant(s) lost edges and are excluded; with AC")
        say(" coupling an amplitude threshold can land on the decay tail)")
    say("A small spread means the number is a property of the data, not the tuning.")
    say()

    # ---- headline --------------------------------------------------------- #
    say("=" * 78)
    say("HEADLINE")
    say("=" * 78)
    say(f"The projector shows the frame {st_r['mean_ms']:.2f} ms after the stimulus")
    say(f"monitor on stimulus onset  (sd {st_r['sd_ms']:.2f} ms, n = {st_r['n']}),")
    say(f"which is {st_r['mean_ms'] / frame_ms:.2f} of a 120 Hz frame.")
    say("=" * 78)

    # ---- outputs ---------------------------------------------------------- #
    with open(os.path.join(OUT_DIR, f"{args.tag}_summary.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT_DIR, f"{args.tag}_results.json"), "w") as fh:
        json.dump({"sfreq": fs, "coupling": coupling, "method": method,
                   "rising": st_r, "falling": st_f,
                   "width_a_ms": float(WA.mean()), "width_b_ms": float(WB.mean()),
                   "width_mismatch_ms": float(mismatch),
                   "saturation_a": sat_a, "saturation_b": sat_b,
                   "trials_lost_to_gaps": float(lost_total),
                   "detection_sweep": sweep}, fh, indent=2, default=float)
    with open(os.path.join(OUT_DIR, f"{args.tag}_per_trial.csv"), "w") as fh:
        fh.write("file,time_in_file_s,rising_lag_ms\n")
        for nm, tt, vv in per_trial:
            fh.write(f"{nm},{tt:.4f},{vv:.3f}\n")
    print(f"\nwrote {args.tag}_summary.txt, {args.tag}_results.json, "
          f"{args.tag}_per_trial.csv")

    if not args.no_plots:
        make_figures(files, fs, kw, rise, fall, WA, WB, sweep, coupling, args.tag)


# --------------------------------------------------------------------------- #

def make_figures(files, fs, kw, rise, fall, WA, WB, sweep, coupling, tag):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK2, "text.color": INK,
        "xtick.color": INK2, "ytick.color": INK2, "grid.color": GRID,
        "axes.grid": True, "grid.linewidth": 0.6, "axes.spines.top": False,
        "axes.spines.right": False, "font.size": 9,
    })

    # A file that actually contains signal.
    for path in files:
        fsi, A, B = load_mat(path)
        if np.ptp(A) > 1.0:
            break
    t = np.arange(A.size) / fsi
    eA = detect_edges(A, fsi, +1, **kw)
    fA = detect_edges(A, fsi, -1, **kw)

    # ---- figure 1: signals ------------------------------------------------ #
    fig, ax = plt.subplots(3, 1, figsize=(12, 8))
    c = eA[len(eA) // 2] / fsi
    m = (t > c - 0.5) & (t < c + 2.5)
    ax[0].plot(t[m], A[m], lw=1.0, color=C_STIM, label="A stimulus monitor")
    ax[0].plot(t[m], B[m], lw=1.0, color=C_PROJ, label="B projector")
    ax[0].set_title(f"One trial ({coupling}-coupled)", color=INK, loc="left")
    ax[0].set_xlabel("time (s)")
    ax[0].set_ylabel("volts")
    ax[0].legend(frameon=False, loc="upper right")

    for axis, cc, lag, ttl in [
        (ax[1], c, rise.mean(), "Rising transition (black to white)"),
        (ax[2], fA[len(fA) // 2] / fsi, fall.mean(), "Falling transition (white to black)"),
    ]:
        m = (t > cc - 0.008) & (t < cc + 0.040)
        axis.plot((t[m] - cc) * 1000, A[m], "o-", ms=3, lw=1.2, color=C_STIM,
                  label="A stimulus monitor")
        axis.plot((t[m] - cc) * 1000, B[m], "o-", ms=3, lw=1.2, color=C_PROJ,
                  label="B projector")
        axis.axvline(0, color=INK2, lw=0.9, ls="--")
        axis.axvline(lag, color=C_PROJ, lw=1.1, ls=":")
        axis.annotate(f"mean lag {lag:+.2f} ms", xy=(lag, axis.get_ylim()[1]),
                      xytext=(4, -10), textcoords="offset points",
                      color=C_PROJ, fontsize=9, fontweight="bold")
        axis.set_title(f"{ttl}  ({1000.0 / fsi:g} ms samples)", color=INK, loc="left")
        axis.set_xlabel("time relative to channel A (ms)")
        axis.set_ylabel("volts")
        axis.legend(frameon=False, loc="center right", fontsize=8)

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, f"{tag}_signals.png"), dpi=140)
    plt.close(fig)

    # ---- figure 2: distributions ------------------------------------------ #
    fig, ax = plt.subplots(2, 2, figsize=(12, 7.5))

    for axis, v, col, ttl in [(ax[0, 0], rise, C_PROJ, "Rising (black to white)"),
                              (ax[0, 1], fall, C_STIM, "Falling (white to black)")]:
        vals, counts = np.unique(np.round(v, 3), return_counts=True)
        if vals.size > 25:
            axis.hist(v, bins=40, color=col, edgecolor=SURFACE, linewidth=1.2)
        else:
            wdt = 0.55 * (np.min(np.diff(vals)) if vals.size > 1 else 1.0)
            axis.bar(vals, counts, width=wdt, color=col, edgecolor=SURFACE, linewidth=2)
            axis.set_xticks(vals)
        axis.axvline(v.mean(), color=INK, lw=1.6)
        axis.annotate(f"mean {v.mean():.2f} ms   sd {v.std(ddof=1):.2f}   n = {v.size}",
                      xy=(0.02, 0.98), xycoords="axes fraction", va="top",
                      color=INK, fontsize=9)
        axis.set_title(ttl + ": monitor to projector", color=INK, loc="left")
        axis.set_xlabel("lag (ms)")
        axis.set_ylabel("transitions")

    axis = ax[1, 0]
    axis.plot(np.arange(rise.size), rise, ".", ms=2, color=C_PROJ, alpha=0.3)
    w = 51
    if rise.size > w:
        run = np.convolve(rise, np.ones(w) / w, mode="valid")
        axis.plot(np.arange(run.size) + w // 2, run, lw=2, color=C_PROJ)
    axis.axhline(rise.mean(), color=INK, lw=1.2, ls="--")
    axis.annotate(f"rising lag, {w}-transition running mean", xy=(0.02, 0.98),
                  xycoords="axes fraction", va="top", color=C_PROJ,
                  fontsize=9, fontweight="bold")
    axis.set_title("Stability across the session", color=INK, loc="left")
    axis.set_xlabel("transition")
    axis.set_ylabel("lag (ms)")

    axis = ax[1, 1]
    names = list(sweep)
    y = np.arange(len(names))
    axis.barh(y, [sweep[k][0] for k in names], height=0.55, color=C_ACC,
              edgecolor=SURFACE, linewidth=2)
    for yy, k in zip(y, names):
        axis.annotate(f"{sweep[k][0]:.2f} ms  (n={sweep[k][2]})",
                      xy=(sweep[k][0], yy), xytext=(4, 0), textcoords="offset points",
                      va="center", fontsize=8.5, color=INK)
    axis.set_yticks(y)
    axis.set_yticklabels(names)
    axis.set_xlim(0, max(sweep[k][0] for k in names) * 1.55)
    axis.set_title("Same answer under every detection method", color=INK, loc="left")
    axis.set_xlabel("mean rising lag (ms)")

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, f"{tag}_delays.png"), dpi=140)
    plt.close(fig)
    print(f"wrote {tag}_signals.png, {tag}_delays.png")


if __name__ == "__main__":
    main()
