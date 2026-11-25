# tests/test_photodiode_timing.py
"""Unit tests of the photodiode stage (23) that need no recording: how the trigger
codes of a binary-coded experiment are read from the events.json sidecars and from
the configuration, and which stage-8 detail table a recording is paired with."""
import importlib.util
from pathlib import Path

import pytest

_SCRIPT = (Path(__file__).resolve().parents[1] / "pipeline" / "mne_pipelines" / "kit_general_pipelines"
           / "23-kit_photodiode_timing.py")
_spec = importlib.util.spec_from_file_location("kit_photodiode_timing", _SCRIPT)
pd23 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pd23)

SIDECAR = {
    "TriggerMode": "binary_coded",
    "TriggerCodes": {
        "7": {"TrialType": "exp_start", "Modality": "visual", "PhotodiodePatch": False},
        "25": {"TrialType": "fixation", "Modality": "visual", "PhotodiodePatch": True},
        "41": {"TrialType": "fixation", "Modality": "visual", "PhotodiodePatch": True},
        "3": {"TrialType": "press", "Modality": "response", "PhotodiodePatch": True},
        "x": {"TrialType": "not a code"},
    },
}


@pytest.mark.parametrize("value, number", [
    (25, 25), ("25", 25), (" 25 ", 25), ("25.0", 25), ("code_25", 25), ("x25", 25),
    (0, None), ("0", None), ("2.5", None), ("fixation", None), (True, None), ("", None),
])
def test_code_number(value, number):
    assert pd23.code_number(value) == number


def test_trigger_codes_reads_modality_and_patch():
    codes = pd23.trigger_codes(SIDECAR)
    assert sorted(codes) == [3, 7, 25, 41]
    assert codes[25] == {"name": "fixation", "modality": "visual", "patch": True}
    assert codes[7]["patch"] is False and codes[3]["modality"] == "response"
    assert pd23.trigger_codes({"TriggerCodes": {"5": {}}})[5] == {"name": "5", "modality": "", "patch": None}
    assert pd23.trigger_codes({}) == {}


def test_codes_from_setting_takes_numbers_names_and_all():
    codes = pd23.trigger_codes(SIDECAR)
    assert pd23.codes_from_setting(None, codes) is None
    assert pd23.codes_from_setting("all", codes) == pd23.ALL_CODES
    assert pd23.codes_from_setting([25, "41"], codes) == {25, 41}
    assert pd23.codes_from_setting("fixation", codes) == {25, 41}        # every code of that event
    assert pd23.codes_from_setting(["Fixation", 7], codes) == {7, 25, 41}
    assert pd23.codes_from_setting([99], codes) == {99}                  # a code the sidecar does not name
    with pytest.raises(ValueError):
        pd23.codes_from_setting(["stimuli"], codes)


def test_codes_text_gathers_codes_by_event_name():
    codes = pd23.trigger_codes(SIDECAR)
    assert pd23.codes_text({41, 25, 7, 99}, codes) == "exp_start (7); fixation (25, 41); 99"
    assert pd23.codes_text(set(), codes) == ""


def test_sidecars_merge_trigger_codes_per_code(tmp_path):
    import json
    meg = tmp_path / "sub-01" / "ses-01" / "meg"
    meg.mkdir(parents=True)
    (tmp_path / "task-x_events.json").write_text(json.dumps({
        "Photodiode": {"Used": True, "Channel": "KIT232"},
        "TriggerCodes": {"25": {"TrialType": "fixation", "Modality": "visual"}, "3": {"TrialType": "press"}}}))
    raw = meg / "sub-01_ses-01_task-x_run-01_meg.con"
    (meg / "sub-01_ses-01_task-x_run-01_events.json").write_text(json.dumps({
        "TriggerMode": "binary_coded", "TriggerCodes": {"25": {"PhotodiodePatch": True}}}))
    meta, used = pd23.merged_sidecar(tmp_path, {"subject": "01", "session": "01", "task": "x", "run": "01"}, raw)
    assert len(used) == 2 and meta["TriggerMode"] == "binary_coded" and meta["Photodiode"]["Used"] is True
    assert meta["TriggerCodes"]["25"] == {"TrialType": "fixation", "Modality": "visual", "PhotodiodePatch": True}
    assert meta["TriggerCodes"]["3"] == {"TrialType": "press"}


def test_stage8_detail_is_looked_up_in_the_stage_of_the_trigger_mode(tmp_path):
    name = "sub-01_ses-01_task-x_run-01_desc-autopulses_events_detail.tsv"
    for stage in (pd23.STAGE8_SINGLE_CHANNEL, pd23.STAGE8_MULTI_CHANNEL):
        folder = tmp_path / "derivatives" / stage / "sub-01" / "ses-01"
        folder.mkdir(parents=True)
        (folder / name).write_text("sample\n")
    raw = tmp_path / "sub-01" / "ses-01" / "meg" / "sub-01_ses-01_task-x_run-01_meg.con"
    single, _ = pd23.stage8_detail_for(tmp_path, raw, "autopulses")
    multi, _ = pd23.stage8_detail_for(tmp_path, raw, "autopulses", pd23.STAGE8_MULTI_CHANNEL)
    assert pd23.STAGE8_SINGLE_CHANNEL in single.parts and pd23.STAGE8_MULTI_CHANNEL in multi.parts
    missing, candidates = pd23.stage8_detail_for(tmp_path, raw, "other", pd23.STAGE8_MULTI_CHANNEL)
    assert missing is None and candidates == []


def test_settings_accept_the_code_lists():
    settings = pd23.photodiode_settings({"photodiode": {"visual_codes": "all", "measure_codes": [25, 41]}})
    assert settings["visual_codes"] == "all" and settings["measure_codes"] == [25, 41]
    assert pd23.photodiode_settings({})["visual_codes"] is None
    assert "binary_coded" in pd23.MULTI_CHANNEL_MODES and "single_channel" not in pd23.MULTI_CHANNEL_MODES
