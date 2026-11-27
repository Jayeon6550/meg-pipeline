"""Shared handling of binary KIT trigger events.

Grouping of the pulses of the eight trigger lines into coded events (stages 1
and 3), and the comparison of those codes with the events table (stage 1).
"""

from __future__ import annotations

from collections.abc import Mapping
from math import isfinite

import numpy as np
import pandas as pd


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

    The lines of one code neither rise nor fall on exactly the same sample.
    The delay allowed between their rising edges (``max_onset_skew_ms``) is
    also allowed between their falling edges: a line that falls within that
    delay of the end of the event is not a late code transition. A line that
    falls earlier is counted in ``late_falling_code_transitions``.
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
            position = np.arange(1, len(segment))
            late_falling = (
                (old_code != 0)
                & (new_code != 0)
                & (new_code != old_code)
                & ((new_code & ~old_code) == 0)
                & (position > onset_skew_samples)
                # same tolerance at the end of the event as at its onset
                & (position < len(segment) - onset_skew_samples)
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


# ---------------------------------------------------------------------------
# Codes of the events table against the codes of the recording (stage 1)
# ---------------------------------------------------------------------------

# Columns of an events table that can hold the binary code of each event, in
# order of preference. ``value`` is the lab convention.
CODE_COLUMNS = ("value", "code", "trigger", "event_id")


def find_code_column(columns) -> str | None:
    """The first of CODE_COLUMNS among the columns of an events table, or None."""
    columns = list(columns)
    return next((name for name in CODE_COLUMNS if name in columns), None)


def table_event_codes(table: pd.DataFrame, column: str, n_bits: int = 8):
    """The code of every row of the events table, as whole numbers.

    Returns ``(codes, problem)``. A table can be compared with a recording only
    when every row holds a whole number between 1 and ``2**n_bits - 1``;
    otherwise ``codes`` is None and ``problem`` says which rows do not.
    """
    highest = (1 << n_bits) - 1
    raw = table[column]
    numbers = pd.to_numeric(raw, errors="coerce")
    values = numbers.to_numpy(dtype=float)
    valid = np.isfinite(values)
    valid[valid] = (values[valid] == np.round(values[valid])) & (values[valid] >= 1) & (values[valid] <= highest)
    if valid.all():
        return values.astype(np.int64), ""
    bad = np.flatnonzero(~valid)
    first = int(bad[0])
    shown = "empty or n/a" if pd.isna(raw.iloc[first]) else f"'{raw.iloc[first]}'"
    return None, (
        f"column '{column}' of the events table does not hold a code between 1 and {highest} "
        f"in {len(bad)} of {len(table)} row(s) (first: row {first + 1}, {shown})"
    )


def code_labels(table: pd.DataFrame, codes, column: str = "trial_type") -> dict:
    """Name of each code, from the ``trial_type`` of the rows that carry it."""
    if column not in table.columns:
        return {}
    labels: dict = {}
    for code, text in zip(np.asarray(codes).tolist(), table[column].tolist()):
        if pd.isna(text) or str(text).strip().lower() in ("", "n/a", "nan"):
            continue
        names = labels.setdefault(int(code), [])
        if str(text) not in names:
            names.append(str(text))
    return {code: "/".join(names[:3]) + ("/..." if len(names) > 3 else "") for code, names in labels.items()}


def code_name(code: int, labels: Mapping | None = None) -> str:
    """'code 25 (fixation)', or 'code 25' when the code has no name."""
    label = (labels or {}).get(int(code))
    return f"code {int(code)}" + (f" ({label})" if label else "")


def compare_event_codes(expected_codes, detected_codes, labels: Mapping | None = None,
                        n_bits: int = 8, max_listed: int = 10) -> dict:
    """Compare the codes of the events table with the codes found in the recording.

    ``expected_codes`` are the codes of the table rows, in row order;
    ``detected_codes`` are the codes of the detected events, in time order.

    Returns a dict with

    ``counts``              DataFrame, one row per code present on either side:
                            code, binary, trial_type, expected_count,
                            detected_count, difference (detected - expected)
    ``counts_match``        True when every code has the same count on both sides
    ``count_mismatches``    text, one entry per code whose counts differ
    ``order_match``         True / False when both sides have the same number of
                            events (row i against event i); None otherwise
    ``n_order_mismatches``  number of rows whose code differs from its event
    ``order_mismatches``    the first ``max_listed`` of them: row (1-based),
                            index (0-based), expected, detected
    """
    expected = np.asarray(expected_codes, dtype=np.int64)
    detected = np.asarray(detected_codes, dtype=np.int64)
    labels = dict(labels or {})

    all_codes = sorted(set(expected.tolist()) | set(detected.tolist()))
    rows, differing = [], []
    for code in all_codes:
        n_expected = int(np.count_nonzero(expected == code))
        n_detected = int(np.count_nonzero(detected == code))
        rows.append({
            "code": code,
            "binary": format(code, f"0{n_bits}b"),
            "trial_type": labels.get(code, ""),
            "expected_count": n_expected,
            "detected_count": n_detected,
            "difference": n_detected - n_expected,
        })
        if n_expected != n_detected:
            differing.append(f"{code_name(code, labels)}: {n_expected} expected, {n_detected} detected")
    counts = pd.DataFrame(rows, columns=[
        "code", "binary", "trial_type", "expected_count", "detected_count", "difference",
    ])

    order_match, n_order, listed = None, 0, []
    if len(expected) == len(detected):
        positions = np.flatnonzero(expected != detected)
        n_order = int(len(positions))
        order_match = n_order == 0
        listed = [
            {"row": int(i) + 1, "index": int(i), "expected": int(expected[i]), "detected": int(detected[i])}
            for i in positions[:max_listed]
        ]
    return {
        "counts": counts,
        "counts_match": not differing,
        "count_mismatches": "; ".join(differing[:max_listed])
                            + (f"; and {len(differing) - max_listed} more code(s)" if len(differing) > max_listed else ""),
        "order_match": order_match,
        "n_order_mismatches": n_order,
        "order_mismatches": listed,
    }
