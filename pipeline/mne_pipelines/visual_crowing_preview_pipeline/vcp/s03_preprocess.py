"""Stage 03+04 - preprocessing and epoching (single in-memory pass).

Per subject:
  1. Load denoised .con with digitization (stage-01 helper), preload.
  2. Detect flat/noisy channels (robust variance criterion) -> info['bads'].
  3. Band-pass 0.1-40 Hz (evoked path). Fit ICA on a 1-40 Hz, 200 Hz copy.
  4. Auto-detect ECG components (CTPS) and ocular components via the two
     most anterior MEG sensors as EOG proxies. Apply ICA.
  5. Build preview-locked and target-locked epochs with full metadata,
     per-trial pre-preview baseline applied to target-locked epochs.
  6. Adaptive peak-to-peak rejection (median + k*MAD across epochs).
  7. Save epochs (250 Hz, fif) + ICA + QC json.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import mne

from .config import Cfg, load_manifest, subject_list, PREVIEW_CODES, EVENT_ID
from .s01_convert import load_raw_with_dig
from .utils import anterior_meg_channels, save_json


def find_bad_channels(raw, n_mad=8.0):
    """Flag channels whose broadband std is an extreme outlier or ~0."""
    picks = mne.pick_types(raw.info, meg=True)
    data = raw.get_data(picks=picks)
    sd = data.std(axis=1)
    med, mad = np.median(sd), np.median(np.abs(sd - np.median(sd))) + 1e-30
    hi = sd > med + n_mad * mad * 1.4826
    lo = sd < med * 1e-3
    names = [raw.ch_names[picks[i]] for i in np.where(hi | lo)[0]]
    return names


def fit_ica(raw_filt, cfg: Cfg, qc: dict):
    p = cfg.prep
    raw_ica = raw_filt.copy().filter(
        l_freq=p.get("ica_l_freq", 1.0), h_freq=None, picks="meg",
        verbose="ERROR")
    raw_ica.resample(p.get("ica_decim_sfreq", 200.0), verbose="ERROR")
    method = p.get("ica_method", "picard")
    try:
        ica = mne.preprocessing.ICA(
            n_components=int(p.get("ica_n_components", 30)),
            method=method, max_iter="auto", random_state=97)
        ica.fit(raw_ica, picks="meg", verbose="ERROR")
    except Exception:
        ica = mne.preprocessing.ICA(
            n_components=int(p.get("ica_n_components", 30)),
            method="fastica", max_iter="auto", random_state=97)
        ica.fit(raw_ica, picks="meg", verbose="ERROR")
        qc["ica_method_fallback"] = "fastica"

    exclude = []
    if p.get("ecg_detection", True):
        try:
            ecg_idx, ecg_scores = ica.find_bads_ecg(
                raw_ica, method="ctps", verbose="ERROR")
            exclude += ecg_idx
            qc["ica_ecg"] = ecg_idx
        except Exception as e:  # noqa: BLE001
            qc["ica_ecg_error"] = str(e)
    if p.get("eog_proxy", True):
        try:
            proxies = anterior_meg_channels(raw_ica.info, n=2)
            eog_all = []
            for ch in proxies:
                idx, _ = ica.find_bads_eog(raw_ica, ch_name=ch,
                                           verbose="ERROR")
                eog_all += idx
            eog_idx = sorted(set(eog_all))
            exclude += eog_idx
            qc["ica_eog_proxy_channels"] = proxies
            qc["ica_eog"] = eog_idx
        except Exception as e:  # noqa: BLE001
            qc["ica_eog_error"] = str(e)
    ica.exclude = sorted(set(exclude))
    qc["ica_excluded"] = ica.exclude
    return ica


def adaptive_reject(epochs, k=6.0):
    """Return P2P threshold (T) = median + k*MAD of epoch peak-to-peak."""
    data = epochs.get_data(picks="meg")
    p2p = data.max(axis=2) - data.min(axis=2)   # trials x channels
    per_trial = p2p.max(axis=1)
    med = np.median(per_trial)
    mad = np.median(np.abs(per_trial - med)) * 1.4826 + 1e-30
    return float(med + k * mad)


def run_subject(cfg: Cfg, sub: str, man, overwrite=False) -> dict:
    p, ec = cfg.prep, cfg.epochs_cfg
    qc = dict(subject=sub)

    out = cfg.subj_dir("epochs", sub)
    done_f = out / f"sub-{sub}_task-vcp_lock-target-epo.fif"
    if done_f.exists() and not overwrite:
        qc["status"] = "already_done"
        print(f"sub-{sub}: epochs exist, skipping")
        return qc

    ev_dir = cfg.deriv_root / "events" / f"sub-{sub}"
    ev_f = ev_dir / f"sub-{sub}_events.npy"
    if not ev_f.exists():
        qc["status"] = "events_missing"
        print(f"sub-{sub}: events not yet computed, skipping")
        return qc
    events = np.load(ev_f)
    md = pd.read_csv(ev_dir / f"sub-{sub}_metadata.tsv", sep="\t")

    raw, used = load_raw_with_dig(cfg, sub, man, preload=True)
    qc["dig"] = used["dig"]
    raw.pick(picks=["meg"])   # trigger info already extracted in stage 02

    raw.info["bads"] = find_bad_channels(raw)
    qc["bads"] = list(raw.info["bads"])

    raw.filter(l_freq=p.get("l_freq", 0.1), h_freq=p.get("h_freq", 40.0),
               picks="meg", verbose="ERROR")

    ica = fit_ica(raw, cfg, qc)
    ica.apply(raw, verbose="ERROR")

    if raw.info["bads"]:
        # without digitization the sphere fit fails; give an explicit origin
        origin = "auto" if raw.info.get("dig") else (0.0, 0.0, 0.04)
        raw.interpolate_bads(reset_bads=True, origin=origin,
                             verbose="ERROR")

    sf_new = p.get("resample_sfreq", 250.0)
    decim = int(round(raw.info["sfreq"] / sf_new))

    # -------------------- preview-locked --------------------
    prev_events = events[np.isin(events[:, 2], [1, 2, 3, 4])]
    n_prev = len(prev_events)
    keep = min(n_prev, len(md))
    md_prev = md.iloc[:keep].copy()
    prev_events = prev_events[:keep]

    ep_prev = mne.Epochs(
        raw, prev_events,
        event_id={k: v for k, v in EVENT_ID.items() if v in (1, 2, 3, 4)},
        tmin=ec["preview"]["tmin"], tmax=ec["preview"]["tmax"],
        baseline=tuple(ec["preview"]["baseline"]),
        metadata=md_prev, decim=decim, preload=True, verbose="ERROR")

    meg_type = raw.get_channel_types(
        picks=mne.pick_types(raw.info, meg=True))[0]  # 'mag' or 'grad' (KIT)
    thr = adaptive_reject(ep_prev, k=ec.get("reject_mad_mult", 6.0))
    ep_prev.drop_bad(reject={meg_type: thr}, verbose="ERROR")
    qc["preview_reject_T"] = thr
    qc["n_preview_epochs"] = len(ep_prev)

    # -------------------- target-locked --------------------
    # find target event for each retained preview trial
    tgt_events = []
    md_rows = []
    base_means = []
    sfreq = raw.info["sfreq"]
    bl_lo, bl_hi = ec["preview"]["baseline"]
    for _, r in md.iterrows():
        if r.get("s_target", -1) and r["s_target"] > 0:
            tgt_events.append([int(r["s_target"]), 0, EVENT_ID["target"]])
            md_rows.append(r)
            # per-trial baseline from pre-preview window
            s0 = int(r["s_preview"] + bl_lo * sfreq)
            s1 = int(r["s_preview"] + bl_hi * sfreq)
            seg = raw._data[:, max(s0, 0):max(s1, 1)]
            base_means.append(seg.mean(axis=1))
    tgt_events = np.array(tgt_events, dtype=int)
    md_tgt = pd.DataFrame(md_rows).reset_index(drop=True)

    ep_tgt = mne.Epochs(
        raw, tgt_events, event_id={"target": EVENT_ID["target"]},
        tmin=ec["target"]["tmin"], tmax=ec["target"]["tmax"],
        baseline=None, metadata=md_tgt, decim=decim, preload=True,
        verbose="ERROR")
    # apply per-trial pre-preview baseline
    sel = ep_tgt.selection  # indices into tgt_events after drops
    B = np.stack([base_means[i] for i in sel])          # trials x chans
    ep_tgt._data -= B[:, :, np.newaxis]

    thr_t = adaptive_reject(ep_tgt, k=ec.get("reject_mad_mult", 6.0))
    ep_tgt.drop_bad(reject={meg_type: thr_t}, verbose="ERROR")
    qc["target_reject_T"] = thr_t
    qc["n_target_epochs"] = len(ep_tgt)

    ep_prev.save(out / f"sub-{sub}_task-vcp_lock-preview-epo.fif",
                 overwrite=True)
    ep_tgt.save(out / f"sub-{sub}_task-vcp_lock-target-epo.fif",
                overwrite=True)
    ica.save(cfg.subj_dir("ica", sub) / f"sub-{sub}-ica.fif", overwrite=True)
    save_json(out / f"sub-{sub}_preproc_qc.json", qc)
    print(f"sub-{sub}: {qc['n_preview_epochs']} preview / "
          f"{qc['n_target_epochs']} target epochs; bads={qc['bads']}; "
          f"ICA excl={qc.get('ica_excluded')}")
    return qc


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man)
    results = []
    for sub in subs:
        try:
            results.append(run_subject(cfg, sub, man))
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            results.append(dict(subject=sub, error=str(e)))
    pd.DataFrame(results).to_csv(
        cfg.deriv_root / "epochs" / "preproc_qc_summary.csv", index=False)


if __name__ == "__main__":
    main()
