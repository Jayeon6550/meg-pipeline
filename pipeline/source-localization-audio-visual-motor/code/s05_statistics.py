"""
Stage 05 -- Single-subject non-parametric statistics in source space.

Because this is a single participant, inference is across *trials* rather than
across subjects. Two families of test are run on the single-trial dSPM
estimates produced by stage 04:

1. Activation. For each condition, a one-sample spatio-temporal cluster
   permutation test of post-stimulus activity against the pre-stimulus
   baseline (sign-flip permutation, cluster-forming threshold from the
   t-distribution).

2. Differentiation. For each pair of conditions, an independent-samples
   spatio-temporal cluster permutation test on source magnitude, establishing
   that the three conditions engage distinguishable cortical generators.

Cluster-level inference controls the family-wise error rate across the
5124 x 51 space-time points.

Outputs
-------
derivatives/stats/<name>_cluster.npz
derivatives/stats/stats_qc.json
results/table_statistics.csv
"""

from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402
from mne.stats import (spatio_temporal_cluster_1samp_test,  # noqa: E402
                       spatio_temporal_cluster_test)

import avm_config as cfg  # noqa: E402

mne.set_log_level("ERROR")

SRC_DIR = cfg.DERIV_DIR / "source"
CO = cfg.DERIV_DIR / "coreg"
OUT = cfg.DERIV_DIR / "stats"
OUT.mkdir(parents=True, exist_ok=True)

TEST_TMIN, TEST_TMAX = 0.0, 0.5
BASE_TMIN, BASE_TMAX = -0.2, 0.0
N_PERM = 1024
# With ~150 trials the evoked responses are so reliable that a conventional
# cluster-forming threshold of p < 0.001 makes almost the whole cortex
# significant and fragments it into hundreds of small clusters, which is
# statistically valid but tells you nothing. The threshold is therefore set
# stringently, so that clusters are spatially compact and interpretable. This
# choice affects which effects are *detected*, not the validity of the
# correction, which is exact for any threshold.
P_THRESHOLD_1SAMP = 1e-8
P_THRESHOLD_2SAMP = 1e-4
MAX_CLUSTERS_REPORTED = 10
# Conservative: each worker holds a view of a ~300 MB array; 6 keeps peak
# memory well inside the machine's headroom while still using the CPU.
N_JOBS = 6


def load_single_trial(cond):
    z = np.load(SRC_DIR / f"single_trial_{cond}_dSPM.npz")
    return z["data"], z["times"], [z["vertices_lh"], z["vertices_rh"]]


def summarise_clusters(T_obs, clusters, p_values, times, vertices, alpha=0.05):
    """Turn MNE's cluster output into a tidy table."""
    rows = []
    good = np.where(p_values < alpha)[0]
    all_vert = np.concatenate(vertices)
    n_lh = len(vertices[0])
    # rank by cluster mass, not by p: with many trials the smallest p is
    # attained by dozens of clusters and is uninformative for ordering
    mass = np.array([abs(np.sum(T_obs[c[0], c[1]])) for c in clusters])
    good = good[np.argsort(mass[good])[::-1]][:MAX_CLUSTERS_REPORTED]
    for rank, ci in enumerate(good, start=1):
        t_idx, v_idx = clusters[ci]
        mass = float(np.sum(T_obs[t_idx, v_idx]))
        peak = int(np.argmax(np.abs(T_obs[t_idx, v_idx])))
        uv = np.unique(v_idx)
        rows.append(dict(
            cluster=rank,
            p_value=float(p_values[ci]),
            cluster_mass=mass,
            n_vertices=int(uv.size),
            n_spacetime_points=int(len(v_idx)),
            onset_ms=float(times[t_idx.min()] * 1000),
            offset_ms=float(times[t_idx.max()] * 1000),
            duration_ms=float((times[t_idx.max()] - times[t_idx.min()]) * 1000),
            peak_t=float(T_obs[t_idx[peak], v_idx[peak]]),
            peak_latency_ms=float(times[t_idx[peak]] * 1000),
            peak_vertex=int(all_vert[v_idx[peak]]),
            peak_hemisphere="lh" if v_idx[peak] < n_lh else "rh",
            pct_lh=float(100 * np.mean(uv < n_lh)),
        ))
    return rows


