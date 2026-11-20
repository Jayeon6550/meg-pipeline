"""nw_save: one way to save what an experiment produces on the MEG stimulus computer.

NYUAD MEG lab standard, version 1.1. Documentation: docs "Experiment design".
The MATLAB twin of this module is experiments/psychtoolbox/template/nw_save.m:
same folders, same file names, same columns.

This file is part of the experiment template (experiments/psychopy/template):
copy the whole template folder to start an experiment. An experiment keeps the
copy it was written and tested with: when the lab updates the standard, the
template changes and the experiments that already run are left as they are.
The version is written in every snapshot (NWSaveVersion, NWSaveFile).

With the template, what the experiment is (dataset, task, triggers, devices)
is written once in experiment.json and the run is opened with

    run = nw_save.start_run(experiment_dir=HERE, definition="experiment.json", launch=launch)

Without it, the same things are given as arguments, as below.

Only the Python standard library is used, so it runs in any PsychoPy install.
nw_save writes files and nothing else: it sends no trigger and talks to no
device. The experiment sends the pulse, then tells nw_save about it.

    import nw_save

    run = nw_save.start_run(
        experiment_dir=os.path.dirname(os.path.abspath(__file__)),
        dataset="my-study", task="mystudy", subject="0955", session="01",
        trigger_mode="single_channel",
        triggers={"cue":      {"line": 224, "modality": "visual"},
                  "target":   {"line": 225, "modality": "visual"},
                  "response": {"line": 226, "modality": "response"}},
        devices=["responsepixx", "photodiode"])       # only what this experiment uses

    run.trigger("cue", stim_time=t_flip, trial_index=1, cue_side="left")
    run.press(stim_time=t_press, button="right box/red", trial_index=1, response_time=0.412)
    run.trial(trial_index=1, condition="valid", response="left", response_time=0.412, correct=True)
    run.finish("completed")

What is written (``<base>`` = ``sub-<ID>_ses-<SS>_task-<task>_run-<RR>``)::

    <experiment_dir>/data/<dataset>/                 official runs (data_test/ otherwise)
        dataset_description.json, README
        sub-<ID>/ses-<SS>/meg/<base>_events.tsv + .json     one row per trigger pulse
        sub-<ID>/ses-<SS>/beh/<base>_beh.tsv + .json        one row per trial
        sourcedata/sub-<ID>/ses-<SS>/beh/<base>_desc-console_log.txt
                                         <base>_desc-snapshot_beh.json
                                         <base>_desc-<table>_beh.tsv + .json   device tables
        sourcedata/sub-<ID>/ses-<SS>/eyetrack/<base>_eyetrack.edf + .json      (eyelink)
        sourcedata/sub-<ID>/ses-<SS>/audio/<base>_desc-voice<NNN>_audio.wav    (microphone)

Check a folder written by this module or by nw_save.m::

    python nw_save.py check <experiment_dir>/data/<dataset>
"""

# Reading order:
#   The standard      columns, devices, tables: the part to edit when the lab adds a device
#   Names and paths   labels, run numbers, where every file goes
#   Writers           TSV, JSON, console capture
#   Run               what an experiment calls
#   Checker           check(folder): does a folder follow the standard?

import datetime as _dt
import io
import json
import math
import os
import platform
import re
import sys
import traceback

STANDARD_VERSION = "1.1"
# 1.1  trigger duration: events.json TriggerDuration (how long a pulse is meant to stay on) and
#      the trigger_duration column of events.tsv (how long each pulse stayed on); stage 1 of
#      the pipeline compares both with the recording.

# ---------------------------------------------------------------------------
# The standard
# ---------------------------------------------------------------------------
KIT_TRIGGER_LINES = (224, 225, 226, 227, 228, 229, 230, 231)      # bit 0 ... bit 7
MNE_CHANNEL = dict((line, "MISC %03d" % (line - 223)) for line in range(224, 240))
TRIGGER_MODES = ("single_channel", "binary_coded", "none")
MODALITIES = ("visual", "auditory", "response", "other")
RUN_STATUSES = ("initialized", "running", "completed", "aborted", "crashed")

# Columns every events.tsv starts with, in this order. Columns of the
# experiment follow them.
EVENTS_COLUMNS = ["onset", "duration", "trial_type", "value", "channel",
                  "trigger_delay", "stim_time", "trial_index", "sent", "trigger_duration"]
EVENTS_DESCRIPTIONS = {
    "onset": {"Description": "n/a here: filled from the KIT trigger channels of the recording "
                             "during preprocessing (KIT general pipeline, stage 8)", "Units": "s"},
    "duration": {"Description": "duration of the event (time on screen, length of the sound); "
                                "n/a when not measured", "Units": "s"},
    "trial_type": {"Description": "name of the event"},
    "value": {"Description": "event code. single_channel: the KIT trigger line (224-231); "
                             "binary_coded: the code on the eight lines (1-255, KIT 224 = bit 0); "
                             "n/a = no pulse was sent for this row"},
    "channel": {"Description": "KIT trigger line(s) that carried the pulse (binary_coded: the lines "
                               "that were high, joined by +); n/a = no pulse was sent for this row, "
                               "so it is not in the recording"},
    "trigger_delay": {"Description": "time from the event to its trigger pulse: 0 when the pulse "
                                     "leaves on the frame that shows the event; for a button press, "
                                     "from the press to the pulse", "Units": "s"},
    "stim_time": {"Description": "time of the trigger pulse on the clock of the stimulus computer "
                                 "(time of the screen flip that carries it)", "Units": "s"},
    "trial_index": {"Description": "trial this pulse belongs to (same number as in beh.tsv, "
                                   "1 = first trial); n/a outside trials"},
    "sent": {"Description": "1 if the pulse was sent to the KIT system, 0 if not (triggers off)"},
    "trigger_duration": {"Description": "how long the trigger pulse stayed on, measured by the experiment "
                                        "(from the flip that starts the pulse to the flip that ends it); "
                                        "not the duration of the event; n/a when not measured", "Units": "s"},
}
BEH_COLUMNS = ["trial_index"]
BEH_RECOMMENDED = ["block", "condition", "response", "response_time", "correct"]
BEH_DESCRIPTIONS = {
    "trial_index": {"Description": "trial number within the run, 1 = first trial"},
    "block": {"Description": "block number within the run, 1 = first block"},
    "condition": {"Description": "experimental condition of the trial"},
    "response": {"Description": "response given; n/a = none"},
    "response_time": {"Description": "time from the event the participant responds to, to the response",
                      "Units": "s"},
    "correct": {"Description": "1 correct, 0 wrong, n/a no response or not applicable"},
}

# Tables that devices add: sourcedata/.../beh/<base>_desc-<table>_beh.tsv + .json.
# "index" is a column the module fills by itself (1, 2, 3...).
TABLES = {
    "presses": {
        "index": "press_index",
        "columns": ["press_index", "stim_time", "trial_index", "device", "button", "response_time"],
        "about": "Every button or key press of the run, including those that are not the response of a trial.",
        "descriptions": {
            "press_index": {"Description": "press number within the run, 1 = first press"},
            "stim_time": {"Description": "time of the press on the clock of the stimulus computer", "Units": "s"},
            "trial_index": {"Description": "trial during which the press came; n/a outside trials"},
            "device": {"Description": "responsepixx or keyboard"},
            "button": {"Description": "button (e.g. right box/red) or key that was pressed"},
            "response_time": {"Description": "time from the event the participant responds to, to the press; "
                                             "n/a outside a response window", "Units": "s"},
            "response": {"Description": "name of the response in experiment.json that this button or key "
                                        "gives; n/a = none"},
        },
    },
    "dial": {
        "index": "sample_index",
        "columns": ["sample_index", "stim_time", "trial_index", "value"],
        "about": "Readings of the dial.",
        "descriptions": {
            "sample_index": {"Description": "reading number within the run, 1 = first reading"},
            "stim_time": {"Description": "time of the reading on the clock of the stimulus computer", "Units": "s"},
            "trial_index": {"Description": "trial during which the reading was taken; n/a outside trials"},
            "value": {"Description": "dial reading (unit: see Units of the dial in the snapshot)"},
        },
    },
    "voice": {
        "index": "recording_index",
        "columns": ["recording_index", "filename", "stim_time", "trial_index", "duration", "sampling_frequency"],
        "about": "One row per sound file recorded from the microphone.",
        "descriptions": {
            "recording_index": {"Description": "recording number within the run, 1 = first recording"},
            "filename": {"Description": "sound file, in the audio folder next to this beh folder"},
            "stim_time": {"Description": "start of the recording on the clock of the stimulus computer", "Units": "s"},
            "trial_index": {"Description": "trial the recording belongs to; n/a outside trials"},
            "duration": {"Description": "length of the recording", "Units": "s"},
            "sampling_frequency": {"Description": "sampling frequency of the sound file", "Units": "Hz"},
        },
    },
}

