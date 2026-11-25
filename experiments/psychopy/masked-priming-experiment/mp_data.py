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

# What is in this file, in reading order:
#   Lists              read a CSV, turn its rows into trials
#   Which lists exist  find the list files of a project, check them, fingerprint them
#   Approval records   projects/<project>/validation.json (validate_lists.py)
#   Output paths       where the files of a run go
#   Writers            beh.tsv, events.tsv and their .json descriptions, snapshot

import csv
import datetime as _dt
import hashlib
import json
import os
import re

from mp_config import (
    CODE_VERSION, DISPLAY, EVENT_LINES, EVENT_MODALITY, PHOTODIODE, TASK_LONG_NAME, TASK_NAME,
    TRIGGER_LINE_MNE,
)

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
    """Rows of a CSV file as dictionaries ``{column name: value}``. Blanks
    around names and values are removed and empty rows are skipped.
    ``utf-8-sig`` also accepts the files Excel saves as "CSV UTF-8"."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        rows = []
        for raw in reader:
            row = {}
            for key, val in raw.items():
                if key is None:              # more cells in the row than column names
                    continue
                row[key.strip()] = (val or "").strip()
            if any(row.values()):
                rows.append(row)
    return rows


def _translate_correct(value, keys):
    """The "correct answer" cell of a list -> 'word', 'nonword' or None.

    The lists give the correct answer as the key of the keyboard version of
    the task (``keys``: J = word, F = non-word). The words themselves ('word',
    'nonword', 'w', 'pw'...) are accepted too. An empty cell gives None; any
    other text raises ValueError."""
    v = (value or "").strip().lower()
    inverse = {str(k).lower(): kind for kind, k in keys.items()}     # 'j' -> 'word', 'f' -> 'nonword'
    if v in inverse:
        return inverse[v]
    if v in ("word", "nonword", "non-word", "pseudoword", "pw", "w"):
        return {"word": "word", "w": "word"}.get(v, "nonword")
    if v in ("", "none", "n/a"):
        return None
    raise ValueError("Cannot translate correct answer %r with keys %r" % (value, keys))


def load_trials(project_cfg, list_name, base_dir, practice=False):
    """Read a list and return ``(trials, path)``. ``practice=True`` reads the
    project's practice file instead (``list_name`` is then ignored).

    A trial is a dictionary in the vocabulary of the experiment, whatever the
    column names of the project: ``prime``, ``target``, ``condition``,
    ``correct`` ('word' / 'nonword'), ``extra`` (the other columns to keep),
    ``phase`` ('practice' / 'main') and ``list``."""
    if practice:
        path = os.path.join(base_dir, project_cfg["lists_dir"], project_cfg["practice_file"])
        columns = project_cfg.get("practice_columns", project_cfg["columns"])
    else:
        path = list_path(project_cfg, list_name, base_dir)
        columns = project_cfg["columns"]
    rows = read_csv_rows(path)
    trials = []
    for i, row in enumerate(rows):
        # the four columns every list must have (their names are in ``columns``)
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
    """Sort key that puts list 2 before list 10 (digits compared as numbers)."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", str(name))]


def _list_pattern(project_cfg):
    """The project's ``list_file`` pattern split around ``{list}``:
    ``plp_list{list}.csv`` -> ``('plp_list', '.csv')``."""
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
        # does the file name begin and end like the pattern, with something in between?
        if not (low.startswith(head.lower()) and low.endswith(tail.lower())
                and len(fname) > len(head) + len(tail)):
            continue
        name = fname[len(head):len(fname) - len(tail)]      # the part that stands for {list}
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
    # everything that decides what the experiment will show and score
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
    """Path of the project's ``validation.json`` (next to its lists)."""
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
    """A participant or session ID as it may appear in a file name: letters
    and digits only ("p 3" -> "p3"). ``entity`` is only used in the error."""
    label = re.sub(r"[^A-Za-z0-9]", "", str(value or ""))
    if not label:
        raise ValueError("%s label is empty after removing non-alphanumerics" % entity)
    return label


def next_run(root, subject, session):
    """The first run number (1, 2, 3...) that has no file yet for this
    participant and session. A run that only left a console log counts as
    used, so its number is never given to another run."""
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


def edf_host_name(project, subject, session, run):
    """Name of the recording on the EyeLink Host PC, which accepts at most 8
    letters or digits: the first letter of the project, then participant,
    session and run (``P0010101`` = plp, sub-001, ses-01, run-01; the lab's
    Psychtoolbox experiments name theirs the same way). ``None`` when the
    labels do not fit: the caller then uses the start time."""
    name = "%s%s%s%02d" % (str(project)[:1].upper(), subject, session, int(run))
    return name if re.fullmatch(r"[A-Za-z0-9]{1,8}", name) else None


