# kit_plot_STI014_STIM_CHANNEL.py
"""
Plot the 'STI 014' stimulus channel from a .fif file.

Set the FIF_PATH variable below to point to your .fif file.
"""
from pathlib import Path

import mne

# Use the constants instance for consistent scaling
from pipeline.mne_pipelines.kit_general_pipelines.utilities import NYUAD_KIT_CONSTANTS as C
from pipeline.mne_pipelines.kit_simple_scripts.fast_browser import plot_raw_fast

# ============================================================
# SET YOUR .fif FILE PATH HERE
# ============================================================
#FIF_PATH = r"C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\kit_simple_scripts\sub-Y0312_task-kidlang_proc-CALMnoisereduction_split-1_acq-local_meg-raw-1.fif"
# ============================================================
#FIF_PATH = r"C:\Users\hz3752\Box\MEG\Data\kidlang\derivatives\kit2fiff\sub-Y0312\sub-Y0312_task-kidlang_split-1_proc-CALMnoisereduction_desc-rawkit_meg_raw.fif"
# Channel to plot

FIF_PATH=r"C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\kit_simple_scripts\sub-Y0312_task-kidlang_split-2_proc-CALMnoisereduction_desc-rawkit_meg_raw.fif"

STI_CHANNEL = "STI 014"


def main():
    fif_path = Path(FIF_PATH)
    if not fif_path.exists():
        print(f"Error: File not found: {fif_path}")
        return

    if not fif_path.suffix.lower() == ".fif":
        print(f"Warning: Expected a .fif file, got: {fif_path.suffix}")

    print(f"Loading: {fif_path}")
    raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)

    # Check if STI 014 channel exists
    if STI_CHANNEL not in raw.ch_names:
        print(f"Error: Channel '{STI_CHANNEL}' not found in the file.")
        print(f"Available channels: {raw.ch_names}")
        sys.exit(1)

    print(f"Plotting channel: {STI_CHANNEL}")

    events = mne.find_events(raw, stim_channel=STI_CHANNEL)

    # Plot using the same scale as kit_plot_stim_channels.py
    plot_raw_fast(
        raw,
        picks=[STI_CHANNEL],
        scalings={"stim": C.DEFAULT_MISC_CHANNELS_AMPLITUDE_SCALE},
        duration=C.DEFAULT_TIME_SCALE,
    )




if __name__ == "__main__":
    main()
