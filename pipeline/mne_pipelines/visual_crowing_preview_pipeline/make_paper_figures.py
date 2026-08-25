#!/usr/bin/env python
"""Build publication figures for the VCP manuscript from derivatives.

Run after evoked / sensor-stats / behavior (source optional):
  & "C:/ProgramData/mne-python/1.9.0_0/python.exe" make_paper_figures.py

Writes PNG (300 dpi) + PDF into manuscript/figures/.
  Fig 1  Paradigm & stimuli (uses example stimulus jpgs from Box)
  Fig 2  Behavior: accuracy & d' by crowding x connectedness
  Fig 3  Preview-locked: GFP by crowding + topographies + cluster window
  Fig 4  Target-locked: GFP by crowding + cluster summary
  Fig 5  ROI source time courses (if stage 08/09 outputs exist)
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg  # noqa: E402

import mne  # noqa: E402

cfg = Cfg()
FIG = Path(__file__).resolve().parent / "manuscript" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False})


def save(fig, name):
    fig.savefig(FIG / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {name}")


# ----------------------------------------------------------- Fig 1: stimuli
def fig1():
    stim_root = Path("C:/Users/hz3752/neurowaves-lab-documentation/"
                     "experiments/psychtoolbox/visual_crowding_preview/"
                     "stimuli_images")
    item = "Img_001"
    fig, axes = plt.subplots(4, 4, figsize=(8, 5.4))
    found_any = False
    for i, con in enumerate((1, 2, 3, 4)):
        for j, crwd in enumerate((1, 2, 3, 4)):
            ax = axes[i, j]
            ax.axis("off")
            for cand in [stim_root / f"{item}_con{con}_crwd{crwd}.jpg",
                         stim_root / f"crwd{crwd}" /
                         f"{item}_con{con}_crwd{crwd}.jpg"]:
                if cand.exists():
                    ax.imshow(mpimg.imread(cand), cmap="gray")
                    found_any = True
                    break
            if i == 0:
                ax.set_title(f"crowding {crwd}", fontsize=8)
            if j == 0:
                ax.text(-0.15, 0.5, f"conn {con}", rotation=90,
                        transform=ax.transAxes, va="center", fontsize=8)
    fig.suptitle("Preview stimuli: one item across the 4 x 4 design",
                 fontsize=10)
    if found_any:
        save(fig, "fig1_stimuli")
    else:
        plt.close(fig)
        print("fig1: stimulus images not found; skipped")


# ---------------------------------------------------------- Fig 2: behavior
def fig2():
    f = cfg.deriv_root / "behavior" / "behavior_cells.tsv"
    if not f.exists():
        print("fig2: behavior_cells.tsv missing; skipped")
        return
    cell = pd.read_csv(f, sep="\t", dtype={"subject": str})
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.2))
    for ax, dv, ylab in [(axes[0], "accuracy", "Proportion correct"),
                         (axes[1], "dprime", "d'"),
                         (axes[2], "rt_ms", "Correct RT (ms)")]:
        for k in (1, 2, 3, 4):
            g = cell[cell.connection == k].groupby("crowding")[dv]
            ax.errorbar(g.mean().index, g.mean(), yerr=g.sem(), marker="o",
                        ms=3.5, capsize=2, lw=1, label=f"{k}")
        ax.set(xlabel="Preview crowding level", ylabel=ylab,
               xticks=[1, 2, 3, 4])
    axes[0].legend(title="Connectedness", fontsize=7, title_fontsize=7)
    fig.tight_layout()
    save(fig, "fig2_behavior")


# --------------------------------------------- Fig 3/4: sensor grand means
def fig_sensor(lock, name):
    f = cfg.deriv_root / "evoked" / "group" / f"group_lock-{lock}-ave.fif"
    if not f.exists():
        print(f"{name}: grand averages missing; skipped")
        return
    gas = {e.comment: e for e in mne.read_evokeds(f, verbose="ERROR")}
    fig = plt.figure(figsize=(10.5, 5.6))
    gs = fig.add_gridspec(2, 5, height_ratios=[1.3, 1])
    ax = fig.add_subplot(gs[0, :])
    colors = plt.cm.viridis(np.linspace(0.1, 0.9, 4))
    for c in (1, 2, 3, 4):
        ev = gas.get(f"crwd{c}")
        if ev is None:
            continue
        gfp = np.sqrt((ev.data ** 2).mean(axis=0)) * 1e15
        ax.plot(ev.times * 1000, gfp, color=colors[c - 1],
                label=f"crowding {c}", lw=1.4)
    ax.axvline(0, color="k", lw=0.6)
    ax.set(xlabel="Time (ms)", ylabel="RMS field (fT)",
           title=f"{lock.capitalize()}-locked grand average by preview "
                 f"crowding")
    ax.legend(fontsize=8)
    ev0 = gas.get("all")
    if ev0 is not None:
        for k, t0 in enumerate((0.1, 0.17, 0.25, 0.35, 0.45)):
            axt = fig.add_subplot(gs[1, k])
            ev0.plot_topomap(times=t0, axes=axt, colorbar=False,
                             show=False, time_format="%d ms" % (t0 * 1000)
                             if False else f"{int(t0*1000)} ms")
    fig.tight_layout()
    save(fig, name)


# -------------------------------------------- Figs 6/7: ROI source panels
# (numbering: Fig 5 is the interaction figure from analyze_interaction.py)
def fig_source():
    f = cfg.deriv_root / "stats_source" / "roi_timecourses_all.tsv"
    if not f.exists():
        print("fig6/7: ROI time courses missing; skipped")
        return
    df = pd.read_csv(f, sep="\t")
    rois = ["fusiform-lh", "fusiform-rh", "lateraloccipital-lh",
            "lateraloccipital-rh", "superiortemporal-lh",
            "superiortemporal-rh"]
    conds = [f"crwd{i}" for i in range(1, 5)]
    ga = df[df.cond.isin(conds)].groupby(
        ["lock", "cond", "roi", "time"])["value"].mean().reset_index()
    fignum = {"preview": 6, "target": 7}
    for lock in ("preview", "target"):
        sub = ga[ga.lock == lock]
        fig, axes = plt.subplots(2, 3, figsize=(10.5, 5.2), sharex=True)
        colors = plt.cm.viridis(np.linspace(0.1, 0.9, 4))
        for ax, roi in zip(axes.flat, rois):
            for ci, c in enumerate(conds):
                g = sub[(sub.roi == roi) & (sub.cond == c)]
                ax.plot(g.time * 1000, g.value, color=colors[ci],
                        lw=1.1, label=f"crwd {ci+1}")
            ax.set_title(roi, fontsize=8)
            ax.axvline(0, color="k", lw=0.5)
        axes.flat[0].legend(fontsize=6)
        for ax in axes[-1]:
            ax.set_xlabel("Time (ms)")
        for ax in axes[:, 0]:
            ax.set_ylabel("dSPM")
        fig.suptitle(f"{lock}-locked ROI source activity by crowding")
        fig.tight_layout()
        save(fig, f"fig{fignum[lock]}_source_{lock}")


if __name__ == "__main__":
    fig1()
    fig2()
    fig_sensor("preview", "fig3_preview_sensor")
    fig_sensor("target", "fig4_target_sensor")
    fig_source()
    print("done")
