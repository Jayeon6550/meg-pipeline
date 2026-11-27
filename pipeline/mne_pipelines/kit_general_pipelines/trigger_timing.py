# trigger_timing.py
"""Timing constraints between trigger events, for the stage-1 sanity checks.

The count check says that every trigger arrived; this says that they arrived
*when they should*: "the target comes 33 ms after the prime", "a response
comes at most 2.5 s after the target", "every interval in the recording equals
the interval the stimulus computer logged".

Where the constraints come from
-------------------------------
The dataset declares them in its events.json, next to TriggerMode:

    "TimingConstraints": [
      {"Name": "prime duration",
       "From": "prime", "To": "target", "GroupBy": "trial_index",
       "ExpectedMs": 33.3, "ToleranceMs": 2.0},
      {"Name": "response window",
       "From": "target", "To": "response", "GroupBy": "trial_index",
       "MaxMs": 2520, "Required": false},
      {"Name": "recording against the stimulus log",
       "From": "*", "To": "*",
       "ExpectedFromColumn": "stim_time", "ToleranceMs": 3.0}
    ]

The events.json of the recording is used when it has the field; otherwise the
dataset-level sidecar (task-<task>_events.json, then events.json, at the
dataset root). The YAML configuration can add constraints of its own
(trigger_timing.constraints, same fields) and sets the defaults.

Fields of one constraint
------------------------
Name                 label used in the tables and the report
From, To             which events start and end the interval (selectors, below)
GroupBy              optional column of the events table: the To event must be
                     in the same group as the From event (same trial_index).
                     Without it, To is the first matching event after From and
                     before the next From. Rows without a value in this column
                     (n/a) belong to no group and are left out of the
                     constraint. With the same selector for From and To, each
                     event is paired with the next one of its group.
ExpectedMs           the interval must be this long ...
ExpectedFromColumn   ... or as long as the difference of this column between
                     the two rows (a time stamp logged by the stimulus
                     computer; ColumnUnit "s" (default) or "ms")
ToleranceMs          allowed deviation from the expected interval
                     (default: trigger_timing.default_tolerance_ms)
MinMs, MaxMs         the interval must lie in this range (either may be absent)
OnlyBelowMs          with ExpectedFromColumn: ignore pairs whose expected
                     interval is longer than this (breaks between blocks,
                     where the drift between the two clocks adds up)
Required             true (default): a From event without its To event is a
                     violation; false: it is only counted (no response given).
                     true/false, or the text "true"/"false", "yes"/"no"

Selectors (From, To)
--------------------
"*"                          every event
"prime"                      single-channel mode: the trigger line whose
                             TriggerChannels TrialType is "prime";
                             otherwise the rows whose trial_type is "prime"
"KIT224" or 224              the events of that trigger line (single-channel)
                             or with that event code (multi-channel)
{"trial_type": "target"}     rows of the events table matching every column
{"condition": ["a", "b"]}    given (a list means any of its values)

The events of the recording and the rows of the events table are paired in
order, which is only meaningful when the count check has passed: the timing is
not checked otherwise.

Trigger duration
----------------
How long a trigger (a pulse, or a binary code) stays on is a choice of the
experiment. The dataset declares it in its events.json, as a number of frames
of the display:

    "TriggerDuration": {"Frames": 4, "FrameMs": 8.3357}

The expected duration is Frames x FrameMs (here 33.3 ms) and, unless
"ToleranceMs" is given, the tolerance is half a frame. A trigger that is not
tied to the display declares its duration directly: {"Ms": 30} or simply 30
(tolerance: ToleranceMs, else trigger_timing.default_tolerance_ms). As for
the constraints, the events.json of the recording is used when it has the
field, otherwise the dataset-level sidecar.

Two comparisons are made with the duration measured in the recording:

trigger duration (declared)  every detected trigger against the declared value
trigger duration (logged)    every detected trigger against the duration the
                             stimulus computer logged for it, in the
                             trigger_duration column of the events table (s);
                             only when rows and events can be paired

A trigger outside the tolerance is a WARNING: it is reported in the overview,
the log and the comments, and never changes the PASS of the recording.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

OVERVIEW_NAME = "timing_check_overview.csv"
OVERVIEW_COLUMNS = [
    "subject", "file", "constraint", "status", "from", "to", "rule",
    "n_from", "n_intervals", "n_unpaired", "n_violations",
    "interval_mean_ms", "interval_sd_ms", "interval_min_ms", "interval_max_ms",
    "deviation_mean_ms", "deviation_max_abs_ms", "violations",
]
PAIR_COLUMNS = [
    "constraint", "group", "from_row", "to_row", "from_onset_s", "to_onset_s",
    "interval_ms", "expected_ms", "deviation_ms", "violation",
]
SUMMARY_COLUMNS = ["timing_status", "timing_constraints", "timing_violations"]
DURATION_SUMMARY_COLUMNS = ["trigger_duration_status", "trigger_duration_warnings"]
DURATION_FIELD = "TriggerDuration"          # events.json
DURATION_COLUMN = "trigger_duration"        # events table, seconds
_DURATION_KEYS = {"frames", "framems", "ms", "tolerancems", "description"}
DEFAULTS = {"enabled": True, "default_tolerance_ms": 2.0, "on_violation": "warn", "max_listed": 10,
            "constraints": []}
_EPS_MS = 1e-6   # numerical slack on the limits of a constraint, far below the 1 ms of a sample
_FIELDS = {"name", "from", "to", "groupby", "expectedms", "expectedfromcolumn", "columnunit", "tolerancems",
           "minms", "maxms", "onlybelowms", "required", "description"}


# ---------------------------------------------------------------------------
# Settings and constraints
# ---------------------------------------------------------------------------
def timing_settings(cfg: dict) -> dict:
    """The trigger_timing block of the configuration with its defaults, checked."""
    block = (cfg or {}).get("trigger_timing") or {}
    if not isinstance(block, dict):
        raise ValueError("trigger_timing must be a YAML mapping")
    unknown = sorted(set(block) - set(DEFAULTS))
    if unknown:
        raise ValueError("Unknown trigger_timing settings: " + ", ".join(unknown))
    settings = {**DEFAULTS, **block}
    settings["on_violation"] = str(settings["on_violation"]).strip().lower()
    if settings["on_violation"] not in ("warn", "fail"):
        raise ValueError("trigger_timing.on_violation must be warn or fail")
    settings["default_tolerance_ms"] = float(settings["default_tolerance_ms"])
    settings["constraints"] = list(settings["constraints"] or [])
    return settings


def _load_json(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def constraints_for_recording(metadata: dict, bids_root, task, settings: dict):
    """The constraints that apply to a recording, and where they came from.

    ``metadata`` is the events.json of the recording; without TimingConstraints
    there, the dataset-level sidecars are read. Constraints of the YAML
    configuration are added after them."""
    found, source = None, ""
    if isinstance(metadata, dict) and "TimingConstraints" in metadata:
        found, source = metadata.get("TimingConstraints"), "events.json of the recording"
    else:
        root = Path(bids_root)
        for name in ([f"task-{task}_events.json"] if task else []) + ["events.json"]:
            data = _load_json(root / name)
            if "TimingConstraints" in data:
                found, source = data.get("TimingConstraints"), name
                break
    constraints = list(found) if isinstance(found, list) else []
    if settings.get("constraints"):
        constraints += list(settings["constraints"])
        source = (source + " + " if source else "") + "configuration (trigger_timing.constraints)"
    return constraints, source


def _boolean(value, default: bool, what: str) -> bool:
    """true/false as JSON gives them, or written as text ("false", "no", 0); raises ValueError otherwise."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("true", "yes", "1"):
        return True
    if text in ("false", "no", "0"):
        return False
    raise ValueError(f"{what} must be true or false")


