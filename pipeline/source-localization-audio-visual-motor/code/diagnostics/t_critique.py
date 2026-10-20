"""Critical self-assessment of the localization result.

Three questions this answers with numbers rather than impressions:
  1. How far are our peaks from canonical coordinates for these generators?
  2. Which part of the head does the coregistration actually constrain, given
     that most digitized points are discarded as outliers?
  3. Is the residual displacement a coherent direction (suggesting a geometric
     error) or scattered (suggesting ordinary inverse-solution blur)?
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd, mne
import avm_config as cfg
mne.set_log_level("ERROR")

# Canonical MNI coordinates from the literature, with the spread across studies
# that makes them only approximate targets.
CANON = {
    "visual":   dict(name="V1 / calcarine (full-field)", mni=(10, -88, 2), tol=15),
    "auditory": dict(name="Heschl's gyrus / A1",         mni=(48, -18, 6),  tol=10),
    "motor":    dict(name="left M1 hand knob",           mni=(-38, -22, 56), tol=10),
}

df = pd.read_csv(cfg.RESULTS_DIR / "table_source_peaks.csv")

print("=" * 78)
print("1. DISTANCE FROM CANONICAL COORDINATES")
print("=" * 78)
print(f"{'condition':10s} {'method':8s} {'peak type':14s} {'MNI':>18s} "
      f"{'dist':>7s}  direction")
for cond, c in CANON.items():
    tgt = np.array(c["mni"], float)
    print(f"\n  target: {c['name']} at {c['mni']} mm "
          f"(inter-study spread about {c['tol']} mm)")
    for _, r in df[df.condition == cond].iterrows():
        for kind, cols in [("unconstrained", ("mni_x", "mni_y", "mni_z")),
                           ("a priori ROI", ("roi_mni_x", "roi_mni_y",
                                             "roi_mni_z"))]:
            v = np.array([r[k] for k in cols], float)
            d = v - tgt
            # mirror the target for left-hemisphere auditory peaks
            if cond == "auditory" and v[0] < 0:
                d = v - (tgt * [-1, 1, 1])
            dist = np.linalg.norm(d)
            axes = []
            for k, lab in zip(range(3), [("left", "right"),
                                         ("posterior", "anterior"),
                                         ("inferior", "superior")]):
                if abs(d[k]) > 6:
                    axes.append(f"{abs(d[k]):.0f} mm {lab[1] if d[k] > 0 else lab[0]}")
            print(f"  {cond:10s} {r['method']:8s} {kind:14s} "
                  f"({v[0]:5.0f},{v[1]:5.0f},{v[2]:5.0f}) {dist:6.1f}  "
                  f"{', '.join(axes) if axes else 'on target'}")

print()
print("=" * 78)
print("2. WHAT DOES THE COREGISTRATION ACTUALLY CONSTRAIN?")
print("=" * 78)
raw = mne.io.read_raw_fif(
    str(cfg.DERIV_DIR / "preproc" / "run-01_desc-clean_raw.fif"),
    preload=False, verbose=False)
info = mne.pick_info(raw.info, mne.pick_types(raw.info, meg=True, ref_meg=False))
hsp = np.array([p["r"] for p in info["dig"] if p["kind"] == 4]) * 1000
d_mm = mne.dig_mri_distances(info, str(cfg.DERIV_DIR / "coreg" / "task-avm_trans.fif"),
                             cfg.SURROGATE_SUBJECT,
                             subjects_dir=str(cfg.SUBJECTS_DIR), verbose=False) * 1000
qc = cfg.load_json(cfg.DERIV_DIR / "coreg" / "coreg_qc.json")
n_keep = int(qc["n_headshape_after"])
keep = np.argsort(d_mm)[:n_keep]
mask = np.zeros(len(hsp), bool); mask[keep] = True

print(f"  digitized points          : {len(hsp)}")
print(f"  used by the fit           : {n_keep} ({100*n_keep/len(hsp):.0f}%)")
print(f"  discarded beyond 5 mm     : {len(hsp)-n_keep} "
      f"({100*(len(hsp)-n_keep)/len(hsp):.0f}%)")

regions = {
    "face / front (y > 40)":        hsp[:, 1] > 40,
    "vertex / top (z > 80)":        hsp[:, 2] > 80,
    "occiput / back (y < -60)":     hsp[:, 1] < -60,
    "left temporal (x < -50)":      hsp[:, 0] < -50,
    "right temporal (x > 50)":      hsp[:, 0] > 50,
}
print(f"\n  {'region':28s} {'digitized':>10s} {'retained':>9s} {'kept %':>8s}")
for name, m in regions.items():
    tot, kept = int(m.sum()), int((m & mask).sum())
    print(f"  {name:28s} {tot:10d} {kept:9d} {100*kept/max(tot,1):7.0f}%")

print()
print("=" * 78)
print("3. IS THE DISPLACEMENT COHERENT?")
print("=" * 78)
vecs = []
for cond, c in CANON.items():
    r = df[(df.condition == cond) & (df.method == "dSPM")].iloc[0]
    v = np.array([r["roi_mni_x"], r["roi_mni_y"], r["roi_mni_z"]], float)
    tgt = np.array(c["mni"], float)
    if cond == "auditory" and v[0] < 0:
        tgt = tgt * [-1, 1, 1]
    vecs.append(v - tgt)
    print(f"  {cond:10s} displacement {np.round(v - tgt, 0)} mm")
V = np.array(vecs)
mean = V.mean(0)
print(f"\n  mean displacement vector  : {np.round(mean, 1)} mm "
      f"(magnitude {np.linalg.norm(mean):.1f} mm)")
print(f"  spread about the mean     : {np.round(V.std(0), 1)} mm")
coh = np.linalg.norm(mean) / (np.linalg.norm(V, axis=1).mean() + 1e-9)
print(f"  coherence (|mean| / mean|v|): {coh:.2f}")
print("     ~1 would mean all three displaced the same way, i.e. a systematic")
print("     geometric error. ~0 means scattered, i.e. ordinary inverse blur.")
