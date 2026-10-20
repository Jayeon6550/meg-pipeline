"""Exhaustive search: which 5 of the 8 stylus points are the HPI coils, and in
what order do they correspond to the .mrk rows?"""
import sys
from itertools import combinations, permutations
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import mne
import avm_config as cfg
import avm_digitization as dig
mne.set_log_level("ERROR")

LAB = ["NAS", "LT", "RT", "LPA", "RPA", "CF", "LF", "RF"]
p8 = dig.read_fastscan_points(cfg.ELP_FILE)


def dmat(P):
    return np.linalg.norm(P[:, None, :] - P[None, :, :], axis=-1) * 1000


print("stylus pairwise distances (mm):")
D = dmat(p8)
print("      " + "".join(f"{l:>7s}" for l in LAB))
for i, l in enumerate(LAB):
    print(f"{l:>5s} " + "".join(f"{D[i, j]:7.1f}" for j in range(8)))

for acq in (1, 2, 3):
    mrk = dig.read_markers(cfg.mrk_file(acq))
    print(f"\n=== acq-{acq} ===")
    Dm = dmat(mrk)
    print("mrk pairwise distances (mm):")
    for i in range(5):
        print(f"  M{i+1} " + "".join(f"{Dm[i, j]:7.1f}" for j in range(5)))

    results = []
    for subset in combinations(range(8), 5):
        S = p8[list(subset)]
        for perm in permutations(range(5)):
            _, _, rms = dig.procrustes_rigid(S[list(perm)], mrk)
            results.append((rms * 1000, subset, perm))
    results.sort()
    print("  best 8 subset/permutation combinations:")
    for rms, subset, perm in results[:8]:
        names = [LAB[subset[i]] for i in perm]
        print(f"    rms={rms:6.2f} mm  subset={[LAB[s] for s in subset]}  "
              f"mrk-order={names}")

    # restricted to the documented coil subset (LPA,RPA,CF,LF,RF)
    S = p8[3:]
    sub = sorted(
        ((dig.procrustes_rigid(S[list(pp)], mrk)[2] * 1000, pp)
         for pp in permutations(range(5)))
    )
    print("  within documented coil subset, best 3:")
    for rms, pp in sub[:3]:
        print(f"    rms={rms:6.2f} mm  order={[LAB[3 + i] for i in pp]}")
