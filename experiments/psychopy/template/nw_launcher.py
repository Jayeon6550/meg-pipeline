"""nw_launcher: start-up window of an experiment: who is recorded, and with what.

Part of the experiment template of the NYUAD MEG lab. Do not edit: what the
window shows comes from experiment.json.

    launch = nw_launcher.ask("experiment.json")

shows a window asking for the participant, the session and the run, whether
this is an official run or a test, and which devices are used for this run.
It returns None when the window is cancelled, otherwise a dictionary::

    launch["subject"], launch["session"]   labels (letters and digits)
    launch["run"]                          run number (empty in the window = next free one)
    launch["official"]                     True: saved in data/, False: data_test/
    launch["use"]["triggers"]              send the trigger pulses (DataPixx)
    launch["use"][<device>]                one per device of experiment.json
    launch["full_screen"]                  False: a window, for debugging
    launch["simulate"]                     True: the responses are generated
    launch["fields"][<name>]               the extra fields of experiment.json (text)
    launch["experiment_dir"], launch["definition_file"]

Hand it to ``nw_save.start_run(..., launch=launch)`` and ``nw_psychopy.Hardware(launch, run)``.

Without a window (tests, scripts), give the answers yourself; what is not given
keeps its default::

    launch = nw_launcher.ask("experiment.json", answers={"subject": "0955", "official": False,
                                                         "full_screen": False, "simulate": True})

The participant, the session and the extra fields of the last launch are
proposed again the next time (kept in data/nw_last_launch.json, a folder that
is not in Git). The switches always start from the standard official run:
everything on, full screen, no simulation.
"""

import json
import os
import re

import nw_save


def _defaults(definition):
    """An official run with everything on."""
    launch = {"subject": "", "session": "01", "run": None, "official": True, "use": {},
              "full_screen": True, "simulate": False, "fields": {}}
    if definition["trigger_mode"] != "none":
        launch["use"]["triggers"] = True
    for device in definition["devices"]:
        launch["use"][device] = True
    for field in definition["launcher"]["Fields"]:
        launch["fields"][field["Name"]] = str(field.get("Default", ""))
    return launch


def _switch_labels(definition):
    labels = {}
    if definition["trigger_mode"] != "none":
        labels["triggers"] = "Send the triggers to the MEG (DataPixx). Off: the pulses are only logged."
    for device in definition["devices"]:
        label = "Use: %s" % nw_save.DEVICES[device]["label"]
        if device == "responsepixx":
            label += ". Off: the keyboard keys of experiment.json."
        labels[device] = label
    return labels


def _merge(launch, answers):
    """Copy the answers into the launch dictionary (one level into "use" and "fields")."""
    for key, value in (answers or {}).items():
        if key in ("use", "fields") and isinstance(value, dict):
            for name, inner in value.items():
                if name in launch[key]:
                    launch[key][name] = bool(inner) if key == "use" else str(inner)
        elif key in launch:
            launch[key] = value
    return launch


def check(launch, definition, experiment_dir):
    """Check the labels and the run number; without a run number the next free one is
    taken. Returns (launch, problem); problem is "" when everything is right."""
    labels = {}
    for key, name in (("subject", "participant ID"), ("session", "session")):
        value = launch.get(key)
        if value in (None, ""):
            return launch, "Enter the %s (letters and digits)." % name
        if isinstance(value, int):
            value = "%02d" % value
        text = re.sub(r"^(sub|ses)-", "", str(value).strip(), flags=re.IGNORECASE)
        if not re.match(r"^[A-Za-z0-9]+$", text):
            return launch, ('The %s "%s" is not valid: letters and digits only (no spaces, "-" or "_").'
                            % (name, value))
        labels[key] = text
    launch.update(labels)
    root = nw_save.data_root(experiment_dir, definition["dataset"], launch["official"])
    free = nw_save.next_run(root, launch["subject"], launch["session"], definition["task"])
    run = launch.get("run")
    if run in (None, ""):
        launch["run"] = free
        return launch, ""
    try:
        run = int(str(run).strip())
    except ValueError:
        return launch, "The run must be a whole number from 1 to 99 (or empty for the next free run)."
    if not 1 <= run <= 99:
        return launch, "The run must be a whole number from 1 to 99 (or empty for the next free run)."
    log = nw_save.run_paths(root, launch["subject"], launch["session"], definition["task"], run)["console_log"]
    if os.path.exists(log):
        return launch, ("Run %02d already exists for this participant and session. The next free run is %02d."
                        % (run, free))
    launch["run"] = run
    return launch, ""


def unusual(launch):
    """What differs from the standard official run, in words ("" when nothing does)."""
    parts = ["%s off" % name for name, on in launch["use"].items() if not on]
    if not launch["full_screen"]:
        parts.append("not full screen")
    if launch["simulate"]:
        parts.append("simulated responses")
    return ", ".join(parts)


