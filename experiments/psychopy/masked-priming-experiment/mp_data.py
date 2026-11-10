"""Stimulus lists and output files for the masked priming experiment.

Lists
-----
The lists of a project are not registered anywhere: ``discover_lists`` returns
the files of the project's folder whose name fits the project's ``list_file``
pattern, so adding or removing a list is adding or removing a CSV file.
``check_list`` finds the problems that would break a run, and
``list_fingerprint`` / ``validation_status`` tell whether a list was approved
with ``validate_lists.py`` and is unchanged since (approvals are stored in
``projects/<project>/validation.json``).

``load_trials(project_cfg, list_name, base_dir)`` reads one list CSV and returns
plain dicts, one per trial, already translated to the vocabulary used by the
experiment: ``prime``, ``target``, ``condition``, ``correct`` ('word' |
'nonword') and ``extra`` (other columns kept for the behavioural file). The
trigger lines are not per trial: every main trial sends the prime, target and
response pulses of ``mp_config.EVENT_LINES``.

Output (BIDS-like, same layout as the lab's Psychtoolbox tasks)
---------------------------------------------------------------
::

    <output_root>/<project>/
        dataset_description.json, README
        sub-<ID>/ses-<SS>/beh/<base>_beh.tsv + .json      one row per trial
        sub-<ID>/ses-<SS>/meg/<base>_events.tsv + .json   one row per trigger pulse sent
        sourcedata/sub-<ID>/ses-<SS>/beh/<base>_desc-snapshot_beh.json
                                        <base>_desc-console_log.txt
                                        <base>_desc-psychopy_log.txt
        sourcedata/sub-<ID>/ses-<SS>/eyetrack/<base>_eyetrack.edf   (eye tracker on)

``<base>`` is ``sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>``. The
``onset`` column of ``events.tsv`` is left ``n/a``: it is filled from the
trigger channels of the MEG recording during preprocessing (lab convention,
see docs "Define your events and trigger protocol").
"""

import csv
import datetime as _dt
import hashlib
import json
import os
import re

from mp_config import CODE_VERSION, TASK_LONG_NAME, TASK_NAME

VALIDATION_FILE = "validation.json"       # one per project, next to the lists
LIST_NAME_PATTERN = r"[A-Za-z0-9_-]+"     # what may replace {list} in a list file name
STATUS_TEXT = {                           # validation_status() -> words for the screens
    "validated": "validated",
    "changed": "changed since validation",
    "not validated": "not validated",
}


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


def load_trials(project_cfg, list_name, base_dir, practice=False):
    """Return (trials, path). ``practice=True`` loads the practice file."""
    if practice:
        path = os.path.join(base_dir, project_cfg["lists_dir"], project_cfg["practice_file"])
        columns = project_cfg.get("practice_columns", project_cfg["columns"])
    else:
        path = list_path(project_cfg, list_name, base_dir)
        columns = project_cfg["columns"]
    rows = read_csv_rows(path)
    trials = []
    for i, row in enumerate(rows):
        for key in ("prime", "target", "condition", "correct"):
            if columns[key] not in row:
                raise ValueError("%s: column %r missing (row %d has %s)"
                                 % (path, columns[key], i + 2, sorted(row)))
        extra = {c: row.get(c, "") for c in columns.get("extra", []) if c in row}
        try:
            correct = _translate_correct(row[columns["correct"]], project_cfg["keys"])
        except ValueError as exc:
            raise ValueError("%s: row %d: %s" % (path, i + 2, exc))
        trials.append({
            "phase": "practice" if practice else "main",
            "list": "practice" if practice else str(list_name),
            "source_row": i + 2,            # 1-based line in the csv (header = 1)
            "prime": row[columns["prime"]],
            "target": row[columns["target"]],
            "condition": row[columns["condition"]],
            "correct": correct,
            "extra": extra,
        })
    return trials, path


