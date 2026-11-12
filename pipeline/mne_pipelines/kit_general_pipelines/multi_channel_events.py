"""Shared grouping of binary KIT trigger pulses for stages 1 and 8."""

from __future__ import annotations

from collections.abc import Mapping
from math import isfinite

import numpy as np


DEFAULT_MAX_ONSET_SKEW_MS = 2.0
_MERGE_IDLE_GAP_MS = 2.0


def max_onset_skew_ms_from_config(config: Mapping) -> float:
    """Read the maximum delay between rising edges of one coded event."""
    events = config.get("events")
    if events is None:
        events = {}
    if not isinstance(events, Mapping):
        raise ValueError("events must be a YAML mapping")
    multi_channel = events.get("multi_channel")
    if multi_channel is None:
        multi_channel = {}
    if not isinstance(multi_channel, Mapping):
        raise ValueError("events.multi_channel must be a YAML mapping")
    value = multi_channel.get("max_onset_skew_ms", DEFAULT_MAX_ONSET_SKEW_MS)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("events.multi_channel.max_onset_skew_ms must be a nonnegative number")
    value = float(value)
    if not isfinite(value) or value < 0:
        raise ValueError("events.multi_channel.max_onset_skew_ms must be finite and nonnegative")
    return value


def combine_binary_channel_intervals(
    channel_intervals: list[list[dict]],
    n_samples: int,
    sfreq: float,
    max_onset_skew_ms: float,
) -> tuple[list[dict], np.ndarray]:
    """Group channel onsets by their delay from the first onset of each event.

    A short all-zero gap is tolerated independently of onset skew. A later
    rising edge starts a new event even when other channels have remained high.
    A falling-only transition has no new onset and cannot define a boundary.
    """
    n_channels = len(channel_intervals)
    active = np.zeros((n_channels, n_samples), dtype=bool)
    for row, intervals in enumerate(channel_intervals):
        for interval in intervals:
            start = max(0, min(n_samples, int(interval["start"])))
            end = max(start, min(n_samples, int(interval["end"])))
            active[row, start:end] = True

    weights = (1 << np.arange(n_channels, dtype=np.int64))[:, None]
    code_at_sample = np.sum(active.astype(np.int64) * weights, axis=0)
    occupied = code_at_sample != 0
    if not occupied.any():
        return [], code_at_sample

    edge = np.diff(np.r_[False, occupied, False].astype(np.int8))
    starts = np.flatnonzero(edge == 1)
    ends = np.flatnonzero(edge == -1)
    merge_gap = max(0, int(round(_MERGE_IDLE_GAP_MS * sfreq / 1000.0)))
    # Compare sample delays against the exact configured limit. Rounding a
    # 1.5 ms limit at 1 kHz to two samples would exceed the requested maximum.
    onset_skew_samples = max_onset_skew_ms * sfreq / 1000.0
    runs: list[list[int]] = []
    for start, end in zip(starts.tolist(), ends.tolist()):
        if runs and start - runs[-1][1] <= merge_gap:
            runs[-1][1] = end
        else:
            runs.append([start, end])

    events = []
    for run_start, run_end in runs:
        onsets = sorted({
            int(interval["start"])
            for intervals in channel_intervals
            for interval in intervals
            if run_start <= int(interval["start"]) < run_end
        })
        if not onsets:
            continue
        onset_groups = [[onsets[0]]]
        first_onset = onsets[0]
        for onset in onsets[1:]:
            if onset - first_onset > onset_skew_samples:
                onset_groups.append([onset])
                first_onset = onset
            else:
                onset_groups[-1].append(onset)

        boundaries = [group[0] for group in onset_groups]

        for index, start in enumerate(boundaries):
            end = boundaries[index + 1] if index + 1 < len(boundaries) else run_end
            codes = code_at_sample[start:end]
            codes = codes[codes != 0]
            if codes.size == 0:
                continue
            # Codes seen once every bit of the onset group has risen: a 1-sample
            # skew between two bits of one event is not a code change.
            settled = code_at_sample[onset_groups[index][-1]:end]
            settled = settled[settled != 0]
            unique = np.unique(settled) if settled.size else np.unique(codes)
            group_onsets = set(onset_groups[index])
            # Code bits come from channels that rose in this onset group. A bit
            # can already have fallen before the last grouped onset, and a bit
            # held from the previous event must not silently join this code.
            event_code = sum(
                1 << row
                for row, intervals in enumerate(channel_intervals)
                if any(int(interval["start"]) in group_onsets for interval in intervals)
            )
            all_bits_observed = bool(np.any((codes & event_code) == event_code))
            held_channels = sum(
                any(int(interval["start"]) < start < int(interval["end"])
                    for interval in intervals)
                for intervals in channel_intervals
            ) if index else 0
            segment = code_at_sample[start:end]
            old_code, new_code = segment[:-1], segment[1:]
            late_falling = (
                (old_code != 0)
                & (new_code != 0)
                & (new_code != old_code)
                & ((new_code & ~old_code) == 0)
                & (np.arange(1, len(segment)) > onset_skew_samples)
            )
            events.append({
                "sample": int(start),
                "end_sample": int(end),
                "onset_s": float(start / sfreq),
                "width_ms": float((end - start) * 1000.0 / sfreq),
                "code": event_code,
                "observed_code_at_last_onset": int(
                    code_at_sample[onset_groups[index][-1]]
                ),
                "grouped_bits_never_coactive": int(not all_bits_observed),
                "active_channels": int(event_code.bit_count()),
                "n_codes_during_event": int(unique.size),
                "held_channels_at_onset": int(held_channels),
                "late_falling_code_transitions": int(np.count_nonzero(late_falling)),
            })

    return events, code_at_sample
