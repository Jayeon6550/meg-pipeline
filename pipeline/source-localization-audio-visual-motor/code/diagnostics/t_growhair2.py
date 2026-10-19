"""Pick grow_hair using the hair-free face region as the criterion.

For the physically correct fit, digitized points should lie ON the scalp over
the face (no hair) and OUTSIDE it over the upper head (hair). We sweep
grow_hair and, for each, measure the signed distance of the digitized points to
the *un-inflated* scaled scalp. The right value is the one that brings the face
offset to zero.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
from mne.coreg import Coregistration
from mne.transforms import apply_trans
from scipy.spatial import cKDTree
import avm_config as cfg
mne.set_log_level("ERROR")

raw = mne.io.read_raw_fif(
    str(cfg.DERIV_DIR / "preproc" / "run-01_desc-clean_raw.fif"),
    preload=False, verbose=False)
info = mne.pick_info(raw.info, mne.pick_types(raw.info, meg=True, ref_meg=False))
SD = str(cfg.SUBJECTS_DIR)
hsp = np.array([p["r"] for p in info["dig"] if p["kind"] == 4])
face = (hsp[:, 1] > 0.02) & (hsp[:, 2] < 0.04)
top = hsp[:, 2] > 0.08
surf0 = mne.get_head_surf("fsaverage", subjects_dir=SD, verbose=False)
print(f"face points {face.sum()}, top points {top.sum()}\n")
print(f"{'hair':>5s} {'scale':>7s} {'face_med':>9s} {'face_p25':>9s} "
      f"{'top_med':>8s} {'fit':>6s}")

rows = []
for hair in [0, 4, 8, 10, 12, 14, 16, 18]:
    c = Coregistration(info, "fsaverage", SD, fiducials="auto")
    c.set_grow_hair(float(hair))
    c.fit_fiducials(verbose=False)
    c.set_scale_mode("uniform")
    c.fit_icp(n_iterations=40, nasion_weight=10.0, verbose=False)
    c.omit_head_shape_points(distance=5.0 / 1000)
    c.fit_icp(n_iterations=40, nasion_weight=10.0, verbose=False)
    s = float(np.asarray(c.scale).ravel()[0])
    rr = surf0["rr"] * s                       # un-inflated scaled scalp
    pts = apply_trans(c.trans, hsp)
    dist, idx = cKDTree(rr).query(pts)
    sgn = np.sign(np.einsum("ij,ij->i", pts - rr[idx], surf0["nn"][idx]))
    sd = dist * sgn * 1000
    fit = c.compute_dig_mri_distances().mean() * 1000
    print(f"{hair:5d} {s:7.3f} {np.median(sd[face]):9.2f} "
          f"{np.percentile(sd[face], 25):9.2f} {np.median(sd[top]):8.2f} "
          f"{fit:6.2f}")
    rows.append((hair, s, np.median(sd[face]), np.median(sd[top])))

best = min(rows, key=lambda r: abs(r[2]))
print(f"\nface offset closest to zero at grow_hair={best[0]} mm "
      f"(scale {best[1]:.3f}, face {best[2]:+.2f} mm, top {best[3]:+.2f} mm)")
