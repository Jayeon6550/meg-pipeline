import mne
import pandas as pd
import numpy as np
import h5py
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D

# --- Configuration ---
OFFSET_M = 0.00 # Insertion Offset in meters (e.g., 0.005 for 5mm)
# Note: Changing this value will shift the calculated sensor position along the Normal vector.

# File Paths
fif_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
tsv_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_channels.tsv'
mat_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

print("--- Starting OPM Mapping ---")
print(f"Using Offset: {OFFSET_M*1000} mm")

# 1. Load FIF (for finding sensor normal vectors and checking current positions)
print("Loading FIF...")
raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
fif_info = {}
for ch in raw.info['chs']:
    if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH:
        # Loc: [rx, ry, rz, ex_x, ex_y, ex_z, ey..., ez...]
        pos = ch['loc'][:3]
        ez = ch['loc'][9:12] # Normal vector
        fif_info[ch['ch_name']] = {'pos': pos, 'ez': ez}

# 2. Load TSV (Sensor Name -> Slot Name)
print("Loading TSV...")
df = pd.read_csv(tsv_path, sep='\t', na_values=['n/a', 'nan'])
sensor_to_slot = {}
for _, row in df.iterrows():
    if pd.notna(row['position']):
        sensor_to_slot[row['name']] = str(row['position'])

# 3. Load Beta2 Geometry (Slot Name -> Coordinate)
print("Loading Beta2 Geometry...")
helmet_slots = {}
try:
    with h5py.File(mat_path, 'r') as f:
        # We need both positions and labels
        # Recursive finder for simplicity if structure is complex
        def find_dataset(grp, key_name):
            if isinstance(grp, h5py.Dataset): return None
            if key_name in grp.keys(): return grp[key_name]
            for k in grp.keys():
                try:
                   res = find_dataset(grp[k], key_name)
                   if res is not None: return res
                except: pass
            return None

        pos_ds = find_dataset(f, 'chanpos') # or elecpos/pnt
        lbl_ds = find_dataset(f, 'label')
        
        if pos_ds is None or lbl_ds is None:
             # Try alternatives
             if pos_ds is None: pos_ds = find_dataset(f, 'elecpos')
             if pos_ds is None: pos_ds = find_dataset(f, 'pnt')
             
        if pos_ds is not None and lbl_ds is not None:
             # Load data
             positions = np.array(pos_ds).T # Transpose relative to MATLAB
             
             # Load labels
             refs = np.array(lbl_ds).flatten()
             labels = []
             for ref in refs:
                 chars = np.array(f[ref]).flatten()
                 labels.append("".join([chr(c) for c in chars]))
                 
             # Store in dict
             # Handle scaling (mm -> m)
             scale = 1.0
             if np.max(np.abs(positions)) > 50: scale = 0.001
             
             for i, lbl in enumerate(labels):
                 # Clean label? 'L101_bz' -> 'L101'
                 clean_lbl = lbl.replace('_bz', '').strip()
                 helmet_slots[clean_lbl] = positions[i] * scale
                 helmet_slots[lbl] = positions[i] * scale # Keep original too
                 
             print(f"Loaded {len(helmet_slots)} slot coordinates.")
        else:
             print("Could not find pos/labels in MAT file.")
             exit()

except Exception as e:
    print(f"Error loading MAT: {e}")
    exit()

# 4. Perform Mapping
print("Mapping Sensors...")
mapped_data = []

for s_name, slot_name in sensor_to_slot.items():
    if s_name not in fif_info: continue # Skip non-MEG
    
    # Clean slot name just in case
    clean_slot = slot_name.strip()
    
    if clean_slot in helmet_slots:
        slot_pos = helmet_slots[clean_slot]
        ez = fif_info[s_name]['ez']
        
        # Calculate Sensor Pos
        calc_pos = slot_pos + (ez * OFFSET_M)
        
        mapped_data.append({
            'sensor': s_name,
            'slot': clean_slot,
            'slot_pos': slot_pos,
            'calc_pos': calc_pos,
            'fif_pos': fif_info[s_name]['pos']
        })
    else:
        print(f"Warning: Slot '{clean_slot}' (for {s_name}) not found in helmet geometry.")

print(f"Mapped {len(mapped_data)} sensors.")

# 5. Visualization
if mapped_data:
    slot_pts = np.array([d['slot_pos'] for d in mapped_data])
    calc_pts = np.array([d['calc_pos'] for d in mapped_data])
    fif_pts = np.array([d['fif_pos'] for d in mapped_data])
    
    fig = plt.figure(figsize=(10, 8))
    ax = fig.add_subplot(111, projection='3d')
    
    # Plot Slot Positions (Blue Square)
    ax.scatter(slot_pts[:,0], slot_pts[:,1], slot_pts[:,2], c='b', marker='s', alpha=0.5, label='Helmet Slot')
    
    # Plot Calculated Positions (Green Triangle)
    ax.scatter(calc_pts[:,0], calc_pts[:,1], calc_pts[:,2], c='g', marker='^', label=f'Calculated (Offset {OFFSET_M*1000}mm)')
    
    # Plot Original FIF Positions (Black Circle)
    ax.scatter(fif_pts[:,0], fif_pts[:,1], fif_pts[:,2], c='k', marker='.', label='FIF Stored Pos')
    
    # Draw logic lines
    for i in range(len(mapped_data)):
        # Line from Slot to Calc
        ax.plot([slot_pts[i,0], calc_pts[i,0]], 
                [slot_pts[i,1], calc_pts[i,1]], 
                [slot_pts[i,2], calc_pts[i,2]], 'g-', lw=0.5)
                
    ax.set_title(f"OPM Sensor Mapping (Offset {OFFSET_M*1000}mm)")
    ax.set_xlabel('X (m)')
    ax.set_ylabel('Y (m)')
    ax.set_zlabel('Z (m)')
    ax.legend()
    
    plt.savefig('sensor_mapping_result.png')
    print("Plot saved to sensor_mapping_result.png")
    
    # Calculate Deviation (Calc vs FIF)
    # This tells us if the FIF is storing Slot or Sensor position currently
    diffs = np.linalg.norm(calc_pts - fif_pts, axis=1)
    print(f"Mean Difference (Calculated vs FIF): {np.mean(diffs)*1000:.2f} mm")
    
else:
    print("No sensors mapped.")
