"""
Stage 10 -- Sensitivity analyses supporting the Discussion.

Two choices in the geometry pipeline are not fully determined by the data, and
the manuscript quantifies both rather than asserting that they do not matter.

A. Ear-landmark assignment. The stylus digitizes eight points; which of them are
   the head-position coils near the ears and which are the anatomical tragus
   landmarks is a labelling convention. This computes the device-to-head
   transform under both readings and reports how far the sensor array moves.

B. Template scaling mode. Uniform against three-axis scaling, evaluated both on
   the points each fit retains and, crucially, on the whole digitized cloud.

Outputs
-------
results/table_sensitivity.csv
derivatives/coreg/sensitivity.json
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
import avm_digitization as dig  # noqa: E402

mne.set_log_level("ERROR")
OUT = cfg.DERIV_DIR / "coreg"


def ear_landmark_sensitivity():
    cfg.banner("A. Ear-landmark assignment")
    p8 = dig.read_fastscan_points(cfg.ELP_FILE)
    hsp = dig.read_fastscan_points(cfg.HSP_FILE)
    mrk = [str(cfg.mrk_file(i)) for i in cfg.MARKERS_USED]

    # A: fiducials NAS,LT,RT ; coils LPA,RPA,CF,LF,RF   (the reading we use)
    elp_A = np.vstack([p8[[0, 1, 2]], p8[[3, 4, 5, 6, 7]]])
    # B: fiducials NAS,LPA,RPA ; coils LT,RT,CF,LF,RF
    elp_B = np.vstack([p8[[0, 3, 4]], p8[[1, 2, 5, 6, 7]]])

    def T(elp):
        r = mne.io.read_raw_kit(str(cfg.con_file(cfg.RUNS[0])), mrk=mrk, elp=elp,
                                hsp=hsp, preload=False, verbose=False)
        return np.array(r.info["dev_head_t"]["trans"], float)

    raw = mne.io.read_raw_kit(str(cfg.con_file(cfg.RUNS[0])), preload=False,
                              verbose=False)
    sens = np.array([c["loc"][:3] for c in raw.info["chs"]
                     if c["kind"] == mne.io.constants.FIFF.FIFFV_MEG_CH])

    d = dig.transform_discrepancy_mm(T(elp_A), T(elp_B), sens)
    print(f"  sensor displacement between the two readings: "
          f"mean {d['mean_mm']:.2f} mm, RMS {d['rms_mm']:.2f} mm, "
          f"max {d['max_mm']:.2f} mm")

    # marker repeat reliability, for scale
    ms = [dig.read_markers(cfg.mrk_file(i)) for i in cfg.MARKERS_USED]
    dr = dig.transform_discrepancy_mm(
        T(elp_A), T(elp_A), sens)  # identical by construction
    per_coil = np.linalg.norm(ms[0] - ms[1], axis=1) * 1000
    print(f"  for comparison, marker repeat reliability: "
          f"{per_coil.mean():.2f} mm mean")
    return dict(mean_mm=d["mean_mm"], rms_mm=d["rms_mm"], max_mm=d["max_mm"],
                marker_repeat_mean_mm=float(per_coil.mean()))


def scaling_mode_sensitivity():
    cfg.banner("B. Template scaling mode")
    raw = mne.io.read_raw_fif(
        str(cfg.DERIV_DIR / "preproc" / f"run-{cfg.RUNS[0]}_desc-clean_raw.fif"),
        preload=False, verbose=False)
    info = mne.pick_info(raw.info,
                         mne.pick_types(raw.info, meg=True, ref_meg=False))
    SD = str(cfg.SUBJECTS_DIR)

    rows = []
    for mode in ("uniform", "3-axis"):
        c = Coregistration(info, "fsaverage", SD, fiducials="auto")
        c.fit_fiducials(verbose=False)
        c.set_scale_mode(mode)
        c.fit_icp(n_iterations=cfg.COREG_ICP_ITERATIONS,
                  nasion_weight=cfg.COREG_NASION_WEIGHT, verbose=False)
        c.omit_head_shape_points(distance=cfg.COREG_OUTLIER_MM / 1000)
        c.fit_icp(n_iterations=cfg.COREG_ICP_ITERATIONS,
                  nasion_weight=cfg.COREG_NASION_WEIGHT, verbose=False)
        retained = c.compute_dig_mri_distances() * 1000
        every = mne.dig_mri_distances(info, c.trans, "fsaverage", SD,
                                      verbose=False) * 1000
        s = np.asarray(c.scale, float)
        rows.append(dict(
            scale_mode=mode,
            scale_x=float(s[0]), scale_y=float(s[1] if s.size == 3 else s[0]),
            scale_z=float(s[2] if s.size == 3 else s[0]),
            n_points_retained=int(len(retained)),
            residual_retained_mm=float(retained.mean()),
            residual_all_points_mm=float(every.mean()),
            plausible_scale=bool(np.all((0.8 < s) & (s < 1.25))),
        ))
        print(f"  {mode:8s} scale {np.round(s, 3).tolist()}  "
              f"retained {len(retained):4d} pts, residual "
              f"{retained.mean():5.2f} mm on retained / "
              f"{every.mean():5.2f} mm on all")
    return rows


def main():
    ear = ear_landmark_sensitivity()
    scal = scaling_mode_sensitivity()

    cfg.save_json(dict(ear_landmark=ear, scaling_mode=scal),
                  OUT / "sensitivity.json")

    rows = [dict(analysis="ear landmark assignment", parameter=k, value=v)
            for k, v in ear.items()]
    for r in scal:
        for k, v in r.items():
            if k == "scale_mode":
                continue
            rows.append(dict(analysis=f"scaling mode: {r['scale_mode']}",
                             parameter=k, value=v))
    pd.DataFrame(rows).to_csv(cfg.RESULTS_DIR / "table_sensitivity.csv",
                              index=False)
    print("\nStage 10 complete.")


if __name__ == "__main__":
    main()
