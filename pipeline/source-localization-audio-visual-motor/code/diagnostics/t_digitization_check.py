"""Quick standalone check of the digitization / coil-matching logic."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import mne
import avm_config as cfg
import avm_digitization as dig
mne.set_log_level("ERROR")

p8 = dig.read_fastscan_points(cfg.ELP_FILE)
hsp = dig.read_fastscan_points(cfg.HSP_FILE)
print("stylus (m):\n", np.round(p8, 4))
print("hsp shape", hsp.shape, "extent(m)", np.round(hsp.min(0), 3), np.round(hsp.max(0), 3))

for i in (1, 2, 3):
    mrk = dig.read_markers(cfg.mrk_file(i))
    print(f"\nmrk acq-{i} (m):\n", np.round(mrk, 4))
    m = dig.match_coils(mrk, p8[3:])
    for k, v in m.items():
        if k != "top5":
            print("  ", k, v)
    print("   top5:", [(t["permutation"], round(t["rms_mm"], 2)) for t in m["top5"]])

perm = dig.match_coils(dig.read_markers(cfg.mrk_file(1)), p8[3:])["best_permutation"]
elp = dig.build_elp(p8, perm)
print("\nELP passed to MNE (m):\n", np.round(elp, 4))

raw = mne.io.read_raw_kit(str(cfg.con_file("01")), mrk=[str(cfg.mrk_file(1))],
                          elp=elp, hsp=hsp, preload=False, verbose=False)
print("\ndev_head_t:\n", np.round(raw.info["dev_head_t"]["trans"], 4))
d = raw.info["dig"]
print("n dig points:", len(d))
kinds = {}
for pt in d:
    kinds[int(pt["kind"])] = kinds.get(int(pt["kind"]), 0) + 1
print("dig kinds (1=cardinal,2=hpi,4=extra):", kinds)
fid = {int(pt["ident"]): np.round(pt["r"], 4) for pt in d if int(pt["kind"]) == 1}
print("fiducials in head coords (m):", fid)
hs = np.array([pt["r"] for pt in d if int(pt["kind"]) == 4])
print("headshape in head coords extent (m):", np.round(hs.min(0), 3), np.round(hs.max(0), 3))
print("head radius approx (m):", np.round(np.linalg.norm(hs, axis=1).mean(), 4))
