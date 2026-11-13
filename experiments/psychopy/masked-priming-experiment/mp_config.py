"""Configuration for the masked priming (lexical decision) MEG experiment.

Everything an experimenter may want to change lives here, in this order:

* ``EVENT_LINES``  - the KIT trigger line of each event (prime, target,
                     response). Same for every project.
* ``PROJECTS``     - one entry per project (stimulus lists, prime
                     duration, keyboard keys, default break schedule).
* ``TIMING``       - the trial timeline shared by all projects (mask, target, ITI...).
* ``DISPLAY``      - screen index, colours, font, mask, photodiode patch.
* ``BUTTONS``      - which ResponsePixx buttons mean "word" / "non-word".
* ``RUN_OPTIONS``  - the four switches of a run (eye tracker, ResponsePixx,
                     MEG triggers, debug window) as the launcher shows them
                     when it opens: the official run with a participant.
* ``TRIGGER_TEST`` - the run without participant, for the trigger count.
* ``EYETRACKER``   - EyeLink settings (Host PC address, calibration, eye).
* ``TEXT``         - the participant screens.

The values are plain Python dictionaries: change a number or a text, save,
and run ``python main.py --validate``. The two functions at the very end
(``run_settings``, ``describe_run``) are code, not settings.

Nothing in the experiment code (``mp_experiment.py``) hard-codes a list file,
a trigger line or a key: it only reads this module. The lists themselves are
not registered here: every file of a project's folder that fits the project's
``list_file`` pattern is offered by the launcher, and ``python
validate_lists.py`` is where a list is checked and approved. ``python main.py
--validate`` checks that every entry is consistent (every list readable,
every row with a correct answer, lines distinct, timings whole frames, ...).

Trigger protocol (docs page "Masked Priming English", 26 Oct 2026 version)
---------------------------------------------------------------------------
Three single-line pulses per trial: one at prime onset, one at TARGET onset
and one after the button press. Conditions, stimuli and reaction times are
not coded in the pulses; they are merged offline from ``beh.tsv`` /
``events.tsv`` by trial index. Pulses are one frame long.

KIT trigger lines
-----------------
The KIT system exposes 8 trigger channels, 224..231 (MNE names MISC 001..008).
With the DataPixx digital output each line is one bit of the 24-bit DOUT
register (same values as ``experiments/psychopy/general/utilities.py`` and the
Psychtoolbox ``trigger_template.m``):

======= ========= ========== ===========
KIT ch  MNE name  DOUT value pixel RGB
======= ========= ========== ===========
224     MISC 001  4          [4 0 0]
225     MISC 002  16         [16 0 0]
226     MISC 003  64         [64 0 0]
227     MISC 004  256        [0 1 0]
228     MISC 005  1024       [0 4 0]
229     MISC 006  4096       [0 16 0]
230     MISC 007  16384      [0 64 0]
231     MISC 008  65536      [0 0 1]
======= ========= ========== ===========
"""

CODE_VERSION = "masked_priming_psychopy_v1.5"
TASK_NAME = "maskedpriming"          # BIDS task label
TASK_LONG_NAME = "Masked priming lexical decision"

# ---------------------------------------------------------------------------
# KIT trigger lines (fixed by the wiring of the lab: do not change)
# ---------------------------------------------------------------------------
# KIT channel -> value to write to the DataPixx digital output to raise it
TRIGGER_LINE_DOUT = {
    224: 4, 225: 16, 226: 64, 227: 256,
    228: 1024, 229: 4096, 230: 16384, 231: 65536,
}
# KIT channel -> name of that channel in MNE-Python
TRIGGER_LINE_MNE = {
    224: "MISC 001", 225: "MISC 002", 226: "MISC 003", 227: "MISC 004",
    228: "MISC 005", 229: "MISC 006", 230: "MISC 007", 231: "MISC 008",
}
ALL_TRIGGER_LINES = sorted(TRIGGER_LINE_DOUT)

