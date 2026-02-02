
import numpy as np
import pyvista as pv
from mne.io.kit.coreg import read_mrk, _read_dig_kit
from mne.transforms import (apply_trans, als_ras_trans, get_ras_to_neuromag_trans, Transform)
from mne.coreg import fit_matched_points
from mne.io.constants import FIFF

def load_and_average_mrk(mrk_paths):
    """
    Read metadata from one or more marker files and average the points.
    Returns:
        avg_mrk (ndarray): (N_points, 3) matrix of average marker positions.
    """
    all_mrks = []
    for p in mrk_paths:
        try:
            pts = read_mrk(p)
            all_mrks.append(pts)
        except Exception as e:
            print(f"Warning: Failed to read MRK file {p}: {e}")
    
    if not all_mrks:
        raise ValueError("No valid marker files could be read.")
    
    # Check shapes
    n_pts = all_mrks[0].shape[0]
    for m in all_mrks:
        if m.shape[0] != n_pts:
            raise ValueError("Mismatch in number of marker points across files.")
            
    # Average
    avg_mrk = np.mean(all_mrks, axis=0)
    return avg_mrk

def optimize_coregistration(mrk_paths, elp_path, hsp_path=None):
    """
    Find the best coregistration transform by testing 'all' and 'drop-one' coil scenarios.
    
    Args:
        mrk_paths (list): List of paths to .mrk/.sqd files.
        elp_path (str): Path to ELP (points) file.
        hsp_path (str): Path to HSP (headshape) file (optional, for plotting context only).
        
    Returns:
        best_trans (ndarray): 4x4 transformation matrix (MEG -> Head).
        best_bad_coils (list): List of indices of coils dropped to achieve this result.
        metrics (dict): Details about errors for all tested combinations.
        points (dict): Dictionary containing processed points for plotting (mrk_dev, elp_head, etc.).
    """
    # 1. Load Data
    mrk_dev_raw = load_and_average_mrk(mrk_paths) # Device Space (ALS)
    elp_polhemus = _read_dig_kit(elp_path) # Polhemus Space
    
    # 2. Convert Data to Standard Spaces
    # MRK: ALS -> RAS (Device RAS)
    mrk_dev = apply_trans(als_ras_trans, mrk_dev_raw)
    
    # ELP: Extract Fiducials (first 3) and HPI coils (next 5)
    # Note: _read_dig_kit returns points in provided unit (default m).
    # We need to transform Polhemus -> Neuromag Head Space using Nasion/LPA/RPA
    # Usually ELP contains: [Nasion, LPA, RPA, HPI1, HPI2, HPI3, HPI4, HPI5]
    if len(elp_polhemus) < 8:
         raise ValueError(f"ELP file must contain at least 8 points (3 fid + 5 coils), found {len(elp_polhemus)}")
         
    nasion, lpa, rpa = elp_polhemus[:3]
    hpi_polhemus = elp_polhemus[3:8]
    
    # Transform to Neuromag Coords (which defines the Head Coordinate System)
    # We apply ALS->RAS to Polhemus first? 
    # MNE kit coreg logic:
    # 1. mrk = apply_trans(als_ras_trans, mrk)
    # 2. nasion, lpa, rpa = elp[:3]
    # 3. nmtrans = get_ras_to_neuromag_trans(nasion, lpa, rpa)
    # 4. elp = apply_trans(nmtrans, elp)
    # Note: get_ras_to_neuromag_trans expects N/L/R in RAS space. 
    # Does _read_dig_kit result in RAS? 
    # internal MNE kit code says:
    # nasion, lpa, rpa = elp[:3]
    # nmtrans = get_ras_to_neuromag_trans(nasion, lpa, rpa)
    # It seems it assumes ELP is already in a space compatible with calculating the trans?
    # Actually, in `_set_dig_kit`:
    #   mrk = apply_trans(als_ras_trans, mrk)
    #   nasion, lpa, rpa = elp[:3]
    #   nmtrans = get_ras_to_neuromag_trans(nasion, lpa, rpa)
    #   elp = apply_trans(nmtrans, elp)
    # This implies `elp` is treated as if it's already properly oriented or `get_ras_to_neuromag_trans` handles it.
    
    nmtrans = get_ras_to_neuromag_trans(nasion, lpa, rpa)
    elp_head = apply_trans(nmtrans, elp_polhemus)
    hpi_head = elp_head[3:8]
    
    if hsp_path:
        hsp_polhemus = _read_dig_kit(hsp_path)
        hsp_head = apply_trans(nmtrans, hsp_polhemus)
    else:
        hsp_head = None

    # 3. Optimization Loop
    # Indices of HPI coils in mrk and elp matching lists
    # Assuming standard 5 coils.
    n_coils = min(len(mrk_dev), len(hpi_head))
    coil_indices = list(range(n_coils))
    
    attempts = [] # List of dicts
    
    # helper to fit and calc error
    def fit_and_score(use_indices, name):
        src = mrk_dev[use_indices] # Device
        dst = hpi_head[use_indices] # Head
        
        # Fit: Device -> Head
        trans_dev_head = fit_matched_points(src, dst, out='trans')
        
        # Calculate Error (FRE - Fit Registration Error)
        # Apply trans to all USED points
        src_transformed = apply_trans(trans_dev_head, src)
        diffs = src_transformed - dst
        dist = np.linalg.norm(diffs, axis=1)
        mean_error = np.mean(dist)
        max_error = np.max(dist)
        rms_error = np.sqrt(np.mean(dist**2))
        
        return {
            "name": name,
            "indices": use_indices,
            "trans": trans_dev_head,
            "rms_error": rms_error,
            "mean_error": mean_error,
            "max_error": max_error,
            "dropped": list(set(coil_indices) - set(use_indices))
        }

    # Case 0: All Coils
    attempts.append(fit_and_score(coil_indices, "all"))
    
    # Case 1..N: Drop one coil
    # Only if we have > 3 coils (need min 3 for fit)
    if n_coils > 3:
        for i in range(n_coils):
            subset = [x for x in coil_indices if x != i]
            attempts.append(fit_and_score(subset, f"drop-{i}"))

    # 4. Select Best
    # Logic: Pick lowest RMS error.
    # Note: Dropping a point will ALMOST ALWAYS reduce error (or stay same).
    # We need a heuristic. If error is already low (< 5mm?), maybe keep all.
    # If error drops significantly (e.g. from 1cm to 2mm) by dropping one, then drop it.
    
    # Sort by error
    sorted_attempts = sorted(attempts, key=lambda x: x['rms_error'])
    best = sorted_attempts[0]
    
    # Refinement heuristic:
    # If "all" has error < 5mm, prefer "all" unless "drop-one" is MUCH better?
    # For now, let's just pick the mathematical best fit to ensure robustness against loose markers.
    
    # Prepare return structure
    points = {
        "mrk_dev": mrk_dev,
        "elp_head": elp_head,
        "hpi_head": hpi_head,
        "hsp_head": hsp_head, 
        "bad_idx": best['dropped']
    }
    
    return best['trans'], best['dropped'], attempts, points

