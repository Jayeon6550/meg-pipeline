"""Stage 08 - inverse solutions, morphing, ROI time courses.

Per subject (requires stage 07):
  1. Noise covariance from preview-locked baseline window (shrinkage).
  2. dSPM inverse operator.
  3. Condition evokeds (crwd1..4, conn1..4, both locks) -> STCs.
  4. Morph STCs to fsaverage; save.
  5. aparc ROI label time courses -> long-format tsv for group stats.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import mne
from mne.minimum_norm import (make_inverse_operator, apply_inverse,
                              write_inverse_operator)

from .config import Cfg, load_manifest, subject_list
from .s07_source_setup import ensure_fsaverage
from .utils import save_json

CONDS = [f"crwd{i}" for i in range(1, 5)] + [f"conn{i}" for i in range(1, 5)]
LOCKS = ("preview", "target")


def run_subject(cfg: Cfg, sub: str, subjects_dir: Path,
                overwrite=False) -> dict:
    qc = dict(subject=sub)
    sdir = cfg.deriv_root / "source" / f"sub-{sub}"
    fwd_f = sdir / f"sub-{sub}-fwd.fif"
    if not fwd_f.exists():
        qc["status"] = "no_forward"
        return qc
    roi_f = sdir / f"sub-{sub}_roi_timecourses.tsv"
    if roi_f.exists() and roi_f.stat().st_size > 10000 and not overwrite:
        qc["status"] = "already_done"
        print(f"sub-{sub}: inverse outputs exist, skipping")
        return qc
    fwd = mne.read_forward_solution(fwd_f, verbose="ERROR")
    src_qc = sdir / f"sub-{sub}_source_qc.json"
    used_subject = "fsaverage"
    if src_qc.exists():
        import json
        used_subject = json.loads(src_qc.read_text()).get(
            "used_subject", "fsaverage")

    ep_f = cfg.deriv_root / "epochs" / f"sub-{sub}" / \
        f"sub-{sub}_task-vcp_lock-preview-epo.fif"
    ep_prev = mne.read_epochs(ep_f, preload=True, verbose="ERROR")
    win = cfg.source_cfg.get("cov_window", [-0.2, 0.0])
    cov = mne.compute_covariance(ep_prev, tmin=win[0], tmax=win[1],
                                 method="shrunk", rank="info",
                                 verbose="ERROR")
    inv = make_inverse_operator(ep_prev.info, fwd, cov, loose=0.2, depth=0.8,
                                verbose="ERROR")
    write_inverse_operator(sdir / f"sub-{sub}-inv.fif", inv, overwrite=True,
                           verbose="ERROR")

    snr = float(cfg.source_cfg.get("snr", 3.0))
    lambda2 = 1.0 / snr ** 2
    method = cfg.source_cfg.get("method", "dSPM")

    morph = None
    labels = mne.read_labels_from_annot("fsaverage", parc="aparc",
                                        subjects_dir=str(subjects_dir),
                                        verbose="ERROR")
    roi_names = cfg.source_cfg.get("rois", [])
    labels = [lb for lb in labels
              if any(lb.name.startswith(r) for r in roi_names)]

    roi_rows = []
    for lock in LOCKS:
        f = cfg.deriv_root / "evoked" / f"sub-{sub}" / \
            f"sub-{sub}_lock-{lock}-ave.fif"
        if not f.exists():
            continue
        evokeds = mne.read_evokeds(f, verbose="ERROR")
        for ev in evokeds:
            if ev.comment not in CONDS:
                continue
            stc = apply_inverse(ev, inv, lambda2=lambda2, method=method,
                                verbose="ERROR")
            if morph is None:
                morph = mne.compute_source_morph(
                    stc, subject_from=used_subject, subject_to="fsaverage",
                    subjects_dir=str(subjects_dir), spacing=4,
                    verbose="ERROR")
            stc_fs = morph.apply(stc)
            stc_fs.save(sdir / f"sub-{sub}_lock-{lock}_{ev.comment}",
                        overwrite=True)
            # ROI extraction on fsaverage: mean over label vertices present
            for lb in labels:
                verts = np.intersect1d(
                    lb.get_vertices_used(),
                    stc_fs.vertices[0 if lb.hemi == "lh" else 1])
                if verts.size == 0:
                    continue
                vi = np.searchsorted(
                    stc_fs.vertices[0 if lb.hemi == "lh" else 1], verts)
                offset = 0 if lb.hemi == "lh" else len(stc_fs.vertices[0])
                tc = stc_fs.data[offset + vi].mean(axis=0)
                for t, v in zip(stc_fs.times, tc):
                    roi_rows.append(dict(subject=sub, lock=lock,
                                         cond=ev.comment, roi=lb.name,
                                         time=float(t), value=float(v)))
    roi_df = pd.DataFrame(roi_rows)
    roi_df.to_csv(sdir / f"sub-{sub}_roi_timecourses.tsv", sep="\t",
                  index=False)
    qc["status"] = "ok"
    qc["n_roi_rows"] = len(roi_df)
    save_json(sdir / f"sub-{sub}_inverse_qc.json", qc)
    print(f"sub-{sub}: inverse ok ({len(roi_df)} ROI samples)")
    return qc


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subjects_dir = ensure_fsaverage(cfg)
    subs = subjects or subject_list(cfg, man)
    rows = []
    for sub in subs:
        try:
            rows.append(run_subject(cfg, sub, subjects_dir))
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            rows.append(dict(subject=sub, status=f"error: {e}"))
    pd.DataFrame(rows).to_csv(cfg.deriv_root / "source" /
                              "inverse_summary.csv", index=False)


if __name__ == "__main__":
    main()
