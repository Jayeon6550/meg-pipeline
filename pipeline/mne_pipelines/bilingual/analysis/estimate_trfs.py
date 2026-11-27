"""This script estimates TRFs for several models and saves them
Based on code from the Alice tutorial from https://doi.org/10.7554/eLife.85012
For the MEG experiment Bidialect (Egyptian, MSA, English codeswitching)"""

from pathlib import Path
import re
import os
import glob
import eelbrain
import mne



STIMULI = glob.glob('/home/tempuser/Data_TRF_wray/Bidialect/stimuli/*.wav')
DATA_ROOT = Path("~").expanduser() / 'Data_TRF_wray' / 'Bidialect'
STIMULUS_DIR = DATA_ROOT / 'stimuli'
PREDICTOR_DIR = DATA_ROOT / 'predictors'
MEG_DIR = DATA_ROOT / 'meg'
SUBJECTS = [path.name for path in MEG_DIR.iterdir() if re.match(r'Y0\d*', path.name)]
# Define a target directory for TRF estimates and make sure the directory is created
TRF_DIR = DATA_ROOT / 'TRFs'
TRF_DIR.mkdir(exist_ok=True)



durations = {}
order_402 = ["MSA_ENG_20", "MSA_MSA_35", "MSA_MSA_11", "ECA_ECA_33", "MSA_ENG_41", "MSA_MSA_12", "ECA_ENG_18", "ECA_ECA_17", "MSA_MSA_19", "ECA_MSA_1", "MSA_MSA_15", "MSA_MSA_27", "ECA_ECA_12", "MSA_ENG_32", "MSA_ECA_35", "ECA_ENG_11", "ECA_ENG_24", "ECA_ENG_27", "ECA_ENG_30", "ECA_ECA_36", "ECA_ECA_9", "MSA_ENG_13", "MSA_ENG_25", "ECA_ECA_15", "ECA_ECA_25", "ECA_ECA_21", "MSA_MSA_3", "MSA_ENG_17", "ECA_ECA_8", "MSA_ECA_36", "ECA_MSA_36", "MSA_ECA_40", "ECA_ENG_35", "ECA_MSA_4", "ECA_MSA_34", "ECA_ECA_41", "ECA_MSA_41", "MSA_ECA_11", "MSA_ECA_14", "ECA_MSA_30", "ECA_ENG_40", "MSA_MSA_10", "MSA_ENG_5", "ECA_ENG_6", "ECA_ENG_2", "MSA_ENG_2", "MSA_ECA_10", "ECA_ENG_3", "MSA_MSA_29", "ECA_ECA_5", "MSA_ENG_26", "MSA_ENG_29", "MSA_ENG_10", "MSA_ECA_26", "MSA_ENG_1", "ECA_ECA_1", "ECA_ENG_23", "ECA_MSA_35", "MSA_ECA_33", "MSA_MSA_33", "ECA_ENG_10", "ECA_MSA_11", "MSA_MSA_38", "ECA_MSA_8", "ECA_ENG_36", "ECA_MSA_29", "MSA_ECA_23", "ECA_ENG_34", "MSA_ENG_22", "ECA_MSA_2", "ECA_ECA_27", "MSA_MSA_7", "MSA_ENG_30", "MSA_ECA_41", "MSA_ENG_14", "ECA_MSA_17", "ECA_MSA_22", "MSA_MSA_36", "MSA_ECA_20", "ECA_MSA_38", "ECA_ENG_31", "MSA_MSA_5", "ECA_ENG_16", "MSA_ECA_5", "MSA_ECA_17", "MSA_ENG_6", "ECA_ENG_37", "MSA_MSA_13", "MSA_ENG_31", "MSA_MSA_30", "ECA_MSA_28", "MSA_ECA_8", "MSA_ENG_23", "MSA_MSA_18", "MSA_ECA_30", "ECA_ENG_14", "ECA_ECA_20", "ECA_MSA_3", "ECA_ECA_37", "MSA_MSA_6", "ECA_MSA_18", "MSA_MSA_16", "MSA_MSA_28", "MSA_ENG_35", "MSA_ENG_21", "MSA_ECA_28", "MSA_MSA_41", "ECA_ENG_29", "ECA_ECA_3", "MSA_ENG_40", "ECA_ENG_32", "ECA_ECA_11", "ECA_ECA_30", "MSA_ENG_4", "ECA_ENG_20", "MSA_ECA_37", "ECA_MSA_23", "MSA_ECA_13", "ECA_ENG_38", "ECA_ECA_2", "MSA_MSA_9", "ECA_ENG_12", "MSA_ECA_38", "ECA_ECA_4", "MSA_ECA_19", "MSA_ENG_37", "MSA_ENG_28", "ECA_ECA_31", "MSA_MSA_22", "ECA_ENG_39", "ECA_ENG_13", "MSA_ECA_39", "MSA_ENG_16", "MSA_MSA_39", "ECA_ECA_19", "ECA_ECA_35", "MSA_ENG_8", "MSA_MSA_4", "ECA_MSA_16", "ECA_MSA_13", "ECA_ECA_26", "ECA_MSA_6", "ECA_ENG_4", "MSA_ECA_27", "MSA_ECA_32", "ECA_MSA_33", "ECA_ECA_16", "ECA_ECA_24", "ECA_MSA_40", "MSA_MSA_14", "MSA_ENG_33", "MSA_MSA_40", "ECA_MSA_12", "MSA_MSA_24", "ECA_ENG_28", "MSA_ECA_9", "ECA_ECA_14", "MSA_MSA_20", "MSA_MSA_2", "ECA_ECA_22", "MSA_ECA_1", "ECA_MSA_7", "ECA_ENG_17", "MSA_MSA_1", "MSA_ECA_3", "MSA_ECA_6", "ECA_ENG_33", "MSA_ECA_21", "ECA_ECA_18", "ECA_ENG_8", "MSA_ECA_34", "ECA_MSA_14", "ECA_ECA_28", "ECA_MSA_27", "MSA_ECA_29", "ECA_ENG_15", "MSA_ECA_4", "MSA_MSA_37", "MSA_ENG_39", "MSA_ECA_16", "ECA_ECA_38", "MSA_ENG_36", "MSA_MSA_34", "ECA_ECA_40", "MSA_MSA_8", "ECA_MSA_31", "MSA_MSA_25", "ECA_MSA_39", "ECA_ENG_22", "MSA_ENG_38", "ECA_ENG_26", "ECA_ECA_7", "ECA_ECA_13", "ECA_MSA_21", "ECA_ECA_6", "ECA_MSA_37", "MSA_ENG_11", "MSA_MSA_21", "ECA_ECA_29", "ECA_MSA_19", "MSA_ENG_9", "MSA_ENG_19", "MSA_ECA_22", "MSA_MSA_31", "MSA_ECA_25", "ECA_MSA_10", "ECA_ENG_41", "ECA_MSA_26", "MSA_ENG_24", "ECA_ENG_21", "ECA_ECA_23", "ECA_ENG_9", "MSA_ECA_31", "MSA_ECA_12", "MSA_MSA_23", "ECA_ECA_10", "MSA_MSA_26", "ECA_MSA_25", "ECA_ECA_32", "ECA_ENG_1", "ECA_MSA_24", "ECA_ECA_34", "ECA_ENG_19", "MSA_MSA_17", "MSA_ECA_7", "MSA_ECA_15", "ECA_MSA_32", "ECA_ENG_7", "ECA_MSA_9", "MSA_ECA_24", "MSA_MSA_32", "ECA_ENG_25", "MSA_ENG_34", "MSA_ECA_2", "MSA_ECA_18", "MSA_ENG_12", "ECA_ENG_5", "ECA_MSA_5", "ECA_MSA_20", "MSA_ENG_7", "MSA_ENG_15", "ECA_MSA_15", "MSA_ENG_27", "ECA_ECA_39", "MSA_ENG_18", "MSA_ENG_3"]
order_405 = ["ECA_ECA_21", "MSA_ENG_17", "MSA_MSA_3", "ECA_ECA_1", "ECA_ENG_6", "ECA_ECA_17", "MSA_ECA_14", "ECA_ECA_33", "ECA_ECA_36", "MSA_MSA_19", "ECA_ENG_40", "ECA_ENG_3", "ECA_ECA_8", "MSA_ECA_36", "ECA_ENG_24", "MSA_ENG_26", "ECA_MSA_41", "MSA_MSA_11", "MSA_MSA_12", "MSA_MSA_10", "ECA_ECA_41", "ECA_ECA_12", "ECA_ECA_25", "ECA_ENG_2", "ECA_ENG_11", "MSA_ECA_26", "ECA_MSA_30", "MSA_ENG_5", "ECA_ENG_18", "MSA_MSA_33", "MSA_ENG_13", "MSA_MSA_15", "MSA_ENG_29", "ECA_ECA_15", "MSA_ENG_1", "MSA_ECA_10", "ECA_ECA_5", "MSA_ENG_41", "MSA_ENG_10", "MSA_MSA_29", "MSA_MSA_27", "ECA_MSA_35", "MSA_ENG_2", "MSA_ECA_35", "MSA_MSA_35", "ECA_MSA_4", "ECA_ENG_23", "ECA_MSA_34", "MSA_ECA_40", "MSA_ENG_20", "ECA_MSA_1", "ECA_ENG_27", "ECA_ECA_9", "ECA_MSA_36", "MSA_ECA_11", "MSA_ECA_33", "MSA_ENG_32", "ECA_ENG_30", "ECA_ENG_35", "MSA_ENG_25", "ECA_ENG_10", "ECA_ECA_27", "ECA_MSA_8", "ECA_MSA_29", "MSA_ENG_14", "ECA_MSA_28", "ECA_ENG_16", "ECA_ENG_34", "ECA_ECA_3", "MSA_MSA_7", "ECA_ENG_36", "ECA_ENG_12", "ECA_ECA_2", "MSA_ENG_31", "MSA_ENG_40", "MSA_ECA_17", "MSA_MSA_6", "MSA_MSA_38", "MSA_ECA_8", "ECA_ENG_32", "MSA_ECA_41", "ECA_ENG_31", "MSA_ENG_35", "ECA_ENG_29", "ECA_ECA_11", "ECA_MSA_2", "ECA_ENG_37", "MSA_ECA_37", "MSA_MSA_18", "MSA_ECA_30", "ECA_MSA_17", "MSA_ECA_5", "MSA_ECA_38", "ECA_ECA_37", "ECA_ENG_20", "MSA_ENG_23", "MSA_MSA_28", "MSA_MSA_5", "ECA_MSA_38", "MSA_ECA_20", "MSA_MSA_9", "ECA_ENG_14", "ECA_MSA_22", "MSA_ENG_6", "MSA_ECA_23", "MSA_MSA_16", "MSA_ENG_22", "MSA_MSA_41", "MSA_ENG_21", "MSA_MSA_36", "MSA_ENG_30", "ECA_MSA_3", "ECA_ENG_38", "MSA_ECA_13", "MSA_MSA_13", "ECA_ECA_30", "MSA_ECA_28", "ECA_MSA_18", "ECA_MSA_23", "MSA_ENG_4", "ECA_MSA_11", "ECA_ECA_20", "MSA_MSA_30", "MSA_ECA_29", "ECA_ENG_4", "MSA_MSA_1", "ECA_MSA_27", "MSA_ECA_39", "MSA_MSA_24", "MSA_MSA_37", "MSA_ECA_3", "ECA_MSA_7", "ECA_ENG_39", "ECA_MSA_33", "MSA_MSA_22", "MSA_ECA_1", "ECA_ENG_13", "MSA_ENG_16", "ECA_ECA_26", "MSA_ECA_6", "ECA_ECA_4", "ECA_ECA_19", "ECA_ECA_24", "ECA_MSA_40", "ECA_ECA_22", "MSA_ECA_4", "MSA_ECA_16", "MSA_MSA_39", "ECA_ECA_18", "ECA_ECA_38", "MSA_ENG_8", "ECA_ECA_28", "ECA_ENG_17", "MSA_ENG_36", "MSA_ENG_28", "ECA_ECA_31", "MSA_ECA_32", "MSA_MSA_14", "MSA_ENG_39", "ECA_MSA_6", "ECA_MSA_14", "ECA_ECA_16", "MSA_ECA_21", "MSA_ECA_19", "ECA_ENG_15", "MSA_MSA_4", "MSA_MSA_2", "ECA_ENG_33", "MSA_ECA_27", "ECA_MSA_12", "MSA_ECA_9", "MSA_MSA_40", "ECA_ENG_28", "MSA_ENG_33", "ECA_ENG_8", "ECA_ECA_35", "ECA_ECA_40", "MSA_ENG_37", "ECA_MSA_13", "MSA_ECA_34", "ECA_MSA_16", "MSA_MSA_20", "MSA_MSA_34", "ECA_ECA_14", "MSA_ECA_25", "MSA_ENG_11", "ECA_MSA_15", "ECA_MSA_20", "ECA_MSA_9", "MSA_ECA_2", "ECA_MSA_10", "MSA_ECA_24", "ECA_ENG_26", "ECA_ECA_6", "ECA_ENG_7", "MSA_MSA_25", "MSA_ENG_38", "ECA_MSA_24", "MSA_ENG_12", "ECA_MSA_21", "ECA_MSA_19", "MSA_MSA_23", "ECA_ENG_5", "ECA_ENG_19", "MSA_ENG_15", "MSA_ECA_18", "ECA_MSA_37", "MSA_ENG_3", "MSA_MSA_31", "ECA_ENG_1", "ECA_MSA_26", "ECA_ENG_22", "ECA_ECA_32", "ECA_MSA_39", "ECA_MSA_32", "ECA_ECA_13", "MSA_ECA_12", "MSA_ENG_18", "ECA_ECA_39", "MSA_MSA_21", "MSA_ECA_22", "MSA_MSA_26", "MSA_MSA_17", "MSA_MSA_32", "ECA_MSA_5", "ECA_ECA_34", "MSA_ENG_24", "ECA_ECA_10", "ECA_ECA_23", "ECA_ENG_41", "MSA_ECA_15", "ECA_ECA_29", "MSA_ENG_7", "MSA_ENG_9", "ECA_ENG_25", "ECA_ECA_7", "ECA_MSA_25", "ECA_ENG_9", "MSA_MSA_8", "MSA_ENG_27", "MSA_ECA_31", "MSA_ENG_34", "ECA_ENG_21", "MSA_ENG_19", "ECA_MSA_31", "MSA_ECA_7"]
order_406 = ["ECA_ENG_10", "MSA_MSA_12", "ECA_ECA_15", "MSA_ENG_17", "ECA_MSA_41", "ECA_MSA_4", "ECA_ENG_6", "MSA_ENG_29", "MSA_ENG_32", "MSA_ECA_35", "ECA_MSA_36", "ECA_MSA_1", "ECA_ENG_11", "MSA_MSA_15", "ECA_ENG_24", "MSA_ECA_36", "MSA_ECA_26", "MSA_ENG_10", "MSA_ECA_11", "MSA_ENG_5", "MSA_MSA_3", "ECA_ECA_25", "MSA_ECA_10", "ECA_ECA_21", "MSA_MSA_27", "ECA_MSA_30", "MSA_ENG_25", "ECA_MSA_35", "ECA_ECA_12", "MSA_ECA_33", "MSA_MSA_29", "MSA_ENG_20", "MSA_MSA_11", "ECA_ECA_8", "ECA_ECA_41", "ECA_ENG_3", "MSA_ECA_40", "MSA_ENG_41", "ECA_ECA_36", "ECA_ENG_2", "ECA_ENG_18", "ECA_ECA_17", "ECA_ENG_40", "MSA_ENG_2", "ECA_ENG_23", "MSA_MSA_33", "MSA_ECA_14", "ECA_ENG_27", "MSA_MSA_35", "ECA_MSA_34", "MSA_ENG_1", "ECA_ECA_1", "ECA_ECA_5", "ECA_ECA_33", "MSA_ENG_26", "MSA_MSA_19", "ECA_ENG_35", "MSA_ENG_13", "ECA_ECA_9", "ECA_ENG_30", "MSA_MSA_10", "MSA_MSA_13", "MSA_ENG_40", "ECA_ENG_14", "MSA_ECA_41", "ECA_ECA_3", "ECA_MSA_28", "MSA_ENG_23", "MSA_MSA_38", "ECA_ENG_16", "MSA_ENG_31", "ECA_ECA_37", "ECA_MSA_23", "MSA_MSA_18", "MSA_MSA_16", "MSA_ENG_21", "MSA_MSA_30", "MSA_ECA_38", "ECA_ECA_2", "ECA_MSA_3", "ECA_ECA_11", "MSA_ENG_14", "ECA_MSA_29", "ECA_ENG_37", "ECA_ENG_38", "MSA_ECA_8", "ECA_MSA_22", "ECA_ECA_30", "MSA_ECA_37", "MSA_MSA_7", "ECA_ENG_32", "ECA_ECA_27", "ECA_ENG_12", "ECA_ECA_20", "ECA_ENG_36", "MSA_ECA_23", "ECA_MSA_2", "MSA_ECA_28", "MSA_MSA_28", "MSA_MSA_36", "ECA_ENG_20", "ECA_MSA_8", "ECA_MSA_38", "ECA_MSA_11", "MSA_MSA_6", "MSA_MSA_9", "ECA_MSA_18", "MSA_ECA_20", "ECA_ENG_31", "MSA_ENG_30", "ECA_MSA_17", "ECA_ENG_29", "MSA_ENG_22", "MSA_ENG_6", "MSA_ECA_5", "MSA_ECA_30", "MSA_ENG_35", "MSA_ENG_4", "MSA_MSA_41", "MSA_ECA_17", "ECA_ENG_34", "MSA_MSA_5", "MSA_ECA_13", "ECA_ENG_33", "MSA_ECA_1", "MSA_ECA_6", "MSA_ENG_37", "MSA_MSA_34", "MSA_ECA_16", "ECA_ECA_24", "ECA_MSA_7", "ECA_ECA_16", "MSA_ENG_39", "ECA_MSA_33", "ECA_ECA_26", "ECA_MSA_14", "MSA_ENG_16", "ECA_MSA_13", "ECA_ENG_17", "ECA_ENG_13", "MSA_ENG_33", "MSA_ECA_4", "ECA_MSA_27", "MSA_MSA_24", "MSA_ENG_8", "MSA_MSA_40", "MSA_ECA_3", "MSA_ECA_34", "ECA_ENG_28", "MSA_ECA_39", "MSA_MSA_37", "ECA_ECA_4", "ECA_ECA_19", "MSA_ECA_29", "ECA_ECA_31", "MSA_MSA_39", "MSA_MSA_14", "MSA_ECA_27", "MSA_MSA_1", "ECA_ECA_14", "MSA_MSA_4", "MSA_ENG_28", "ECA_ENG_39", "ECA_ENG_8", "ECA_ECA_40", "MSA_ECA_9", "MSA_MSA_2", "ECA_MSA_12", "ECA_MSA_40", "ECA_ECA_28", "ECA_ENG_4", "ECA_ECA_22", "MSA_MSA_22", "ECA_ECA_38", "ECA_ENG_15", "MSA_MSA_20", "MSA_ECA_32", "ECA_ECA_35", "MSA_ENG_36", "ECA_MSA_6", "MSA_ECA_21", "ECA_ECA_18", "MSA_ECA_19", "ECA_MSA_16", "MSA_ECA_2", "ECA_MSA_31", "MSA_ECA_18", "ECA_ENG_25", "ECA_ENG_22", "ECA_MSA_32", "MSA_MSA_25", "ECA_ECA_29", "MSA_MSA_32", "MSA_ENG_9", "MSA_ENG_12", "ECA_ENG_26", "MSA_ENG_19", "ECA_MSA_24", "ECA_ENG_7", "MSA_ENG_34", "MSA_ENG_3", "MSA_ENG_18", "ECA_MSA_26", "ECA_MSA_9", "ECA_ENG_19", "ECA_ECA_13", "ECA_MSA_10", "MSA_MSA_26", "MSA_ENG_27", "ECA_MSA_20", "MSA_ECA_7", "MSA_ECA_22", "ECA_ENG_5", "ECA_ECA_34", "MSA_MSA_17", "MSA_ENG_11", "ECA_ECA_39", "ECA_MSA_25", "MSA_MSA_8", "MSA_ENG_24", "MSA_MSA_31", "ECA_ENG_21", "ECA_MSA_5", "ECA_ECA_23", "MSA_ECA_12", "ECA_ENG_1", "MSA_ENG_15", "ECA_ECA_10", "MSA_ECA_31", "ECA_ECA_7", "ECA_ECA_32", "MSA_ENG_38", "MSA_MSA_23", "ECA_ENG_9", "ECA_MSA_37", "MSA_ENG_7", "ECA_MSA_21", "ECA_ECA_6", "ECA_ENG_41", "MSA_MSA_21", "ECA_MSA_19", "MSA_ECA_25", "ECA_MSA_39", "MSA_ECA_24", "MSA_ECA_15", "ECA_MSA_15"]
order_409 = ["ECA_ENG_2", "ECA_ECA_12", "MSA_ENG_25", "ECA_ENG_40", "ECA_ENG_24", "MSA_ENG_29", "MSA_ECA_33", "ECA_ENG_6", "ECA_MSA_1", "ECA_ECA_21", "MSA_MSA_27", "ECA_MSA_4", "ECA_ECA_5", "ECA_ECA_17", "MSA_MSA_33", "MSA_ECA_36", "MSA_ENG_26", "MSA_ECA_14", "MSA_ENG_2", "ECA_ECA_33", "MSA_MSA_35", "ECA_ENG_3", "ECA_ENG_30", "MSA_ECA_10", "ECA_ECA_15", "MSA_ENG_13", "ECA_ENG_27", "ECA_ENG_11", "ECA_ECA_41", "MSA_ENG_32", "MSA_ENG_17", "MSA_MSA_19", "ECA_MSA_36", "ECA_ENG_35", "MSA_ENG_10", "MSA_MSA_29", "ECA_ENG_18", "ECA_ECA_25", "ECA_MSA_35", "ECA_MSA_30", "ECA_ECA_9", "MSA_ENG_1", "ECA_ECA_1", "MSA_ECA_26", "MSA_ECA_40", "MSA_ENG_20", "ECA_ECA_8", "MSA_MSA_15", "ECA_MSA_34", "MSA_ECA_35", "MSA_MSA_11", "ECA_ENG_23", "ECA_ENG_10", "ECA_MSA_41", "MSA_MSA_12", "MSA_ENG_41", "MSA_MSA_3", "ECA_ECA_36", "MSA_MSA_10", "MSA_ECA_11", "MSA_ENG_5", "MSA_ECA_38", "MSA_ENG_23", "MSA_MSA_5", "ECA_MSA_23", "MSA_MSA_30", "MSA_MSA_16", "ECA_ENG_12", "ECA_MSA_29", "MSA_ECA_8", "ECA_MSA_28", "MSA_ECA_37", "MSA_MSA_36", "MSA_MSA_18", "ECA_MSA_18", "MSA_MSA_28", "ECA_MSA_17", "MSA_ECA_30", "ECA_ECA_11", "ECA_MSA_38", "ECA_ENG_32", "ECA_ECA_27", "ECA_ENG_38", "ECA_ENG_16", "MSA_MSA_9", "MSA_ENG_40", "MSA_MSA_7", "MSA_ECA_20", "MSA_ENG_6", "MSA_ENG_14", "ECA_ECA_37", "ECA_MSA_2", "ECA_ENG_29", "MSA_ECA_41", "ECA_ECA_30", "ECA_ENG_34", "MSA_ENG_31", "ECA_ECA_20", "MSA_ECA_5", "MSA_ECA_13", "ECA_ENG_14", "MSA_MSA_13", "ECA_ECA_2", "MSA_ECA_17", "ECA_ENG_20", "MSA_ENG_30", "ECA_MSA_8", "ECA_ENG_36", "ECA_MSA_22", "ECA_MSA_11", "MSA_MSA_41", "MSA_ENG_35", "MSA_ENG_4", "MSA_ENG_21", "ECA_MSA_3", "ECA_ENG_31", "ECA_ECA_3", "MSA_ECA_28", "ECA_ENG_37", "MSA_ENG_22", "MSA_MSA_38", "MSA_ECA_23", "MSA_MSA_6", "ECA_ENG_4", "ECA_MSA_14", "ECA_ECA_4", "MSA_ECA_39", "MSA_ENG_39", "MSA_ECA_32", "MSA_MSA_14", "ECA_ECA_26", "MSA_MSA_22", "MSA_ECA_9", "MSA_MSA_34", "MSA_ECA_29", "ECA_ECA_28", "MSA_ENG_37", "ECA_MSA_33", "MSA_MSA_40", "ECA_MSA_40", "MSA_ENG_16", "ECA_ECA_16", "MSA_MSA_2", "ECA_MSA_13", "MSA_MSA_1", "MSA_ECA_16", "ECA_ECA_22", "MSA_MSA_4", "MSA_ECA_34", "ECA_MSA_6", "MSA_ENG_8", "MSA_ECA_3", "MSA_ECA_6", "ECA_ENG_15", "ECA_ENG_39", "MSA_MSA_24", "ECA_ECA_24", "ECA_ECA_38", "ECA_ECA_31", "ECA_MSA_16", "MSA_ENG_33", "ECA_ECA_35", "ECA_MSA_7", "ECA_MSA_12", "MSA_ECA_4", "ECA_ECA_19", "MSA_ENG_28", "ECA_ENG_33", "ECA_ECA_40", "MSA_ECA_27", "ECA_ENG_13", "MSA_ENG_36", "ECA_ECA_18", "MSA_MSA_37", "ECA_MSA_27", "MSA_MSA_20", "ECA_ECA_14", "ECA_ENG_17", "MSA_ECA_21", "MSA_ECA_19", "ECA_ENG_28", "MSA_ECA_1", "ECA_ENG_8", "MSA_MSA_39", "MSA_MSA_23", "ECA_ECA_34", "ECA_ECA_7", "ECA_MSA_24", "MSA_MSA_17", "MSA_MSA_32", "MSA_ENG_9", "ECA_ENG_41", "ECA_MSA_10", "ECA_MSA_25", "MSA_ECA_2", "ECA_ECA_29", "ECA_ENG_21", "ECA_ENG_26", "MSA_ECA_7", "ECA_ENG_22", "MSA_ENG_3", "ECA_MSA_9", "MSA_MSA_8", "ECA_ECA_39", "ECA_ECA_6", "ECA_MSA_32", "ECA_MSA_19", "MSA_ECA_15", "MSA_MSA_25", "ECA_MSA_15", "MSA_ECA_31", "MSA_ENG_15", "MSA_MSA_21", "ECA_ECA_10", "ECA_MSA_5", "ECA_ECA_23", "MSA_MSA_26", "ECA_ENG_9", "MSA_ENG_24", "ECA_MSA_31", "ECA_ECA_32", "ECA_ENG_19", "MSA_ENG_38", "MSA_ECA_24", "MSA_ECA_25", "MSA_ECA_18", "MSA_ENG_27", "ECA_MSA_37", "ECA_ENG_1", "MSA_ENG_12", "MSA_ENG_18", "ECA_ENG_5", "MSA_ECA_22", "ECA_MSA_39", "ECA_MSA_21", "ECA_ENG_7", "ECA_MSA_20", "MSA_ENG_7", "ECA_MSA_26", "MSA_MSA_31", "MSA_ECA_12", "ECA_ECA_13", "MSA_ENG_19", "MSA_ENG_11", "MSA_ENG_34", "ECA_ENG_25"]