def _normalise(constraint, index: int, default_tolerance: float) -> dict:
    """One constraint with lower-case keys and checked values; raises ValueError with the reason."""
    if not isinstance(constraint, dict):
        raise ValueError("a constraint must be an object with From and To")
    low = {re.sub(r"[_\s]", "", str(key)).lower(): value for key, value in constraint.items()}
    unknown = sorted(set(low) - _FIELDS)
    if unknown:
        raise ValueError("unknown field(s): " + ", ".join(unknown))
    if "from" not in low or "to" not in low:
        raise ValueError("From and To are required")

    def number(key):
        value = low.get(key)
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number") from None

    out = {
        "name": str(low.get("name") or f"constraint {index + 1}"),
        "from": low["from"], "to": low["to"],
        "groupby": None if low.get("groupby") in (None, "") else str(low["groupby"]),
        "expected_ms": number("expectedms"),
        "expected_column": None if low.get("expectedfromcolumn") in (None, "") else str(low["expectedfromcolumn"]),
        "column_unit": str(low.get("columnunit") or "s").strip().lower(),
        "tolerance_ms": number("tolerancems"),
        "min_ms": number("minms"), "max_ms": number("maxms"), "only_below_ms": number("onlybelowms"),
        "required": _boolean(low.get("required"), True, "Required"),
    }
    if out["tolerance_ms"] is None:
        out["tolerance_ms"] = float(default_tolerance)
    if out["expected_ms"] is not None and out["expected_column"] is not None:
        raise ValueError("give ExpectedMs or ExpectedFromColumn, not both")
    if out["column_unit"] not in ("s", "ms"):
        raise ValueError("ColumnUnit must be s or ms")
    if out["expected_ms"] is None and out["expected_column"] is None and out["min_ms"] is None and out["max_ms"] is None:
        raise ValueError("nothing to check: give ExpectedMs, ExpectedFromColumn, MinMs or MaxMs")
    return out


