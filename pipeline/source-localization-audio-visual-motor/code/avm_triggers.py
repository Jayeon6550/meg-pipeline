"""
Hysteretic analog pulse detection on KIT MISC trigger channels.

Reimplementation of ``pipeline/mne_pipelines/kit_general_pipelines/utilities.py::
detect_pulses_on_channel`` so this project is self-contained. Identical
algorithm and defaults: lower-tail robust (median + k*MAD) thresholding with
Schmitt-trigger hysteresis, minimum-width and minimum-distance debouncing.
"""

from __future__ import annotations

import numpy as np


def detect_pulses_on_channel(
    raw,
    ch_name,
    absolute_floor=0.3,
    mad_mult=12.0,
    hysteresis_frac=0.8,
    min_width_ms=3.0,
    min_distance_ms=6.0,
    baseline_s=None,
    baseline_q=0.7,
    min_baseline_n=256,
):
    """Detect digital-like trigger pulses on one channel of an MNE ``Raw``.

    Returns
    -------
    pulses_idx : ndarray, shape (n_pulses,)
        Start sample index of each accepted pulse.
    thr_hi, thr_lo : float
        Upper and lower (hysteresis) thresholds actually used.
    metrics : list of dict
        Per-pulse ``start``, ``end``, ``width_samp``, ``width_ms``,
        ``amp_max``, ``amp_mean``.
    """
    import mne

    sfreq = raw.info["sfreq"]
    min_width_samp = max(1, int(round((min_width_ms / 1000.0) * sfreq)))
    min_distance_samp = max(1, int(round((min_distance_ms / 1000.0) * sfreq)))

    pick = mne.pick_channels(raw.ch_names, [ch_name])
    if len(pick) == 0:
        raise ValueError(f"Channel {ch_name!r} not found in raw.")
    x = raw.get_data(picks=pick)[0]

    if baseline_s is not None:
        start = max(0, int(round(baseline_s[0] * sfreq)))
        stop = min(len(x), int(round(baseline_s[1] * sfreq)))
        xb = x[start:stop] if stop > start else x
    else:
        xb = x

    ax = np.abs(xb)
    if ax.size == 0:
        raise RuntimeError("Empty data segment for threshold estimation.")
    q = float(np.clip(baseline_q, 0.01, 0.99))
    pool = ax[ax <= np.quantile(ax, q)]
    if pool.size < min_baseline_n:
        pool = ax[ax <= np.quantile(ax, 0.9)]
        if pool.size < min_baseline_n:
            pool = ax

    med = float(np.median(pool))
    mad = float(np.median(np.abs(pool - med))) + 1e-12
    thr_hi = max(absolute_floor, med + mad_mult * mad)
    thr_lo = hysteresis_frac * thr_hi

    pulses, metrics = [], []
    i, n, last_accept = 1, x.size, -(10 ** 9)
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
                seg = np.abs(x[start_i:end_i])
                metrics.append(
                    dict(
                        start=int(start_i),
                        end=int(end_i),
                        width_samp=int(width),
                        width_ms=float(width / sfreq * 1000.0),
                        amp_max=float(seg.max()) if seg.size else 0.0,
                        amp_mean=float(seg.mean()) if seg.size else 0.0,
                    )
                )
        else:
            i += 1

    return np.asarray(pulses, dtype=int), float(thr_hi), float(thr_lo), metrics


def channel_diagnostics(raw, ch_name):
    """Summary statistics of a trigger channel, for QC reporting."""
    import mne

    pick = mne.pick_channels(raw.ch_names, [ch_name])
    x = raw.get_data(picks=pick)[0]
    return dict(
        channel=ch_name,
        min=float(x.min()),
        max=float(x.max()),
        median=float(np.median(x)),
        p99=float(np.percentile(x, 99)),
        p999=float(np.percentile(x, 99.9)),
        frac_above_half=float(np.mean(x > 0.5 * x.max())),
    )