for i in STIMULI:
    # Load the high resolution gammatone spectrogram
    gt = eelbrain.load.unpickle(STIMULUS_DIR / f'{i}-gammatone.pickle')
    name = i.strip('.wav').strip('/home/tempuser/Data_TRF_wray/Bidialect/stimuli/')
    durations[name] = round(gt.time.tstop,3)


# Load stimuli
# ------------
# Make sure to name the stimuli so that the TRFs can later be distinguished
# Load the gammatone-spectrograms; use the time axis of these as reference
gammatone = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}-gammatone.pickle') for stimulus in STIMULI]
# Resample the spectrograms to 100 Hz (time-step = 0.01 s), which we will use for TRFs
gammatone = [x.bin(0.01, dim='time', label='start') for x in gammatone]
# Pad onset with 100 ms and offset with 1 second; make sure to give the predictor a unique name as that will make it easier to identify the TRF later
#gammatone = [eelbrain.pad(x, tstart=-0.100, tstop=round(x.time.tstop,3) + .001, name='gammatone') for x in gammatone]
gammatone = [eelbrain.pad(x, tstart=-0.100, tstop=x.time.tstop * 1.00116, name='gammatone') for x in gammatone] #* 2.01479 perfect fit for .01 bin
# Filter the predictor with the same parameters as we will filter the EEG data
#gammatone = [eelbrain.filter_data(x, 0.5, 20) for x in gammatone]
#print(gammatone)
# Load the broad-band envelope and process it in the same way
'''
envelope = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}~gammatone-1.pickle') for stimulus in STIMULI]
envelope = [x.bin(0.01, dim='time', label='start') for x in envelope]
envelope = [eelbrain.pad(x, tstart=-0.100, tstop=x.time.tstop + 1, name='envelope') for x in envelope]
envelope = [eelbrain.filter_data(x, 0.5, 20) for x in envelope]
onset_envelope = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}~gammatone-on-1.pickle') for stimulus in STIMULI]
onset_envelope = [x.bin(0.01, dim='time', label='start') for x in onset_envelope]
onset_envelope = [eelbrain.pad(x, tstart=-0.100, tstop=x.time.tstop + 1, name='onset') for x in onset_envelope]
onset_envelope = [eelbrain.filter_data(x, 0.5, 20) for x in onset_envelope]
# Load onset spectrograms and make sure the time dimension is equal to the gammatone spectrograms
gammatone_onsets = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}~gammatone-on-8.pickle') for stimulus in STIMULI]
gammatone_onsets = [x.bin(0.01, dim='time', label='start') for x in gammatone_onsets]
gammatone_onsets = [eelbrain.set_time(x, gt.time, name='gammatone_on') for x, gt in zip(gammatone_onsets, gammatone)]
gammatone_onsets = [eelbrain.filter_data(x, 0.5, 20) for x in gammatone_onsets]
# Load linear and powerlaw scaled spectrograms
gammatone_lin = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}~gammatone-lin-8.pickle') for stimulus in STIMULI]
gammatone_lin = [x.bin(0.01, dim='time', label='start') for x in gammatone_lin]
gammatone_lin = [eelbrain.set_time(x, gt.time, name='gammatone_on') for x, gt in zip(gammatone_lin, gammatone)]
gammatone_lin = [eelbrain.filter_data(x, 0.5, 20) for x in gammatone_lin]
gammatone_pow = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}~gammatone-pow-8.pickle') for stimulus in STIMULI]
gammatone_pow = [x.bin(0.01, dim='time', label='start') for x in gammatone_pow]
gammatone_pow = [eelbrain.set_time(x, gt.time, name='gammatone_on') for x, gt in zip(gammatone_pow, gammatone)]
gammatone_pow = [eelbrain.filter_data(x, 0.5, 20) for x in gammatone_pow]
'''

