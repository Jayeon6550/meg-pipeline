import mne

meg_path = r"C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\kit_simple_scripts\sub-Y0312_task-kidlang_proc-CALMnoisereduction_split-1_meg-raw-local.fif"

RAW_DATA = mne.io.read_raw_fif(meg_path, preload=True, verbose=True)

mne.find_events(RAW_DATA)

a =1