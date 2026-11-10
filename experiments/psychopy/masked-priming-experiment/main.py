#!/usr/bin/env python
"""Masked priming lexical decision task for the KIT MEG system (PsychoPy).

Run from the PsychoPy environment of the stimulus PC::

    python main.py                 # launcher: pick the project, then the list
    python main.py --validate      # self-test of the configuration and lists (no PsychoPy window)
    python validate_lists.py       # check one list, look at its summary and approve it

Scripted (no dialogs)::

    python main.py --no-gui --project plp --list 1 --participant 07 --mode production
    python main.py --no-gui --project spp --list 2 --participant 03 --mode keyboard --break-every 64

Hardware checks (from the launcher's "Action" menu or the command line)::

    python main.py --test-buttons        # prints every ResponsePixx press for 30 s
    python main.py --test-triggers       # pulses KIT lines 224..231 in turn (open MEG160)
    python main.py --screen-info         # screens seen by PsychoPy + measured refresh rate

Modes (``mp_config.MODES``): production (default, the real run), responsepixx_test,
trigger_test, keyboard, visual_debug. Projects: ``mp_config.PROJECTS``.

The lists of a project are the files found in the project's folder: adding or
removing a CSV is all it takes. Before a run the practice file and the chosen
list are checked; a problem that would break the run stops it. A list that
was not approved with ``validate_lists.py``, or was edited since, only gives a
warning (a dialog to confirm in production mode).
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(HERE)

from mp_config import (   # noqa: E402
    BUTTONS, DEFAULT_MODE, DEFAULT_PROJECT, DIN_BITS, DISPLAY, EVENT_LINES, MODES, TEXT,
    TIMING, TRIGGER_LINE_DOUT, PROJECTS,
)
import mp_data   # noqa: E402

ACTIONS = [
    "Run experiment",
    "Test ResponsePixx buttons (30 s, console)",
    "Test triggers on all KIT lines (open MEG160)",
    "Screen info (screens + refresh rate)",
]


# ---------------------------------------------------------------------------
# Validation (no PsychoPy needed)
# ---------------------------------------------------------------------------
def validate(base_dir=HERE, verbose=True, lists=True):
    """Check the configuration and, with ``lists=True``, the practice file and
    every list found in each project's folder. Returns the problems (empty = fine)."""
    from mp_experiment import ms_to_frames, response_names

    problems = []
    pending = []
    say = print if verbose else (lambda *a, **k: None)

    lines_used = [l for l in EVENT_LINES.values() if l is not None]
    for event, line in EVENT_LINES.items():
        if line is not None and line not in TRIGGER_LINE_DOUT:
            problems.append("EVENT_LINES[%s] = %s is not a KIT channel 224-231" % (event, line))
    if len(set(lines_used)) != len(lines_used):
        problems.append("EVENT_LINES: two events share a line")
    say("Trigger lines: %s" % EVENT_LINES)

    for name, project in PROJECTS.items():
        say("Project %s (%s)" % (name, project["label"]))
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
        for hz in (120.0, 60.0):
            if ms_to_frames(project["prime_ms"], hz, 0) < 1:
                problems.append("project %s: prime %.1f ms is less than one frame at %.0f Hz"
                                % (name, project["prime_ms"], hz))
        if not lists:
            continue
        practice_problems = mp_data.check_practice(project, base_dir)
        for p in practice_problems:
            problems.append("project %s: %s" % (name, p))
        if not practice_problems:
            practice, _ = mp_data.load_trials(project, None, base_dir, practice=True)
            say("  practice: %d trials" % len(practice))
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

    for kind in ("word", "nonword", "continue"):
        for b in BUTTONS[kind]:
            if tuple(b) not in DIN_BITS:
                problems.append("BUTTONS[%s]: unknown button %s" % (kind, b))
    if set(map(tuple, BUTTONS["word"])) & set(map(tuple, BUTTONS["nonword"])):
        problems.append("BUTTONS: a button is both word and nonword")

    for name, mode in MODES.items():
        for key in ("fullscreen", "use_datapixx", "triggers", "trigger_method", "response",
                    "auto_respond", "check_refresh", "n_trials", "n_practice", "show_patches",
                    "output_root"):
            if key not in mode:
                problems.append("mode %s: missing key %r" % (name, key))
        if mode["response"] not in ("responsepixx", "keyboard"):
            problems.append("mode %s: response must be responsepixx or keyboard" % name)
        if mode["response"] == "responsepixx" and not mode["use_datapixx"]:
            problems.append("mode %s: responsepixx needs use_datapixx" % name)
        if mode["triggers"] and not mode["use_datapixx"]:
            problems.append("mode %s: triggers need use_datapixx" % name)
        if mode["trigger_method"] not in ("dout", "pixel"):
            problems.append("mode %s: trigger_method must be dout or pixel" % name)
    if DEFAULT_MODE not in MODES or DEFAULT_PROJECT not in PROJECTS:
        problems.append("DEFAULT_MODE / DEFAULT_PROJECT not defined")

    for mode in MODES.values():
        for project in PROJECTS.values():
            names = response_names(mode, project)
            for key, text in TEXT.items():
                try:
                    text.replace("{remaining}", "0").format(**names)
                except (KeyError, IndexError, ValueError) as exc:
                    problems.append("TEXT[%s]: bad placeholder (%s)" % (key, exc))
    if TIMING["iti_min_ms"] > TIMING["iti_max_ms"]:
        problems.append("TIMING: iti_min_ms > iti_max_ms")
    if TIMING["pulse_frames"] < 1 or TIMING["min_frames_between_pulses"] < 1:
        problems.append("TIMING: pulse_frames and min_frames_between_pulses must be >= 1")
    if DISPLAY["photodiode_size_px"] < 1:
        problems.append("DISPLAY: photodiode_size_px must be >= 1")

    say("")
    if problems:
        say("VALIDATION FAILED (%d problems):" % len(problems))
        for p in problems:
            say("  - " + p)
    else:
        say("Validation passed: %d projects, %d modes, all lists readable, every row has a "
            "correct answer." % (len(PROJECTS), len(MODES)))
    if pending:
        say("Not approved yet (production runs will warn; run `python validate_lists.py`): %s"
            % ", ".join(pending))
    return problems