# Load word tables and convert tables into continuous time-series with matching time dimension
word_tables = [eelbrain.load.unpickle(PREDICTOR_DIR / f'{stimulus}~word.pickle') for stimulus in order_402]
print(word_tables)

word_onsets = [eelbrain.event_impulse_predictor(gt.time, data=data, name='word') for gt, data in zip(gammatone, word_tables)]
LangSens = [eelbrain.event_impulse_predictor(gt.time, data=data, name='LangSensitiveSwitch') for gt, data in zip(gammatone, word_tables)]
# Function and content word impulses based on the boolean variables in the word-tables
switch = [eelbrain.event_impulse_predictor(gt.time, value='switch', data=data, name='switch') for gt, data in zip(gammatone, word_tables)] 
#nswitch = [eelbrain.event_impulse_predictor(gt.time, value='nswitch', data=data, name='nswitch') for gt, data in zip(gammatone, word_tables)]
LangorDialect = [eelbrain.event_impulse_predictor(gt.time, data=data, name='LangOrDialect') for gt, data in zip(gammatone, word_tables)]
language_switch = [eelbrain.event_impulse_predictor(gt.time, value='language_switch', data=data, name='language_switch') for gt, data in zip(gammatone, word_tables)] 
dialect_switch = [eelbrain.event_impulse_predictor(gt.time, value='dialect_switch', data=data, name='dialect_switch') for gt, data in zip(gammatone, word_tables)]
'''
word_easyswitch = [eelbrain.event_impulse_predictor(gt.time, value='lexical', data=data, name='lexical') for gt, data in zip(gammatone, word_tables)] 
word_hardswitch = [eelbrain.event_impulse_predictor(gt.time, value='lexical', data=data, name='lexical') for gt, data in zip(gammatone, word_tables)] 
word_nswitchcost = [eelbrain.event_impulse_predictor(gt.time, value='nlexical', data=data, name='non_lexical') for gt, data in zip(gammatone, word_tables)]
'''
'''
# Extract the duration of the stimuli, so we can later match the EEG to the stimuli
durations = [gt.time.tmax for stimulus, gt in zip(STIMULI, gammatone)]
'''
# Models
# ------
# Pre-define models here to have easier access during estimation. In the future, additional models could be added here and the script re-run to generate additional TRFs.
models = {
    #'envelope': [envelope],
    # Compare different scales for the acoustic response
    #'gammatone': [gammatone],
    #'gammatone-lin': [gammatone_lin],
    #'gammatone-pow': [gammatone_pow],
    #'gammatone-lin+log': [gammatone_lin, gammatone],
    # The acoustic edge detection model
    #'envelope+onset': [envelope, onset_envelope],
    #'acoustic': [gammatone, gammatone_onsets],
    # Models with word-onsets and word-class
    #'words': [word_onsets],
    #'words+switch': [word_onsets, switch, nswitch],
    #'words+LangSens': [word_onsets,LangSens],
    #'words+LangorDialect': [word_onsets, LangorDialect],
    #'words+DialectSwitch':[word_onsets, language_switch, dialect_switch],
    'switch': [switch],
    #'switch+DialectSwitch':[switch,dialect_switch],
    #'switch+language_switch':[switch,language_switch],
    'words+switch+DialectSwitch':[word_onsets,switch,dialect_switch],
    'words+switch+language_switch':[word_onsets,switch,language_switch],
    #'words+LangSens': [word, word_easyswitch, word_hardswitch,word_nswitchcost],
    #'acoustic+words': [gammatone, gammatone_onsets, word_onsets],
    #'acoustic+words+switch': [gammatone, gammatone_onsets, word_onsets, word_lexical, word_nlexical],
    #'acoustic+words+switch+langsensswitch': [gammatone, gammatone_onsets, word_onsets, word_lexical, word_nlexical],
}