def annotate_labels(rows, labels, subjects_dir):
    for r in rows:
        vtx, hemi = r["peak_vertex"], r["peak_hemisphere"]
        r["peak_label"] = "unlabelled"
        for lab in labels:
            if lab.hemi == hemi and vtx in lab.vertices:
                r["peak_label"] = lab.name
                break
        mni = np.atleast_2d(mne.vertex_to_mni(
            vtx, hemis=0 if hemi == "lh" else 1, subject="fsaverage",
            subjects_dir=str(subjects_dir)))[0]
        r["mni_x"], r["mni_y"], r["mni_z"] = map(float, mni)
    return rows


def main():
    cfg.banner("Loading source space and adjacency")
    # The forward solution drops sources closer than mindist to the inner
    # skull, so its source space, not the original one, defines the vertices
    # present in the estimates and therefore the adjacency structure.
    fwd = mne.read_forward_solution(
        str(CO / f"task-avm-meg-{cfg.SRC_SPACING}-fwd.fif"), verbose=False)
    src = fwd["src"]
    adjacency = mne.spatial_src_adjacency(src, verbose=False)
    n_src = sum(s["nuse"] for s in src)
    print(f"  source space used by the forward model: {n_src} vertices "
          f"{[s['nuse'] for s in src]}")
    labels = [l for l in mne.read_labels_from_annot(
        "fsaverage", parc="aparc", hemi="both",
        subjects_dir=str(cfg.SUBJECTS_DIR), verbose=False)
        if "unknown" not in l.name]
    print(f"  adjacency: {adjacency.shape}, {adjacency.nnz} non-zero")

    rng = np.random.default_rng(cfg.RANDOM_SEED)
    all_rows, qc = [], {}

    # ------------------------------------------------------------------
    # 1. Activation vs baseline
    # ------------------------------------------------------------------
    data_by_cond, times = {}, None
    for cond in cfg.EVENT_ID:
        d, t, verts = load_single_trial(cond)
        # baseline-correct each trial and source
        bmask = (t >= BASE_TMIN) & (t <= BASE_TMAX)
        d = d - d[:, :, bmask].mean(axis=2, keepdims=True)
        data_by_cond[cond] = (d, t, verts)
        times = t

    tmask = None
    for cond, (d, t, verts) in data_by_cond.items():
        cfg.banner(f"Activation test: {cond} (post-stimulus vs baseline)")
        tmask = (t >= TEST_TMIN) & (t <= TEST_TMAX)
        X = np.transpose(d[:, :, tmask], (0, 2, 1))     # trials x times x sources
        n = X.shape[0]
        if X.shape[2] != adjacency.shape[0]:
            raise RuntimeError(
                f"source count mismatch: estimates have {X.shape[2]} vertices, "
                f"adjacency has {adjacency.shape[0]}")
        thr = -sps.distributions.t.ppf(P_THRESHOLD_1SAMP / 2.0, n - 1)
        print(f"  {n} trials, X {X.shape}, cluster-forming |t| > {thr:.2f} "
              f"(p < {P_THRESHOLD_1SAMP})")

        T_obs, clusters, p_values, H0 = spatio_temporal_cluster_1samp_test(
            X, adjacency=adjacency, n_permutations=N_PERM, threshold=thr,
            tail=0, n_jobs=N_JOBS, seed=cfg.RANDOM_SEED, buffer_size=None,
            out_type="indices", verbose=False)

        rows = annotate_labels(
            summarise_clusters(T_obs, clusters, p_values, t[tmask], verts),
            labels, cfg.SUBJECTS_DIR)
        for r in rows:
            r.update(test="activation", contrast=f"{cond} > baseline",
                     n_obs=n, threshold=float(thr), n_permutations=N_PERM)
        all_rows += rows
        print(f"  {int((p_values < 0.05).sum())} significant clusters "
              f"(p < 0.05); {len(rows)} largest reported")
        for r in rows[:5]:
            print(f"    p={r['p_value']:.4f}  {r['onset_ms']:5.0f}-"
                  f"{r['offset_ms']:5.0f} ms  {r['n_vertices']:4d} vertices  "
                  f"peak {r['peak_hemisphere']} {r['peak_label']}")

        # Clusters are ragged, so store them flattened with offsets rather
        # than as a pickled object array.
        ct = np.concatenate([c[0] for c in clusters]) if clusters else np.array([], int)
        cv = np.concatenate([c[1] for c in clusters]) if clusters else np.array([], int)
        offs = np.cumsum([0] + [len(c[0]) for c in clusters]).astype(int)
        np.savez_compressed(OUT / f"activation_{cond}_cluster.npz",
                            T_obs=T_obs.astype(np.float32),
                            p_values=p_values, times=t[tmask],
                            vertices_lh=verts[0], vertices_rh=verts[1],
                            cluster_time_idx=ct.astype(np.int32),
                            cluster_space_idx=cv.astype(np.int32),
                            cluster_offsets=offs)
        qc[f"activation_{cond}"] = dict(
            n_trials=int(n), threshold=float(thr), n_clusters=len(clusters),
            n_significant=int((p_values < 0.05).sum()),
            n_reported=len(rows),
            min_p=float(p_values.min()) if len(p_values) else None)

    # ------------------------------------------------------------------
    # 2. Between-condition differentiation (source magnitude)
    # ------------------------------------------------------------------
    for a, b in combinations(cfg.EVENT_ID, 2):
        cfg.banner(f"Differentiation test: {a} vs {b}")
        da, t, verts = data_by_cond[a]
        db, _, _ = data_by_cond[b]
        tmask = (t >= TEST_TMIN) & (t <= TEST_TMAX)
        Xa = np.transpose(np.abs(da[:, :, tmask]), (0, 2, 1))
        Xb = np.transpose(np.abs(db[:, :, tmask]), (0, 2, 1))
        df = Xa.shape[0] + Xb.shape[0] - 2
        thr = sps.distributions.f.ppf(1.0 - P_THRESHOLD_2SAMP, 1, df)
        print(f"  n = {Xa.shape[0]} vs {Xb.shape[0]}, cluster-forming F > "
              f"{thr:.2f} (p < {P_THRESHOLD_2SAMP})")

        T_obs, clusters, p_values, H0 = spatio_temporal_cluster_test(
            [Xa, Xb], adjacency=adjacency, n_permutations=N_PERM, threshold=thr,
            tail=1, n_jobs=N_JOBS, seed=cfg.RANDOM_SEED, buffer_size=None,
            out_type="indices", verbose=False)

        rows = annotate_labels(
            summarise_clusters(T_obs, clusters, p_values, t[tmask], verts),
            labels, cfg.SUBJECTS_DIR)
        for r in rows:
            r.update(test="differentiation", contrast=f"{a} vs {b}",
                     n_obs=int(Xa.shape[0] + Xb.shape[0]),
                     threshold=float(thr), n_permutations=N_PERM)
        all_rows += rows
        print(f"  {int((p_values < 0.05).sum())} significant clusters "
              f"(p < 0.05); {len(rows)} largest reported")
        for r in rows[:5]:
            print(f"    p={r['p_value']:.4f}  {r['onset_ms']:5.0f}-"
                  f"{r['offset_ms']:5.0f} ms  {r['n_vertices']:4d} vertices  "
                  f"peak {r['peak_hemisphere']} {r['peak_label']}")

        np.savez_compressed(OUT / f"differentiation_{a}_vs_{b}_cluster.npz",
                            T_obs=T_obs.astype(np.float32), p_values=p_values,
                            times=t[tmask], vertices_lh=verts[0],
                            vertices_rh=verts[1])
        qc[f"differentiation_{a}_vs_{b}"] = dict(
            threshold=float(thr), n_clusters=len(clusters),
            n_significant=int((p_values < 0.05).sum()),
            min_p=float(p_values.min()) if len(p_values) else None)

    # ------------------------------------------------------------------
    df_out = pd.DataFrame(all_rows)
    cols = ["test", "contrast", "cluster", "p_value", "cluster_mass",
            "n_vertices", "onset_ms", "offset_ms", "duration_ms",
            "peak_t", "peak_latency_ms", "peak_hemisphere", "peak_label",
            "mni_x", "mni_y", "mni_z", "pct_lh", "n_obs", "threshold",
            "n_permutations"]
    df_out = df_out[[c for c in cols if c in df_out.columns]]
    df_out.to_csv(cfg.RESULTS_DIR / "table_statistics.csv", index=False)

    qc.update(test_window=[TEST_TMIN, TEST_TMAX],
              baseline_window=[BASE_TMIN, BASE_TMAX],
              n_permutations=N_PERM,
              p_threshold_1samp=P_THRESHOLD_1SAMP,
              p_threshold_2samp=P_THRESHOLD_2SAMP,
              cluster_alpha=cfg.CLUSTER_ALPHA)
    cfg.save_json(qc, OUT / "stats_qc.json")

    cfg.banner("Statistics summary")
    if len(df_out):
        print(df_out.head(30).to_string(index=False))
    else:
        print("  no significant clusters")
    print("\nStage 05 complete.")


if __name__ == "__main__":
    main()
