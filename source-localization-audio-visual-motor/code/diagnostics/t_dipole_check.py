"""Independent check of the forward model with a single-dipole fit, plus a
look at where the dSPM map actually is at the sensor-level peak latency."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, mne
from mne.minimum_norm import make_inverse_operator, apply_inverse
import avm_config as cfg
mne.set_log_level("ERROR")

PRE, CO = cfg.DERIV_DIR / "preproc", cfg.DERIV_DIR / "coreg"
ev = {e.comment: e for e in mne.read_evokeds(
    str(PRE / "task-avm_desc-clean_ave.fif"), verbose=False)}
cov = mne.read_cov(str(PRE / "task-avm_desc-baseline_cov.fif"), verbose=False)
fwd = mne.read_forward_solution(str(CO / "task-avm-meg-ico4-fwd.fif"),
                                verbose=False)
trans = str(CO / "task-avm_trans.fif")
bem = str(CO / f"{cfg.SURROGATE_SUBJECT}-inner-skull-bem-sol.fif")
SD = str(cfg.SUBJECTS_DIR)

labels = [l for l in mne.read_labels_from_annot(
    "fsaverage", parc="aparc", hemi="both", subjects_dir=SD, verbose=False)
    if "unknown" not in l.name]


def label_of(vtx, hemi):
    for l in labels:
        if l.hemi == hemi and vtx in l.vertices:
            return l.name
    return "unlabelled"


print("=== single equivalent current dipole fits ===")
for cond, t in [("visual", 0.110), ("auditory", 0.149), ("motor", 0.089)]:
    e = ev[cond].copy().crop(t - 0.008, t + 0.008)
    dip, res = mne.fit_dipole(e, cov, bem, trans, n_jobs=4, verbose=False)
    i = int(np.argmax(dip.gof))
    mri_pos = dip.pos[i]                       # head coords, m
    mni = mne.head_to_mni(mri_pos[None], cfg.SURROGATE_SUBJECT,
                          mne.read_trans(trans), subjects_dir=SD)[0]
    print(f"  {cond:9s} t={t*1000:.0f} ms  gof={dip.gof[i]:5.1f}%  "
          f"amp={dip.amplitude[i]*1e9:6.1f} nAm  MNI "
          f"({mni[0]:6.1f},{mni[1]:6.1f},{mni[2]:6.1f})")

print("\n=== dSPM: strongest vertices at the sensor-level peak ===")
inv = make_inverse_operator(ev["visual"].info, fwd, cov, **cfg.INVERSE_KW,
                            verbose=False)
for cond, t in [("visual", 0.110), ("auditory", 0.149), ("motor", 0.089)]:
    stc = apply_inverse(ev[cond], inv, lambda2=cfg.LAMBDA2, method="dSPM",
                        verbose=False)
    ti = int(np.argmin(np.abs(stc.times - t)))
    d = np.abs(stc.data[:, ti])
    n_lh = len(stc.vertices[0])
    top = np.argsort(d)[::-1][:10]
    print(f"\n  {cond} at {t*1000:.0f} ms  (max {d.max():.2f})")
    seen = []
    for k in top:
        hemi = "lh" if k < n_lh else "rh"
        vtx = stc.vertices[0][k] if k < n_lh else stc.vertices[1][k - n_lh]
        seen.append(f"{hemi} {label_of(vtx, hemi)} ({d[k]:.2f})")
    for s in seen[:10]:
        print("    ", s)
    # where in the whole time course is the global max?
    gi = np.unravel_index(np.argmax(np.abs(stc.data)), stc.data.shape)
    hemi = "lh" if gi[0] < n_lh else "rh"
    vtx = stc.vertices[0][gi[0]] if gi[0] < n_lh else stc.vertices[1][gi[0] - n_lh]
    print(f"    global max over -300..800 ms: {stc.times[gi[1]]*1000:.0f} ms "
          f"{hemi} {label_of(vtx, hemi)} ({np.abs(stc.data).max():.2f})")
