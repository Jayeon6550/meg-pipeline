# tests/test_meg160_calm.py
"""Unit tests of stage 0 (MEG160 CALM) that need neither MEG160 nor data."""
import importlib.util
from dataclasses import replace
from pathlib import Path

import pytest
from mne_bids import BIDSPath

from pipeline.mne_pipelines.kit_general_pipelines import meg160_calm as m
from pipeline.mne_pipelines.kit_general_pipelines.utilities import BidsSelection

STAGE_DIR = Path(__file__).resolve().parents[1] / "pipeline" / "mne_pipelines" / "kit_general_pipelines"

WEIGHTS = """Noise estimation of ch.#000:  [ch.#208] *   0.481625  +  [ch.#209] *  -0.356631  +  [ch.#210] *  -0.601728  +   -8.445978  [A/D]
Noise estimation of ch.#032:  [ch.#208] *  -0.151049  +  [ch.#209] *  -0.062797  +  [ch.#210] *  -0.454887  +   15.244112  [A/D]
some other line
"""


def test_parse_weights_reads_channels_weights_and_offset():
    rows = m.parse_weights(WEIGHTS)
    assert [r["channel"] for r in rows] == [0, 32]
    assert rows[0]["weights"] == {208: 0.481625, 209: -0.356631, 210: -0.601728}
    assert rows[0]["offset"] == pytest.approx(-8.445978)
    assert rows[1]["offset"] == pytest.approx(15.244112)


def _params(**changes):
    base = m.CalmParameters(method="CALM", environmental_noise=True, sensor_noise=False, channels="MEG Channel",
                            reference_channels="208,209,210", start_ms="0", end_ms="10000", range="fixed")
    return replace(base, **changes)


def test_prefilled_range_is_compared_as_whole_recording():
    short, long = _params(end_ms="10000"), _params(end_ms="852000")
    assert short.signature() != long.signature()            # the record keeps the numbers
    assert short.consistency_key() == long.consistency_key()  # the warning ignores the length


def test_overridden_range_and_references_change_the_consistency_key():
    assert _params(end_ms="5000", overridden=["end_ms"]).consistency_key() != _params().consistency_key()
    assert _params(reference_channels="208,209").consistency_key() != _params().consistency_key()


def test_output_name_puts_proc_before_split():
    raw = BIDSPath(root="C:/data", subject="Y0312", task="kidlang", split="01", suffix="meg",
                   extension=".con", datatype="meg")
    out = raw.copy().update(processing="CALMnoisereduction")
    assert out.basename == "sub-Y0312_task-kidlang_proc-CALMnoisereduction_split-01_meg.con"
    assert Path(out.fpath).parent == Path(raw.fpath).parent


def test_stage_ignores_the_processing_selector_but_keeps_the_others():
    cfg = {"bids_selection": {"processings": ["CALMnoisereduction"], "exclude": {"runs": ["03"]}}}
    selection = BidsSelection.from_config(cfg)
    selection = replace(selection, processings=None, exclude={**selection.exclude, "processings": None})
    assert selection.matches({"subject": "01", "task": "a", "run": "02"})
    assert not selection.matches({"subject": "01", "task": "a", "run": "03"})


def test_stage_script_imports_and_declares_its_summary():
    spec = importlib.util.spec_from_file_location("stage0", STAGE_DIR / "0-kit_meg160_calm_noise_reduction.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.SUMMARY_NAME == "calm_summary.csv"
    assert {"status", "origin", "output_con", "provenance"} <= set(module.SUMMARY_COLUMNS)
    assert module.DEFAULT_EXE.name == m.EXE_NAME


def _stage_module():
    spec = importlib.util.spec_from_file_location("stage0_helpers", STAGE_DIR / "0-kit_meg160_calm_noise_reduction.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_robust_fit_recovers_calm_weights_and_flags_16bit_wraps():
    import numpy as np

    stage = _stage_module()
    rng = np.random.default_rng(0)
    step = 1.0  # one A/D count (fT)
    n = 5000
    refs = np.cumsum(rng.normal(0, 20, (n, 3)), axis=0)       # slow environmental noise on 3 references
    weights, offset = np.array([0.48, -0.36, -0.60]), -8.4
    true_removed = refs @ weights + offset
    x = np.round(rng.normal(0, 200, n))                       # raw sensor in counts
    y = np.round(x - true_removed)                            # MEG160 rounds the CALM output
    wrapped = np.zeros(n, bool)
    wrapped[[100, 101, 2500]] = True
    y[wrapped] -= stage.WRAP_COUNTS * step                     # 16-bit overflow
    design = np.c_[refs, np.ones(n)]
    removed = x - y

    coef, rows = stage._robust_calm_fit(removed, design, step, np.ones(n, bool))
    assert coef[:3] == pytest.approx(weights, abs=1e-3)
    assert not rows[wrapped].any() and rows[~wrapped].all()
    resid = removed - design @ coef
    assert np.sqrt(np.mean(resid[rows] ** 2)) == pytest.approx(1 / np.sqrt(12), abs=0.03)  # rounding only
    assert (np.abs(np.abs(resid[wrapped]) - stage.WRAP_COUNTS * step) <= 3 * step).all()


def test_ad_step_is_one_count():
    import numpy as np

    stage = _stage_module()
    values = np.array([0, 3, 4, 10, -2, 4, 7]) * 0.9424
    assert stage._ad_step(values) == pytest.approx(0.9424)
