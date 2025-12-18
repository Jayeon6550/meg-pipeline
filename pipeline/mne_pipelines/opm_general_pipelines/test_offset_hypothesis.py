import mne
import pandas as pd
import numpy as np
import glob
import os

# --- Helper Functions ---
def load_data(fif_pattern, tsv_pattern, label):
    # Find files
    base_dir = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines'
    fif_files = glob.glob(os.path.join(base_dir, fif_pattern))
    tsv_files = glob.glob(os.path.join(base_dir, tsv_pattern))
    
    if not fif_files or not tsv_files:
        print(f"[{label}] Files not found.")
        return None

    print(f"[{label}] Loading {os.path.basename(fif_files[0])} and {os.path.basename(tsv_files[0])}")
    
    raw = mne.io.read_raw_fif(fif_files[0], preload=False, verbose=False)
    # Read TSV, handle n/a
    df = pd.read_csv(tsv_files[0], sep='\t', na_values=['n/a', 'nan', 'NaN'])
    
    data = {}
    for idx, row in df.iterrows():
        name = row['name']
        try:
            bx, by, bz = float(row['bx_field']), float(row['by_field']), float(row['bz_field'])
            if np.isnan(bx): continue
        except:
             continue
             
        if name in raw.info['ch_names']:
            ch_idx = raw.info['ch_names'].index(name)
            loc = raw.info['chs'][ch_idx]['loc']
            
            # Extract position and orientation matrix
            # loc = [r0_x, r0_y, r0_z, ex_x, ex_y, ex_z, ey_x, ey_y, ey_z, ez_x, ez_y, ez_z]
            pos = loc[:3]
            # Rotation matrix: [Ex, Ey, Ez] (columns)
            grad_x = loc[3:6]
            grad_y = loc[6:9]
            # For OPMs, usually standard coil defs apply. 
            # In MNE 'loc', indices: 3-5 (ex), 6-8 (ey), 9-11 (ez)
            # R = [ex, ey, ez]
            R = np.column_stack((loc[3:6], loc[6:9], loc[9:12]))
            
            data[name] = {
                'pos': pos,
                'R': R,
                'tsv_vec': np.array([bx, by, bz])
            }
    return data

# --- Main Analysis ---
data_orig = load_data("*phantom10microAmperes1_raw.fif", "*phantom10microAmperes1_channels.tsv", "ORIG")
data_shift = load_data("*LargeShift*raw.fif", "*LargeShift*.tsv", "SHIFT")

if not data_orig or not data_shift:
    exit()

common_names = list(set(data_orig.keys()) & set(data_shift.keys()))
print(f"\nAnalyzing {len(common_names)} common sensors.")

# Models to test:
# 1. Global Offset: P_slot = P_sens + Scale * V_tsv
# 2. Local Offset:  P_slot = P_sens + Scale * (R_sens @ V_tsv)

# We want to find Scale 's' such that Error is minimized:
# Error = Sum || P_slot_orig - P_slot_shift ||^2

def evaluate_model(scale, mode='local'):
    errors = []
    for name in common_names:
        d1 = data_orig[name]
        d2 = data_shift[name]
        
        vec1 = d1['tsv_vec']
        vec2 = d2['tsv_vec']
        
        if mode == 'local':
            offset1 = d1['R'] @ vec1
            offset2 = d2['R'] @ vec2
        else: # global
            offset1 = vec1
            offset2 = vec2
            
        p_slot1 = d1['pos'] + scale * offset1
        p_slot2 = d2['pos'] + scale * offset2
        
        # Calculate consistency error (distance between estimated slots)
        err = np.linalg.norm(p_slot1 - p_slot2)
        errors.append(err)
    
    return np.mean(errors), np.std(errors)

# Sweep Scale
scales_to_test = [0, 1e-3, 1e-2, 0.1, 1.0, 10.0, -1e-3, -1e-2, -0.1, -1.0]

print("\n--- Testing 'Local Frame Offset' Hypothesis ---")
# (TSV vector is relative to sensor orientation)
best_err = 1e9
best_scale = 0
for s in scales_to_test:
    mean_err, std_err = evaluate_model(s, mode='local')
    print(f"Scale {s:.1e}: Mean Error = {mean_err*1000:.2f} mm")
    if mean_err < best_err:
        best_err = mean_err
        best_scale = s

print(f"Best Local Scale: {best_scale}. Min Error: {best_err*1000:.2f} mm")

print("\n--- Testing 'Global Frame Offset' Hypothesis ---")
best_err_g = 1e9
best_scale_g = 0
for s in scales_to_test:
    mean_err, std_err = evaluate_model(s, mode='global')
    print(f"Scale {s:.1e}: Mean Error = {mean_err*1000:.2f} mm")
    if mean_err < best_err_g:
        best_err_g = mean_err
        best_scale_g = s

print(f"Best Global Scale: {best_scale_g}. Min Error: {best_err_g*1000:.2f} mm")

# Baseline: Scale=0 (Sensors moved ~21mm, so error should be ~21mm)
# If hypothesis works, error should drop to ~0mm at the correct scale.
