import mne
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# File paths
orig_params = {
    'tsv': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_channels.tsv',
    'fif': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif',
    'label': 'Original'
}

shift_params = {
    'tsv': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_154115_sub-Phantom_file-LargeShiftOutwardsPhantomMeasurement11Hz10microAmperes_raw.fifs.tsv',
    'fif': r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_154115_sub-Phantom_file-LargeShiftOutwardsPhantomMeasurement11Hz10microAmperes_raw.fif',
    'label': 'Shifted'
}

def analyze_dataset(params):
    print(f"\nProcessing {params['label']}...")
    try:
        # Load Data
        df = pd.read_csv(params['tsv'], sep='\t')
        raw = mne.io.read_raw_fif(params['fif'], preload=False, verbose=False)
        
        # Merge TSV fields with FIF positions
        results = []
        for idx, row in df.iterrows():
            name = row['name']
            if name in raw.info['ch_names']:
                ch_idx = raw.info['ch_names'].index(name)
                loc = raw.info['chs'][ch_idx]['loc']
                pos = loc[:3]
                
                # Check for field columns
                if 'bx_field' in row:
                    field_vec = np.array([row['bx_field'], row['by_field'], row['bz_field']])
                    field_mag = np.linalg.norm(field_vec)
                    
                    dist = np.linalg.norm(pos) # Distance from origin (0,0,0) assumed phantom center
                    
                    results.append({
                        'name': name,
                        'dist': dist,
                        'field_mag': field_mag
                    })
        return pd.DataFrame(results)
    except Exception as e:
        print(f"Error processing {params['label']}: {e}")
        return None

df_orig = analyze_dataset(orig_params)
df_shift = analyze_dataset(shift_params)

if df_orig is not None and df_shift is not None:
    # 1. Compare Field Magnitudes (sanity check: Shifted sensors (further away) should have LOWER field?)
    # Join on Name
    merged = pd.merge(df_orig, df_shift, on='name', suffixes=('_orig', '_shift'))
    
    # Calculate Ratio
    merged['ratio'] = merged['field_mag_shift'] / merged['field_mag_orig']
    merged['dist_ratio'] = merged['dist_shift'] / merged['dist_orig']
    
    print("\n--- Comparison (Shifted vs Original) ---")
    print(f"Mean Distance Original: {merged['dist_orig'].mean()*1000:.1f} mm")
    print(f"Mean Distance Shifted: {merged['dist_shift'].mean()*1000:.1f} mm")
    print(f"Mean Field Magnitude Original: {merged['field_mag_orig'].mean():.2f}")
    print(f"Mean Field Magnitude Shifted: {merged['field_mag_shift'].mean():.2f}")
    
    # 2. Plot Field vs Distance (1/r^3 check)
    plt.figure(figsize=(10, 6))
    
    plt.scatter(df_orig['dist'], df_orig['field_mag'], label='Original', alpha=0.7)
    plt.scatter(df_shift['dist'], df_shift['field_mag'], label='Shifted', alpha=0.7)
    
    # Fit 1/r^3
    def fit_dipole(x, a):
        return a / (x**3)
    
    from scipy.optimize import curve_fit
    
    # Combined fit
    all_dists = np.concatenate([df_orig['dist'], df_shift['dist']])
    all_fields = np.concatenate([df_orig['field_mag'], df_shift['field_mag']])
    
    try:
        popt, _ = curve_fit(fit_dipole, all_dists, all_fields)
        x_fit = np.linspace(min(all_dists), max(all_dists), 100)
        plt.plot(x_fit, fit_dipole(x_fit, *popt), 'r--', label=f'1/r^3 Fit (a={popt[0]:.2e})')
        print(f"\nCurve fit successful. Coefficient a={popt[0]:.2e}")
    except:
        print("Curve fit failed.")

    plt.xlabel('Distance from Origin (m)')
    plt.ylabel('Field Magnitude (TSV units)')
    plt.title('Magnetic Field Magnitude vs Distance')
    plt.legend()
    plt.grid(True)
    plt.savefig('field_vs_distance.png')
    print("Plot saved to field_vs_distance.png")

else:
    print("Could not compare datasets.")
