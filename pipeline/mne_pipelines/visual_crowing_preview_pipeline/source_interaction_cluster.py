#!/usr/bin/env python
"""Source-space cluster test of the crowding x connectedness interaction.

Mirrors the sensor-level interaction test in source space:
  1. Per subject: the four extreme-cell evokeds (crwd1/4 x conn1/4) ->
     dSPM via the subject's existing inverse operator (lambda2 = 1/SNR^2,
     SNR = 3) -> morph to fsaverage (spacing 4, as in stage 08).
  2. Interaction contrast per subject:
        (crwd4_conn1 - crwd1_conn1) - (crwd4_conn4 - crwd1_conn4)
  3. Group spatio-temporal cluster one-sample t-test on fsaverage ico-4
     vertices (threshold = t at p < .05 two-tailed, 1000 permutations,
     seed 42), separately for target- and preview-locked windows.
Outputs into <deriv>/stats_source/:
  wb_<lock>_interaction_T.npy, wb_<lock>_interaction_clusters.tsv,
  wb_<lock>_interaction_cluster<k>_mask.npy, per-cluster label overlap,
  and brain renderings of significant clusters (fig8 source images).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import mne
from mne.minimum_norm import apply_inverse, read_inverse_operator
from mne.stats import spatio_temporal_cluster_1samp_test
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg, load_manifest, subject_list

cfg = Cfg()
man = load_manifest(cfg)
subs_all = subject_list(cfg, man)
sd = cfg.deriv_root / "fs_subjects"
out = cfg.deriv_root / "stats_source"
out.mkdir(parents=True, exist_ok=True)
figdir = Path(__file__).resolve().parent / "manuscript" / "figures"
figdir.mkdir(parents=True, exist_ok=True)

snr = float(cfg.source_cfg.get("snr", 3.0))
lambda2 = 1.0 / snr ** 2
method = cfg.source_cfg.get("method", "dSPM")
CELLS = ["crwd1_conn1", "crwd4_conn1", "crwd1_conn4", "crwd4_conn4"]

src_fs = mne.setup_source_space("fsaverage", spacing="ico4",
                                subjects_dir=str(sd), add_dist=False,
                                verbose="ERROR")
adjacency = mne.spatial_src_adjacency(src_fs)
verts_fs = [src_fs[0]["vertno"], src_fs[1]["vertno"]]
n_lh = len(verts_fs[0])

labels_aparc = mne.read_labels_from_annot("fsaverage", parc="aparc",
                                          subjects_dir=str(sd),
                                          verbose="ERROR")


def subject_interaction(sub, lock, w):
    sdir = cfg.deriv_root / "source" / f"sub-{sub}"
    inv_f = sdir / f"sub-{sub}-inv.fif"
    ev_f = cfg.deriv_root / "evoked" / f"sub-{sub}" / \
        f"sub-{sub}_lock-{lock}-ave.fif"
    if not (inv_f.exists() and ev_f.exists()):
        return None
    qc_f = sdir / f"sub-{sub}_source_qc.json"
    used = "fsaverage"
    if qc_f.exists():
        used = json.loads(qc_f.read_text()).get("used_subject", "fsaverage")
    evs = {e.comment: e for e in mne.read_evokeds(ev_f, verbose="ERROR")}
    if any(c not in evs for c in CELLS):
        return None
    inv = read_inverse_operator(inv_f, verbose="ERROR")
    morph = None
    stcs = {}
    for c in CELLS:
        ev = evs[c].copy().crop(w[0], w[1])
        stc = apply_inverse(ev, inv, lambda2=lambda2, method=method,
                            verbose="ERROR")
        if morph is None:
            morph = mne.compute_source_morph(
                stc, subject_from=used, subject_to="fsaverage",
                subjects_dir=str(sd), spacing=4, verbose="ERROR")
        stcs[c] = morph.apply(stc)
    inter = (stcs["crwd4_conn1"].data - stcs["crwd1_conn1"].data) \
        - (stcs["crwd4_conn4"].data - stcs["crwd1_conn4"].data)
    return inter.T, stcs["crwd1_conn1"].times  # times x vertices

def label_overlap(v_inds):
    """Top aparc labels overlapping the cluster's unique vertices."""
    uniq = np.unique(v_inds)
    names = {}
    for lb in labels_aparc:
        hi = 0 if lb.hemi == "lh" else 1
        pool = verts_fs[hi]
        inset = np.intersect1d(lb.get_vertices_used(), pool)
        if inset.size == 0:
            continue
        idx = np.searchsorted(pool, inset) + (0 if hi == 0 else n_lh)
        k = np.intersect1d(idx, uniq).size
        if k:
            names[lb.name] = k
    top = sorted(names.items(), key=lambda kv: -kv[1])[:4]
    return "; ".join(f"{n} ({k})" for n, k in top)


