import os
import mne

from mne.preprocessing import ICA, corrmap, create_ecg_epochs, create_eog_epochs


MEG_DATA_PATH = os.environ['MEG_DATA']
SUB="sub-marker"
PROJECT = "marker-measurement"
CON_FILE = "sub-marker_meg.con"
CON_PATH = os.path.join(MEG_DATA_PATH, PROJECT, SUB, CON_FILE)


RAW_DATA = mne.io.read_raw_kit(CON_PATH, preload = True)
# RAW_DATA = mne.io.read_raw_fif(fif_path,preload = True)


RAW_DATA.plot()

RAW_DATA.pick(picks=["meg"])



print("Channel types", types)

RAW_DATA.load_data()



filt_raw = RAW_DATA.copy().notch_filter(freqs=[50, 150, 200])

filt_raw.filter(l_freq=1.0, h_freq=40)



ica = ICA(n_components=12, max_iter="auto", random_state=97)
ica.fit(filt_raw)


RAW_DATA.load_data()
ica.plot_sources(RAW_DATA, show_scrollbars=False)
ica.plot_components()

a = 1