def save_code_copy(path, base_dir, list_paths=()):
    """Zip the code that runs this experiment (every .py of the experiment
    folder) and the stimulus lists of the run into ``path``
    (sourcedata/.../<base>_desc-code_beh.zip), so that each run keeps the
    exact code and lists that produced it. Returns the names stored."""
    import zipfile
    names = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(os.listdir(base_dir)):
            if name.endswith(".py") and os.path.isfile(os.path.join(base_dir, name)):
                archive.write(os.path.join(base_dir, name), name)
                names.append(name)
        for item in list_paths:
            if item and os.path.isfile(item):
                inside = os.path.relpath(os.path.abspath(item), os.path.abspath(base_dir)).replace(os.sep, "/")
                if inside.startswith(".."):
                    inside = "lists/" + os.path.basename(item)
                archive.write(item, inside)
                names.append(inside)
    return names


def make_paths(root, subject, session, run, create=True):
    """Every folder and file of a run, as a dictionary. ``base`` is the common
    start of the file names (``sub-07_ses-01_task-maskedpriming_run-01``).
    ``create=True`` also makes the folders."""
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
    paths["code"] = os.path.join(paths["source_dir"], base + "_desc-code_beh.zip")
    if create:
        for d in (paths["beh_dir"], paths["meg_dir"], paths["source_dir"]):
            os.makedirs(d, exist_ok=True)
        write_dataset_files(root)
    return paths


def write_dataset_files(root):
    """The two files that describe the output folder as a whole
    (``dataset_description.json`` and ``README``), written once."""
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
                "beh/*_beh.tsv: one row per trial. meg/*_events.tsv (+ .json): one row per\n"
                "trigger pulse sent to the KIT system, in the form read by the lab's KIT\n"
                "general pipeline (single_channel trigger mode; onset is filled from the\n"
                "recording during preprocessing). Put each recording next to its events\n"
                "files as meg/<same name>_meg.con. sourcedata/: configuration snapshot,\n"
                "console logs and, in eyetrack/, the EyeLink recordings (EDF) of the runs\n"
                "with eye tracking.\n")


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------
def _fmt(value):
    """A value as the text of a table cell: nothing -> ``n/a``, True / False
    -> ``1`` / ``0``, times with six decimals (microseconds)."""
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
    """Write ``rows`` (dictionaries) as a tab-separated table with the given
    columns; a key missing from a row is written as ``n/a``."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write("\t".join(columns) + "\n")
        for row in rows:
            fh.write("\t".join(_fmt(row.get(c)) for c in columns) + "\n")


def write_json(path, data):
    """Write ``data`` as an indented JSON file."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, default=str)
        fh.write("\n")


# Columns of the two tables, in the order they are written. The extra columns
# of the stimulus list (LEXICALITY, primetype...) are added after them.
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
    "onset", "duration", "trigger_duration", "trial_type", "channel", "value", "trigger_delay",
    "trial_index", "phase", "condition", "prime", "target", "stim_time",
    "delay_frames", "response", "response_time", "sent", "dout",
]


def beh_json(project, run_name, timing_info):
    """Description of the columns of ``beh.tsv`` (the .json next to it)."""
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


EVENT_DESCRIPTIONS = {
    "prime": "first frame of the prime",
    "target": "first frame of the target",
    "response": "word / non-word button press (trial_type response_word or response_nonword)",
}