# Event -> KIT line pulsed (None = no pulse for that event). Practice trials
# never send pulses. One line per event, each event on its own line: this is
# the "single_channel" trigger mode of the lab's KIT general pipeline
# (pipeline/mne_pipelines/kit_general_pipelines), which names an event by the
# line that carried it. The lines and their meaning are written into every
# events.json (TriggerMode, TriggerChannels) for the pipeline.
EVENT_LINES = {
    "prime": 224,        # first frame of the prime
    "target": 225,       # first frame of the TARGET
    "response": 226,     # first flip after a word / non-word button press
}

# What each event is, written into every events.json (TriggerChannels.<line>.Modality).
# The pipeline's photodiode stage (23-kit_photodiode_timing.py) moves only the
# "visual" events to the moment the screen lit up; a response keeps its time.
EVENT_MODALITY = {
    "prime": "visual",
    "target": "visual",
    "response": "response",
}

# The photodiode recorded in the MEG, written into every events.json
# ("Photodiode") so the pipeline knows that this dataset has one and where.
# It is "Used" when the patch is drawn (DISPLAY["photodiode_patch"]).
PHOTODIODE = {
    "kit_channel": 232,            # KIT channel the photodiode is recorded on
    "mne_channel": "MISC 009",     # the same channel as MNE names it (KIT n = MISC n-223)
    # 232 is the high-sensitivity output of the photodiode box: on the projector
    # it shows the light as a train of short pulses, so the onset of one flash
    # is known to a few ms only (SD 3.5 ms in the lab's July 2026 measurement)
    # while the median over a recording is stable. 233 (MISC 010) is the
    # low-sensitivity output, with onsets clean to 1 ms.
    "sensitivity": "high",
    "screen": "PROPixx projector (the screen the participant sees)",
}

# ---------------------------------------------------------------------------
# Projects. Add a new dict here for a new project.
# ---------------------------------------------------------------------------
# The key (``plp``, ``spp``) is the short name of the project: it is what
# ``--project`` takes, the name of the output folder under ``data/`` and, by
# convention, the name of the lists folder and the prefix of the list files.
# ``label`` is the name shown in the dialogs; ``lead`` is for information only.
# ``list_file`` is the file name pattern of that project's lists inside
# ``lists_dir``: ``{list}`` stands for the list name (letters, digits, _ or -).
# Every file that fits is a list, e.g. ``plp_list5.csv`` is
# list ``5``. To add or remove a list, add or remove the CSV; then run
# ``python validate_lists.py`` to check and approve it.
# ``columns`` names the CSV columns of that project's lists.
#   prime / target     - strings shown on screen (shown as they are in the csv)
#   condition          - the column written as ``condition`` in beh.tsv / events.tsv
#   correct            - the column holding the correct *key* of that project's
#                        keyboard scheme (see ``keys``); it is translated to
#                        'word' / 'nonword' when the list is loaded ('J'/'j'
#                        and 'F'/'f' are accepted, as are 'word' / 'nonword').
#   extra (optional)   - further columns copied to the behavioural file.
# ``practice_file`` is relative to ``lists_dir``; ``practice_columns`` may
# differ from ``columns`` when the practice csv has other headers.
# ``break_every`` is the default; the launcher lets the experimenter change
# it for a run (0 = no breaks).
PROJECTS = {
    "plp": {
        "label": "Prime Lexicality Project",
        "lead": "Crystal Jemy",
        "lists_dir": "projects/plp",
        "list_file": "plp_list{list}.csv",
        "practice_file": "plp_practice.csv",
        "columns": {
            "prime": "PRIME",
            "target": "TARGET",
            "condition": "RELATIONSHIP",
            "correct": "COR_ANS",
            "extra": ["LEXICALITY", "list"],
        },
        "practice_columns": {
            "prime": "PRIME",
            "target": "TARGET",
            "condition": "RELATIONSHIP",
            "correct": "COR_ANS",
            "extra": ["LEXICALITY"],
        },
        # keyboard keys of the COR_ANS column / of the runs with keyboard responses
        "keys": {"word": "j", "nonword": "f"},
        "prime_ms": 50.0,
        "break_every": 20,                 # 80 trials -> 3 breaks
    },
    "spp": {
        "label": "Stem Priming Project",
        "lead": "Roberto Petrosino",
        "lists_dir": "projects/spp",
        "list_file": "spp_list{list}.csv",
        "practice_file": "spp_practice.csv",
        "columns": {
            "prime": "prime",
            "target": "target",
            "condition": "condition",
            "correct": "corrAns",
            "extra": ["primetype"],
        },
        "practice_columns": {
            "prime": "prime",
            "target": "target",
            "condition": "condition",
            "correct": "corrAns",
            "extra": [],
        },
        "keys": {"word": "j", "nonword": "f"},
        "prime_ms": 33.3,                  # 4 frames at 120 Hz (2 frames at 60 Hz)
        "break_every": 20,                 # 512 trials -> 25 breaks
    },
}
DEFAULT_PROJECT = "plp"

