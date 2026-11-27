import h5py
import numpy as np

mat_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

print(f"Inspecting {mat_path}...")

def inspect_group(grp, indent=0):
    try:
        keys = list(grp.keys())
        prefix = "  " * indent
        print(f"{prefix}Group keys: {keys}")
        
        for k in keys:
            item = grp[k]
            if isinstance(item, h5py.Dataset):
                print(f"{prefix}  Dataset '{k}': shape {item.shape}, dtype {item.dtype}")
                # Peek at content if small
                if item.size < 10:
                    try:
                        print(f"{prefix}    Value: {item[:]}")
                    except:
                        pass
            elif isinstance(item, h5py.Group):
                print(f"{prefix}  Group '{k}':")
                inspect_group(item, indent + 1)
    except Exception as e:
        print(f"Error inspecting group: {e}")

try:
    with h5py.File(mat_path, 'r') as f:
        inspect_group(f)
except Exception as e:
    print(f"Failed to open file: {e}")
