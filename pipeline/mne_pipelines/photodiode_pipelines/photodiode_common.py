"""
Shared helpers for the MEG photodiode timing analysis, sub-photodiode-27-07-2026.

Both settings use identical edge definitions and identical statistics so the two
recordings are directly comparable.

Key concepts
------------
transition lag
    Time between the same physical transition appearing on two channels. Measured
    separately for rising (black -> white) and falling (white -> black) transitions,
    because the two are NOT equal in this setup.

pulse centre
    Midpoint between a rising edge and the following falling edge. If a channel's
    signal has the same shape going up and coming down, the pulse centre is
    invariant to the detection threshold, while the individual edges are not.
    Comparing pulse-centre lag against edge lag therefore separates genuine display
    latency from photodiode-threshold mismatch.

clipping
    If a channel saturates, the observed plateau is not the true plateau and a
    "50 percent of range" threshold is not 50 percent of the real signal. Detected
    and reported, because it invalidates cross-channel threshold comparisons.

Author: generated for Hadi Zaatiti, NYUAD MEG lab.
"""

from __future__ import annotations

import numpy as np

__all__ = [
    "detect_edges",
    "level_structure",
    "edge_report",
    "pair_edges",
    "pulse_centres",
    "pulse_widths",
    "count_glitches",
    "describe",
    "fmt_stats",
    "saturation_ratio",
    "duty_report",
]


# --------------------------------------------------------------------------- #
#  Edge detection
# --------------------------------------------------------------------------- #

def level_structure(x, band=0.10):
    """'two-level' or 'single-level', plus the fraction of time at rest.

    Deciding where to put an amplitude threshold requires knowing which kind of
    signal this is, and getting it wrong is the single easiest way to produce
    nonsense here:

      two-level    a DC-coupled square wave. Samples cluster at two well
                   separated levels, so the 1st and 99th percentiles ARE those
                   levels and a percentile-referenced threshold is correct.

      single-level an AC-coupled trace, or a channel carrying one rare pulse.
                   Samples sit at one resting level almost all the time. The
                   percentiles then land on the excursions, putting the
                   threshold right at the resting level, where noise crosses it
                   thousands of times. Reference the resting level instead.

    The discriminator is how much of the record sits near the median.
    """
    x = np.asarray(x, dtype=float)
    rng = x.max() - x.min()
    if rng <= 0:
        return "single-level", 1.0
    rest = float((np.abs(x - np.median(x)) < band * rng).mean())
    return ("single-level" if rest > 0.75 else "two-level"), rest


def detect_edges(x, fs, sign=+1, method="amplitude", frac=0.5,
                 jump=None, refractory=0.20, baseline_pct=1.0, baseline="auto"):
    """Return sample indices of transitions in `x`.

    The returned index is always the FIRST sample on the new level, for every
    method, so indices are comparable across channels and across methods.

    Parameters
    ----------
    x : 1-D array
    fs : float
        Sampling rate in Hz.
    sign : +1 or -1
        +1 finds rising transitions, -1 finds falling transitions.
    method : {"amplitude", "derivative"}
        "amplitude" crosses a fraction of the channel's own range. Correct for
        DC-coupled square waves.
        "derivative" thresholds the first difference. Required for AC-coupled
        data, where the exponential decay tail re-crosses any fixed amplitude
        threshold and creates spurious edges.
    frac : float
        For "amplitude": fraction of (max - min) above min. 0.5 = half height.
    jump : float or None
        For "derivative": minimum per-sample step. If None, set automatically to
        40 percent of the largest observed single-sample step, which cleanly
        separates real transitions from decay tails.
    refractory : float
        Minimum seconds between accepted edges. Suppresses threshold chatter.
    baseline_pct : float
        Percentile used to estimate the low level robustly.

    Returns
    -------
    idx : int array
    """
    x = np.asarray(x, dtype=float)

    if method == "amplitude":
        mode = baseline
        if mode == "auto":
            kind, _ = level_structure(x)
            mode = "median" if kind == "single-level" else "percentile"
        if mode == "median":
            # Resting level to peak, in whichever direction we are looking.
            lo = float(np.median(x))
            hi = x.max() if sign > 0 else x.min()
            thr = lo + frac * (hi - lo)
        else:
            lo = np.percentile(x, baseline_pct)
            hi = np.percentile(x, 100.0 - baseline_pct)
            thr = lo + frac * (hi - lo)
        above = (x > thr) if sign > 0 else (x < thr)
        cand = np.flatnonzero(above[1:] & ~above[:-1]) + 1

    elif method == "derivative":
        dx = sign * np.diff(x)
        if jump is None:
            jump = 0.40 * dx.max()
        cand = np.flatnonzero(dx > jump) + 1

    else:
        raise ValueError(f"unknown method {method!r}")

    # Refractory pass.
    if cand.size == 0:
        return cand.astype(int)
    keep = [cand[0]]
    for i in cand[1:]:
        if (i - keep[-1]) / fs > refractory:
            keep.append(i)
    return np.asarray(keep, dtype=int)