def _rule_text(c: dict) -> str:
    parts = []
    if c["expected_ms"] is not None:
        parts.append(f"{c['expected_ms']:g} ms +/- {c['tolerance_ms']:g}")
    if c["expected_column"] is not None:
        parts.append(f"difference of {c['expected_column']} +/- {c['tolerance_ms']:g} ms"
                     + (f" (pairs up to {c['only_below_ms']:g} ms)" if c["only_below_ms"] is not None else ""))
    if c["min_ms"] is not None or c["max_ms"] is not None:
        if c["min_ms"] is None:
            parts.append(f"at most {c['max_ms']:g} ms")
        elif c["max_ms"] is None:
            parts.append(f"at least {c['min_ms']:g} ms")
        else:
            parts.append(f"{c['min_ms']:g} to {c['max_ms']:g} ms")
    if c["groupby"]:
        parts.append(f"same {c['groupby']}")
    if not c["required"]:
        parts.append("To optional")
    return "; ".join(parts)


def _selector_text(selector) -> str:
    return json.dumps(selector) if isinstance(selector, (dict, list)) else str(selector)


# ---------------------------------------------------------------------------
# Selecting events
# ---------------------------------------------------------------------------
def _as_text(series: pd.Series) -> pd.Series:
    """Column values as comparable text: 224, 224.0 and "224" are the same, case is ignored."""
    def one(value):
        if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
            return ""
        if isinstance(value, (int, np.integer)):
            return str(int(value))
        if isinstance(value, (float, np.floating)) and float(value).is_integer():
            return str(int(value))
        return str(value).strip().lower()
    return series.map(one)


def _line_number(value):
    """224 from 224, "224", "KIT224"; None otherwise."""
    text = re.sub(r"^KIT\s*", "", str(value).strip().upper())
    return int(text) if text.isdigit() else None


def select_events(table: pd.DataFrame, selector, line_names: dict | None, code_column: str | None) -> np.ndarray:
    """Boolean mask of the events-table rows a selector designates. Raises ValueError with the reason."""
    n = len(table)
    if isinstance(selector, str) and selector.strip() == "*":
        return np.ones(n, dtype=bool)
    if isinstance(selector, dict):
        mask = np.ones(n, dtype=bool)
        for column, wanted in selector.items():
            if column not in table.columns:
                raise ValueError(f"the events table has no column '{column}'")
            values = wanted if isinstance(wanted, (list, tuple)) else [wanted]
            mask &= _as_text(table[column]).isin(_as_text(pd.Series(values))).to_numpy()
        return mask
    if isinstance(selector, (list, tuple)):
        mask = np.zeros(n, dtype=bool)
        for item in selector:
            mask |= select_events(table, item, line_names, code_column)
        return mask
    name = str(selector).strip()
    by_name = {str(label).strip().lower(): line for line, label in (line_names or {}).items()}
    line = by_name.get(name.lower())
    if line is None:
        line = _line_number(name)
    if line is not None and code_column and code_column in table.columns:
        return (_as_text(table[code_column]) == str(line)).to_numpy()
    if "trial_type" in table.columns:
        return (_as_text(table["trial_type"]) == name.lower()).to_numpy()
    raise ValueError(f"cannot resolve '{name}': not a trigger line name or number, and the events table "
                     "has no trial_type column")


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------
def _pairs(from_rows, to_rows, groups, same_selector: bool):
    """(from_row, to_row or -1) for every From event.

    With the same selector on both sides, each event is paired with the next
    one (of its group, with ``groups``); the last one has no successor, which
    is not a missing To."""
    out = []
    to_rows = np.asarray(to_rows)
    if groups is not None:
        by_group = {}
        for row in to_rows:
            by_group.setdefault(groups[row], []).append(int(row))
        for row in from_rows:
            later = [t for t in by_group.get(groups[row], []) if t > row]
            if same_selector and not later:
                continue    # last event of its group
            out.append((int(row), later[0] if later else -1))
        return out
    for k, row in enumerate(from_rows):
        limit = from_rows[k + 1] if k + 1 < len(from_rows) else np.inf
        if same_selector:   # consecutive events of the same kind
            out.append((int(row), int(limit) if np.isfinite(limit) else -1))
            continue
        later = to_rows[(to_rows > row) & (to_rows < limit)]
        out.append((int(row), int(later[0]) if later.size else -1))
    if same_selector and out:
        out = out[:-1]      # the last event has no successor: not a missing To
    return out


