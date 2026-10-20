"""
Stage 04 -- Distributed source reconstruction.

Three complementary inverse solutions are computed for every condition:

* dSPM     -- noise-normalised minimum-norm estimate (the lab's convention)
* eLORETA  -- exact low-resolution electromagnetic tomography, zero localisation
              error for single point sources under ideal conditions
* LCMV     -- linearly constrained minimum-variance adaptive beamformer, an
              approach with entirely different assumptions from the two above

Agreement between three methods with different biases is the strongest evidence
available in a single-subject dataset that a localisation is not an artefact of
one algorithm's regularisation.

Outputs
-------
derivatives/source/<condition>_<method>-stc.h5 / -lh.stc
derivatives/source/single_trial_<condition>_dSPM.npz
derivatives/source/label_timecourses.npz
derivatives/source/source_qc.json
results/table_source_peaks.csv
results/table_sensor_peaks.csv
results/table_method_agreement.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402
from mne.beamformer import apply_lcmv, make_lcmv  # noqa: E402
from mne.minimum_norm import (apply_inverse, apply_inverse_epochs,  # noqa: E402
                              make_inverse_operator)

import avm_config as cfg  # noqa: E402

mne.set_log_level("ERROR")

PRE = cfg.DERIV_DIR / "preproc"
CO = cfg.DERIV_DIR / "coreg"
OUT = cfg.DERIV_DIR / "source"
OUT.mkdir(parents=True, exist_ok=True)

STAT_TMIN, STAT_TMAX, STAT_SFREQ = -0.2, 0.6, 100.0


# --------------------------------------------------------------------------
def sensor_peaks(evokeds):
    """Peak global field power and peak channel within each condition's window."""
    rows = []
    for cond, ev in evokeds.items():
        lo, hi = cfg.PEAK_WINDOWS[cond]
        e = ev.copy().crop(max(lo, ev.times[0]), min(hi, ev.times[-1]))
        gfp = e.data.std(axis=0, ddof=0)
        i = int(np.argmax(gfp))
        ch, lat, amp = ev.copy().crop(
            max(lo, ev.times[0]), min(hi, ev.times[-1])
        ).get_peak(ch_type="mag", return_amplitude=True)
        rows.append(dict(
            condition=cond,
            window_ms=f"{lo * 1000:.0f}-{hi * 1000:.0f}",
            gfp_peak_latency_ms=float(e.times[i] * 1000),
            gfp_peak_fT=float(gfp[i] * 1e15),
            peak_channel=ch,
            peak_channel_latency_ms=float(lat * 1000),
            peak_channel_fT=float(amp * 1e15),
            n_trials=int(ev.nave),
        ))
    return pd.DataFrame(rows)


def roi_peak_info(stc, cond, subjects_dir, labels, anchor_time):
    """Peak restricted to the a priori regions of interest for this condition.

    Distributed inverse solutions are spatially smooth, so the unconstrained
    maximum can sit a centimetre or two from the generator, in a neighbouring
    parcel. This reports the strongest vertex inside the regions that were
    specified in advance, together with its amplitude as a fraction of the
    unconstrained maximum, which quantifies how much of the response the
    a priori hypothesis accounts for.
    """
    lo = max(anchor_time - cfg.PEAK_TOLERANCE_S, stc.times[0])
    hi = min(anchor_time + cfg.PEAK_TOLERANCE_S, stc.times[-1])
    s = stc.copy().crop(lo, hi)
    n_lh = len(s.vertices[0])

    mask = np.zeros(s.data.shape[0], bool)
    for lab in labels:
        if lab.name.rsplit("-", 1)[0] not in cfg.ROIS[cond]:
            continue
        arr = s.vertices[0] if lab.hemi == "lh" else s.vertices[1]
        idx = np.nonzero(np.isin(arr, lab.vertices))[0]
        mask[idx + (0 if lab.hemi == "lh" else n_lh)] = True
    if not mask.any():
        return None

    d = np.abs(s.data)
    masked = np.where(mask[:, None], d, -np.inf)
    i, t = np.unravel_index(np.argmax(masked), masked.shape)
    hemi = "lh" if i < n_lh else "rh"
    vtx = int(s.vertices[0][i] if i < n_lh else s.vertices[1][i - n_lh])
    mni = np.atleast_2d(mne.vertex_to_mni(
        vtx, hemis=0 if hemi == "lh" else 1, subject="fsaverage",
        subjects_dir=str(subjects_dir)))[0]
    name = next((l.name for l in labels
                 if l.hemi == hemi and vtx in l.vertices), "unlabelled")
    return dict(roi_label=name, roi_hemisphere=hemi, roi_vertex=vtx,
                roi_latency_ms=float(s.times[t] * 1000),
                roi_mni_x=float(mni[0]), roi_mni_y=float(mni[1]),
                roi_mni_z=float(mni[2]),
                roi_fraction_of_max=float(masked[i, t] / d.max()))