# ---------------------------------------------------------------------------
# Trial timeline (shared). Durations in ms are rounded to whole frames of the
# measured refresh rate at start-up; the frame counts actually used are logged.
# ---------------------------------------------------------------------------
TIMING = {
    "mask_ms": 500.0,              # forward mask (DISPLAY["mask_text"])
    # prime_ms comes from the project entry (and can be changed in the launcher)
    "backward_mask_ms": 0.0,       # 0 = no backward mask (prime -> target directly)
    "target_max_ms": 2500.0,       # target stays until response, at most this long
    "iti_min_ms": 900.0,           # blank screen between trials, uniform jitter
    "iti_max_ms": 1500.0,
    "min_frames_between_pulses": 1,  # a line is never high on two adjacent frames
    "pulse_frames": 1,             # trigger pulse length (frames)
    "expected_refresh_hz": 120.0,  # PROPixx in the MEG; a full-screen run warns if different
    "refresh_tolerance_hz": 1.0,
}

# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------
DISPLAY = {
    "screen": 1,                   # index of the projector screen on the stimulus PC
    "window_size_px": [1920, 1080],
    "windowed_size_px": [1280, 720],
    "monitor": "testMonitor",
    # Black background and yellow text: easier to read and less tiring in the
    # dark MSR (the room lights are off during the task).
    "background": [-1, -1, -1],    # psychopy 'rgb' units (-1..1): -1 = black, 0 = mid grey
    "text_color": "yellow",        # instructions, mask, prime and target
    # A monospaced font: every character is as wide as a character of the mask.
    # Not "Courier": on Windows that name is an old bitmap font which PsychoPy
    # cannot draw; it then uses Arial shapes with Courier spacing, so the
    # letters overlap and their tails are cut (seen on the stimulus PC, Nov 2026).
    "stim_font": "Courier New",
    "stim_height": 0.05,           # 'height' units (fraction of screen height)
    # Default mask: 10 hashes. The experimenter can type another one for a run
    # in the launcher (Advanced settings) or with --mask.
    "mask_text": "##########",
    "instruction_font": "Arial",
    "instruction_height": 0.045,
    "instruction_wrap": 1.4,
    # Photodiode patch: a square that follows the triggers exactly. It is white
    # on the frames a trigger pulse is high (one frame at the prime onset, one
    # at the target onset, one for the response pulse) and black on every
    # other frame. Put the diode on it. Position in 'norm' units.
    "photodiode_patch": True,
    "photodiode_pos_norm": [1.0, 1.0],   # top-right corner (anchor is the corner)
    # Same square as the MSWM study (experiments/psychtoolbox/MSWM/SetupTriggers.m),
    # whose photodiode signal is recorded correctly: 100 x 100 px, flush in the
    # top-right corner (x 1820-1920, y 0-100 on the 1920 x 1080 projector).
    "photodiode_size_px": 100,
    # Pixel-mode trigger pixel (only used when a mode has trigger_method='pixel')
    "pixel_mode_size_px": 1,
}

