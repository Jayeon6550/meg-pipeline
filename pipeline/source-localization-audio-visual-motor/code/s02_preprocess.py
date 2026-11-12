"""
Stage 02 -- Preprocessing and sensor-level analysis.

Reads the three KIT ``.con`` runs with the digitized head shape, filters,
removes cardiac/ocular components with ICA, epochs around the trigger onsets
from stage 01, rejects bad trials with autoreject, and computes evoked
responses and a baseline noise covariance.

Marker handling: the five HPI coil positions are averaged over the two valid
marker measurements (acq-1, acq-3; acq-2 is rejected, see avm_config), giving a
single device->head transform for the whole session. This is justified by the
1.5 mm RMS agreement between acq-1 and acq-3.

Outputs
-------
derivatives/digitization/digitization_qc.json
derivatives/preproc/run-<r>_desc-clean_raw.fif
derivatives/preproc/task-avm_desc-clean_epo.fif
derivatives/preproc/task-avm_desc-clean_ave.fif
derivatives/preproc/task-avm_desc-baseline_cov.fif
derivatives/preproc/preproc_qc.json
results/table_preprocessing.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402
from mne.preprocessing import ICA  # noqa: E402

import avm_config as cfg  # noqa: E402
import avm_digitization as dig  # noqa: E402

mne.set_log_level("ERROR")

OUT = cfg.DERIV_DIR / "preproc"
OUT.mkdir(parents=True, exist_ok=True)
DIG_OUT = cfg.DERIV_DIR / "digitization"
DIG_OUT.mkdir(parents=True, exist_ok=True)

N_EOG_SURROGATE_CHANNELS = 12


# --------------------------------------------------------------------------
def prepare_digitization():
    """Parse the FastSCAN files, audit the marker measurements, verify the coil
    correspondence geometrically, and return the ELP/HSP/MRK arrays (metres)."""
    cfg.banner("Digitization, marker audit and coil correspondence")

    points8 = dig.read_fastscan_points(cfg.ELP_FILE)
    hsp = dig.read_fastscan_points(cfg.HSP_FILE)
    if points8.shape[0] != 8:
        raise RuntimeError(f"Expected 8 stylus points, found {points8.shape[0]}")
    print(f"  stylus points : {points8.shape[0]}")
    print(f"  head shape    : {hsp.shape[0]} points")

    all_mrk = {i: dig.read_markers(cfg.mrk_file(i)) for i in (1, 2, 3)}

    # ---- audit every marker file for collapsed coils ----------------------
    audit = {}
    for i, m in all_mrk.items():
        d = np.linalg.norm(m[:, None, :] - m[None, :, :], axis=-1) * 1000.0
        iu = np.triu_indices(5, 1)
        audit[f"acq-{i}"] = dict(
            min_coil_separation_mm=float(d[iu].min()),
            max_coil_separation_mm=float(d[iu].max()),
            used=i in cfg.MARKERS_USED,
            rejection_reason=cfg.MARKERS_REJECTED.get(i),
        )
        flag = "USED" if i in cfg.MARKERS_USED else "REJECTED"
        print(f"  acq-{i}: min coil separation {d[iu].min():6.2f} mm  [{flag}]")

    # ---- geometric verification of the coil correspondence ---------------
    matches = {}
    for i in cfg.MARKERS_USED:
        m = dig.match_coils(all_mrk[i], points8[cfg.COIL_INDICES],
                            expected=tuple(cfg.COIL_PERMUTATION))
        matches[f"acq-{i}"] = m
        print(
            f"  acq-{i}: best permutation {m['best_permutation']} "
            f"(RMS {m['best_rms_mm']:.2f} mm) vs runner-up "
            f"{m['runner_up_permutation']} ({m['runner_up_rms_mm']:.2f} mm); "
            f"matches assumed order: {m['agrees_with_documentation']}"
        )
    perms = {tuple(m["best_permutation"]) for m in matches.values()}
    if len(perms) != 1:
        raise RuntimeError(f"Inconsistent coil permutations: {perms}")
    if tuple(cfg.COIL_PERMUTATION) not in perms:
        raise RuntimeError(
            f"Geometry favours permutation {perms}, config says "
            f"{cfg.COIL_PERMUTATION}. Resolve before continuing."
        )

    # ---- repeat reliability of the two accepted measurements -------------
    a, b = cfg.MARKERS_USED
    per_coil = np.linalg.norm(all_mrk[a] - all_mrk[b], axis=1) * 1000.0
    print(f"  acq-{a} vs acq-{b}: per-coil {np.round(per_coil, 2).tolist()} mm "
          f"(mean {per_coil.mean():.2f}, max {per_coil.max():.2f})")

    mrk_paths = [str(cfg.mrk_file(i)) for i in cfg.MARKERS_USED]
    mrk_mean = np.mean([all_mrk[i] for i in cfg.MARKERS_USED], axis=0)

    elp = dig.build_elp(points8, cfg.COIL_PERMUTATION)

    qc = dict(
        n_stylus_points=int(points8.shape[0]),
        n_headshape_points=int(hsp.shape[0]),
        stylus_labels=cfg.STYLUS_LABELS,
        coil_permutation=cfg.COIL_PERMUTATION,
        coil_matching=matches,
        marker_audit=audit,
        markers_used=cfg.MARKERS_USED,
        markers_rejected=cfg.MARKERS_REJECTED,
        marker_repeat_per_coil_mm=per_coil.tolist(),
        marker_repeat_mean_mm=float(per_coil.mean()),
        marker_repeat_max_mm=float(per_coil.max()),
        averaged_markers_m=mrk_mean.tolist(),
    )
    cfg.save_json(qc, DIG_OUT / "digitization_qc.json")
    np.savetxt(DIG_OUT / "elp_ordered_m.txt", elp, fmt="%.6f")
    np.savetxt(DIG_OUT / "hsp_m.txt", hsp, fmt="%.6f")
    np.savetxt(DIG_OUT / "mrk_averaged_m.txt", mrk_mean, fmt="%.6f")
    return elp, hsp, mrk_paths, qc


# --------------------------------------------------------------------------
def add_eog_surrogate(raw, n=N_EOG_SURROGATE_CHANNELS):
    """No EOG was recorded (EOGChannelCount = 0 in the BIDS sidecar), so two
    virtual ocular reference channels are built from the magnetometers nearest
    the eyes.

    Two, not one, and this matters. The ocular dipoles sit behind the eyeballs,
    so the sensors that see them are both anterior (+y) and inferior (-z);
    ranking by y alone picks anterior-superior sensors that barely see the eyes
    at all. More importantly, the field of a bilateral ocular source measured by
    axial gradiometers is *antisymmetric* about the midline: it is negative over
    one temple and positive over the other. Averaging left and right sensors
    into a single reference therefore cancels the very artefact it is meant to
    capture. We build both an antisymmetric reference (right minus left, which
    is the sensitive one here) and a symmetric one (right plus left), and let
    the component search use whichever correlates.

    Used only to *identify* ICA components; both channels are dropped before
    epoching.
    """
    picks = mne.pick_types(raw.info, meg="mag", ref_meg=False)
    pos = np.array([raw.info["chs"][p]["loc"][:3] for p in picks])
    score = pos[:, 1] - pos[:, 2]                  # anterior and inferior
    order = np.argsort(score)[::-1][: 2 * n]
    sel = picks[order]
    x = pos[order, 0]
    left, right = sel[x < 0][:n], sel[x > 0][:n]
    if not len(left) or not len(right):            # degenerate, fall back
        left = right = sel[:n]

    dl = raw.get_data(picks=left).mean(axis=0)
    dr = raw.get_data(picks=right).mean(axis=0)
    data = np.vstack([dr - dl, dr + dl])
    info = mne.create_info(["EOGasym", "EOGsym"], raw.info["sfreq"],
                           ["eog", "eog"])
    info.set_meas_date(raw.info["meas_date"])
    surr = mne.io.RawArray(data, info, first_samp=raw.first_samp, verbose=False)
    raw.add_channels([surr], force_update_info=True)
    return dict(left=[raw.ch_names[s] for s in left],
                right=[raw.ch_names[s] for s in right])


def component_variance_fraction(ica, exclude):
    """Fraction of sensor-space variance carried by the excluded components.

    ICA sources are unit variance by construction, so the sensor-space variance
    contributed by component k is the squared norm of its mixing-matrix column
    (its topography). Computable from the saved ICA alone, which makes the
    pipeline resumable without re-reading the continuous data.
    """
    A = ica.get_components()                      # channels x components
    v = (A ** 2).sum(axis=0)
    return float(v[exclude].sum() / v.sum()) if len(exclude) else 0.0


def preprocess_run(run, elp, hsp, mrk_paths):
    """Preprocess one run, or reload it if stage 02 has already produced it."""
    clean = OUT / f"run-{run}_desc-clean_raw.fif"
    qc_path = OUT / f"run-{run}_preproc_qc.json"
    ica_path = OUT / f"run-{run}_desc-ica_ica.fif"

    if clean.exists() and ica_path.exists():
        cfg.banner(f"Run {run}: reusing existing preprocessed data")
        raw = mne.io.read_raw_fif(str(clean), preload=True, verbose=False)
        if qc_path.exists():
            qc = cfg.load_json(qc_path)
        else:
            ica = mne.preprocessing.read_ica(str(ica_path), verbose=False)
            exc = sorted(int(i) for i in ica.exclude)
            qc = dict(run=run, n_bad_channels=0, bad_channels=[],
                      n_ica_components=int(ica.n_components_),
                      ica_variance_retained=float(
                          np.sum(ica.pca_explained_variance_[:ica.n_components_])
                          / np.sum(ica.pca_explained_variance_)),
                      ica_excluded=exc, ica_ecg=[], ica_eog=[],
                      ica_variance_removed=component_variance_fraction(ica, exc),
                      eog_surrogate_channels=[],
                      dev_head_t=np.array(raw.info["dev_head_t"]["trans"]).tolist(),
                      reused=True)
            cfg.save_json(qc, qc_path)
        print(f"  {clean.name}: {len(qc['ica_excluded'])} components removed, "
              f"{100 * qc['ica_variance_removed']:.1f}% of sensor variance")
        return raw, qc

    cfg.banner(f"Run {run}: preprocessing")
    raw = mne.io.read_raw_kit(
        str(cfg.con_file(run)), mrk=mrk_paths, elp=elp, hsp=hsp,
        preload=True, verbose=False,
    )
    print(f"  {raw.n_times / raw.info['sfreq']:.1f} s, "
          f"{len(mne.pick_types(raw.info, meg='mag'))} magnetometers")

    # ---- bad channel detection (local outlier factor on filtered data) ----
    raw_lof = raw.copy().pick("mag").filter(1.0, 40.0, **cfg.FILTER_KW, verbose=False)
    try:
        bads = mne.preprocessing.find_bad_channels_lof(
            raw_lof, n_neighbors=20, threshold=1.5, verbose=False)
    except Exception as exc:
        print(f"  LOF failed ({exc}); no channels marked bad")
        bads = []
    del raw_lof
    raw.info["bads"] = list(bads)
    print(f"  bad channels ({len(bads)}): {bads if bads else 'none'}")

    # ---- filtering --------------------------------------------------------
    raw.notch_filter(cfg.NOTCH_FREQS, picks="meg", verbose=False)
    raw.filter(cfg.L_FREQ, cfg.H_FREQ, picks="meg", **cfg.FILTER_KW, verbose=False)

    eog_source = add_eog_surrogate(raw)

    # ---- ICA --------------------------------------------------------------
    raw_ica = raw.copy().filter(cfg.ICA_HIGHPASS, None, picks="meg",
                                **cfg.FILTER_KW, verbose=False)
    ica = ICA(n_components=cfg.ICA_N_COMPONENTS, method=cfg.ICA_METHOD,
              fit_params=dict(ortho=False, extended=True), max_iter="auto",
              random_state=cfg.ICA_RANDOM_STATE)
    ica.fit(raw_ica, picks="mag", decim=cfg.ICA_DECIM, reject=dict(mag=6e-12),
            verbose=False)
    pca_var = float(np.sum(ica.pca_explained_variance_[:ica.n_components_])
                    / np.sum(ica.pca_explained_variance_))
    print(f"  ICA fit on {ica.n_components_} components "
          f"({100 * pca_var:.1f}% of magnetometer variance retained)")

    ecg_idx, eog_idx = [], []
    try:
        ecg_idx, _ = ica.find_bads_ecg(raw_ica, method="correlation",
                                       measure="correlation",
                                       threshold=cfg.ICA_ECG_THRESH,
                                       verbose=False)
    except Exception as exc:
        print(f"  ECG detection failed: {exc}")
    # Correlation rather than z-scored blink epochs: the reference here is a
    # synthetic channel built from magnetometers, and MNE's default route
    # requires discrete blink events to be detected on it first, which is
    # unreliable for a surrogate. Correlating the component time courses with
    # the surrogate directly avoids that step.
    try:
        eog_idx, eog_scores = ica.find_bads_eog(
            raw_ica, ch_name=["EOGasym", "EOGsym"], measure="correlation",
            threshold=cfg.ICA_EOG_CORR, verbose=False)
        sc = np.abs(np.atleast_2d(eog_scores))
        if not len(eog_idx) and sc.max() >= cfg.ICA_EOG_CORR_FLOOR:
            eog_idx = [int(np.unravel_index(np.argmax(sc), sc.shape)[1])]
            print(f"  no component above r = {cfg.ICA_EOG_CORR}; taking the "
                  f"strongest (r = {sc.max():.2f})")
        print(f"  ocular correlation: antisymmetric max r = {sc[0].max():.2f}, "
              f"symmetric max r = {sc[min(1, len(sc) - 1)].max():.2f}")
    except Exception as exc:
        print(f"  EOG detection failed: {exc}")

    exclude = sorted(set(map(int, ecg_idx)) | set(map(int, eog_idx)))
    ica.exclude = exclude
    var_frac = component_variance_fraction(ica, exclude)
    print(f"  excluded {exclude} "
          f"(ECG {list(map(int, ecg_idx))}, EOG {list(map(int, eog_idx))}); "
          f"{100 * var_frac:.1f}% of sensor-space variance removed")
    ica.save(OUT / f"run-{run}_desc-ica_ica.fif", overwrite=True, verbose=False)
    del raw_ica

    ica.apply(raw, verbose=False)
    raw.drop_channels(["EOGasym", "EOGsym"])
    if bads:
        raw.interpolate_bads(reset_bads=True, verbose=False)

    raw.save(OUT / f"run-{run}_desc-clean_raw.fif", overwrite=True, verbose=False)

    qc = dict(run=run, n_bad_channels=len(bads), bad_channels=list(bads),
              n_ica_components=int(ica.n_components_),
              ica_variance_retained=pca_var, ica_excluded=exclude,
              ica_ecg=list(map(int, ecg_idx)), ica_eog=list(map(int, eog_idx)),
              ica_variance_removed=var_frac,
              eog_surrogate_channels=eog_source,
              dev_head_t=np.array(raw.info["dev_head_t"]["trans"]).tolist(),
              reused=False)
    cfg.save_json(qc, qc_path)
    return raw, qc


# --------------------------------------------------------------------------
def main():
    elp, hsp, mrk_paths, dig_qc = prepare_digitization()

    epochs_list, qcs = [], []
    for run in cfg.RUNS:
        raw, qc = preprocess_run(run, elp, hsp, mrk_paths)
        events = mne.read_events(str(cfg.DERIV_DIR / "events" / f"run-{run}_events.eve"))
        ep = mne.Epochs(raw, events, event_id=cfg.EVENT_ID,
                        tmin=cfg.EPOCH_TMIN, tmax=cfg.EPOCH_TMAX,
                        baseline=cfg.BASELINE, picks="meg", preload=True,
                        reject=None, flat=cfg.FLAT, decim=cfg.DECIM,
                        verbose=False)
        ep.metadata = pd.DataFrame(dict(run=[run] * len(ep)))
        qc["n_epochs_raw"] = len(ep)
        print(f"  {len(ep)} epochs")
        epochs_list.append(ep)
        qcs.append(qc)
        del raw

    cfg.banner("Concatenating runs")
    epochs = mne.concatenate_epochs(epochs_list, verbose=False)
    del epochs_list
    print(f"  {len(epochs)} epochs, {epochs.info['sfreq']:.0f} Hz, "
          f"{epochs.times[0]:.3f} to {epochs.times[-1]:.3f} s")

    # ---- trial rejection --------------------------------------------------
    cfg.banner("Trial rejection")
    n_before = len(epochs)
    counts_before = {c: int(len(epochs[c])) for c in cfg.EVENT_ID}
    reject = None
    try:
        from autoreject import get_rejection_threshold

        # Global peak-to-peak threshold chosen by cross-validation
        # (Jas et al. 2017). The local variant of autoreject, which also
        # interpolates channels within trials, is not used here: its cost is
        # dominated by repeated interpolation over 207 channels and it brings
        # little benefit on a recording in which no channel was flagged as bad.
        # The threshold is estimated on a copy decimated to 250 Hz, which is
        # lossless for peak-to-peak amplitude given the 40 Hz low-pass.
        fit_epochs = epochs.copy().decimate(cfg.AR_FIT_DECIM, verbose=False)
        reject = get_rejection_threshold(fit_epochs, decim=1, ch_types="mag",
                                         random_state=cfg.RANDOM_SEED,
                                         cv=5, verbose=False)
        print(f"  cross-validated threshold: "
              f"{reject['mag'] * 1e15:.0f} fT peak-to-peak")
        epochs_clean = epochs.copy().drop_bad(reject=reject, verbose=False)
        rejection_method = (
            f"autoreject global threshold, cross-validated "
            f"(peak-to-peak {reject['mag'] * 1e15:.0f} fT)")
    except Exception as exc:
        print(f"  threshold estimation failed ({exc}); "
              f"using the configured fixed threshold")
        reject = cfg.REJECT
        epochs_clean = epochs.copy().drop_bad(reject=cfg.REJECT, verbose=False)
        rejection_method = (f"fixed peak-to-peak threshold "
                            f"{cfg.REJECT['mag'] * 1e15:.0f} fT")

    counts_after = {c: int(len(epochs_clean[c])) for c in cfg.EVENT_ID}
    print(f"  {rejection_method}")
    print(f"  retained {len(epochs_clean)}/{n_before} epochs "
          f"({100 * len(epochs_clean) / n_before:.1f}%)")
    for c in cfg.EVENT_ID:
        print(f"    {c:9s} {counts_after[c]:3d}/{counts_before[c]:3d}")

    epochs_clean.save(OUT / "task-avm_desc-clean_epo.fif", overwrite=True,
                      verbose=False)

    # ---- evoked -----------------------------------------------------------
    evokeds = []
    for c in cfg.EVENT_ID:
        ev = epochs_clean[c].average()
        ev.comment = c
        evokeds.append(ev)
    mne.write_evokeds(str(OUT / "task-avm_desc-clean_ave.fif"), evokeds,
                      overwrite=True, verbose=False)

    # ---- noise covariance -------------------------------------------------
    cfg.banner("Noise covariance (pre-stimulus baseline)")
    cov = mne.compute_covariance(epochs_clean, tmin=cfg.EPOCH_TMIN, tmax=0.0,
                                 method=cfg.COV_METHOD, rank="info", verbose=False)
    cov.save(OUT / "task-avm_desc-baseline_cov.fif", overwrite=True, verbose=False)
    print(f"  selected estimator: {cov.get('method', 'n/a')}, nfree = {cov['nfree']}")

    # ---- data covariance for the beamformer (whole epoch) -----------------
    dcov = mne.compute_covariance(epochs_clean, tmin=cfg.EPOCH_TMIN,
                                  tmax=cfg.EPOCH_TMAX, method="shrunk",
                                  rank="info", verbose=False)
    dcov.save(OUT / "task-avm_desc-data_cov.fif", overwrite=True, verbose=False)

    summary = dict(
        runs=qcs, n_epochs_before=n_before, n_epochs_after=int(len(epochs_clean)),
        counts_before=counts_before, counts_after=counts_after,
        rejection_method=rejection_method,
        rejection_threshold_T=float(reject["mag"]) if reject else None,
        cov_method=cov.get("method", None),
        cov_nfree=int(cov["nfree"]), sfreq=float(epochs_clean.info["sfreq"]),
        n_channels=int(len(mne.pick_types(epochs_clean.info, meg=True))),
        digitization=dig_qc,
    )
    cfg.save_json(summary, OUT / "preproc_qc.json")

    pd.DataFrame([
        dict(run=q["run"], n_bad_channels=q["n_bad_channels"],
             bad_channels=";".join(q["bad_channels"]) or "none",
             n_ica_components=q["n_ica_components"],
             n_ica_excluded=len(q["ica_excluded"]),
             ica_variance_removed_pct=100 * q["ica_variance_removed"],
             n_epochs=q["n_epochs_raw"])
        for q in qcs
    ]).to_csv(cfg.RESULTS_DIR / "table_preprocessing.csv", index=False)
    print("\nStage 02 complete.")


if __name__ == "__main__":
    main()