def gfp_peak_latency(evoked, cond):
    """Latency of the sensor-level global field power maximum within the a
    priori window for this condition."""
    lo, hi = cfg.PEAK_WINDOWS[cond]
    e = evoked.copy().crop(max(lo, evoked.times[0]), min(hi, evoked.times[-1]))
    return float(e.times[int(np.argmax(e.data.std(axis=0, ddof=0)))])


def peak_info(stc, cond, subjects_dir, labels, anchor_time):
    """Peak vertex, latency, MNI coordinate and anatomical label, read within
    a narrow window around the sensor-level response peak."""
    lo = max(anchor_time - cfg.PEAK_TOLERANCE_S, stc.times[0])
    hi = min(anchor_time + cfg.PEAK_TOLERANCE_S, stc.times[-1])
    s = stc.copy().crop(lo, hi)
    # Resolve the peak by row index, not by vertex number: the same vertex
    # number exists in both hemispheres, so a number alone is ambiguous.
    idx, tidx = s.get_peak(vert_as_index=True, time_as_index=True)
    n_lh = len(s.vertices[0])
    hemi_idx = 0 if idx < n_lh else 1
    hemi = "lh" if hemi_idx == 0 else "rh"
    vtx = int(s.vertices[hemi_idx][idx if hemi_idx == 0 else idx - n_lh])
    lat = float(s.times[tidx])

    mni = np.atleast_2d(mne.vertex_to_mni(
        vtx, hemis=hemi_idx, subject="fsaverage",
        subjects_dir=str(subjects_dir)))[0]

    name = "unlabelled"
    for lab in labels:
        if lab.hemi == hemi and vtx in lab.vertices:
            name = lab.name
            break

    amp = float(abs(s.data[idx, tidx]))
    return dict(vertex=int(vtx), hemisphere=hemi, latency_ms=float(lat * 1000),
                _amp_max=float(np.abs(s.data).max()),
                mni_x=float(mni[0]), mni_y=float(mni[1]), mni_z=float(mni[2]),
                label=name, peak_amplitude=amp)


