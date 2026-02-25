import mne
import numpy as np
import matplotlib.pyplot as plt

# File paths
original_fif = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
shifted_fif = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_154115_sub-Phantom_file-LargeShiftOutwardsPhantomMeasurement11Hz10microAmperes_raw.fif'

# Load files
print("Loading original file...")
raw_orig = mne.io.read_raw_fif(original_fif, preload=False)
print("Loading shifted file...")
raw_shift = mne.io.read_raw_fif(shifted_fif, preload=False)

# Get MEG channels
orig_chs = {ch['ch_name']: ch for ch in raw_orig.info['chs'] if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH}
shift_chs = {ch['ch_name']: ch for ch in raw_shift.info['chs'] if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH}

common_names = list(set(orig_chs.keys()) & set(shift_chs.keys()))
print(f"Found {len(common_names)} common channels.")

if not common_names:
    print("No common channels found!")
    exit()

displacements = []
alignments = []
magnitudes = []

print("\nCalculating shifts (Shifted - Original)...")

for name in common_names:
    ch_orig = orig_chs[name]
    ch_shift = shift_chs[name]
    
    # loc: [r0_x, r0_y, r0_z, ex..., ey..., ez...]
    pos_orig = ch_orig['loc'][:3]
    pos_shift = ch_shift['loc'][:3]
    
    # Normal vector (Ez) of original sensor
    # Ez is the last 3 elements of the 12-element loc array
    ez_orig = ch_orig['loc'][9:12] 
    
    # Displacement
    disp = pos_shift - pos_orig
    disp_mag = np.linalg.norm(disp)
    
    if disp_mag > 1e-6: # Avoid division by zero if no movement
        # Cosine similarity: (a . b) / (|a| |b|)
        # ez should be unit length already, but let's normalize to be safe
        ez_norm = ez_orig / np.linalg.norm(ez_orig)
        disp_dir = disp / disp_mag
        
        alignment = np.dot(disp_dir, ez_norm)
    else:
        alignment = np.nan # No movement
        
    displacements.append(disp)
    magnitudes.append(disp_mag)
    alignments.append(alignment)

# Convert to arrays
magnitudes = np.array(magnitudes)
alignments = np.array(alignments)
valid_alignments = alignments[~np.isnan(alignments)]

print(f"\n--- Results for {len(magnitudes)} sensors ---")
print(f"Mean Displacement Magnitude: {np.mean(magnitudes)*1000:.2f} mm")
print(f"Std Dev Magnitude: {np.std(magnitudes)*1000:.2f} mm")
print(f"Min Magnitude: {np.min(magnitudes)*1000:.2f} mm")
print(f"Max Magnitude: {np.max(magnitudes)*1000:.2f} mm")

if len(valid_alignments) > 0:
    print(f"\nMean Alignment with Ez (Cosine Sim): {np.mean(valid_alignments):.4f}")
    print(f" (1.0 = Moved strictly along Normal Outward)")
    print(f" (-1.0 = Moved strictly along Normal Inward)")
    print(f" (0.0 = Moved purely Tangentially)")
    
    # Check if consistent
    print(f"\nAlignment Distribution:")
    print(f" > 0.9 (Parallel): {np.sum(valid_alignments > 0.9)}")
    print(f" < -0.9 (Anti-Parallel): {np.sum(valid_alignments < -0.9)}")
    print(f" Other: {np.sum((valid_alignments <= 0.9) & (valid_alignments >= -0.9))}")
else:
    print("\nNo sensors moved significantly.")

# Plot
plt.figure(figsize=(10, 5))
plt.hist(valid_alignments, bins=20, color='skyblue', edgecolor='black')
plt.title('Distribution of Displacement Alignment with Ez Vector')
plt.xlabel('Cosine Similarity (1 = Along Normal)')
plt.ylabel('Count')
plt.grid(True)
plt.savefig('shift_alignment_hist.png')
print("\nHistogram saved to shift_alignment_hist.png")