def events_rows(sent, frame_s, pulse_frames=1, trials=None, bmask_frames=0):
    """The rows of events.tsv, one per trigger pulse, in the order the pulses
    were sent. ``sent`` is ``TriggerController.sent``.

    The table is what the lab's KIT general pipeline compares with the
    recording (stage 1: number of pulses per line and their order; stage 3:
    event times), so:

    * ``duration`` is how long the event itself lasted (BIDS): the prime from
      its first frame to the frame that replaced it, the target from its first
      frame to the frame that removed it (the response, or the time-out), both
      from the flip times of the trial in ``trials`` (the rows of beh.tsv); a
      button press has no extent: 0. ``n/a`` for a trial that was not finished.
    * ``trigger_duration`` is how long the trigger pulse was held (the
      pipeline compares it with the recording and with ``TriggerDuration`` of
      events.json).
    * ``channel`` is the KIT line of the pulse, and ``n/a`` when no pulse
      went out (triggers switched off, or the run stopped before the flip):
      the pipeline does not count such rows.
    * ``value`` is the code the pipeline gives the event (the KIT line).
    * ``trigger_delay`` is the time from the event to its pulse, in seconds
      (event = pulse - trigger_delay). A prime or a target is drawn on the
      flip that carries its pulse: 0. A button press is followed by its pulse
      on the next flip: the delay is that flip minus the press, both measured
      from the target flip.
    * the other columns of the stimulus list (``primetype`` of the SPP lists,
      ``LEXICALITY`` of the PLP lists) follow the fixed columns, so the table
      alone says which condition every pulse belongs to.
    """
    # time of the target flip of every trial: reaction times are counted from it
    target_flip = {}
    for rec in sent:
        if rec["label"] == "target" and rec.get("flip_time") is not None:
            target_flip[(rec.get("phase"), rec["trial_index"])] = rec["flip_time"]
    # the finished trials, to read how long each prime and target stayed on
    trial_of = {(t.get("phase"), t.get("trial_index")): t for t in (trials or [])}
    rows = []
    for rec in sent:
        flip = rec.get("flip_time")                      # when the pulse went out
        trial = trial_of.get((rec.get("phase"), rec["trial_index"]), {})
        prime_on, target_on, target_off = (trial.get("prime_onset"), trial.get("target_onset"),
                                           trial.get("target_offset"))
        if rec["label"] == "prime":
            # until the backward mask (when there is one) or the target replaced it
            duration = (target_on - prime_on - bmask_frames * frame_s) if None not in (prime_on, target_on) else None
        elif rec["label"] == "target":
            duration = (target_off - target_on) if None not in (target_on, target_off) else None
        else:
            duration = 0.0                               # a button press: an instant
        on_wire = bool(rec["sent"]) and flip is not None    # did a pulse really reach the KIT system?
        lines = list(rec["lines"])
        # prime / target: the pulse goes out with the stimulus (0, unless it
        # had to wait for a free frame)
        delay = rec["delay_frames"] * frame_s
        if rec["label"].startswith("response"):
            # response: time of the pulse minus time of the press, where
            # time of the press = target flip + reaction time
            t0 = target_flip.get((rec.get("phase"), rec["trial_index"]))
            rt = rec.get("response_time")
            delay = (flip - (t0 + rt)) if None not in (flip, t0, rt) else None
        row = {
            "onset": None, "duration": duration, "trigger_duration": pulse_frames * frame_s,
            "trial_type": rec["label"],
            "channel": rec["channel"] if on_wire else None,
            "value": lines[0] if (on_wire and len(lines) == 1) else None,
            "trigger_delay": delay,
            "trial_index": rec["trial_index"], "phase": rec.get("phase"),
            "condition": rec.get("condition"), "prime": rec.get("prime"), "target": rec.get("target"),
            "stim_time": flip, "delay_frames": rec["delay_frames"],
            "response": rec.get("response"), "response_time": rec.get("response_time"),
            "sent": on_wire, "dout": rec["dout"],
        }
        for key, value in (rec.get("list_columns") or {}).items():
            row.setdefault(key, value)       # list columns never overwrite the fixed ones
        rows.append(row)
    return rows


def timing_constraints(timing):
    """``TimingConstraints`` of events.json: the intervals between trigger
    events that the KIT general pipeline checks in the recording (stage 1,
    ``trigger_timing.py``). ``timing`` is the timing of the run:
    ``{"frame_ms", "prime_to_target_frames", "target_max_frames"}``; without
    it (no run, as in --validate) nothing is declared."""
    if not timing:
        return []
    frame_ms = float(timing["frame_ms"])
    half_frame = round(frame_ms / 2.0, 1)
    return [
        {
            "Name": "prime to target",
            "Description": "the target replaces the prime (and the backward mask) after a fixed number "
                           "of frames; a deviation of more than half a frame is a dropped frame",
            "From": "prime", "To": "target", "GroupBy": "trial_index",
            "ExpectedMs": round(timing["prime_to_target_frames"] * frame_ms, 2),
            "ToleranceMs": half_frame,
        },
        {
            "Name": "response window",
            "Description": "a response pulse comes on the flip after the button press, at the latest "
                           "one frame after the target has timed out; trials without a response have none",
            "From": "target", "To": "response", "GroupBy": "trial_index",
            "MaxMs": round((timing["target_max_frames"] + 2) * frame_ms, 1),
            "Required": False,
        },
        {
            "Name": "recording against the stimulus log",
            "Description": "the interval between two consecutive pulses in the recording equals the "
                           "interval between their flips as logged by the stimulus computer (stim_time); "
                           "intervals above 10 s (breaks) are left out",
            "From": "*", "To": "*",
            "ExpectedFromColumn": "stim_time", "ColumnUnit": "s",
            "ToleranceMs": half_frame, "OnlyBelowMs": 10000,
        },
    ]