def check_timing(table: pd.DataFrame, onsets_s, constraints, settings: dict,
                 line_names: dict | None = None, code_column: str | None = "channel"):
    """Check every constraint on the events of one recording.

    ``table`` holds one row per event, in the order of ``onsets_s`` (seconds in
    the recording). Returns (results, pairs): one dict per constraint (the
    overview columns) and a DataFrame with every interval measured."""
    table = table.reset_index(drop=True)
    onsets = np.asarray(onsets_s, dtype=float)
    if len(onsets) != len(table):
        raise ValueError("events table and detected events have different lengths")
    results, pair_rows = [], []
    max_listed = int(settings.get("max_listed", 10))
    for index, raw_constraint in enumerate(constraints):
        base = {"constraint": (raw_constraint.get("Name") or raw_constraint.get("name")
                               if isinstance(raw_constraint, dict) else None) or f"constraint {index + 1}"}
        try:
            c = _normalise(raw_constraint, index, settings["default_tolerance_ms"])
            base.update(constraint=c["name"], **{"from": _selector_text(c["from"]), "to": _selector_text(c["to"])},
                        rule=_rule_text(c))
            from_mask = select_events(table, c["from"], line_names, code_column)
            to_mask = select_events(table, c["to"], line_names, code_column)
            groups = None
            if c["groupby"]:
                if c["groupby"] not in table.columns:
                    raise ValueError(f"the events table has no column '{c['groupby']}' (GroupBy)")
                groups = _as_text(table[c["groupby"]]).to_numpy()
                # a row without a group value (n/a) belongs to no group: it is neither a From nor a To
                in_a_group = ~np.isin(groups, ["", "n/a", "nan"])
                from_mask = from_mask & in_a_group
                to_mask = to_mask & in_a_group
            stamps = None
            if c["expected_column"]:
                if c["expected_column"] not in table.columns:
                    raise ValueError(f"the events table has no column '{c['expected_column']}' (ExpectedFromColumn)")
                stamps = pd.to_numeric(table[c["expected_column"]], errors="coerce").to_numpy(dtype=float)
                if c["column_unit"] == "s":
                    stamps = stamps * 1000.0
        except ValueError as exc:
            results.append({**base, "status": "invalid", "violations": str(exc)})
            continue

        from_rows = np.flatnonzero(from_mask)
        same = bool(np.array_equal(from_mask, to_mask))
        pairs = _pairs(from_rows, np.flatnonzero(to_mask), groups, same)
        intervals, deviations, listed = [], [], []
        n_unpaired = n_violations = n_skipped = 0
        for from_row, to_row in pairs:
            label = f"row {from_row + 1}" + (f" ({c['groupby']} {groups[from_row]})" if groups is not None else "")
            if to_row < 0:
                n_unpaired += 1
                if c["required"]:
                    n_violations += 1
                    if len(listed) < max_listed:
                        listed.append(f"{label}: no To event")
                continue
            interval = (onsets[to_row] - onsets[from_row]) * 1000.0
            expected = c["expected_ms"]
            if stamps is not None:
                expected = stamps[to_row] - stamps[from_row]
                if not np.isfinite(expected) or (c["only_below_ms"] is not None and expected > c["only_below_ms"]):
                    n_skipped += 1
                    continue
            deviation = interval - expected if expected is not None else np.nan
            reasons = []
            # _EPS_MS: an interval exactly on a limit is inside it, whatever the rounding of the subtraction
            if expected is not None and abs(deviation) > c["tolerance_ms"] + _EPS_MS:
                reasons.append(f"{interval:.1f} ms instead of {expected:.1f}")
            if c["min_ms"] is not None and interval < c["min_ms"] - _EPS_MS:
                reasons.append(f"{interval:.1f} ms, below {c['min_ms']:g}")
            if c["max_ms"] is not None and interval > c["max_ms"] + _EPS_MS:
                reasons.append(f"{interval:.1f} ms, above {c['max_ms']:g}")
            if reasons:
                n_violations += 1
                if len(listed) < max_listed:
                    listed.append(f"{label}: " + ", ".join(reasons))
            intervals.append(interval)
            deviations.append(deviation)
            pair_rows.append({
                "constraint": c["name"], "group": groups[from_row] if groups is not None else "",
                "from_row": from_row + 1, "to_row": to_row + 1,
                "from_onset_s": round(float(onsets[from_row]), 4), "to_onset_s": round(float(onsets[to_row]), 4),
                "interval_ms": round(float(interval), 3),
                "expected_ms": "" if expected is None else round(float(expected), 3),
                "deviation_ms": "" if expected is None else round(float(deviation), 3),
                "violation": "; ".join(reasons),
            })
        values = np.asarray(intervals, dtype=float)
        devs = np.asarray(deviations, dtype=float)
        devs = devs[np.isfinite(devs)]
        if n_violations > max_listed:
            listed.append(f"... {n_violations - len(listed)} more")
        result = {
            **base,
            "status": "no_events" if not len(pairs) else ("violations" if n_violations else "pass"),
            "n_from": int(len(from_rows)), "n_intervals": int(values.size), "n_unpaired": int(n_unpaired),
            "n_violations": int(n_violations), "violations": "; ".join(listed),
        }
        if values.size:
            result.update(interval_mean_ms=round(float(values.mean()), 3),
                          interval_sd_ms=round(float(values.std(ddof=1)), 3) if values.size > 1 else "",
                          interval_min_ms=round(float(values.min()), 3), interval_max_ms=round(float(values.max()), 3))
        if devs.size:
            result.update(deviation_mean_ms=round(float(devs.mean()), 3),
                          deviation_max_abs_ms=round(float(np.abs(devs).max()), 3))
        results.append(result)
    return results, pd.DataFrame(pair_rows, columns=PAIR_COLUMNS)


