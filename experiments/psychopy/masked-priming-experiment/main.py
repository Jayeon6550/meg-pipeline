#!/usr/bin/env python
"""Masked priming lexical decision task for the KIT MEG system (PsychoPy).

Run from the PsychoPy environment of the stimulus PC::

    python main.py                 # launcher: project and options, then participant and list
    python main.py --validate      # self-test of the configuration and lists (no PsychoPy window)
    python validate_lists.py       # check one list, look at its summary and approve it

The launcher has one checkbox per option. They open ticked for the official
run with a participant in the MEG (``mp_config.RUN_OPTIONS``)::

    Eye tracker (EyeLink)           untick = no eye tracking
    ResponsePixx button box         untick = keyboard
    MEG triggers (DataPixx)         untick = no pulses
    Debug mode                      tick   = a window instead of full screen

Only the official combination (ResponsePixx, MEG triggers, full screen) is
saved under ``data/``; any other combination is a test and goes to
``data_test/``. The eye tracker does not change that.

Scripted (no dialogs); each flag switches one option away from the official run::

    python main.py --no-gui --project plp --list 1 --participant 07
    python main.py --no-gui --project spp --list 2 --participant 03 --no-eyetracker
    python main.py --no-gui --project plp --list 1 --participant test --keyboard --no-triggers --no-eyetracker --debug

With the launcher the same flags preset the checkboxes (``python main.py --debug``).

Trigger test (launcher: Action "Trigger test with the MEG recording", or the
command line): the whole run by itself (practice, every trial of the list,
breaks) with simulated answers, nothing to press. Record it in the MEG and
count the triggers with the KIT pipeline::

    python main.py --trigger-test                              # launcher, trigger test preselected
    python main.py --no-gui --trigger-test --project plp       # no dialogs: first list, whole run

Hardware checks (from the launcher's "Action" menu or the command line)::

    python main.py --test-buttons        # prints every ResponsePixx press for 30 s
    python main.py --test-triggers       # pulses KIT lines 224..231 in turn (open MEG160)
    python main.py --screen-info         # screens seen by PsychoPy + measured refresh rate

The eye tracker and the DataPixx are reached before anything is written or
shown: when one of them is off, a dialog says so and offers to try again, to
run without it, or to stop.

The lists of a project are the files found in the project's folder: adding or
removing a CSV is all it takes. Before a run the practice file and the chosen
list are checked; a problem that would break the run stops it. A list that
was not approved with ``validate_lists.py``, or was edited since, only gives a
warning (a dialog to confirm for an official run).
"""

import argparse
import importlib.util
import os
import sys

# The folder of this file: the other modules, the lists (projects/) and the
# output (data/, data_test/) are found from here, wherever the script is
# started from.
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(HERE)

from mp_config import (   # noqa: E402
    BUTTONS, DEFAULT_PROJECT, DIN_BITS, DISPLAY, EVENT_LINES, EXPERIMENTER_KEYS, EYETRACKER,
    PROJECTS, RUN_OPTIONS, TEXT, TIMING, TRIGGER_LINE_DOUT, TRIGGER_METHOD, TRIGGER_TEST, describe_run,
    run_settings,
)
import mp_data   # noqa: E402

# What is in this file, in reading order:
#   validate()          the self-test of the configuration and the lists (--validate)
#   launcher()          the two dialogs before a run
#   run_experiment()    starts mp_experiment.Experiment; dialog when a device is off
#   main()              reads the command line and calls the three above

# ---------------------------------------------------------------------------
# The launcher: its menu, its checkboxes and its fields
# ---------------------------------------------------------------------------
ACTIONS = [         # the "Action" menu of step 1, in this order
    "Run the experiment",
    "Trigger test with the MEG recording (no participant, simulated answers)",
    "ResponsePixx button Check (30 s, console)",
    "Trigger Check the triggers on all KIT lines (requires opening MEG160)",
    "Visual Check: Check the screens and the refresh rate",
]
# the same actions as the code calls them (same order as ACTIONS)
ACTION_KEYS = ["run", "trigger_test", "test_buttons", "test_triggers", "screen_info"]
CHECKBOXES = [      # (run option of mp_config.RUN_OPTIONS, label in the launcher)
    ("eyetracker", "Eye tracker (EyeLink)"),
    ("responsepixx", "ResponsePixx button box (untick = keyboard)"),
    ("triggers", "MEG triggers (DataPixx)"),
    ("debug", "Debug mode (window, not full screen)"),
]
# the line of step 2 that is clicked to show the advanced settings
ADVANCED = "Advanced settings (run, prime, mask, breaks, trials, screen, seed)"
ADVANCED_FIELDS = {     # advanced setting -> its field in step 2 of the launcher
    "run": "Run number (blank = next free)",
    "prime_ms": "Prime duration (ms)",
    "mask": "Mask shown before the prime",
    "break_every": "Break every N trials (0 = no breaks)",
    "n_trials": "Number of trials (blank = whole list)",
    "n_practice": "Number of practice trials (blank = all)",
    "screen": "Screen index",
    "seed": "Seed (blank = random)",
}
LIBRARIES = [       # (module, what needs it)
    ("psychopy", "always"),
    ("pypixxlib", "ResponsePixx and MEG triggers"),
    ("pylink", "eye tracker"),
    ("EyeLinkCoreGraphicsPsychoPy", "eye tracker calibration screen"),
]