def edge_report(x, fs, label="", **kw):
    """Detect both polarities and return a small dict summary."""
    rise = detect_edges(x, fs, sign=+1, **kw)
    fall = detect_edges(x, fs, sign=-1, **kw)
    return {
        "label": label,
        "rise": rise,
        "fall": fall,
        "n_rise": rise.size,
        "n_fall": fall.size,
    }


# --------------------------------------------------------------------------- #
#  Pairing and derived quantities
# --------------------------------------------------------------------------- #

def pair_edges(a_idx, b_idx, fs, tol=0.100):
    """Nearest-neighbour pair a -> b. Returns (lag_ms, i_a, i_b, n_unpaired).

    Every `a` edge is matched to its nearest `b` edge if within `tol` seconds.
    Unpaired edges are counted and returned rather than silently dropped, so
    detection failures show up instead of biasing the mean.
    """
    a_idx = np.asarray(a_idx)
    b_idx = np.asarray(b_idx)
    if a_idx.size == 0 or b_idx.size == 0:
        return np.array([]), np.array([]), np.array([]), int(a_idx.size)

    lags, ia, ib = [], [], []
    n_unpaired = 0
    for i in a_idx:
        j = b_idx[np.argmin(np.abs(b_idx - i))]
        if abs(j - i) / fs <= tol:
            lags.append((j - i) / fs * 1000.0)
            ia.append(i)
            ib.append(j)
        else:
            n_unpaired += 1
    return np.asarray(lags), np.asarray(ia), np.asarray(ib), n_unpaired


def pulse_widths(rise, fall, fs, min_width=0.5):
    """Width of each pulse, pairing every rising edge with the NEXT falling edge
    at least `min_width` seconds later.

    Naive index pairing (fall[i] - rise[i]) silently produces garbage as soon as
    one channel emits a glitch pulse, because every later index is then offset by
    one. Searching forward for the next plausible falling edge is immune to that.
    """
    rise = np.asarray(rise)
    fall = np.asarray(fall)
    out = []
    for i in rise:
        later = fall[(fall - i) / fs > min_width]
        if later.size:
            out.append((later[0] - i) / fs * 1000.0)
    return np.asarray(out)


def count_glitches(x, fs, sign=+1, long_refractory=0.5, short_refractory=0.002, **kw):
    """Extra transitions beyond the one real transition per trial.

    A display that drops or duplicates a frame emits a brief spurious pulse. It
    is invisible to a detector with a long refractory (which is what makes those
    detectors robust) and shows up as the difference against a short-refractory
    pass.
    """
    long_ = detect_edges(x, fs, sign, refractory=long_refractory, **kw)
    short = detect_edges(x, fs, sign, refractory=short_refractory, **kw)
    return int(short.size - long_.size), short, long_


def pulse_centres(rise, fall, fs, expected_width=None, tol=0.25):
    """Midpoint of each rise->fall pulse, in samples.

    Threshold-invariant for symmetric pulse shapes, so comparing centre lag with
    edge lag isolates photodiode-threshold mismatch from real display latency.
    """
    rise = np.asarray(rise)
    fall = np.asarray(fall)
    if rise.size == 0 or fall.size == 0:
        return np.array([]), np.array([])

    centres, widths = [], []
    for r in rise:
        later = fall[fall > r]
        if later.size == 0:
            continue
        f = later[0]
        w = (f - r) / fs
        if expected_width is not None and abs(w - expected_width) > tol:
            continue
        centres.append(0.5 * (r + f))
        widths.append(w * 1000.0)
    return np.asarray(centres), np.asarray(widths)