# ---------------------------------------------------------------------------
# Launcher dialogs
# ---------------------------------------------------------------------------
def _dlg(title, fields, order):
    """DlgFromDict wrapper returning the dict or None when cancelled."""
    from psychopy import gui
    dlg = gui.DlgFromDict(dictionary=fields, title=title, order=order, sortKeys=False)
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


def check_picked_list(spec, use_gui=True, base_dir=HERE):
    """Gate before a run. Returns an exit code to stop, or None to go on.

    A problem of the practice file or of the chosen list that would break the
    run stops it, in every mode. A list that was not approved with
    ``validate_lists.py``, or that changed since its approval, only gives a
    warning: a dialog to confirm in production mode (with the launcher), a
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
    if use_gui and spec["mode"] == "production":
        if not _message("Masked priming - list not validated",
                        text + "\n\nOK = run anyway.     Cancel = stop."):
            print("Cancelled.")
            return 0
    return None


def launcher():
    project_labels = {"%s (%s)" % (PROJECTS[u]["label"], u.upper()): u for u in PROJECTS}
    mode_labels = {MODES[m]["label"]: m for m in MODES}
    default_project_label = "%s (%s)" % (PROJECTS[DEFAULT_PROJECT]["label"], DEFAULT_PROJECT.upper())
    first = {
        "Action": ACTIONS,
        "Project": [default_project_label] + [l for l in project_labels if l != default_project_label],
        "Mode": [MODES[DEFAULT_MODE]["label"]] + [l for l in mode_labels if mode_labels[l] != DEFAULT_MODE],
    }
    if _dlg("Masked priming - step 1/2", first, ["Action", "Project", "Mode"]) is None:
        return None
    action = ACTIONS.index(first["Action"])
    if action == 1:
        return {"action": "test_buttons"}
    if action == 2:
        return {"action": "test_triggers"}
    if action == 3:
        return {"action": "screen_info"}
    project = project_labels[first["Project"]]
    mode = mode_labels[first["Mode"]]
    pcfg, mcfg = PROJECTS[project], MODES[mode]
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
    second = {
        "Participant": "",
        "Session": "01",
        "Run (blank = next)": "",
        "List": list(list_labels),
        "Prime (ms)": str(pcfg["prime_ms"]),
        "Break every N trials (0 = none)": str(pcfg["break_every"]),
        "Trials (blank = %s)" % ("all" if mcfg["n_trials"] is None else mcfg["n_trials"]): "",
        "Screen index": str(DISPLAY["screen"]),
        "Seed (blank = random)": "",
    }
    order = list(second.keys())
    title = "Masked priming - step 2/2: %s, %s" % (pcfg["label"], mode)
    while True:
        if _dlg(title, second, order) is None:
            return None
        if second["Participant"].strip():
            break
    spec = {
        "action": "run",
        "project": project,
        "mode": mode,
        "participant": second["Participant"].strip(),
        "session": second["Session"].strip() or "01",
        "run": int(second["Run (blank = next)"]) if second["Run (blank = next)"].strip() else None,
        "list": list_labels[second["List"]],
        "prime_ms": float(second["Prime (ms)"]) if second["Prime (ms)"].strip() else None,
        "break_every": int(second["Break every N trials (0 = none)"])
        if second["Break every N trials (0 = none)"].strip() else None,
        "n_trials": int(second[order[6]]) if second[order[6]].strip() else None,
        "screen": int(second["Screen index"]) if second["Screen index"].strip() else None,
        "seed": int(second["Seed (blank = random)"]) if second["Seed (blank = random)"].strip() else None,
    }
    return spec


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--validate", action="store_true", help="check configuration and lists, then exit")
    p.add_argument("--test-buttons", action="store_true", help="print ResponsePixx presses for 30 s")
    p.add_argument("--test-triggers", action="store_true", help="pulse every KIT line in turn")
    p.add_argument("--screen-info", action="store_true", help="list screens and measure the refresh rate")
    p.add_argument("--no-gui", action="store_true", help="do not show the dialogs (needs --project/--list/--participant)")
    p.add_argument("--project", choices=sorted(PROJECTS), default=None)
    p.add_argument("--mode", choices=sorted(MODES), default=None)
    p.add_argument("--list", dest="list_name", default=None)
    p.add_argument("--participant", default=None)
    p.add_argument("--session", default="01")
    p.add_argument("--run", type=int, default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--screen", type=int, default=None)
    p.add_argument("--n-trials", type=int, default=None)
    p.add_argument("--prime-ms", type=float, default=None)
    p.add_argument("--break-every", type=int, default=None, help="trials between breaks (0 = none)")
    p.add_argument("--trigger-method", choices=["dout", "pixel"], default="dout",
                   help="for --test-triggers")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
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

    problems = validate(verbose=False, lists=False)
    if problems:
        print("Configuration problems (run `python main.py --validate`):")
        for p in problems:
            print("  - " + p)
        return 1

    if args.no_gui:
        missing = [n for n, v in (("--project", args.project), ("--list", args.list_name),
                                  ("--participant", args.participant)) if not v]
        if missing:
            print("--no-gui needs " + ", ".join(missing))
            return 2
        spec = {
            "action": "run", "project": args.project, "mode": args.mode or DEFAULT_MODE,
            "list": args.list_name, "participant": args.participant, "session": args.session,
            "run": args.run, "seed": args.seed, "screen": args.screen,
            "n_trials": args.n_trials, "prime_ms": args.prime_ms, "break_every": args.break_every,
        }
    else:
        spec = launcher()
        if spec is None:
            print("Cancelled.")
            return 0
        if args.mode and spec.get("action") == "run":
            spec["mode"] = args.mode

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

    code = check_picked_list(spec, use_gui=not args.no_gui)
    if code is not None:
        return code
    if spec.get("seed") is None:
        import random
        spec["seed"] = random.randrange(1, 2 ** 31)
    spec["base_dir"] = HERE
    print("Spec: %s" % spec)
    from mp_experiment import Experiment
    status = Experiment(spec).run()
    print("Finished: %s" % status)
    return 0 if status == "completed" else 3


if __name__ == "__main__":
    sys.exit(main())
