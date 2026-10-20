"""What is the large frontal component at ~200 ms?"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
import avm_config as cfg
cfg.apply_rc()
import matplotlib.pyplot as plt
mne.set_log_level("ERROR")

PRE = cfg.DERIV_DIR / "preproc"
ev = {e.comment: e for e in mne.read_evokeds(
    str(PRE / "task-avm_desc-clean_ave.fif"), verbose=False)}
info = ev["visual"].info
pos = np.array([c["loc"][:3] for c in info["chs"]]) * 1000
names = np.array(info["ch_names"])

for cond in ["visual", "auditory", "motor"]:
    e = ev[cond]
    gfp = e.data.std(axis=0) * 1e15
    print(f"\n{cond}: GFP over time (fT)")
    for t in [-0.2, -0.1, 0.0, 0.05, 0.09, 0.11, 0.15, 0.2, 0.25, 0.3, 0.4,
              0.5, 0.6, 0.7, 0.8]:
        i = int(np.argmin(np.abs(e.times - t)))
        d = np.abs(e.data[:, i])
        k = int(np.argmax(d))
        print(f"   {t*1000:6.0f} ms  GFP {gfp[i]:6.1f}  max ch {names[k]:8s} "
              f"y={pos[k,1]:+6.1f} z={pos[k,2]:+6.1f}  {d[k]*1e15:7.1f} fT")
    # anterior vs posterior power over time
    ant = pos[:, 1] > 40
    post = pos[:, 1] < -40
    print(f"   anterior sensors n={ant.sum()}, posterior n={post.sum()}")
    for t in [0.11, 0.2, 0.3, 0.5]:
        i = int(np.argmin(np.abs(e.times - t)))
        print(f"   {t*1000:4.0f} ms  anterior RMS "
              f"{np.sqrt((e.data[ant, i]**2).mean())*1e15:6.1f} fT   "
              f"posterior RMS {np.sqrt((e.data[post, i]**2).mean())*1e15:6.1f} fT")

fig, axes = plt.subplots(3, 6, figsize=(11, 6))
for r, cond in enumerate(["visual", "auditory", "motor"]):
    for c, t in enumerate([0.05, 0.09, 0.11, 0.15, 0.2, 0.3]):
        ev[cond].plot_topomap(times=[t], axes=axes[r, c], colorbar=False,
                              show=False, sensors=False, res=64)
        axes[r, c].set_title(f"{cond[:3]} {t*1000:.0f}ms", fontsize=7)
fig.savefig(cfg.FIG_DIR / "_diag_topomaps.png", dpi=140)
print("\nwrote _diag_topomaps.png")
