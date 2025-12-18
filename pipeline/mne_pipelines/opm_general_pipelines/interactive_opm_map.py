import mne
import pandas as pd
import numpy as np
import h5py
import plotly.graph_objects as go
import os

# --- Configuration ---
fif_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\20241015_113644_sub-Phantom_file-phantom10microAmperes1_raw.fif'
mat_path = r'C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines\fieldlinebeta2.mat'

print("--- Interactive 3D Mapping ---")

# 1. Load FIF Sensors
print("Loading FIF Sensors...")
raw = mne.io.read_raw_fif(fif_path, preload=False, verbose=False)

fif_info = {}
for ch in raw.info['chs']:
    if ch['kind'] == mne.io.constants.FIFF.FIFFV_MEG_CH:
        fif_info[ch['ch_name']] = {
            'pos': ch['loc'][:3],
            'ez': ch['loc'][9:12], # Normal
            'ex': ch['loc'][3:6],  # Tangential 1
            'ey': ch['loc'][6:9]   # Tangential 2
        }

# 2. Load TSV Mapping
print("Loading TSV...")
tsv_candidates = [
    fif_path.replace('_raw.fif', '_channels.tsv'),
    fif_path.replace('.fif', '.tsv'),
    fif_path.replace('_raw.fif', '_raw.fifs.tsv')
]
sensor_map = {}
for tsv in tsv_candidates:
    if os.path.exists(tsv):
        try:
            df = pd.read_csv(tsv, sep='\t', na_values=['n/a', 'nan'])
            for _, row in df.iterrows():
                if pd.notna(row['position']):
                    sensor_map[row['name']] = str(row['position']).strip()
            print(f"Loaded {len(sensor_map)} mappings from {os.path.basename(tsv)}")
            break
        except Exception as e:
            print(f"Error reading TSV: {e}")

# 3. Load Helmet Geometry
print("Loading Helmet Geometry...")
slot_coords = {}
try:
    with h5py.File(mat_path, 'r') as f:
        def find_ds(grp, name):
            if isinstance(grp, h5py.Dataset): return None
            if name in grp.keys(): return grp[name]
            for k in grp.keys():
                try: 
                    r = find_ds(grp[k], name)
                    if r is not None: return r
                except: pass
            return None

        lbl_ds = find_ds(f, 'label')
        pos_ds = find_ds(f, 'chanpos')
        if pos_ds is None: pos_ds = find_ds(f, 'elecpos')
        if pos_ds is None: pos_ds = find_ds(f, 'pnt')

        if lbl_ds and pos_ds:
            positions = np.array(pos_ds).T
            if np.max(np.abs(positions)) > 50: positions /= 1000.0
            
            refs = np.array(lbl_ds).flatten()
            labels = []
            for ref in refs:
                 chars = np.array(f[ref]).flatten()
                 labels.append("".join([chr(c) for c in chars]))

            for i, lbl in enumerate(labels):
                clean = lbl.replace('_bz', '').strip()
                slot_coords[lbl] = positions[i] 
                slot_coords[clean] = positions[i]
        else:
            print("Failed to find labels/pos in MAT.")
except Exception as e:
    print(f"Geometry Load Error: {e}")


# 4. Build Plotly Figure
fig = go.Figure()

# Prep Data
sens_x, sens_y, sens_z = [], [], []
sens_text = []

slot_x, slot_y, slot_z = [], [], []
slot_text = []

# Link Lines
conn_x, conn_y, conn_z = [], [], []

# Vector Components (for Cones)
# Lists of (x,y,z) and (u,v,w)
n_x, n_y, n_z, n_u, n_v, n_w = [], [], [], [], [], [] # Normal
ex_x, ex_y, ex_z, ex_u, ex_v, ex_w = [], [], [], [], [], [] # Ex
ey_x, ey_y, ey_z, ey_u, ey_v, ey_w = [], [], [], [], [], [] # Ey

vector_scale = 0.02 # 2cm vectors (Used for Cone sizing)

for s_name, info in fif_info.items():
    pos = info['pos']
    sens_x.extend([pos[0]]); sens_y.extend([pos[1]]); sens_z.extend([pos[2]])
    
    slot_name = sensor_map.get(s_name, "Unmapped")
    dist_str = ""
    
    # 1. Connection Lines
    if slot_name != "Unmapped" and slot_name in slot_coords:
        s_pos = slot_coords[slot_name]
        conn_x.extend([pos[0], s_pos[0], None])
        conn_y.extend([pos[1], s_pos[1], None])
        conn_z.extend([pos[2], s_pos[2], None])
        
        dist = np.linalg.norm(pos - s_pos) * 1000
        dist_str = f"<br>Dist: {dist:.1f} mm"

    sens_text.append(f"Sensor: {s_name}<br>Slot: {slot_name}{dist_str}")
    
    # 2. Vectors Data Prep
    # Normal (Ez) - Red
    n_x.append(pos[0]); n_y.append(pos[1]); n_z.append(pos[2])
    n_u.append(info['ez'][0]); n_v.append(info['ez'][1]); n_w.append(info['ez'][2])
    
    # Tangential 1 (Ex) - Green
    ex_x.append(pos[0]); ex_y.append(pos[1]); ex_z.append(pos[2])
    ex_u.append(info['ex'][0]); ex_v.append(info['ex'][1]); ex_w.append(info['ex'][2])
    
    # Tangential 2 (Ey) - Blue
    ey_x.append(pos[0]); ey_y.append(pos[1]); ey_z.append(pos[2])
    ey_u.append(info['ey'][0]); ey_v.append(info['ey'][1]); ey_w.append(info['ey'][2])