# ---------------------------------------------------------------------------
# ResponsePixx. DataPixx DIN bits of the two boxes (lab mapping, same as
# experiments/psychtoolbox/general/getButtonColor.m and the python
# getbuttonColor): bits 0-4 = right box, 5-9 = left box, order red, yellow,
# green, blue, white. A pressed button reads as bit = 1.
# ---------------------------------------------------------------------------
DIN_BITS = {
    ("right", "red"): 0, ("right", "yellow"): 1, ("right", "green"): 2,
    ("right", "blue"): 3, ("right", "white"): 4,
    ("left", "red"): 5, ("left", "yellow"): 6, ("left", "green"): 7,
    ("left", "blue"): 8, ("left", "white"): 9,
}
BUTTONS = {
    # response buttons for the lexical decision
    # right box: RED = word, YELLOW = non-word
    "word": [("right", "red")],
    "nonword": [("right", "yellow")],
    # buttons that let the participant continue a "press any button" screen
    "continue": list(DIN_BITS.keys()),
}
EXPERIMENTER_KEYS = {
    "continue": ["space"],
    "abort": ["escape"],
    "eyetracker": ["c"],      # opens the eye tracker set-up from a waiting screen
}

# ---------------------------------------------------------------------------
# Run options: the four switches of a run. The launcher shows one checkbox
# per option, ticked or not as written here. These defaults are the official
# run with a participant in the MEG; change one for a session in the launcher
# (or with --no-eyetracker / --keyboard / --no-triggers / --debug), not here.
# ---------------------------------------------------------------------------
RUN_OPTIONS = {
    "eyetracker": True,       # EyeLink: calibration before the task, EDF saved with the run
    "responsepixx": True,     # ResponsePixx button box; False = keyboard
    "triggers": True,         # pulses to the KIT system through the DataPixx
    "debug": False,           # True = a window instead of full screen
}
TRIGGER_METHOD = "dout"       # 'dout' (DataPixx digital out) | 'pixel' (top-left pixel)

# ---------------------------------------------------------------------------
# Trigger test ("Trigger test with the MEG recording" in the launcher, or
# --trigger-test): the whole run by itself, nobody in the MSR. Same screens,
# same practice, every trial of the list, same breaks and same pulses as an
# official run; the script answers for the participant and passes the waiting
# screens (instructions, "press any button", breaks), so nothing has to be
# pressed. The ResponsePixx is read as in an official run (a real press would
# count too). Record it and run the trigger count of the KIT general pipeline
# on the recording. Only the eye tracker is left out (a calibration needs an
# eye). Saved under data_test/.
# ---------------------------------------------------------------------------
TRIGGER_TEST = {
    "start_delay_s": 10,       # countdown in place of the hold screen: the recording must be running
    "screen_s": 3.0,           # how long each waiting screen stays (instructions, breaks...)
    "response_s": (0.4, 0.9),  # simulated reaction times, uniform
    "p_miss": 0.15,            # share of trials left unanswered: no response pulse, as in a real run
    "participant": "trig{project}",   # default participant ID: trigplp, trigspp
}


