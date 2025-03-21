import mne
import pandas as pd
import numpy as np

# ----------------------------------------------------------------------------
# 1) CONFIGURATION
# ----------------------------------------------------------------------------
con_file = r"C:\Users\hz3752\Box\MEG\Data\masked-priming-english\sub-pilot_testing\ses-001_squid\meg-kit\pilot_testing_001.con"  # Path to your .con file
csv_file = r"C:\Users\hz3752\Box\MEG\Data\masked-priming-english\sub-pilot_testing\ses-001_squid\sourcedata\pilot_testing_001_masked_priming_english_new_implementation_2025-03-17_13h54.43.917.csv"  # Path to the CSV data shown above

# Map from numeric channel code (as in CSV 'triggerCode') to MNE channel name
# Example: 224 = MISC 001, 225 = MISC 002, etc.
channel_map = {
    224: "MISC 001",  # mask channel
    225: "MISC 002",  # prime channel #1
    226: "MISC 003",  # prime channel #2
    227: "MISC 004",  # prime channel #3
    228: "MISC 005",  # prime channel #4
    229: "MISC 006",  # prime channel #5
    230: "MISC 007",  # prime channel #6
    231: "MISC 008",  # instruction + target
}

# Identify which codes correspond to prime channels vs. mask vs. target
mask_channel_code = 224
target_channel_code = 231
prime_codes = [225, 226, 227, 228, 229, 230]

# Threshold for detecting an analog pulse in the MISC channels
TRIGGER_THRESHOLD = 0.5

# ----------------------------------------------------------------------------
# 2) LOAD AND FILTER THE CSV
# ----------------------------------------------------------------------------
df = pd.read_csv(csv_file, sep=",", engine="python")

# Filter out practice rows AND rows with empty PRIME or TARGET columns
df_filtered = df[
    (df["CONDITION"] != "PRACTICE") &
    (df["PRIME"].notna()) & (df["PRIME"] != "") &
    (df["TARGET"].notna()) & (df["TARGET"] != "")
    ]

# Count unique trials (assuming 'thisTrialN' identifies each trial)
# If your experiment uses (thisRepN, thisTrialN) as a pair, adapt accordingly.
n_real_trials = df_filtered["thisTrialN"].nunique()

print(f"Number of valid real trials (non-practice, prime/target not empty): {n_real_trials}")

# ----------------------------------------------------------------------------
# 3) BUILD EXPECTED TRIGGER COUNTS
# ----------------------------------------------------------------------------
# We want to track the number of expected triggers per channel.
# Initialize each channel's expected count to 0.
expected_triggers_dict = {ch_name: 0 for ch_name in channel_map.values()}

# Add 1 for the instruction trigger at the start (on target channel = 231)
expected_triggers_dict[channel_map[target_channel_code]] += 1

# For each *unique* real trial, we expect:
# - 1 mask trigger (channel 224 => MISC 001)
# - 1 prime trigger on exactly ONE of channels 225..230 (depends on triggerCode)
# - 1 target trigger on channel 231 => MISC 008
#
# NOTE: Because the CSV may contain multiple rows per trial, we need to be careful.
# We'll group by the columns that define a unique trial, and then pick e.g. the
# prime channel from the row(s). If there's a single row per trial in df_filtered,
# that simplifies. Otherwise, we handle grouping carefully.

# If each trial is truly a single row in df_filtered, this is straightforward:
for _, row in df_filtered.iterrows():
    # Mask
    expected_triggers_dict[channel_map[mask_channel_code]] += 1

    # Prime (only one) from 'triggerCode' if it's in prime_codes
    code = row["triggerCode"]
    if code in prime_codes:
        ch_name = channel_map[code]
        expected_triggers_dict[ch_name] += 1
    else:
        # optional: print warning or handle differently
        pass

    # Target
    expected_triggers_dict[channel_map[target_channel_code]] += 1

# Summarize total expected
expected_total = sum(expected_triggers_dict.values())

print("\nEXPECTED TRIGGERS (PER CHANNEL):")
for ch_name, exp_count in expected_triggers_dict.items():
    print(f"  {ch_name} => {exp_count}")
print(f"TOTAL EXPECTED ACROSS ALL CHANNELS = {expected_total}\n")

# ----------------------------------------------------------------------------
# 4) READ .con FILE WITH MNE
# ----------------------------------------------------------------------------
raw = mne.io.read_raw_kit(con_file, preload=True)
sfreq = raw.info["sfreq"]  # sampling frequency


# ----------------------------------------------------------------------------
# 5) TRIGGER DETECTION FUNCTION
# ----------------------------------------------------------------------------
def find_trigger_rising_edges(signal, threshold=TRIGGER_THRESHOLD):
    """
    Given a 1D signal (numpy array), return sample indices where the signal
    transitions from below threshold to above threshold (0->1).
    """
    above = signal > threshold
    rising_edges = np.where(np.diff(above.astype(int)) == 1)[0]
    return rising_edges


# ----------------------------------------------------------------------------
# 6) COUNT ACTUAL TRIGGERS PER CHANNEL
# ----------------------------------------------------------------------------
actual_triggers_dict = {}
actual_total = 0

for code, ch_name in channel_map.items():
    if ch_name not in raw.ch_names:
        print(f"WARNING: {ch_name} not found in raw data. Setting actual=0.")
        actual_triggers_dict[ch_name] = 0
        continue

    # Extract data for this channel
    ch_idx = raw.ch_names.index(ch_name)
    signal = raw.get_data(picks=[ch_idx])[0]  # shape: (n_samples,)

    # Detect triggers
    rising_samples = find_trigger_rising_edges(signal, threshold=TRIGGER_THRESHOLD)
    trigger_times = rising_samples / sfreq  # convert sample index to seconds

    actual_count = len(trigger_times)
    actual_triggers_dict[ch_name] = actual_count
    actual_total += actual_count

    # Print debug info
    print(f"\nChannel: {ch_name} (CSV code={code})")
    print(f"  Found {actual_count} triggers at times (s): {np.round(trigger_times, 4)}")
    if actual_count > 1:
        inter_trigger_durations = np.diff(trigger_times)
        print(f"  Durations between triggers (s): {np.round(inter_trigger_durations, 4)}")

# ----------------------------------------------------------------------------
# 7) COMPARE ACTUAL VS. EXPECTED
# ----------------------------------------------------------------------------
print("\nACTUAL TRIGGERS (PER CHANNEL):")
for ch_name, cnt in actual_triggers_dict.items():
    print(f"  {ch_name} => {cnt}")
print(f"TOTAL ACTUAL ACROSS ALL CHANNELS = {actual_total}\n")

print("--------------------------------------------------------------")
print("Comparing expected vs. actual triggers:\n")

for ch_name in sorted(expected_triggers_dict.keys()):
    exp_cnt = expected_triggers_dict[ch_name]
    act_cnt = actual_triggers_dict.get(ch_name, 0)
    status = "OK" if exp_cnt == act_cnt else "MISMATCH"
    print(f"Channel {ch_name:8s} | expected={exp_cnt:3d}, actual={act_cnt:3d} => {status}")

print("\nOVERALL TOTAL:")
print(f"  Expected total triggers = {expected_total}")
print(f"  Actual total triggers   = {actual_total}")
if expected_total == actual_total:
    print("  ==> Overall trigger count matches expected.")
else:
    print("  ==> WARNING: Overall trigger count does NOT match!")
print("--------------------------------------------------------------")
