# kit_read_bids_fif.py
import os
from pathlib import Path

import mne
from mne_bids import (
    BIDSPath,
    find_matching_paths,
    get_entity_vals,
    print_dir_tree,
)

# Use the constants instance
from pipeline.mne_pipelines.kit_general_pipelines.utilities import NYUAD_KIT_CONSTANTS as C

# Resolve dataset root from env
MEG_DATA_PATH = os.getenv("MEG_DATA")
if not MEG_DATA_PATH:
    raise EnvironmentError("MEG_DATA is not set.")

data_path = Path(MEG_DATA_PATH)
print(f"Resolved path: {data_path.resolve()}")

# Project folder
PROJECT_NAME = "kidlang"
DATASET_PATH = data_path / PROJECT_NAME

# Derivatives path (this serves as the BIDS root for converted FIF files)
DERIVATIVES_PATH = DATASET_PATH / "derivatives" / "kit2fiff"
print(f"Derivatives path: {DERIVATIVES_PATH}")

if not DERIVATIVES_PATH.exists():
    raise FileNotFoundError(f"Derivatives directory not found: {DERIVATIVES_PATH}")

# Show the BIDS tree in derivatives
print_dir_tree(str(DERIVATIVES_PATH))

# Subject to read
sub_id = "Y0312"

# Find the FIF raw file(s) for this subject in the derivatives folder
# Files are directly in the subject folder (not BIDS meg/ subfolder)
subject_dir = DERIVATIVES_PATH / f"sub-{sub_id}"
print(f"Searching in: {subject_dir}")

# Use glob to find all .fif files directly in the subject folder
fif_files = list(subject_dir.glob("*.fif"))

if not fif_files:
    raise FileNotFoundError(f"No FIF files found for sub-{sub_id} in {subject_dir}")

# Pick the first split file (you can adjust this logic as needed)
meg_path = fif_files[0]
print(f"Found {len(fif_files)} FIF file(s):")
print(f"Found file: {meg_path}")

# Load raw data into memory (no plotting)
# We use read_raw_fif for .fif files.
RAW_DATA = mne.io.read_raw_fif(meg_path, preload=True, verbose=True)

print(f"Successfully loaded {meg_path}")
print(RAW_DATA.info)
