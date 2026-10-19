"""Are the expected generators present in the source estimate?

Compares the unconstrained peak with the peak restricted to the a priori
region of interest, and reports how much weaker the ROI response is. A deep
generator pulled to superficial cortex by the inverse operator will still show
a clear, correctly-timed response inside its own ROI.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
import avm_config as cfg
mne.set_log_level("ERROR")

SRC = cfg.DERIV_DIR / "source"
z = np.load(SRC / "label_timecourses.npz", allow_pickle=True)
lab_names = [str(x) for x in z["labels"]]
times = z["times"] * 1000

anchors = {"visual": 111, "auditory": 151, "motor": 127}
for cond in cfg.CONDITIONS:
    print(f"\n=== {cond} (sensor peak {anchors[cond]} ms) ===")
    for method in ["dSPM", "eLORETA", "LCMV"]:
        tc = z[f"{cond}__{method}"]
        rows = []
        for roi in cfg.ROIS[cond]:
            for hemi in ("lh", "rh"):
                nm = f"{roi}-{hemi}"
                if nm not in lab_names:
                    continue
                y = np.abs(tc[lab_names.index(nm)])
                w = (times > 40) & (times < 260)
                i = int(np.argmax(y[w]))
                t = times[w][i]
                rows.append((nm, t, y[w][i]))
        rows.sort(key=lambda r: -r[2])
        top = ", ".join(f"{n} {t:.0f}ms" for n, t, _ in rows[:3])
        print(f"  {method:8s} strongest a priori ROIs: {top}")

# peak restricted to the a priori ROI, per method
labels = [l for l in mne.read_labels_from_annot(
    "fsaverage", parc="aparc", hemi="both", subjects_dir=str(cfg.SUBJECTS_DIR),
    verbose=False) if "unknown" not in l.name]

print("\n=== peak restricted to the a priori ROI ===")
for cond in cfg.CONDITIONS:
    keep = set()
    for l in labels:
        if l.name.rsplit("-", 1)[0] in cfg.ROIS[cond]:
            keep.add((l.hemi, tuple(l.vertices.tolist())))
    for method in ["dSPM", "eLORETA", "LCMV"]:
        stc = mne.read_source_estimate(str(SRC / f"{cond}_{method}"),
                                       subject="fsaverage")
        t0 = anchors[cond] / 1000
        s = stc.copy().crop(max(t0 - 0.010, stc.times[0]),
                            min(t0 + 0.010, stc.times[-1]))
        n_lh = len(s.vertices[0])
        mask = np.zeros(s.data.shape[0], bool)
        for hemi, verts in keep:
            vv = np.array(verts)
            arr = s.vertices[0] if hemi == "lh" else s.vertices[1]
            idx = np.nonzero(np.isin(arr, vv))[0]
            mask[idx + (0 if hemi == "lh" else n_lh)] = True
        d = np.abs(s.data)
        gi = np.unravel_index(np.argmax(d), d.shape)
        dm = np.where(mask[:, None], d, -np.inf)
        mi = np.unravel_index(np.argmax(dm), dm.shape)
        hemi = "lh" if mi[0] < n_lh else "rh"
        vtx = int(s.vertices[0][mi[0]] if mi[0] < n_lh
                  else s.vertices[1][mi[0] - n_lh])
        name = next((l.name for l in labels
                     if l.hemi == hemi and vtx in l.vertices), "?")
        mni = np.atleast_2d(mne.vertex_to_mni(
            vtx, hemis=0 if hemi == "lh" else 1, subject="fsaverage",
            subjects_dir=str(cfg.SUBJECTS_DIR)))[0]
        print(f"  {cond:9s} {method:8s} ROI peak {name:26s} "
              f"MNI ({mni[0]:6.1f},{mni[1]:6.1f},{mni[2]:6.1f})  "
              f"{100 * dm[mi] / d[gi]:5.1f}% of the unconstrained maximum")