def recording_status(results: list) -> str:
    """One word for a recording: pass, violations, invalid (a constraint could not be read) or not_defined."""
    if not results:
        return "not_defined"
    statuses = {r.get("status") for r in results}
    if "violations" in statuses:
        return "violations"
    if "invalid" in statuses:
        return "invalid"
    return "pass"


def log_lines(results: list, source: str) -> list:
    """Section of the per-recording log file."""
    lines = ["", f"[Timing constraints] (from: {source or 'none'})"]
    if not results:
        return lines + ["none declared (events.json TimingConstraints)"]
    for r in results:
        lines.append(f"- {r['constraint']}: {r.get('status')} | {r.get('from', '')} -> {r.get('to', '')} | {r.get('rule', '')}")
        if r.get("n_intervals"):
            lines.append(f"    {r['n_intervals']} intervals: mean {r.get('interval_mean_ms')} ms, SD {r.get('interval_sd_ms')}, "
                         f"range {r.get('interval_min_ms')} to {r.get('interval_max_ms')}; "
                         f"largest deviation {r.get('deviation_max_abs_ms', 'n/a')} ms; "
                         f"{r.get('n_unpaired', 0)} without To; {r.get('n_violations', 0)} violation(s)")
        if r.get("violations"):
            lines.append(f"    {r['violations']}")
    return lines


# ---------------------------------------------------------------------------
# Trigger duration
# ---------------------------------------------------------------------------
def _sidecar_field(metadata: dict, bids_root, task, field: str):
    """A field of the recording's events.json, else of the dataset-level sidecars, and where it was found."""
    if isinstance(metadata, dict) and field in metadata:
        return metadata.get(field), "events.json of the recording"
    root = Path(bids_root)
    for name in ([f"task-{task}_events.json"] if task else []) + ["events.json"]:
        data = _load_json(root / name)
        if field in data:
            return data.get(field), name
    return None, ""