# ---------------------------------------------------------------------------
# Validation (no PsychoPy needed)
# ---------------------------------------------------------------------------
# Each _check_... function below looks at one part of mp_config and adds a
# line to ``problems`` for everything that is wrong. ``say`` prints a line of
# the report (it does nothing when validate() is called with verbose=False).
def _check_trigger_lines(problems, say):
    """EVENT_LINES: real KIT lines, one per event, and described in the
    events.json the KIT pipeline reads."""
    lines_used = [l for l in EVENT_LINES.values() if l is not None]
    for event, line in EVENT_LINES.items():
        if line is not None and line not in TRIGGER_LINE_DOUT:
            problems.append("EVENT_LINES[%s] = %s is not a KIT channel 224-231" % (event, line))
    if len(set(lines_used)) != len(lines_used):
        problems.append("EVENT_LINES: two events share a line")
    say("Trigger lines: %s" % EVENT_LINES)
    try:
        sidecar = mp_data.events_json()
        named = sorted(sidecar["TriggerChannels"])
        if sidecar["TriggerMode"] != "single_channel" or named != sorted("KIT%d" % l for l in lines_used):
            problems.append("events.json does not name every trigger line for the KIT pipeline (%s)" % named)
        say("KIT pipeline: events.json TriggerMode %s, %s" % (
            sidecar["TriggerMode"],
            ", ".join("%s = %s" % (k, v["TrialType"]) for k, v in sorted(sidecar["TriggerChannels"].items()))))
    except Exception as exc:        # a wrong EVENT_LINES entry is already reported above
        problems.append("events.json for the KIT pipeline cannot be built (%s: %s)" % (type(exc).__name__, exc))
    for column in ("channel", "value", "trigger_delay", "trial_type"):
        if column not in mp_data.EVENTS_COLUMNS:
            problems.append("events.tsv has no '%s' column (needed by the KIT pipeline)" % column)


def _check_projects(problems, pending, say, base_dir, lists):
    """PROJECTS: every entry complete and sensible and, with ``lists``, its
    practice file and every list file readable. Lists that are fine but not
    approved yet are added to ``pending``."""
    from mp_experiment import ms_to_frames
    for name, project in PROJECTS.items():
        say("Project %s (%s)" % (name, project["label"]))
        # the entry itself
        missing = [key for key in ("lists_dir", "list_file", "practice_file", "columns", "keys",
                                   "prime_ms", "break_every") if key not in project]
        for key in missing:
            problems.append("project %s: missing key %r" % (name, key))
        if missing:
            continue
        if str(project["list_file"]).count("{list}") != 1:
            problems.append("project %s: list_file must contain {list} exactly once" % name)
            continue
        if project["keys"]["word"] == project["keys"]["nonword"]:
            problems.append("project %s: word and nonword keys are identical" % name)
        for hz in (120.0, 60.0):         # the prime must last at least one frame
            if ms_to_frames(project["prime_ms"], hz, 0) < 1:
                problems.append("project %s: prime %.1f ms is less than one frame at %.0f Hz"
                                % (name, project["prime_ms"], hz))
        if not lists:
            continue
        # the practice file
        practice_problems = mp_data.check_practice(project, base_dir)
        for p in practice_problems:
            problems.append("project %s: %s" % (name, p))
        if not practice_problems:
            practice, _ = mp_data.load_trials(project, None, base_dir, practice=True)
            say("  practice: %d trials" % len(practice))
        # every list found in the project's folder
        found, ignored = mp_data.discover_lists(project, base_dir, with_ignored=True)
        if not found:
            problems.append("project %s: no list file matching %s in %s"
                            % (name, project["list_file"].replace("{list}", "*"), project["lists_dir"]))
        for ln in found:
            res = mp_data.check_list(project, ln, base_dir)
            for p in res["problems"]:
                problems.append("project %s: list %s: %s" % (name, ln, p))
            status = mp_data.validation_status(project, ln, base_dir, res["fingerprint"])[0]
            if status != "validated":
                pending.append("%s %s" % (name, ln))
            s = res["summary"]
            if s:
                say("  list %-4s %3d trials (%d word, %d non-word), conditions %s  [%s]"
                    % (ln, s["n_trials"], s["n_word"], s["n_nonword"], s["conditions"],
                       mp_data.STATUS_TEXT[status]))
        for fname in ignored:
            say("  ignored: %s (a list name may only contain letters, digits, _ and -)" % fname)
        say("  prime %.1f ms, breaks every %d trials, keys word=%s nonword=%s"
            % (project["prime_ms"], project["break_every"], project["keys"]["word"], project["keys"]["nonword"]))