# --------------------------------------------------------------------------
def main():
    cfg.banner("Loading stage 02/03 outputs")
    epochs = mne.read_epochs(str(PRE / "task-avm_desc-clean_epo.fif"),
                             preload=True, verbose=False)
    evokeds = {e.comment: e for e in
               mne.read_evokeds(str(PRE / "task-avm_desc-clean_ave.fif"),
                                verbose=False)}
    noise_cov = mne.read_cov(str(PRE / "task-avm_desc-baseline_cov.fif"),
                             verbose=False)
    data_cov = mne.read_cov(str(PRE / "task-avm_desc-data_cov.fif"), verbose=False)
    fwd = mne.read_forward_solution(
        str(CO / f"task-avm-meg-{cfg.SRC_SPACING}-fwd.fif"), verbose=False)
    src = fwd["src"]
    print(f"  {len(epochs)} epochs, {fwd['nsource']} sources, "
          f"{fwd['nchan']} channels")

    # The surrogate anatomy is a scaled fsaverage, so ico-4 vertex indices are
    # identical to fsaverage's: estimates can be read on fsaverage directly and
    # standard-space (MNI) coordinates taken from the fsaverage Talairach
    # transform. Label *extraction* uses the surrogate's own annotation so that
    # the label and source-space subjects agree.
    labels = [l for l in mne.read_labels_from_annot(
        "fsaverage", parc="aparc", hemi="both",
        subjects_dir=str(cfg.SUBJECTS_DIR), verbose=False)
        if "unknown" not in l.name]
    labels_surr = [l for l in mne.read_labels_from_annot(
        cfg.SURROGATE_SUBJECT, parc="aparc", hemi="both",
        subjects_dir=str(cfg.SUBJECTS_DIR), verbose=False)
        if "unknown" not in l.name]

    df_sensor = sensor_peaks(evokeds)
    df_sensor.to_csv(cfg.RESULTS_DIR / "table_sensor_peaks.csv", index=False)
    cfg.banner("Sensor-level peaks")
    print(df_sensor.to_string(index=False))

    # ---- minimum-norm inverse operators ----------------------------------
    cfg.banner("Inverse operators")
    inv = make_inverse_operator(epochs.info, fwd, noise_cov, **cfg.INVERSE_KW,
                                verbose=False)
    print(f"  loose={cfg.INVERSE_KW['loose']}, depth={cfg.INVERSE_KW['depth']}, "
          f"lambda2={cfg.LAMBDA2:.4f} (SNR {cfg.SNR:.0f})")
    mne.minimum_norm.write_inverse_operator(
        str(OUT / "task-avm-meg-inv.fif"), inv, overwrite=True, verbose=False)

    filters = make_lcmv(epochs.info, fwd, data_cov, noise_cov=noise_cov,
                        **cfg.LCMV_KW, verbose=False)
    print(f"  LCMV: reg={cfg.LCMV_KW['reg']}, "
          f"pick_ori={cfg.LCMV_KW['pick_ori']}, "
          f"weight_norm={cfg.LCMV_KW['weight_norm']}")

    # ---- apply -------------------------------------------------------------
    cfg.banner("Applying inverse solutions")
    stcs, peaks = {}, []
    anchors = {c: gfp_peak_latency(e, c) for c, e in evokeds.items()}
    for c, t in anchors.items():
        print(f"  {c:9s} sensor GFP peak at {t * 1000:.0f} ms "
              f"(source read within +/-{cfg.PEAK_TOLERANCE_S * 1000:.0f} ms)")

    for cond, ev in evokeds.items():
        for method in cfg.INVERSE_METHODS + ["LCMV"]:
            if method == "LCMV":
                stc = apply_lcmv(ev, filters, verbose=False)
            else:
                stc = apply_inverse(ev, inv, lambda2=cfg.LAMBDA2, method=method,
                                    pick_ori=None, verbose=False)
            stc.subject = "fsaverage"
            stcs[(cond, method)] = stc
            stc.save(str(OUT / f"{cond}_{method}"), overwrite=True, verbose=False)
            p = peak_info(stc, cond, cfg.SUBJECTS_DIR, labels, anchors[cond])
            p.pop("_amp_max", None)
            r = roi_peak_info(stc, cond, cfg.SUBJECTS_DIR, labels, anchors[cond])
            if r:
                p.update(r)
            p.update(condition=cond, method=method,
                     sensor_peak_ms=anchors[cond] * 1000)
            peaks.append(p)
            print(f"  {cond:9s} {method:8s} peak {p['latency_ms']:6.1f} ms  "
                  f"{p['hemisphere']} {p['label']:24s} "
                  f"MNI ({p['mni_x']:6.1f},{p['mni_y']:6.1f},{p['mni_z']:6.1f})")
            if r:
                print(f"  {'':9s} {'':8s} ROI  {r['roi_latency_ms']:6.1f} ms  "
                      f"{r['roi_hemisphere']} {r['roi_label']:24s} "
                      f"MNI ({r['roi_mni_x']:6.1f},{r['roi_mni_y']:6.1f},"
                      f"{r['roi_mni_z']:6.1f})  "
                      f"{100 * r['roi_fraction_of_max']:.0f}% of max")

    df_peaks = pd.DataFrame(peaks)[
        ["condition", "method", "hemisphere", "label", "latency_ms",
         "sensor_peak_ms", "mni_x", "mni_y", "mni_z", "vertex",
         "peak_amplitude", "roi_label", "roi_hemisphere", "roi_latency_ms",
         "roi_mni_x", "roi_mni_y", "roi_mni_z", "roi_fraction_of_max"]]
    df_peaks.to_csv(cfg.RESULTS_DIR / "table_source_peaks.csv", index=False)

    # ---- cross-method agreement ------------------------------------------
    cfg.banner("Cross-method agreement")
    rows = []
    methods = cfg.INVERSE_METHODS + ["LCMV"]
    for cond in evokeds:
        sub = df_peaks[df_peaks.condition == cond].set_index("method")
        for i in range(len(methods)):
            for j in range(i + 1, len(methods)):
                a, b = methods[i], methods[j]
                pa = sub.loc[a, ["mni_x", "mni_y", "mni_z"]].to_numpy(float)
                pb = sub.loc[b, ["mni_x", "mni_y", "mni_z"]].to_numpy(float)
                rows.append(dict(
                    condition=cond, method_a=a, method_b=b,
                    distance_mm=float(np.linalg.norm(pa - pb)),
                    latency_difference_ms=float(
                        abs(sub.loc[a, "latency_ms"] - sub.loc[b, "latency_ms"])),
                    same_hemisphere=bool(
                        sub.loc[a, "hemisphere"] == sub.loc[b, "hemisphere"]),
                    same_label=bool(sub.loc[a, "label"] == sub.loc[b, "label"]),
                ))
    df_agree = pd.DataFrame(rows)
    df_agree.to_csv(cfg.RESULTS_DIR / "table_method_agreement.csv", index=False)
    print(df_agree.to_string(index=False))

    # ---- ROI label time courses ------------------------------------------
    cfg.banner("ROI label time courses")
    roi_names = sorted({n for v in cfg.ROIS.values() for n in v})
    sel, ltc_labels = [], []
    for lab in labels_surr:
        base = lab.name.rsplit("-", 1)[0]
        if base in roi_names:
            sel.append(lab)
            ltc_labels.append(lab.name)
    print(f"  {len(sel)} labels: {sorted(set(l.rsplit('-', 1)[0] for l in ltc_labels))}")

    ltc = {}
    for cond in evokeds:
        for method in ["dSPM", "eLORETA", "LCMV"]:
            s = stcs[(cond, method)].copy()
            s.subject = cfg.SURROGATE_SUBJECT
            tc = mne.extract_label_time_course(
                s, sel, src, mode="mean_flip", allow_empty=True, verbose=False)
            ltc[f"{cond}__{method}"] = np.asarray(tc)
    np.savez_compressed(OUT / "label_timecourses.npz",
                        labels=np.array(ltc_labels),
                        times=stcs[("visual", "dSPM")].times, **ltc)

    # ---- single-trial source estimates for the statistics stage ----------
    cfg.banner("Single-trial source estimates (dSPM) for statistics")
    for cond in cfg.EVENT_ID:
        ep = epochs[cond].copy().crop(STAT_TMIN, STAT_TMAX)
        ep.resample(STAT_SFREQ, verbose=False)
        st = apply_inverse_epochs(ep, inv, lambda2=cfg.LAMBDA2, method="dSPM",
                                  pick_ori="normal", return_generator=False,
                                  verbose=False)
        arr = np.stack([s.data for s in st]).astype(np.float32)
        np.savez_compressed(
            OUT / f"single_trial_{cond}_dSPM.npz",
            data=arr, times=st[0].times,
            vertices_lh=st[0].vertices[0], vertices_rh=st[0].vertices[1])
        print(f"  {cond:9s} {arr.shape} -> "
              f"{arr.nbytes / 1e6:.0f} MB (float32)")
        del st, arr

    qc = dict(
        lambda2=cfg.LAMBDA2, snr=cfg.SNR, inverse_kw=cfg.INVERSE_KW,
        lcmv_kw={k: str(v) for k, v in cfg.LCMV_KW.items()},
        methods=methods, n_sources=int(fwd["nsource"]),
        stat_window=[STAT_TMIN, STAT_TMAX], stat_sfreq=STAT_SFREQ,
        peaks=df_peaks.to_dict("records"),
        agreement=df_agree.to_dict("records"),
        sensor_peaks=df_sensor.to_dict("records"),
    )
    cfg.save_json(qc, OUT / "source_qc.json")
    print("\nStage 04 complete.")


if __name__ == "__main__":
    main()
