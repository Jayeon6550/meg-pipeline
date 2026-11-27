import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mne
from vcp.utils import detect_pulses_array

raw = mne.io.read_raw_kit(
    r"C:\Users\hz3752\Box\MEG\Data\visual_crowding_preview"
    r"\meg-computer-data\sub-015\Sub-015.con",
    preload=False, verbose="ERROR")
misc = [f"MISC {i:03d}" for i in range(1, 9)]
picks = mne.pick_channels(raw.ch_names, misc)
data = raw.get_data(picks=picks)
for name, x in zip(misc, data):
    p, hi, lo, m = detect_pulses_array(x, raw.info["sfreq"])
    print(name, "->", len(p), "pulses", flush=True)
print("done")
