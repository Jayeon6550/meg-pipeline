"""Where are the responsive sensors, in head coordinates?

If the visual response sits over posterior sensors and the auditory response
over lateral-temporal sensors, the device-to-head transform is right and any
localization error is in the head model. If they sit in the wrong place, the
transform is wrong.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
import avm_config as cfg
mne.set_log_level("ERROR")

PRE = cfg.DERIV_DIR / "preproc"
ev = {e.comment: e for e in mne.read_evokeds(
    str(PRE / "task-avm_desc-clean_ave.fif"), verbose=False)}

info = ev["visual"].info
pos = np.array([c["loc"][:3] for c in info["chs"]]) * 1000   # head coords, mm
names = np.array(info["ch_names"])
print("sensor positions in HEAD coordinates (mm):")
print("  x (L->R)  %.0f .. %.0f" % (pos[:, 0].min(), pos[:, 0].max()))
print("  y (P->A)  %.0f .. %.0f" % (pos[:, 1].min(), pos[:, 1].max()))
print("  z (I->S)  %.0f .. %.0f" % (pos[:, 2].min(), pos[:, 2].max()))

for cond, (lo, hi) in [("visual", (0.09, 0.13)), ("auditory", (0.09, 0.16)),
                       ("motor", (0.05, 0.12))]:
    e = ev[cond].copy().crop(lo, hi)
    amp = np.abs(e.data).max(axis=1)
    order = np.argsort(amp)[::-1][:15]
    p = pos[order]
    print(f"\n{cond}: 15 strongest sensors in {lo*1000:.0f}-{hi*1000:.0f} ms")
    print("  mean position  x %+6.1f  y %+6.1f  z %+6.1f mm"
          % (p[:, 0].mean(), p[:, 1].mean(), p[:, 2].mean()))
    print("  names:", ", ".join(names[order][:8]))
    # split by hemisphere / front-back
    print("  n with y>0 (anterior): %d / 15 ; n with y<0 (posterior): %d / 15"
          % ((p[:, 1] > 0).sum(), (p[:, 1] < 0).sum()))
    print("  n left (x<0): %d ; n right (x>0): %d"
          % ((p[:, 0] < 0).sum(), (p[:, 0] > 0).sum()))

# where is the head shape relative to the sensors?
dig = np.array([d["r"] for d in info["dig"] if d["kind"] == 4]) * 1000
fid = {int(d["ident"]): np.array(d["r"]) * 1000
       for d in info["dig"] if d["kind"] == 1}
print("\nfiducials (head coords, mm):",
      {k: np.round(v, 1).tolist() for k, v in fid.items()})
print("head-shape centroid: ", np.round(dig.mean(0), 1))
print("sensor centroid:     ", np.round(pos.mean(0), 1))
print("\nsensor radius from head origin: mean %.0f mm, min %.0f, max %.0f"
      % (np.linalg.norm(pos, axis=1).mean(), np.linalg.norm(pos, axis=1).min(),
         np.linalg.norm(pos, axis=1).max()))