# What each device adds to a run. An experiment lists only the devices it uses
# (devices=[...]); nothing of a device that is not listed is written or expected.
#   table          a table of TABLES, written from the rows the experiment logs
#   events_json    block added to events.json (its content: "defaults" + the settings of the run)
#   events_columns columns events.tsv must then have
#   files          files the device itself produces, that the experiment puts at run.path(<key>)
DEVICES = {
    "responsepixx": {
        "label": "VPixx ResponsePixx button boxes",
        "table": "presses",
        "defaults": {"Manufacturer": "VPixx Technologies"},
    },
    "keyboard": {
        "label": "Keyboard (testing outside the MSR)",
        "table": "presses",
        "defaults": {},
    },
    "photodiode": {
        "label": "Photodiode on the projector screen (KIT 232)",
        "events_json": "Photodiode",
        "defaults": {"Used": True, "Channel": "KIT232", "MNEChannel": MNE_CHANNEL[232],
                     "Patch": "describe the patch: where it is, on which frames it is white"},
    },
    "eyelink": {
        "label": "SR Research EyeLink eye tracker",
        "files": {"edf": ("eyetrack", "_eyetrack.edf")},
        "sidecar": ("eyetrack", "_eyetrack.json"),
        "defaults": {
            "Manufacturer": "SR Research",
            "SamplingFrequency": "n/a", "RecordedEye": "n/a", "CalibrationType": "n/a",
            "AnalogOutputToKIT": {
                "KIT233": "sample onset (analog card pin ST)",
                "KIT234": "DAC0: gaze x (monocular mapping)",
                "KIT235": "DAC1: gaze y (monocular mapping)",
                "KIT236": "DAC2: pupil (monocular mapping)",
                "KIT237": "DAC3", "KIT238": "DAC4", "KIT239": "DAC5",
            },
        },
    },
    "audio": {
        "label": "Sound played to the participant",
        "events_json": "Audio",
        "events_columns": ["stim_file"],
        "defaults": {"Used": True, "SamplingFrequency": "n/a"},
    },
    "microphone": {
        "label": "Microphone (voice of the participant)",
        "table": "voice",
        "defaults": {"SamplingFrequency": "n/a"},
    },
    "dial": {
        "label": "Dial",
        "table": "dial",
        "defaults": {"Units": "n/a"},
    },
}
EXTRA_EVENTS_DESCRIPTIONS = {
    "stim_file": {"Description": "sound file played (path relative to the stimuli folder of the experiment)"},
}

README_TEXT = """Stimulus-computer output of the task "%(task)s" (NYUAD MEG lab, nw_save standard %(version)s).

sub-*/ses-*/meg/*_events.tsv + .json   one row per trigger pulse; read by the KIT general pipeline.
                                       Put each KIT recording next to them as <same name>_meg.con.
sub-*/ses-*/beh/*_beh.tsv + .json      one row per trial.
sourcedata/sub-*/ses-*/beh/            console log, snapshot of the run (settings, devices, versions),
                                       and one table per device (presses, dial, voice).
sourcedata/sub-*/ses-*/eyetrack/       EyeLink recordings (EDF) and their description.
sourcedata/sub-*/ses-*/audio/          microphone recordings.

Copy the content of this folder into the dataset folder of the project on NYU Box.
"""


# ---------------------------------------------------------------------------
# Names and paths
# ---------------------------------------------------------------------------
def bids_label(value, entity):
    """A subject, session or task label: letters and digits only.

    ``bids_label("sub-0955", "sub")`` -> ``"0955"``; ``bids_label(1, "ses")`` -> ``"01"``.
    Anything else is an error, so the file names always show what was typed."""
    if isinstance(value, bool) or value is None:
        raise ValueError("Enter a %s label (letters and digits, e.g. 01)." % entity)
    if isinstance(value, int):
        value = "%02d" % value
    label = str(value).strip()
    prefix = entity + "-"
    if label.lower().startswith(prefix) and len(label) > len(prefix):
        label = label[len(prefix):]
    if not re.match(r"^[A-Za-z0-9]+$", label):
        raise ValueError('The %s label "%s" is not valid: use letters and digits only '
                         '(no spaces, "-" or "_").' % (entity, value))
    return label


def data_root(experiment_dir, dataset, official=True):
    """``<experiment_dir>/data/<dataset>`` for official runs, ``data_test`` otherwise."""
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_-]*$", str(dataset or "")):
        raise ValueError('The dataset name "%s" is not valid: use letters, digits, "-" and "_" '
                         "(the name of the dataset folder on NYU Box)." % dataset)
    return os.path.join(os.path.abspath(experiment_dir), "data" if official else "data_test", dataset)


def run_base(subject, session, task, run):
    return "sub-%s_ses-%s_task-%s_run-%02d" % (subject, session, task, int(run))


def next_run(root, subject, session, task):
    """First run number that has left no file for this subject, session and task.
    A run that only left its console log counts, so a number is never used twice."""
    source = os.path.join(root, "sourcedata", "sub-" + subject, "ses-" + session, "beh")
    for run in range(1, 100):
        if not os.path.exists(os.path.join(source, run_base(subject, session, task, run) + "_desc-console_log.txt")):
            return run
    raise RuntimeError("More than 99 runs for sub-%s ses-%s task-%s" % (subject, session, task))


def run_paths(root, subject, session, task, run, tables=(), devices=()):
    """Every folder and file of a run, as a dictionary."""
    base = run_base(subject, session, task, run)
    sub_ses = os.path.join("sub-" + subject, "ses-" + session)
    source = os.path.join(root, "sourcedata", sub_ses)
    paths = {
        "root": root, "base": base,
        "meg_dir": os.path.join(root, sub_ses, "meg"),
        "beh_dir": os.path.join(root, sub_ses, "beh"),
        "source_dir": os.path.join(source, "beh"),
        "eyetrack_dir": os.path.join(source, "eyetrack"),
        "audio_dir": os.path.join(source, "audio"),
    }
    paths["events"] = os.path.join(paths["meg_dir"], base + "_events.tsv")
    paths["events_json"] = os.path.join(paths["meg_dir"], base + "_events.json")
    paths["beh"] = os.path.join(paths["beh_dir"], base + "_beh.tsv")
    paths["beh_json"] = os.path.join(paths["beh_dir"], base + "_beh.json")
    paths["console_log"] = os.path.join(paths["source_dir"], base + "_desc-console_log.txt")
    paths["psychopy_log"] = os.path.join(paths["source_dir"], base + "_desc-psychopy_log.txt")
    paths["snapshot"] = os.path.join(paths["source_dir"], base + "_desc-snapshot_beh.json")
    for table in tables:
        paths[table] = os.path.join(paths["source_dir"], "%s_desc-%s_beh.tsv" % (base, table))
        paths[table + "_json"] = os.path.join(paths["source_dir"], "%s_desc-%s_beh.json" % (base, table))
    for device in devices:
        spec = DEVICES.get(device, {})
        for key, (folder, suffix) in spec.get("files", {}).items():
            paths[key] = os.path.join(source, folder, base + suffix)
        if "sidecar" in spec:
            folder, suffix = spec["sidecar"]
            paths[device + "_json"] = os.path.join(source, folder, base + suffix)
    return paths


def eyelink_host_name(subject, session, run, prefix="E"):
    """EDF name for the EyeLink host PC, which accepts at most 8 characters
    before ``.edf``: prefix + last 3 of the subject + last 2 of the session + run."""
    name = "%s%s%s%02d" % (prefix[:1], subject[-3:], session[-2:], int(run))
    return name + ".edf"


def _module_location(experiment_dir):
    """(where this copy of nw_save is, True if it is inside the experiment folder).
    Inside, the path is given from the experiment folder."""
    here = os.path.abspath(__file__)
    try:
        relative = os.path.relpath(here, os.path.abspath(experiment_dir))
    except ValueError:                                   # on another drive
        return here, False
    if relative.startswith(".."):
        return here, False
    return relative.replace(os.sep, "/"), True


