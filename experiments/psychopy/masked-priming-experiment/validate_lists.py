#!/usr/bin/env python
"""Check and approve the stimulus lists of the masked priming experiment.

The launcher (``main.py``) offers every list file it finds in a project's
folder. This script is the step in between: it reads a list, shows what the
experiment will make of it (number of trials, word / non-word split, trials
per condition) and, when you approve, stores that approval in
``projects/<project>/validation.json`` together with a fingerprint of the list.
``main.py`` warns before an official run when the chosen list has no
approval, or was edited after it.

Usage::

    python validate_lists.py                 # dialogs: pick the project, then the list
    python validate_lists.py --status        # every list and its status (writes nothing)
    python validate_lists.py --project plp --list 5                  # check, then ask on the console
    python validate_lists.py --project plp --all --approve --by HZ   # check and approve, no question

A list with a problem that would break a run (column missing, correct answer
not understood or empty, empty prime or target, no trial) cannot be approved:
fix the CSV and run this script again. No PsychoPy window and no MEG hardware
are used; where PsychoPy is not installed the questions are asked on the
console instead of in dialogs.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mp_data   # noqa: E402
from mp_config import DEFAULT_PROJECT, PROJECTS   # noqa: E402

TITLE = "Masked priming - validate lists"

# What is in this file, in reading order:
#   inspect(), approve(), print_status()   what the script does, whatever asks the questions
#   console_flow()                         the questions asked on the console
#   gui_flow()                             the same questions in PsychoPy dialogs
#   main()                                 reads the command line and picks one of the two


def default_name():
    """Who is validating, as a default for the "validated by" field: the user
    name of the computer."""
    try:
        import getpass
        return getpass.getuser()
    except Exception:   # noqa: BLE001
        return ""


def project_label(project):
    """A project as the dialogs show it: "Prime Lexicality Project (PLP)"."""
    return "%s (%s)" % (PROJECTS[project]["label"], project.upper())


def inspect(project, name):
    """Check one list. Returns ``(result, status, record, text)``: the result
    of ``mp_data.check_list``, whether the list is validated, its approval
    record if any, and the text shown to the experimenter (summary, problems,
    status)."""
    pcfg = PROJECTS[project]
    result = mp_data.check_list(pcfg, name, HERE)
    status, record = mp_data.validation_status(pcfg, name, HERE, result["fingerprint"])
    lines = ["List %s of %s" % (name, pcfg["label"]), result["file"], ""]
    lines += mp_data.describe_check(result)
    lines.append("")
    if status == "validated":
        by = (" by %s" % record["validated_by"]) if record.get("validated_by") else ""
        lines.append("Status: validated on %s%s, unchanged since." % (record.get("validated"), by))
    elif status == "changed":
        lines.append("Status: CHANGED since it was validated on %s." % record.get("validated"))
    else:
        lines.append("Status: not validated yet.")
    return result, status, record, "\n".join(lines)


def approve(project, name, result, by):
    """Store the approval of a checked list. Returns the file it was written to."""
    path = mp_data.record_validation(PROJECTS[project], name, HERE, result, validated_by=by)
    return os.path.relpath(path, HERE)


def print_status(projects):
    """Table of every list of the given projects. Returns the number of lists with problems."""
    bad = 0
    for project in projects:
        pcfg = PROJECTS[project]
        print(project_label(project))
        for p in mp_data.check_practice(pcfg, HERE):
            print("  PROBLEM  %s" % p)
        names, ignored = mp_data.discover_lists(pcfg, HERE, with_ignored=True)
        if not names:
            print("  no list file matching %s in %s"
                  % (pcfg["list_file"].replace("{list}", "*"), pcfg["lists_dir"]))
        for name in names:
            result = mp_data.check_list(pcfg, name, HERE)
            status = mp_data.validation_status(pcfg, name, HERE, result["fingerprint"])[0]
            s = result["summary"]
            what = ("%d trials (%d word, %d non-word)" % (s["n_trials"], s["n_word"], s["n_nonword"])
                    if s else "unreadable")
            flag = ("  %d PROBLEM%s" % (len(result["problems"]), "" if len(result["problems"]) == 1 else "S")
                    if result["problems"] else "")
            bad += 1 if result["problems"] else 0
            print("  list %-6s %-36s %s%s" % (name, what, mp_data.STATUS_TEXT[status], flag))
        for fname in ignored:
            print("  ignored: %s (a list name may only contain letters, digits, _ and -)" % fname)
    return bad


# ---------------------------------------------------------------------------
# Console
# ---------------------------------------------------------------------------
def _ask(prompt):
    """A question on the console; an empty answer when there is no keyboard
    to answer it (the script was started by another program)."""
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def _pick(prompt, options, extra=None):
    """Numbered choice on the console; returns the option, ``extra[0]`` or None."""
    for i, (_, label) in enumerate(options, 1):
        print("  %d) %s" % (i, label))
    if extra:
        print("  %s) %s" % (extra[0], extra[1]))
    answer = _ask(prompt).lower()
    if extra and answer == extra[0]:
        return extra[0]
    if answer.isdigit() and 1 <= int(answer) <= len(options):
        return options[int(answer) - 1][0]
    return None


def console_flow(args):
    """The whole script on the console: pick the project and the list(s)
    (unless given on the command line), show each list and ask whether to
    approve it. Returns the exit code (1 when a list has problems)."""
    # ---- which project ---------------------------------------------------------
    project = args.project
    if project is None:
        print("Which project?")
        project = _pick("Number: ", [(u, project_label(u)) for u in PROJECTS])
        if project is None:
            print("Cancelled.")
            return 0
    pcfg = PROJECTS[project]
    names = mp_data.discover_lists(pcfg, HERE)
    if not names:
        print("No list file matching %s in %s."
              % (pcfg["list_file"].replace("{list}", "*"), pcfg["lists_dir"]))
        return 1
    # ---- which list(s) -----------------------------------------------------------
    if args.all:
        chosen = names
    elif args.list_name is not None:
        if str(args.list_name) not in names:
            print("List %r not found for %s. Lists in %s: %s"
                  % (args.list_name, project, pcfg["lists_dir"], ", ".join(names)))
            return 2
        chosen = [str(args.list_name)]
    else:
        print("Which list of %s?" % project_label(project))
        options = [(n, "%s  (%s)" % (n, mp_data.STATUS_TEXT[mp_data.validation_status(pcfg, n, HERE)[0]]))
                   for n in names]
        pick = _pick("Number or a: ", options, extra=("a", "all lists"))
        if pick is None:
            print("Cancelled.")
            return 0
        chosen = names if pick == "a" else [pick]
    by = args.by if args.by is not None else default_name()
    # ---- check, show, ask ---------------------------------------------------------
    for p in mp_data.check_practice(pcfg, HERE):
        print("PROBLEM (the experiment will not start): %s" % p)
    failed = 0
    for name in chosen:
        result, status, record, text = inspect(project, name)
        print("")
        print(text)
        if result["problems"]:
            failed += 1
            print("-> NOT approved: fix the problems in the CSV and run this script again.")
            continue
        # approve? --approve says yes; otherwise ask, when somebody can answer
        hint = ""
        if args.approve:
            ok = True
        elif sys.stdin is not None and sys.stdin.isatty():
            ok = _ask("Approve this list? [y/N] ").lower() in ("y", "yes")
        else:
            ok, hint = False, " (add --approve to approve)"
        if ok:
            print("-> Approved (written to %s)." % approve(project, name, result, by))
        elif status == "validated":
            print("-> Left as it was: still validated%s." % hint.replace("approve)", "approve again)"))
        else:
            print("-> Not approved%s." % hint)
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# Dialogs (PsychoPy)
# ---------------------------------------------------------------------------
def _text_dialog(gui, title, text):
    """Show text; True when the dialog was closed with OK."""
    dlg = gui.Dlg(title=title)
    dlg.addText(text)
    dlg.show()
    return bool(dlg.OK)


def gui_flow(gui, args):
    """The whole script in dialogs: step 1 the project, step 2 the list and
    who validates, then one dialog per list (OK = approve) and a last one
    with what was done. Returns the exit code (1 when a list has problems)."""
    # ---- step 1: which project -----------------------------------------------------
    project = args.project
    if project is None:
        labels = {project_label(u): u for u in PROJECTS}
        first = project_label(DEFAULT_PROJECT) if DEFAULT_PROJECT in PROJECTS else list(labels)[0]
        fields = {"Project": [first] + [l for l in labels if l != first]}
        dlg = gui.DlgFromDict(dictionary=fields, title=TITLE + " - step 1/2", sortKeys=False)
        if not dlg.OK:
            print("Cancelled.")
            return 0
        project = labels[fields["Project"]]
    pcfg = PROJECTS[project]
    names, ignored = mp_data.discover_lists(pcfg, HERE, with_ignored=True)
    if not names:
        text = ("No file matching %s in %s.\n\nPut the list there and run this script again."
                % (pcfg["list_file"].replace("{list}", "*"), pcfg["lists_dir"]))
        print(text)
        _text_dialog(gui, TITLE, text)
        return 1
    # ---- step 2: which list(s), validated by whom -----------------------------------
    # lists that still need an approval come first, so they are the default choice
    status_of = {n: mp_data.validation_status(pcfg, n, HERE)[0] for n in names}
    ordered = [n for n in names if status_of[n] != "validated"] + \
              [n for n in names if status_of[n] == "validated"]
    labels = {"%s  (%s)" % (n, mp_data.STATUS_TEXT[status_of[n]]): n for n in ordered}
    all_label = "All %d lists" % len(names)
    by_field = "Validated by (name or initials)"
    fields = {"List": list(labels) + [all_label],
              by_field: args.by if args.by is not None else default_name()}
    dlg = gui.DlgFromDict(dictionary=fields, title="%s - step 2/2: %s" % (TITLE, pcfg["label"]),
                          order=["List", by_field], sortKeys=False)
    if not dlg.OK:
        print("Cancelled.")
        return 0
    chosen = names if fields["List"] == all_label else [labels[fields["List"]]]
    by = str(fields[by_field] or "").strip()

    # ---- check each list, show it, OK = approve -----------------------------------------
    outcome = []                         # one line per list, for the last dialog
    failed = 0
    for p in mp_data.check_practice(pcfg, HERE):
        outcome.append("PROBLEM (the experiment will not start): %s" % p)
    for name in chosen:
        result, status, record, text = inspect(project, name)
        print("")
        print(text)
        if result["problems"]:
            failed += 1
            _text_dialog(gui, "List %s - cannot be approved" % name,
                         text + "\n\nFix the problems in the CSV and run this script again.")
            outcome.append("List %s: NOT approved, %d problem%s"
                           % (name, len(result["problems"]), "" if len(result["problems"]) == 1 else "s"))
            continue
        if _text_dialog(gui, "List %s - approve?" % name,
                        text + "\n\nOK = approve this list.     Cancel = do not approve."):
            where = approve(project, name, result, by)
            outcome.append("List %s: approved (written to %s)" % (name, where))
        elif status == "validated":
            outcome.append("List %s: left as it was, still validated" % name)
        else:
            outcome.append("List %s: not approved" % name)
    for fname in ignored:
        outcome.append("Ignored: %s (a list name may only contain letters, digits, _ and -)" % fname)
    print("")
    print("\n".join(outcome))
    _text_dialog(gui, TITLE + " - done", "\n".join(outcome))
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------
def parse_args(argv):
    """The command line of validate_lists.py (``--help`` lists it)."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--project", choices=sorted(PROJECTS), default=None)
    p.add_argument("--list", dest="list_name", default=None, help="list name, e.g. 5")
    p.add_argument("--all", action="store_true", help="every list of the project")
    p.add_argument("--approve", action="store_true",
                   help="approve without asking (lists with problems are never approved)")
    p.add_argument("--by", default=None, help="name or initials stored with the approval")
    p.add_argument("--status", action="store_true", help="print every list and its status, write nothing")
    p.add_argument("--no-gui", action="store_true", help="ask on the console instead of in dialogs")
    return p.parse_args(argv)


def main(argv=None):
    """Read the command line; print the status table, or check and approve
    lists on the console or in dialogs. Returns the exit code."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.status:
        return 1 if print_status([args.project] if args.project else list(PROJECTS)) else 0
    if (args.list_name is not None or args.all) and args.project is None:
        print("--list / --all need --project")
        return 2
    # project and list given: no question about them is needed, stay on the console
    scripted = args.project is not None and (args.list_name is not None or args.all)
    if scripted or args.no_gui:
        return console_flow(args)
    try:
        from psychopy import gui
    except Exception:   # noqa: BLE001
        print("PsychoPy dialogs not available here: asking on the console.")
        return console_flow(args)
    return gui_flow(gui, args)


if __name__ == "__main__":
    sys.exit(main())
