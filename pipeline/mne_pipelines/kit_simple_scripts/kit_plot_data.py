# kit_plot_data.py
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
    ignore_nosub=True
)
if not meg_matches:
    raise FileNotFoundError(f"No MEG files found for sub-{sub_id} in {DATASET_PATH}")

meg_path = meg_matches[0].fpath
print(f"Plotting from: {meg_path}")

# Load raw
RAW_DATA = mne.io.read_raw_kit(meg_path, preload=False, verbose=False)

# Plot all channels
# We simply call plot() without restricting 'picks' to just the trigger channels.
plot_raw_fast(
    RAW_DATA,
    duration=C.DEFAULT_TIME_SCALE,
    scalings="auto",  # Let MNE choose appropriate scalings for MEG/MISC/etc.
)
