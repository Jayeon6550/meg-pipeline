import mne


file_path = 'emptyroom_11.con'

raw = mne.io.read_raw_kit(file_path, preload=True, verbose=False)
raw.get_channel_types

# The .fif file has been obtained using the command line GUI "mne kit2fiff

fif_file = 'emptyroom_11-raw.fif'

raw_fif = mne.io.read_raw_fif(fif_file)


#
a=1