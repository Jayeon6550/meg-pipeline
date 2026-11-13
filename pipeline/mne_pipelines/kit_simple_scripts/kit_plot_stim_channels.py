# plot_triggers.py
import os
from pathlib import Path

import mne
from mne_bids import (
    BIDSPath,
    find_matching_paths,
    get_entity_vals,
    make_report,
    print_dir_tree,
    read_raw_bids,
    get_datatypes,
)


# Use the constants instance
from pipeline.mne_pipelines.kit_general_pipelines.utilities import NYUAD_KIT_CONSTANTS as C
from pipeline.mne_pipelines.kit_simple_scripts.fast_browser import plot_raw_fast

# Resolve dataset root from env
MEG_DATA_PATH = os.getenv("MEG_DATA")
if not MEG_DATA_PATH:
    raise EnvironmentError("MEG_DATA is not set.")

data_path = Path(MEG_DATA_PATH)
print(f"Resolved path: {data_path.resolve()}")

# Project folder (adjust or move into your YAML config if you prefer)
PROJECT_NAME = "masked-priming-english_SPP"
DATASET_PATH = str(data_path / PROJECT_NAME)

# Show the BIDS tree
print_dir_tree(DATASET_PATH)

# Subject to plot
sub_id = "trigspp"

# Find the KIT raw file(s) for this subject using constants
meg_matches = find_matching_paths(
    DATASET_PATH,
    datatypes=C.DATATYPE,
    subjects=sub_id,
    extensions=tuple(C.MEG_EXTENSIONS),
)
if not meg_matches:
    raise FileNotFoundError(f"No MEG files found for sub-{sub_id} in {DATASET_PATH}")

meg_path = meg_matches[0].fpath
print(f"Plotting from: {meg_path}")

# Load raw
RAW_DATA = mne.io.read_raw_kit(meg_path, preload=False, verbose=False)

# Trigger lines (KIT 224-231) and the photodiode channel (KIT 232)
CHANNELS = C.trigger_and_photodiode_channels_MNE
missing = [ch for ch in CHANNELS if ch not in RAW_DATA.ch_names]
if missing:
    print(f"Warning: the following channels are not present in raw: {missing}")
picks = [ch for ch in CHANNELS if ch in RAW_DATA.ch_names]

# Keep only these channels and load them into memory (a few seconds). Without
# this the browser reads all 257 channels from the file again at every redraw
# and scroll, which is what makes it slow.
RAW_DATA.pick(picks).load_data(verbose=False)
print(f"Loaded {len(picks)} channels, {RAW_DATA.times[-1]:.0f} s: {picks}")

# Plot the trigger and photodiode channels
plot_raw_fast(
    RAW_DATA,
    picks=picks,
    scalings={"misc": C.DEFAULT_MISC_CHANNELS_AMPLITUDE_SCALE},
    duration=C.DEFAULT_TIME_SCALE,
)
