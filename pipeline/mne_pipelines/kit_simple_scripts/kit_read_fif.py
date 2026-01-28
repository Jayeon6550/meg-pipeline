import mne

meg_path = r"C:\Users\hz3752\Box\MEG\Data\kidlang\derivatives\2-kit_con_to_fif\sub-Y0312\sub-Y0312_task-kidlang_split-1_proc-CALMnoisereduction_desc-rawkit_meg_raw.fif"
RAW_DATA = mne.io.read_raw_fif(meg_path, preload=True, verbose=True)

events = mne.find_events(RAW_DATA, shortest_event=1, min_duration=0.002)


a =1