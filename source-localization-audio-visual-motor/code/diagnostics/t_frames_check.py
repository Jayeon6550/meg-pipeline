"""Do the frames actually show the response emerging from baseline?

With a fixed colour scale, the fraction of coloured (non-grey) pixels should be
near zero before the stimulus and rise at the response peak. If it is flat, the
scale was not held fixed and the animation is meaningless.
"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from PIL import Image
import avm_config as cfg

FR = cfg.PROJECT_ROOT / "viewer" / "frames"
man = json.loads((FR / "manifest.json").read_text())
times = np.array(man["times"]) * 1000


def hot_fraction(path):
    im = np.asarray(Image.open(path).convert("RGB")).astype(float)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    # "hot" colormap pixels are strongly red/yellow: red clearly exceeds blue
    hot = (r - b > 40) & (r > 90)
    return float(hot.mean())


print(f"{'cond':10s} " + "".join(f"{t:>8.0f}" for t in
                                 [-150, -50, 0, 60, 110, 150, 200, 300, 450]))
sel = [int(np.argmin(np.abs(times - t)))
       for t in [-150, -50, 0, 60, 110, 150, 200, 300, 450]]
summary = {}
for cond in cfg.CONDITIONS:
    vals = [hot_fraction(FR / f"{cond}-{i:02d}.webp") for i in sel]
    print(f"{cond:10s} " + "".join(f"{100*v:8.2f}" for v in vals))
    allv = np.array([hot_fraction(FR / f"{cond}-{i:02d}.webp")
                     for i in range(len(times))])
    base = allv[times < -50].mean()
    peak = allv.max()
    summary[cond] = (base, peak, times[int(np.argmax(allv))])
    print(f"{'':10s} baseline mean {100*base:.2f}%, max {100*peak:.2f}% "
          f"at {times[int(np.argmax(allv))]:+.0f} ms, "
          f"ratio {peak/max(base,1e-6):.1f}x")

print("\nverdict:")
for cond, (base, peak, tpk) in summary.items():
    ok = peak > 3 * max(base, 1e-4)
    print(f"  {cond:10s} {'PASS' if ok else 'FAIL'} "
          f"(response {peak/max(base,1e-6):.1f}x baseline)")