def _check_buttons(problems):
    """BUTTONS: known buttons, and no button that means both answers."""
    for kind in ("word", "nonword", "continue"):
        for b in BUTTONS[kind]:
            if tuple(b) not in DIN_BITS:
                problems.append("BUTTONS[%s]: unknown button %s" % (kind, b))
    if set(map(tuple, BUTTONS["word"])) & set(map(tuple, BUTTONS["nonword"])):
        problems.append("BUTTONS: a button is both word and nonword")


def _check_run_options(problems, say):
    """RUN_OPTIONS, TRIGGER_METHOD, DEFAULT_PROJECT; says what the launcher
    opens with."""
    for key, _ in CHECKBOXES:
        if not isinstance(RUN_OPTIONS.get(key), bool):
            problems.append("RUN_OPTIONS[%s] must be True or False" % key)
    if TRIGGER_METHOD not in ("dout", "pixel"):
        problems.append("TRIGGER_METHOD must be dout or pixel")
    if DEFAULT_PROJECT not in PROJECTS:
        problems.append("DEFAULT_PROJECT not defined")
    if not problems:
        say("Launcher opens with: %s" % describe_run(run_settings()))
        if run_settings()["name"] != "official":
            say("  NOTE: RUN_OPTIONS is not the official run (ResponsePixx, MEG triggers, full screen).")


def _check_eyetracker(problems):
    """EYETRACKER: values the EyeLink accepts."""
    et = EYETRACKER
    if et["calibration_type"] not in ("H3", "HV3", "HV5", "HV9", "HV13"):
        problems.append("EYETRACKER: calibration_type %r is not H3, HV3, HV5, HV9 or HV13"
                        % et["calibration_type"])
    area = et["calibration_area"]
    if area is not None and not (len(area) == 2 and all(0 < float(a) <= 1 for a in area)):
        problems.append("EYETRACKER: calibration_area must be None or two numbers between 0 and 1")
    if et["tracked_eye"] not in (None, "LEFT", "RIGHT"):
        problems.append("EYETRACKER: tracked_eye must be 'LEFT', 'RIGHT' or None")
    if not str(et["tracker_ip"]).strip():
        problems.append("EYETRACKER: tracker_ip is empty")


def _check_keys(problems):
    """The keys of the experimenter (SPACE, ESC, C) must not be answer keys."""
    reserved = set(k for keys in EXPERIMENTER_KEYS.values() for k in keys)
    for name, project in PROJECTS.items():
        clash = reserved & set(str(k).lower() for k in project.get("keys", {}).values())
        if clash:
            problems.append("project %s: key %s is also an experimenter key (EXPERIMENTER_KEYS)"
                            % (name, ", ".join(sorted(clash))))


def _check_texts(problems):
    """TEXT: every screen is there and its {word} / {nonword} / {go}
    placeholders can be filled in, with the button box and with the keyboard."""
    from mp_experiment import response_names
    for responsepixx in (True, False):
        for project in PROJECTS.values():
            if "keys" not in project:
                continue
            names = response_names(run_settings({"responsepixx": responsepixx}), project)
            for key, text in TEXT.items():
                try:
                    text.replace("{remaining}", "0").format(**names)
                except (KeyError, IndexError, ValueError) as exc:
                    problems.append("TEXT[%s]: bad placeholder (%s)" % (key, exc))
    for key in ("hold", "eyetracker_setup", "eyetracker_keys", "instructions", "start_practice", "after_practice",
                "start_experiment", "break", "end", "aborted", "trigger_test_start", "trigger_test_end"):
        if key not in TEXT:
            problems.append("TEXT[%s] is missing" % key)
    countdown = TEXT.get("trigger_test_start", "")
    if countdown.count("%d") != 1 or "%" in countdown.replace("%d", ""):
        problems.append("TEXT[trigger_test_start] must contain %d (the seconds left) once, and no other %")