def _git_revision(folder):
    """Commit and branch of the repository that holds ``folder``; {} when unknown."""
    try:
        here = os.path.abspath(folder)
        while True:
            dot_git = os.path.join(here, ".git")
            if os.path.exists(dot_git):
                break
            parent = os.path.dirname(here)
            if parent == here:
                return {}
            here = parent
        git_dir = dot_git
        if os.path.isfile(dot_git):                      # worktree: ".git" is a file "gitdir: <path>"
            with open(dot_git, encoding="utf-8") as fh:
                git_dir = fh.read().split(":", 1)[1].strip()
        with open(os.path.join(git_dir, "HEAD"), encoding="utf-8") as fh:
            head = fh.read().strip()
        if not head.startswith("ref:"):
            return {"Commit": head}
        ref = head.split(":", 1)[1].strip()
        common = git_dir
        common_file = os.path.join(git_dir, "commondir")
        if os.path.isfile(common_file):
            with open(common_file, encoding="utf-8") as fh:
                common = os.path.normpath(os.path.join(git_dir, fh.read().strip()))
        commit = ""
        for base in (git_dir, common):
            ref_file = os.path.join(base, *ref.split("/"))
            if os.path.isfile(ref_file):
                with open(ref_file, encoding="utf-8") as fh:
                    commit = fh.read().strip()
                break
        if not commit and os.path.isfile(os.path.join(common, "packed-refs")):
            with open(os.path.join(common, "packed-refs"), encoding="utf-8") as fh:
                for line in fh:
                    if line.strip().endswith(" " + ref):
                        commit = line.split()[0]
        return {"Commit": commit or "n/a", "Branch": ref.replace("refs/heads/", "")}
    except Exception:                                    # the revision is a nicety, never a reason to stop
        return {}


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------
def tsv_cell(value):
    """A value as the text of a table cell: nothing -> ``n/a``, True / False ->
    ``1`` / ``0``, decimals with six digits (microseconds)."""
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return "n/a"
        return "%.6f" % value
    if isinstance(value, (list, tuple)):
        return ",".join(tsv_cell(v) for v in value)
    text = re.sub(r"[\t\r\n]+", " ", str(value)).strip()
    return text if text else "n/a"


def _write_text(path, text):
    """Write a whole file, replacing the previous version in one step. A file
    that cannot be replaced (open in Excel) is written beside it, so nothing is lost."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
        return path
    except OSError:
        spare = "%s.unsaved-%s" % (path, _dt.datetime.now().strftime("%H%M%S"))
        with open(spare, "w", newline="", encoding="utf-8") as fh:
            fh.write(text)
        return spare


def write_tsv(path, rows, columns):
    """Rows (dictionaries) as a tab-separated table; a missing key is ``n/a``."""
    lines = ["\t".join(columns)]
    for row in rows:
        lines.append("\t".join(tsv_cell(row.get(c)) for c in columns))
    return _write_text(path, "\n".join(lines) + "\n")


def write_json(path, data):
    return _write_text(path, json.dumps(data, indent=2, default=str) + "\n")


class _Table(object):
    """The rows of one table and what is already in its file. After the first
    save, new rows are added at the end of the file, which stays open; the
    file is written again in full only when a row brings a new column."""

    def __init__(self, columns, index=None, about="", descriptions=None):
        self.columns = list(columns)
        self.index = index
        self.about = about
        self.descriptions = dict(descriptions or {})
        self.rows = []
        self.n_written = 0
        self.rewrite = True
        self._file = None

    def add(self, row):
        if self.index:
            row[self.index] = len(self.rows) + 1
        for key in row:
            if key not in self.columns:
                self.columns.append(key)
                self.rewrite = True
        self.rows.append(row)
        return row

    def save(self, path, full=True):
        """Write the table; returns (path written, True if the whole file was written)."""
        if not full and not self.rewrite and os.path.isfile(path):
            new = self.rows[self.n_written:]
            try:
                if new:
                    if self._file is None:
                        self._file = open(path, "a", newline="", encoding="utf-8")
                    self._file.write("".join("\t".join(tsv_cell(row.get(c)) for c in self.columns) + "\n"
                                             for row in new))
                    self._file.flush()                   # handed to Windows now, not when the file is closed
                self.n_written = len(self.rows)
                return path, False
            except (OSError, ValueError):
                pass                                     # locked: fall through to a full write beside it
        self.close()
        written = write_tsv(path, self.rows, self.columns)
        self.n_written = len(self.rows)
        self.rewrite = written != path                   # saved beside the file: write in full again next time
        return written, True

    def close(self):
        if self._file is not None:
            try:
                self._file.close()
            except OSError:
                pass
            self._file = None


def read_tsv(path):
    """(columns, rows) of a TSV file; every cell is text."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        lines = [line.rstrip("\r\n") for line in fh if line.strip("\r\n")]
    if not lines:
        return [], []
    columns = lines[0].split("\t")
    return columns, [dict(zip(columns, line.split("\t"))) for line in lines[1:]]


class _Tee(object):
    """Stands in for sys.stdout / sys.stderr: what is printed also goes to the log file."""

    def __init__(self, stream, log):
        self.stream, self.log = stream, log

    def write(self, text):
        if self.stream is not None:
            try:
                self.stream.write(text)
            except Exception:
                pass
        try:
            self.log.write(text)
            self.log.flush()
        except Exception:
            pass
        return len(text)

    def flush(self):
        for target in (self.stream, self.log):
            try:
                target.flush()
            except Exception:
                pass

    def __getattr__(self, name):                         # encoding, isatty, fileno...
        return getattr(self.stream, name)


def now_text():
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
def _normalise_devices(devices):
    """devices=["eyelink", ...] or {"eyelink": {"RecordedEye": "right"}, ...} -> {name: settings}."""
    if devices is None:
        return {}
    if isinstance(devices, str):
        devices = [devices]
    if not isinstance(devices, dict):
        devices = dict((name, {}) for name in devices)
    result = {}
    for name, settings in devices.items():
        key = str(name).strip().lower()
        if key not in DEVICES:
            raise ValueError('Unknown device "%s". Known devices: %s.' % (name, ", ".join(sorted(DEVICES))))
        merged = json.loads(json.dumps(DEVICES[key]["defaults"]))
        merged.update(settings or {})
        result[key] = merged
    return result


def _normalise_triggers(mode, triggers, need_modality):
    """triggers={"cue": 224} or {"cue": {"line": 224, "modality": "visual", "description": ...}}
    (binary_coded: "code" instead of "line") -> {name: {"number", "modality", "description", "patch"}}."""
    if mode == "none":
        if triggers:
            raise ValueError('trigger_mode is "none" but triggers were given.')
        return {}
    if not triggers:
        raise ValueError('trigger_mode "%s" needs triggers={name: ...}.' % mode)
    key = "line" if mode == "single_channel" else "code"
    result, used = {}, {}
    for name, spec in triggers.items():
        if not isinstance(spec, dict):
            spec = {key: spec}
        number = spec.get(key)
        if isinstance(number, str) and number.upper().startswith("KIT"):
            number = number[3:]
        try:
            number = int(number)
        except (TypeError, ValueError):
            raise ValueError('Trigger "%s": give its %s as a number.' % (name, key))
        if mode == "single_channel" and number not in KIT_TRIGGER_LINES:
            raise ValueError('Trigger "%s": line %s is not a KIT trigger line (224-231).' % (name, number))
        if mode == "binary_coded" and not 1 <= number <= 255:
            raise ValueError('Trigger "%s": code %s is not in 1-255 (0 means "no event").' % (name, number))
        if number in used:
            raise ValueError('Triggers "%s" and "%s" have the same %s (%s). Give each event its own, or '
                             "log both under one name and tell them apart with trial_type=."
                             % (used[number], name, key, number))
        used[number] = name
        modality = str(spec.get("modality", "") or "").strip().lower()
        if not modality:
            if need_modality:
                raise ValueError('Trigger "%s": give its modality (%s). The photodiode stage of the '
                                 "pipeline moves the visual events only." % (name, ", ".join(MODALITIES)))
            modality = "other"
        if modality not in MODALITIES:
            raise ValueError('Trigger "%s": modality "%s" is not one of %s.' % (name, modality, ", ".join(MODALITIES)))
        result[str(name)] = {"number": number, "modality": modality,
                             "description": str(spec.get("description", "") or name),
                             "patch": bool(spec.get("photodiode_patch", True))}
    return result


def _lines_of_code(code):
    return [line for bit, line in enumerate(KIT_TRIGGER_LINES) if code >> bit & 1]


def trigger_duration_spec(value=None, frames=None, frame_ms=None, ms=None, tolerance_ms=None):
    """The TriggerDuration field of events.json: how long a trigger pulse is meant to stay on.

    ``frames`` and ``frame_ms`` (a pulse that lasts a number of frames of the display)
    give {"Frames": 4, "FrameMs": 8.3333}; ``ms`` (a pulse not tied to the display)
    gives {"Ms": 30}. ``value`` is the same thing already written as a dictionary, or
    a number of ms. ``tolerance_ms`` is optional: without it stage 1 allows half a
    frame. Returns None when nothing is given."""
    if value is not None:
        if isinstance(value, dict):
            given = dict((str(k).strip().lower(), v) for k, v in value.items())
            unknown = sorted(set(given) - {"frames", "framems", "ms", "tolerancems", "description"})
            if unknown:
                raise ValueError("TriggerDuration: unknown field(s) %s (use Frames, FrameMs, Ms, ToleranceMs)."
                                 % ", ".join(unknown))
            frames, frame_ms = given.get("frames", frames), given.get("framems", frame_ms)
            ms, tolerance_ms = given.get("ms", ms), given.get("tolerancems", tolerance_ms)
        else:
            ms = value
    if frames is None and frame_ms is None and ms is None:
        return None

    def number(what, x):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0:
            raise ValueError("TriggerDuration: %s must be a positive number." % what)
        return x

    spec = {}
    if frames is not None or frame_ms is not None:
        if frames is None or frame_ms is None:
            raise ValueError("TriggerDuration: Frames and FrameMs go together (number of frames, ms per frame).")
        spec["Frames"] = number("Frames", frames)
        spec["FrameMs"] = round(float(number("FrameMs", frame_ms)), 4)
    elif ms is not None:
        spec["Ms"] = float(number("Ms", ms))
    if tolerance_ms is not None:
        spec["ToleranceMs"] = float(number("ToleranceMs", tolerance_ms))
    return spec


