import mne
import pandas as pd
import numpy as np
import h5py
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import os
import glob

# --- Configuration ---
mat_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

datasets = [
    {
        'title': 'Original (In Depth)',
        'fif': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif',
        'tsv_pattern': '*phantom10microAmperes1_channels.tsv'
    },
    {
        'title': 'Shifted (Outwards)',
        'fif': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_154115_sub-Phantom_file-LargeShiftOutwardsPhantomMeasurement11Hz10microAmperes_raw.fif',
        'tsv_pattern': '*LargeShift*channels.tsv' 
    }
]

# --- Load Helmet Geometry ---
print("Loading Geometry...")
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
                 helmet_slots[clean_lbl] = positions[i] # In meters
        else:
             print("Geometry load failed.")
             exit()
except Exception as e:
    print(f"Geometry Error: {e}")
    exit()

# --- Plotting ---
fig = plt.figure(figsize=(16, 8))

for idx, ds in enumerate(datasets):
    print(f"\nProcessing {ds['title']}...")
    ax = fig.add_subplot(1, 2, idx+1, projection='3d')
    
    # Load FIF
    raw = mne.io.read_raw_fif(ds['fif'], preload=False, verbose=False)
    
    # Find TSV
    base_dir = os.path.dirname(ds['fif'])
    tsv_candidates = glob.glob(os.path.join(base_dir, ds['tsv_pattern']))
    # Include the .fifs.tsv case if pattern misses
    if not tsv_candidates:
         tsv_candidates = glob.glob(os.path.join(base_dir, "*LargeShift*.tsv"))

    if not tsv_candidates:
        print(f"TSV not found for {ds['title']}")
        continue
        
    tsv_path = tsv_candidates[0]
    print(f"Using TSV: {os.path.basename(tsv_path)}")
    
    df = pd.read_csv(tsv_path, sep='\t', na_values=['n/a', 'nan'])
    
    slot_positions = []
    sensor_positions = []
    
    offsets = []
    
    for _, row in df.iterrows():
        s_name = row['name']
        if pd.notna(row['position']):
            slot_name = str(row['position']).strip()
            
            if s_name in raw.info['ch_names'] and slot_name in helmet_slots:
                ch_idx = raw.info['ch_names'].index(s_name)
                
                P_sens = raw.info['chs'][ch_idx]['loc'][:3]
                P_slot = helmet_slots[slot_name]
                Ez = raw.info['chs'][ch_idx]['loc'][9:12]
                
                slot_positions.append(P_slot)
                sensor_positions.append(P_sens)
                
                # Calculate offset along normal
                diff = P_sens - P_slot
                offsets.append(np.dot(diff, Ez))
    
    slot_positions = np.array(slot_positions)
    sensor_positions = np.array(sensor_positions)
    
    if len(offsets) > 0:
        mean_offset = np.mean(offsets) * 1000
        print(f"Mean Offset: {mean_offset:.2f} mm")
        
        # Plot
        # Slots (Blue Squares) - Fixed Reference
        ax.scatter(slot_positions[:,0], slot_positions[:,1], slot_positions[:,2], 
                   c='blue', marker='s', alpha=0.3, label='Helmet Slot')
        
        # Sensors (Red/Green Dots)
        color = 'red' if idx == 0 else 'green'
        ax.scatter(sensor_positions[:,0], sensor_positions[:,1], sensor_positions[:,2], 
                   c=color, marker='o', label='Sensor (FIF)')
        
        # Draw connecting lines
        for i in range(len(slot_positions)):
            ax.plot([slot_positions[i,0], sensor_positions[i,0]],
                    [slot_positions[i,1], sensor_positions[i,1]],
                    [slot_positions[i,2], sensor_positions[i,2]],
                    color='gray', lw=0.5, alpha=0.5)
            
        fif_name = os.path.basename(ds['fif'])
        ax.set_title(f"{ds['title']}\nFile: {fif_name}\nMean Depth: {mean_offset:.1f} mm", fontsize=10)
        ax.set_xlabel('m')
        ax.legend()
        
    else:
        ax.text2D(0.5, 0.5, "No Data Mapped", transform=ax.transAxes)

# Adjust layout to make room for titles
plt.subplots_adjust(top=0.85, bottom=0.1, left=0.05, right=0.95, wspace=0.2)
plt.savefig('dual_mapping_comparison.png', dpi=150)
print("Plot saved to dual_mapping_comparison.png")
