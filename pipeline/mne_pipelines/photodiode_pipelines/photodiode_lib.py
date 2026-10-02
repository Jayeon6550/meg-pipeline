"""
photodiode_lib.py
Shared helpers for the MEG photodiode / trigger timing analysis.

Two recordings, sub-photodiode_01.con and _02.con, each 1000 trials of a 1 s
white / 1 s black patch driven by PsychToolbox pixel mode through a VPixx
DataPixx. A two-channel photodiode box (one LOW sensitivity channel, one HIGH
sensitivity channel) reads the stimulus monitor and the projector; the two
screens are swapped between the box channels across the two recordings.

Channel map (MEG / KIT channel numbers = MNE picks):
    224  trigger  (MISC 001)
    232  photodiode box CH2, HIGH sensitivity  (MISC 009)
    233  photodiode box CH1, LOW  sensitivity  (MISC 010)

    _01 : 232 = stimulus monitor (HIGH),  233 = projector (LOW)
    _02 : 232 = projector (HIGH),         233 = stimulus monitor (LOW)

Key empirical finding driving the method: the HIGH-sensitivity channel resolves
sub-frame flicker (the DLP projector's pulse train, the LCD's backlight
structure) and is therefore a poor onset detector, with several ms of jitter and
a late bias. The LOW-sensitivity channel gives clean single-sample onsets for
both screens. So the LOW channel is used for every reported number; the swap is
what lets one clean LOW channel measure both screens.
"""
from __future__ import annotations
import numpy as np

TRIG, HIGH, LOW = "ch224", "ch232", "ch233"


# --------------------------------------------------------------------------- #
#  Loading
# --------------------------------------------------------------------------- #
def load_con_channels(con_path, picks=(224, 232, 233), block=500000):
    """Stream a KIT .con and return {'sfreq','n','ch224','ch232','ch233'}.

    Reads in blocks so the multi-GB file never fully enters RAM.
    """
    import mne
    raw = mne.io.read_raw_kit(con_path, preload=False, verbose="error")
    sf = raw.info["sfreq"]
    n = raw.n_times
    types = raw.get_channel_types()
    misc = [i for i, t in enumerate(types) if t in ("misc", "stim")]
    out = {"sfreq": sf, "n": n}
    buf = {p: np.empty(n, np.float32) for p in picks}
    for s in range(0, n, block):
        e = min(s + block, n)
        d = raw.get_data(picks=misc, start=s, stop=e)
        for p in picks:
            buf[p][s:e] = d[misc.index(p)].astype(np.float32)
    for p in picks:
        out[f"ch{p}"] = buf[p]
    return out


# --------------------------------------------------------------------------- #
#  Edge detection
# --------------------------------------------------------------------------- #
def rising_edges(x, sf, frac=0.5, refractory_s=0.5):
    """First sample of each low->high crossing at `frac` of the signal range.

    Threshold referenced to the 1st/99th percentile so a stray spike cannot move
    it. Correct for clean square waves (both LOW-sensitivity channels, and the
    HIGH-sensitivity LCD) and for the TTL trigger.
    """
    x = np.asarray(x, float)
    lo, hi = np.percentile(x, [1, 99])
    thr = lo + frac * (hi - lo)
    above = x > thr
    cand = np.flatnonzero(above[1:] & ~above[:-1]) + 1
    return _refractory(cand, sf, refractory_s)


def envelope_onsets(x, sf, frac=0.5, close_ms=40.0, refractory_s=0.5):
    """Block onsets for a pulse-train channel (the HIGH-sensitivity projector).

    The DLP projector on the high-sensitivity channel is not a boxcar; during
    the 1 s white window it is a dense train of ~1-4 ms pulses. Detecting each
    pulse as an edge would give thousands of spurious events. Instead the pulse
    train is morphologically CLOSED (gaps up to `close_ms` filled) so the whole
    white window becomes one block, and the block's leading edge -- the first
    pulse, i.e. the first projector photons -- is returned.

    Provided for completeness and cross-checking. The reported numbers do not
    rely on it, because the low-sensitivity channel measures the projector
    cleanly in the other recording.
    """
    x = np.asarray(x, float)
    lo, hi = np.percentile(x, [1, 99])
    thr = lo + frac * (hi - lo)
    hot = x > thr
    w = max(1, int(close_ms / 1000.0 * sf))
    from numpy.lib.stride_tricks import sliding_window_view as swv
    dil = swv(np.pad(hot, w), 2 * w + 1).any(1)
    ero = swv(np.pad(dil, w, constant_values=True), 2 * w + 1).all(1)
    cand = np.flatnonzero(ero[1:] & ~ero[:-1]) + 1
    return _refractory(cand, sf, refractory_s)


def _refractory(cand, sf, refractory_s):
    if cand.size == 0:
        return cand.astype(int)
    keep = [cand[0]]
    for i in cand[1:]:
        if (i - keep[-1]) / sf > refractory_s:
            keep.append(i)
    return np.asarray(keep, int)


# --------------------------------------------------------------------------- #
#  Pairing + statistics
# --------------------------------------------------------------------------- #
def pair_lag_ms(a_idx, b_idx, sf, tol_s=0.15):
    """Nearest-neighbour lag b-a in ms for each a within tol_s. Drops unmatched."""
    a_idx, b_idx = np.asarray(a_idx), np.asarray(b_idx)
    if a_idx.size == 0 or b_idx.size == 0:
        return np.array([])
    out = []
    for i in a_idx:
        j = b_idx[np.argmin(np.abs(b_idx - i))]
        if abs(j - i) / sf <= tol_s:
            out.append((j - i) / sf * 1000.0)
    return np.asarray(out)


def describe(v, name=""):
    v = np.asarray(v, float)
    if v.size == 0:
        return {"name": name, "n": 0}
    return {
        "name": name, "n": int(v.size),
        "mean_ms": float(v.mean()),
        "sd_ms": float(v.std(ddof=1)) if v.size > 1 else float("nan"),
        "sem_ms": float(v.std(ddof=1) / np.sqrt(v.size)) if v.size > 1 else float("nan"),
        "median_ms": float(np.median(v)),
        "min_ms": float(v.min()), "max_ms": float(v.max()),
    }


def fmt(d):
    if d.get("n", 0) == 0:
        return f"{d['name']:<32s} NO DATA"
    return (f"{d['name']:<32s} n={d['n']:4d}  mean {d['mean_ms']:+7.3f}  "
            f"sd {d['sd_ms']:5.3f}  sem {d['sem_ms']:5.3f}  median {d['median_ms']:+6.1f}")
