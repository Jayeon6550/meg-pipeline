# tests/test_trigger_checks.py
"""Unit tests of the stage-1 trigger checks that need no recording and no Box dataset:
grouping of the trigger lines into binary codes, timing constraints, and the
pairing of an events table with its JSON sidecar."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pipeline.mne_pipelines.kit_general_pipelines import trigger_timing as tt
from pipeline.mne_pipelines.kit_general_pipelines.multi_channel_events import (
    combine_binary_channel_intervals,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    resolve_events_json_with_fallback,
    resolve_events_pair_with_joint_fallback,
)


# ---------------------------------------------------------------------------
# Binary codes: lines that do not fall on the same sample
# ---------------------------------------------------------------------------
def _events(spec, skew_ms=2.0, n=400):
    """spec: (line, start, end) intervals at 1 kHz -> list of (sample, code, late falling transitions, held)."""
    lines = [[] for _ in range(8)]
    for line, start, end in spec:
        lines[line].append({"start": start, "end": end})
    events, _ = combine_binary_channel_intervals(lines, n, 1000.0, skew_ms)
    return [(e["sample"], e["code"], e["late_falling_code_transitions"], e["held_channels_at_onset"])
            for e in events]


@pytest.mark.parametrize("fall", [133, 132, 131, 134, 135])
def test_falling_edge_within_the_onset_tolerance_is_not_flagged(fall):
    # code 7 for 33 ms; one line falls up to 2 samples before or after the others
    assert _events([(0, 100, 133), (1, 100, 133), (2, 100, fall)]) == [(100, 7, 0, 0)]


@pytest.mark.parametrize("fall", [130, 116, 136])
def test_falling_edge_beyond_the_tolerance_is_flagged(fall):
    (sample, code, late, held), = _events([(0, 100, 133), (1, 100, 133), (2, 100, fall)])
    assert (sample, code) == (100, 7) and late == 1


def test_two_codes_without_a_gap_stay_flagged():
    # code 7 then code 3 with no return to zero and no new rising edge: one event, flagged
    (sample, code, late, held), = _events([(0, 100, 166), (1, 100, 166), (2, 100, 133)])
    assert code == 7 and late == 1


def test_falling_tolerance_follows_the_configured_skew():
    spec = [(0, 100, 133), (1, 100, 133), (2, 100, 132)]
    assert _events(spec, skew_ms=0.0)[0][2] == 1      # no tolerance asked: flagged, as before
    assert _events(spec, skew_ms=2.0)[0][2] == 0


def test_rising_edges_group_as_before():
    assert _events([(0, 100, 133), (1, 100, 133), (2, 102, 133)]) == [(100, 7, 0, 0)]
    late_rise = _events([(0, 100, 133), (1, 100, 133), (2, 103, 133)])
    assert [e[1] for e in late_rise] == [3, 4]        # 3 samples late: a new event


# ---------------------------------------------------------------------------
# Timing constraints
# ---------------------------------------------------------------------------
SETTINGS = tt.timing_settings({})


def _check(table, onsets, constraint, code_column="value"):
    (result,), pairs = tt.check_timing(table, np.asarray(onsets, float), [constraint], SETTINGS, None, code_column)
    return result, pairs


def _two_trials():
    table = pd.DataFrame({
        "trial_type": ["a", "b", "c"] * 2, "value": [1, 2, 3] * 2,
        "trial_index": [1, 1, 1, 2, 2, 2], "stim_time": [0, 0.1, 0.2, 1, 1.1, 1.2],
    })
    return table, [10, 10.1, 10.2, 11, 11.1, 11.2]


def test_same_selector_with_groupby_pairs_consecutive_events_of_a_group():
    table, onsets = _two_trials()
    result, pairs = _check(table, onsets, {"From": "*", "To": "*", "GroupBy": "trial_index",
                                           "ExpectedFromColumn": "stim_time"})
    assert result["status"] == "pass"
    assert (result["n_intervals"], result["n_unpaired"], result["n_violations"]) == (4, 0, 0)
    assert list(zip(pairs["from_row"], pairs["to_row"])) == [(1, 2), (2, 3), (4, 5), (5, 6)]


def test_same_selector_without_groupby_unchanged():
    table, onsets = _two_trials()
    result, _ = _check(table, onsets, {"From": "*", "To": "*", "ExpectedFromColumn": "stim_time",
                                       "OnlyBelowMs": 500})
    assert result["status"] == "pass" and result["n_intervals"] == 4      # the 800 ms between trials is skipped


def test_rows_without_a_group_value_are_left_out():
    table = pd.DataFrame({"trial_type": ["start", "a", "b", "a", "b", "end"], "value": [9, 1, 2, 1, 2, 8],
                          "trial_index": [np.nan, 1, 1, 2, 2, np.nan]})
    onsets = [0, 5, 5.1, 6, 6.1, 30.0]
    result, _ = _check(table, onsets, {"From": "start", "To": "end", "GroupBy": "trial_index", "MaxMs": 1000})
    assert result["status"] == "no_events" and result["n_violations"] == 0
    result, _ = _check(table, onsets, {"From": "a", "To": "b", "GroupBy": "trial_index", "ExpectedMs": 100})
    assert result["status"] == "pass" and result["n_intervals"] == 2


def test_missing_to_event_is_still_a_violation():
    table = pd.DataFrame({"trial_type": ["a", "b", "a"], "value": [1, 2, 1], "trial_index": [1, 1, 2]})
    result, _ = _check(table, [0, 0.1, 1.0], {"From": "a", "To": "b", "GroupBy": "trial_index", "ExpectedMs": 100})
    assert result["status"] == "violations" and result["n_unpaired"] == 1
    result, _ = _check(table, [0, 0.1, 1.0], {"From": "a", "To": "b", "GroupBy": "trial_index", "ExpectedMs": 100,
                                              "Required": False})
    assert result["status"] == "pass" and result["n_unpaired"] == 1


@pytest.mark.parametrize("value, expected", [(True, True), (False, False), ("false", False), ("False", False),
                                             ("no", False), (0, False), ("true", True), ("yes", True),
                                             (1, True), (None, True), ("", True)])
def test_required_accepts_text(value, expected):
    constraint = {"From": "a", "To": "b", "MaxMs": 5}
    if value is not None:
        constraint["Required"] = value
    assert tt._normalise(constraint, 0, 2.0)["required"] is expected


def test_required_that_is_not_a_boolean_is_invalid():
    table, onsets = _two_trials()
    result, _ = _check(table, onsets, {"From": "a", "To": "b", "MaxMs": 500, "Required": "sometimes"})
    assert result["status"] == "invalid" and "Required" in result["violations"]


def test_interval_exactly_on_the_limit_is_inside():
    table, onsets = _two_trials()
    result, _ = _check(table, onsets, {"From": "a", "To": "b", "ExpectedMs": 100, "ToleranceMs": 0})
    assert result["status"] == "pass"
    result, _ = _check(table, onsets, {"From": "a", "To": "b", "MinMs": 100, "MaxMs": 100})
    assert result["status"] == "pass"
    result, _ = _check(table, onsets, {"From": "a", "To": "b", "ExpectedMs": 99, "ToleranceMs": 0.5})
    assert result["status"] == "violations" and result["n_violations"] == 2


# ---------------------------------------------------------------------------
# Events table and JSON sidecar of a recording
# ---------------------------------------------------------------------------
def _dataset(tmp_path, files):
    for name in ["dataset_description.json", *files]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}" if name.endswith(".json") else "onset\tduration\n")
    entities = {"subject": "01", "session": "01", "task": "x", "run": "01", "acquisition": None}
    return SimpleNamespace(entities=entities)


def _names(result):
    table, sidecar, scope = result
    return (Path(table).name if table else None, Path(sidecar).name if sidecar else None)


RUN = "sub-01/ses-01/meg/sub-01_ses-01_task-x_run-01_events"


def test_pair_at_the_same_level(tmp_path):
    raw = _dataset(tmp_path, [RUN + ".tsv", RUN + ".json", "task-x_events.json"])
    assert _names(resolve_events_pair_with_joint_fallback(raw, str(tmp_path))) == (
        "sub-01_ses-01_task-x_run-01_events.tsv", "sub-01_ses-01_task-x_run-01_events.json")


def test_run_table_inherits_the_dataset_level_json(tmp_path):
    raw = _dataset(tmp_path, [RUN + ".tsv", "task-x_events.json"])
    table, sidecar, scope = resolve_events_pair_with_joint_fallback(raw, str(tmp_path))
    assert _names((table, sidecar, scope)) == ("sub-01_ses-01_task-x_run-01_events.tsv", "task-x_events.json")
    assert scope["run"] == "01"

    raw = _dataset(tmp_path / "second", [RUN + ".tsv", "events.json"])
    assert _names(resolve_events_pair_with_joint_fallback(raw, str(tmp_path / "second"))) == (
        "sub-01_ses-01_task-x_run-01_events.tsv", "events.json")


def test_a_pair_at_one_level_wins_over_inheritance(tmp_path):
    # as before this change: the level that holds both files is used, even if a more specific table exists
    raw = _dataset(tmp_path, [RUN + ".tsv", "task-x_events.tsv", "task-x_events.json"])
    assert _names(resolve_events_pair_with_joint_fallback(raw, str(tmp_path))) == (
        "task-x_events.tsv", "task-x_events.json")


def test_no_table_or_no_json_gives_nothing(tmp_path):
    raw = _dataset(tmp_path / "a", [RUN + ".tsv"])
    assert resolve_events_pair_with_joint_fallback(raw, str(tmp_path / "a")) == (None, None, None)
    raw = _dataset(tmp_path / "b", [RUN + ".json", "task-x_events.json"])
    assert resolve_events_pair_with_joint_fallback(raw, str(tmp_path / "b")) == (None, None, None)
    # the JSON of another task or of a more specific level is never borrowed
    raw = _dataset(tmp_path / "c", ["task-x_events.tsv", RUN + ".json", "task-y_events.json"])
    assert resolve_events_pair_with_joint_fallback(raw, str(tmp_path / "c")) == (None, None, None)


def test_dataset_level_task_files_are_found(tmp_path):
    # task-<label>_events.* at the dataset root, before events.* (MNE-BIDS does not list files without a subject)
    raw = _dataset(tmp_path, ["task-x_events.tsv", "task-x_events.json", "events.tsv", "events.json",
                              "task-y_events.tsv", "task-y_events.json"])
    assert _names(resolve_events_pair_with_joint_fallback(raw, str(tmp_path))) == (
        "task-x_events.tsv", "task-x_events.json")
    sidecar, scope = resolve_events_json_with_fallback(raw, str(tmp_path))
    assert Path(sidecar).name == "task-x_events.json" and scope["task"] == "x"

    raw = _dataset(tmp_path / "root", ["events.csv", "events.json", "task-y_events.json"])
    assert _names(resolve_events_pair_with_joint_fallback(raw, str(tmp_path / "root"))) == ("events.csv", "events.json")
    sidecar, scope = resolve_events_json_with_fallback(raw, str(tmp_path / "root"))
    assert Path(sidecar).name == "events.json" and scope["task"] is None


def test_json_resolver_prefers_the_most_specific_level(tmp_path):
    raw = _dataset(tmp_path, [RUN + ".json", "task-x_events.json", "events.json"])
    sidecar, scope = resolve_events_json_with_fallback(raw, str(tmp_path))
    assert Path(sidecar).name == "sub-01_ses-01_task-x_run-01_events.json"