def declared_trigger_duration(metadata: dict, bids_root, task, settings: dict):
    """The duration the dataset declares for its triggers.

    Returns (spec, source); spec is None when nothing is declared, else a dict
    with expected_ms, tolerance_ms and rule (text). A field that cannot be read
    raises ValueError."""
    raw, source = _sidecar_field(metadata, bids_root, task, DURATION_FIELD)
    if raw is None:
        return None, source

    def number(value, what):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value) or value <= 0:
            raise ValueError(f"{DURATION_FIELD}: {what} must be a positive number")
        return float(value)

    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        raw = {"Ms": raw}
    if not isinstance(raw, dict):
        raise ValueError(f'{DURATION_FIELD} must be an object such as {{"Frames": 4, "FrameMs": 8.33}} or a number of ms')
    spec = {str(key).strip().lower(): value for key, value in raw.items()}
    unknown = sorted(set(spec) - _DURATION_KEYS)
    if unknown:
        raise ValueError(f"{DURATION_FIELD}: unknown field(s) {', '.join(unknown)} (use Frames, FrameMs, Ms, ToleranceMs)")
    frame = number(spec["framems"], "FrameMs") if "framems" in spec else None
    if "frames" in spec:
        frames = number(spec["frames"], "Frames")
        if frame is None:
            raise ValueError(f"{DURATION_FIELD}: Frames needs FrameMs, the duration of one frame in ms")
        expected = frames * frame
        text = f"{frames:g} frame(s) x {frame:g} ms = {expected:.3f} ms"
        if "ms" in spec and abs(number(spec["ms"], "Ms") - expected) > 0.01:
            raise ValueError(f"{DURATION_FIELD}: Ms ({spec['ms']:g}) is not Frames x FrameMs ({expected:.3f})")
    elif "ms" in spec:
        expected = number(spec["ms"], "Ms")
        text = f"{expected:g} ms"
    else:
        raise ValueError(f"{DURATION_FIELD} needs Frames with FrameMs, or Ms")
    if "tolerancems" in spec:
        tolerance = number(spec["tolerancems"], "ToleranceMs")
    else:
        tolerance = frame / 2.0 if frame is not None else float(settings["default_tolerance_ms"])
    return {"expected_ms": expected, "tolerance_ms": tolerance, "frame_ms": frame,
            "rule": f"{text}, tolerance {round(tolerance, 3):g} ms"}, source


def _duration_row(name: str, rule: str, widths, expected, tolerance: float, onsets, rows, n_events: int,
                  max_listed: int) -> dict:
    """One overview row: the measured durations of the triggers in ``rows`` against ``expected`` (ms)."""
    widths = np.asarray(widths, dtype=float)
    deviation = widths - expected
    bad = np.abs(deviation) > tolerance + 1e-9
    expected_each = np.broadcast_to(np.asarray(expected, dtype=float), widths.shape)
    listed = [f"event {int(rows[i]) + 1} at {onsets[i]:.3f} s: {widths[i]:.1f} ms (expected {expected_each[i]:.1f})"
              for i in np.flatnonzero(bad)[:max_listed]]
    n_bad = int(bad.sum())
    if n_bad > max_listed:
        listed.append(f"and {n_bad - max_listed} more")
    result = {"constraint": name, "status": "warning" if n_bad else "pass", "from": "*", "to": "", "rule": rule,
              "n_from": int(n_events), "n_intervals": int(len(widths)), "n_unpaired": int(n_events - len(widths)),
              "n_violations": n_bad, "violations": "; ".join(listed)}
    if len(widths):
        result.update(
            interval_mean_ms=round(float(widths.mean()), 3),
            interval_sd_ms=round(float(widths.std(ddof=1)), 3) if len(widths) > 1 else 0.0,
            interval_min_ms=round(float(widths.min()), 3), interval_max_ms=round(float(widths.max()), 3),
            deviation_mean_ms=round(float(deviation.mean()), 3),
            deviation_max_abs_ms=round(float(np.abs(deviation).max()), 3))
    return result


def check_trigger_durations(table: pd.DataFrame, onsets_s, widths_ms, spec, settings: dict,
                            comparable: bool = True) -> list:
    """Measured trigger durations against the declared one and against the logged ones.

    ``widths_ms`` and ``onsets_s`` describe the detected triggers, in time order.
    ``spec`` comes from declared_trigger_duration (None: nothing declared). The
    events table is used only when ``comparable`` (its rows are the detected
    triggers, in order) and it has a trigger_duration column."""
    widths = np.asarray(widths_ms, dtype=float)
    onsets = np.asarray(onsets_s, dtype=float)
    max_listed = int(settings.get("max_listed", 10))
    everything = np.arange(len(widths))
    results = []
    if spec is not None:
        results.append(_duration_row(
            "trigger duration (declared)", spec["rule"], widths, spec["expected_ms"], spec["tolerance_ms"],
            onsets, everything, len(widths), max_listed))
    if comparable and table is not None and DURATION_COLUMN in getattr(table, "columns", []) \
            and len(table) == len(widths):
        logged = pd.to_numeric(table[DURATION_COLUMN], errors="coerce").to_numpy(dtype=float) * 1000.0
        valid = np.isfinite(logged)
        tolerance = spec["tolerance_ms"] if spec is not None else float(settings["default_tolerance_ms"])
        if valid.any():
            results.append(_duration_row(
                "trigger duration (logged)",
                f"{DURATION_COLUMN} column of the events table (s), tolerance {round(tolerance, 3):g} ms",
                widths[valid], logged[valid], tolerance, onsets[valid], everything[valid], len(widths), max_listed))
    return results


