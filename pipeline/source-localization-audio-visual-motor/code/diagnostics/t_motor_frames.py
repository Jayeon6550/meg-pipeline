"""Why are the motor frames empty?"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, mne, hashlib
import avm_config as cfg
mne.set_log_level("ERROR")
SRC = cfg.DERIV_DIR / "source"
FR = cfg.PROJECT_ROOT / "viewer" / "frames"

for cond in cfg.CONDITIONS:
    stc = mne.read_source_estimate(str(SRC / f"{cond}_dSPM"), subject="fsaverage")
    post = stc.copy().crop(0.0, 0.5).data
    a = np.abs(post)
    print(f"{cond:9s} shape {post.shape}  max {a.max():7.2f}  "
          f"p96 {np.percentile(a,96):6.2f}  p99.95 {np.percentile(a,99.95):6.2f}")
    # how many vertices exceed the lower clim at the response peak?
    for t in [0.11, 0.12, 0.13, 0.15]:
        i = int(np.argmin(np.abs(stc.times - t)))
        d = np.abs(stc.data[:, i])
        print(f"    t={t*1000:4.0f} ms  max {d.max():6.2f}  "
              f"n>p96 {(d > np.percentile(a,96)).sum():5d}")

print("\nframe file hashes (are motor frames all identical?)")
for cond in cfg.CONDITIONS:
    hs = []
    for i in [5, 20, 30, 32, 40]:
        p = FR / f"{cond}-{i:02d}.webp"
        hs.append(hashlib.md5(p.read_bytes()).hexdigest()[:8])
    print(f"  {cond:9s} {hs}  unique={len(set(hs))}")
