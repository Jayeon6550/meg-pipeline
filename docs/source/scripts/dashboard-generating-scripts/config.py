"""
Configuration for the empty-room data quality dashboard pipeline.

The empty-room dataset on NYU Box is now BIDS valid and laid out as:

    <empty-room>/sub-emptyroom/ses-YYYYMMDD/meg/
        sub-emptyroom_ses-YYYYMMDD_task-noise_acq-kit_run-XX_meg.con   (KIT system)
        sub-emptyroom_ses-YYYYMMDD_task-noise_acq-opm_run-XX_meg.fif   (OPM system)
        sub-emptyroom_ses-YYYYMMDD_task-noise_acq-kit_run-XX_channels.tsv
        ...

The system is identified by the BIDS "acq" entity in the file name
(acq-kit gives a .con file, acq-opm gives a .fif file), not by a sub folder
as in the previous (pre BIDS) layout.

All output paths are anchored to the location of this file so the scripts work
the same way whether they are launched from the repository root, from
docs/source, or from a GitHub Action.
"""

import os

# ---------------------------------------------------------------------------
# Path anchoring
# ---------------------------------------------------------------------------

# .../docs/source/scripts/dashboard-generating-scripts
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# .../docs/source   (two levels up from the scripts folder)
DOCS_SOURCE = os.path.abspath(os.path.join(SCRIPT_DIR, os.pardir, os.pardir))

# Generated interactive figures consumed by the .rst pages.
# (Overridable via env for isolated testing.)
STATIC_DASHBOARD_DIR = os.environ.get(
    "DASHBOARD_STATIC_DIR",
    os.path.join(DOCS_SOURCE, "_static", "2-data-quality-dashboards"),
)

# CSV tables rendered by the docs and committed to the repository.
DATA_DASHBOARD_DIR = os.environ.get(
    "DASHBOARD_DATA_DIR",
    os.path.join(DOCS_SOURCE, "data", "data-quality-dashboards"),
)

# Local working directory where the raw empty-room files are downloaded.
# This is throw away data (large) and must NOT be committed: keep it out of the
# docs tree. Overridable so a CI runner can point it at a temp disk.
LOCAL_DATA_DIR = os.environ.get(
    "EMPTYROOM_DOWNLOAD_DIR",
    os.path.join(DOCS_SOURCE, os.pardir, os.pardir, ".dashboard_cache", "empty-room"),
)

# ---------------------------------------------------------------------------
# Box source location
# ---------------------------------------------------------------------------
# Authentication uses a single JWT settings JSON, provided either as the
# BOX_CLIENT_SDK_CONFIG environment variable (recommended, matches the
# box-dataset-info workflow) or as a local box_config.json file for manual runs.
BOX_CONFIG_ENV_VAR = "BOX_CLIENT_SDK_CONFIG"
BOX_CONFIG_LOCAL_FILE = os.environ.get(
    "BOX_CONFIG_FILE", os.path.join(SCRIPT_DIR, "box_config.json")
)

# Preferred: a Box folder ID pointing directly at the dataset root that
# contains the sub-emptyroom folder (i.e. the "empty-room" folder).
BOX_EMPTYROOM_FOLDER_ID = os.environ.get("BOX_EMPTYROOM_FOLDER_ID", "").strip()

# Fallback: start from a parent folder ID and walk a relative path to reach the
# folder that contains sub-emptyroom. BOX_MEG_DATA_PARENT_FOLDER_ID is the same
# secret already used by the box-dataset-info workflow.
BOX_PARENT_FOLDER_ID = os.environ.get("BOX_MEG_DATA_PARENT_FOLDER_ID", "0").strip() or "0"
BOX_EMPTYROOM_RELPATH = os.environ.get(
    "BOX_EMPTYROOM_RELPATH", "Data/empty-room"
).strip("/")

# The BIDS subject folder inside the dataset root.
BIDS_SUBJECT = "sub-emptyroom"

# ---------------------------------------------------------------------------
# System definitions
# ---------------------------------------------------------------------------
# Each system is keyed by its BIDS acq entity.
SYSTEMS = {
    "kit": {
        "acq": "kit",
        "extension": ".con",
        "label": "KIT",
        "metrics_csv": os.path.join(DATA_DASHBOARD_DIR, "kit-empty-room-metrics.csv"),
        "per_channel_csv": os.path.join(DATA_DASHBOARD_DIR, "kit-per-channel-metrics.csv"),
        # Provisional acceptance thresholds (see noise_metrics.csv / lab manual).
        "noise_floor_threshold": 30.0,   # fT/sqrt(Hz), median across channels
        "rms_threshold": 1000.0,         # fT, median across channels
    },
    "opm": {
        "acq": "opm",
        "extension": ".fif",
        "label": "OPM",
        "metrics_csv": os.path.join(DATA_DASHBOARD_DIR, "opm-empty-room-metrics.csv"),
        "per_channel_csv": os.path.join(DATA_DASHBOARD_DIR, "opm-per-channel-metrics.csv"),
        "noise_floor_threshold": 60.0,   # fT/sqrt(Hz), median across channels
        "rms_threshold": 5000.0,         # fT, median across channels
    },
}

# ---------------------------------------------------------------------------
# Processing parameters
# ---------------------------------------------------------------------------
# Per system download limits (None means no limit). Keep OPM low: each .fif is
# large (about 1 GB) so a single new session per run is usually enough.
DOWNLOAD_LIMITS = {"kit": None, "opm": None}

# Re-download / re-process files even if they already appear in the metrics CSV.
FORCE_REPROCESS = os.environ.get("EMPTYROOM_FORCE_REPROCESS", "0") == "1"

# Skip BIDS derivatives (files carrying a proc- entity, e.g. proc-noisered)
# so raw empty-room noise is tracked consistently.
SKIP_DERIVATIVES = True

# Analysis window (seconds). The first TMIN seconds are skipped to avoid
# acquisition onset transients; data is used up to TMAX. Files shorter than
# TMIN + 1 s are used in full.
TMIN = 10.0
TMAX = 60.0

# PSD settings used for the noise floor and line-noise metrics.
PSD_FMIN = 1.0
PSD_FMAX = 200.0
# Band (Hz) over which the broadband noise floor is summarised.
NOISE_FLOOR_BAND = (5.0, 7.0)
# Mains line frequency (Hz). UAE mains is 50 Hz.
LINE_FREQ = 50.0

# Number of most recent sessions to render as sensor-topography maps.
N_TOPOMAP_SESSIONS = 6
