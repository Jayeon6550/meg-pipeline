"""Stimulus lists and output files for the masked priming experiment.

Lists
-----
``load_trials(user_cfg, list_name, base_dir)`` reads one list CSV and returns
plain dicts, one per trial, already translated to the vocabulary used by the
experiment: ``prime``, ``target``, ``condition``, ``correct`` ('word' |
'nonword') and ``extra`` (other columns kept for the behavioural file). The
trigger lines are not per trial: every main trial sends the prime, target and
response pulses of ``mp_config.EVENT_LINES``.

Output (BIDS-like, same layout as the lab's Psychtoolbox tasks)
---------------------------------------------------------------
::

    <output_root>/<user>/
        dataset_description.json, README
        sub-<ID>/ses-<SS>/beh/<base>_beh.tsv + .json      one row per trial
        sub-<ID>/ses-<SS>/meg/<base>_events.tsv + .json   one row per trigger pulse sent
        sourcedata/sub-<ID>/ses-<SS>/beh/<base>_desc-snapshot_beh.json
                                        <base>_desc-console_log.txt
                                        <base>_desc-psychopy_log.txt

``<base>`` is ``sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>``. The
``onset`` column of ``events.tsv`` is left ``n/a``: it is filled from the
trigger channels of the MEG recording during preprocessing (lab convention,
see docs "Define your events and trigger protocol").
"""

import csv
import datetime as _dt
import json
import os
import re

from mp_config import CODE_VERSION, TASK_LONG_NAME, TASK_NAME


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------
def read_csv_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        rows = []
        for raw in reader:
            row = {}
            for key, val in raw.items():
                if key is None:
                    continue
                row[key.strip()] = (val or "").strip()
            if any(row.values()):
                rows.append(row)
    return rows


def _translate_correct(value, keys):
    v = (value or "").strip().lower()
    inverse = {str(k).lower(): kind for kind, k in keys.items()}
    if v in inverse:
        return inverse[v]
    if v in ("word", "nonword", "non-word", "pseudoword", "pw", "w"):
        return {"word": "word", "w": "word"}.get(v, "nonword")
    if v in ("", "none", "n/a"):
        return None
    raise ValueError("Cannot translate correct answer %r with keys %r" % (value, keys))


def load_trials(user_cfg, list_name, base_dir, practice=False):
    """Return (trials, path). ``practice=True`` loads the practice file."""
    if practice:
        fname = user_cfg["practice_file"]
        columns = user_cfg.get("practice_columns", user_cfg["columns"])
    else:
        fname = user_cfg["list_file"].format(list=list_name)
        columns = user_cfg["columns"]
    path = os.path.join(base_dir, user_cfg["lists_dir"], fname)
    rows = read_csv_rows(path)
    trials = []
    for i, row in enumerate(rows):
        for key in ("prime", "target", "condition", "correct"):
            if columns[key] not in row:
                raise ValueError("%s: column %r missing (row %d has %s)"
                                 % (path, columns[key], i + 2, sorted(row)))
        extra = {c: row.get(c, "") for c in columns.get("extra", []) if c in row}
        trials.append({
            "phase": "practice" if practice else "main",
            "list": "practice" if practice else str(list_name),
            "source_row": i + 2,            # 1-based line in the csv (header = 1)
            "prime": row[columns["prime"]],
            "target": row[columns["target"]],
            "condition": row[columns["condition"]],
            "correct": _translate_correct(row[columns["correct"]], user_cfg["keys"]),
            "extra": extra,
        })
    return trials, path