def _durations_for_recording(*, subject, raw_path, table, onsets_s, widths_ms, metadata, bids_root, task,
                             settings, comparable) -> dict:
    """Summary columns, overview rows, log lines and notes of the trigger duration check."""
    out = {"summary": dict.fromkeys(DURATION_SUMMARY_COLUMNS, ""), "overview": [], "log": [], "notes": []}
    if widths_ms is None:
        return out
    try:
        spec, source = declared_trigger_duration(metadata, bids_root, task, settings)
    except ValueError as exc:
        out["summary"].update(trigger_duration_status="invalid", trigger_duration_warnings="")
        out["log"] = ["", "[Trigger duration]", f"not checked: {exc}"]
        out["notes"] = [f"WARNING, trigger duration not checked: {exc}"]
        return out
    results = check_trigger_durations(table, onsets_s, widths_ms, spec, settings, comparable)
    if not results:
        out["summary"]["trigger_duration_status"] = "not_declared"
        out["log"] = ["", "[Trigger duration]",
                      f"not declared (events.json {DURATION_FIELD}, events table column {DURATION_COLUMN})"]
        return out
    for r in results:
        r.update(subject=subject, file=str(raw_path))
    n_warnings = int(sum(r["n_violations"] for r in results))
    out["summary"].update(trigger_duration_status="warning" if n_warnings else "pass",
                          trigger_duration_warnings=n_warnings)
    out["overview"] = results
    lines = ["", f"[Trigger duration] (declared in: {source or 'nowhere'}; a difference is a warning, never a FAIL)"]
    for r in results:
        lines.append(f"- {r['constraint']}: {r['status']} | {r['rule']}")
        if r["n_intervals"]:
            lines.append(f"    {r['n_intervals']} trigger(s): mean {r['interval_mean_ms']} ms, SD {r['interval_sd_ms']}, "
                         f"range {r['interval_min_ms']} to {r['interval_max_ms']}; "
                         f"{r['n_violations']} outside the tolerance")
        if r["violations"]:
            lines.append(f"    {r['violations']}")
    out["log"] = lines
    out["notes"] = [f"WARNING, {r['constraint']}: {r['n_violations']} of {r['n_intervals']} trigger(s) outside "
                    f"the tolerance ({r['rule']}); first: {r['violations'].split('; ')[0]}"
                    for r in results if r["n_violations"]]
    return out


