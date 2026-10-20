"""
Stage 07 -- Cortical surface renderings.

Figure 5  Source estimates for every condition x inverse method
Figure 7  Significant permutation clusters

Each brain is rendered off-screen with PyVista and the resulting bitmaps are
assembled into a single multi-panel figure with matplotlib, so the layout is
under our control rather than the 3-D backend's.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

os.environ.setdefault("MNE_3D_OPTION_ANTIALIAS", "true")

sys.path.insert(0, str(Path(__file__).resolve().parent))

import avm_config as cfg  # noqa: E402

plt = cfg.apply_rc()
import matplotlib.gridspec as gridspec  # noqa: E402
import matplotlib.image as mpimg  # noqa: E402

import mne  # noqa: E402

mne.set_log_level("ERROR")

SRC_DIR = cfg.DERIV_DIR / "source"
ST_DIR = cfg.DERIV_DIR / "stats"
TMP = cfg.FIG_DIR / "_brains"
TMP.mkdir(parents=True, exist_ok=True)

BRAIN_SIZE = (1000, 620)
MM = 1 / 25.4
METHODS = ["dSPM", "eLORETA", "LCMV"]
CM = {c: v["color"] for c, v in cfg.CONDITIONS.items()}


def _backend():
    for b in ("pyvistaqt", "notebook"):
        try:
            mne.viz.set_3d_backend(b)
            return b
        except Exception:
            continue
    raise RuntimeError("no usable 3-D backend")


def render(stc, out_png, initial_time, clim, colormap="hot",
           views=("lateral", "medial"), title=None):
    """Render one STC to a PNG and return the path."""
    if out_png.exists():
        return out_png
    brain = stc.plot(
        subject="fsaverage", subjects_dir=str(cfg.SUBJECTS_DIR), hemi="split",
        views=list(views), surface="inflated", size=BRAIN_SIZE,
        background="white", foreground="black", cortex="low_contrast",
        colormap=colormap, clim=clim, initial_time=initial_time,
        time_viewer=False, show_traces=False, colorbar=False,
        smoothing_steps=7, time_label=None, verbose=False,
    )
    if title:
        brain.add_text(0.02, 0.93, title, "t", font_size=13, color="black")
    brain.save_image(str(out_png))
    brain.close()
    return out_png


# ==========================================================================
# Figure 5 -- source estimates
# ==========================================================================
def figure5():
    import pandas as pd

    peaks = pd.read_csv(cfg.RESULTS_DIR / "table_source_peaks.csv")
    _backend()

    pngs = {}
    for cond in cfg.CONDITIONS:
        for method in METHODS:
            stc = mne.read_source_estimate(str(SRC_DIR / f"{cond}_{method}"),
                                           subject="fsaverage")
            row = peaks[(peaks.condition == cond) & (peaks.method == method)]
            t = float(row["latency_ms"].iloc[0]) / 1000.0
            clim = dict(kind="percent", lims=[93, 97, 99.9])
            p = render(stc, TMP / f"f5_{cond}_{method}.png", t, clim)
            pngs[(cond, method)] = (p, t)
            print(f"  rendered {cond} / {method} at {t * 1000:.0f} ms")

    fig = plt.figure(figsize=(180 * MM, 132 * MM))
    gs = gridspec.GridSpec(3, 3, figure=fig, hspace=0.10, wspace=0.02,
                           left=0.055, right=0.995, top=0.925, bottom=0.01)
    for r, cond in enumerate(cfg.CONDITIONS):
        for c, method in enumerate(METHODS):
            ax = fig.add_subplot(gs[r, c])
            path, t = pngs[(cond, method)]
            ax.imshow(mpimg.imread(path))
            ax.set_xticks([])
            ax.set_yticks([])
            for s in ax.spines.values():
                s.set_visible(False)
            if r == 0:
                ax.set_title(method, fontsize=9, pad=4)
            ax.text(0.5, -0.015, f"{t * 1000:.0f} ms", transform=ax.transAxes,
                    ha="center", va="top", fontsize=6.5, color="0.25")
            if c == 0:
                ax.text(-0.035, 0.5, cond, transform=ax.transAxes, rotation=90,
                        ha="right", va="center", fontsize=9, color=CM[cond],
                        fontweight="bold")
    fig.suptitle("Source estimates at the peak of each response "
                 "(inflated fsaverage; lateral and medial views)",
                 fontsize=8.5, y=0.982)
    out = cfg.FIG_DIR / f"figure5_source_estimates.{cfg.FIG_FORMAT}"
    fig.savefig(out, dpi=cfg.DPI)
    fig.savefig(cfg.FIG_DIR / "figure5_source_estimates.pdf")
    plt.close(fig)
    print(f"  wrote {out.name}")


# ==========================================================================
# Figure 7 -- statistics
# ==========================================================================
def _cluster_stc(npz_path, alpha=0.05):
    """Build an STC of t (or F) values masked to significant clusters."""
    z = np.load(npz_path)
    T = z["T_obs"]                              # times x sources
    times = z["times"]
    verts = [z["vertices_lh"], z["vertices_rh"]]
    if "cluster_offsets" not in z:
        return None, None
    p = z["p_values"]
    ct, cv, offs = (z["cluster_time_idx"], z["cluster_space_idx"],
                    z["cluster_offsets"])
    mask = np.zeros_like(T, dtype=bool)
    for i in np.where(p < alpha)[0]:
        s, e = offs[i], offs[i + 1]
        mask[ct[s:e], cv[s:e]] = True
    data = np.where(mask, np.abs(T), 0.0).T     # sources x times
    stc = mne.SourceEstimate(data, verts, tmin=float(times[0]),
                             tstep=float(times[1] - times[0]),
                             subject="fsaverage")
    return stc, times


def figure7():
    _backend()
    panels = []
    for cond in cfg.CONDITIONS:
        f = ST_DIR / f"activation_{cond}_cluster.npz"
        if not f.exists():
            continue
        stc, times = _cluster_stc(f)
        if stc is None or stc.data.max() == 0:
            print(f"  no significant cluster for {cond}")
            continue
        ti = int(np.argmax(stc.data.sum(axis=0)))
        t = float(stc.times[ti])
        vmax = float(np.percentile(stc.data[stc.data > 0], 99.5))
        clim = dict(kind="value", lims=[vmax * 0.35, vmax * 0.6, vmax])
        p = render(stc, TMP / f"f7_activation_{cond}.png", t, clim,
                   colormap="YlOrRd")
        panels.append((f"{cond} > baseline", p, t))
        print(f"  rendered activation {cond} at {t * 1000:.0f} ms")

    if not panels:
        print("  nothing to plot")
        return

    n = len(panels)
    fig = plt.figure(figsize=(180 * MM, 46 * MM * n))
    gs = gridspec.GridSpec(n, 1, figure=fig, hspace=0.12, left=0.05,
                           right=0.995, top=0.94, bottom=0.01)
    for i, (name, path, t) in enumerate(panels):
        ax = fig.add_subplot(gs[i])
        ax.imshow(mpimg.imread(path))
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
        cond = name.split(" ")[0]
        ax.text(-0.02, 0.5, name, transform=ax.transAxes, rotation=90,
                ha="right", va="center", fontsize=8, color=CM.get(cond, "k"),
                fontweight="bold")
        ax.text(0.5, -0.01, f"peak cluster extent at {t * 1000:.0f} ms",
                transform=ax.transAxes, ha="center", va="top", fontsize=6.5,
                color="0.25")
    fig.suptitle("Significant spatio-temporal clusters "
                 "(|t|, cluster-corrected p < 0.05)", fontsize=8.5, y=0.985)
    out = cfg.FIG_DIR / f"figure7_statistics.{cfg.FIG_FORMAT}"
    fig.savefig(out, dpi=cfg.DPI)
    fig.savefig(cfg.FIG_DIR / "figure7_statistics.pdf")
    plt.close(fig)
    print(f"  wrote {out.name}")


def main():
    cfg.banner("Generating cortical surface figures")
    for fn in (figure5, figure7):
        try:
            fn()
        except Exception as exc:
            import traceback
            print(f"  {fn.__name__} FAILED: {exc}")
            traceback.print_exc()
    print("\nStage 07 complete.")


if __name__ == "__main__":
    main()