def stimulus_log_constraint(tolerance_ms=2.0, only_below_ms=10000):
    """A timing constraint for events.json: every interval between two
    consecutive pulses in the recording must equal the interval the stimulus
    computer logged (column stim_time). Checked by stage 1 of the pipeline."""
    return {"Name": "recording against the stimulus log",
            "Description": "the interval between two consecutive pulses in the recording equals the "
                           "interval between their stim_time; longer intervals (breaks) are left out",
            "From": "*", "To": "*", "ExpectedFromColumn": "stim_time", "ColumnUnit": "s",
            "ToleranceMs": tolerance_ms, "OnlyBelowMs": only_below_ms}


DEFINITION_KEYS = ("Dataset", "TaskName", "TaskDescription", "Instructions", "TriggerMode",
                   "TriggerChannels", "TriggerCodes", "PulseFrames", "Devices", "Responses", "Columns",
                   "TimingConstraints", "Display", "Launcher")
DISPLAY_DEFAULTS = {"RefreshRateHz": 120, "Screen": None, "BackgroundColor": [0, 0, 0],
                    "TextColor": [255, 255, 255], "TextSize": 32, "DebugWindowSize": [1200, 800]}


def read_definition(path):
    """Read experiment.json: what the experiment is, written once.

    The file uses the words of the BIDS sidecars it ends up in (TaskName,
    TriggerMode, TriggerChannels...). Returns a dictionary with the same
    content under fixed names, checked: dataset, task, task_description,
    instructions, trigger_mode, triggers ({name: {"line" or "code", "modality",
    "description", "photodiode_patch"}}), pulse_frames, devices ({name:
    settings}), responses ({name: {"Button", "Key"}}), columns, timing_constraints,
    display, launcher ({"Fields": [...]}), file."""
    path = os.path.abspath(path)
    try:
        with open(path, encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except OSError as exc:
        raise ValueError("The experiment definition %s cannot be read (%s)." % (path, exc))
    except ValueError as exc:
        raise ValueError("%s is not valid JSON: %s. Look for a missing or extra comma, quote or bracket "
                         "near that place." % (os.path.basename(path), exc))
    if not isinstance(raw, dict):
        raise ValueError("%s must contain one JSON object { ... }." % os.path.basename(path))
    name = os.path.basename(path)
    unknown = [k for k in raw if k not in DEFINITION_KEYS and not k.startswith("_")]
    if unknown:
        raise ValueError('%s: unknown entry "%s". Entries: %s (an entry starting with _ is ignored).'
                         % (name, unknown[0], ", ".join(DEFINITION_KEYS)))
    for key in ("Dataset", "TaskName", "TriggerMode"):
        if not raw.get(key):
            raise ValueError('%s: "%s" is missing.' % (name, key))
    mode = re.sub(r"[^a-z0-9]+", "_", str(raw["TriggerMode"]).lower()).strip("_")
    if mode not in TRIGGER_MODES:
        raise ValueError('%s: TriggerMode "%s" is not one of %s.' % (name, raw["TriggerMode"], ", ".join(TRIGGER_MODES)))
    block, key, other = {"single_channel": ("TriggerChannels", "line", "TriggerCodes"),
                         "binary_coded": ("TriggerCodes", "code", "TriggerChannels"),
                         "none": (None, None, None)}[mode]
    triggers = {}
    if block:
        if raw.get(other):
            raise ValueError('%s: TriggerMode is %s, so the triggers go in "%s", not in "%s".' % (name, mode, block, other))
        if not isinstance(raw.get(block), dict) or not raw[block]:
            raise ValueError('%s: TriggerMode is %s but "%s" is missing or empty.' % (name, mode, block))
        for label, spec in raw[block].items():
            digits = re.sub(r"\D", "", str(label))
            if not digits:
                raise ValueError('%s: %s entry "%s" must be named by its %s (e.g. %s).'
                                 % (name, block, label, key, "KIT224" if key == "line" else "1"))
            if not isinstance(spec, dict) or not spec.get("TrialType"):
                raise ValueError('%s: %s "%s" needs a "TrialType" (the name of the event).' % (name, block, label))
            trial_type = str(spec["TrialType"])
            if not re.match(r"^[A-Za-z][A-Za-z0-9_]*$", trial_type):
                raise ValueError('%s: TrialType "%s" must be made of letters, digits and _ and start with a letter.'
                                 % (name, trial_type))
            if trial_type in triggers:
                raise ValueError('%s: TrialType "%s" is used twice in %s.' % (name, trial_type, block))
            triggers[trial_type] = {key: int(digits), "modality": spec.get("Modality", ""),
                                    "description": spec.get("Description", ""),
                                    "photodiode_patch": spec.get("PhotodiodePatch", True)}
    elif raw.get("TriggerChannels") or raw.get("TriggerCodes"):
        raise ValueError('%s: TriggerMode is "none" but triggers are listed.' % name)
    devices = raw.get("Devices") or {}
    if not isinstance(devices, dict):
        raise ValueError('%s: "Devices" must be an object: {"responsepixx": {}, ...}.' % name)
    devices = _normalise_devices(dict((k, v if isinstance(v, dict) else {}) for k, v in devices.items()))
    _normalise_triggers(mode, triggers, "photodiode" in devices)          # same checks as at start
    responses = raw.get("Responses") or {}
    for label, spec in responses.items():
        if not re.match(r"^[A-Za-z][A-Za-z0-9_]*$", str(label)) or not isinstance(spec, dict):
            raise ValueError('%s: Responses entry "%s" must be a name with {"Button": ..., "Key": ...}.' % (name, label))
    display = dict(DISPLAY_DEFAULTS)
    display.update(raw.get("Display") or {})
    launcher = dict(raw.get("Launcher") or {})
    fields = launcher.get("Fields") or []
    for field in fields:
        if not isinstance(field, dict) or not re.match(r"^[A-Za-z][A-Za-z0-9_]*$", str(field.get("Name", ""))):
            raise ValueError('%s: every Launcher field needs a "Name" (letters, digits, _) and may have a '
                             '"Label" and a "Default".' % name)
    launcher["Fields"] = fields
    constraints = raw.get("TimingConstraints") or []
    if not isinstance(constraints, list):
        raise ValueError('%s: "TimingConstraints" must be a list [ {...}, {...} ].' % name)
    return {
        "file": path,
        "dataset": str(raw["Dataset"]), "task": bids_label(raw["TaskName"], "task"),
        "task_description": str(raw.get("TaskDescription", "")), "instructions": str(raw.get("Instructions", "")),
        "trigger_mode": mode, "triggers": triggers, "pulse_frames": max(1, int(raw.get("PulseFrames", 1))),
        "devices": devices, "responses": responses, "columns": dict(raw.get("Columns") or {}),
        "timing_constraints": constraints, "display": display, "launcher": launcher,
    }


def devices_of_launch(definition, launch):
    """The devices of a run: those of the definition, minus the ones switched off
    in the launcher. Without the button box the presses come from the keyboard."""
    use = (launch or {}).get("use", {})
    devices = dict((name, dict(settings)) for name, settings in definition["devices"].items()
                   if use.get(name, True))
    has_responses = "responsepixx" in definition["devices"] or bool(definition["responses"])
    if has_responses and "responsepixx" not in devices:
        devices.setdefault("keyboard", {})
    return devices


class Run(object):
    """The files of one run. Made by :func:`start_run`."""

    def __init__(self, experiment_dir, dataset, task, subject, session="01", run=None, official=True,
                 trigger_mode="single_channel", triggers=None, devices=None,
                 task_description="", instructions="", clock="", software=None, code_version="",
                 timing_constraints=None, trigger_duration=None, autosave=True, capture_console=True):
        self.task = bids_label(task, "task")
        self.subject = bids_label(subject, "sub")
        self.session = bids_label(session, "ses")
        self.dataset = dataset
        self.official = bool(official)
        self.root = data_root(experiment_dir, dataset, official)
        self.module_file, self.module_is_local = _module_location(experiment_dir)
        self.trigger_mode = str(trigger_mode or "").strip().lower()
        if self.trigger_mode not in TRIGGER_MODES:
            raise ValueError('trigger_mode "%s" is not one of %s.' % (trigger_mode, ", ".join(TRIGGER_MODES)))
        self.devices = _normalise_devices(devices)
        self.triggers = _normalise_triggers(self.trigger_mode, triggers, "photodiode" in self.devices)
        if "photodiode" in self.devices and self.trigger_mode != "single_channel":
            print("nw_save: note - the photodiode stage of the pipeline reads single_channel events only.")
        if run is None:
            run = next_run(self.root, self.subject, self.session, self.task)
        if isinstance(run, bool) or int(run) != run or not 1 <= int(run) <= 99:
            raise ValueError("The run must be a whole number from 1 to 99.")
        self.run = int(run)
        events_columns = list(EVENTS_COLUMNS)
        for name in self.devices:
            events_columns += DEVICES[name].get("events_columns", [])
        self.tables = {"events": _Table(events_columns), "beh": _Table(BEH_COLUMNS)}
        self.device_tables = []                           # names of the tables that devices add
        for name in self.devices:
            table = DEVICES[name].get("table")
            if table and table not in self.tables:
                spec = TABLES[table]
                self.tables[table] = _Table(spec["columns"], spec["index"], spec["about"], spec["descriptions"])
                self.device_tables.append(table)
        self.events = self.tables["events"].rows          # one dictionary per trigger pulse
        self.trials = self.tables["beh"].rows             # one dictionary per trial
        self.paths = run_paths(self.root, self.subject, self.session, self.task, self.run,
                               tables=self.device_tables, devices=list(self.devices))
        self.base = self.paths["base"]
        if os.path.exists(self.paths["console_log"]):
            raise RuntimeError("Run %02d of %s already exists. Use run=None to take the next free number."
                               % (self.run, run_base(self.subject, self.session, self.task, self.run)[:-7]))

        self.task_description = task_description
        self.instructions = instructions
        self.clock = clock or "clock of the stimulus computer, as given to nw_save by the experiment"
        self.software = dict(software or {})
        self.code_version = code_version
        self.timing_constraints = list(timing_constraints or [])
        self.trigger_duration = trigger_duration_spec(trigger_duration)   # events.json TriggerDuration, or None
        self.autosave = bool(autosave)
        self.info = {}                                    # anything else worth keeping, by name
        self.triggers_on = True                           # False: pulses are logged with sent = 0
        self.definition = None                            # read_definition() result, with the template
        self.launch = None                                # what was chosen in the launcher
        self.column_descriptions = {}                     # describe(): columns of the experiment, any table
        self.status = "initialized"
        self.started, self.ended, self.error = now_text(), "", ""
        self.problems = []
        self._streams = None
        self._log = None

        for key in ("meg_dir", "beh_dir", "source_dir"):
            os.makedirs(self.paths[key], exist_ok=True)
        if "eyelink" in self.devices:
            os.makedirs(self.paths["eyetrack_dir"], exist_ok=True)
        if "microphone" in self.devices:
            os.makedirs(self.paths["audio_dir"], exist_ok=True)
        self._write_dataset_files()
        self._log = io.open(self.paths["console_log"], "a", encoding="utf-8", errors="replace")
        self._log.write("# %s\n# started %s | nw_save %s | %s run\n"
                        % (self.base, self.started, STANDARD_VERSION, "official" if self.official else "TEST"))
        self._log.flush()
        if capture_console:
            self._streams = (sys.stdout, sys.stderr)
            sys.stdout, sys.stderr = _Tee(sys.stdout, self._log), _Tee(sys.stderr, self._log)
        print("nw_save: %s -> %s" % (self.base, self.root))
        print("nw_save: version %s, from %s" % (STANDARD_VERSION, self.module_file))
        if not self.module_is_local:
            print("nw_save: NOTE - this copy of nw_save.py is not in the folder of the experiment. Copy it into\n"
                  "         %s\n         so that the experiment keeps the version it was tested with."
                  % os.path.abspath(experiment_dir))
        print("nw_save: devices: %s | triggers: %s"
              % (", ".join(self.devices) or "none", self.trigger_mode))
        self.write()

    # -- logging ------------------------------------------------------------
    def trigger(self, name, stim_time, trial_index=None, duration=None, trigger_delay=0.0,
                sent=None, trial_type=None, trigger_duration=None, **columns):
        """One trigger pulse. ``name`` is a key of ``triggers``; ``stim_time`` is the
        time of the flip that carries the pulse. Call it for every pulse, in the order
        they are sent, also when triggers are off (``sent=False``; by default the
        choice made in the launcher, True without a launcher).

        ``duration`` is how long the event lasts (time on screen); ``trigger_duration``
        is how long the pulse itself stayed on, in seconds: the time of the flip that
        ends the pulse minus ``stim_time``. Both are n/a when not given."""
        if sent is None:
            sent = self.triggers_on
        if name not in self.triggers:
            raise KeyError('Trigger "%s" was not declared. Declared: %s.' % (name, ", ".join(self.triggers) or "none"))
        number = self.triggers[name]["number"]
        lines = [number] if self.trigger_mode == "single_channel" else _lines_of_code(number)
        row = {"onset": None, "duration": duration, "trial_type": trial_type or name,
               "value": number if sent else None,
               "channel": "+".join(str(line) for line in lines) if sent else None,
               "trigger_delay": float(trigger_delay) if trigger_delay is not None else None,
               "stim_time": float(stim_time) if stim_time is not None else None,
               "trial_index": trial_index, "sent": bool(sent),
               "trigger_duration": float(trigger_duration) if trigger_duration is not None else None}
        for key, value in columns.items():
            if key in row:
                raise ValueError('"%s" is a column the module fills; it cannot be given as an extra column.' % key)
            row[key] = value
        return self.tables["events"].add(row)

    def trial(self, trial_index=None, **columns):
        """One trial of beh.tsv. Without ``trial_index`` the trials are numbered 1, 2, 3..."""
        if trial_index is None:
            trial_index = len(self.trials) + 1
        row = {"trial_index": trial_index}
        row.update(columns)
        self.tables["beh"].add(row)
        if self.autosave:
            self._autosave()
        return row

    def log(self, table, **columns):
        """One row of a device table ("presses", "dial", "voice" or one made with add_table)."""
        if table not in self.device_tables:
            raise KeyError('Table "%s" does not exist. List its device in devices=[...] or call add_table. '
                           "Tables of this run: %s." % (table, ", ".join(self.device_tables) or "none"))
        return self.tables[table].add(dict(columns))

    def press(self, stim_time, button, trial_index=None, response_time=None, device=None, **columns):
        """One button or key press (devices: responsepixx, keyboard)."""
        if device is None:
            device = "responsepixx" if "responsepixx" in self.devices else "keyboard"
        return self.log("presses", stim_time=stim_time, button=button, trial_index=trial_index,
                        response_time=response_time, device=device, **columns)

    def dial(self, stim_time, value, trial_index=None, **columns):
        """One reading of the dial (device: dial)."""
        return self.log("dial", stim_time=stim_time, value=value, trial_index=trial_index, **columns)

    def voice(self, stim_time, trial_index=None, duration=None, sampling_frequency=None, **columns):
        """Declare one microphone recording and get the path to save it at (device: microphone)."""
        number = len(self.tables["voice"].rows) + 1 if "voice" in self.tables else 1
        path = os.path.join(self.paths["audio_dir"], "%s_desc-voice%03d_audio.wav" % (self.base, number))
        if sampling_frequency is None:
            sampling_frequency = self.devices.get("microphone", {}).get("SamplingFrequency")
        self.log("voice", filename=os.path.basename(path), stim_time=stim_time, trial_index=trial_index,
                 duration=duration, sampling_frequency=sampling_frequency, **columns)
        return path

    def add_table(self, name, columns, about="", descriptions=None, index=None):
        """A table of your own (a device the standard does not know yet):
        sourcedata/.../beh/<base>_desc-<name>_beh.tsv. Fill it with ``log(name, ...)``."""
        if not re.match(r"^[A-Za-z0-9]+$", name):
            raise ValueError('Table name "%s": letters and digits only.' % name)
        if name in self.tables:
            raise ValueError('Table "%s" already exists.' % name)
        self.tables[name] = _Table(columns, index, about, descriptions)
        self.device_tables.append(name)
        self.paths.update(run_paths(self.root, self.subject, self.session, self.task, self.run, tables=[name]))

    def describe(self, column, description, units=None, levels=None, table=None):
        """Say what a column of your own contains (it goes into the .json files).
        Without ``table`` the description is used in every table that has the column."""
        entry = {"Description": description}
        if units:
            entry["Units"] = units
        if levels:
            entry["Levels"] = levels
        if table is None:
            self.column_descriptions[column] = entry
            return
        if table not in self.tables:
            raise KeyError('Table "%s" does not exist (tables: %s).' % (table, ", ".join(self.tables)))
        self.tables[table].descriptions[column] = entry

    def set_trigger_duration(self, frames=None, frame_ms=None, ms=None, tolerance_ms=None):
        """How long a trigger pulse is meant to stay on, for events.json (TriggerDuration):
        ``frames`` frames of ``frame_ms`` ms each, or ``ms`` for a pulse not tied to the
        display. Stage 1 of the pipeline compares every pulse of the recording with it."""
        self.trigger_duration = trigger_duration_spec(frames=frames, frame_ms=frame_ms, ms=ms,
                                                      tolerance_ms=tolerance_ms)

    def set_device(self, name, **settings):
        """Add what is only known during the run to a device (calibration result, sampling rate...)."""
        if name not in self.devices:
            raise KeyError('Device "%s" is not used by this run (devices: %s).' % (name, ", ".join(self.devices) or "none"))
        self.devices[name].update(settings)

    def path(self, key):
        """Path of a file of the run: "events", "beh", "console_log", "psychopy_log",
        "snapshot", "edf" (eyelink), a table name..."""
        if key not in self.paths:
            raise KeyError('No file "%s" in this run. Available: %s.' % (key, ", ".join(sorted(self.paths))))
        return self.paths[key]

    def eyelink_host_name(self, prefix="E"):
        """Name to open the EDF under on the EyeLink host PC (8 characters at most)."""
        return eyelink_host_name(self.subject, self.session, self.run, prefix)

    # -- writing ------------------------------------------------------------
    def write(self, status=None):
        """Write every file of the run in full with what was logged so far. Safe to
        call at any time; each call replaces the files of this run."""
        if status is not None:
            if status not in RUN_STATUSES:
                raise ValueError('Status "%s" is not one of %s.' % (status, ", ".join(RUN_STATUSES)))
            self.status = status
        elif self.status == "initialized" and (self.events or self.trials):
            self.status = "running"
        written = []
        for name in self._tables_to_write():
            written.append(self.tables[name].save(self.paths[name])[0])
            written.append(write_json(self.paths[name + "_json"], self._json_of(name)))
        if "eyelink" in self.devices:
            sidecar = dict(self.devices["eyelink"])
            sidecar.update({"TaskName": self.task, "HostFileName": self.eyelink_host_name(),
                            "EDFSaved": os.path.isfile(self.paths["edf"])})
            written.append(write_json(self.paths["eyelink_json"], sidecar))
        for path in written:
            if ".unsaved-" in path and path not in self.problems:
                self.problems.append(path)
                print("nw_save: WARNING - a file could not be replaced (open in another program?); "
                      "saved as %s" % path)
        written.append(write_json(self.paths["snapshot"], self._snapshot(written)))
        return written

    def _autosave(self):
        """After a trial: add the new rows to the tables. The .json files and the
        snapshot are written again only when a table got a new column or the
        run has just started; write() and finish() write everything."""
        if self.status == "initialized":
            self.write()
            return
        for name in self._tables_to_write():
            path, whole = self.tables[name].save(self.paths[name], full=False)
            if whole:
                write_json(self.paths[name + "_json"], self._json_of(name))

    def _tables_to_write(self):
        names = [] if self.trigger_mode == "none" else ["events"]
        if self.trials:
            names.append("beh")
        return names + self.device_tables

    def _json_of(self, name):
        columns = self.tables[name].columns
        if name == "events":
            return self._events_json(columns)
        if name == "beh":
            return self._beh_json(columns)
        return self._table_json(name, columns)

    def finish(self, status="completed", error=None):
        """Last save of the run, then the self-check. ``status``: completed, aborted or crashed."""
        self.ended = now_text()
        if error is not None:
            self.error = error if isinstance(error, str) else "".join(
                traceback.format_exception(type(error), error, error.__traceback__))
        self.write(status)
        findings = check_run(self.root, self.base)
        errors = [f for f in findings if f[0] == "error"]
        print("nw_save: run %s, %d pulses, %d trials -> %s"
              % (self.status, len(self.events), len(self.trials), self.root))
        for level, name, message in findings:
            print("nw_save: %s: %s: %s" % (level.upper(), name, message))
        print("nw_save: self-check %s" % ("FAILED (%d errors)" % len(errors) if errors else
                                         "passed" + (" with %d warning(s)" % len(findings) if findings else "")))
        if self._streams is not None:
            sys.stdout, sys.stderr = self._streams
            self._streams = None
        if self._log is not None:
            self._log.write("# ended %s | %s\n" % (self.ended, self.status))
            self._log.close()
            self._log = None
        return findings

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._log is None:                             # finish() was already called
            return False
        if exc_type is None:
            self.finish("completed")
        elif exc_type is KeyboardInterrupt:
            self.finish("aborted", "KeyboardInterrupt")
        else:
            self.finish("crashed", exc)
        return False

    # -- content of the files -----------------------------------------------
    def _common(self):
        common = {"TaskName": self.task}
        if self.task_description:
            common["TaskDescription"] = self.task_description
        if self.instructions:
            common["Instructions"] = self.instructions
        common.update({"RunStatus": self.status, "Official": self.official,
                       "NWSaveVersion": STANDARD_VERSION})
        return common

    def _column_block(self, columns, *sources):
        block = {}
        for column in columns:
            for source in sources:
                if column in source:
                    block[column] = source[column]
                    break
            else:
                block[column] = {"Description": "n/a (describe this column with describe())"}
        return block

    def _events_json(self, columns):
        md = self._common()
        md["TriggerMode"] = self.trigger_mode
        patch_used = "photodiode" in self.devices
        counts = {}
        if self.trigger_mode == "single_channel":
            channels = {}
            for name, spec in sorted(self.triggers.items(), key=lambda item: item[1]["number"]):
                key = "KIT%d" % spec["number"]
                channels[key] = {"TrialType": name, "MNEChannel": MNE_CHANNEL[spec["number"]],
                                 "Modality": spec["modality"],
                                 "PhotodiodePatch": bool(patch_used and spec["patch"]),
                                 "Description": spec["description"]}
                counts[key] = sum(1 for row in self.events if row["sent"] and row["value"] == spec["number"])
            md["TriggerChannels"] = channels
        else:
            codes = {}
            for name, spec in sorted(self.triggers.items(), key=lambda item: item[1]["number"]):
                codes[str(spec["number"])] = {"TrialType": name, "Modality": spec["modality"],
                                              "Lines": ["KIT%d" % line for line in _lines_of_code(spec["number"])],
                                              "Description": spec["description"]}
                counts[str(spec["number"])] = sum(1 for row in self.events
                                                  if row["sent"] and row["value"] == spec["number"])
            md["TriggerCodes"] = codes
            md["TriggerCodeBits"] = dict(("KIT%d" % line, {"MNEChannel": MNE_CHANNEL[line], "Weight": 1 << bit})
                                         for bit, line in enumerate(KIT_TRIGGER_LINES))
        md["ExpectedTriggerCounts"] = counts
        md["Photodiode"] = self.devices["photodiode"] if patch_used else {"Used": False}
        for name, settings in self.devices.items():
            block = DEVICES[name].get("events_json")
            if block and block != "Photodiode":
                md[block] = settings
        if "eyelink" in self.devices:
            md["EyeTracker"] = {"Used": True, "File": os.path.relpath(self.paths["edf"], self.root).replace(os.sep, "/")}
        md["OnsetRule"] = "onset = time of the pulse in the recording - trigger_delay"
        md["StimulusClock"] = self.clock
        md["StimulusPresentation"] = self._stimulus_presentation()
        if self.timing_constraints:
            md["TimingConstraints"] = self.timing_constraints
        if self.trigger_duration:
            md["TriggerDuration"] = dict(self.trigger_duration)
        md.update(self._column_block(columns, self.tables["events"].descriptions, self.column_descriptions,
                                     EVENTS_DESCRIPTIONS, EXTRA_EVENTS_DESCRIPTIONS))
        return md

    def _beh_json(self, columns):
        md = self._common()
        md.update(self._column_block(columns, self.tables["beh"].descriptions, self.column_descriptions,
                                     BEH_DESCRIPTIONS))
        return md

    def _table_json(self, name, columns):
        md = self._common()
        md["Description"] = self.tables[name].about
        md["StimulusClock"] = self.clock
        md.update(self._column_block(columns, self.tables[name].descriptions, self.column_descriptions))
        return md

    def _stimulus_presentation(self):
        block = {"OperatingSystem": "%s %s" % (platform.system(), platform.release()),
                 "SoftwareName": self.software.get("name", "Python"),
                 "SoftwareVersion": self.software.get("version", platform.python_version())}
        for key, value in self.software.items():
            if key not in ("name", "version"):
                block[key] = value
        return block

    def _snapshot(self, written):
        files = sorted(set(os.path.relpath(p, self.root).replace(os.sep, "/") for p in written
                           if p != self.paths["snapshot"]))
        files.append(os.path.relpath(self.paths["console_log"], self.root).replace(os.sep, "/"))
        sent = {}
        for row in self.events:
            if row["sent"]:
                sent[row["trial_type"]] = sent.get(row["trial_type"], 0) + 1
        return {
            "NWSaveVersion": STANDARD_VERSION, "WrittenBy": "nw_save.py", "NWSaveFile": self.module_file,
            "Dataset": self.dataset, "Base": self.base,
            "Subject": self.subject, "Session": self.session, "Task": self.task, "Run": self.run,
            "Official": self.official, "RunStatus": self.status,
            "Started": self.started, "Ended": self.ended or "n/a", "Error": self.error or "n/a",
            "TriggerMode": self.trigger_mode,
            "Triggers": dict((name, {("Line" if self.trigger_mode == "single_channel" else "Code"): spec["number"],
                                     "Modality": spec["modality"]}) for name, spec in self.triggers.items()),
            "Devices": self.devices,
            "Tables": sorted(self.device_tables),
            "Counts": {"Pulses": len(self.events), "PulsesSent": sum(1 for r in self.events if r["sent"]),
                       "PulsesSentByTrialType": sent, "Trials": len(self.trials),
                       "Rows": dict((name, len(self.tables[name].rows)) for name in self.device_tables)},
            "Software": {"Python": platform.python_version(), "Platform": platform.platform(),
                         "Computer": platform.node(), "Script": os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else "n/a",
                         "Stimulus": self.software},
            "Code": dict({"Version": self.code_version or "n/a"}, **_git_revision(os.path.dirname(self.root))),
            "StimulusClock": self.clock,
            "Info": self.info,
            "Files": files,
        }

    def _write_dataset_files(self):
        description = os.path.join(self.root, "dataset_description.json")
        if not os.path.exists(description):
            write_json(description, {
                "Name": "%s - stimulus computer output" % self.dataset, "BIDSVersion": "1.10.0",
                "DatasetType": "raw",
                "GeneratedBy": [{"Name": "nw_save", "Version": STANDARD_VERSION,
                                 "Description": "NYUAD MEG lab standard for stimulus-computer output"}]})
        readme = os.path.join(self.root, "README")
        if not os.path.exists(readme):
            _write_text(readme, README_TEXT % {"task": self.task, "version": STANDARD_VERSION})


def start_run(experiment_dir, dataset=None, task=None, subject=None, session="01", run=None, official=True,
              trigger_mode=None, triggers=None, devices=None, definition=None, launch=None, **more):
    """Open a run: check the names, make the folders, start the console log.

    With the template, two arguments say everything:

    definition      experiment.json (path, or the result of read_definition): dataset,
                    task, trigger mode, triggers, devices, column descriptions
    launch          what the launcher returned: subject, session, run, official, and
                    which devices are switched on for this run

    Without the template, or to override them:

    experiment_dir  folder of the experiment; the output goes to its data/ (official=True)
                    or data_test/ (official=False) folder
    dataset         name of the dataset folder of the project on NYU Box
    task            BIDS task label (letters and digits)
    subject, session, run   labels; run=None takes the next free run number
    trigger_mode    "single_channel" (one KIT line per event), "binary_coded"
                    (one code 1-255 per event) or "none" (no triggers: rest)
    triggers        single_channel: {"cue": {"line": 224, "modality": "visual"}, ...}
                    binary_coded:   {"cue": {"code": 1, "modality": "visual"}, ...}
    devices         what this experiment uses besides the display and the triggers:
                    any of responsepixx, keyboard, photodiode, eyelink, audio,
                    microphone, dial; a list, or {name: {settings}}
    more            task_description, instructions, clock (which clock stim_time
                    comes from), software={"name": "PsychoPy", "version": ...},
                    code_version, timing_constraints=[...], trigger_duration (how
                    long a pulse stays on: {"Frames": 1, "FrameMs": 8.3333} or
                    {"Ms": 30}; with a definition, PulseFrames frames of the
                    Display.RefreshRateHz of experiment.json), autosave (write after
                    every trial, default True), capture_console (default True)

    Use it with ``with``: a run that ends with an error is saved as "crashed"
    with the error in its snapshot::

        with nw_save.start_run(...) as run:
            ...
    """
    if definition is not None:
        if not (isinstance(definition, dict) and "trigger_mode" in definition):
            definition = read_definition(os.path.join(os.path.abspath(experiment_dir), str(definition)))
        dataset = dataset or definition["dataset"]
        task = task or definition["task"]
        trigger_mode = trigger_mode or definition["trigger_mode"]
        triggers = triggers if triggers is not None else (definition["triggers"] or None)
        if devices is None:
            devices = devices_of_launch(definition, launch)
        more.setdefault("task_description", definition["task_description"])
        more.setdefault("instructions", definition["instructions"])
        more.setdefault("timing_constraints", definition["timing_constraints"])
        if (trigger_mode or definition["trigger_mode"]) != "none":
            # the nominal frame; the hardware helper replaces it with the measured one
            more.setdefault("trigger_duration", {
                "Frames": definition["pulse_frames"],
                "FrameMs": 1000.0 / float(definition["display"]["RefreshRateHz"])})
    if launch is not None:
        subject = subject or launch.get("subject")
        session = launch.get("session", session)
        run = launch.get("run", run)
        official = bool(launch.get("official", official))
    for name, value in (("dataset", dataset), ("task", task), ("subject", subject)):
        if not value:
            raise ValueError("start_run needs %s (directly, or through definition= and launch=)." % name)
    the_run = Run(experiment_dir, dataset, task, subject, session=session, run=run, official=official,
                  trigger_mode=trigger_mode or "single_channel", triggers=triggers, devices=devices, **more)
    if definition is not None:
        the_run.definition = definition
        the_run.column_descriptions.update(definition["columns"])
        the_run.info["Definition"] = os.path.basename(definition["file"])
    if launch is not None:
        the_run.launch = launch
        the_run.triggers_on = bool(launch.get("use", {}).get("triggers", True))
        the_run.info["Launch"] = launch
    if definition is not None or launch is not None:
        the_run.write()
    return the_run


# ---------------------------------------------------------------------------
# Checker
# ---------------------------------------------------------------------------
BASE_PATTERN = r"sub-[A-Za-z0-9]+_ses-[A-Za-z0-9]+_task-[A-Za-z0-9]+_run-\d{2}"


def _is_na(text):
    return text is None or str(text).strip() in ("", "n/a")


def check_run(root, base):
    """Findings for one run: a list of (level, file, message), level "error" or "warning"."""
    findings = []

    def add(level, name, message):
        findings.append((level, name, message))

    match = re.match(r"^sub-([A-Za-z0-9]+)_ses-([A-Za-z0-9]+)_task-([A-Za-z0-9]+)_run-(\d{2})$", base)
    if not match:
        return [("error", base, "the name does not follow sub-<ID>_ses-<SS>_task-<task>_run-<RR>")]
    subject, session, task, run = match.group(1), match.group(2), match.group(3), int(match.group(4))
    snapshot_path = os.path.join(root, "sourcedata", "sub-" + subject, "ses-" + session, "beh",
                                 base + "_desc-snapshot_beh.json")
    try:
        with open(snapshot_path, encoding="utf-8") as fh:
            snapshot = json.load(fh)
    except (OSError, ValueError) as exc:
        return [("error", os.path.basename(snapshot_path), "snapshot missing or unreadable (%s)" % exc)]
    devices = dict((str(k).lower(), v) for k, v in (snapshot.get("Devices") or {}).items())
    unknown = sorted(set(devices) - set(DEVICES))
    if unknown:
        add("warning", "snapshot", "devices not in the standard: %s" % ", ".join(unknown))
    tables = [DEVICES[d]["table"] for d in devices if d in DEVICES and "table" in DEVICES[d]]
    tables += [t for t in snapshot.get("Tables") or [] if t not in tables]
    paths = run_paths(root, subject, session, task, run, tables=tables,
                      devices=[d for d in devices if d in DEVICES])
    status = str(snapshot.get("RunStatus", ""))
    if status not in RUN_STATUSES:
        add("error", "snapshot", 'RunStatus "%s" is not one of %s' % (status, ", ".join(RUN_STATUSES)))
    elif status != "completed":
        add("warning", "snapshot", "the run is %s, not completed" % status)
    if not os.path.isfile(paths["console_log"]):
        add("error", os.path.basename(paths["console_log"]), "console log missing")

    mode = str(snapshot.get("TriggerMode", "")).strip().lower()
    if mode not in TRIGGER_MODES:
        add("error", "snapshot", 'TriggerMode "%s" is not one of %s' % (mode, ", ".join(TRIGGER_MODES)))
    trial_ids = None
    if os.path.isfile(paths["beh"]):
        columns, rows = read_tsv(paths["beh"])
        _check_columns(add, paths["beh"], paths["beh_json"], columns, BEH_COLUMNS)
        trial_ids = set(row.get("trial_index") for row in rows)
        if len(trial_ids) != len(rows):
            add("error", os.path.basename(paths["beh"]), "trial_index is not unique")
        missing = [c for c in BEH_RECOMMENDED if c not in columns]
        if missing:
            add("warning", os.path.basename(paths["beh"]), "recommended columns absent: %s" % ", ".join(missing))
    elif mode != "none":
        add("warning", os.path.basename(paths["beh"]), "no beh.tsv: no trial was logged")

    if mode in ("single_channel", "binary_coded"):
        name = os.path.basename(paths["events"])
        if not os.path.isfile(paths["events"]) or not os.path.isfile(paths["events_json"]):
            add("error", name, "events.tsv and events.json must both exist (the pipeline needs the pair)")
        else:
            columns, rows = read_tsv(paths["events"])
            # trigger_duration is a fixed column since version 1.1; a run written by 1.0 has none
            need = [c for c in EVENTS_COLUMNS if c != "trigger_duration" or c in columns]
            need += [c for d in devices if d in DEVICES for c in DEVICES[d].get("events_columns", [])]
            md = _check_columns(add, paths["events"], paths["events_json"], columns, need)
            json_mode = re.sub(r"[^a-z0-9]+", "_", str(md.get("TriggerMode", "")).lower()).strip("_")
            if json_mode != mode:
                add("error", os.path.basename(paths["events_json"]),
                    'TriggerMode is "%s"; the pipeline skips the recording unless it is "%s"'
                    % (md.get("TriggerMode", ""), mode))
            if "TriggerDuration" not in md:
                add("warning", os.path.basename(paths["events_json"]),
                    "TriggerDuration is not declared: stage 1 cannot check how long the pulses stay on")
            else:
                try:
                    if trigger_duration_spec(md["TriggerDuration"]) is None:
                        raise ValueError("TriggerDuration is empty: give Frames with FrameMs, or Ms.")
                except ValueError as exc:
                    add("error", os.path.basename(paths["events_json"]), str(exc))
            if not isinstance(md.get("Photodiode"), dict) or "Used" not in md.get("Photodiode", {}):
                add("error", os.path.basename(paths["events_json"]), "Photodiode.Used is missing")
            elif bool(md["Photodiode"]["Used"]) != ("photodiode" in devices):
                add("error", os.path.basename(paths["events_json"]),
                    "Photodiode.Used does not match the devices of the snapshot")
            declared = md.get("TriggerChannels" if mode == "single_channel" else "TriggerCodes") or {}
            numbers = set(int(re.sub(r"\D", "", key)) for key in declared if re.sub(r"\D", "", key))
            if not numbers:
                add("error", os.path.basename(paths["events_json"]),
                    "%s is missing or empty" % ("TriggerChannels" if mode == "single_channel" else "TriggerCodes"))
            if mode == "single_channel" and "photodiode" in devices and not any(
                    str(v.get("Modality", "")).lower() == "visual" for v in declared.values() if isinstance(v, dict)):
                add("error", os.path.basename(paths["events_json"]),
                    "a photodiode is used but no trigger line has Modality visual")
            sent_rows, last_time = 0, None
            for number, row in enumerate(rows, start=2):       # line number in the file
                sent = row.get("sent") == "1"
                sent_rows += sent
                if row.get("sent") not in ("0", "1"):
                    add("error", name, "line %d: sent must be 0 or 1" % number)
                if sent != (not _is_na(row.get("value"))) or sent != (not _is_na(row.get("channel"))):
                    add("error", name, "line %d: value and channel must be filled when sent is 1 and n/a when it is 0" % number)
                    continue
                if sent:
                    try:
                        value = int(float(row["value"]))
                    except ValueError:
                        add("error", name, "line %d: value is not a number" % number)
                        continue
                    if mode == "single_channel" and (value not in KIT_TRIGGER_LINES or row["channel"] != str(value)):
                        add("error", name, "line %d: value and channel must be the same KIT line (224-231)" % number)
                    if mode == "binary_coded" and not 1 <= value <= 255:
                        add("error", name, "line %d: value must be a code from 1 to 255" % number)
                    if value not in numbers:
                        add("error", name, "line %d: %s is not declared in events.json" % (number, value))
                if not _is_na(row.get("trigger_duration")):
                    try:
                        positive = float(row["trigger_duration"]) > 0
                    except ValueError:
                        positive = False
                    if not positive:
                        add("error", name, "line %d: trigger_duration must be a positive number of seconds or n/a" % number)
                if _is_na(row.get("trial_type")):
                    add("error", name, "line %d: trial_type is empty" % number)
                if _is_na(row.get("stim_time")):
                    add("error", name, "line %d: stim_time is empty" % number)
                else:
                    time = float(row["stim_time"])
                    if last_time is not None and time < last_time:
                        add("error", name, "line %d: stim_time goes back in time; rows must be in the order "
                                           "the pulses were sent" % number)
                    last_time = time
                if trial_ids is not None and not _is_na(row.get("trial_index")) and row["trial_index"] not in trial_ids:
                    add("warning", name, "line %d: trial_index %s is not in beh.tsv" % (number, row["trial_index"]))
            if not rows:
                add("warning", name, "no pulse was logged")
            elif not sent_rows:
                add("warning", name, "no pulse was sent (triggers off): nothing to compare with a recording")
    for table in tables:
        if not os.path.isfile(paths[table]):
            add("error", os.path.basename(paths[table]), "table missing")
            continue
        columns, rows = read_tsv(paths[table])
        _check_columns(add, paths[table], paths[table + "_json"], columns, TABLES.get(table, {}).get("columns", []))
        if table == "voice":
            for row in rows:
                if not os.path.isfile(os.path.join(paths["audio_dir"], row.get("filename", ""))):
                    add("error", os.path.basename(paths[table]), "sound file missing: %s" % row.get("filename"))
    if "eyelink" in devices:
        if not os.path.isfile(paths["eyelink_json"]):
            add("error", os.path.basename(paths["eyelink_json"]), "description of the eye-tracking recording missing")
        if not os.path.isfile(paths["edf"]):
            add("error" if status == "completed" else "warning", os.path.basename(paths["edf"]),
                "EDF file missing: receive it from the host PC and save it at this path")
    return findings


def _check_columns(add, table_path, json_path, columns, required):
    """Required columns present, in front and in order; every column described in the .json."""
    name = os.path.basename(table_path)
    missing = [c for c in required if c not in columns]
    if missing:
        add("error", name, "columns missing: %s" % ", ".join(missing))
    elif columns[:len(required)] != list(required) and name.endswith(("_events.tsv", "_beh.tsv")):
        add("error", name, "the first columns must be, in this order: %s" % ", ".join(required))
    try:
        with open(json_path, encoding="utf-8") as fh:
            md = json.load(fh)
    except (OSError, ValueError):
        add("error", os.path.basename(json_path), ".json missing or unreadable")
        return {}
    for column in columns:
        entry = md.get(column)
        if not isinstance(entry, dict) or str(entry.get("Description", "")).startswith("n/a (describe"):
            add("warning", os.path.basename(json_path), 'column "%s" is not described' % column)
    return md


def check(folder):
    """Check every run found under ``folder`` (a dataset folder: .../data/<dataset>).
    Returns {base: findings}."""
    results = {}
    source = os.path.join(folder, "sourcedata")
    for here, _, files in os.walk(source):
        for name in sorted(files):
            match = re.match(r"^(%s)_desc-snapshot_beh\.json$" % BASE_PATTERN, name)
            if match:
                results[match.group(1)] = check_run(folder, match.group(1))
    return results


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) == 2 and argv[0] == "check":
        results = check(argv[1])
        if not results:
            print("No run found under %s (looking for sourcedata/sub-*/ses-*/beh/*_desc-snapshot_beh.json)." % argv[1])
            return 1
        n_errors = 0
        for base in sorted(results):
            errors = [f for f in results[base] if f[0] == "error"]
            n_errors += len(errors)
            print("%s: %s" % (base, "FAILED" if errors else "ok"))
            for level, name, message in results[base]:
                print("    %s: %s: %s" % (level, name, message))
        print("%d run(s) checked, %d error(s)." % (len(results), n_errors))
        return 1 if n_errors else 0
    if argv == ["devices"]:
        for name in DEVICES:
            print("%-13s %s" % (name, DEVICES[name]["label"]))
        return 0
    print("Usage: python nw_save.py check <dataset folder>   |   python nw_save.py devices")
    return 2


if __name__ == "__main__":
    sys.exit(main())
