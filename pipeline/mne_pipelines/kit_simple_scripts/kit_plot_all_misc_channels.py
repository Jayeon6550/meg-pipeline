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
PROJECT_NAME = "kidlang"
DATASET_PATH = str(data_path / PROJECT_NAME)

# Show the BIDS tree
print_dir_tree(DATASET_PATH)

# Subject to plot
sub_id = "Y0312"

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

# Detect all misc channels dynamically
misc_picks = mne.pick_types(RAW_DATA.info, meg=False, eeg=False, stim=False, misc=True)
if len(misc_picks) == 0:
    print("No MISC channels found in the raw data.")
else:
    print(f"Found {len(misc_picks)} MISC channels: {[RAW_DATA.ch_names[p] for p in misc_picks]}")
    # Plot only the misc channels
    plot_raw_fast(
        RAW_DATA,
        picks=misc_picks,
        scalings={"misc": C.DEFAULT_MISC_CHANNELS_AMPLITUDE_SCALE},
        duration=C.DEFAULT_TIME_SCALE,
    )