def _check_trigger_test(problems, say):
    """TRIGGER_TEST: times and shares that make sense."""
    try:
        tt = TRIGGER_TEST
        lo, hi = tt["response_s"]
        if not 0.5 <= float(tt["screen_s"]) <= 600:
            problems.append("TRIGGER_TEST: screen_s must be between 0.5 and 600")
        if not 0 <= float(tt["start_delay_s"]) <= 600:
            problems.append("TRIGGER_TEST: start_delay_s must be between 0 and 600")
        if not 0 < float(lo) <= float(hi) < TIMING["target_max_ms"] / 1000.0:
            problems.append("TRIGGER_TEST: response_s must be two times inside the response window")
        if not 0 <= float(tt["p_miss"]) < 1:
            problems.append("TRIGGER_TEST: p_miss must be at least 0 and below 1")
        if not any(ch.isalnum() for ch in str(tt["participant"]).replace("{project}", "")):
            problems.append("TRIGGER_TEST: participant needs letters or digits")
        say("Trigger test: %s" % describe_run(run_settings({"trigger_test": True})))
    except (KeyError, TypeError, ValueError) as exc:
        problems.append("TRIGGER_TEST: %s: %s" % (type(exc).__name__, exc))


def _check_timing_and_display(problems):
    """TIMING and DISPLAY: values the frame loop and the screen can work with."""
    if TIMING["iti_min_ms"] > TIMING["iti_max_ms"]:
        problems.append("TIMING: iti_min_ms > iti_max_ms")
    if TIMING["pulse_frames"] < 1 or TIMING["min_frames_between_pulses"] < 1:
        problems.append("TIMING: pulse_frames and min_frames_between_pulses must be >= 1")
    if DISPLAY["photodiode_size_px"] < 1:
        problems.append("DISPLAY: photodiode_size_px must be >= 1")
    if not str(DISPLAY["mask_text"]).strip():
        problems.append("DISPLAY: mask_text is empty")
    if sys.platform == "win32":
        for key in ("stim_font", "instruction_font"):
            if str(DISPLAY[key]).strip().lower() == "courier":
                problems.append("DISPLAY[%s]: 'Courier' cannot be drawn correctly on Windows "
                                "(letters overlap); use 'Courier New'" % key)


def _report_libraries(say):
    """Say which of the libraries this Python can import (nothing is imported)."""
    say("")
    say("Libraries in this Python (%s):" % sys.executable)
    for module, use in LIBRARIES:
        try:
            found = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            found = False
        say("  %-28s %-10s needed for: %s" % (module, "found" if found else "NOT FOUND", use))


def validate(base_dir=HERE, verbose=True, lists=True):
    """Check the configuration and, with ``lists=True``, the practice file and
    every list found in each project's folder. Returns the problems (empty = fine).

    This is ``python main.py --validate``. A shorter version (``verbose=False,
    lists=False``) runs before every start of the experiment."""
    problems = []       # everything that is wrong, as lines of text
    pending = []        # lists that are fine but not approved yet
    say = print if verbose else (lambda *a, **k: None)

    _check_trigger_lines(problems, say)
    _check_projects(problems, pending, say, base_dir, lists)
    _check_buttons(problems)
    _check_run_options(problems, say)
    _check_eyetracker(problems)
    _check_keys(problems)
    _check_texts(problems)
    _check_trigger_test(problems, say)
    _check_timing_and_display(problems)

    # the verdict
    say("")
    if problems:
        say("VALIDATION FAILED (%d problems):" % len(problems))
        for p in problems:
            say("  - " + p)
    else:
        say("Validation passed: %d projects, all lists readable, every row has a correct "
            "answer." % len(PROJECTS))
    if pending:
        say("Not approved yet (official runs will warn; run `python validate_lists.py`): %s"
            % ", ".join(pending))
    _report_libraries(say)
    return problems


# ---------------------------------------------------------------------------
# Launcher dialogs
# ---------------------------------------------------------------------------
def _foldable():
    """True when this PsychoPy can fold dialog fields away: the fields whose
    key ends in ``|cfg`` then sit behind a line that is clicked to show them
    (PsychoPy 2023.2 and later)."""
    try:
        from psychopy.gui import util
        return hasattr(util, "makeDisplayParams")
    except Exception:   # noqa: BLE001
        return False


def _dlg(title, fields, order, fixed=None, fold_label=None, unfold=False):
    """DlgFromDict wrapper returning the dict or None when cancelled. A bool
    is shown as a checkbox, a list as a drop-down menu. Fields whose key ends
    in ``|cfg`` are folded away behind a line reading ``fold_label``;
    ``unfold`` opens that section from the start."""
    from psychopy import gui
    dlg = gui.DlgFromDict(dictionary=fields, title=title, order=order, fixed=fixed or [],
                          sortKeys=False, show=False)
    fold = getattr(dlg, "readmore", None)
    if fold is not None:
        try:
            if fold_label:
                fold.setLabel(fold_label)
            if unfold and not fold.state:
                fold.onToggle()
        except Exception:   # noqa: BLE001
            pass
    dlg.show()
    if not dlg.OK:
        return None
    return fields


