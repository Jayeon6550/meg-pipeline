"""Compare coregistration strategies in the presence of hair.

The FastSCAN cloud follows the hair surface, not the scalp, so free three-axis
scaling inflates the template vertically. This script quantifies the hair
offset and compares scaling modes and point selections.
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

hsp = np.array([p["r"] for p in info["dig"] if p["kind"] == 4])


def run(scale_mode, keep=None, label=""):
    inf = info
    if keep is not None:
        dig = [p for p in info["dig"] if p["kind"] != 4] + \
              [p for p in info["dig"] if p["kind"] == 4 and keep(np.array(p["r"]))]
        inf = info.copy()
        with inf._unlock():
            inf["dig"] = dig
    c = Coregistration(inf, "fsaverage", SD, fiducials="auto")
    c.fit_fiducials(verbose=False)
    c.set_scale_mode(scale_mode)
    c.fit_icp(n_iterations=40, nasion_weight=10.0, verbose=False)
    c.omit_head_shape_points(distance=5.0 / 1000)
    c.fit_icp(n_iterations=40, nasion_weight=10.0, verbose=False)
    d = c.compute_dig_mri_distances() * 1000
    n_used = len(d)
    # evaluate on the hair-free face subset, always the same points
    face = hsp[(hsp[:, 1] > 0.02) & (hsp[:, 2] < 0.04)]
    dm = mne.dig_mri_distances(inf, c.trans, "fsaverage", SD, verbose=False)
    print(f"{label:34s} scale={np.round(c.scale, 3).tolist()}  "
          f"used={n_used:4d}  fit_resid={d.mean():5.2f} mm  "
          f"all_resid={dm.mean() * 1000:5.2f} mm")
    return c


print("head-shape points:", len(hsp))
face_mask = (hsp[:, 1] > 0.02) & (hsp[:, 2] < 0.04)
top_mask = hsp[:, 2] > 0.08
print(f"face-ish subset (y>20mm, z<40mm): {face_mask.sum()}")
print(f"top-of-head subset (z>80mm):      {top_mask.sum()}\n")

cands = [
    ("uniform", None, "uniform, all points"),
    ("3-axis", None, "3-axis, all points"),
    ("uniform", lambda r: r[2] < 0.07, "uniform, below z=70mm"),
    ("3-axis", lambda r: r[2] < 0.07, "3-axis, below z=70mm"),
    ("uniform", lambda r: (r[1] > -0.02) and (r[2] < 0.08),
     "uniform, front+lower"),
]
out = {}
for mode, keep, lab in cands:
    try:
        out[lab] = run(mode, keep, lab)
    except Exception as e:
        print(f"{lab:34s} FAILED: {e}")

# hair thickness under the uniform all-points solution
c = out.get("uniform, all points")
if c is not None:
    from mne.transforms import apply_trans, invert_transform
    import mne.surface as ms
    surf = mne.get_head_surf("fsaverage", subjects_dir=SD, verbose=False)
    scale = np.asarray(c.scale, float)
    rr = surf["rr"] * (scale if scale.size == 3 else scale[0])
    pts = apply_trans(c.trans, hsp)          # head -> mri
    from scipy.spatial import cKDTree
    dist, idx = cKDTree(rr).query(pts)
    # signed: positive means outside the scalp
    n = surf["nn"][idx]
    sgn = np.sign(np.einsum("ij,ij->i", pts - rr[idx], n))
    sd = dist * sgn * 1000
    print("\nsigned distance to scaled scalp (positive = outside):")
    for name, m in [("all", np.ones(len(sd), bool)),
                    ("face (y>20, z<40)", face_mask),
                    ("top (z>80)", top_mask)]:
        v = sd[m]
        print(f"  {name:20s} n={m.sum():4d}  median {np.median(v):6.1f} mm  "
              f"p90 {np.percentile(v, 90):6.1f} mm")