results = {}
for lock in ("target", "preview"):
    w = cfg.stats_cfg.get("tail_window_preview" if lock == "preview"
                          else "tail_window_target", [0.0, 0.5])
    Xs, times = [], None
    used_subs = []
    for sub in subs_all:
        r = subject_interaction(sub, lock, w)
        if r is None:
            continue
        Xs.append(r[0])
        times = r[1]
        used_subs.append(sub)
    print(f"{lock}: n={len(Xs)} subjects -> {[s for s in used_subs]}")
    if len(Xs) < 5:
        continue
    X = np.stack(Xs)
    thr = sps.t.ppf(1 - 0.05 / 2, X.shape[0] - 1)
    T, clusters, pvals, _ = spatio_temporal_cluster_1samp_test(
        X, adjacency=adjacency, threshold=thr,
        n_permutations=cfg.stats_cfg.get("n_permutations", 1000),
        n_jobs=cfg.n_jobs, seed=42, buffer_size=None, verbose="ERROR")
    np.save(out / f"wb_{lock}_interaction_T.npy", T)
    good = np.where(pvals < cfg.stats_cfg.get("cluster_alpha", 0.05))[0]
    rows = []
    for gi in good:
        t_inds, v_inds = clusters[gi]
        mask = np.zeros(T.shape, bool)
        mask[t_inds, v_inds] = True
        np.save(out / f"wb_{lock}_interaction_cluster{gi}_mask.npy", mask)
        pk = np.unravel_index(np.abs(T * mask).argmax(), T.shape)
        rows.append(dict(lock=lock, cluster=int(gi), p=float(pvals[gi]),
                         n_subjects=X.shape[0],
                         tmin_ms=float(times[t_inds.min()] * 1000),
                         tmax_ms=float(times[t_inds.max()] * 1000),
                         peak_ms=float(times[pk[0]] * 1000),
                         n_vertices=int(len(np.unique(v_inds))),
                         peak_T=float(T[pk]),
                         labels=label_overlap(v_inds)))
    pd.DataFrame(rows).to_csv(out / f"wb_{lock}_interaction_clusters.tsv",
                              sep="\t", index=False)
    results[lock] = dict(T=T, clusters=clusters, pvals=pvals, good=good,
                         times=times, n=X.shape[0])
    print(f"{lock}: interaction, n={X.shape[0]}, "
          f"{len(good)} significant clusters")
    for r in rows:
        print(f"  cluster {r['cluster']}: p={r['p']:.3f} "
              f"{r['tmin_ms']:.0f}-{r['tmax_ms']:.0f} ms "
              f"{r['n_vertices']} vertices peakT={r['peak_T']:.2f} "
              f"[{r['labels']}]")

# ---------------------------------------------------------------- rendering
def render_cluster(lock, gi, res, tag):
    """Render the cluster's T map (masked) on fsaverage at its peak time.
    Tries 3D (pyvista offscreen); falls back to matplotlib per hemisphere.
    Returns list of image paths."""
    T = res["T"]
    times = res["times"]
    t_inds, v_inds = res["clusters"][gi]
    mask = np.zeros(T.shape, bool)
    mask[t_inds, v_inds] = True
    dataT = np.where(mask, T, 0.0).T          # vertices x times
    stc_t = mne.SourceEstimate(dataT, vertices=verts_fs,
                               tmin=float(times[0]),
                               tstep=float(times[1] - times[0]),
                               subject="fsaverage")
    pk = np.unravel_index(np.abs(T * mask).argmax(), T.shape)
    peak_s = float(times[pk[0]])
    vmax = float(np.abs(dataT).max())
    thr = sps.t.ppf(1 - 0.05 / 2, res["n"] - 1)
    imgs = []
    try:
        import pyvista
        pyvista.OFF_SCREEN = True
        mne.viz.set_3d_backend("pyvistaqt")
        for views, vtag in ((["lat"], "lat"), (["ven"], "ven")):
            brain = stc_t.plot(
                subject="fsaverage", subjects_dir=str(sd), hemi="split",
                views=views, initial_time=peak_s, background="white",
                size=(1000, 420), time_viewer=False, show_traces=False,
                colorbar=True,
                clim=dict(kind="value",
                          pos_lims=[thr, (thr + vmax) / 2, vmax]),
                verbose="ERROR")
            p = out / f"brain_{tag}_cluster{gi}_{vtag}.png"
            brain.save_image(str(p))
            brain.close()
            imgs.append(p)
        print(f"  rendered 3D: {tag} cluster {gi}")
    except Exception as e:  # noqa: BLE001
        print(f"  3D backend unavailable ({e!r}); matplotlib fallback")
        for hemi in ("lh", "rh"):
            fig = stc_t.plot(subject="fsaverage", subjects_dir=str(sd),
                             hemi=hemi, backend="matplotlib",
                             initial_time=peak_s, colormap="hot",
                             clim=dict(kind="value",
                                       lims=[thr, (thr + vmax) / 2, vmax]),
                             verbose="ERROR")
            p = out / f"brain_{tag}_cluster{gi}_{hemi}.png"
            fig.savefig(p, dpi=200, bbox_inches="tight")
            plt.close(fig)
            imgs.append(p)
    return imgs, peak_s

panels = []   # (lock, gi, p, window, peak_s, image paths)
for lock, res in results.items():
    for gi in res["good"]:
        t_inds, _ = res["clusters"][gi]
        w0 = res["times"][t_inds.min()] * 1000
        w1 = res["times"][t_inds.max()] * 1000
        imgs, peak_s = render_cluster(lock, gi, res, lock)
        panels.append((lock, int(gi), float(res["pvals"][gi]),
                       (w0, w1), peak_s, imgs))

if panels:
    n = len(panels)
    ncols = len(panels[0][5])
    fig, axes = plt.subplots(n, ncols, figsize=(5.4 * ncols, 3.1 * n),
                             squeeze=False)
    for i, (lock, gi, p, (w0, w1), pk, imgs) in enumerate(panels):
        for j, ip in enumerate(imgs):
            ax = axes[i][j]
            ax.imshow(plt.imread(ip))
            ax.axis("off")
            if j == 0:
                ax.set_title(f"{lock}-locked  {w0:.0f}-{w1:.0f} ms "
                             f"(p = {p:.3f}), shown at {pk*1000:.0f} ms",
                             fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(figdir / "fig8_source_interaction.png", dpi=300,
                bbox_inches="tight")
    fig.savefig(figdir / "fig8_source_interaction.pdf",
                bbox_inches="tight")
    print(f"wrote fig8_source_interaction with {n} cluster panel(s)")
else:
    print("no significant source-space interaction clusters; no figure")
print("DONE source_interaction_cluster")
