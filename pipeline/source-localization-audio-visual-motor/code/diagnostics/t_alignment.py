"""Render the coregistration: sensors, scalp, inner skull, source space."""
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
import avm_config as cfg
mne.set_log_level("ERROR")
mne.viz.set_3d_backend("pyvistaqt")

PRE, CO = cfg.DERIV_DIR / "preproc", cfg.DERIV_DIR / "coreg"
info = mne.read_epochs(str(PRE / "task-avm_desc-clean_epo.fif"),
                       preload=False, verbose=False).info
trans = mne.read_trans(str(CO / "task-avm_trans.fif"))
src = mne.read_source_spaces(str(CO / f"{cfg.SURROGATE_SUBJECT}-ico4-src.fif"),
                             verbose=False)

fig = mne.viz.plot_alignment(
    info, trans=trans, subject=cfg.SURROGATE_SUBJECT,
    subjects_dir=str(cfg.SUBJECTS_DIR), src=src,
    surfaces=dict(head=0.55, inner_skull=0.35), meg=["helmet", "sensors"],
    dig=True, coord_frame="head", show_axes=True, verbose=False)
for name, azi, ele in [("right", 0, 15), ("front", 90, 15),
                       ("top", 90, 80), ("left", 180, 15)]:
    mne.viz.set_3d_view(fig, azimuth=azi, elevation=ele, distance=0.65)
    fig.plotter.screenshot(str(cfg.FIG_DIR / f"_align_{name}.png"))
print("wrote alignment screenshots")

# numeric checks
sens = np.array([c["loc"][:3] for c in info["chs"]])
brain = np.vstack([s["rr"][s["vertno"]] for s in src])       # MRI coords, m
from mne.transforms import apply_trans, invert_transform
brain_head = apply_trans(invert_transform(trans), brain)
print("\nsource space in HEAD coordinates (mm):")
print("  x %.0f..%.0f   y %.0f..%.0f   z %.0f..%.0f"
      % (brain_head[:, 0].min()*1000, brain_head[:, 0].max()*1000,
         brain_head[:, 1].min()*1000, brain_head[:, 1].max()*1000,
         brain_head[:, 2].min()*1000, brain_head[:, 2].max()*1000))
print("  centroid:", np.round(brain_head.mean(0)*1000, 1))
print("sensors  centroid:", np.round(sens.mean(0)*1000, 1))
d = np.linalg.norm(brain_head[:, None, :] - sens[None, :, :], axis=-1).min(1)
print("distance from each source to the nearest sensor (mm): "
      "min %.1f  median %.1f  max %.1f"
      % (d.min()*1000, np.median(d)*1000, d.max()*1000))

hsp = np.array([p["r"] for p in info["dig"] if p["kind"] == 4])
print("head-shape z range (mm): %.0f .. %.0f"
      % (hsp[:, 2].min()*1000, hsp[:, 2].max()*1000))
print("brain     z range (mm): %.0f .. %.0f"
      % (brain_head[:, 2].min()*1000, brain_head[:, 2].max()*1000))
