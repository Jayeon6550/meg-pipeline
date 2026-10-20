"""Is the 180-200 ms frontal deflection a blink (broad field) or a bad
channel (one or two channels)?"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
import avm_config as cfg
mne.set_log_level("ERROR")

PRE = cfg.DERIV_DIR / "preproc"
ev = {e.comment: e for e in mne.read_evokeds(
    str(PRE / "task-avm_desc-clean_ave.fif"), verbose=False)}
e = ev["visual"]
info = e.info
pos = np.array([c["loc"][:3] for c in info["chs"]]) * 1000
names = np.array(info["ch_names"])

for t in [0.110, 0.180, 0.200]:
    i = int(np.argmin(np.abs(e.times - t)))
    d = e.data[:, i] * 1e15
    a = np.abs(d)
    print(f"\n=== visual at {t*1000:.0f} ms ===")
    print(f"  n channels |B| > 100 fT: {(a>100).sum()}, > 200 fT: {(a>200).sum()}")
    k = np.argsort(a)[::-1][:12]
    for j in k:
        print(f"    {names[j]:8s} {d[j]:+8.1f} fT   y={pos[j,1]:+6.1f} "
              f"z={pos[j,2]:+6.1f} x={pos[j,0]:+6.1f}")
    big = a > 100
    if big.sum() > 2:
        print(f"  centroid of |B|>100 fT: y={pos[big,1].mean():+6.1f} "
              f"z={pos[big,2].mean():+6.1f} x={pos[big,0].mean():+6.1f}")

# per-trial consistency: is it in every trial, or a few?
ep = mne.read_epochs(str(PRE / "task-avm_desc-clean_epo.fif"), preload=True,
                     verbose=False)["visual"]
i = int(np.argmin(np.abs(ep.times - 0.18)))
ch = list(names).index("MEG 087")
v = ep.get_data(copy=False)[:, ch, i] * 1e15
print(f"\nMEG 087 at 180 ms across {len(v)} visual trials:")
print(f"  mean {v.mean():+7.1f} fT, sd {v.std():6.1f}, "
      f"median {np.median(v):+7.1f}, "
      f"n beyond +/-500 fT: {(np.abs(v)>500).sum()}")
q = np.percentile(v, [5, 25, 50, 75, 95])
print("  percentiles 5/25/50/75/95:", np.round(q, 0).tolist())