# --------------------------------------------------------------------------- #
#  Diagnostics
# --------------------------------------------------------------------------- #

def saturation_ratio(x, top_frac=0.10):
    """How hard the channel is clipping at its top rail. 0 = clean, 1 = clipped.

    Counting samples near the maximum does NOT work for a square wave, which
    legitimately spends half its life on the plateau. The tell is that a clipped
    plateau is perfectly flat: nearly every plateau sample lands on the exact
    same ADC code. An unsaturated plateau carries noise and spreads over many
    codes.

    Returns (ratio, n_distinct_codes_on_plateau).
    """
    x = np.asarray(x, dtype=float)
    lo = np.percentile(x, 1.0)
    span = x.max() - lo
    if span <= 0:
        return 1.0, 1
    top = x[x > lo + (1.0 - top_frac) * span]
    if top.size == 0:
        return 0.0, 0
    at_max = np.isclose(top, x.max(), rtol=0, atol=1e-9).sum()
    return float(at_max / top.size), int(np.unique(top).size)


def duty_report(x, fs, label="", expected_width=None, tol=0.25, **kw):
    """Pulse-width statistics. Reveals threshold mismatch between channels.

    Two channels fed the same command must report the same pulse width. If they
    do not, their effective thresholds sit at different points on the luminance
    ramp, and their rising and falling lags are biased in opposite directions.
    """
    rise = detect_edges(x, fs, sign=+1, **kw)
    fall = detect_edges(x, fs, sign=-1, **kw)
    _, widths = pulse_centres(rise, fall, fs, expected_width=expected_width, tol=tol)
    sat, ncodes = saturation_ratio(x)
    return {
        "label": label,
        "n_pulses": int(widths.size),
        "width_mean_ms": float(np.mean(widths)) if widths.size else np.nan,
        "width_median_ms": float(np.median(widths)) if widths.size else np.nan,
        "width_sd_ms": float(np.std(widths, ddof=1)) if widths.size > 1 else np.nan,
        "saturation_ratio": sat,
        "n_plateau_codes": ncodes,
        "vmin": float(x.min()),
        "vmax": float(x.max()),
    }


# --------------------------------------------------------------------------- #
#  Statistics and formatting
# --------------------------------------------------------------------------- #

def describe(v, name=""):
    """Standard statistics block used for every reported quantity."""
    v = np.asarray(v, dtype=float)
    if v.size == 0:
        return {"name": name, "n": 0}
    q = np.percentile(v, [2.5, 25, 50, 75, 97.5])
    vals, counts = np.unique(np.round(v, 2), return_counts=True)
    return {
        "name": name,
        "n": int(v.size),
        "mean_ms": float(v.mean()),
        "sd_ms": float(v.std(ddof=1)) if v.size > 1 else np.nan,
        "sem_ms": float(v.std(ddof=1) / np.sqrt(v.size)) if v.size > 1 else np.nan,
        "median_ms": float(q[2]),
        "iqr_ms": float(q[3] - q[1]),
        "ci95_lo_ms": float(q[0]),
        "ci95_hi_ms": float(q[4]),
        "min_ms": float(v.min()),
        "max_ms": float(v.max()),
        "mode_ms": float(vals[np.argmax(counts)]),
        "mode_frac": float(counts.max() / v.size),
    }


def fmt_stats(d):
    if d.get("n", 0) == 0:
        return f"{d['name']:<34s} NO DATA"
    return (
        f"{d['name']:<34s} n={d['n']:5d}  mean {d['mean_ms']:+8.3f}  "
        f"sd {d['sd_ms']:6.3f}  sem {d['sem_ms']:5.3f}  median {d['median_ms']:+7.2f}  "
        f"[{d['ci95_lo_ms']:+.2f}, {d['ci95_hi_ms']:+.2f}]"
    )