def _message(title, text):
    """Show a text dialog. True when it was closed with OK."""
    from psychopy import gui
    dlg = gui.Dlg(title=title)
    dlg.addText(text)
    dlg.show()
    return bool(dlg.OK)


def _choose(title, text, choices):
    """Show ``text`` and a menu of choices. Returns the choice, or None when cancelled."""
    from psychopy import gui
    dlg = gui.Dlg(title=title)
    dlg.addText(text)
    dlg.addField("What now?", choices=list(choices))
    data = dlg.show()
    if not dlg.OK:
        return None
    value = data.get("What now?") if isinstance(data, dict) else (data[-1] if data else None)
    return value if value in choices else choices[0]


def _number(text, kind, name, minimum=None):
    """Typed value of a dialog field: None when blank, ValueError with a
    message for the experimenter when it is not a number."""
    text = str("" if text is None else text).strip()
    if not text:
        return None
    try:
        value = kind(text)
    except ValueError:
        raise ValueError("%s: '%s' is not a %s." % (name, text, "whole number" if kind is int else "number"))
    if minimum is not None and value < minimum:
        raise ValueError("%s must be %s or more." % (name, minimum))
    return value


def _mask(text):
    """Mask typed in the launcher: None when blank (the default mask is used)."""
    text = str("" if text is None else text).strip()
    if len(text) > 40:
        raise ValueError("Mask: at most 40 characters.")
    return text or None


def check_picked_list(spec, use_gui=True, base_dir=HERE):
    """Gate before a run. Returns an exit code to stop, or None to go on.

    A problem of the practice file or of the chosen list that would break the
    run stops it, whatever the options. A list that was not approved with
    ``validate_lists.py``, or that changed since its approval, only gives a
    warning: a dialog to confirm for an official run (with the launcher), a
    console line otherwise.
    """
    pcfg = PROJECTS[spec["project"]]
    spec["list"] = str(spec["list"])
    available = mp_data.discover_lists(pcfg, base_dir)
    if spec["list"] not in available:
        print("List %r not found for %s. Lists in %s: %s"
              % (spec["list"], spec["project"], pcfg["lists_dir"], ", ".join(available) or "none"))
        return 2
    result = mp_data.check_list(pcfg, spec["list"], base_dir)
    problems = mp_data.check_practice(pcfg, base_dir)
    problems += ["list %s: %s" % (spec["list"], p) for p in result["problems"]]
    if problems:
        shown = problems[:12]
        if len(problems) > len(shown):
            shown.append("... and %d more" % (len(problems) - len(shown)))
        text = ("The run cannot start. Fix the file in %s and start again "
                "(`python validate_lists.py` shows the details):\n\n%s"
                % (pcfg["lists_dir"], "\n".join("- " + p for p in shown)))
        print(text)
        if use_gui:
            _message("Masked priming - list problem", text)
        return 2
    status, record = mp_data.validation_status(pcfg, spec["list"], base_dir, result["fingerprint"])
    if status == "validated":
        by = (" by %s" % record["validated_by"]) if record.get("validated_by") else ""
        print("List %s: validated on %s%s." % (spec["list"], record.get("validated"), by))
        return None
    what = "was changed after it was validated" if status == "changed" else "has not been validated"
    text = ("List %s of %s %s.\n\nRun `python validate_lists.py` to look at its summary "
            "and approve it." % (spec["list"], pcfg["label"], what))
    print("WARNING: " + text.replace("\n\n", " "))
    if use_gui and run_settings(spec)["name"] == "official":
        if not _message("Masked priming - list not validated",
                        text + "\n\nOK = run anyway.     Cancel = stop."):
            print("Cancelled.")
            return 0
    return None


def trigger_test_participant(project):
    """Default participant ID of a trigger test (``trigplp``)."""
    return str(TRIGGER_TEST["participant"]).replace("{project}", project)


