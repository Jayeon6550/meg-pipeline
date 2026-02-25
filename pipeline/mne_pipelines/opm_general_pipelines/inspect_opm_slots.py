import mne
import numpy as np

# Load the raw .fif file
file_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
raw = mne.io.read_raw_fif(file_path, preload=False)

print("\n--- Digitization Points (raw.info['dig']) ---")
if raw.info['dig'] is not None:
    dig_points = raw.info['dig']
    print(f"Total digitization points: {len(dig_points)}")
    
    # Categorize points
    hpi_coils = [d for d in dig_points if d['kind'] == mne.io.constants.FIFF.FIFFV_POINT_HPI]
    eeg_electrodes = [d for d in dig_points if d['kind'] == mne.io.constants.FIFF.FIFFV_POINT_EEG]
    cardinal_points = [d for d in dig_points if d['kind'] == mne.io.constants.FIFF.FIFFV_POINT_CARDINAL]
    extra_points = [d for d in dig_points if d['kind'] == mne.io.constants.FIFF.FIFFV_POINT_EXTRA]

    print(f"HPI Coils: {len(hpi_coils)}")
    print(f"EEG Electrodes: {len(eeg_electrodes)}")
    print(f"Cardinal Points: {len(cardinal_points)}")
    print(f"Extra Points: {len(extra_points)}")

    # Print first few HPI/EEG points to see coordinates
    if len(hpi_coils) > 0:
        print("\nFirst 5 HPI Coils:")
        for i, pt in enumerate(hpi_coils[:5]):
            print(f"  HPI {i+1} (ident {pt['ident']}): {pt['r']}")
            
    if len(eeg_electrodes) > 0:
        print("\nFirst 5 EEG Electrodes (sometimes used for OPM slots):")
        for i, pt in enumerate(eeg_electrodes[:5]):
            print(f"  EEG {i+1} (ident {pt['ident']}): {pt['r']}")

else:
    print("No digitization information found.")

print("\n--- Sensor Positions (raw.info['chs']) ---")
meg_channels = [ch for ch in raw.info['chs'] if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH]
print(f"Total MEG Channels: {len(meg_channels)}")

if len(meg_channels) > 0:
    print("First 5 MEG Sensor Positions (loc[:3]):")
    for i, ch in enumerate(meg_channels[:5]):
        print(f"  {ch['ch_name']}: {ch['loc'][:3]}")

# Check for HPI info
print("\n--- HPI Information ---")
if 'hpi_meas' in raw.info and raw.info['hpi_meas']:
    print("HPI measurement info found.")
    print(raw.info['hpi_meas'])
else:
    print("No 'hpi_meas' found in info.")

if 'hpi_results' in raw.info and raw.info['hpi_results']:
    print("HPI results found.")
    print(raw.info['hpi_results'])
else:
    print("No 'hpi_results' found in info.")

