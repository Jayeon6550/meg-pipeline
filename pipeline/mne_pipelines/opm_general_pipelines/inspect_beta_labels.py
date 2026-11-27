import h5py
import numpy as np

beta_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

def inspect_labels(path):
    print(f"Inspecting {path}...")
    try:
        with h5py.File(path, 'r') as f:
            # Recursively find 'label'
            def find_label(grp):
                if isinstance(grp, h5py.Dataset): return None
                keys = list(grp.keys())
                if 'label' in keys:
                    return grp['label']
                
                for k in keys:
                    try:
                        res = find_label(grp[k])
                        if res is not None: return res
                    except: pass
                return None

            lbl_ref = find_label(f)
            if lbl_ref is not None:
                print("Found 'label' dataset.")
                # Labels in MATLAB v7.3 HDF5 are often cell arrays of strings, stored as references
                # We need to dereference them
                
                # Check shape
                print(f"Label shape: {lbl_ref.shape}")
                
                labels = []
                # Usually shape is (N, 1) or (1, N)
                # It's a dataset of object references
                data = np.array(lbl_ref)
                
                # Iterate and dereference
                for ref in data.flatten():
                    try:
                        # Dereference
                        str_obj = f[ref]
                        # Read character data
                        # MATLAB strings are usually uint16 or uint8
                        chars = np.array(str_obj).flatten()
                        # Convert to string
                        s = "".join([chr(c) for c in chars])
                        labels.append(s)
                    except Exception as e:
                        print(f"Error dereferencing label: {e}")
                        
                print(f"First 10 labels: {labels[:10]}")
                return labels
            else:
                print("No 'label' found in HDF5.")
                return None
                
    except Exception as e:
        print(f"Error: {e}")
        return None

labels = inspect_labels(beta_path)
