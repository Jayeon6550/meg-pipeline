import numpy as np
import mne
import matplotlib.pyplot as plt
from pipeline.mne_pipelines.kit_general_pipelines.utilities import *

file_path = r'C:\Users\hz3752\Box\MEG\Data\masked-priming-english\sub-pilot_testing\ses-004_squid\meg-kit\pilot_testing_004.con'



# Load the .con file
raw = mne.io.read_raw_kit(file_path, preload=True)

# Select only MISC channels (where analog triggers are recorded)
misc_picks = mne.pick_types(raw.info, misc=True)

# Plot MISC channels
raw.plot(start=0, duration=10, picks=misc_picks, scalings='auto', title='MISC (Trigger) Channels', block=True)

