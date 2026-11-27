import mne
import pandas as pd
import numpy as np
import h5py
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import os

# --- Configuration ---
# Geometry File
mat_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

# Files to Analyze
files = [
    {
        'label': 'Original (In Depth)',
        'fif': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif',
        'tsv': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_channels.tsv'
    },
    {
        'label': 'Shifted (Outwards)',
        'fif': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_154115_sub-Phantom_file-LargeShiftOutwardsPhantomMeasurement11Hz10microAmperes_raw.fif',
        'tsv': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_154115_sub-Phantom_file-LargeShiftOutwardsPhantomMeasurement11Hz10microAmperes_raw.fifs.tsv' 
        # Note: TSV path for shifted might need verification if it differs, but we'll try the common pattern
    }
]

# --- Load Helmet Geometry ---
print("Loading Beta2 Helmet Geometry...")
helmet_slots = {}
try:
    with h5py.File(mat_path, 'r') as f:
        def find_dataset(grp, key_name):
            if isinstance(grp, h5py.Dataset): return None
            if key_name in grp.keys(): return grp[key_name]
            for k in grp.keys():
                try:
                   res = find_dataset(grp[k], key_name)
                   if res is not None: return res
                except: pass
            return None

        pos_ds = find_dataset(f, 'chanpos')
        if pos_ds is None: pos_ds = find_dataset(f, 'elecpos')
        if pos_ds is None: pos_ds = find_dataset(f, 'pnt')
             
        lbl_ds = find_dataset(f, 'label')
             
        if pos_ds is not None and lbl_ds is not None:
             positions = np.array(pos_ds).T
             refs = np.array(lbl_ds).flatten()
             labels = []
             for ref in refs:
                 chars = np.array(f[ref]).flatten()
                 labels.append("".join([chr(c) for c in chars]))
                 
             scale = 1.0
             if np.max(np.abs(positions)) > 50: scale = 0.001
             
             for i, lbl in enumerate(labels):
                 clean_lbl = lbl.replace('_bz', '').strip()
                 helmet_slots[clean_lbl] = positions[i] * scale
             
             print(f"Loaded {len(helmet_slots)} slot coordinates.")
        else:
             print("Could not find pos/labels in MAT file.")
             exit()

except Exception as e:
    print(f"Error loading MAT: {e}")
    exit()


# --- Analyze Files ---
for item in files:
    print(f"\n--- Analyzing: {item['label']} ---")
    try:
        # Load FIF
        raw = mne.io.read_raw_fif(item['fif'], preload=False, verbose=False)
        fif_info = {}
        for ch in raw.info['chs']:
            if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH:
                fif_info[ch['ch_name']] = {
                    'pos': ch['loc'][:3],
                    'ez': ch['loc'][9:12]
                }
        
        # Load TSV
        # Handle potential file naming diffs
        import glob
        if not os.path.exists(item['tsv']):
             # Try glob
             base = item['fif'].replace('_raw.fif', '')
             candidates = glob.glob(base + "*tsv")
             if candidates:
                 item['tsv'] = candidates[0]
                 print(f"Found TSV: {os.path.basename(item['tsv'])}")
             else:
                 print(f"TSV not found for {item['label']}")
                 continue

        df = pd.read_csv(item['tsv'], sep='\t', na_values=['n/a', 'nan'])
        sensor_to_slot = {}
        for _, row in df.iterrows():
            if pd.notna(row['position']):
                sensor_to_slot[row['name']] = str(row['position']).strip()

        # Calculate Offsets
        offsets = []
        for s_name, slot_name in sensor_to_slot.items():
            if s_name in fif_info and slot_name in helmet_slots:
                # Sensor Pos (FIF)
                P_sens = fif_info[s_name]['pos']
                # Slot Pos (Geometry)
                P_slot = helmet_slots[slot_name]
                # Normal Vector
                Ez = fif_info[s_name]['ez']
                
                # Projection of vector (Sens - Slot) onto Ez
                # Dist = (P_sens - P_slot) . Ez
                diff = P_sens - P_slot
                dist = np.dot(diff, Ez)
                
                offsets.append(dist)
        
        offsets = np.array(offsets)
        if len(offsets) > 0:
            mean_off = np.mean(offsets) * 1000
            std_off = np.std(offsets) * 1000
            print(f"Sensors Mapped: {len(offsets)}")
            print(f"Mean Offset (Sensor - Slot): {mean_off:.2f} mm")
            print(f"Std Dev: {std_off:.2f} mm")
            
            if mean_off > 0:
                print("Interpretation: Sensors are OUTSIDE the slot coordinate.")
            else:
                print("Interpretation: Sensors are INSIDE (deeper than) the slot coordinate.")
        else:
            print("No sensors mapped.")

    except Exception as e:
        print(f"Error analyzing {item['label']}: {e}")