def launcher(preset=None):
    """The dialogs before a run. Step 1: project and one checkbox per run
    option (ticked as in ``mp_config.RUN_OPTIONS``, the official run), and the
    action: the experiment, the trigger test (the whole run by itself, with
    simulated answers: step 2 then opens filled in), or a hardware check. Step 2:
    participant, session and list; the rarely changed settings are in the same
    window, folded away behind the "Advanced settings" line (click it to show
    them). ``preset`` (from the command line) changes what the dialogs show at
    first.

    Returns the run specification, ``{'action': ...}`` for a hardware check,
    or None when a dialog was cancelled."""
    preset = preset or {}
    # the four run options: the defaults of mp_config, changed by the command line
    options = {key: RUN_OPTIONS[key] for key, _ in CHECKBOXES}
    for key in options:
        if preset.get(key) is not None:
            options[key] = preset[key]

    # ---- step 1: what to run ------------------------------------------------
    # A dialog is described by a dictionary {field label: value}: a list gives a
    # drop-down menu (its first entry is the one selected), True / False a
    # checkbox, text a text field. After OK the dictionary holds the answers.
    project_labels = {"%s (%s)" % (PROJECTS[p]["label"], p.upper()): p for p in PROJECTS}
    wanted = preset.get("project") or DEFAULT_PROJECT
    first = {"Project": sorted(project_labels, key=lambda label: project_labels[label] != wanted)}
    for key, label in CHECKBOXES:
        first[label] = bool(options[key])
    preselect = ACTIONS[ACTION_KEYS.index("trigger_test")] if preset.get("trigger_test") else ACTIONS[0]
    first["Action"] = sorted(ACTIONS, key=lambda label: label != preselect)   # stable: preselected first
    if _dlg("Masked priming - step 1/2", first, list(first)) is None:
        return None
    action = ACTION_KEYS[ACTIONS.index(first["Action"])] if first["Action"] in ACTIONS else "run"
    if action not in ("run", "trigger_test"):
        return {"action": action}        # a hardware check: no second dialog
    trigger_test = action == "trigger_test"
    project = project_labels[first["Project"]]
    pcfg = PROJECTS[project]
    for key, label in CHECKBOXES:
        options[key] = bool(first[label])
    # --eyetracker-dummy on the command line: keep it when the box stayed ticked
    if options["eyetracker"] and preset.get("eyetracker") == "dummy":
        options["eyetracker"] = "dummy"
    options["auto_respond"] = preset.get("auto_respond")
    options["trigger_test"] = trigger_test
    if trigger_test:      # what a trigger test is, whatever the boxes say (Debug mode is kept)
        options.update(eyetracker=False, responsepixx=True, triggers=True, auto_respond=True)
    settings = run_settings(options)

    # ---- step 2: who, and which list ------------------------------------------
    # the lists are the files present in the project's folder; the label says
    # which ones were not approved with validate_lists.py (or changed since)
    list_labels = {}
    for ln in mp_data.discover_lists(pcfg, HERE):
        status = mp_data.validation_status(pcfg, ln, HERE)[0]
        label = ln if status == "validated" else "%s  (%s)" % (ln, mp_data.STATUS_TEXT[status])
        list_labels[label] = ln
    if not list_labels:
        text = ("No file matching %s in %s.\n\nPut a list there and start again."
                % (pcfg["list_file"].replace("{list}", "*"), pcfg["lists_dir"]))
        print(text)
        _message("Masked priming - no list found", text)
        return None
    this_run = "%s run, saved in %s/%s" % (settings["name"].upper(), settings["output_root"], project)
    participant = str(preset.get("participant") or "")
    if trigger_test:
        # everything is filled in: OK starts it. The checkboxes of step 1 do not
        # apply (only Debug mode is kept).
        this_run = ("TRIGGER TEST: the whole run without participant (practice, all trials, breaks; "
                    "simulated answers, MEG triggers, no eye tracker%s). Start the MEG recording, "
                    "then OK. Saved in %s/%s"
                    % (", window" if not settings["fullscreen"] else "", settings["output_root"], project))
        participant = participant or trigger_test_participant(project)
    session = str(preset.get("session") or "01")
    picked = str(preset.get("list") or "")
    # the rarely changed settings: same window, folded away until their line is
    # clicked (PsychoPy folds the fields whose name ends in "|cfg")
    flag = "|cfg" if _foldable() else ""
    defaults = {"prime_ms": pcfg["prime_ms"], "mask": DISPLAY["mask_text"],
                "break_every": pcfg["break_every"],
                "screen": DISPLAY["screen"]}
    # what each advanced field shows: the value given on the command line,
    # else its default, else nothing
    typed = {key: str(defaults.get(key, "") if preset.get(key) is None else preset[key])
             for key in ADVANCED_FIELDS}
    unfold = any(preset.get(key) is not None for key in ADVANCED_FIELDS)   # show what was preset
    # The dialog comes back, with what was typed, until everything in it can
    # be used (or it is cancelled).
    while True:
        second = {
            "This run": this_run,
            "Participant": participant,
            "Session": session,
            "List": sorted(list_labels, key=lambda label: list_labels[label] != picked),
        }
        for key, name in ADVANCED_FIELDS.items():
            second[name + flag] = typed[key]
        if _dlg("Masked priming - step 2/2: %s" % pcfg["label"], second, list(second),
                fixed=["This run"], fold_label=ADVANCED, unfold=unfold) is None:
            return None
        # read the answers back
        participant = str(second["Participant"]).strip()
        session = str(second["Session"]).strip() or "01"
        picked = list_labels.get(second["List"], picked)
        for key, name in ADVANCED_FIELDS.items():
            typed[key] = str(second[name + flag]).strip()
        if not (any(ch.isalnum() for ch in participant) and any(ch.isalnum() for ch in session)):
            _message("Masked priming - participant",
                     "Type a participant ID and a session (letters and digits).")
            continue
        try:                             # a blank field gives None: "use the default"
            advanced = {
                "run": _number(typed["run"], int, "Run number", 1),
                "prime_ms": _number(typed["prime_ms"], float, "Prime duration", 1),
                "mask": _mask(typed["mask"]),
                "break_every": _number(typed["break_every"], int, "Break every N trials", 0),
                "n_trials": _number(typed["n_trials"], int, "Number of trials", 1),
                "n_practice": _number(typed["n_practice"], int, "Number of practice trials", 1),
                "screen": _number(typed["screen"], int, "Screen index", 0),
                "seed": _number(typed["seed"], int, "Seed"),
            }
            break
        except ValueError as err:
            unfold = True                # reopen with the advanced settings showing
            _message("Masked priming - check the advanced settings", str(err))

    # the run specification: everything mp_experiment.Experiment needs to know
    spec = {"action": "run", "project": project, "participant": participant,
            "session": session, "list": picked}
    spec.update(options)
    spec.update(advanced)
    return spec


