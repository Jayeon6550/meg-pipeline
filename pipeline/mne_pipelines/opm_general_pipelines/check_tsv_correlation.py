import mne
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# Load FIF
fif_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
raw = mne.io.read_raw_fif(fif_path, preload=False)

# Load TSV
tsv_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_channels.tsv'
df = pd.read_csv(tsv_path, sep='\t')

print("Loaded TSV with columns:", df.columns.tolist())

# Extract TSV "field" values
tsv_coords = df[['bx_field', 'by_field', 'bz_field']].values
tsv_names = df['name'].values

# Extract FIF sensor positions
fif_positions = []
fif_names = []
for ch in raw.info['chs']:
    if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH:
        fif_positions.append(ch['loc'][:3])
        fif_names.append(ch['ch_name'])

fif_positions = np.array(fif_positions)

print(f"TSV rows: {len(tsv_coords)}")
print(f"FIF MEG channels: {len(fif_positions)}")

# Match by name
common_names = np.intersect1d(tsv_names, fif_names)
print(f"Common channels: {len(common_names)}")

pts_tsv = []
pts_fif = []

for name in common_names:
    row = df[df['name'] == name]
    tsv_val = row[['bx_field', 'by_field', 'bz_field']].values[0]
    
    ch_idx = raw.info['ch_names'].index(name)
    fif_val = raw.info['chs'][ch_idx]['loc'][:3]
    
    pts_tsv.append(tsv_val)
    pts_fif.append(fif_val)

pts_tsv = np.array(pts_tsv)
pts_fif = np.array(pts_fif)

if len(pts_tsv) > 0:
    # Check correlation
    print("\nCorrelation check (TSV 'field' vs FIF 'loc'):")
    from scipy.spatial.distance import cdist
    
    # Simple correlation of norms
    norm_tsv = np.linalg.norm(pts_tsv, axis=1)
    norm_fif = np.linalg.norm(pts_fif, axis=1)
    corr = np.corrcoef(norm_tsv, norm_fif)[0, 1]
    print(f"Correlation of norms: {corr:.4f}")
    
    # Plot
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    ax[0].scatter(norm_tsv, norm_fif)
    ax[0].set_xlabel('TSV Vector Norm')
    ax[0].set_ylabel('FIF Position Norm')
    ax[0].set_title(f'Norm Correlation: {corr:.2f}')
    
    # 3D scatter comparison
    ax2 = fig.add_subplot(122, projection='3d')
    ax2.scatter(pts_fif[:,0], pts_fif[:,1], pts_fif[:,2], c='b', label='FIF Pos (m)')
    
    # Try scaling TSV?
    # If TSV is in cm, divide by 100
    pts_tsv_meters = pts_tsv / 100.0
    ax2.scatter(pts_tsv_meters[:,0], pts_tsv_meters[:,1], pts_tsv_meters[:,2], c='r', marker='^', label='TSV Field/100')
    
    ax2.legend()
    plt.savefig('correlation_check.png')
    print("Plot saved to correlation_check.png")
    
else:
    print("No common channels found to compare.")