# ---------------------------------------------------------------------------
# Which lists exist (auto-detected), checks, fingerprint
# ---------------------------------------------------------------------------
def _natural_key(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", str(name))]


def _list_pattern(project_cfg):
    template = str(project_cfg["list_file"])
    if template.count("{list}") != 1:
        raise ValueError("list_file %r must contain {list} exactly once" % template)
    head, tail = template.split("{list}")
    return head, tail


def discover_lists(project_cfg, base_dir, with_ignored=False):
    """Names of the lists present in the project's folder, in natural order.

    A file is a list when its name is the project's ``list_file`` pattern with
    ``{list}`` replaced by a name made of letters, digits, ``_`` or ``-``
    (``..._list5.csv`` -> ``5``). The practice file is never a list. Files
    that fit the pattern but have another kind of name (``..._list1 - Copy.csv``)
    are ignored; ``with_ignored=True`` also returns their file names.
    """
    head, tail = _list_pattern(project_cfg)
    folder = os.path.join(base_dir, project_cfg["lists_dir"])
    practice = str(project_cfg.get("practice_file", "")).lower()
    try:
        files = sorted(os.listdir(folder))
    except OSError:
        files = []
    names, ignored = [], []
    for fname in files:
        low = fname.lower()
        if low == practice or not os.path.isfile(os.path.join(folder, fname)):
            continue
        if not (low.startswith(head.lower()) and low.endswith(tail.lower())
                and len(fname) > len(head) + len(tail)):
            continue
        name = fname[len(head):len(fname) - len(tail)]
        if not re.fullmatch(LIST_NAME_PATTERN, name):
            ignored.append(fname)
        elif name not in names:
            names.append(name)
    names.sort(key=_natural_key)
    return (names, ignored) if with_ignored else names


def list_path(project_cfg, list_name, base_dir):
    """Path of a list file (upper / lower case of the file name is tolerated)."""
    head, tail = _list_pattern(project_cfg)
    folder = os.path.join(base_dir, project_cfg["lists_dir"])
    fname = head + str(list_name) + tail
    if not os.path.exists(os.path.join(folder, fname)):
        try:
            for other in os.listdir(folder):
                if other.lower() == fname.lower():
                    fname = other
                    break
        except OSError:
            pass
    return os.path.join(folder, fname)


def list_fingerprint(project_cfg, list_name, base_dir):
    """SHA-256 of what the experiment reads from a list.

    It covers every row and column of the CSV (rows in file order) and how the
    prime / target / condition / correct columns and the answer keys are
    interpreted. Line endings, a byte-order mark, blanks around a value, empty
    rows and the order of the columns do not change it, so the same list has
    the same fingerprint on every computer.
    """
    rows = read_csv_rows(list_path(project_cfg, list_name, base_dir))
    columns = project_cfg["columns"]
    payload = {
        "rows": [sorted(row.items()) for row in rows],
        "columns": {key: columns[key] for key in ("prime", "target", "condition", "correct")},
        "keys": {kind: str(key).lower() for kind, key in project_cfg["keys"].items()},
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_practice(project_cfg, base_dir):
    """Problems of the project's practice file (empty list = fine)."""
    problems = []
    try:
        trials, _ = load_trials(project_cfg, None, base_dir, practice=True)
    except UnicodeDecodeError:
        return ["practice file: not UTF-8 text (in Excel, save as 'CSV UTF-8')"]
    except Exception as exc:   # noqa: BLE001
        return ["practice file: %s" % exc]
    if not trials:
        problems.append("practice file is empty")
    for t in trials:
        if t["correct"] is None:
            problems.append("practice row %d has no correct answer" % t["source_row"])
    return problems


def check_list(project_cfg, list_name, base_dir):
    """Check one list.

    Returns ``{'list', 'file', 'path', 'problems', 'summary', 'fingerprint'}``.
    ``problems`` are the things that would break a run or leave trials that
    cannot be scored (file unreadable, column missing, correct answer not
    understood or empty, empty prime or target, no trial). ``summary`` (trial
    count, word / non-word split, trials per condition) and ``fingerprint``
    are ``None`` when the file cannot be read at all.
    """
    path = list_path(project_cfg, list_name, base_dir)
    out = {"list": str(list_name), "file": os.path.basename(path), "path": path,
           "problems": [], "summary": None, "fingerprint": None}
    try:
        trials, _ = load_trials(project_cfg, list_name, base_dir)
        out["fingerprint"] = list_fingerprint(project_cfg, list_name, base_dir)
    except UnicodeDecodeError:
        out["problems"].append("not UTF-8 text (in Excel, save as 'CSV UTF-8')")
        return out
    except Exception as exc:   # noqa: BLE001
        out["problems"].append(str(exc).replace(path + ": ", ""))
        return out
    if not trials:
        out["problems"].append("the list is empty")
    conditions = {}
    for t in trials:
        if t["correct"] is None:
            out["problems"].append("row %d: no correct answer" % t["source_row"])
        if not t["prime"] or not t["target"]:
            out["problems"].append("row %d: empty prime or target" % t["source_row"])
        conditions[t["condition"]] = conditions.get(t["condition"], 0) + 1
    out["summary"] = {
        "n_trials": len(trials),
        "n_word": sum(1 for t in trials if t["correct"] == "word"),
        "n_nonword": sum(1 for t in trials if t["correct"] == "nonword"),
        "conditions": conditions,
    }
    return out


def describe_check(result, max_problems=12):
    """Lines of text for a ``check_list`` result (summary, then problems)."""
    lines = []
    s = result["summary"]
    if s:
        lines.append("%d trials: %d word, %d non-word" % (s["n_trials"], s["n_word"], s["n_nonword"]))
        lines.append("Trials per condition:")
        for cond, n in s["conditions"].items():
            lines.append("    %s: %d" % (cond or "(empty)", n))
    problems = result["problems"]
    if problems:
        lines.append("%d problem%s:" % (len(problems), "" if len(problems) == 1 else "s"))
        for p in problems[:max_problems]:
            lines.append("  - " + p)
        if len(problems) > max_problems:
            lines.append("  ... and %d more" % (len(problems) - max_problems))
    return lines


def check_project_lists(project_cfg, base_dir):
    """Validate the practice file and every list found for a project. Returns a
    list of problem strings."""
    problems = check_practice(project_cfg, base_dir)
    names = discover_lists(project_cfg, base_dir)
    if not names:
        problems.append("no list file matching %s in %s"
                        % (str(project_cfg["list_file"]).replace("{list}", "*"), project_cfg["lists_dir"]))
    for name in names:
        for p in check_list(project_cfg, name, base_dir)["problems"]:
            problems.append("list %s: %s" % (name, p))
    return problems


# ---------------------------------------------------------------------------
# Approval records (written by validate_lists.py, read by main.py)
# ---------------------------------------------------------------------------
def validation_path(project_cfg, base_dir):
    return os.path.join(base_dir, project_cfg["lists_dir"], VALIDATION_FILE)


def load_validation(project_cfg, base_dir):
    """The ``{list name: record}`` dict of the project's validation file ({} if none)."""
    try:
        with open(validation_path(project_cfg, base_dir), encoding="utf-8") as fh:
            lists = json.load(fh).get("lists", {})
    except (OSError, ValueError, AttributeError):
        return {}
    return lists if isinstance(lists, dict) else {}


def validation_status(project_cfg, list_name, base_dir, fingerprint=None):
    """Return ``(status, record)``.

    ``'validated'``: the list was approved and is unchanged since.
    ``'changed'``: it was approved, but the list (or the way its columns /
    answer keys are read) is different now. ``'not validated'``: no record.
    """
    record = load_validation(project_cfg, base_dir).get(str(list_name))
    if not isinstance(record, dict):
        return "not validated", None
    if fingerprint is None:
        try:
            fingerprint = list_fingerprint(project_cfg, list_name, base_dir)
        except Exception:   # noqa: BLE001
            return "changed", record
    return ("validated" if record.get("fingerprint") == fingerprint else "changed"), record


def record_validation(project_cfg, list_name, base_dir, result, validated_by=""):
    """Store the approval of a list checked with ``check_list``. Records of
    lists that are no longer in the folder are dropped. Returns the file path."""
    if result["problems"] or not result["fingerprint"]:
        raise ValueError("list %s has problems and cannot be approved" % list_name)
    present = discover_lists(project_cfg, base_dir)
    records = {name: rec for name, rec in load_validation(project_cfg, base_dir).items()
               if name in present}
    record = {
        "file": result["file"],
        "fingerprint": result["fingerprint"],
        "validated": _dt.datetime.now().isoformat(timespec="seconds"),
        "validated_by": str(validated_by or "").strip(),
        "code_version": CODE_VERSION,
    }
    record.update(result["summary"])
    records[str(list_name)] = record
    path = validation_path(project_cfg, base_dir)
    write_json(path, {
        "description": ("Approvals of the stimulus lists in this folder, written by "
                        "validate_lists.py. Do not edit by hand: main.py compares each "
                        "fingerprint with the list file before a run."),
        "lists": {name: records[name] for name in sorted(records, key=_natural_key)},
    })
    return path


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
        # created by the experiment only when the eye tracker is on
        "eye_dir": os.path.join(root, "sourcedata", sub_ses, "eyetrack"),
    }
    paths["beh"] = os.path.join(paths["beh_dir"], base + "_beh.tsv")
    paths["beh_json"] = os.path.join(paths["beh_dir"], base + "_beh.json")
    paths["events"] = os.path.join(paths["meg_dir"], base + "_events.tsv")
    paths["events_json"] = os.path.join(paths["meg_dir"], base + "_events.json")
    paths["snapshot"] = os.path.join(paths["source_dir"], base + "_desc-snapshot_beh.json")
    paths["console_log"] = os.path.join(paths["source_dir"], base + "_desc-console_log.txt")
    paths["psychopy_log"] = os.path.join(paths["source_dir"], base + "_desc-psychopy_log.txt")
    paths["edf"] = os.path.join(paths["eye_dir"], base + "_eyetrack.edf")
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
                "preprocessing). sourcedata/: configuration snapshot, console logs and,\n"
                "in eyetrack/, the EyeLink recordings (EDF) of the runs with eye tracking.\n")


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
    "response_trigger_delay_frames", "frames_dropped", "eye_recording",
]
EVENTS_COLUMNS = [
    "onset", "duration", "trial_type", "channel", "value", "trial_index", "phase",
    "condition", "prime", "target", "stim_time", "delay_frames", "response",
    "response_time", "sent",
]


def beh_json(project, run_name, timing_info):
    return {
        "TaskName": TASK_NAME,
        "TaskDescription": TASK_LONG_NAME + " (project %s, %s run)" % (project, run_name),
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
        "eye_recording": {"Description": "1 if the eye tracker was recording when the trial started, "
                                         "0 if it was not, n/a when the run had no eye tracking"},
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


def snapshot(spec, project_cfg, run_cfg, timing, display, extra):
    data = {
        "code_version": CODE_VERSION,
        "created": _dt.datetime.now().isoformat(timespec="seconds"),
        "spec": spec,
        "project": project_cfg,
        "run_settings": run_cfg,
        "timing": timing,
        "display": display,
    }
    data.update(extra)
    return data
