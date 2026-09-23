# Script with pre-filled paths prior to launching the headshape coregistration

from pathlib import Path

from qtpy.QtWidgets import QApplication
from mne_kit_gui import kit2fiff

import os

DATASETS_PATH = os.getenv('MEG_DATA')
PROJ_NAME = 'kidlang'

ROOT_DIR_MEG = os.path.join(DATASETS_PATH, PROJ_NAME, 'meg')
ROOT_DIR_MRI = os.path.join(DATASETS_PATH, PROJ_NAME, 'mri')


# Import the datafiles .con, .mrk, headshape, fiducials

subj_id = 'sub-Y0312'
filename = "sub-Y0312_task-kidlang_proc-CALMnoisereduction_split-1_meg.con" 

SQD_FILE = os.path.join(DATASETS_PATH, PROJ_NAME, subj_id, 'meg', filename )

# MARKER_1_FILE = DATA_FOLDER / "marker_1.mrk"   # optional
# MARKER_2_FILE = DATA_FOLDER / "marker_2.mrk"   # optional
# HSP_FILE = DATA_FOLDER / "headshape.hsp"       # optional
# FID_FILE = DATA_FOLDER / "fiducials.elp"       # optional

app = QApplication.instance()

frame = kit2fiff()
model = frame.model

def _set_path(target: object, attribute: str, path: Path | None) -> None:
    """Set a GUI model path when the corresponding file is configured."""
    if path is not None:
        setattr(target, attribute, str(path.expanduser().resolve()))

_set_path(model, "sqd_file", SQD_FILE)




if app is None:  # Defensive; kit2fiff(block=False) normally creates it.
    raise RuntimeError("The Qt application could not be initialized")
app.exec()