"""How much does the ear-coil labelling ambiguity actually matter?

Builds dev_head_t under both candidate coil subsets and measures the resulting
displacement at the MEG sensors and at the digitized head-shape points.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import mne
import avm_config as cfg
import avm_digitization as dig
mne.set_log_level("ERROR")

LAB = ["NAS", "LT", "RT", "LPA", "RPA", "CF", "LF", "RF"]
p8 = dig.read_fastscan_points(cfg.ELP_FILE)
hsp = dig.read_fastscan_points(cfg.HSP_FILE)

# Option A (anatomical / file order): fiducials NAS,LT,RT ; coils LPA,RPA,CF,LF,RF
elp_A = np.vstack([p8[[0, 1, 2]], p8[[3, 4, 5, 6, 7]]])
# Option B: fiducials NAS,LPA,RPA ; coils LT,RT,CF,LF,RF
elp_B = np.vstack([p8[[0, 3, 4]], p8[[1, 2, 5, 6, 7]]])

out = {}
for name, elp in (("A_coils=LPA,RPA,CF,LF,RF", elp_A), ("B_coils=LT,RT,CF,LF,RF", elp_B)):
    raws = {}
    for acq in (1, 3):
        r = mne.io.read_raw_kit(str(cfg.con_file("01")), mrk=[str(cfg.mrk_file(acq))],
                                elp=elp, hsp=hsp, preload=False, verbose=False)
        raws[acq] = np.array(r.info["dev_head_t"]["trans"], float)
    out[name] = raws
    print(f"{name}: dev_head_t acq1 translation (mm) "
          f"{np.round(raws[1][:3, 3] * 1000, 2)}")

# Sensor positions in device coordinates
raw = mne.io.read_raw_kit(str(cfg.con_file("01")), preload=False, verbose=False)
sens = np.array([c["loc"][:3] for c in raw.info["chs"]
                 if c["kind"] == mne.io.constants.FIFF.FIFFV_MEG_CH])
print("\nn sensors:", len(sens))

A1, B1 = out["A_coils=LPA,RPA,CF,LF,RF"][1], out["B_coils=LT,RT,CF,LF,RF"][1]
A3 = out["A_coils=LPA,RPA,CF,LF,RF"][3]

print("\nA vs B (acq-1), displacement at sensors:")
print("  ", dig.transform_discrepancy_mm(A1, B1, sens))
print("A acq-1 vs A acq-3 (marker repeat reliability):")
print("  ", dig.transform_discrepancy_mm(A1, A3, sens))

# Sanity: where does the head shape land relative to the helmet?
for name, T in (("A", A1), ("B", B1)):
    Tinv = np.linalg.inv(T)                    # head -> device
    ph = np.hstack([hsp, np.ones((len(hsp), 1))])
    hsp_dev = (Tinv @ ph.T).T[:, :3]
    d = np.linalg.norm(hsp_dev[:, None, :] - sens[None, :, :], axis=-1).min(axis=1)
    print(f"\nOption {name}: head-shape point to nearest sensor (mm): "
          f"min={d.min()*1000:.1f} median={np.median(d)*1000:.1f} "
          f"max={d.max()*1000:.1f}  n_inside_helmet(<0)={int((d < 0).sum())}")
