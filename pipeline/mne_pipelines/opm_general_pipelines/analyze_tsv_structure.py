import mne
import pandas as pd
import numpy as np
import glob
import os
import matplotlib.pyplot as plt
from sklearn.linear_model import Ridge

# Paths
base_dir = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines'

# Find files
fif_files = glob.glob(os.path.join(base_dir, "*phantom10microAmperes1_raw.fif"))
tsv_files = glob.glob(os.path.join(base_dir, "*phantom10microAmperes1_channels.tsv"))
shift_fif_files = glob.glob(os.path.join(base_dir, "*LargeShift*raw.fif"))
shift_tsv_files = glob.glob(os.path.join(base_dir, "*LargeShift*.tsv"))

if not (fif_files and tsv_files and shift_fif_files and shift_tsv_files):
    print("Could not find all required files via glob.")
    exit()

orig_fif = fif_files[0]
orig_tsv = tsv_files[0]
shift_fif = shift_fif_files[0]
shift_tsv = shift_tsv_files[0]

# Load Data
def load_data(fif_path, tsv_path):
    raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
    # Read TSV, treating 'n/a' as NaN
    df = pd.read_csv(tsv_path, sep='\t', na_values=['n/a', 'nan', 'NaN'])
    
    data = []
    for idx, row in df.iterrows():
        name = row['name']
        
        # Check if valid numeric fields
        try:
            bx = float(row['bx_field'])
            by = float(row['by_field'])
            bz = float(row['bz_field'])
            if np.isnan(bx) or np.isnan(by) or np.isnan(bz):
                continue
        except:
            continue
            
        if name in raw.info['ch_names']:
            ch_idx = raw.info['ch_names'].index(name)
            loc = raw.info['chs'][ch_idx]['loc']
            pos = loc[:3]
            
            field_vec = np.array([bx, by, bz])
            data.append({
                'name': name,
                'pos': pos,
                'dist': np.linalg.norm(pos),
                'field_vec': field_vec,
                'field_mag': np.linalg.norm(field_vec)
            })
    return pd.DataFrame(data)

df_orig = load_data(orig_fif, orig_tsv)
df_shift = load_data(shift_fif, shift_tsv)

print(f"Loaded {len(df_orig)} valid sensors from Original.")
print(f"Loaded {len(df_shift)} valid sensors from Shifted.")

if len(df_orig) < 4:
    print("Not enough points to analyze.")
    exit()

# --- Analysis 1: Coordinate Transform Check (User Hypothesis) ---
print("\n--- Testing Coordinate Transform Hypothesis ---")

X = np.vstack(df_orig['field_vec'].values)
Y = np.vstack(df_orig['pos'].values) * 1000 # Target in mm

# Check Rank
U, S, Vh = np.linalg.svd(X)
print(f"Rank of TSV data: {np.sum(S > 1e-5)}")
print(f"Singular values: {S}")

model = Ridge(alpha=0.1) 
model.fit(X, Y)
Y_pred = model.predict(X)
residuals = Y - Y_pred
mean_error_mm = np.mean(np.linalg.norm(residuals, axis=1))

print(f"Affine Fit Residual Error: {mean_error_mm:.4f} mm")
print(f"R^2 Score: {model.score(X, Y):.4f}")

# --- Analysis 2: Magnetic Field Check (1/r^3) ---
print("\n--- Testing Magnetic Field Hypothesis ---")

# Compare Mean Magnitude
mag_orig = df_orig['field_mag'].mean()
mag_shift = df_shift['field_mag'].mean()
dist_orig = df_orig['dist'].mean()
dist_shift = df_shift['dist'].mean()

print(f"Original: Mean Dist = {dist_orig*1000:.1f} mm, Mean Field = {mag_orig:.2f}")
print(f"Shifted:  Mean Dist = {dist_shift*1000:.1f} mm, Mean Field = {mag_shift:.2f}")

ratio_field = mag_shift / mag_orig
ratio_dist = dist_shift / dist_orig
expected_ratio = (1/ratio_dist)**3

print(f"Distance Ratio (Shift/Orig): {ratio_dist:.4f}")
print(f"Field Ratio (Shift/Orig): {ratio_field:.4f}")
print(f"Expected Field Ratio (1/r^3): {expected_ratio:.4f}")

# Plot
plt.figure(figsize=(10, 6))
plt.scatter(df_orig['dist'], df_orig['field_mag'], label='Original')
plt.scatter(df_shift['dist'], df_shift['field_mag'], label='Shifted')

all_dist = np.concatenate([df_orig['dist'], df_shift['dist']])
all_mag = np.concatenate([df_orig['field_mag'], df_shift['field_mag']])
sort_idx = np.argsort(all_dist)
x_sorted = all_dist[sort_idx]
y_sorted = all_mag[sort_idx]

from scipy.optimize import curve_fit
def dipole_func(r, A, C):
    return A / (r**3) + C 

try:
    popt, _ = curve_fit(dipole_func, x_sorted, y_sorted, p0=[1e-4, 0])
    plt.plot(x_sorted, dipole_func(x_sorted, *popt), 'r--', label=f'Fit: A/r^3')
    print("Curve fit calculated.")
except:
    print("Curve fit failed.")

plt.xlabel('Distance (m)')
plt.ylabel('TSV Value Magnitude')
plt.legend()
plt.title('TSV Values vs Sensor Distance')
plt.savefig('tsv_analysis_plot.png')
print("Plot saved to tsv_analysis_plot.png")
