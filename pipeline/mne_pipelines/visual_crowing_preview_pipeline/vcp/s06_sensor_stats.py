"""Stage 06 - sensor-space group statistics.

Analyses (each for preview- and target-locked data):
  A. Linear effect of crowding (1..4): per-subject regression slope at every
     sensor x time -> spatio-temporal cluster one-sample t-test vs 0.
  B. Linear effect of connectedness (1..4): same approach.
  C. Crowding x Connectedness interaction: per-subject difference-of-
     differences using extremes ((c4-c1)|conn4 - (c4-c1)|conn1) -> cluster
     one-sample t.
  D. Hemifield (side L vs R): paired cluster t.

Outputs cluster tables (tsv), cluster masks (npy) and summary figures.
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


def _load_epochs(cfg, sub, lock):
    f = cfg.deriv_root / "epochs" / f"sub-{sub}" / \
        f"sub-{sub}_task-vcp_lock-{lock}-epo.fif"
    if not f.exists():
        return None
    return mne.read_epochs(f, preload=True, verbose="ERROR")


def _crop_window(cfg, lock):
    st = cfg.stats_cfg
    key = "tail_window_preview" if lock == "preview" else "tail_window_target"
    return st.get(key, [0.0, 0.5])


def subject_maps(cfg: Cfg, subs, lock):
    """Compute per-subject slope maps and contrasts.
    Returns dict name -> (X array subjects x times x channels, info, times)"""
    slopes_crwd, slopes_conn, inter, side_d = [], [], [], []
    info = times = None
    used = []
    tmin, tmax = _crop_window(cfg, lock)
    for sub in subs:
        ep = _load_epochs(cfg, sub, lock)
        if ep is None:
            continue
        ep.crop(tmin, tmax)
        if info is None:
            info, times = ep.info, ep.times
        md = ep.metadata

        def cond_mean(query):
            try:
                sel = ep[query]
            except Exception:
                return None
            return sel.get_data(picks="meg").mean(axis=0) if len(sel) >= 5 \
                else None

        # A/B: slopes across 4 levels
        def slope(factor):
            means, levels = [], []
            for lv in (1, 2, 3, 4):
                m = cond_mean(f"{factor} == {lv}")
                if m is not None:
                    means.append(m)
                    levels.append(lv)
            if len(means) < 3:
                return None
            x = np.array(levels, float)
            x = x - x.mean()
            Y = np.stack(means)                      # levels x ch x time
            b = (x[:, None, None] * Y).sum(0) / (x ** 2).sum()
            return b                                  # ch x time

        b_c = slope("crowding")
        b_k = slope("connection")

        # C: interaction extremes
        cells = {}
        for c in (1, 4):
            for k in (1, 4):
                cells[(c, k)] = cond_mean(f"crowding=={c} and connection=={k}")
        it = None
        if all(v is not None for v in cells.values()):
            it = (cells[(4, 4)] - cells[(1, 4)]) - \
                 (cells[(4, 1)] - cells[(1, 1)])

        # D: side
        sl, sr = cond_mean("side == -1"), cond_mean("side == 1")
        sd = sl - sr if (sl is not None and sr is not None) else None

        if b_c is not None:
            slopes_crwd.append(b_c)
        if b_k is not None:
            slopes_conn.append(b_k)
        if it is not None:
            inter.append(it)
        if sd is not None:
            side_d.append(sd)
        used.append(sub)

    def pack(lst):
        if len(lst) < 5:
            return None
        X = np.stack(lst)                 # subj x ch x time
        return np.transpose(X, (0, 2, 1))  # subj x time x ch
    return dict(crowding_slope=pack(slopes_crwd),
                connection_slope=pack(slopes_conn),
                interaction=pack(inter), side=pack(side_d)), info, times, used


def run_lock(cfg: Cfg, subs, lock, out_dir):
    maps, info, times, used = subject_maps(cfg, subs, lock)
    if info is None:
        print(f"{lock}: no data")
        return []
    adjacency, ch_names = mne.channels.find_ch_adjacency(info, None)
    # template adjacency (e.g. KIT-208) may include channels absent from the
    # data (dead/excluded); subset it to the epochs' channel set
    data_names = [info["ch_names"][p]
                  for p in mne.pick_types(info, meg=True)]
    if len(ch_names) != len(data_names):
        import scipy.sparse as sp
        idx = [ch_names.index(n) for n in data_names if n in ch_names]
        A = sp.csr_matrix(adjacency)[idx][:, idx].tocoo()
        adjacency = A
        print(f"adjacency subset {len(ch_names)} -> {len(idx)} channels")
    st = cfg.stats_cfg
    rows = []
    for name, X in maps.items():
        if X is None:
            print(f"{lock}/{name}: not enough subjects")
            continue
        n = X.shape[0]
        from scipy import stats as sps
        t_thresh = sps.t.ppf(1 - st.get("p_threshold", 0.05) / 2, n - 1)
        T, clusters, pvals, _ = spatio_temporal_cluster_1samp_test(
            X, adjacency=adjacency, threshold=t_thresh,
            n_permutations=st.get("n_permutations", 1000), tail=0,
            n_jobs=cfg.n_jobs, seed=42, out_type="mask", verbose="ERROR")
        good = np.where(pvals < st.get("cluster_alpha", 0.05))[0]
        np.save(out_dir / f"{lock}_{name}_Tobs.npy", T)
        for gi in good:
            mask = clusters[gi]
            t_inds, ch_inds = np.where(mask)
            rows.append(dict(
                lock=lock, effect=name, cluster=int(gi),
                p=float(pvals[gi]), n_subjects=n,
                tmin_ms=float(times[t_inds.min()] * 1000),
                tmax_ms=float(times[t_inds.max()] * 1000),
                n_channels=int(len(np.unique(ch_inds))),
                peak_ms=float(times[t_inds[np.argmax(
                    np.abs(T[mask]))]] * 1000) if mask.any() else np.nan,
            ))
            np.save(out_dir / f"{lock}_{name}_cluster{gi}_mask.npy", mask)
        # summary figure: T map at peak
        fig, ax = plt.subplots(figsize=(6, 3))
        ax.plot(times * 1000, np.abs(T).max(axis=1))
        ax.set(title=f"{lock} {name}: max |T| over sensors "
                     f"({len(good)} sig clusters, n={n})",
               xlabel="Time (ms)", ylabel="max |T|")
        fig.tight_layout()
        fig.savefig(out_dir / f"{lock}_{name}_Tmax.png", dpi=150)
        plt.close(fig)
        print(f"{lock}/{name}: n={n}, {len(good)} significant clusters "
              f"({[float(f'{pvals[g]:.4f}') for g in good]})")
    return rows


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man)
    out_dir = cfg.deriv_root / "stats_sensor"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for lock in LOCKS:
        rows += run_lock(cfg, subs, lock, out_dir)
    pd.DataFrame(rows).to_csv(out_dir / "cluster_table.tsv", sep="\t",
                              index=False)
    print(f"Cluster table -> {out_dir / 'cluster_table.tsv'}")


if __name__ == "__main__":
    main()
