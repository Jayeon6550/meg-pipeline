import mne
import scipy.io
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import h5py

# Paths
fif_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
alpha_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinealpha1.mat'
beta_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

print("Loading FIF...")
raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)
meg_chs = [ch for ch in raw.info['chs'] if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH]
fif_pos = np.array([ch['loc'][:3] for ch in meg_chs])
print(f"User Data: {len(fif_pos)} sensors.")

def find_pos_in_hdf5_group(grp):
    # Recursively look for 'chanpos' or 'elecpos'
    if isinstance(grp, h5py.Dataset):
        return None
        
    keys = list(grp.keys())
    # Check current level
    if 'chanpos' in keys: return np.array(grp['chanpos']).T
    if 'elecpos' in keys: return np.array(grp['elecpos']).T
    if 'pnt' in keys: return np.array(grp['pnt']).T
    
    # Check deeper
    for k in keys:
        try:
            item = grp[k]
            if isinstance(item, h5py.Group):
                res = find_pos_in_hdf5_group(item)
                if res is not None: return res
        except:
            pass
    return None

def load_hdf5_pos(mat_path):
    print(f"Attempting HDF5 load for {mat_path}...")
    try:
        with h5py.File(mat_path, 'r') as f:
            print(f"HDF5 Keys: {list(f.keys())}")
            pos = find_pos_in_hdf5_group(f)
            if pos is not None:
                print(f"Found pos with shape {pos.shape}")
                return pos
            else:
                print("Could not find pos in HDF5 keys (recursive search).")
                return None
    except Exception as e:
        print(f"HDF5 Load Error: {e}")
        return None

def load_fieldtrip_pos(mat_path):
    # Try scipy.io first
    try:
        mat = scipy.io.loadmat(mat_path)
        keys = [k for k in mat.keys() if not k.startswith('__')]
        print(f"Scipy Keys: {keys}")
        
        # Helper to find in numpy struct
        def find_in_struct(obj):
            if obj.dtype.names:
                names = obj.dtype.names
                if 'chanpos' in names: return obj['chanpos'][0,0]
                if 'elecpos' in names: return obj['elecpos'][0,0]
                if 'pnt' in names: return obj['pnt'][0,0]
                # Check children
                for n in names:
                    if n in ['elec', 'grad', 'sens', 'fieldlinealpha1', 'fieldlinebeta2']:
                         res = find_in_struct(obj[n][0,0])
                         if res is not None: return res
            return None

        for key in keys:
             res = find_in_struct(mat[key])
             if res is not None: return res, 'scipy'
             
    except NotImplementedError:
        print("Scipy: Not implemented (likely v7.3). Switching to HDF5.")
        return load_hdf5_pos(mat_path), 'hdf5'
    except Exception as e:
        print(f"Scipy Load Error: {e}")
        # Try HDF5 anyway
        return load_hdf5_pos(mat_path), 'hdf5'
    
    return None, None

print("\n--- Loading Alpha ---")
alpha_pos, alpha_mode = load_fieldtrip_pos(alpha_path)

print("\n--- Loading Beta ---")
beta_pos, beta_mode = load_fieldtrip_pos(beta_path)

# Plot
fig = plt.figure(figsize=(14, 7))

# Subplot 1: User vs Alpha
ax1 = fig.add_subplot(121, projection='3d')
ax1.scatter(fif_pos[:,0], fif_pos[:,1], fif_pos[:,2], c='k', marker='o', label='User (FIF)')
if alpha_pos is not None:
    scale = 1.0
    if np.max(np.abs(alpha_pos)) > 50: scale = 1/1000.0 # mm to m
    if np.max(np.abs(alpha_pos)) > 5000: scale = 1/10000.0 # cm to m? unlikely.
    
    # Centering check?
    # Usually coordinate systems align if standard.
    ax1.scatter(alpha_pos[:,0]*scale, alpha_pos[:,1]*scale, alpha_pos[:,2]*scale, c='r', marker='^', alpha=0.5, label='Alpha')
    print(f"Alpha count: {len(alpha_pos)}")

ax1.set_title("User vs Alpha")
ax1.legend()

# Subplot 2: User vs Beta
ax2 = fig.add_subplot(122, projection='3d')
ax2.scatter(fif_pos[:,0], fif_pos[:,1], fif_pos[:,2], c='k', marker='o', label='User (FIF)')
if beta_pos is not None:
    scale = 1.0
    if np.max(np.abs(beta_pos)) > 50: scale = 1/1000.0
    ax2.scatter(beta_pos[:,0]*scale, beta_pos[:,1]*scale, beta_pos[:,2]*scale, c='b', marker='s', alpha=0.5, label='Beta')
    print(f"Beta count: {len(beta_pos)}")

ax2.set_title("User vs Beta")
ax2.legend()

plt.savefig('helmet_comparison_v3.png')
print("Plot saved to helmet_comparison_v3.png")
