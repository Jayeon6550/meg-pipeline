"""Stage 09 - group source statistics.

A. ROI analyses: per subject/ROI/lock, mean dSPM value in analysis window
   per condition -> repeated-measures ANOVA (crowding; connection) and
   linear-trend t-tests; long table + figures.
B. Whole-brain: per-subject crowding slope STCs -> spatio-temporal cluster
   one-sample t-test on fsaverage (ico-4 morphed grade vertices).
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import mne
from mne.stats import spatio_temporal_cluster_1samp_test

from .config import Cfg, load_manifest, subject_list

LOCKS = ("preview", "target")


def roi_stats(cfg: Cfg, subs, out_dir):
    frames = []
    for sub in subs:
        f = cfg.deriv_root / "source" / f"sub-{sub}" / \
            f"sub-{sub}_roi_timecourses.tsv"
        if f.exists():
            frames.append(pd.read_csv(f, sep="\t",
                                      dtype={"subject": str}))
    if not frames:
        print("No ROI time courses found")
        return
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(out_dir / "roi_timecourses_all.tsv", sep="\t", index=False)

    st = cfg.stats_cfg
    rows = []
    for lock in LOCKS:
        w = st.get("tail_window_preview" if lock == "preview"
                   else "tail_window_target", [0.0, 0.5])
        d = df[(df.lock == lock) & (df.time >= w[0]) & (df.time <= w[1])]
        for factor, conds in [("crowding", [f"crwd{i}" for i in range(1, 5)]),
                              ("connection", [f"conn{i}" for i in range(1, 5)])]:
            dd = d[d.cond.isin(conds)]
            agg = dd.groupby(["subject", "roi", "cond"])["value"] \
                .mean().reset_index()
            for roi, g in agg.groupby("roi"):
                piv = g.pivot(index="subject", columns="cond",
                              values="value").dropna()
                if piv.shape[0] < 5 or piv.shape[1] < 4:
                    continue
                X = piv[conds].to_numpy()
                # linear trend
                lv = np.arange(1, 5) - 2.5
                slope = (X * lv).sum(axis=1) / (lv ** 2).sum()
                from scipy import stats as sps
                t, p = sps.ttest_1samp(slope, 0.0)
                # rmANOVA
                F, pF = mne.stats.f_mway_rm(
                    X[:, :, np.newaxis], factor_levels=[4],
                    effects="A", return_pvals=True)
                rows.append(dict(lock=lock, factor=factor, roi=roi,
                                 n=piv.shape[0],
                                 slope_mean=float(slope.mean()),
                                 t=float(t), p_t=float(p),
                                 F=float(np.squeeze(F)),
                                 p_F=float(np.squeeze(pF))))
    res = pd.DataFrame(rows).sort_values(["lock", "factor", "p_F"])
    res.to_csv(out_dir / "roi_stats.tsv", sep="\t", index=False)
    print(res.head(20).to_string())

    # ROI grand-average time-course figure per lock/factor
    ga = df.groupby(["lock", "cond", "roi", "time"])["value"] \
        .mean().reset_index()
    for lock in LOCKS:
        for factor, conds in [("crowding", [f"crwd{i}" for i in range(1, 5)]),
                              ("connection", [f"conn{i}" for i in range(1, 5)])]:
            sel = ga[(ga.lock == lock) & (ga.cond.isin(conds))]
            rois = sorted(sel.roi.unique())
            if not rois:
                continue
            ncol = 4
            nrow = int(np.ceil(len(rois) / ncol))
            fig, axes = plt.subplots(nrow, ncol,
                                     figsize=(4 * ncol, 2.6 * nrow),
                                     squeeze=False, sharex=True)
            for ax, roi in zip(axes.flat, rois):
                for c in conds:
                    gg = sel[(sel.roi == roi) & (sel.cond == c)]
                    ax.plot(gg.time * 1000, gg.value, label=c, lw=1)
                ax.set_title(roi, fontsize=8)
                ax.axvline(0, color="k", lw=0.5)
            axes.flat[0].legend(fontsize=6)
            fig.suptitle(f"{lock}-locked ROI dSPM by {factor}")
            fig.tight_layout()
            fig.savefig(out_dir / f"roi_{lock}_{factor}.png", dpi=150)
            plt.close(fig)


def wholebrain_crowding(cfg: Cfg, subs, out_dir):
    """Cluster test on per-subject crowding slope STCs (preview lock)."""
    st = cfg.stats_cfg
    for lock in LOCKS:
        Xs, times = [], None
        for sub in subs:
            sdir = cfg.deriv_root / "source" / f"sub-{sub}"
            stcs = {}
            for c in range(1, 5):
                f = sdir / f"sub-{sub}_lock-{lock}_crwd{c}-lh.stc"
                if f.exists():
                    stcs[c] = mne.read_source_estimate(
                        str(f).replace("-lh.stc", ""))
            if len(stcs) < 4:
                continue
            lv = np.array([1, 2, 3, 4], float) - 2.5
            data = np.stack([stcs[c].data for c in (1, 2, 3, 4)])
            slope = (lv[:, None, None] * data).sum(0) / (lv ** 2).sum()
            Xs.append(slope.T)          # times x vertices
            times = stcs[1].times
        if len(Xs) < 5:
            print(f"{lock}: <5 subjects with STCs; skipping whole-brain")
            continue
        X = np.stack(Xs)
        w = st.get("tail_window_preview" if lock == "preview"
                   else "tail_window_target", [0.0, 0.5])
        tmask = (times >= w[0]) & (times <= w[1])
        X = X[:, tmask]
        adjacency = mne.spatial_src_adjacency(
            mne.setup_source_space("fsaverage", spacing="ico4",
                                   subjects_dir=str(cfg.deriv_root /
                                                    "fs_subjects"),
                                   add_dist=False, verbose="ERROR"))
        from scipy import stats as sps
        thr = sps.t.ppf(1 - 0.05 / 2, X.shape[0] - 1)
        T, clusters, pvals, _ = spatio_temporal_cluster_1samp_test(
            X, adjacency=adjacency, threshold=thr,
            n_permutations=st.get("n_permutations", 1000),
            n_jobs=cfg.n_jobs, seed=42, buffer_size=None, verbose="ERROR")
        good = np.where(pvals < st.get("cluster_alpha", 0.05))[0]
        np.save(out_dir / f"wb_{lock}_crowding_T.npy", T)
        rows = []
        for gi in good:
            t_inds, v_inds = clusters[gi]
            rows.append(dict(lock=lock, cluster=int(gi),
                             p=float(pvals[gi]),
                             tmin_s=float(times[tmask][t_inds.min()]),
                             tmax_s=float(times[tmask][t_inds.max()]),
                             n_vertices=int(len(np.unique(v_inds)))))
        pd.DataFrame(rows).to_csv(out_dir / f"wb_{lock}_clusters.tsv",
                                  sep="\t", index=False)
        print(f"{lock}: whole-brain crowding slope, n={X.shape[0]}, "
              f"{len(good)} significant clusters")


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man)
    out_dir = cfg.deriv_root / "stats_source"
    out_dir.mkdir(parents=True, exist_ok=True)
    roi_stats(cfg, subs, out_dir)
    wholebrain_crowding(cfg, subs, out_dir)


if __name__ == "__main__":
    main()