# ---------------------------------------------------------------------------
# Eye tracker (EyeLink). Same values as the lab's tested starter script
# (experiments/psychopy/eyetracker_demo_scripts/meg_stimulus_computer_tested),
# which follow the lab's MATLAB MGS task.
# ---------------------------------------------------------------------------
EYETRACKER = {
    "tracker_ip": "100.1.1.1",             # EyeLink Host PC
    "calibration_type": "HV9",             # 9 points; HV5 is quicker, HV13 more thorough
    "calibration_area": [0.5, 0.5],        # calibration / validation points span the central
                                           # 50% of the screen (None = tracker default)
    "tracked_eye": "RIGHT",                # 'LEFT', 'RIGHT' or None (keep the Host PC setting)
    "saccade_velocity_threshold": 35,      # deg/s
    "saccade_acceleration_threshold": 9500,  # deg/s^2
    "sample_rate": None,                   # e.g. 1000; None = keep the Host PC setting
    "target_color_255": [200, 200, 200],   # calibration target, on the background of the task
    "target_size_pct": 1.0,                # target diameter, % of the screen width
    # after the set-up screen is closed, ESC is ignored for this long, so that
    # one ESC too many does not stop the experiment
    "esc_grace_s": 2.0,
}

# ---------------------------------------------------------------------------
# Participant screens. ``{word}`` / ``{nonword}`` are replaced by the button
# or key names of the run ("the RED button" / "the J key"), ``{go}`` by the
# participant's continue action ("any button" / "the space bar").
# ---------------------------------------------------------------------------
TEXT = {
    "hold": (
        "Please hold while the MEG recording is being set up.\n\n"
        "(experimenter: press SPACE to continue)"
    ),
    # only shown when the eye tracker is on, before the EyeLink set-up screen
    "eyetracker_setup": (
        "We will now set up the eye tracker.\n\n"
        "Please keep your head still.\n"
        "When a dot appears, look at it and follow it with your eyes.\n\n"
        "(experimenter: press SPACE to open the set-up,\n"
        "then ENTER to see the camera image)"
    ),
    # stays on screen from the moment the set-up opens until ENTER shows the
    # camera image (also when the set-up is opened again with C)
    "eyetracker_keys": (
        "Eye tracker set-up\n\n"
        "Keys for the experimenter:\n\n"
        "ENTER  =  show / hide the camera image\n"
        "C  =  calibrate\n"
        "V  =  validate\n"
        "O or ESC  =  finish, when the calibration is good"
    ),
    "instructions": (
        "In this experiment, you will be reading strings of letters on the screen.\n\n"
        "Sometimes they will spell a word in English, like FOREST.\n"
        "Sometimes they will not, like BLICKET.\n\n"
        "Your task is to judge, for each string, whether it spells a word in English.\n\n"
        "If you think the string spells a word, press {word}.\n"
        "If you think it does not spell a word, press {nonword}.\n\n"
        "Please answer as fast and as accurately as you can."
    ),
    "start_practice": (
        "You are now ready to start the practice.\n\n"
        "Remember: {word} if it is a word, {nonword} if it is not.\n\n"
        "Press {go} to start the practice."
    ),
    "after_practice": (
        "Any questions? Please let us know now.\n\n"
        "Otherwise, let the experimenter know you are ready to start."
    ),
    "start_experiment": "Press {go} to start the experiment.",
    "break": (
        "Please take a short break now.\n\n"
        "{remaining} trials left.\n\n"
        "Remember: {word} if it is a word, {nonword} if it is not.\n\n"
        "Press {go} to continue."
    ),
    "end": (
        "The experiment is over!\n\n"
        "Thank you for your participation.\n\n"
        "Please remain still and wait until the experimenter comes to help you out of the room."
    ),
    "aborted": "The experiment was stopped by the experimenter.",
    # trigger test (nobody in the MSR); %d = seconds left
    "trigger_test_start": (
        "TRIGGER TEST\n\n"
        "The whole run without participant: the answers are simulated.\n"
        "The MEG recording must be running now.\n\n"
        "Starts in %d s\n\n"
        "(SPACE = start now, ESC = stop)"
    ),
    "trigger_test_end": (
        "Trigger test finished.\n\n"
        "Stop the MEG recording."
    ),
}
BUTTON_NAMES = {       # how a (box, colour) button is called on screen
    ("right", "green"): "the GREEN button",
    ("right", "red"): "the RED button",
    ("right", "blue"): "the BLUE button",
    ("right", "yellow"): "the YELLOW button",
    ("right", "white"): "the WHITE button",
    ("left", "green"): "the GREEN button (left box)",
    ("left", "red"): "the RED button (left box)",
    ("left", "blue"): "the BLUE button (left box)",
    ("left", "yellow"): "the YELLOW button (left box)",
    ("left", "white"): "the WHITE button (left box)",
}


