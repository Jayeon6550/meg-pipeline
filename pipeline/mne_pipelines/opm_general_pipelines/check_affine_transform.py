import mne
import pandas as pd
import numpy as np

# Load Data
fif_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
tsv_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_channels.tsv'

raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
df = pd.read_csv(tsv_path, sep='\t')

# Extract pairs
pts_source = [] # TSV 'fields'
pts_target = [] # FIF 'loc'

for idx, row in df.iterrows():
    name = row['name']
    if name in raw.info['ch_names']:
        ch_idx = raw.info['ch_names'].index(name)
        pos = raw.info['chs'][ch_idx]['loc'][:3] * 1000 # Convert m to mm for easier comparison
        
        # Assume TSV might be mm?
        if 'bx_field' in row:
            tsv_vec = np.array([row['bx_field'], row['by_field'], row['bz_field']])
            
            pts_source.append(tsv_vec)
            pts_target.append(pos)

pts_source = np.array(pts_source)
pts_target = np.array(pts_target)

print(f"Comparing {len(pts_source)} points.")
print("Sample Source (TSV):", pts_source[0])
print("Sample Target (FIF mm):", pts_target[0])

# Try affine fit: Target = Source * R + T
# pad source with ones for affine
N = len(pts_source)
X = np.hstack([pts_source, np.ones((N, 1))])
Y = pts_target

# Least squares solution
# X * M = Y => M = pinv(X) * Y
M, res, rank, s = np.linalg.lstsq(X, Y, rcond=None)

print("\n--- Affine Transform Fit Results ---")
print("Transformation Matrix (3x4):")
print(M)

# Calculate error
Y_pred = X @ M
residuals = Y - Y_pred
mean_error = np.mean(np.linalg.norm(residuals, axis=1))

print(f"\nMean Residual Error (mm): {mean_error:.4f}")
print("If this error is close to 0 (e.g. < 1mm), they are coordinates.")

# try rigid only? (Procrustes)
# If scaling is involved, affine catches it.
