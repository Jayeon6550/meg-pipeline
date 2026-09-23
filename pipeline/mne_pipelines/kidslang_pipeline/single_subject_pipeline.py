
import os
import subprocess
import glob
import warnings

import mne
from mne.io import kit
from mne.commands.mne_kit2fiff import *

DATASETS_PATH = os.getenv('MEG_DATA')
PROJ_NAME = 'kidlang'

ROOT_DIR_MEG = os.path.join(DATASETS_PATH, PROJ_NAME, 'meg')
ROOT_DIR_MRI = os.path.join(DATASETS_PATH, PROJ_NAME, 'mri')

# Import the datafiles .con, .mrk, headshape, fiducials

subj_id = 'Y0312'



