"""Shared helpers: pulse detection (adapted from the lab's
kit_general_pipelines/utilities.py, credit: NeuroWaves lab), trigger-log
parsing, laser point-file handling, misc IO."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------
# Pulse detection on a single analog trigger channel
# (verbatim logic from the lab's utilities.detect_pulses_on_channel)
# ---------------------------------------------------------------------
def detect_pulses_on_channel(raw, ch_name, **kw):
    import mne
    pick = mne.pick_channels(raw.ch_names, [ch_name])
    if len(pick) == 0:
        raise ValueError(f"Channel '{ch_name}' not found in raw.")
    x = raw.get_data(picks=pick, reject_by_annotation="omit")[0]
    return detect_pulses_array(x, raw.info["sfreq"], **kw)


def detect_pulses_array(x, sfreq, absolute_floor=0.3, mad_mult=12.0,
                        hysteresis_frac=0.8, min_width_ms=3.0,
                        min_distance_ms=6.0, baseline_s=(0.0, 10.0),
                        baseline_q=0.7, min_baseline_n=256):
    min_width_samp = max(1, int(round((min_width_ms / 1000.0) * sfreq)))
    min_distance_samp = max(1, int(round((min_distance_ms / 1000.0) * sfreq)))

    if baseline_s is not None:
        start = max(0, int(round(baseline_s[0] * sfreq)))
        stop = min(len(x), int(round(baseline_s[1] * sfreq)))
        xb = x[start:stop] if stop > start else x
    else:
        xb = x

    ax = np.abs(xb)
    if ax.size == 0:
        raise RuntimeError("Empty data segment for threshold estimation.")
    q = min(0.99, max(0.01, float(baseline_q)))
    qv = np.quantile(ax, q)
    pool = ax[ax <= qv]
    if pool.size < min_baseline_n:
        pool = ax[ax <= np.quantile(ax, 0.9)]
        if pool.size < min_baseline_n:
            pool = ax
    med = np.median(pool)
    mad = np.median(np.abs(pool - med)) + 1e-12
    thr_hi = max(absolute_floor, med + mad_mult * mad)
    thr_lo = hysteresis_frac * thr_hi

    pulses, metrics = [], []
    i, n, last_accept = 1, x.size, -10**9
    while i < n:
        if x[i - 1] < thr_hi <= x[i]:
            start_i = i
            while i < n and x[i] >= thr_lo:
                i += 1
            end_i = i
            width = end_i - start_i
            if width >= min_width_samp and (start_i - last_accept) >= min_distance_samp:
                pulses.append(start_i)
                last_accept = start_i
                seg = np.abs(x[start_i:end_i]) if end_i > start_i else np.empty(0)
                metrics.append({
                    "start": int(start_i), "end": int(end_i),
                    "width_samp": int(width),
                    "width_ms": float(width / sfreq * 1000.0),
                    "amp_max": float(np.max(seg)) if seg.size else 0.0,
                    "amp_mean": float(np.mean(seg)) if seg.size else 0.0,
                })
        else:
            i += 1
    return np.asarray(pulses, dtype=int), float(thr_hi), float(thr_lo), metrics


# ---------------------------------------------------------------------
# Trigger-log parsing (current task version: header
# Trial\tChannel\tCondition\tTime\tImageName\tCrowding\tMessage)
# ---------------------------------------------------------------------
IMG_RE = re.compile(r"Img_(\d+)_con(\d+)_crwd(\d+)", re.IGNORECASE)


def parse_trigger_log(path: str | Path) -> dict:
    """Parse a CP_main trigger log into per-event rows and per-trial table.

    Returns dict with:
      header_style : 'crowding' (new code) or 'conditionlabel' (old code)
      events       : DataFrame of all rows
      trials       : DataFrame, one row per Preview event (trial order), with
                     trial, image_index, connection, crowding, t_preview,
                     t_cue, t_saccade, t_target, t_question(end proxy)
    """
    path = Path(path)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines:
        raise ValueError(f"Empty trigger log: {path}")
    header = lines[0].strip().split("\t")
    style = "crowding" if "Crowding" in header else "conditionlabel"

    rows = []
    for ln in lines[1:]:
        parts = ln.rstrip("\n").split("\t")
        if len(parts) < 7:
            continue
        rows.append(dict(trial=parts[0], channel=parts[1], event=parts[2],
                         time=parts[3], image=parts[4], crowd=parts[5],
                         msg=parts[6]))
    ev = pd.DataFrame(rows)
    if ev.empty:
        raise ValueError(f"No parseable rows in {path}")
    ev["time"] = pd.to_numeric(ev["time"], errors="coerce")

    trials = []
    cur = None
    for _, r in ev.iterrows():
        if r["event"] == "Preview Image":
            m = IMG_RE.search(str(r["image"]))
            if cur is not None:
                trials.append(cur)
            cur = dict(
                trial=pd.to_numeric(r["trial"], errors="coerce"),
                image_index=int(m.group(1)) if m else np.nan,
                connection=int(m.group(2)) if m else np.nan,
                crowding=int(m.group(3)) if m else np.nan,
                t_preview=r["time"], t_cue=np.nan, t_saccade=np.nan,
                t_target=np.nan, t_question=np.nan, t_end=np.nan)
        elif cur is not None:
            if r["event"] == "Cue":
                cur["t_cue"] = r["time"]
            elif r["event"] == "Saccade":
                cur["t_saccade"] = r["time"]
            elif r["event"] == "Target Image":
                cur["t_target"] = r["time"]
            elif r["event"] == "Question Image":
                cur["t_question"] = r["time"]
            elif r["event"] in ("EndTrial", "Start Trial"):
                if np.isnan(cur.get("t_end", np.nan)):
                    cur["t_end"] = r["time"]
    if cur is not None:
        trials.append(cur)
    tr = pd.DataFrame(trials).reset_index(drop=True)
    return dict(header_style=style, events=ev, trials=tr)


# ---------------------------------------------------------------------
# Laser digitization files (NYUAD convention)
# stylus points file: 3 header lines, >=6 cols; keep first 3 cols
# point order: NAS, LT, RT, LPA, RPA, CF, LF, RF  (8 points)
# ---------------------------------------------------------------------
def write_edited_points(points_path: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / (Path(points_path).stem + "_edited.txt")
    df = pd.read_csv(points_path, sep=r"\s+", skiprows=3, header=None,
                     engine="python")
    if df.shape[1] >= 6:
        df = df.drop(df.columns[[3, 4, 5]], axis=1)
    df.to_csv(out_path, sep=" ", index=False, header=False)
    return out_path


# ---------------------------------------------------------------------
# Sequence alignment: match MEG preview-code sequence to log/expTable
# sequence, tolerating occasional missing/extra events.
# ---------------------------------------------------------------------
def align_sequences(a: list[int], b: list[int]) -> list[tuple]:
    """LCS-style alignment of two integer sequences.
    Returns list of (ia, ib) matched index pairs (both increasing)."""
    na, nb = len(a), len(b)
    # dynamic programme
    dp = np.zeros((na + 1, nb + 1), dtype=np.int32)
    for i in range(na - 1, -1, -1):
        for j in range(nb - 1, -1, -1):
            if a[i] == b[j]:
                dp[i, j] = dp[i + 1, j + 1] + 1
            else:
                dp[i, j] = max(dp[i + 1, j], dp[i, j + 1])
    pairs = []
    i = j = 0
    while i < na and j < nb:
        if a[i] == b[j]:
            pairs.append((i, j))
            i += 1
            j += 1
        elif dp[i + 1, j] >= dp[i, j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def save_json(path: Path, obj: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, default=str)


def anterior_meg_channels(info, n=2) -> list[str]:
    """Return the n most anterior MEG sensors (head frame, +y anterior),
    used as EOG proxies for ICA component detection."""
    import mne
    picks = mne.pick_types(info, meg=True)
    names, ys = [], []
    for pi in picks:
        loc = info["chs"][pi]["loc"][:3]
        if np.allclose(loc, 0):
            continue
        names.append(info["ch_names"][pi])
        ys.append(loc[1])
    order = np.argsort(ys)[::-1]
    return [names[i] for i in order[:n]]