def check_user_lists(user_cfg, base_dir):
    """Validate every list of a user. Returns a list of problem strings."""
    problems = []
    try:
        trials, path = load_trials(user_cfg, None, base_dir, practice=True)
        if not trials:
            problems.append("practice file is empty")
        for t in trials:
            if t["correct"] is None:
                problems.append("practice row %d has no correct answer" % t["source_row"])
    except Exception as exc:   # noqa: BLE001
        problems.append("practice file: %s" % exc)
    for name in user_cfg["lists"]:
        try:
            trials, path = load_trials(user_cfg, name, base_dir)
        except Exception as exc:   # noqa: BLE001
            problems.append("list %s: %s" % (name, exc))
            continue
        if not trials:
            problems.append("list %s is empty" % name)
        for t in trials:
            if t["correct"] is None:
                problems.append("list %s row %d: no correct answer" % (name, t["source_row"]))
            if not t["prime"] or not t["target"]:
                problems.append("list %s row %d: empty prime or target" % (name, t["source_row"]))
    return problems


# ---------------------------------------------------------------------------
# Output paths
# ---------------------------------------------------------------------------
def bids_label(value, entity):
    label = re.sub(r"[^A-Za-z0-9]", "", str(value or ""))
    if not label:
        raise ValueError("%s label is empty after removing non-alphanumerics" % entity)
    return label


def next_run(root, subject, session):
    sub_ses = os.path.join(root, "sub-" + subject, "ses-" + session)
    run = 1
    while True:
        base = "sub-%s_ses-%s_task-%s_run-%02d" % (subject, session, TASK_NAME, run)
        if not os.path.exists(os.path.join(sub_ses, "beh", base + "_beh.tsv")) and \
           not os.path.exists(os.path.join(root, "sourcedata", "sub-" + subject,
                                           "ses-" + session, "beh",
                                           base + "_desc-console_log.txt")):
            return run
        run += 1
        if run > 99:
            raise RuntimeError("More than 99 runs for this subject/session")


def make_paths(root, subject, session, run, create=True):
    subject = bids_label(subject, "subject")
    session = bids_label(session, "session")
    base = "sub-%s_ses-%s_task-%s_run-%02d" % (subject, session, TASK_NAME, int(run))
    sub_ses = os.path.join("sub-" + subject, "ses-" + session)
    paths = {
        "root": root,
        "base": base,
        "subject": subject,
        "session": session,
        "run": int(run),
        "beh_dir": os.path.join(root, sub_ses, "beh"),
        "meg_dir": os.path.join(root, sub_ses, "meg"),
        "source_dir": os.path.join(root, "sourcedata", sub_ses, "beh"),
    }
    paths["beh"] = os.path.join(paths["beh_dir"], base + "_beh.tsv")
    paths["beh_json"] = os.path.join(paths["beh_dir"], base + "_beh.json")
    paths["events"] = os.path.join(paths["meg_dir"], base + "_events.tsv")
    paths["events_json"] = os.path.join(paths["meg_dir"], base + "_events.json")
    paths["snapshot"] = os.path.join(paths["source_dir"], base + "_desc-snapshot_beh.json")
    paths["console_log"] = os.path.join(paths["source_dir"], base + "_desc-console_log.txt")
    paths["psychopy_log"] = os.path.join(paths["source_dir"], base + "_desc-psychopy_log.txt")
    if create:
        for d in (paths["beh_dir"], paths["meg_dir"], paths["source_dir"]):
            os.makedirs(d, exist_ok=True)
        write_dataset_files(root)
    return paths


def write_dataset_files(root):
    desc = os.path.join(root, "dataset_description.json")
    if not os.path.exists(desc):
        write_json(desc, {
            "Name": TASK_LONG_NAME + " - stimulus computer logs",
            "BIDSVersion": "1.8.0",
            "DatasetType": "raw",
            "GeneratedBy": [{
                "Name": "masked-priming-experiment (PsychoPy)",
                "Version": CODE_VERSION,
                "Description": "NYUAD MEG lab experiments/psychopy/masked-priming-experiment",
            }],
        })
    readme = os.path.join(root, "README")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as fh:
            fh.write(
                "Stimulus-computer logs of the masked priming lexical decision task.\n"
                "beh/*_beh.tsv: one row per trial. meg/*_events.tsv: one row per trigger\n"
                "pulse sent to the KIT system (onset is filled from the recording during\n"
                "preprocessing). sourcedata/: configuration snapshot and console logs.\n")


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------
def _fmt(value):
    if value is None or value == "":
        return "n/a"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return "%.6f" % value
    if isinstance(value, (list, tuple)):
        return ",".join(str(v) for v in value)
    return str(value)


