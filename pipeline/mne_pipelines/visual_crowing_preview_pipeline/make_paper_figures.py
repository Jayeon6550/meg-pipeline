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
def _load_stim(path):
    """Load a stimulus jpg crisply: grayscale, level-stretch to remove JPEG
    ringing around the glyphs, 3x lanczos upsample."""
    from PIL import Image
    import numpy as np
    im = Image.open(path).convert("L")
    im = im.resize((im.width * 3, im.height * 3), Image.LANCZOS)
    a = np.asarray(im, float) / 255.0
    a = np.clip((a - 0.12) / (0.82 - 0.12), 0.0, 1.0)   # levels: kill halos
    return a


def fig1():
    # NOTE (2026-09-06): word items are NESTED within crowding level (each
    # crwdN folder holds its own 20-word set; verified: clean_crwd1 and
    # clean_crwd2 share zero words). A single item therefore cannot span the
    # full 4x4; instead each COLUMN shows one example word of that crowding
    # level across all four connectedness levels (index consistent within a
    # folder, so the word is constant down a column).
    stim_root = Path("C:/Users/hz3752/neurowaves-lab-documentation/"
                     "experiments/psychtoolbox/visual_crowding_preview/"
                     "stimuli_images")
    item = 1                                     # example item per column
    fig, axes = plt.subplots(4, 4, figsize=(10, 5.6))
    found_any = False
    for i, con in enumerate((1, 2, 3, 4)):
        for j, crwd in enumerate((1, 2, 3, 4)):
            ax = axes[i, j]
            ax.axis("off")
            cand = (stim_root / f"crwd{crwd}" /
                    f"Img_{item:03d}_con{con}_crwd{crwd}.jpg")
            if cand.exists():
                ax.imshow(_load_stim(cand), cmap="gray", vmin=0, vmax=1,
                          interpolation="lanczos")
                found_any = True
            if i == 0:
                ax.set_title(f"crowding {crwd}", fontsize=10, pad=8)
            if j == 0:
                ax.text(-0.10, 0.5, f"conn {con}", rotation=90,
                        transform=ax.transAxes, va="center", fontsize=10)
    fig.subplots_adjust(wspace=0.06, hspace=0.02,
                        left=0.05, right=0.98, top=0.90, bottom=0.02)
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
    # Layout: one column per ROI; left hemisphere on TOP, right hemisphere
    # directly BELOW it, same time axis and same per-column amplitude scale,
    # so lh/rh compare one-to-one.
    bases = ["fusiform", "lateraloccipital", "superiortemporal"]
    for lock in ("preview", "target"):
        sub = ga[ga.lock == lock]
        fig, axes = plt.subplots(2, 3, figsize=(10.5, 5.2), sharex=True)
        colors = plt.cm.viridis(np.linspace(0.1, 0.9, 4))
        for j, base in enumerate(bases):
            for i, hemi in enumerate(("lh", "rh")):
                ax = axes[i, j]
                roi = f"{base}-{hemi}"
                for ci, c in enumerate(conds):
                    g = sub[(sub.roi == roi) & (sub.cond == c)]
                    ax.plot(g.time * 1000, g.value, color=colors[ci],
                            lw=1.1, label=f"crwd {ci+1}")
                ax.set_title(roi, fontsize=8)
                ax.axvline(0, color="k", lw=0.5)
            lo = min(axes[0, j].get_ylim()[0], axes[1, j].get_ylim()[0])
            hi = max(axes[0, j].get_ylim()[1], axes[1, j].get_ylim()[1])
            axes[0, j].set_ylim(lo, hi)
            axes[1, j].set_ylim(lo, hi)
        axes[0, 0].legend(fontsize=6)
        for ax in axes[-1]:
            ax.set_xlabel("Time (ms)")
        axes[0, 0].set_ylabel("dSPM (left hemisphere)")
        axes[1, 0].set_ylabel("dSPM (right hemisphere)")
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
