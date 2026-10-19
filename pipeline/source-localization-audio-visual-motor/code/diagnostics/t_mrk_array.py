"""Confirm that passing markers as an array is equivalent to passing paths,
and that MNE averages a list of marker files."""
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
elp = np.vstack([p8[[0, 1, 2]], p8[[3, 4, 5, 6, 7]]])


def T(mrk):
    r = mne.io.read_raw_kit(str(cfg.con_file("01")), mrk=mrk, elp=elp, hsp=hsp,
                            preload=False, verbose=False)
    return np.array(r.info["dev_head_t"]["trans"], float)


m1 = dig.read_markers(cfg.mrk_file(1))
m3 = dig.read_markers(cfg.mrk_file(3))
mavg = (m1 + m3) / 2.0

t_path = T([str(cfg.mrk_file(1))])
t_arr = T(m1)
print("path vs array, max abs diff:", np.abs(t_path - t_arr).max())

t_list = T([str(cfg.mrk_file(1)), str(cfg.mrk_file(3))])
t_mean = T(mavg)
print("MNE list-of-two vs my mean array, max abs diff:", np.abs(t_list - t_mean).max())

sens = np.array([c["loc"][:3] for c in
                 mne.io.read_raw_kit(str(cfg.con_file("01")), preload=False,
                                     verbose=False).info["chs"]
                 if c["kind"] == mne.io.constants.FIFF.FIFFV_MEG_CH])
print("list vs mean, sensor displacement:",
      dig.transform_discrepancy_mm(t_list, t_mean, sens))
print("\naveraged marker set (mm):\n", np.round(mavg * 1000, 2))