def _window(launch, definition, problem):
    """Show the window once. Returns the launch dictionary as typed, or None when cancelled."""
    from psychopy import gui
    dlg = gui.Dlg(title='%s  (%s)' % (definition["task"], definition["dataset"]),
                  labelButtonOK=" Start ", labelButtonCancel=" Cancel ")
    dlg.addText('Task "%s"  -  dataset "%s"' % (definition["task"], definition["dataset"]))
    if problem:
        dlg.addText(problem, color="red")
    dlg.addField("subject", launch["subject"], label="Participant")
    dlg.addField("session", launch["session"], label="Session")
    dlg.addField("run", "" if launch["run"] is None else str(launch["run"]), label="Run (empty = next free run)")
    dlg.addField("official", bool(launch["official"]),
                 label="Official run with a participant (saved in data/). Off: a test (saved in data_test/).")
    dlg.addText("For this run")
    for name, label in _switch_labels(definition).items():
        dlg.addField("use_" + name, bool(launch["use"][name]), label=label)
    dlg.addField("full_screen", bool(launch["full_screen"]),
                 label="Full screen on the stimulus display. Off: a window (debugging).")
    dlg.addField("simulate", bool(launch["simulate"]),
                 label="Simulate the responses (no participant: trigger test, debugging).")
    for field in definition["launcher"]["Fields"]:
        dlg.addField("field_" + field["Name"], launch["fields"][field["Name"]],
                     label=field.get("Label", field["Name"]))
    data = dlg.show()
    if not dlg.OK:
        return None
    keys = (["subject", "session", "run", "official"] + ["use_" + name for name in launch["use"]]
            + ["full_screen", "simulate"] + ["field_" + f["Name"] for f in definition["launcher"]["Fields"]])
    if not isinstance(data, dict):                       # older PsychoPy: a list, in the order of the fields
        data = dict(zip(keys, data))
    launch["subject"] = str(data["subject"]).strip()
    launch["session"] = str(data["session"]).strip()
    launch["run"] = str(data["run"]).strip() or None
    launch["official"] = bool(data["official"])
    for name in launch["use"]:
        launch["use"][name] = bool(data["use_" + name])
    launch["full_screen"] = bool(data["full_screen"])
    launch["simulate"] = bool(data["simulate"])
    for field in definition["launcher"]["Fields"]:
        launch["fields"][field["Name"]] = str(data["field_" + field["Name"]]).strip()
    return launch


def _confirm(text):
    from psychopy import gui
    dlg = gui.Dlg(title="Official run", labelButtonOK=" Start ", labelButtonCancel=" Go back ")
    dlg.addText(text)
    dlg.show()
    return bool(dlg.OK)


def ask(definition_file, answers=None):
    """Ask who is recorded and with what. Returns the launch dictionary, or None when cancelled."""
    definition_file = os.path.abspath(definition_file)
    experiment_dir = os.path.dirname(definition_file)
    definition = nw_save.read_definition(definition_file)
    launch = _defaults(definition)
    last_file = os.path.join(experiment_dir, "data", "nw_last_launch.json")
    try:
        with open(last_file, encoding="utf-8") as fh:
            last = json.load(fh)
        _merge(launch, dict((k, last[k]) for k in ("subject", "session", "fields") if k in last))
    except (OSError, ValueError):
        pass

    if answers is not None:
        _merge(launch, answers)
        launch, problem = check(launch, definition, experiment_dir)
        if problem:
            raise ValueError(problem)
    else:
        problem = ""
        while True:
            typed = _window(launch, definition, problem)
            if typed is None:
                return None
            launch, problem = check(typed, definition, experiment_dir)
            if problem:
                launch["run"] = None
                continue
            odd = unusual(launch)
            if launch["official"] and odd and not _confirm(
                    'This is an OFFICIAL run, but: %s.\n\nStart anyway? (Untick "Official run" for a test.)' % odd):
                launch["run"] = None
                continue
            break
    launch["experiment_dir"] = experiment_dir
    launch["definition_file"] = definition_file
    folder = "data" if launch["official"] else "data_test"
    print("nw_launcher: %s run -> %s/%s/sub-%s/ses-%s, run %02d"
          % ("OFFICIAL" if launch["official"] else "TEST", folder, definition["dataset"],
             launch["subject"], launch["session"], launch["run"]))
    try:
        os.makedirs(os.path.dirname(last_file), exist_ok=True)
        with open(last_file, "w", encoding="utf-8") as fh:
            json.dump({"subject": launch["subject"], "session": launch["session"], "fields": launch["fields"]}, fh)
    except OSError:
        pass
    return launch