def events_json(event_lines=None, timing=None):
    """Sidecar of events.tsv. ``TriggerMode`` and ``TriggerChannels`` are read
    by the KIT general pipeline: without ``TriggerMode`` it skips the
    recording, and ``TrialType`` names each line in its tables and report.

    ``Photodiode``, and ``Modality`` / ``PhotodiodePatch`` of each line, are
    read by its photodiode stage: the patch flashes with the pulse of every
    line (so every pulse measures the trigger-to-screen delay), and only the
    events whose ``Modality`` is "visual" are moved to the photodiode onset."""
    event_lines = EVENT_LINES if event_lines is None else event_lines
    patch = bool(DISPLAY["photodiode_patch"])
    constraints = timing_constraints(timing)
    channels = {}
    for event, line in sorted(event_lines.items(), key=lambda kv: (kv[1] is None, kv[1])):
        if line is None:
            continue
        channels["KIT%d" % line] = {
            "TrialType": event,
            "MNEChannel": TRIGGER_LINE_MNE.get(line, "n/a"),
            "Modality": EVENT_MODALITY.get(event, "other"),
            "PhotodiodePatch": patch,
            "Description": EVENT_DESCRIPTIONS.get(event, event),
        }
    return {
        "TriggerMode": "single_channel",
        "TriggerChannels": channels,
        "Photodiode": {
            "Used": patch,
            "Channel": "KIT%d" % PHOTODIODE["kit_channel"],
            "MNEChannel": PHOTODIODE["mne_channel"],
            "Sensitivity": PHOTODIODE["sensitivity"],
            "Screen": PHOTODIODE["screen"],
            "Patch": "square in the top-right corner, white on the frames a trigger line is high "
                     "(one frame per pulse: prime, target and response), black otherwise",
        },
        "OnsetRule": "onset = time of the pulse in the recording - trigger_delay",
        **({"TriggerDuration": {"Frames": int(timing["pulse_frames"]),
                                "FrameMs": round(float(timing["frame_ms"]), 4)}}
           if timing and timing.get("pulse_frames") else {}),
        **({"TimingConstraints": constraints} if constraints else {}),
        "onset": {"Description": "n/a here: filled from the KIT trigger channels during preprocessing",
                  "Units": "s"},
        "duration": {"Description": "how long the event lasted: the prime until the frame that replaced "
                                    "it, the target until the frame that removed it (response or "
                                    "time-out), from the flip times of the trial; 0 for a button press; "
                                    "n/a for a trial that was not finished", "Units": "s"},
        "trigger_duration": {"Description": "how long the trigger pulse was held (TriggerDuration)",
                             "Units": "s"},
        "trial_type": {"Description": "prime, target, response_word or response_nonword"},
        "channel": {"Description": "KIT trigger channel pulsed (224-231); n/a = no pulse was sent "
                                   "for this row (triggers off), so it is not in the recording"},
        "value": {"Description": "event code given by the KIT general pipeline to this pulse "
                                 "(single_channel mode: the KIT trigger channel); n/a = no pulse"},
        "trigger_delay": {"Description": "time from the event to its trigger pulse: 0 for prime and "
                                         "target (drawn on the flip that carries the pulse); for a "
                                         "response, from the button press to the next flip",
                          "Units": "s"},
        "trial_index": {"Description": "0-based index of the trial in the main block (same as beh.tsv)"},
        "phase": {"Description": "main (practice trials send no pulses)"},
        "condition": {"Description": "condition column of the stimulus list for this trial"},
        "prime": {"Description": "prime of this trial"},
        "target": {"Description": "target of this trial"},
        "stim_time": {"Description": "PsychoPy global clock time of the flip carrying the pulse",
                      "Units": "s"},
        "delay_frames": {"Description": "frames between the request and the pulse (0 for prime and target onsets)"},
        "response": {"Description": "word or nonword (response rows only)"},
        "response_time": {"Description": "time of the button press from the target flip (response rows only)",
                          "Units": "s"},
        "sent": {"Description": "1 if the pulse was written to the DataPixx, 0 if not (triggers off)"},
        "dout": {"Description": "DataPixx 24-bit digital output value of the pulse"},
    }


def snapshot(spec, project_cfg, run_cfg, timing, display, extra):
    """Everything needed to know later how a run was made: the choices of the
    launcher, the project entry, the settings, timing and display values, and
    whatever ``extra`` adds (summary, list, eye tracker...)."""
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