def write_tsv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write("\t".join(columns) + "\n")
        for row in rows:
            fh.write("\t".join(_fmt(row.get(c)) for c in columns) + "\n")


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
        fh.write("\n")


BEH_COLUMNS = [
    "trial_index", "phase", "list", "prime", "target", "condition",
    "correct_response", "response", "response_button", "response_time",
    "correct", "triggers_sent",
    "mask_onset", "prime_onset", "target_onset", "target_offset",
    "mask_frames", "prime_frames", "target_frames", "iti_s",
    "prime_trigger_time", "target_trigger_time", "response_trigger_time",
    "response_trigger_delay_frames", "frames_dropped",
]
EVENTS_COLUMNS = [
    "onset", "duration", "trial_type", "channel", "value", "trial_index", "phase",
    "condition", "prime", "target", "stim_time", "delay_frames", "response",
    "response_time", "sent",
]


def beh_json(user, mode, timing_info):
    return {
        "TaskName": TASK_NAME,
        "TaskDescription": TASK_LONG_NAME + " (user %s, mode %s)" % (user, mode),
        "trial_index": {"Description": "0-based trial index within the phase"},
        "phase": {"Levels": {"practice": "practice trials, no triggers", "main": "experiment"}},
        "list": {"Description": "stimulus list presented"},
        "condition": {"Description": "condition column of the list (see snapshot for the trigger map)"},
        "correct_response": {"Levels": {"word": "target is a word", "nonword": "target is not a word"}},
        "response": {"Levels": {"word": "word response", "nonword": "non-word response",
                                "n/a": "no response within the response window"}},
        "response_button": {"Description": "button or key that produced the response"},
        "response_time": {"Description": "seconds from the target onset flip to the press",
                          "Units": "s"},
        "correct": {"Description": "1 correct, 0 wrong, n/a no response"},
        "triggers_sent": {"Description": "1 if this trial sent trigger pulses (main trials with triggers on)"},
        "mask_onset": {"Description": "PsychoPy global clock time of the mask onset flip", "Units": "s"},
        "prime_onset": {"Units": "s"},
        "target_onset": {"Units": "s"},
        "target_offset": {"Units": "s"},
        "iti_s": {"Description": "blank inter-trial interval before this trial", "Units": "s"},
        "frames_dropped": {"Description": "frames whose flip came more than 1.5 frames after the previous one"},
        "Timing": timing_info,
    }


def events_json():
    return {
        "onset": {"Description": "n/a here: filled from the KIT trigger channels during preprocessing",
                  "Units": "s"},
        "duration": {"Description": "trigger pulse duration", "Units": "s"},
        "trial_type": {"Description": "prime, target, response_word or response_nonword"},
        "channel": {"Description": "KIT trigger channel pulsed (224-231)"},
        "condition": {"Description": "condition column of the stimulus list for this trial"},
        "value": {"Description": "DataPixx 24-bit digital output value written for the pulse"},
        "stim_time": {"Description": "PsychoPy global clock time of the flip carrying the pulse",
                      "Units": "s"},
        "delay_frames": {"Description": "frames between the request and the pulse (0 for prime and target onsets)"},
        "sent": {"Description": "1 if the pulse was written to the DataPixx, 0 if triggers were off"},
    }


def snapshot(spec, user_cfg, mode_cfg, timing, display, extra):
    data = {
        "code_version": CODE_VERSION,
        "created": _dt.datetime.now().isoformat(timespec="seconds"),
        "spec": spec,
        "user": user_cfg,
        "mode": mode_cfg,
        "timing": timing,
        "display": display,
    }
    data.update(extra)
    return data