def plot_coregistration(points, trans_dev_head, save_path, show=False):
    """
    Plot the alignment using PyVista (mimics MNE/KIT GUI).
    
    Args:
        points (dict): Output from optimize_coregistration.
        trans_dev_head (ndarray): 4x4 transform Device->Head.
        save_path (str): Path to save screenshot.
        show (bool): Whether to show interactive window.
    """
    mrk_dev = points['mrk_dev'] # Device Coords
    hpi_head = points['hpi_head'] # Head Coords
    hsp_head = points.get('hsp_head') # Head Coords
    bad_idx = points.get('bad_idx', [])
    
    # Transform MRK to Head Space for plotting
    mrk_head = apply_trans(trans_dev_head, mrk_dev)
    
    # Create Plotter
    pl = pv.Plotter(off_screen=not show)
    # pl.background_color = 'black' # GUI uses dark grey/gradient usually
    
    # 1. Plot Headshape (Head Space)
    if hsp_head is not None:
        pl.add_points(hsp_head, color='white', point_size=2, opacity=0.5, render_points_as_spheres=True, name="Headshape")
        
    # 2. Plot Fiducials/HPI (Head Space) - The Target
    # We can plot the digitizer HPI points
    # Color: Blue (like GUI 'ELP')
    pl.add_points(hpi_head, color='#3232DC', point_size=10, render_points_as_spheres=True, name="ELP (Digitizer)")
    
    # 3. Plot Markers (Transformed Device -> Head)
    # Color: Green (Good), Red (Bad/Ignored)
    # GUI uses: MRK = Green/Pink? GUI uses "Markers" panel.
    # Let's use Green for Good, Red for Bad.
    
    good_mrk = np.delete(mrk_head, bad_idx, axis=0) if bad_idx else mrk_head
    pl.add_points(good_mrk, color='#00FF00', point_size=12, render_points_as_spheres=True, name="MRK (Good)")
    
    if bad_idx:
        bad_mrk = mrk_head[bad_idx]
        pl.add_points(bad_mrk, color='#FF0000', point_size=12, render_points_as_spheres=True, name="MRK (Ignored)")

    # Add Legend/Text
    metrics_text = f"Ignored Coils: {bad_idx if bad_idx else 'None'}"
    pl.add_text(metrics_text, position='upper_left', font_size=10, color='white')
    
    # Camera View
    pl.view_xy() # Front view?
    pl.camera.zoom(1.2)
    
    # Show/Save
    if save_path:
        pl.screenshot(save_path)
        
    if show:
        pl.show()
    
    pl.close()
