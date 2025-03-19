import mne
import pandas as pd
import numpy as np

# ------------------------------------------------------------------------
# 1) CONFIGURATION
# ------------------------------------------------------------------------
con_file = r"C:\Users\hz3752\Box\MEG\Data\masked-priming-english\sub-pilot_testing\ses-001_squid\meg-kit\pilot_testing_001.con"  # Path to your .con file
csv_file = r"C:\Users\hz3752\Box\MEG\Data\masked-priming-english\sub-pilot_testing\ses-001_squid\sourcedata\pilot_testing_001_masked_priming_english_new_implementation_2025-03-17_13h54.43.917.csv"  # Path to the CSV data shown above

# These are the MISC channel names in MNE that correspond to your triggers.
# For KIT data, channels 224..231 often map to MISC 001..MISC 008.
# Adjust if your channel naming differs.
trigger_channels = [
    "MISC 001",  # channel 224 in your note (mask)
    "MISC 002",  # channel 225 (prime - possible usage)
    "MISC 003",  # channel 226 (prime - possible usage)
    "MISC 004",  # channel 227 (prime - possible usage)
    "MISC 005",  # channel 228 (prime - possible usage)
    "MISC 006",  # channel 229 (prime - possible usage)
    "MISC 007",  # channel 230 (prime - possible usage)
    "MISC 008",  # channel 231 (1 extra at start + target triggers)
]

# Threshold for detecting an analog pulse. You may need to adjust
# depending on your actual signal amplitude.
TRIGGER_THRESHOLD = 0.5

# ------------------------------------------------------------------------
# 2) READ THE CSV AND DETERMINE EXPECTED NUMBER OF TRIALS/TRIGGERS
# ------------------------------------------------------------------------
df = pd.read_csv(csv_file, sep=",", engine="python")  # adjust sep if needed

# Filter out practice trials which do NOT produce MEG triggers
df_nopractice = df[df["CONDITION"] != "PRACTICE"]
n_real_trials = len(df_nopractice)

# As stated: total expected triggers = 1 initial “instruction” + 3 per real trial
expected_triggers = 1 + n_real_trials * 3

print(f"Number of real (non-practice) trials in CSV = {n_real_trials}")
print(f"Expected total triggers = {expected_triggers}")

# ------------------------------------------------------------------------
# 3) READ THE .con FILE WITH MNE
# ------------------------------------------------------------------------
raw = mne.io.read_raw_kit(con_file, preload=True)
sfreq = raw.info["sfreq"]  # sampling frequency


# ------------------------------------------------------------------------
# 4) DETECT TRIGGERS ON EACH CHANNEL
# ------------------------------------------------------------------------
def find_trigger_rising_edges(signal, threshold=TRIGGER_THRESHOLD):
    """
    Given an analog trigger signal (1D numpy array),
    return the indices (in samples) where the signal crosses above threshold.
    """
    above = signal > threshold
    # Convert boolean array to int (0 or 1) then look for 0 -> 1 transitions
    rising_edges = np.where(np.diff(above.astype(int)) == 1)[0]
    return rising_edges


total_trigger_count = 0
triggers_per_channel = {}
durations_per_channel = {}

for ch_name in trigger_channels:
    # Get channel index in the Raw object
    ch_idx = raw.ch_names.index(ch_name)

    # Extract data for this channel
    signal = raw.get_data(picks=[ch_idx])[0]  # shape: (n_samples,)

    # Find the rising edge sample indices
    rising_samples = find_trigger_rising_edges(signal, threshold=TRIGGER_THRESHOLD)

    # Convert sample indices to times (seconds)
    trigger_times = rising_samples / sfreq

    # Durations (in seconds) between consecutive triggers
    inter_trigger_durations = np.diff(trigger_times)

    # Store results
    triggers_per_channel[ch_name] = trigger_times
    durations_per_channel[ch_name] = inter_trigger_durations
    total_trigger_count += len(trigger_times)

    # Print out details for debugging
    print(f"\nChannel: {ch_name}")
    print(f"  Found {len(trigger_times)} triggers at times (s): {trigger_times}")
    if len(inter_trigger_durations):
        print(f"  Durations between triggers (s): {inter_trigger_durations}")

# ------------------------------------------------------------------------
# 5) COMPARE ACTUAL TRIGGER COUNT WITH EXPECTED
# ------------------------------------------------------------------------
print("\n--------------------------------------------------------------")
print(f"Total triggers found across all trigger channels: {total_trigger_count}")
print(f"Expected total triggers from CSV: {expected_triggers}")
if total_trigger_count == expected_triggers:
    print("Trigger count matches expected.")
else:
    print("WARNING: Trigger count does NOT match expected!")
print("--------------------------------------------------------------")