# Estimate TRFs
# -------------
# Loop through subjects to estimate TRFs
subjects = ['Y0402','Y0405','Y0406','Y0409']
#for subject in SUBJECTS:
for subject in subjects:
    #subject = 'Y0402'
    subject_trf_dir = TRF_DIR / subject
    subject_trf_dir.mkdir(exist_ok=True)
    # Generate all TRF paths so we can check whether any new TRFs need to be estimated
    trf_paths = {model: subject_trf_dir / f'{subject} {model}.pickle' for model in models}
    # Skip this subject if all files already exist
    ##if all(path.exists() for path in trf_paths.values()):
        ##continue
    # Load the EEG data
    raw = mne.io.read_raw(MEG_DIR / subject / f'{subject}_BiDi-NR-raw.fif', preload=True)
    #print(raw)
    ##raw = mne.io.read_raw_fif('/home/scw9/wray_workspace/AraSurp_mne/meg/Y0322/Y0322-ica-raw.fif', preload=True)
    
    # Band-pass filter the raw data between 0.5 and 20 Hz #SW between .1 and 40 for meg
    raw.filter(0.1, 40, method = 'iir')
    # Interpolate bad channels
    raw.interpolate_bads()
    event_id = dict(MSA_prime=10,ECA_prime=11)
    # Extract the events marking the stimulus presentation from the EEG file
    #rows = []
    events = eelbrain.load.fiff.events(raw)
    events2 = events.as_dataframe()
    events2 = events2.drop(events2[events2.trigger > 12].index)
    events_new = eelbrain.Dataset()
    events_new['i_start'] = eelbrain.Var(events2['i_start'])
    events_new['trigger'] = eelbrain.Var(events2['trigger'])
    print(len(events_new['trigger']))
    #meg = eelbrain.load.fiff.epochs(events_new, -.1, 2.0, connectivity='auto's)


    # Not all subjects have all trials; determine which stimuli are present
    #trial_indexes = [STIMULI.index(stimulus) for stimulus in events['event']]
    trial_indexes = list(range(246))
    # Extract the EEG data segments corresponding to the stimuli
    #trial_durations = [durations[i] for i in trial_indexes]
    #trial_durations = [2.0]  * 246
    trial_durations = []
    if subject == 'Y0402':
        order = order_402
    elif subject == 'Y0405':
        order = order_405
    elif subject=='Y0406':
        order = order_406
    elif subject == 'Y0409':
        order = order_409
    for trial in order:
        trial_durations.append(durations[trial])
    print(trial_durations)
    meg = eelbrain.load.fiff.variable_length_epochs(events, -0.100, trial_durations,decim=10) #i could just load regular-size epochs here. or i could calculate some 
    # Since trials are of unequal length, we will concatenate them for the TRF estimation.
    #eeg_concatenated = eelbrain.concatenate(eeg)
    meg_concatenated = eelbrain.concatenate(meg)
    print(meg_concatenated)
   
    for model, predictors in models.items():
        path = trf_paths[model]
        # Skip if this file already exists
        #if path.exists():
         #   continue
        print(f"Estimating: {subject} ~ {model}")
        # Select and concetenate the predictors corresponding to the EEG trials
        predictors_concatenated = []
        for predictor in predictors:
            predictors_concatenated.append(eelbrain.concatenate([predictor[i] for i in trial_indexes]))
            #predictors_concatenated.append(predictor[0])
        # Fit the mTRF
        trf = eelbrain.boosting(meg_concatenated, predictors_concatenated, 1.65, 2.50)#, error='l1', basis=0.050, partitions=5, test=1, selective_stopping=True)
        # Save the TRF for later analysis
        eelbrain.save.pickle(trf, path)