# Process Slots for display
seen_slots = set()
for lbl, pos in slot_coords.items():
    if '_bz' in lbl: continue
    if lbl in seen_slots: continue
    seen_slots.add(lbl)
    slot_x.append(pos[0]); slot_y.append(pos[1]); slot_z.append(pos[2])
    slot_text.append(f"Slot: {lbl}")


# --- Add Traces ---

# 1. Helmet Slots
fig.add_trace(go.Scatter3d(
    x=slot_x, y=slot_y, z=slot_z,
    mode='markers',
    marker=dict(size=4, color='rgba(0,0,255,0.2)', symbol='square'),
    text=slot_text,
    name='Helmet Slots (Blue)',
    hoverinfo='text'
))

# 2. Connection Lines (Solid Black)
fig.add_trace(go.Scatter3d(
    x=conn_x, y=conn_y, z=conn_z,
    mode='lines',
    line=dict(color='black', width=3), 
    name='Offset Link (Black)',
    hoverinfo='none'
))

# 3. Vector Cones
# Normal (Ez) - Red
fig.add_trace(go.Cone(
    x=n_x, y=n_y, z=n_z,
    u=n_u, v=n_v, w=n_w,
    sizemode="absolute",
    sizeref=0.5, # Significantly increased from 0.03
    anchor="tail",
    colorscale=[[0, 'red'], [1, 'red']],
    showscale=False,
    name='Normal Vector (Red)',
    hoverinfo='name'
))

# Tangential 1 (Ex) - Green
fig.add_trace(go.Cone(
    x=ex_x, y=ex_y, z=ex_z,
    u=ex_u, v=ex_v, w=ex_w,
    sizemode="absolute",
    sizeref=0.5, 
    anchor="tail",
    colorscale=[[0, 'green'], [1, 'green']],
    showscale=False,
    name='Tangential 1 (Green)',
    visible='legendonly', 
    hoverinfo='name'
))
# fig.data[-1].visible = True # Let user toggle, default hidden to reduce clutter? User said "red, blue and green" were tiny, implies checking. 
# Let's show all by default?
fig.data[-1].visible = True

# Tangential 2 (Ey) - Blue
fig.add_trace(go.Cone(
    x=ey_x, y=ey_y, z=ey_z,
    u=ey_u, v=ey_v, w=ey_w,
    sizemode="absolute",
    sizeref=0.5,
    anchor="tail",
    colorscale=[[0, 'blue'], [1, 'blue']],
    showscale=False,
    name='Tangential 2 (Blue)',
    hoverinfo='name'
))


# 4. Active Sensors (Black Dots with Labels)
fig.add_trace(go.Scatter3d(
    x=sens_x, y=sens_y, z=sens_z,
    mode='markers+text',
    marker=dict(size=4, color='black'),
    text=[sensor_map.get(n, n) for n in fif_info.keys()],
    textposition="top center",
    textfont=dict(size=10, color='black'),
    hovertext=sens_text,
    name='Sensors (Black)',
    hoverinfo='text'
))

# Layout
fif_name = os.path.basename(fif_path)
fig.update_layout(
    title=f"Interactive OPM Map<br>File: {fif_name}",
    scene=dict(
        xaxis_title='X (m)',
        yaxis_title='Y (m)',
        zaxis_title='Z (m)',
        aspectmode='data'
    ),
    showlegend=True,
    legend=dict(
        yanchor="top",
        y=0.99,
        xanchor="left",
        x=0.01,
        bgcolor="rgba(255, 255, 255, 0.8)"
    ),
    margin=dict(r=0, l=0, b=0, t=50),
    updatemenus=[
        dict(
            type="buttons",
            direction="left",
            buttons=list([
                dict(
                    args=[{"visible": [True, True, True, True, True, True]}],
                    label="Show All",
                    method="restyle"
                ),
                dict(
                    args=[{"visible": [True, True, False, False, False, True]}], # Keep Slots, Links, Sensors. Hide Vectors.
                    label="Hide Vectors",
                    method="restyle"
                ),
                dict(
                    args=[{"visible": [True, True, True, False, False, True]}], # Show Normal Only
                    label="Normals Only",
                    method="restyle"
                ),
                dict(
                    args=[{"visible": [True, True, False, True, True, True]}], # Show Tangentials Only
                    label="Tangentials Only",
                    method="restyle"
                )
            ]),
            pad={"r": 10, "t": 10},
            showactive=True,
            x=0.05,
            xanchor="left",
            y=1.1,
            yanchor="top"
        ),
    ]
)

out_file = "opm_interactive_map.html"
fig.write_html(out_file)
print(f"Saved interactive plot to {out_file}")
print("Added buttons to toggle vector visibility.")
