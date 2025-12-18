import mne
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import h5py

# Configuration
fif_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
mat_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

# 1. Load FIF Data
print("Loading FIF...")
raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)

positions = []
normals = []
tangentials_1 = []
tangentials_2 = []

for ch in raw.info['chs']:
    if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH: 
        loc = ch['loc']
        positions.append(loc[:3])
        tangentials_1.append(loc[3:6]) 
        tangentials_2.append(loc[6:9]) 
        normals.append(loc[9:12])      

positions = np.array(positions)
normals = np.array(normals)
tangentials_1 = np.array(tangentials_1)
tangentials_2 = np.array(tangentials_2)

import pandas as pd
import os

# ... (Previous code)

# 2.5 Load TSV for Slot Names
print("Looking for channels.tsv for slot mapping...")
tsv_candidates = [
    fif_path.replace('_raw.fif', '_channels.tsv'),
    fif_path.replace('.fif', '.tsv'),
    fif_path.replace('_raw.fif', '_raw.fifs.tsv')
]
sensor_map = {}
for tsv in tsv_candidates:
    if os.path.exists(tsv):
        print(f"Found TSV: {os.path.basename(tsv)}")
        try:
            df = pd.read_csv(tsv, sep='\t', na_values=['n/a', 'nan'])
            for _, row in df.iterrows():
                if pd.notna(row['position']):
                    sensor_map[row['name']] = str(row['position']).strip()
            break
        except Exception as e:
            print(f"Error reading TSV: {e}")

# Export Mapping
if sensor_map:
    map_file = "sensor_slot_mapping.csv"
    with open(map_file, "w") as f:
        f.write("Sensor,Slot\n")
        for s, slot in sensor_map.items():
            f.write(f"{s},{slot}\n")
    print(f"Mapping saved to {map_file}")

# 3. Load Helmet Geometry
print("Loading Helmet Geometry...")
slot_positions = None
try:
    with h5py.File(mat_path, 'r') as f:
        # Helper to find position dataset
        def find_pos(grp):
            if isinstance(grp, h5py.Dataset): return None
            keys = grp.keys()
            if 'chanpos' in keys: return grp['chanpos']
            if 'elecpos' in keys: return grp['elecpos']
            if 'pnt' in keys: return grp['pnt']
            for k in keys:
                try: 
                    res = find_pos(grp[k])
                    if res is not None: return res
                except: pass
            return None

        pos_ds = find_pos(f)
        if pos_ds is not None:
             slot_positions = np.array(pos_ds).T 
             if np.max(np.abs(slot_positions)) > 50:
                 print("Helmet positions > 50, assuming mm -> scaling to meters.")
                 slot_positions = slot_positions / 1000.0
             print(f"Loaded {len(slot_positions)} slots.")
        else:
             print("Could not find slot positions in MAT file.")

except Exception as e:
    print(f"Error loading helmet geometry: {e}")

# 4. Plotting
if len(positions) > 0:
    fig = plt.figure(figsize=(14, 12)) # Larger figure
    ax = fig.add_subplot(111, projection='3d')

    # Plot Helmet Slots
    if slot_positions is not None:
        ax.scatter(slot_positions[:, 0], slot_positions[:, 1], slot_positions[:, 2], 
                   color='blue', marker='s', alpha=0.15, label='Helmet Slot')

    # Plot Active Sensors
    ax.scatter(positions[:, 0], positions[:, 1], positions[:, 2], 
               color='k', s=20, label='Active Sensor')

    # Add Slot Labels
    raw_chs = raw.info['chs']
    for i, ch_idx in enumerate(range(len(positions))):
         # Need channel name to look up slot
         # We iterate chs again to be safe or sync indices
         # Let's assume positions matches iterating FiFFV_MEG_CH order
         pass 

    # Re-iterate to grab names for labelling
    meg_idx = 0
    for ch in raw.info['chs']:
        if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH:
            name = ch['ch_name']
            pos = ch['loc'][:3]
            
            # Label
            label_text = name
            if name in sensor_map:
                label_text = f"{sensor_map[name]}" # Show Slot Name (e.g. L202)
            
            ax.text(pos[0], pos[1], pos[2], label_text, size=8, zorder=1, color='k') 
            meg_idx += 1

    # Draw Normals
    length = 0.015
    ax.quiver(positions[:, 0], positions[:, 1], positions[:, 2], 
              normals[:, 0], normals[:, 1], normals[:, 2], 
              length=length, color='r', normalize=True, label='Normal (ez)')

    # Tangential 1 (ex) - Green
    ax.quiver(positions[:, 0], positions[:, 1], positions[:, 2], 
              tangentials_1[:, 0], tangentials_1[:, 1], tangentials_1[:, 2], 
              length=length, color='g', normalize=True, label='Tangential 1 (ex)')

    # Tangential 2 (ey) - Blue
    ax.quiver(positions[:, 0], positions[:, 1], positions[:, 2], 
              tangentials_2[:, 0], tangentials_2[:, 1], tangentials_2[:, 2], 
              length=length, color='b', normalize=True, label='Tangential 2 (ey)')

    ax.set_xlabel('X (m)')
    ax.set_ylabel('Y (m)')
    ax.set_zlabel('Z (m)')
    ax.legend()
    fif_name = fif_path.split('\\')[-1]
    plt.title(f"OPM Sensors vs Helmet\nFile: {fif_name}")

    plt.savefig('opm_vectors_with_labels.png', dpi=150)
    print("Plot saved to opm_vectors_with_labels.png")
else:
    print("No MEG channels found in the file.")
