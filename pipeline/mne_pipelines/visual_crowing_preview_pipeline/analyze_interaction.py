#!/usr/bin/env python
"""Characterize the significant target-locked crowding x connectedness
interaction clusters: per-subject mean RMS amplitude over each cluster's
sensors/time per design cell -> direction summary + figure (fig6)."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import mne

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg, load_manifest, subject_list

cfg = Cfg()
man = load_manifest(cfg)
subs = subject_list(cfg, man)
sdir = cfg.deriv_root / "stats_sensor"
lock = "target"
w = cfg.stats_cfg.get("tail_window_target", [0.0, 0.5])

masks = sorted(sdir.glob(f"{lock}_interaction_cluster*_mask.npy"))
print(f"{len(masks)} interaction cluster masks")

rows = []
for sub in subs:
    f = cfg.deriv_root / "evoked" / f"sub-{sub}" / \
        f"sub-{sub}_lock-{lock}-ave.fif"
    if not f.exists():
        continue
    evs = {e.comment: e for e in mne.read_evokeds(f, verbose="ERROR")}
    for c in range(1, 5):
        for k in range(1, 5):
            ev = evs.get(f"crwd{c}_conn{k}")
            if ev is None:
                continue
            ev = ev.copy().crop(w[0], w[1])
            data = ev.data.T  # time x ch
            for mi, mf in enumerate(masks):
                mask = np.load(mf)
                if mask.shape != data.shape:
                    continue
                rows.append(dict(subject=sub, crowding=c, connection=k,
                                 cluster=mf.stem.split("cluster")[1]
                                 .split("_")[0],
                                 amp=float(data[mask].mean() * 1e15)))
df = pd.DataFrame(rows)
df.to_csv(sdir / "interaction_cell_means.tsv", sep="\t", index=False)

ga = df.groupby(["cluster", "crowding", "connection"])["amp"].agg(
    ["mean", "sem"]).reset_index()
print(ga.to_string(index=False))

clusters = sorted(df.cluster.unique(), key=int)

# cluster metadata (time windows, p) for honest panel titles
ct = pd.read_csv(sdir / "cluster_table.tsv", sep="\t",
                 dtype={"cluster": str})
ct = ct[(ct.lock == lock) & (ct.effect == "interaction")]
ct = ct.set_index("cluster")

# observed interaction T map (time x ch) + sensor info for topomaps
Tobs = np.load(sdir / f"{lock}_interaction_Tobs.npy")
gaf = cfg.deriv_root / "evoked" / "group" / f"group_lock-{lock}-ave.fif"
ev_all = [e for e in mne.read_evokeds(gaf, verbose="ERROR")
          if e.comment == "all"][0].copy().crop(w[0], w[1])

n = len(clusters)
fig, axes = plt.subplots(2, n, figsize=(3.6 * n, 6.6), squeeze=False,
                         constrained_layout=True)
vmax = float(np.percentile(np.abs(Tobs), 99))
im = None
for j, cl in enumerate(clusters):
    mask = np.load(sdir / f"{lock}_interaction_cluster{cl}_mask.npy")
    tsel = mask.any(axis=1)          # time points in cluster
    chsel = mask.any(axis=0)         # channels in cluster
    tvals = Tobs[tsel].mean(axis=0)  # per-channel T, mean over window
    r = ct.loc[cl]
    axt = axes[0][j]
    im, _ = mne.viz.plot_topomap(
        tvals, ev_all.info, axes=axt, show=False, cmap="RdBu_r",
        vlim=(-vmax, vmax), mask=chsel,
        mask_params=dict(marker="o", markerfacecolor="k",
                         markeredgecolor="k", markersize=2.5))
    axt.set_title(f"{int(r.tmin_ms)}–{int(r.tmax_ms)} ms "
                  f"(p = {r.p:g}, {int(r.n_channels)} sensors)", fontsize=9)
cb = fig.colorbar(im, ax=list(axes[0]), shrink=0.75, pad=0.01)
cb.set_label("Interaction T (mean over cluster window)", fontsize=8)

colors = plt.cm.plasma(np.linspace(0.15, 0.85, 4))
for j, (ax, cl) in enumerate(zip(axes[1], clusters)):
    for k in (1, 2, 3, 4):
        g = ga[(ga.cluster == cl) & (ga.connection == k)]
        ax.errorbar(g.crowding, g["mean"], yerr=g["sem"], marker="o", ms=3.5,
                    capsize=2, lw=1.2, color=colors[k - 1], label=f"{k}")
    r = ct.loc[cl]
    ax.set(xlabel="Preview crowding", xticks=[1, 2, 3, 4],
           title=f"{int(r.tmin_ms)}–{int(r.tmax_ms)} ms")
axes[1][0].set_ylabel("Cluster-mean field (fT)")
axes[1][-1].legend(title="Connect.", fontsize=7, title_fontsize=7)
fig.suptitle("Target-locked crowding x connectedness interaction clusters: "
             "sensor topography (top) and cell means (bottom)")
out = Path(__file__).resolve().parent / "manuscript" / "figures"
out.mkdir(parents=True, exist_ok=True)
fig.savefig(out / "fig5_interaction.png", dpi=300, bbox_inches="tight")
fig.savefig(out / "fig5_interaction.pdf", bbox_inches="tight")
print("wrote fig5_interaction")
