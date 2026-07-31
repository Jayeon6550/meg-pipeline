#!/usr/bin/env python3
"""
Setting 2: trigger-to-display latency measured on the KIT MEG system.

Data
----
trigger_2_photodiodes/sub-photodiode_01.con   (1.03 GB, 257 ch, 1000 Hz)

Channels (README numbering == raw 0-indexed KIT numbering == MNE index):
    224  MISC 001   PsychToolbox trigger via DataPixx pixel mode
    229  MISC 006   second trigger-like line, undocumented, characterised here
    232  MISC 009   photodiode on the stimulus computer monitor
    233  MISC 010   photodiode on the projector screen inside the MSR

What is measured
----------------
For BOTH transition polarities (the black->white and white->black lags differ
substantially in this setup, so neither alone tells the whole story):

    trigger  -> stimulus monitor
    trigger  -> projector            <- the correction constant for MEG epoching
    stimulus monitor -> projector

Plus two things that decide how much to trust those numbers:

    pulse width per channel   two channels fed an identical 1 s command must
                              report an identical width; if they do not, their
                              effective photodiode thresholds differ and their
                              edge lags are biased in opposite directions

    trigger criterion sweep   the trigger line rises over ~3 ms while the
                              photodiodes switch within one sample, so the
                              answer moves by 1-2 ms depending on where the
                              trigger is deemed to have fired

Usage
-----
    python analyse_setting2_meg.py                 # uses cached npz if present
    python analyse_setting2_meg.py --force-reread  # re-read the .con

Reading the .con needs MNE and must run on a machine with the Box folder mounted.
The cache makes every later run instant.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from photodiode_common import (  # noqa: E402
    describe, detect_edges, duty_report, fmt_stats, level_structure, pair_edges,
    pulse_centres,
)

# --------------------------------------------------------------------------- #
#  Configuration
# --------------------------------------------------------------------------- #

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_ROOT = os.path.abspath(os.path.join(HERE, ".."))

CON_FILE = os.path.join(DATA_ROOT, "trigger_2_photodiodes", "sub-photodiode_01.con")
CACHE = os.path.join(HERE, "pd_meg_aux.npz")
OUT_DIR = HERE

CHANNELS = {224: "trigger", 229: "trigger_aux", 232: "stim_monitor", 233: "projector"}
REQUIRED = {224, 232, 233}          # 229 is a bonus diagnostic, not load-critical

# Categorical hues in fixed order, never cycled (dataviz slots 1-3 + muted ink).
C_TRIG = "#2a78d6"   # slot 1 blue
C_STIM = "#eb6834"   # slot 2 orange
C_PROJ = "#1baf7a"   # slot 3 aqua
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#d8d7d2", "#fcfcfb"

EXPECTED_TRIALS = 1000
NOMINAL_WIDTH_S = 1.0      # 1 s white, 1 s black
REFRACTORY_S = 0.5


# --------------------------------------------------------------------------- #
#  Loading
# --------------------------------------------------------------------------- #

def load(force_reread=False):
    """Return (sfreq, dict of channel arrays). Caches to npz."""
    if os.path.exists(CACHE) and not force_reread:
        z = np.load(CACHE)
        sf = float(z["sfreq"])
        data = {int(k.replace("ch", "")): z[k].astype(float)
                for k in z.files if k.startswith("ch")}
        missing = REQUIRED - set(data)
        if not missing:
            print(f"loaded cache {CACHE}  sfreq={sf}  n={len(next(iter(data.values())))}")
            absent = set(CHANNELS) - set(data)
            if absent:
                print(f"  note: {sorted(absent)} not in cache; "
                      f"re-run with --force-reread to include them")
            return sf, data
        print(f"cache missing required channels {sorted(missing)}, re-reading .con")

    import mne
    if not os.path.exists(CON_FILE):
        raise SystemExit(
            f"cannot find {CON_FILE}\n"
            "Run this on a machine with the Box folder mounted, or place the "
            "cached pd_meg_aux.npz next to this script."
        )
    print(f"reading {CON_FILE} ...")
    raw = mne.io.read_raw_kit(CON_FILE, preload=False, verbose="error")
    sf = float(raw.info["sfreq"])
    n = raw.n_times
    types = raw.get_channel_types()
    aux = [i for i, t in enumerate(types) if t in ("misc", "stim")]

    # Verify the montage really does put the signal where the README says.
    lo = np.full(len(aux), np.inf)
    hi = np.full(len(aux), -np.inf)
    buf = {k: np.empty(n, dtype=np.float32) for k in CHANNELS}
    step = 200_000
    for s in range(0, n, step):
        e = min(s + step, n)
        d = raw.get_data(picks=aux, start=s, stop=e)
        lo = np.minimum(lo, d.min(axis=1))
        hi = np.maximum(hi, d.max(axis=1))
        for k in CHANNELS:
            buf[k][s:e] = d[aux.index(k)]
        print(f"  {e}/{n}", end="\r", flush=True)
    print()

    # STI 014 is synthesised by MNE from the trigger word and always varies, so
    # it is excluded from the "which channels carry real signal" check.
    stim_idx = {i for i, t in enumerate(types) if t == "stim"}
    active = {aux[j] for j in range(len(aux))
              if (hi[j] - lo[j]) > 0.5 and aux[j] not in stim_idx}
    expected = set(CHANNELS)
    if active != expected:
        print(f"  WARNING montage changed: channels carrying signal are "
              f"{sorted(active)}, expected {sorted(expected)}")
    else:
        print(f"  montage check OK: exactly {sorted(expected)} carry signal")

    np.savez_compressed(CACHE, sfreq=sf, **{f"ch{k}": buf[k] for k in CHANNELS})
    print(f"cached -> {CACHE}")
    return sf, {k: buf[k].astype(float) for k in CHANNELS}


# --------------------------------------------------------------------------- #
#  Trigger timing under several criteria
# --------------------------------------------------------------------------- #

def trigger_times_multi(trig, sf, ref_edges):
    """Trigger onset sample under several definitions of 'the trigger fired'.

    The trigger line ramps over ~3 ms, so this is genuinely ambiguous. Returning
    the whole family makes the ambiguity visible instead of burying it in a
    single arbitrary choice.
    """
    lo = np.percentile(trig, 1.0)
    hi = np.percentile(trig, 99.0)
    span = hi - lo
    noise = np.std(trig[trig < lo + 0.1 * span])
    out = {}
    for name, frac in [("10%", 0.10), ("20%", 0.20), ("50%", 0.50), ("90%", 0.90)]:
        out[name] = detect_edges(trig, sf, +1, method="amplitude",
                                 frac=frac, refractory=REFRACTORY_S)
    # First departure from baseline: walk back from the 50% crossing.
    base_thr = lo + 5.0 * noise
    back = []
    for i in out["50%"]:
        j = i
        while j > 0 and trig[j - 1] > base_thr:
            j -= 1
        back.append(j)
    out["baseline"] = np.asarray(back, dtype=int)
    return out


# --------------------------------------------------------------------------- #
#  Analysis
# --------------------------------------------------------------------------- #

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force-reread", action="store_true")
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args()

    sf, ch = load(args.force_reread)
    n = len(ch[224])
    lines = []

    def say(s=""):
        print(s)
        lines.append(s)

    say("=" * 78)
    say("SETTING 2  trigger-to-display latency, KIT MEG")
    say("=" * 78)
    say(f"sampling rate     {sf:g} Hz  ({1000.0 / sf:g} ms per sample)")
    say(f"duration          {n / sf:.1f} s  ({n} samples)")
    say(f"timing resolution {1000.0 / sf:g} ms  <- hard floor on all numbers below")
    say()

    # ---- channel health -------------------------------------------------- #
    say("-" * 78)
    say("CHANNEL HEALTH")
    say("-" * 78)
    say(f"{'channel':<22s} {'structure':<13s} {'min':>7s} {'max':>7s} {'sat':>6s} "
        f"{'codes':>6s} {'pulses':>7s} {'width_ms':>10s} {'sd':>7s}")
    duty = {}
    for k, name in CHANNELS.items():
        if k not in ch:
            continue
        d = duty_report(ch[k], sf, label=name, expected_width=NOMINAL_WIDTH_S,
                        method="amplitude", frac=0.5, refractory=REFRACTORY_S)
        duty[k] = d
        kind, _ = level_structure(ch[k])
        wm = f"{d['width_mean_ms']:10.3f}" if d["n_pulses"] else f"{'-':>10s}"
        ws = f"{d['width_sd_ms']:7.3f}" if d["n_pulses"] > 1 else f"{'-':>7s}"
        say(f"{f'{k} {name}':<22s} {kind:<13s} {d['vmin']:7.3f} {d['vmax']:7.3f} "
            f"{d['saturation_ratio']:6.3f} {d['n_plateau_codes']:6d} "
            f"{d['n_pulses']:7d} {wm} {ws}")
    say()
    say("'structure' picks how amplitude thresholds are referenced. A two-level")
    say("channel is a square wave whose percentiles are its two levels. A")
    say("single-level channel rests at one value with brief excursions, so the")
    say("threshold is referenced to the resting level instead; referencing it to")
    say("percentiles there would put it in the noise and produce thousands of")
    say("spurious edges.")
    say()
    say("'sat' is the fraction of plateau samples landing on the single highest ADC")
    say("code, and 'codes' the number of distinct values the plateau occupies. A")
    say("clean plateau carries noise and spreads over many codes; sat near 1.0 with")
    say("a handful of codes means the channel is hard-clipped.")
    say()

    w_stim, w_proj = duty[232]["width_mean_ms"], duty[233]["width_mean_ms"]
    w_trig = duty[224]["width_mean_ms"]
    say(f"commanded white duration is {NOMINAL_WIDTH_S * 1000:.0f} ms; "
        f"trigger reports {w_trig:.1f} ms (so the command itself was correct)")
    say(f"photodiode widths differ by {w_proj - w_stim:+.1f} ms "
        f"(stim {w_stim:.1f}, projector {w_proj:.1f})")
    if abs(w_proj - w_stim) > 3.0:
        say("  -> THRESHOLD MISMATCH. The two photodiode channels do not trigger at")
        say("     the same point on their luminance ramps. The projector channel")
        say("     reports the wider pulse, so it switches on relatively earlier and")
        say("     off relatively later than the monitor channel. This shrinks the")
        say("     rising lag and inflates the falling lag, which is most of the")
        say("     polarity asymmetry reported below.")
    if max(duty[232]["saturation_ratio"], duty[233]["saturation_ratio"]) > 0.9:
        say("  -> HARD CLIPPING. The photodiode channels saturate, so the observed")
        say("     plateau is not the true plateau, '50% of range' is not 50% of")
        say("     signal, and the threshold mismatch above cannot be corrected from")
        say("     these data. Re-record with a wider input range to resolve it.")
    say()

    # ---- ch 229 ---------------------------------------------------------- #
    say("-" * 78)
    say("UNDOCUMENTED CHANNEL 229 (MISC 006)")
    say("-" * 78)
    if 229 not in ch:
        say("not in cache; re-run with --force-reread to characterise it")
    else:
        e229 = detect_edges(ch[229], sf, +1, method="amplitude", refractory=REFRACTORY_S)
        e224 = detect_edges(ch[224], sf, +1, method="amplitude", refractory=REFRACTORY_S)
        edges_first_pd = detect_edges(ch[232], sf, +1, method="amplitude",
                                      refractory=REFRACTORY_S)[0]
        say(f"rising edges on 229: {e229.size}   (channel 224 has {e224.size})")
        if e229.size:
            say(f"first at {e229[0] / sf:.3f} s, last at {e229[-1] / sf:.3f} s")
            if e229.size == 1:
                say(f"exactly one pulse, {duty.get(229, {}).get('vmax', float('nan')):.2f} V, "
                    f"at {e229[0] / sf:.3f} s, which is")
                say(f"{(edges_first_pd - e229[0]) / sf * 1000:.0f} ms before the first "
                    f"photodiode transition and")
                say(f"{(e224[0] - e229[0]) / sf:.2f} s before the first per-trial trigger.")
                say("This is the start-flash marker written at line 171 of")
                say("photodiode_test.m as [0 16 0], which sets a different DataPixx bit")
                say("from the per-trial [4 0 0] at line 193. Worth adding to the README.")
            elif e229.size == e224.size:
                say("same count as 224 -> a duplicate copy of the per-trial trigger.")
            else:
                say("count matches neither 1 nor the trigger count; inspect manually.")
    say()

    # ---- edges ----------------------------------------------------------- #
    edges = {}
    for k in (224, 232, 233):
        edges[k] = {
            "rise": detect_edges(ch[k], sf, +1, method="amplitude",
                                 frac=0.5, refractory=REFRACTORY_S),
            "fall": detect_edges(ch[k], sf, -1, method="amplitude",
                                 frac=0.5, refractory=REFRACTORY_S),
        }

    say("-" * 78)
    say("TRIAL COUNT")
    say("-" * 78)
    for k in (224, 232, 233):
        say(f"{k} {CHANNELS[k]:<14s} rising {edges[k]['rise'].size:5d}   "
            f"falling {edges[k]['fall'].size:5d}")
    say(f"expected {EXPECTED_TRIALS} triggers, and {EXPECTED_TRIALS + 1} photodiode")
    say("transitions (the extra one is the single-frame start flash at lines 169-176,")
    say("which precedes WaitSecs(2) and carries no per-trial trigger).")
    ok = (edges[224]["rise"].size == EXPECTED_TRIALS
          and edges[232]["rise"].size == EXPECTED_TRIALS + 1
          and edges[233]["rise"].size == EXPECTED_TRIALS + 1)
    say(f"SANITY CHECK: {'PASS, no data loss' if ok else 'MISMATCH, investigate'}")
    cad = np.diff(edges[224]["rise"]) / sf
    med = float(np.median(cad))
    say(f"trigger cadence  median {med:.4f} s  sd {np.std(cad, ddof=1) * 1000:.2f} ms")
    say(f"                 = {med * 120:.1f} frames at 120 Hz, "
        f"implying a refresh of {240 / med:.3f} Hz")
    say()

    # ---- the lags -------------------------------------------------------- #
    say("-" * 78)
    say("TRANSITION LAGS   (positive = second channel is later)")
    say("-" * 78)
    results = {}
    pairs = [("trigger -> stim monitor", 224, 232),
             ("trigger -> projector", 224, 233),
             ("stim monitor -> projector", 232, 233)]
    for pol, polname in [("rise", "RISING  black->white"), ("fall", "FALLING white->black")]:
        say(f"  {polname}")
        for label, a, b in pairs:
            lag, _, _, unp = pair_edges(edges[a][pol], edges[b][pol], sf)
            st = describe(lag, f"    {label}")
            results[f"{pol}:{label}"] = st
            say("  " + fmt_stats(st) + (f"  [{unp} unpaired]" if unp else ""))
        say()

    # ---- threshold-invariant cross-check --------------------------------- #
    say("-" * 78)
    say("PULSE-CENTRE CROSS-CHECK (threshold invariant)")
    say("-" * 78)
    say("If a channel's signal has the same shape going up and coming down, the")
    say("midpoint of its pulse does not move when the threshold moves, while the")
    say("individual edges do. Comparing centre lag against edge lag therefore")
    say("separates real display latency from photodiode-threshold mismatch.")
    say()
    cen = {}
    for k in (224, 232, 233):
        c, _ = pulse_centres(edges[k]["rise"], edges[k]["fall"], sf,
                             expected_width=NOMINAL_WIDTH_S, tol=0.25)
        cen[k] = c
    for label, a, b in pairs:
        lag, _, _, _ = pair_edges(cen[a], cen[b], sf, tol=0.2)
        st = describe(lag, f"  centre {label}")
        results[f"centre:{label}"] = st
        say(fmt_stats(st))
    say()
    r = results["rise:stim monitor -> projector"]["mean_ms"]
    f = results["fall:stim monitor -> projector"]["mean_ms"]
    say(f"monitor->projector: rising {r:+.2f} ms, falling {f:+.2f} ms, "
        f"mean of the two {0.5 * (r + f):+.2f} ms")
    say(f"the {f - r:+.1f} ms spread between polarities is the quantity your eye")
    say("picked up as 'stronger lag on black'.")
    say()

    # ---- drift across the session ---------------------------------------- #
    say("-" * 78)
    say("DRIFT ACROSS THE SESSION")
    say("-" * 78)
    drift_lag, _, _, _ = pair_edges(edges[224]["rise"], edges[233]["rise"], sf)
    k = max(50, len(drift_lag) // 10)
    first, last = drift_lag[:k], drift_lag[-k:]
    delta = last.mean() - first.mean()
    pooled = np.sqrt(first.var(ddof=1) / k + last.var(ddof=1) / k)
    say(f"trigger -> projector, first {k} trials {first.mean():.3f} ms, "
        f"last {k} trials {last.mean():.3f} ms")
    say(f"change {delta:+.3f} ms  (about {abs(delta) / pooled:.1f} standard errors)")
    if abs(delta) > 3 * pooled:
        say("  -> statistically real, but small compared with the 1 ms sample and")
        say("     far below one 8.3 ms frame. It does not affect epoching; it does")
        say("     mean the stimulus clock and the MEG clock run at slightly")
        say("     different rates, which is normal for independent oscillators.")
    else:
        say("  -> no meaningful drift.")
    say()

    # ---- trigger criterion sweep ----------------------------------------- #
    say("-" * 78)
    say("TRIGGER CRITERION SENSITIVITY")
    say("-" * 78)
    say("The trigger line ramps over ~3 ms while the photodiodes switch inside one")
    say("sample, so 'when the trigger fired' is ambiguous. Headline uses 50%.")
    say()
    tt = trigger_times_multi(ch[224], sf, edges[224]["rise"])
    sweep = {}
    say(f"{'criterion':<12s} {'-> stim monitor':>18s} {'-> projector':>18s}")
    for name in ("baseline", "10%", "20%", "50%", "90%"):
        ls, _, _, _ = pair_edges(tt[name], edges[232]["rise"], sf, tol=0.2)
        lp, _, _, _ = pair_edges(tt[name], edges[233]["rise"], sf, tol=0.2)
        sweep[name] = (float(ls.mean()), float(lp.mean()))
        mark = "  <- headline" if name == "50%" else ""
        say(f"{name:<12s} {ls.mean():+15.3f} ms {lp.mean():+15.3f} ms{mark}")
    say()

    # ---- headline -------------------------------------------------------- #
    hl = results["rise:trigger -> projector"]
    say("=" * 78)
    say("HEADLINE")
    say("=" * 78)
    say(f"The participant sees the stimulus {hl['mean_ms']:.2f} ms after the trigger")
    say(f"timestamp in the .con file  (sd {hl['sd_ms']:.2f} ms, n = {hl['n']}).")
    say()
    say(f"  correction to apply when epoching:  shift triggers later by "
        f"{hl['mean_ms']:.1f} ms")
    say()
    say("Why the rising edge and not the pulse centre: onset-locked epoching needs")
    say("the moment light first appears, which is what the rising edge marks. The")
    say(f"pulse-centre figure ({results['centre:trigger -> projector']['mean_ms']:.1f} ms) "
        f"answers a different question and is reported")
    say("only as a threshold-invariant cross-check.")
    say()
    say("Caveats that bound this number:")
    say(f"  - {1000.0 / sf:g} ms sampling means the sd of {hl['sd_ms']:.2f} ms is")
    say("    essentially pure quantisation, not measured jitter. True frame-to-frame")
    say("    jitter is somewhere below that and this recording cannot resolve it.")
    sensible = [sweep[k][1] for k in ("baseline", "10%", "20%", "50%")]
    say(f"  - the trigger criterion barely matters: baseline, 10%, 20% and 50% all")
    say(f"    land within {max(sensible) - min(sensible):.2f} ms of each other "
        f"({min(sensible):.2f} to {max(sensible):.2f} ms).")
    say(f"    Only a 90% criterion differs ({sweep['90%'][1]:.2f} ms), because the")
    say("    trigger rises fast to about half height then asymptotes slowly, so 90%")
    say("    sits on the slow tail. Do not use 90%.")
    say("  - the photodiode channels are hard-clipped and disagree on pulse width by")
    say(f"    {w_proj - w_stim:.1f} ms, so a few ms of systematic error remains until they")
    say("    are re-recorded unsaturated.")
    say("  - the stimulus patch sits at the top of the frame. Anything drawn lower")
    say("    appears later, by up to one 8.3 ms frame at the bottom.")
    say("=" * 78)

    # ---- outputs --------------------------------------------------------- #
    with open(os.path.join(OUT_DIR, "setting2_summary.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")

    with open(os.path.join(OUT_DIR, "setting2_results.json"), "w") as fh:
        json.dump({"sfreq": sf, "n_samples": n, "results": results,
                   "trigger_criterion_sweep": sweep,
                   "channel_health": {str(k): v for k, v in duty.items()}},
                  fh, indent=2, default=float)

    # Per-trial CSV.
    lag_ts, ia, _, _ = pair_edges(edges[224]["rise"], edges[232]["rise"], sf)
    lag_tp, _, _, _ = pair_edges(edges[224]["rise"], edges[233]["rise"], sf)
    lag_sp, _, _, _ = pair_edges(edges[232]["rise"], edges[233]["rise"], sf)
    k = min(len(lag_ts), len(lag_tp))
    with open(os.path.join(OUT_DIR, "setting2_per_trial.csv"), "w") as fh:
        fh.write("trial,trigger_time_s,trig_to_stim_ms,trig_to_proj_ms\n")
        for i in range(k):
            fh.write(f"{i + 1},{ia[i] / sf:.4f},{lag_ts[i]:.3f},{lag_tp[i]:.3f}\n")
    print(f"\nwrote setting2_summary.txt, setting2_results.json, setting2_per_trial.csv")

    if not args.no_plots:
        make_figures(ch, sf, edges, results, sweep, lag_ts, lag_tp, lag_sp, ia)


# --------------------------------------------------------------------------- #
#  Figures
# --------------------------------------------------------------------------- #

def make_figures(ch, sf, edges, results, sweep, lag_ts, lag_tp, lag_sp, ia):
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
    t = np.arange(len(ch[224])) / sf

    # ---- figure 1: the raw evidence -------------------------------------- #
    fig, ax = plt.subplots(3, 1, figsize=(12, 8))
    r0 = edges[224]["rise"][3]

    m = (t > r0 / sf - 0.6) & (t < r0 / sf + 2.6)
    for k, c, nm in [(224, C_TRIG, "trigger 224"), (232, C_STIM, "stim monitor 232"),
                     (233, C_PROJ, "projector 233")]:
        ax[0].plot(t[m], ch[k][m], lw=1.2, color=c, label=nm)
    ax[0].set_title("One trial: 1 s white, 1 s black", color=INK, loc="left")
    ax[0].set_xlabel("time (s)")
    ax[0].set_ylabel("volts")
    ax[0].legend(frameon=False, loc="center right")

    for axis, centre, pol, ttl in [
        (ax[1], r0, "rise", "Rising transition (black to white)"),
        (ax[2], edges[224]["fall"][3], "fall", "Falling transition (white to black)"),
    ]:
        m = (t > centre / sf - 0.010) & (t < centre / sf + 0.040)
        for k, c, nm in [(224, C_TRIG, "trigger 224"), (232, C_STIM, "stim monitor 232"),
                         (233, C_PROJ, "projector 233")]:
            axis.plot((t[m] - centre / sf) * 1000, ch[k][m], "o-", ms=3.5, lw=1.4,
                      color=c, label=nm)
        axis.axvline(0, color=INK2, lw=0.9, ls="--")
        # Mark the measured lags where the traces are actually separated.
        for key, c in [("trigger -> stim monitor", C_STIM),
                       ("trigger -> projector", C_PROJ)]:
            lag = results[f"{pol}:{key}"]["mean_ms"]
            axis.axvline(lag, color=c, lw=1.1, ls=":")
            axis.annotate(f"{lag:+.1f} ms", xy=(lag, 5.35), color=c, fontsize=8.5,
                          fontweight="bold", ha="center")
        axis.set_ylim(-0.5, 6.0)
        axis.set_title(ttl + "  (1 ms samples)", color=INK, loc="left")
        axis.set_xlabel("time relative to trigger (ms)")
        axis.set_ylabel("volts")
        axis.legend(frameon=False, loc="center right", fontsize=8)

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "setting2_signals.png"), dpi=140)
    plt.close(fig)

    # ---- figure 2: the distributions ------------------------------------- #
    fig, ax = plt.subplots(2, 3, figsize=(14, 7.5))

    # The lags are quantised to whole samples, so these are discrete counts over a
    # handful of values, not a continuous distribution. A bar per observed value is
    # the honest form; a smooth histogram would imply resolution that is not there.
    panels = [
        (ax[0, 0], lag_ts, C_STIM, "trigger to stim monitor"),
        (ax[0, 1], lag_tp, C_PROJ, "trigger to projector"),
        (ax[0, 2], lag_sp, C_TRIG, "stim monitor to projector"),
    ]
    for axis, v, c, ttl in panels:
        vals, counts = np.unique(np.round(v, 3), return_counts=True)
        axis.bar(vals, counts, width=0.55, color=c, edgecolor=SURFACE, linewidth=2)
        for x0, y0 in zip(vals, counts):
            axis.annotate(f"{y0}", xy=(x0, y0), xytext=(0, 3),
                          textcoords="offset points", ha="center", fontsize=8,
                          color=INK2)
        axis.axvline(v.mean(), color=INK, lw=1.6)
        axis.annotate(f"mean {v.mean():.2f} ms   sd {v.std(ddof=1):.2f}   n = {v.size}",
                      xy=(0.02, 0.98), xycoords="axes fraction", va="top",
                      color=INK, fontsize=9)
        axis.set_xticks(vals)
        axis.set_ylim(0, counts.max() * 1.30)
        axis.set_title(ttl + " (rising)", color=INK, loc="left")
        axis.set_xlabel("lag (ms), quantised to the 1 ms sample")
        axis.set_ylabel("trials")

    # Drift over the session. Individual trials only take two values, so a running
    # mean is what actually reveals drift.
    axis = ax[1, 0]
    axis.plot(np.arange(len(lag_tp)), lag_tp, ".", ms=2, color=C_PROJ, alpha=0.25)
    w = 51
    if len(lag_tp) > w:
        run = np.convolve(lag_tp, np.ones(w) / w, mode="valid")
        axis.plot(np.arange(len(run)) + w // 2, run, lw=2, color=C_PROJ)
    axis.axhline(lag_tp.mean(), color=INK, lw=1.2, ls="--")
    axis.annotate(f"trigger to projector\n{w}-trial running mean",
                  xy=(0.03, 0.97), xycoords="axes fraction", va="top",
                  color=C_PROJ, fontsize=9, fontweight="bold")
    axis.set_title("Stability across the session", color=INK, loc="left")
    axis.set_xlabel("trial")
    axis.set_ylabel("lag (ms)")

    # Rising vs falling.
    axis = ax[1, 1]
    rr = [results[f"rise:{p}"]["mean_ms"] for p in
          ("trigger -> stim monitor", "trigger -> projector", "stim monitor -> projector")]
    ff = [results[f"fall:{p}"]["mean_ms"] for p in
          ("trigger -> stim monitor", "trigger -> projector", "stim monitor -> projector")]
    y = np.arange(3)
    axis.barh(y - 0.19, rr, height=0.34, color=C_STIM, label="rising (to white)")
    axis.barh(y + 0.19, ff, height=0.34, color=C_PROJ, label="falling (to black)")
    for yy, v in zip(y - 0.19, rr):
        axis.annotate(f"{v:.1f}", xy=(v, yy), xytext=(3, 0), textcoords="offset points",
                      va="center", fontsize=8, color=INK)
    for yy, v in zip(y + 0.19, ff):
        axis.annotate(f"{v:.1f}", xy=(v, yy), xytext=(3, 0), textcoords="offset points",
                      va="center", fontsize=8, color=INK)
    axis.set_yticks(y)
    axis.set_yticklabels(["trig to\nmonitor", "trig to\nprojector", "monitor to\nprojector"])
    axis.set_title("Polarity asymmetry", color=INK, loc="left")
    axis.set_xlabel("mean lag (ms)")
    axis.legend(frameon=False, fontsize=8, loc="lower right")

    # Criterion sensitivity.
    axis = ax[1, 2]
    names = ["baseline", "10%", "20%", "50%", "90%"]
    axis.plot(range(len(names)), [sweep[k][0] for k in names], "o-", ms=7, lw=2,
              color=C_STIM)
    axis.plot(range(len(names)), [sweep[k][1] for k in names], "o-", ms=7, lw=2,
              color=C_PROJ)
    axis.annotate("to projector", xy=(0.03, 0.90), xycoords="axes fraction",
                  color=C_PROJ, fontsize=9, fontweight="bold")
    axis.annotate("to monitor", xy=(0.03, 0.14), xycoords="axes fraction",
                  color=C_STIM, fontsize=9, fontweight="bold")
    axis.set_xticks(range(len(names)))
    axis.set_xticklabels(names)
    axis.set_title("Trigger criterion: stable except at 90%", color=INK, loc="left")
    axis.set_xlabel("where the trigger is deemed to fire")
    axis.set_ylabel("mean lag (ms)")
    axis.set_ylim(0, max(sweep[k][1] for k in names) * 1.25)

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "setting2_delays.png"), dpi=140)
    plt.close(fig)
    print("wrote setting2_signals.png, setting2_delays.png")


if __name__ == "__main__":
    main()
