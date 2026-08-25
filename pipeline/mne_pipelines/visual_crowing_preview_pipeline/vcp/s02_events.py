"""Stage 02 - trigger extraction and trial-metadata construction.

For each subject:
  1. Detect pulses on MISC 001..008 (KIT 224..231) of the denoised .con.
  2. Parse the Psychtoolbox trigger log -> per-trial (image, connection,
     crowding) in presentation order.
  3. Load the converted expTable CSV (if available) -> side, questionType,
     response, correctness, timing columns.
  4. Align the three sources on the crowding-code sequence (LCS alignment,
     exact-match expected) and build:
       - events array (MNE format) with composite codes
       - metadata.tsv: one row per PREVIEW event with all trial variables
  5. Write QC json (counts per channel, alignment status).

Alignment logic: MEG preview pulses (channels 226-229) give the crowding
sequence as presented. The trigger log's Preview rows carry image name ->
(image_index, connection, crowding). The expTable rows are in presentation
order too. All three sequences must agree; mismatches are resolved by LCS
and reported.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import mne

from .config import (Cfg, load_manifest, subject_list, TRIG_MNE, KIT_FROM_MNE,
                     CH_PREVIEW, CH_FIXATION, CH_TARGET, CH_QUESTION,
                     EVENT_ID, PREVIEW_CODES)
from .utils import detect_pulses_array, parse_trigger_log, \
    align_sequences, save_json


def detect_all_pulses(raw) -> pd.DataFrame:
    """Single-pass read of all trigger channels, then per-channel detection."""
    chans = [ch for ch in TRIG_MNE if ch in raw.ch_names]
    picks = mne.pick_channels(raw.ch_names, chans, ordered=True)
    data = raw.get_data(picks=picks)          # one file scan
    sfreq = raw.info["sfreq"]
    rows = []
    for ch, x in zip(chans, data):
        pulses, thr_hi, thr_lo, metrics = detect_pulses_array(x, sfreq)
        kit = KIT_FROM_MNE[ch]
        for m in metrics:
            rows.append(dict(sample=m["start"], kit_ch=kit,
                             width_ms=m["width_ms"], amp=m["amp_max"]))
    df = pd.DataFrame(rows).sort_values("sample").reset_index(drop=True)
    return df


def build_trials_from_pulses(pulses: pd.DataFrame, sfreq: float,
                             n_expected: int) -> pd.DataFrame:
    """Group pulses into trials keyed on preview events."""
    prev = pulses[pulses.kit_ch.isin(CH_PREVIEW)].reset_index(drop=True)
    fix = pulses[pulses.kit_ch == CH_FIXATION]["sample"].to_numpy()
    tgt = pulses[pulses.kit_ch == CH_TARGET]["sample"].to_numpy()
    qst = pulses[pulses.kit_ch == CH_QUESTION]["sample"].to_numpy()

    rows = []
    for i, r in prev.iterrows():
        s = r["sample"]
        nxt = prev["sample"].iloc[i + 1] if i + 1 < len(prev) else np.inf
        f_prior = fix[(fix < s) & (fix > s - 10 * sfreq)]
        t_next = tgt[(tgt > s) & (tgt < min(nxt, s + 20 * sfreq))]
        q_next = qst[(qst > s) & (qst < min(nxt, s + 30 * sfreq))]
        rows.append(dict(
            meg_trial=i + 1,
            crowding=CH_PREVIEW[int(r["kit_ch"])],
            s_fix=int(f_prior[-1]) if f_prior.size else -1,
            s_preview=int(s),
            s_target=int(t_next[0]) if t_next.size else -1,
            s_question=int(q_next[0]) if q_next.size else -1,
        ))
    tr = pd.DataFrame(rows)
    tr["preview_to_target_ms"] = np.where(
        tr.s_target > 0, (tr.s_target - tr.s_preview) / sfreq * 1000, np.nan)
    return tr


def recover_trials_by_log_regression(pulses: pd.DataFrame, log: dict,
                                     sfreq: float, qc: dict) -> pd.DataFrame:
    """Recover trials when trigger lines were merged/miswired (sub-015):
    all pulses exist at correct times but on wrong/merged channels.

    Fits sample = a + b * log_time by (1) anchoring the experiment-start
    pulse (first pulse overall) to the log's 'Start Experiment' time and
    (2) iteratively matching the 320 log preview times to nearest pulses.
    Then assigns preview/target/question samples from matched pulses and
    takes crowding/connection from the log.
    """
    samples = pulses["sample"].to_numpy().astype(float)
    ev = log["events"]
    t0_log = float(ev.loc[ev.event == "Start Experiment", "time"].iloc[0])
    lt = log["trials"].dropna(subset=["t_preview"]).reset_index(drop=True)

    # --- initialization: offset histogram (the log's Start line precedes a
    # variable KbWait, so the first pulse is NOT a valid anchor) ---
    tprev = (lt["t_preview"].to_numpy() - t0_log) * sfreq
    diffs = (samples[None, :] - tprev[:, None]).ravel()
    lo, hi = np.percentile(diffs, [0, 100])
    bins = np.arange(lo, hi + 100, 0.1 * sfreq)      # 100 ms bins
    h, edges = np.histogram(diffs, bins=bins)
    a = float(edges[np.argmax(h)] + 0.05 * sfreq)
    b = sfreq

    # pooled log event times of all pulse-emitting types
    t_all = []
    for col in ("t_preview", "t_target", "t_question"):
        if col in lt:
            t_all.append(lt[col].to_numpy())
    t_all = np.concatenate([t[~pd.isna(t)] for t in t_all]) - t0_log

    def nearest(pred):
        i = np.clip(np.searchsorted(samples, pred), 1, len(samples) - 1)
        j = np.where(np.abs(samples[i] - pred) <
                     np.abs(samples[i - 1] - pred), i, i - 1)
        return samples[j]

    # iterative refit on ALL matchable events with shrinking gates
    gates_ms = [100, 60, 40, 25, 15, 12, 10, 10]
    ok = np.zeros(len(t_all), bool)
    err = np.zeros(len(t_all))
    for gate in gates_ms:
        pred = a + b * t_all
        matched = nearest(pred)
        err = matched - pred
        ok = np.abs(err) < gate / 1000 * sfreq
        if ok.sum() < 10:
            break
        b, a = np.polyfit(t_all[ok], matched[ok], 1)
    qc["recovery_fit"] = dict(a=float(a), b=float(b),
                              n_matched=int(ok.sum()),
                              n_candidates=int(len(t_all)),
                              resid_ms_med=float(np.median(
                                  np.abs(err[ok])) / sfreq * 1000))

    n_synth = {"preview": 0, "target": 0, "question": 0}

    def sample_for(t, kind):
        """Matched pulse if one is within 12 ms, else the regressed
        prediction itself (display-timing accuracy)."""
        if pd.isna(t):
            return -1
        pred = a + b * (t - t0_log)
        s = nearest(np.array([pred]))[0]
        if abs(s - pred) < 0.012 * sfreq:
            return int(s)
        n_synth[kind] += 1
        return int(round(pred))

    rows = []
    for k, r in lt.iterrows():
        sp = sample_for(r["t_preview"], "preview")
        if sp < 0:
            continue
        rows.append(dict(
            meg_trial=k + 1, crowding=int(r["crowding"]),
            s_fix=-1, s_preview=sp,
            s_target=sample_for(r.get("t_target"), "target"),
            s_question=sample_for(r.get("t_question"), "question"),
        ))
    qc["recovery_synthesized"] = n_synth
    tr = pd.DataFrame(rows)
    tr["preview_to_target_ms"] = np.where(
        tr.s_target > 0, (tr.s_target - tr.s_preview) / sfreq * 1000, np.nan)
    qc["recovery_n_trials"] = int(len(tr))
    qc["recovery_n_targets"] = int((tr.s_target > 0).sum())
    return tr


def merge_sources(meg_tr: pd.DataFrame, log: dict | None,
                  beh: pd.DataFrame | None, qc: dict) -> pd.DataFrame:
    md = meg_tr.copy()
    if "image_index" not in md.columns:
        md["image_index"] = np.nan
    if "connection" not in md.columns:
        md["connection"] = np.nan

    # --- attach connectedness/image from trigger log ---
    if log is not None and len(log["trials"]):
        lt = log["trials"]
        a = md["crowding"].astype(int).tolist()
        b = lt["crowding"].astype("Int64").fillna(-1).astype(int).tolist()
        pairs = align_sequences(a, b)
        qc["log_align"] = dict(n_meg=len(a), n_log=len(b), n_match=len(pairs))
        frac = len(pairs) / max(len(a), len(b)) if max(len(a), len(b)) else 0
        if frac < 0.98:
            qc["log_align_rejected"] = (
                f"only {frac:.1%} of trials align - log belongs to a "
                f"different session? Connection NOT assigned from log.")
            pairs = []
        for ia, ib in pairs:
            md.loc[ia, "image_index"] = lt.loc[ib, "image_index"]
            md.loc[ia, "connection"] = lt.loc[ib, "connection"]
            md.loc[ia, "log_t_preview"] = lt.loc[ib, "t_preview"]
            md.loc[ia, "log_t_cue"] = lt.loc[ib, "t_cue"]
            md.loc[ia, "log_t_saccade"] = lt.loc[ib, "t_saccade"]
            md.loc[ia, "log_t_target"] = lt.loc[ib, "t_target"]

    # --- attach behavior from expTable ---
    if beh is not None and len(beh):
        beh = beh.reset_index(drop=True)
        a = md["crowding"].astype(int).tolist()
        b = beh["crowding"].astype(int).tolist()
        # sanity: also require connection match when available from log
        pairs = align_sequences(a, b)
        qc["beh_align"] = dict(n_meg=len(a), n_beh=len(b), n_match=len(pairs))
        frac = len(pairs) / max(len(a), len(b)) if max(len(a), len(b)) else 0
        if frac < 0.98:
            qc["beh_align_rejected"] = (
                f"only {frac:.1%} of trials align - expTable belongs to a "
                f"different session? Behavior NOT attached.")
            pairs = []
        cols = dict(side="side", questionType="questionType",
                    response="response", correctness="correctness",
                    imageIndex="beh_image_index", connection="beh_connection",
                    fixDuration="fixDuration",
                    previewOnsetTime="bt_preview",
                    saccadeOnsetTime="bt_saccade",
                    targetOnsetTime="bt_target",
                    questionOnsetTime="bt_question",
                    responseOnsetTime="bt_response",
                    realFixConfirmTime="bt_fixconfirm")
        for ia, ib in pairs:
            for src, dst in cols.items():
                if src in beh.columns:
                    md.loc[ia, dst] = beh.loc[ib, src]
        # cross-check connection from log vs expTable
        both = md.dropna(subset=["connection", "beh_connection"]) \
            if "beh_connection" in md.columns else pd.DataFrame()
        if len(both):
            agree = (both.connection == both.beh_connection).mean()
            qc["connection_agreement_log_vs_mat"] = float(agree)
        if "beh_connection" in md.columns:
            md["connection"] = md["connection"].fillna(md["beh_connection"])
        if "beh_image_index" in md.columns:
            md["image_index"] = md["image_index"].fillna(md["beh_image_index"])

    # derived behavioral measures
    if "log_t_saccade" in md.columns and "log_t_cue" in md.columns:
        md["saccade_latency_ms"] = (md.log_t_saccade - md.log_t_cue) * 1000
    elif "bt_saccade" in md.columns:
        md["saccade_latency_ms"] = (md.bt_saccade -
                                    (md.bt_fixconfirm + 0.5)) * 1000
    if "bt_target" in md.columns:
        md["preview_duration_ms"] = (md.bt_target - md.bt_preview) * 1000
    else:
        md["preview_duration_ms"] = md["preview_to_target_ms"]
    if "bt_response" in md.columns:
        md["rt_ms"] = (md.bt_response - md.bt_question) * 1000
    return md


def run_subject(cfg: Cfg, sub: str, man) -> dict:
    row = man.loc[sub]
    con = row.con_denoised or row.con_raw
    if not isinstance(con, str) or not con:
        return dict(subject=sub, status="no_con")
    raw = mne.io.read_raw_kit(con, preload=False, verbose="ERROR")
    sfreq = raw.info["sfreq"]

    qc = dict(subject=sub, con=con, sfreq=sfreq,
              duration_min=raw.times[-1] / 60)

    pulses = detect_all_pulses(raw)
    qc["pulse_counts"] = pulses.groupby("kit_ch").size().to_dict()

    log = None
    if isinstance(row.trigger_log, str) and row.trigger_log:
        try:
            log = parse_trigger_log(row.trigger_log)
            qc["log_style"] = log["header_style"]
            qc["n_log_trials"] = int(len(log["trials"]))
        except Exception as e:  # noqa: BLE001
            qc["log_error"] = str(e)

    ov = cfg.overrides.get(sub, {}) or cfg.overrides.get(str(int(sub)), {})
    if ov.get("trigger_recovery") and log is not None:
        # miswired/merged trigger lines: rebuild trials from log-time
        # regression onto pooled pulse times (see AUDIT_REPORT, sub-015)
        qc["trigger_recovery"] = "log_time_regression"
        meg_tr = recover_trials_by_log_regression(pulses, log, sfreq, qc)
        # crowding/connection already known per trial from the log; suppress
        # the standard log alignment (it would re-align identical info)
        meg_tr["image_index"] = log["trials"]["image_index"].iloc[
            :len(meg_tr)].to_numpy()
        meg_tr["connection"] = log["trials"]["connection"].iloc[
            :len(meg_tr)].to_numpy()
    else:
        meg_tr = build_trials_from_pulses(pulses, sfreq,
                                          cfg.n_trials_expected)
    qc["n_preview_events"] = int(len(meg_tr))
    qc["n_target_events"] = int((meg_tr.s_target > 0).sum())

    beh = None
    beh_csv = cfg.deriv_root / "behav" / f"sub-{sub}_expTable.csv"
    if beh_csv.exists():
        beh = pd.read_csv(beh_csv)
        # response recoding for swapped-button subjects
        if sub in [s.zfill(3) for s in
                   (cfg.subjects_cfg.get("response_swapped") or [])]:
            if "response" in beh.columns:
                beh["response"] = beh["response"].map({8: 9, 9: 8})
                if "correctness" in beh.columns:
                    beh["correctness"] = 1 - beh["correctness"]
                qc["response_recoded"] = True
        qc["n_beh_trials"] = int(len(beh))

    md = merge_sources(meg_tr, log, beh, qc)

    # ---------- build MNE events ----------
    ev_rows = []
    for _, r in md.iterrows():
        ev_rows.append([r.s_preview, 0, int(r.crowding)])
        if r.s_target > 0:
            ev_rows.append([r.s_target, 0, EVENT_ID["target"]])
        if r.s_fix > 0:
            ev_rows.append([r.s_fix, 0, EVENT_ID["fixation"]])
        if r.s_question > 0:
            ev_rows.append([r.s_question, 0, EVENT_ID["question"]])
    events = np.array(sorted(ev_rows, key=lambda x: x[0]), dtype=int)
    # de-duplicate identical samples (fix pulse tail overlaps)
    _, uniq = np.unique(events[:, 0], return_index=True)
    events = events[np.sort(uniq)]

    out = cfg.subj_dir("events", sub)
    np.save(out / f"sub-{sub}_events.npy", events)
    md.insert(0, "subject", sub)
    md.to_csv(out / f"sub-{sub}_metadata.tsv", sep="\t", index=False)
    save_json(out / f"sub-{sub}_qc.json", qc)

    ok = (qc.get("n_preview_events", 0) >= 0.9 * cfg.n_trials_expected)
    qc["status"] = "ok" if ok else "check"
    print(f"sub-{sub}: {qc['n_preview_events']} previews, "
          f"{qc['n_target_events']} targets, status={qc['status']}")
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
            print(f"sub-{sub}: ERROR {e}")
            results.append(dict(subject=sub, status=f"error: {e}"))
    pd.DataFrame(results).to_csv(
        cfg.deriv_root / "events" / "events_qc_summary.csv", index=False)


if __name__ == "__main__":
    main()