def run_experiment(spec, use_gui=True):
    """Run the experiment. When the eye tracker or the DataPixx cannot be
    reached, nothing has been written or shown yet: say so and, with the
    launcher, let the experimenter try again, go on without it, or stop.
    Returns the exit code."""
    from mp_experiment import Experiment
    from mp_hardware import HardwareError
    while True:                          # again after "Try again" or "Run without"
        print("Spec: %s" % spec)
        try:
            status = Experiment(spec).run()
        except HardwareError as err:
            eye = err.device == "eyetracker"
            print("\nThe run did not start: %s\nNothing was written." % err)
            if not use_gui:
                return 4
            choices = ["Try again",
                       "Run WITHOUT the eye tracker" if eye else
                       "Run as a TEST without the Vpixx hardware (keyboard, no triggers)",
                       "Stop"]
            if spec.get("trigger_test") and not eye:
                choices.pop(1)           # a trigger test without the DataPixx tests nothing
            pick = _choose("Masked priming - %s not available" % ("eye tracker" if eye else "DataPixx"),
                           "%s\n\nThe run has not started and nothing was written." % err, choices)
            if pick == choices[0]:
                continue
            if pick == choices[1] and len(choices) == 3:
                if eye:
                    spec["eyetracker"] = False
                else:
                    spec["responsepixx"] = spec["triggers"] = False
                continue
            print("Stopped.")
            return 4
        print("Finished: %s" % status)
        return 0 if status == "completed" else 3


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def parse_args(argv):
    """The command line of main.py (``python main.py --help`` lists it)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--validate", action="store_true", help="check configuration and lists, then exit")
    p.add_argument("--trigger-test", action="store_true",
                   help="the whole run by itself (practice, every trial, breaks) with simulated answers "
                        "and MEG triggers, nothing to press: record it and count the triggers with the "
                        "KIT pipeline")
    p.add_argument("--test-buttons", action="store_true", help="print ResponsePixx presses for 30 s")
    p.add_argument("--test-triggers", action="store_true", help="pulse every KIT line in turn")
    p.add_argument("--screen-info", action="store_true", help="list screens and measure the refresh rate")
    p.add_argument("--no-gui", action="store_true", help="do not show the dialogs (needs --project/--list/--participant)")
    p.add_argument("--project", choices=sorted(PROJECTS), default=None)
    p.add_argument("--list", dest="list_name", default=None)
    p.add_argument("--participant", default=None)
    p.add_argument("--session", default="01")
    o = p.add_argument_group("run options (default: the official run of mp_config.RUN_OPTIONS)")
    o.add_argument("--no-eyetracker", action="store_true", help="no eye tracking")
    o.add_argument("--eyetracker-dummy", action="store_true",
                   help="pylink's dummy tracker: rehearse the eye tracking steps without an EyeLink")
    o.add_argument("--keyboard", action="store_true", help="keyboard responses instead of the ResponsePixx")
    o.add_argument("--no-triggers", action="store_true", help="no MEG triggers")
    o.add_argument("--debug", action="store_true", help="a window instead of full screen")
    o.add_argument("--auto-respond", action="store_true",
                   help="the script answers for the participant (unattended trigger tests)")
    a = p.add_argument_group("advanced settings")
    a.add_argument("--run", type=int, default=None)
    a.add_argument("--seed", type=int, default=None)
    a.add_argument("--screen", type=int, default=None)
    a.add_argument("--n-trials", type=int, default=None)
    a.add_argument("--n-practice", type=int, default=None)
    a.add_argument("--prime-ms", type=float, default=None)
    a.add_argument("--mask", default=None, help="mask shown before the prime (default: 10 hashes)")
    a.add_argument("--break-every", type=int, default=None, help="trials between breaks (0 = none)")
    a.add_argument("--trigger-method", choices=["dout", "pixel"], default="dout",
                   help="for --test-triggers")
    return p.parse_args(argv)


def options_from_args(args):
    """Run options given on the command line; None = not given (keep the
    default of ``mp_config.RUN_OPTIONS``)."""
    return {
        "eyetracker": "dummy" if args.eyetracker_dummy else (False if args.no_eyetracker else None),
        "responsepixx": False if args.keyboard else None,
        "triggers": False if args.no_triggers else None,
        "debug": True if args.debug else None,
        "auto_respond": True if args.auto_respond else None,
        "trigger_test": True if args.trigger_test else None,
    }


def main(argv=None):
    """Read the command line and do what it asks. Returns the exit code:
    0 done, 1 configuration problem, 2 wrong arguments or list problem,
    3 run stopped before the end, 4 hardware not available."""
    args = parse_args(sys.argv[1:] if argv is None else argv)

    # ---- the commands that do one thing and exit -----------------------------
    if args.validate:
        return 1 if validate() else 0
    if args.test_buttons:
        from mp_experiment import test_buttons
        test_buttons()
        return 0
    if args.test_triggers:
        from mp_experiment import test_triggers
        test_triggers(method=args.trigger_method, screen=args.screen)
        return 0
    if args.screen_info:
        from mp_experiment import screen_info
        screen_info()
        return 0

    # ---- a run: first make sure the configuration is usable -------------------
    problems = validate(verbose=False, lists=False)
    if problems:
        print("Configuration problems (run `python main.py --validate`):")
        for p in problems:
            print("  - " + p)
        return 1

    # ---- what to run: from the command line (--no-gui) or from the launcher ----
    given = options_from_args(args)
    given.update({
        "project": args.project, "list": args.list_name, "participant": args.participant,
        "session": args.session, "run": args.run, "seed": args.seed, "screen": args.screen,
        "n_trials": args.n_trials, "n_practice": args.n_practice, "prime_ms": args.prime_ms,
        "break_every": args.break_every, "mask": args.mask,
    })
    if args.no_gui and args.trigger_test and args.project:
        # a trigger test needs no more than the project: first list, default ID
        lists = mp_data.discover_lists(PROJECTS[args.project], HERE)
        given["list"] = given["list"] or (lists[0] if lists else None)
        given["participant"] = given["participant"] or trigger_test_participant(args.project)
        given.update(eyetracker=False, responsepixx=True, triggers=True, auto_respond=True)
        args.list_name, args.participant = given["list"], given["participant"]
    if args.no_gui:
        missing = [n for n, v in (("--project", args.project), ("--list", args.list_name),
                                  ("--participant", args.participant)) if not v]
        if missing:
            print("--no-gui needs " + ", ".join(missing))
            return 2
        spec = dict(given, action="run")
    else:
        spec = launcher(given)
        if spec is None:
            print("Cancelled.")
            return 0

    # ---- a hardware check picked in the launcher ---------------------------------
    if spec["action"] == "test_buttons":
        from mp_experiment import test_buttons
        test_buttons()
        return 0
    if spec["action"] == "test_triggers":
        from mp_experiment import test_triggers
        test_triggers(screen=args.screen)
        return 0
    if spec["action"] == "screen_info":
        from mp_experiment import screen_info
        screen_info()
        return 0

    # ---- the run -------------------------------------------------------------------
    code = check_picked_list(spec, use_gui=not args.no_gui)      # list readable? approved?
    if code is not None:
        return code
    if spec.get("seed") is None:         # the seed decides the trial order; it is saved with the run
        import random
        spec["seed"] = random.randrange(1, 2 ** 31)
    spec["base_dir"] = HERE
    return run_experiment(spec, use_gui=not args.no_gui)


if __name__ == "__main__":
    sys.exit(main())