def run_for_recording(*, subject, raw_path, table, onsets_s, metadata, bids_root, task, settings,
                      line_names=None, code_column="channel", comparable=True, pairs_path=None, widths_ms=None):
    """Everything a sanity-check script needs for one recording.

    Returns a dict: ``summary`` (the columns added to the script's summary
    row), ``overview`` (rows of timing_check_overview.csv), ``log`` (lines for
    the log file), ``notes`` (text for the comments) and ``fails`` (True when
    the configuration turns violations into a FAIL).

    ``widths_ms`` (the measured duration of every detected trigger, in the
    order of ``onsets_s``) switches the trigger duration check on. Its results
    are added to the same outputs; they are warnings and never set ``fails``."""
    empty = {"summary": {"timing_status": "", "timing_constraints": "", "timing_violations": "",
                         **dict.fromkeys(DURATION_SUMMARY_COLUMNS, "")},
             "overview": [], "log": [], "notes": [], "fails": False}
    if not settings.get("enabled", True):
        return empty
    duration = _durations_for_recording(
        subject=subject, raw_path=raw_path, table=table, onsets_s=onsets_s, widths_ms=widths_ms,
        metadata=metadata, bids_root=bids_root, task=task, settings=settings, comparable=comparable)

    def with_duration(out: dict) -> dict:
        out["summary"].update(duration["summary"])
        out["overview"] = list(out["overview"]) + duration["overview"]
        out["log"] = list(out["log"]) + duration["log"]
        out["notes"] = list(out["notes"]) + duration["notes"]
        return out

    constraints, source = constraints_for_recording(metadata, bids_root, task, settings)
    if not constraints:
        empty["summary"]["timing_status"] = "not_defined"
        empty["log"] = log_lines([], source)
        return with_duration(empty)
    if not comparable:
        empty["summary"].update(timing_status="not_checked", timing_constraints=len(constraints))
        empty["log"] = ["", "[Timing constraints]", "not checked: the events of the recording could not be "
                        "paired with the rows of the events table (count or order mismatch)"]
        return with_duration(empty)
    results, pairs = check_timing(table, onsets_s, constraints, settings, line_names, code_column)
    for r in results:
        r.update(subject=subject, file=str(raw_path))
    if pairs_path is not None and len(pairs):
        Path(pairs_path).parent.mkdir(parents=True, exist_ok=True)
        pairs.to_csv(pairs_path, sep="\t", index=False)
    status = recording_status(results)
    n_violations = int(sum(int(r.get("n_violations") or 0) for r in results))
    notes = [f"timing '{r['constraint']}': " + (r.get("violations") or r.get("status", ""))
             for r in results if r.get("status") in ("violations", "invalid")]
    return with_duration({
        "summary": {"timing_status": status, "timing_constraints": len(results), "timing_violations": n_violations},
        "overview": results, "log": log_lines(results, source), "notes": notes,
        "fails": status in ("violations", "invalid") and settings["on_violation"] == "fail",
    })


def already_checked(summary_path, subject, raw_path, inputs, bids_root=None, task=None):
    """Was this recording checked by an earlier run, and is that result still current?

    True when the summary table has a pass or fail row for the recording, its
    log file exists, and no input is newer than that log: the recording, its
    events table and events.json (``inputs``) and the dataset-level sidecars
    (task-<task>_events.json, events.json). Returns (bool, reason): the reason
    says why a recording is checked again, or names the earlier result.
    Changes of the YAML configuration are not seen: use --overwrite after them."""
    summary_path, raw_path = Path(summary_path), Path(raw_path)
    if not summary_path.is_file():
        return False, "no earlier result"
    try:
        table = pd.read_csv(summary_path, dtype=str, keep_default_na=False)
    except Exception:  # noqa: BLE001
        return False, "the summary table cannot be read"
    if "file" not in table.columns or "status" not in table.columns:
        return False, "no earlier result"
    rows = table[table["file"].map(lambda value: Path(str(value)).name == raw_path.name and
                                   str(value).replace("\\", "/").lower() == str(raw_path).replace("\\", "/").lower())]
    if rows.empty:
        return False, "no earlier result"
    row = rows.iloc[-1]
    status = str(row.get("status", "")).strip().lower()
    if status not in ("pass", "fail"):
        return False, f"earlier status was '{status or 'empty'}'"
    log_file = Path(str(row.get("log_file", "")))
    if not str(row.get("log_file", "")).strip() or not log_file.is_file():
        return False, "the log of the earlier result is missing"
    checked_at = log_file.stat().st_mtime
    candidates = [Path(p) for p in inputs if p]
    if bids_root is not None:
        root = Path(bids_root)
        candidates += [root / "events.json"] + ([root / f"task-{task}_events.json"] if task else [])
    for path in candidates:
        try:
            if path.is_file() and path.stat().st_mtime > checked_at:
                return False, f"{path.name} changed since the earlier check"
        except OSError:
            continue
    return True, f"earlier result: {status}"


def write_overview(stage_dir, rows: list, files_checked) -> Path:
    """timing_check_overview.csv: the recordings checked now replace their rows, the others keep theirs."""
    path = Path(stage_dir) / OVERVIEW_NAME
    new = pd.DataFrame(rows, columns=OVERVIEW_COLUMNS)
    if path.is_file():
        try:
            old = pd.read_csv(path, dtype=str, keep_default_na=False)
            old = old[~old["file"].isin({str(f) for f in files_checked})]
            new = pd.concat([old.reindex(columns=OVERVIEW_COLUMNS), new.astype(object)], ignore_index=True)
        except Exception:  # noqa: BLE001  (an unreadable old table is replaced)
            pass
    if len(new) or path.is_file():
        new.fillna("").to_csv(path, index=False)
    return path
