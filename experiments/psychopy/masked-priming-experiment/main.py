#!/usr/bin/env python
"""Masked priming lexical decision task for the KIT MEG system (PsychoPy).

Run from the PsychoPy environment of the stimulus PC::

    python main.py                 # launcher: pick the user, then the list
    python main.py --validate      # self-test of the configuration and lists (no PsychoPy window)

Scripted (no dialogs)::

    python main.py --no-gui --user crystal --list 1 --participant 07 --mode production
    python main.py --no-gui --user roberto --list 2 --participant 03 --mode keyboard --break-every 64

Hardware checks (from the launcher's "Action" menu or the command line)::

    python main.py --test-buttons        # prints every ResponsePixx press for 30 s
    python main.py --test-triggers       # pulses KIT lines 224..231 in turn (open MEG160)
    python main.py --screen-info         # screens seen by PsychoPy + measured refresh rate

Modes (``mp_config.MODES``): production (default, the real run), responsepixx_test,
trigger_test, keyboard, visual_debug. Users and their lists: ``mp_config.USERS``.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
os.chdir(HERE)

from mp_config import (   # noqa: E402
    BUTTONS, DEFAULT_MODE, DEFAULT_USER, DIN_BITS, DISPLAY, EVENT_LINES, MODES, TEXT,
    TIMING, TRIGGER_LINE_DOUT, USERS,
)

ACTIONS = [
    "Run experiment",
    "Test ResponsePixx buttons (30 s, console)",
    "Test triggers on all KIT lines (open MEG160)",
    "Screen info (screens + refresh rate)",
]


# ---------------------------------------------------------------------------
# Validation (no PsychoPy needed)
# ---------------------------------------------------------------------------
def validate(base_dir=HERE, verbose=True):
    import mp_data
    from mp_experiment import ms_to_frames, response_names

    problems = []
    say = print if verbose else (lambda *a, **k: None)

    lines_used = [l for l in EVENT_LINES.values() if l is not None]
    for event, line in EVENT_LINES.items():
        if line is not None and line not in TRIGGER_LINE_DOUT:
            problems.append("EVENT_LINES[%s] = %s is not a KIT channel 224-231" % (event, line))
    if len(set(lines_used)) != len(lines_used):
        problems.append("EVENT_LINES: two events share a line")
    say("Trigger lines: %s" % EVENT_LINES)

    for name, user in USERS.items():
        say("User %s (%s)" % (name, user["label"]))
        for key in ("lists_dir", "list_file", "lists", "practice_file", "columns", "keys",
                    "prime_ms", "break_every"):
            if key not in user:
                problems.append("user %s: missing key %r" % (name, key))
        if user["keys"]["word"] == user["keys"]["nonword"]:
            problems.append("user %s: word and nonword keys are identical" % name)
        for hz in (120.0, 60.0):
            if ms_to_frames(user["prime_ms"], hz, 0) < 1:
                problems.append("user %s: prime %.1f ms is less than one frame at %.0f Hz"
                                % (name, user["prime_ms"], hz))
        for p in mp_data.check_user_lists(user, base_dir):
            problems.append("user %s: %s" % (name, p))
        try:
            practice, _ = mp_data.load_trials(user, None, base_dir, practice=True)
            say("  practice: %d trials" % len(practice))
            for ln in user["lists"]:
                trials, path = mp_data.load_trials(user, ln, base_dir)
                conds = {}
                for t in trials:
                    conds[t["condition"]] = conds.get(t["condition"], 0) + 1
                n_word = sum(1 for t in trials if t["correct"] == "word")
                say("  list %-4s %3d trials (%d word, %d non-word), conditions %s"
                    % (ln, len(trials), n_word, len(trials) - n_word, conds))
            say("  prime %.1f ms, breaks every %d trials, keys word=%s nonword=%s"
                % (user["prime_ms"], user["break_every"], user["keys"]["word"], user["keys"]["nonword"]))
        except Exception as exc:   # noqa: BLE001
            problems.append("user %s: %s" % (name, exc))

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
    if DEFAULT_MODE not in MODES or DEFAULT_USER not in USERS:
        problems.append("DEFAULT_MODE / DEFAULT_USER not defined")

    for mode in MODES.values():
        for user in USERS.values():
            names = response_names(mode, user)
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
        say("Validation passed: %d users, %d modes, all lists readable, every row has a "
            "correct answer." % (len(USERS), len(MODES)))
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


def launcher():
    user_labels = {USERS[u]["label"] + " (%s)" % u: u for u in USERS}
    mode_labels = {MODES[m]["label"]: m for m in MODES}
    default_user_label = USERS[DEFAULT_USER]["label"] + " (%s)" % DEFAULT_USER
    first = {
        "Action": ACTIONS,
        "User": [default_user_label] + [l for l in user_labels if l != default_user_label],
        "Mode": [MODES[DEFAULT_MODE]["label"]] + [l for l in mode_labels if mode_labels[l] != DEFAULT_MODE],
    }
    if _dlg("Masked priming - step 1/2", first, ["Action", "User", "Mode"]) is None:
        return None
    action = ACTIONS.index(first["Action"])
    if action == 1:
        return {"action": "test_buttons"}
    if action == 2:
        return {"action": "test_triggers"}
    if action == 3:
        return {"action": "screen_info"}
    user = user_labels[first["User"]]
    mode = mode_labels[first["Mode"]]
    ucfg, mcfg = USERS[user], MODES[mode]
    second = {
        "Participant": "",
        "Session": "01",
        "Run (blank = next)": "",
        "List": list(ucfg["lists"]),
        "Prime (ms)": str(ucfg["prime_ms"]),
        "Break every N trials (0 = none)": str(ucfg["break_every"]),
        "Trials (blank = %s)" % ("all" if mcfg["n_trials"] is None else mcfg["n_trials"]): "",
        "Screen index": str(DISPLAY["screen"]),
        "Seed (blank = random)": "",
    }
    order = list(second.keys())
    title = "Masked priming - step 2/2: %s, %s" % (ucfg["label"], mode)
    while True:
        if _dlg(title, second, order) is None:
            return None
        if second["Participant"].strip():
            break
    spec = {
        "action": "run",
        "user": user,
        "mode": mode,
        "participant": second["Participant"].strip(),
        "session": second["Session"].strip() or "01",
        "run": int(second["Run (blank = next)"]) if second["Run (blank = next)"].strip() else None,
        "list": second["List"],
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
    p.add_argument("--no-gui", action="store_true", help="do not show the dialogs (needs --user/--list/--participant)")
    p.add_argument("--user", choices=sorted(USERS), default=None)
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

    problems = validate(verbose=False)
    if problems:
        print("Configuration problems (run `python main.py --validate`):")
        for p in problems:
            print("  - " + p)
        return 1

    if args.no_gui:
        missing = [n for n, v in (("--user", args.user), ("--list", args.list_name),
                                  ("--participant", args.participant)) if not v]
        if missing:
            print("--no-gui needs " + ", ".join(missing))
            return 2
        spec = {
            "action": "run", "user": args.user, "mode": args.mode or DEFAULT_MODE,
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

    if spec["list"] not in USERS[spec["user"]]["lists"]:
        print("List %r is not one of %s" % (spec["list"], USERS[spec["user"]]["lists"]))
        return 2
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
