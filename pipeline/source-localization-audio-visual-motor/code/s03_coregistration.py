"""
Stage 03 -- Surrogate anatomy, coregistration, source space, BEM and forward
solution.

No individual MRI was acquired for this participant, so the fsaverage template
is warped to the participant's own digitized head shape (3398 laser-scanned
points) using MNE's automated coregistration: fiducial-based initialisation,
then iterative closest point with anisotropic (3-axis) scaling. The resulting
scale factors are applied to the fsaverage surfaces, source space and BEM with
``mne.scale_mri``, producing a subject-specific surrogate anatomy.

This replaces the lab's manual GUI workflow with a scripted, deterministic
equivalent so the coregistration is reproducible and its error can be quantified.

Outputs
-------
derivatives/freesurfer/<surrogate subject>/          scaled anatomy
derivatives/coreg/task-avm_trans.fif
derivatives/coreg/<surrogate>-ico4-src.fif
derivatives/coreg/<surrogate>-inner-skull-bem-sol.fif
derivatives/coreg/task-avm-meg-ico4-fwd.fif
derivatives/coreg/coreg_qc.json
results/table_coregistration.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402
from mne.coreg import Coregistration  # noqa: E402

import avm_config as cfg  # noqa: E402

mne.set_log_level("ERROR")

OUT = cfg.DERIV_DIR / "coreg"
OUT.mkdir(parents=True, exist_ok=True)

# ICP weighting: the nasion is the most reliably digitized landmark, the
# preauricular/tragus points the least, so the nasion is up-weighted.
ICP_KW = dict(nasion_weight=cfg.COREG_NASION_WEIGHT, lpa_weight=1.0,
              rpa_weight=1.0)
ICP_ITERATIONS = cfg.COREG_ICP_ITERATIONS
OUTLIER_DISTANCE_MM = cfg.COREG_OUTLIER_MM


def hair_offset(coreg, info):
    """Signed distance from every digitized point to the fitted scalp.

    Positive means the point lies outside the scalp surface, which for the
    upper head is hair thickness. Reported as a quality-control statistic and
    as the justification for uniform rather than three-axis scaling.
    """
    from scipy.spatial import cKDTree
    from mne.transforms import apply_trans

    hsp = np.array([p["r"] for p in info["dig"] if p["kind"] == 4])
    surf = mne.get_head_surf("fsaverage", subjects_dir=str(cfg.SUBJECTS_DIR),
                             verbose=False)
    s = np.asarray(coreg.scale, float)
    rr = surf["rr"] * (s if s.size == 3 else s[0])
    pts = apply_trans(coreg.trans, hsp)
    dist, idx = cKDTree(rr).query(pts)
    sgn = np.sign(np.einsum("ij,ij->i", pts - rr[idx], surf["nn"][idx]))
    sd = dist * sgn * 1000.0

    top = hsp[:, 2] > 0.08          # upper head, hair-bearing
    face = (hsp[:, 1] > 0.02) & (hsp[:, 2] < 0.04)   # face, hair-free
    return dict(
        all_median_mm=float(np.median(sd)),
        top_median_mm=float(np.median(sd[top])) if top.any() else None,
        top_p90_mm=float(np.percentile(sd[top], 90)) if top.any() else None,
        face_median_mm=float(np.median(sd[face])) if face.any() else None,
        face_p90_mm=float(np.percentile(sd[face], 90)) if face.any() else None,
        n_top=int(top.sum()), n_face=int(face.sum()),
        signed_distances_mm=sd,
    )


def ensure_fsaverage():
    cfg.banner("fsaverage template")
    fs_dir = cfg.SUBJECTS_DIR / "fsaverage"
    if (fs_dir / "bem" / "fsaverage-inner_skull-bem.fif").exists():
        print(f"  already present: {fs_dir}")
        return
    print("  downloading fsaverage ...")
    mne.datasets.fetch_fsaverage(subjects_dir=str(cfg.SUBJECTS_DIR), verbose=True)
    print(f"  installed at {fs_dir}")


def run_coregistration(info):
    cfg.banner("Automated coregistration (fsaverage -> digitized head shape)")
    coreg = Coregistration(info, "fsaverage", str(cfg.SUBJECTS_DIR),
                           fiducials="auto")
    coreg.set_grow_hair(float(cfg.COREG_GROW_HAIR_MM))
    print(f"  scalp-to-hair allowance: {cfg.COREG_GROW_HAIR_MM:.1f} mm")

    coreg.fit_fiducials(verbose=False)
    d = coreg.compute_dig_mri_distances() * 1000
    print(f"  after fiducial fit          : {np.mean(d):5.2f} mm mean, "
          f"{np.median(d):5.2f} median, {np.max(d):6.2f} max")

    coreg.set_scale_mode(cfg.COREG_SCALE_MODE)
    coreg.fit_icp(n_iterations=ICP_ITERATIONS, **ICP_KW, verbose=False)
    d = coreg.compute_dig_mri_distances() * 1000
    n_before = len(d)
    print(f"  after ICP ({cfg.COREG_SCALE_MODE} scaling): {np.mean(d):5.2f} mm "
          f"mean, {np.median(d):5.2f} median, {np.max(d):6.2f} max")

    coreg.omit_head_shape_points(distance=OUTLIER_DISTANCE_MM / 1000.0)
    n_after = len(coreg.compute_dig_mri_distances())
    print(f"  dropped {n_before - n_after} head-shape outliers "
          f"(> {OUTLIER_DISTANCE_MM:.0f} mm), {n_after} retained")

    coreg.fit_icp(n_iterations=ICP_ITERATIONS, **ICP_KW, verbose=False)
    d_final = coreg.compute_dig_mri_distances() * 1000
    print(f"  final                       : {np.mean(d_final):5.2f} mm mean, "
          f"{np.median(d_final):5.2f} median, {np.max(d_final):6.2f} max")
    print(f"  scale factors ({cfg.COREG_SCALE_MODE}) : "
          f"{np.round(coreg.scale, 4).tolist()}")

    ho = hair_offset(coreg, info)
    print(f"  scalp offset: face {ho['face_median_mm']:.1f} mm median "
          f"(n={ho['n_face']}), upper head {ho['top_median_mm']:.1f} mm median, "
          f"{ho['top_p90_mm']:.1f} mm at the 90th percentile (n={ho['n_top']})")
    np.save(OUT / "signed_scalp_offset_mm.npy", ho.pop("signed_distances_mm"))

    stats = dict(
        scale_mode=cfg.COREG_SCALE_MODE,
        grow_hair_mm=cfg.COREG_GROW_HAIR_MM,
        hair_offset=ho,
        n_headshape_before=int(n_before),
        n_headshape_after=int(n_after),
        n_omitted=int(n_before - n_after),
        dig_mri_mean_mm=float(np.mean(d_final)),
        dig_mri_median_mm=float(np.median(d_final)),
        dig_mri_std_mm=float(np.std(d_final)),
        dig_mri_p95_mm=float(np.percentile(d_final, 95)),
        dig_mri_max_mm=float(np.max(d_final)),
        scale_factors=np.asarray(coreg.scale).tolist(),
        icp_iterations=ICP_ITERATIONS,
        icp_weights=ICP_KW,
        outlier_threshold_mm=OUTLIER_DISTANCE_MM,
    )
    return coreg, stats, d_final


def main():
    ensure_fsaverage()

    # Only the channel set, sensor geometry and digitization are needed here,
    # all of which are fixed by stage 02's per-run output, so this stage can run
    # as soon as any cleaned run exists.
    epo_path = cfg.DERIV_DIR / "preproc" / "task-avm_desc-clean_epo.fif"
    if epo_path.exists():
        info = mne.read_epochs(str(epo_path), preload=False, verbose=False).info
        print(f"  info taken from {epo_path.name}")
    else:
        alt = cfg.DERIV_DIR / "preproc" / f"run-{cfg.RUNS[0]}_desc-clean_raw.fif"
        info = mne.io.read_raw_fif(str(alt), preload=False, verbose=False).info
        print(f"  epochs not yet available; info taken from {alt.name}")
    info = mne.pick_info(info, mne.pick_types(info, meg=True, ref_meg=False))

    coreg, stats, dists = run_coregistration(info)
    s = np.asarray(coreg.scale, float)
    if not np.all((0.8 < s) & (s < 1.25)):
        raise SystemExit(
            f"Implausible scale factors {np.round(s, 3).tolist()}. This usually "
            f"means the head-shape cloud is being fitted to hair rather than "
            f"scalp; check COREG_SCALE_MODE in avm_config.py.")

    trans_path = OUT / "task-avm_trans.fif"
    mne.write_trans(str(trans_path), coreg.trans, overwrite=True)
    np.save(OUT / "dig_mri_distances_mm.npy", dists)

    # ---- scale the template anatomy --------------------------------------
    cfg.banner(f"Scaling fsaverage -> {cfg.SURROGATE_SUBJECT}")
    target = cfg.SUBJECTS_DIR / cfg.SURROGATE_SUBJECT
    mne.scale_mri(
        subject_from="fsaverage",
        subject_to=cfg.SURROGATE_SUBJECT,
        scale=coreg.scale,
        subjects_dir=str(cfg.SUBJECTS_DIR),
        annot=True,
        labels=True,
        overwrite=True,
        verbose=False,
    )
    print(f"  written to {target}")

    # ---- source space -----------------------------------------------------
    cfg.banner("Source space")
    src = mne.setup_source_space(cfg.SURROGATE_SUBJECT, spacing=cfg.SRC_SPACING,
                                 subjects_dir=str(cfg.SUBJECTS_DIR),
                                 add_dist=False, n_jobs=1, verbose=False)
    src_path = OUT / f"{cfg.SURROGATE_SUBJECT}-{cfg.SRC_SPACING}-src.fif"
    src.save(str(src_path), overwrite=True, verbose=False)
    n_src = sum(s["nuse"] for s in src)
    print(f"  {cfg.SRC_SPACING}: {[s['nuse'] for s in src]} sources per hemisphere "
          f"({n_src} total)")

    # ---- BEM --------------------------------------------------------------
    cfg.banner("Single-layer BEM")
    model = mne.make_bem_model(cfg.SURROGATE_SUBJECT, ico=cfg.BEM_ICO,
                               conductivity=cfg.BEM_CONDUCTIVITY,
                               subjects_dir=str(cfg.SUBJECTS_DIR), verbose=False)
    bem = mne.make_bem_solution(model, verbose=False)
    bem_path = OUT / f"{cfg.SURROGATE_SUBJECT}-inner-skull-bem-sol.fif"
    mne.write_bem_solution(str(bem_path), bem, overwrite=True, verbose=False)
    print(f"  inner skull: {len(model[0]['rr'])} vertices, "
          f"conductivity {cfg.BEM_CONDUCTIVITY[0]} S/m")

    # ---- forward solution -------------------------------------------------
    cfg.banner("Forward solution")
    fwd = mne.make_forward_solution(info, trans=str(trans_path), src=src, bem=bem,
                                    meg=True, eeg=False, ignore_ref=True,
                                    mindist=5.0, n_jobs=1, verbose=False)
    fwd_path = OUT / f"task-avm-meg-{cfg.SRC_SPACING}-fwd.fif"
    mne.write_forward_solution(str(fwd_path), fwd, overwrite=True, verbose=False)
    print(f"  gain matrix: {fwd['sol']['data'].shape} "
          f"({fwd['nsource']} sources, {fwd['nchan']} channels)")

    # ---- QC ---------------------------------------------------------------
    sens_map_free = mne.sensitivity_map(fwd, ch_type="mag", mode="free")
    sens_map_fixed = mne.sensitivity_map(fwd, ch_type="mag", mode="fixed")
    sens_map_free.save(str(OUT / "sensitivity-free"), overwrite=True, verbose=False)
    sens_map_fixed.save(str(OUT / "sensitivity-fixed"), overwrite=True, verbose=False)

    stats.update(
        n_sources=int(n_src),
        n_sources_per_hemi=[int(s["nuse"]) for s in src],
        n_channels_fwd=int(fwd["nchan"]),
        gain_shape=list(fwd["sol"]["data"].shape),
        bem_vertices=int(len(model[0]["rr"])),
        bem_conductivity=list(cfg.BEM_CONDUCTIVITY),
        src_spacing=cfg.SRC_SPACING,
        mindist_mm=5.0,
        surrogate_subject=cfg.SURROGATE_SUBJECT,
        sensitivity_free_median=float(np.median(sens_map_free.data)),
        sensitivity_fixed_median=float(np.median(sens_map_fixed.data)),
    )
    cfg.save_json(stats, OUT / "coreg_qc.json")

    pd.DataFrame([dict(
        metric=k, value=(v if not isinstance(v, (list, dict)) else str(v))
    ) for k, v in stats.items()]).to_csv(
        cfg.RESULTS_DIR / "table_coregistration.csv", index=False)

    print("\nStage 03 complete.")


if __name__ == "__main__":
    main()