# ---------------------------------------------------------------------------
# Code, not settings: how the run options above become a run. Used by
# main.py (launcher) and mp_experiment.py.
# ---------------------------------------------------------------------------
def run_settings(options=None):
    """Translate the run options into the settings the experiment reads.

    ``options`` may hold ``eyetracker`` (True, False or 'dummy': pylink's
    dummy tracker, to rehearse without an EyeLink), ``responsepixx``,
    ``triggers``, ``debug``, ``auto_respond`` (the script answers for the
    participant) and ``trigger_test`` (see ``TRIGGER_TEST``: the whole run
    with triggers on, the ResponsePixx read as usual, answers simulated and
    no eye tracker, whatever the other options say; only ``debug`` is kept).
    A missing or None entry takes its value from ``RUN_OPTIONS``. Other
    entries (participant, list...) are ignored.

    A run is "official" when it is the real thing: ResponsePixx, MEG
    triggers, full screen, a person answering. Only official runs are saved
    under ``data/``; every other combination is a test and goes to
    ``data_test/``. The eye tracker does not change that.
    """
    # 1. the defaults, replaced by whatever ``options`` gives
    opts = dict(RUN_OPTIONS, auto_respond=False, trigger_test=False)
    for key in opts:
        if options and options.get(key) is not None:
            opts[key] = options[key]
    # 2. a trigger test decides the other switches itself (debug is kept)
    trigger_test = bool(opts["trigger_test"])
    if trigger_test:
        opts.update(eyetracker=False, responsepixx=True, triggers=True, auto_respond=True)
    dummy = opts["eyetracker"] == "dummy"
    responsepixx, triggers, debug = bool(opts["responsepixx"]), bool(opts["triggers"]), bool(opts["debug"])
    auto = bool(opts["auto_respond"])
    # 3. official = the real thing; everything else is a test
    official = responsepixx and triggers and not debug and not auto and not dummy
    return {
        "name": "official" if official else ("trigger test" if trigger_test else "test"),
        "trigger_test": trigger_test,
        "eyetracker": bool(opts["eyetracker"]),
        "eyetracker_dummy": dummy,
        "response": "responsepixx" if responsepixx else "keyboard",
        "triggers": triggers,
        "trigger_method": TRIGGER_METHOD,
        "use_datapixx": responsepixx or triggers,   # the ResponsePixx is read through the DataPixx
        "fullscreen": not debug,
        "check_refresh": not debug,                 # warn when the screen is not at 120 Hz
        "show_patches": debug,                      # trigger / photodiode patch enlarged
        "auto_respond": auto,
        "output_root": "data" if official else "data_test",
    }


def describe_run(settings):
    """One line for the console and the dialogs."""
    if settings.get("trigger_test"):
        return ("TRIGGER TEST (the whole run without participant: MEG triggers, simulated answers, "
                "no eye tracker, %s), saved in %s/"
                % ("full screen" if settings["fullscreen"] else "DEBUG window", settings["output_root"]))
    parts = [
        ("eye tracker (dummy)" if settings["eyetracker_dummy"] else "eye tracker")
        if settings["eyetracker"] else "NO eye tracker",
        "ResponsePixx" if settings["response"] == "responsepixx" else "KEYBOARD responses",
        "MEG triggers" if settings["triggers"] else "NO MEG triggers",
        "full screen" if settings["fullscreen"] else "DEBUG window",
    ]
    if settings["auto_respond"]:
        parts.append("AUTOMATIC responses")
    return "%s run (%s), saved in %s/" % (settings["name"].upper(), ", ".join(parts),
                                         settings["output_root"])
