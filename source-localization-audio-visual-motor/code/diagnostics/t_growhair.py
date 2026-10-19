"""Choose the scalp-to-hair offset (`grow_hair`) from the data.

The laser scan follows hair. MNE can inflate the template scalp outward by a
fixed amount before ICP so that the *scalp+hair* surface is matched to the
digitized cloud while the brain stays where it belongs. Without it, the scale
factor absorbs the hair thickness and the whole head model is inflated.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
from mne.coreg import Coregistration
import avm_config as cfg
mne.set_log_level("ERROR")

raw = mne.io.read_raw_fif(
    str(cfg.DERIV_DIR / "preproc" / "run-01_desc-clean_raw.fif"),
    preload=False, verbose=False)
info = mne.pick_info(raw.info, mne.pick_types(raw.info, meg=True, ref_meg=False))
SD = str(cfg.SUBJECTS_DIR)

print(f"{'hair(mm)':>9s} {'scale':>7s} {'kept':>6s} {'resid_kept':>11s} "
      f"{'resid_all':>10s}")
best = None
for hair in [0, 2, 4, 6, 8, 10, 12, 14]:
    c = Coregistration(info, "fsaverage", SD, fiducials="auto")
    c.set_grow_hair(float(hair))
    c.fit_fiducials(verbose=False)
    c.set_scale_mode("uniform")
    c.fit_icp(n_iterations=40, nasion_weight=10.0, verbose=False)
    c.omit_head_shape_points(distance=5.0 / 1000)
    c.fit_icp(n_iterations=40, nasion_weight=10.0, verbose=False)
    kept = c.compute_dig_mri_distances() * 1000
    every = mne.dig_mri_distances(info, c.trans, "fsaverage", SD,
                                  verbose=False) * 1000
    s = float(np.asarray(c.scale).ravel()[0])
    print(f"{hair:9d} {s:7.3f} {len(kept):6d} {kept.mean():11.2f} "
          f"{every.mean():10.2f}")
    if best is None or every.mean() < best[1]:
        best = (hair, every.mean(), s, len(kept), kept.mean())

print(f"\nbest by residual over all points: grow_hair={best[0]} mm, "
      f"scale={best[2]:.3f}, resid_all={best[1]:.2f} mm, "
      f"kept={best[3]} at {best[4]:.2f} mm")
