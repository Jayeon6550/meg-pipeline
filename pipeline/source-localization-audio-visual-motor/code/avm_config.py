"""
Configuration and shared utilities for the audio-visual-motor MEG source
localization pipeline (NYUAD KIT 208-channel system).

Single source of truth for paths, parameters and channel conventions.
All numbers that appear in the manuscript are defined here or derived from
the outputs of the numbered pipeline stages.

Author: NEUROWAVES lab, New York University Abu Dhabi
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]

BIDS_ROOT = Path(
    os.environ.get(
        "AVM_BIDS_ROOT", r"C:\Users\hz3752\Box\MEG\Data\audio-visual-motor"
    )
)

SUBJECT = "sub-001"
SESSION = "ses-01"
TASK = "audiovisualmotor"
RUNS = ["01", "02", "03"]

MEG_DIR = BIDS_ROOT / SUBJECT / SESSION / "meg"

DERIV_DIR = PROJECT_ROOT / "derivatives"
FIG_DIR = PROJECT_ROOT / "figures"
RESULTS_DIR = PROJECT_ROOT / "results"
LOG_DIR = PROJECT_ROOT / "logs"
SUBJECTS_DIR = DERIV_DIR / "freesurfer"

for _d in (DERIV_DIR, FIG_DIR, RESULTS_DIR, LOG_DIR, SUBJECTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Surrogate anatomy: fsaverage scaled to this subject's digitized head shape
SURROGATE_SUBJECT = "sub-001-fsaverage-scaled"


def con_file(run: str) -> Path:
    return MEG_DIR / f"{SUBJECT}_{SESSION}_task-{TASK}_run-{run}_meg.con"


def mrk_file(idx: int) -> Path:
    """idx is 1-based, matching the acq- entity."""
    return MEG_DIR / f"{SUBJECT}_{SESSION}_task-rest_acq-{idx}_space-ALS_markers.mrk"


HSP_FILE = MEG_DIR / f"{SUBJECT}_{SESSION}_acq-head_headshape.pos"
ELP_FILE = MEG_DIR / f"{SUBJECT}_{SESSION}_acq-points_headshape.pos"

# --------------------------------------------------------------------------
# Marker (HPI) handling -- see derivatives/digitization/digitization_qc.json
# --------------------------------------------------------------------------
# Three marker measurements were acquired (acq-1, acq-2, acq-3). acq-2 is
# rejected: its 4th and 5th coils were localized 0.5 mm apart, i.e. the
# left- and right-forehead coils collapsed onto a single position, which is
# geometrically impossible (they are 74.8 mm apart on the digitizer). acq-1 and
# acq-3 agree to 1.5 mm RMS at the sensors and are averaged.
MARKERS_USED = [1, 3]
MARKERS_REJECTED = {
    2: "coils 4 and 5 localized 0.5 mm apart (true separation 74.8 mm); "
       "marker-fit failure"
}

# Stylus point order in the NYUAD FastSCAN export
# (pipeline/field_trip_pipelines/.../read_head_shape_laser.m)
STYLUS_LABELS = ["NAS", "LT", "RT", "LPA", "RPA", "CF", "LF", "RF"]
# Rows 0-2 are the anatomical fiducials handed to MNE as (nasion, LPA, RPA);
# rows 3-7 are the five HPI coils. Their order matches the .mrk row order
# (verified geometrically in s02: Procrustes residual 6.9 mm for the identity
# mapping vs 8.4 mm for the runner-up).
FIDUCIAL_INDICES = [0, 1, 2]
COIL_INDICES = [3, 4, 5, 6, 7]
COIL_PERMUTATION = [0, 1, 2, 3, 4]   # stylus coil order -> .mrk row order


# --------------------------------------------------------------------------
# KIT trigger conventions (NYUAD)
# --------------------------------------------------------------------------
# KIT channel 224..231 map onto MNE 'MISC 001'..'MISC 008'.
KIT_TO_MISC = {224 + i: f"MISC {i + 1:03d}" for i in range(8)}
MISC_TO_KIT = {v: k for k, v in KIT_TO_MISC.items()}

# Stimulus presentation (auditory_vs_visual.m, Psychtoolbox/VPixx pixel mode):
#   trigch224 = [4 0 0]   -> visual   full-field white flash
#   trigch225 = [16 0 0]  -> auditory 200 Hz harmonic tone
#   trigch226 = [64 0 0]  -> motor    button press (response-locked)
CONDITIONS = {
    "visual": dict(kit_channel=224, misc="MISC 001", event_id=1, color="#1f77b4"),
    "auditory": dict(kit_channel=225, misc="MISC 002", event_id=2, color="#d62728"),
    "motor": dict(kit_channel=226, misc="MISC 003", event_id=3, color="#2ca02c"),
}
EVENT_ID = {k: v["event_id"] for k, v in CONDITIONS.items()}
TRIGGER_CHANNELS = [v["misc"] for v in CONDITIONS.values()]

N_TRIALS_EXPECTED_PER_RUN = {"visual": 50, "auditory": 50, "motor": 50}

# --------------------------------------------------------------------------
# Timing corrections
# --------------------------------------------------------------------------
# Measured at NYUAD 2026-07 with a photodiode on the PROPixx projector output
# (pipeline/mne_pipelines/photodiode_pipelines/apply_correction.py).
# Trigger 224 asserted -> participant actually sees the flash.
PROJECTOR_LAG_MS = 8.36
PROJECTOR_LAG_SD_MS = 0.48
# The auditory chain has its own (unmeasured) latency; the visual correction is
# applied only to the visual condition and this is stated explicitly in the
# manuscript.
APPLY_PROJECTOR_CORRECTION = True

# --------------------------------------------------------------------------
# Pulse detection (lab hysteretic detector, utilities.detect_pulses_on_channel)
# --------------------------------------------------------------------------
PULSE_KW = dict(
    absolute_floor=0.3,
    mad_mult=12.0,
    hysteresis_frac=0.8,
    min_width_ms=3.0,
    min_distance_ms=6.0,
    baseline_s=(0.0, 10.0),
    baseline_q=0.7,
    min_baseline_n=256,
)

# --------------------------------------------------------------------------
# Preprocessing
# --------------------------------------------------------------------------
LINE_FREQ = 50.0
NOTCH_FREQS = [50.0, 100.0, 150.0]
L_FREQ = 1.0
H_FREQ = 40.0
FILTER_KW = dict(
    method="fir", phase="zero", fir_design="firwin", l_trans_bandwidth="auto",
    h_trans_bandwidth="auto",
)

ICA_N_COMPONENTS = 30            # sufficient to isolate cardiac/ocular sources
ICA_METHOD = "picard"
ICA_RANDOM_STATE = 97
ICA_DECIM = 3                    # decimation used when fitting the unmixing
ICA_HIGHPASS = 1.0               # ICA is fit on a 1 Hz high-passed copy
ICA_Z_THRESH = 3.0               # z-score for automatic ECG/EOG-like detection
ICA_ECG_THRESH = 0.30            # correlation with the synthetic ECG
ICA_EOG_CORR = 0.35              # correlation with the surrogate EOG
ICA_EOG_CORR_FLOOR = 0.20        # fallback: take the strongest above this

EPOCH_TMIN = -0.3
EPOCH_TMAX = 0.8
BASELINE = (-0.2, 0.0)
REJECT = dict(mag=4e-12)          # Tesla; conservative KIT threshold
FLAT = dict(mag=1e-15)
DECIM = 1

# autoreject
AR_N_INTERPOLATE = [1, 4, 8]
AR_CONSENSUS = [0.2, 0.4, 0.6, 0.8, 1.0]
AR_THRESH_METHOD = "random_search"
AR_N_JOBS = 8
AR_FIT_DECIM = 4                 # fit at 250 Hz; data are band-limited to 40 Hz

# --------------------------------------------------------------------------
# Source analysis
# --------------------------------------------------------------------------
SRC_SPACING = "ico4"              # 2562 sources / hemisphere
BEM_ICO = 4
BEM_CONDUCTIVITY = (0.3,)         # single-layer, MEG only

# --------------------------------------------------------------------------
# Coregistration
# --------------------------------------------------------------------------
# The FastSCAN laser follows the HAIR surface, not the scalp: the digitized
# cloud reaches 148 mm above the fiducial plane, roughly 35 mm above the
# fsaverage scalp vertex. Free three-axis scaling therefore inflates the
# template vertically (a scale factor of 1.59 on z, which is not anatomically
# possible) and would push the source space outward with it. Uniform scaling is
# used instead: it cannot trade an implausible axis stretch for a lower
# residual, and heads scale close to isotropically across individuals.
COREG_SCALE_MODE = "uniform"
COREG_ICP_ITERATIONS = 40
COREG_NASION_WEIGHT = 10.0        # nasion is the most reliable landmark
COREG_OUTLIER_MM = 5.0            # head-shape points dropped beyond this
# Scalp-to-hair allowance. MNE inflates the template scalp by this amount
# before ICP, so that the digitized hair surface is matched by scalp+hair
# rather than by an inflated head. Set from the data: with no allowance, the
# digitized points sit a median of 4.65 mm outside the fitted scalp over the
# upper head and the uniform scale factor rises to 1.075, i.e. the scale is
# absorbing the hair. 5 mm is the self-consistent value.
COREG_GROW_HAIR_MM = 5.0

SNR = 3.0
LAMBDA2 = 1.0 / SNR ** 2
INVERSE_METHODS = ["dSPM", "eLORETA"]
INVERSE_KW = dict(loose=0.2, depth=0.8, fixed=False)

LCMV_KW = dict(reg=0.05, pick_ori="max-power", weight_norm="unit-noise-gain",
               rank="info")

COV_METHOD = ["shrunk", "diagonal_fixed", "empirical"]

# A priori search windows (s) for the sensor-level response peak.
# Visual: occipital evoked field; auditory: M100, allowed to run late because
# the sound-delivery latency at this site is uncharacterised; motor: the
# trigger is response-locked, so the window straddles zero.
# These are the windows in which the *first* prominent cortical response of
# each modality is conventionally measured, fixed from the prior literature
# before looking at these data. The visual and auditory windows bracket the
# M100; the auditory one is extended to 180 ms because the sound-delivery
# latency at this site is uncharacterised and can only add delay. The motor
# window straddles zero because the trigger is response-locked.
PEAK_WINDOWS = {
    "visual": (0.080, 0.140),
    "auditory": (0.080, 0.180),
    "motor": (-0.050, 0.150),
}
# The cortical peak is read at the latency of the sensor-level global field
# power maximum, within this tolerance. Anchoring to the sensor peak means the
# source estimate is interrogated when the measured response is strongest,
# rather than wherever the inverse solution happens to be largest, which in
# practice is wherever residual artefact is largest.
PEAK_TOLERANCE_S = 0.010

# ROI definitions on fsaverage (aparc / Desikan-Killiany), used for label
# time courses. Chosen a priori from the sensory/motor literature.
ROIS = {
    "visual": ["lateraloccipital", "pericalcarine", "cuneus", "lingual"],
    "auditory": ["transversetemporal", "superiortemporal"],
    "motor": ["precentral", "postcentral", "paracentral"],
}

# --------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------
N_PERMUTATIONS = 5000
CLUSTER_ALPHA = 0.05
STAT_TAIL = 0
RANDOM_SEED = 42

# --------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------
DPI = 400
FIG_FORMAT = "png"
RC = {
    "figure.dpi": 110,
    "savefig.dpi": DPI,
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "DejaVu Sans"],
    "font.size": 8,
    "axes.labelsize": 8,
    "axes.titlesize": 9,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.8,
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "lines.linewidth": 1.2,
    "savefig.bbox": "tight",
    "savefig.transparent": False,
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def apply_rc():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update(RC)
    return plt


def save_json(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def _default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.ndarray,)):
            return o.tolist()
        if isinstance(o, Path):
            return str(o)
        return str(o)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, default=_default)
    return path


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def banner(msg, char="="):
    line = char * 78
    print(f"\n{line}\n{msg}\n{line}", flush=True)
