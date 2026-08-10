#!/usr/bin/env python3
"""
analyse_photodiode.py  --  display/trigger latency from the two swapped recordings.

Produces the headline lags (trigger->stimulus, trigger->projector,
stimulus->projector), all from the clean LOW-sensitivity channel, plus the
HIGH-sensitivity / counterbalance-average numbers for comparison (and to show
why they are rejected).

Run:
    python analyse_photodiode.py                # uses .con files in this folder
    python analyse_photodiode.py --from-npz     # uses cached aux_01/02.npz

Outputs (this folder): results_summary.txt, results.json, per_trial_lags.csv,
fig_onsets.png, fig_lag_distributions.png.
"""
from __future__ import annotations
import argparse, json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import photodiode_lib as pdl

HERE = os.path.dirname(os.path.abspath(__file__))

# screen assignment per recording (see photodiode_lib docstring)
ROLE = {
    "01": {"ch232": "stim", "ch233": "proj"},   # 232 high=stim, 233 low=proj
    "02": {"ch232": "proj", "ch233": "stim"},   # 232 high=proj, 233 low=stim
}
GREEN, ORANGE, BLUE, INK = "#1baf7a", "#eb6834", "#2a78d6", "#222"


def get_data(from_npz):
    d = {}
    for tag in ("01", "02"):
        npz = os.path.join(HERE, f"aux_{tag}.npz")
        con = os.path.join(HERE, f"sub-photodiode_{tag}.con")
        if from_npz or os.path.exists(npz):
            z = np.load(npz)
            d[tag] = {k: z[k] for k in z.files}
        else:
            print(f"reading {con} ...", flush=True)
            d[tag] = pdl.load_con_channels(con)
            np.savez_compressed(npz, **d[tag])
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-npz", action="store_true")
    args = ap.parse_args()
    data = get_data(args.from_npz)
    sf = float(data["01"]["sfreq"])

    L = []  # summary text lines
    def say(*a):
        s = " ".join(str(x) for x in a); print(s); L.append(s)

    say("=" * 78)
    say("PHOTODIODE / TRIGGER TIMING  --  two swapped recordings")
    say("=" * 78)
    say(f"sampling {sf:g} Hz  (timing resolution {1000/sf:g} ms)")
    say("LOW-sensitivity channel 233 is the reference instrument (clean onsets).")
    say("HIGH-sensitivity channel 232 resolves sub-frame flicker -> shown for")
    say("comparison only, not used for the headline numbers.")
    say("")

    per_trial = {}
    prim = {}   # primary low-sens lags
    hi = {}     # high-sens lags

    for tag in ("01", "02"):
        z = data[tag]
        trig = pdl.rising_edges(z["ch224"], sf)
        low_role = ROLE[tag]["ch233"]
        high_role = ROLE[tag]["ch232"]
        low = pdl.rising_edges(z["ch233"], sf)
        # high-sens: envelope if it's the projector (pulse train), else plain
        if high_role == "proj":
            high = pdl.envelope_onsets(z["ch232"], sf)
        else:
            high = pdl.rising_edges(z["ch232"], sf)

        lag_low = pdl.pair_lag_ms(trig, low, sf)
        lag_high = pdl.pair_lag_ms(trig, high, sf)
        prim[low_role] = lag_low
        hi[high_role] = lag_high
        per_trial[f"trig_to_{low_role}_LOW_{tag}"] = lag_low
        per_trial[f"trig_to_{high_role}_HIGH_{tag}"] = lag_high

        say(f"--- recording {tag} : LOW=233={low_role}, HIGH=232={high_role} ---")
        say(f"  trigger edges {trig.size}, low {low.size}, high {high.size} "
            f"(screen channels carry 1 extra: the start-flash)")
        say("  " + pdl.fmt(pdl.describe(lag_low, f"trig->{low_role} (LOW,clean)")))
        say("  " + pdl.fmt(pdl.describe(lag_high, f"trig->{high_role} (HIGH,flicker)")))
        say("")

    # ---- headline: LOW-sensitivity only ---------------------------------- #
    ts = pdl.describe(prim["stim"], "trig->STIMULUS  (LOW)")
    tp = pdl.describe(prim["proj"], "trig->PROJECTOR (LOW)")
    stim_proj = tp["mean_ms"] - ts["mean_ms"]
    say("=" * 78)
    say("HEADLINE  (low-sensitivity channel, the trustworthy instrument)")
    say("=" * 78)
    say("  " + pdl.fmt(ts))
    say("  " + pdl.fmt(tp))
    say(f"  stimulus monitor -> projector : {stim_proj:+.3f} ms  "
        f"(projector is {stim_proj:+.2f} ms behind the monitor, "
        f"{stim_proj/(1000/120):.2f} frame at 120 Hz)")
    say("")
    say("  Interpretation: the projector is the ground truth for when the")
    say("  participant sees the stimulus. The MEG trigger (224) precedes that")
    say(f"  by {tp['mean_ms']:.2f} ms. Both onsets are stable across the session")
    say("  and essentially jitter-free, so a CONSTANT correction is sufficient.")
    say("")

    # ---- comparison: high-sens + counterbalance -------------------------- #
    cb_proj = 0.5 * (prim["proj"].mean() + hi["proj"].mean())
    cb_stim = 0.5 * (prim["stim"].mean() + hi["stim"].mean())
    say("-" * 78)
    say("COMPARISON  (high-sensitivity channel and the counterbalance average)")
    say("-" * 78)
    say(f"  trig->projector : LOW {prim['proj'].mean():+.2f}  HIGH {hi['proj'].mean():+.2f}"
        f"  -> counterbalance mean {cb_proj:+.2f}")
    say(f"  trig->stimulus  : LOW {prim['stim'].mean():+.2f}  HIGH {hi['stim'].mean():+.2f}"
        f"  -> counterbalance mean {cb_stim:+.2f}")
    say(f"  stim->proj by counterbalance : {cb_proj - cb_stim:+.2f} ms   "
        f"(vs {stim_proj:+.2f} ms from low-sens)")
    say("")
    say("  The high-sensitivity numbers are LATER and far noisier because that")
    say("  channel triggers on sub-frame flicker, not on the perceptual onset")
    say(f"  (e.g. stim monitor HIGH sd = {hi['stim'].std(ddof=1):.2f} ms vs LOW "
        f"sd = {prim['stim'].std(ddof=1):.2f} ms). Averaging them in would inject")
    say("  that artefact, so the counterbalance average is REJECTED in favour of")
    say("  the clean low-sensitivity channel. The swap's real value was giving")
    say("  the low-sensitivity channel a clean look at BOTH screens.")

    # ---- write outputs --------------------------------------------------- #
    with open(os.path.join(HERE, "results_summary.txt"), "w") as f:
        f.write("\n".join(L) + "\n")

    results = {
        "sfreq_hz": sf,
        "headline_low_sensitivity": {
            "trig_to_stimulus_ms": ts, "trig_to_projector_ms": tp,
            "stimulus_to_projector_ms": stim_proj,
        },
        "comparison": {
            "trig_to_projector_high_ms": pdl.describe(hi["proj"]),
            "trig_to_stimulus_high_ms": pdl.describe(hi["stim"]),
            "counterbalance_trig_to_projector_ms": cb_proj,
            "counterbalance_trig_to_stimulus_ms": cb_stim,
        },
        "recommended_corrections_ms": {
            "trigger_to_projector": tp["mean_ms"],
            "trigger_to_stimulus": ts["mean_ms"],
            "stimulus_to_projector": stim_proj,
        },
    }
    with open(os.path.join(HERE, "results.json"), "w") as f:
        json.dump(results, f, indent=2)

    # per-trial CSV (ragged -> pad)
    cols = list(per_trial); m = max(len(v) for v in per_trial.values())
    import csv
    with open(os.path.join(HERE, "per_trial_lags.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for i in range(m):
            w.writerow([f"{per_trial[c][i]:.3f}" if i < len(per_trial[c]) else ""
                        for c in cols])

    _figures(data, sf, prim, hi)
    say("")
    say("wrote results_summary.txt, results.json, per_trial_lags.csv, "
        "fig_onsets.png, fig_lag_distributions.png")


def _figures(data, sf, prim, hi):
    # onset overlays
    def trig_on(z):
        return pdl.rising_edges(z["ch224"], sf)
    pre, post = int(0.012 * sf), int(0.05 * sf)
    tt = np.arange(-pre, post) / sf * 1000
    fig, ax = plt.subplots(2, 2, figsize=(14, 8))
    panels = [("01", "ch233", "rec01  LOW 233 = projector", GREEN),
              ("01", "ch232", "rec01  HIGH 232 = stim monitor", ORANGE),
              ("02", "ch233", "rec02  LOW 233 = stim monitor", GREEN),
              ("02", "ch232", "rec02  HIGH 232 = projector (pulse train)", ORANGE)]
    for axi, (tag, ch, title, col) in zip(ax.ravel(), panels):
        z = data[tag]; on = trig_on(z); x = z[ch].astype(float)
        segs = np.array([x[k-pre:k+post] for k in on[5:205]
                         if x[k-pre:k+post].size == pre+post])
        for s in segs[:120]:
            axi.plot(tt, s, color=col, lw=.3, alpha=.15)
        axi.plot(tt, segs.mean(0), "k", lw=1.5)
        axi.axvline(0, color=BLUE, ls="--", lw=.8)
        axi.axhline(2.5, color="r", ls=":", lw=.6)
        axi.set_title(title, fontsize=10)
        axi.set_xlabel("ms after trigger onset"); axi.set_ylabel("V")
    fig.suptitle("Onset overlays (200 trials). LOW sens = clean step; "
                 "HIGH sens = sub-frame flicker + jitter", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig_onsets.png"), dpi=110)

    # lag distributions
    fig, ax = plt.subplots(1, 2, figsize=(14, 4.5))
    ax[0].hist(prim["stim"], bins=np.arange(0, 6, 0.5), color=BLUE, alpha=.75,
               label=f"trig->stim (LOW)  {prim['stim'].mean():+.2f} ms")
    ax[0].hist(prim["proj"], bins=np.arange(6, 12, 0.5), color=GREEN, alpha=.75,
               label=f"trig->proj (LOW)  {prim['proj'].mean():+.2f} ms")
    ax[0].set_title("Clean low-sensitivity lags"); ax[0].legend(fontsize=9)
    ax[0].set_xlabel("ms after trigger"); ax[0].set_ylabel("trials")
    ax[1].hist(hi["stim"], bins=np.arange(0, 32, 1), color=ORANGE, alpha=.6,
               label=f"trig->stim HIGH  sd {hi['stim'].std(ddof=1):.1f}")
    ax[1].hist(hi["proj"], bins=np.arange(0, 32, 1), color="#b36", alpha=.5,
               label=f"trig->proj HIGH  sd {hi['proj'].std(ddof=1):.1f}")
    ax[1].set_title("High-sensitivity lags (flicker-contaminated, rejected)")
    ax[1].legend(fontsize=9); ax[1].set_xlabel("ms after trigger")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig_lag_distributions.png"), dpi=110)


if __name__ == "__main__":
    main()
