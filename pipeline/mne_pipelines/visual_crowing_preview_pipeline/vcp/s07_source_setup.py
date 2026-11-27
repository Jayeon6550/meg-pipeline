"""Stage 07 - template-MRI source setup (per subject).

Head-model policy (decision 2026-08-24): fsaverage template for everyone
now; the pipeline swaps in individual FreeSurfer recons transparently when
T1s are fetched (place recon under <fs_subjects_dir>/sub-XXX and rerun with
--subjects XXX).

Per subject with digitization:
  1. Ensure fsaverage (mne.datasets.fetch_fsaverage into deriv/fs_subjects).
  2. Coregistration: fit_fiducials -> ICP (rigid; `uniform` mode optionally
     scales the template) against the laser headshape -> trans file.
  3. ico-4 source space, single-layer BEM, forward solution.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import mne

from .config import Cfg, load_manifest, subject_list
from .s01_convert import load_raw_with_dig
from .utils import save_json


def ensure_fsaverage(cfg: Cfg) -> Path:
    subjects_dir = cfg.deriv_root / "fs_subjects"
    subjects_dir.mkdir(parents=True, exist_ok=True)
    if not (subjects_dir / "fsaverage" / "surf" / "lh.white").exists():
        mne.datasets.fetch_fsaverage(subjects_dir=subjects_dir, verbose=True)
    return subjects_dir


def fs_subject_for(cfg: Cfg, sub: str, subjects_dir: Path) -> str:
    """Individual recon if present, else fsaverage."""
    if (subjects_dir / f"sub-{sub}" / "surf" / "lh.white").exists():
        return f"sub-{sub}"
    return "fsaverage"


def coregister(cfg: Cfg, sub: str, info, subjects_dir: Path,
               fs_subject: str, qc: dict):
    mode = cfg.source_cfg.get("coreg_mode", "rigid")
    coreg = mne.coreg.Coregistration(info, fs_subject,
                                     subjects_dir=str(subjects_dir),
                                     fiducials="auto")
    if mode == "uniform" and fs_subject == "fsaverage":
        coreg.set_scale_mode("uniform")
    coreg.fit_fiducials(verbose="ERROR")
    coreg.fit_icp(n_iterations=20, nasion_weight=2.0, verbose="ERROR")
    coreg.omit_head_shape_points(distance=8.0 / 1000)
    coreg.fit_icp(n_iterations=20, nasion_weight=2.0, verbose="ERROR")
    d = coreg.compute_dig_mri_distances() * 1000
    qc["coreg_mode"] = mode
    qc["dig_mri_dist_mm_median"] = float(np.median(d))
    qc["dig_mri_dist_mm_p90"] = float(np.percentile(d, 90))
    out = cfg.subj_dir("source", sub)
    trans_f = out / f"sub-{sub}-trans.fif"
    mne.write_trans(trans_f, coreg.trans, overwrite=True)

    used_subject = fs_subject
    if mode == "uniform" and fs_subject == "fsaverage":
        scaled = f"sub-{sub}_scaled"
        try:
            mne.coreg.scale_mri("fsaverage", scaled, scale=coreg.scale,
                                subjects_dir=str(subjects_dir),
                                annot=True, overwrite=True, verbose="ERROR")
            used_subject = scaled
            qc["scale"] = [float(s) for s in np.atleast_1d(coreg.scale)]
        except Exception as e:  # noqa: BLE001
            qc["scale_error"] = str(e)
    return trans_f, used_subject


def forward_for(cfg: Cfg, sub: str, info, subjects_dir: Path,
                fs_subject: str, trans_f: Path, qc: dict):
    spacing = cfg.source_cfg.get("spacing", "ico4")
    out = cfg.subj_dir("source", sub)
    src_f = out / f"sub-{sub}-src.fif"
    bem_f = out / f"sub-{sub}-bem-sol.fif"
    fwd_f = out / f"sub-{sub}-fwd.fif"

    # Prefer shipped fsaverage src/bem (fetch_fsaverage bundle has no
    # watershed .surf files); compute from surfaces for individual recons.
    bem_dir = subjects_dir / fs_subject / "bem"
    shipped_src = bem_dir / f"{fs_subject}-ico-5-src.fif"
    shipped_bem = bem_dir / f"{fs_subject}-5120-5120-5120-bem-sol.fif"

    if shipped_src.exists():
        src = mne.read_source_spaces(shipped_src, verbose="ERROR")
        qc["src_from"] = "shipped_ico5"
    else:
        src = mne.setup_source_space(fs_subject, spacing=spacing,
                                     subjects_dir=str(subjects_dir),
                                     add_dist="patch", verbose="ERROR")
        qc["src_from"] = f"computed_{spacing}"
    mne.write_source_spaces(src_f, src, overwrite=True)

    if shipped_bem.exists():
        bem = mne.read_bem_solution(shipped_bem, verbose="ERROR")
        qc["bem_from"] = "shipped_5120"
    else:
        model = mne.make_bem_model(fs_subject, ico=4, conductivity=(0.3,),
                                   subjects_dir=str(subjects_dir),
                                   verbose="ERROR")
        bem = mne.make_bem_solution(model, verbose="ERROR")
        qc["bem_from"] = "watershed"
    mne.write_bem_solution(bem_f, bem, overwrite=True)

    fwd = mne.make_forward_solution(info, trans=str(trans_f), src=src,
                                    bem=bem, meg=True, eeg=False,
                                    mindist=5.0, ignore_ref=True,
                                    n_jobs=cfg.n_jobs, verbose="ERROR")
    mne.write_forward_solution(fwd_f, fwd, overwrite=True)
    qc["n_sources"] = int(fwd["nsource"])
    return fwd_f


def run_subject(cfg: Cfg, sub: str, man, subjects_dir: Path) -> dict:
    qc = dict(subject=sub)
    raw, used = load_raw_with_dig(cfg, sub, man, preload=False)
    if not used["dig"]:
        qc["status"] = "no_digitization"
        print(f"sub-{sub}: no digitization -> source setup skipped")
        return qc
    info = raw.info
    fs_subject = fs_subject_for(cfg, sub, subjects_dir)
    qc["fs_subject"] = fs_subject
    trans_f, used_subject = coregister(cfg, sub, info, subjects_dir,
                                       fs_subject, qc)
    qc["used_subject"] = used_subject
    try:
        forward_for(cfg, sub, info, subjects_dir, used_subject, trans_f, qc)
    except Exception as e:  # noqa: BLE001
        if "inside the scalp" not in str(e):
            raise
        # degenerate ICP fit (e.g. partial head scan): fiducials-only trans
        qc["coreg_fallback"] = "fiducials_only"
        coreg = mne.coreg.Coregistration(info, fs_subject,
                                         subjects_dir=str(subjects_dir),
                                         fiducials="auto")
        coreg.fit_fiducials(verbose="ERROR")
        mne.write_trans(trans_f, coreg.trans, overwrite=True)
        d = coreg.compute_dig_mri_distances() * 1000
        qc["dig_mri_dist_mm_median"] = float(np.median(d))
        forward_for(cfg, sub, info, subjects_dir, used_subject, trans_f, qc)
    qc["status"] = "ok"
    save_json(cfg.subj_dir("source", sub) / f"sub-{sub}_source_qc.json", qc)
    print(f"sub-{sub}: coreg median dist "
          f"{qc.get('dig_mri_dist_mm_median', float('nan')):.1f} mm; "
          f"{qc.get('n_sources')} sources")
    return qc


def main(cfg_path=None, subjects=None):
    import pandas as pd
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subjects_dir = ensure_fsaverage(cfg)
    subs = subjects or subject_list(cfg, man)
    rows = []
    for sub in subs:
        try:
            rows.append(run_subject(cfg, sub, man, subjects_dir))
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            rows.append(dict(subject=sub, status=f"error: {e}"))
    pd.DataFrame(rows).to_csv(cfg.deriv_root / "source" /
                              "source_setup_summary.csv", index=False)


if __name__ == "__main__":
    main()
