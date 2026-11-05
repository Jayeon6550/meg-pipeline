"""Configuration for the masked priming (lexical decision) MEG experiment.

Everything an experimenter may want to change lives here:

* ``USERS``   - one entry per project owner (stimulus lists, prime duration,
               condition -> KIT trigger-line mapping, keyboard keys, breaks).
* ``MODES``   - run presets (``production`` is the real MEG run; the others
               are test modes for visuals, triggers, the ResponsePixx box or a
               keyboard-only rehearsal).
* ``TIMING``  - the trial timeline shared by all users (mask, target, ITI...).
* ``DISPLAY`` - screen index, full screen, photodiode patch.
* ``BUTTONS`` - which ResponsePixx buttons mean "word" / "non-word".
* ``TEXT``    - the participant screens.

Nothing in the experiment code (``mp_experiment.py``) hard-codes a list file,
a trigger line or a key: it only reads this module. ``python main.py
--validate`` checks that every entry is consistent (every condition value in
every list has a trigger line, lines are unique per user, timings are whole
frames, ...).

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

CODE_VERSION = "masked_priming_psychopy_v1.0"
TASK_NAME = "maskedpriming"          # BIDS task label
TASK_LONG_NAME = "Masked priming lexical decision"

# ---------------------------------------------------------------------------
# KIT trigger lines
# ---------------------------------------------------------------------------
TRIGGER_LINE_DOUT = {
    224: 4, 225: 16, 226: 64, 227: 256,
    228: 1024, 229: 4096, 230: 16384, 231: 65536,
}
TRIGGER_LINE_MNE = {
    224: "MISC 001", 225: "MISC 002", 226: "MISC 003", 227: "MISC 004",
    228: "MISC 005", 229: "MISC 006", 230: "MISC 007", 231: "MISC 008",
}
ALL_TRIGGER_LINES = sorted(TRIGGER_LINE_DOUT)

# ---------------------------------------------------------------------------
# Users (project owners). Add a new dict here for a new project.
# ---------------------------------------------------------------------------
# ``columns`` names the CSV columns of that user's lists.
#   prime / target     - strings shown on screen (shown as they are in the csv)
#   condition          - the column used for ``trigger_map`` and ``trial_type``
#   correct            - the column holding the correct *key* of that user's
#                        keyboard scheme (see ``keys``); it is translated to
#                        'word' / 'nonword' when the list is loaded.
#   extra (optional)   - further columns copied to the behavioural file and
#                        usable in ``extra_trigger_maps``.
#
# ``trigger_map`` maps every value of ``columns['condition']`` to the KIT line
# pulsed on the first frame of the TARGET. ``extra_trigger_maps`` is a list of
# (column, {value: line}) pulsed *together* with the condition line on the
# same frame (Roberto's relatedness flag). Values absent from a map send
# nothing, so a map may deliberately leave a value out.
#
# ``response_line`` is pulsed on the first frame after a button press is
# detected (None = no response pulses).
USERS = {
    "crystal": {
        "label": "Crystal Jemy",
        "lists_dir": "users/crystal",
        "list_file": "LIST{list}.csv",
        "lists": [f"{n:02d}{v}" for n in (1, 2, 3, 4) for v in "abcde"],
        "practice_file": "Practice.csv",
        "columns": {
            "prime": "PRIME",
            "target": "TARGET",
            "condition": "RELATIONSHIP",
            "correct": "COR_ANS",
            "extra": ["LEXICALITY"],
        },
        "practice_columns": {
            "prime": "PRIME",
            "target": "TARGET",
            "condition": "CONDITION",
            "correct": "COR_ANS",
            "extra": ["LEXICALITY"],
        },
        # keyboard keys of the COR_ANS column / keyboard test modes
        "keys": {"word": "f", "nonword": "j"},
        "prime_ms": 50.0,
        "break_every": 20,                 # trials between breaks
        "trigger_map": {                   # RELATIONSHIP -> KIT line (one line per value)
            "UNREL": 224,
            "ND_W": 225,
            "D_W": 226,
            "ND_PW": 227,
            "D_PW": 228,
            "PSEUDOW": 229,
        },
        "extra_trigger_maps": [],
        "response_line": 231,
    },
    "roberto": {
        "label": "Roberto Petrosino",
        "lists_dir": "users/roberto",
        "list_file": "winter-priming_list{list}.csv",
        "lists": ["1a", "1b", "2a", "2b", "3a", "3b", "4a", "4b"],
        "practice_file": "winter-priming_warm-up.csv",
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
        "break_every": 40,
        "trigger_map": {                   # condition -> KIT line
            "word-identity": 225,
            "word-transparent": 226,       # morphological
            "word-opaque": 227,
            "word-pseudopaque": 228,       # orthographic
            "word-semantic": 229,
            "pseudo-identity": 230,        # all non-word targets share line 230
            "pseudo-transparent": 230,
            "pseudo-orthographic": 230,
            "pseudo-unrelated": 230,
            "pseudo-filler": 230,
        },
        "extra_trigger_maps": [            # relatedness flag, same frame as the condition line
            ("primetype", {"related": 224}),
        ],
        "response_line": 231,
    },
}
DEFAULT_USER = "crystal"

# ---------------------------------------------------------------------------
# Trial timeline (shared). Durations in ms are rounded to whole frames of the
# measured refresh rate at start-up; the frame counts actually used are logged.
# ---------------------------------------------------------------------------
TIMING = {
    "mask_ms": 500.0,              # forward mask "######"
    # prime_ms comes from the user entry
    "backward_mask_ms": 0.0,       # 0 = no backward mask (prime -> target directly)
    "target_max_ms": 2500.0,       # target stays until response, at most this long
    "iti_min_ms": 900.0,           # blank screen between trials, uniform jitter
    "iti_max_ms": 1500.0,
    "min_frames_between_pulses": 1,  # a line is never high on two adjacent frames
    "pulse_frames": 1,             # trigger pulse length (frames)
    "expected_refresh_hz": 120.0,  # PROPixx in the MEG; production warns if different
    "refresh_tolerance_hz": 1.0,
}

# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------
DISPLAY = {
    "screen": 0,                   # index of the projector screen on the stimulus PC
    "window_size_px": [1920, 1080],
    "windowed_size_px": [1280, 720],
    "monitor": "testMonitor",
    "background": [0, 0, 0],       # psychopy 'rgb' units (-1..1): 0 = mid grey
    "text_color": "white",
    "stim_font": "Courier",
    "stim_height": 0.05,           # 'height' units (fraction of screen height)
    "mask_text": "######",
    "instruction_font": "Arial",
    "instruction_height": 0.045,
    "instruction_wrap": 1.4,
    # Photodiode patch: a white square drawn on every frame the target is on
    # screen (black otherwise). Put the diode on it. Position in 'norm' units.
    "photodiode_patch": True,
    "photodiode_pos_norm": [1.0, 1.0],   # top-right corner (anchor is the corner)
    "photodiode_size_px": 60,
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
    "word": [("right", "green")],
    "nonword": [("right", "red")],
    # buttons that let the participant continue a "press any button" screen
    "continue": list(DIN_BITS.keys()),
}
EXPERIMENTER_KEYS = {
    "continue": ["space"],
    "abort": ["escape"],
}

# ---------------------------------------------------------------------------
# Run presets. ``production`` is the real experiment. The test modes exist so
# that each part of the chain can be checked on its own.
# ---------------------------------------------------------------------------
# response      : 'responsepixx' | 'keyboard'
# triggers      : send DataPixx triggers (needs use_datapixx)
# trigger_method: 'dout' (digital out, default) | 'pixel' (top-left pixel)
# auto_respond  : the script answers for the participant (unattended runs)
# n_trials      : None = whole list, int = first n trials (after shuffling)
# n_practice    : None = whole practice file
MODES = {
    "production": {
        "label": "Production: real MEG run (DataPixx triggers + ResponsePixx)",
        "fullscreen": True,
        "use_datapixx": True,
        "triggers": True,
        "trigger_method": "dout",
        "response": "responsepixx",
        "auto_respond": False,
        "check_refresh": True,
        "n_trials": None,
        "n_practice": None,
        "show_patches": False,         # trigger/photodiode patch enlarged and visible
        "output_root": "data",
    },
    "responsepixx_test": {
        "label": "ResponsePixx test: box responses, no triggers, short list",
        "fullscreen": True,
        "use_datapixx": True,
        "triggers": False,
        "trigger_method": "dout",
        "response": "responsepixx",
        "auto_respond": False,
        "check_refresh": False,
        "n_trials": 20,
        "n_practice": 4,
        "show_patches": False,
        "output_root": "data_test",
    },
    "trigger_test": {
        "label": "Trigger test: DataPixx triggers, auto responses, short list (watch MEG160)",
        "fullscreen": True,
        "use_datapixx": True,
        "triggers": True,
        "trigger_method": "dout",
        "response": "keyboard",
        "auto_respond": True,
        "check_refresh": True,
        "n_trials": 24,
        "n_practice": 2,
        "show_patches": False,
        "output_root": "data_test",
    },
    "keyboard": {
        "label": "Keyboard rehearsal: full list, keyboard responses, no DataPixx",
        "fullscreen": True,
        "use_datapixx": False,
        "triggers": False,
        "trigger_method": "dout",
        "response": "keyboard",
        "auto_respond": False,
        "check_refresh": False,
        "n_trials": None,
        "n_practice": None,
        "show_patches": False,
        "output_root": "data_test",
    },
    "visual_debug": {
        "label": "Visual debug: windowed, keyboard, visible patches, short list",
        "fullscreen": False,
        "use_datapixx": False,
        "triggers": False,
        "trigger_method": "dout",
        "response": "keyboard",
        "auto_respond": False,
        "check_refresh": False,
        "n_trials": 10,
        "n_practice": 3,
        "show_patches": True,
        "output_root": "data_test",
    },
}
DEFAULT_MODE = "production"

# ---------------------------------------------------------------------------
# Participant screens. ``{word}`` / ``{nonword}`` are replaced by the button
# or key names of the run ("the GREEN button" / "the J key"), ``{go}`` by the
# participant's continue action ("any button" / "the space bar").
# ---------------------------------------------------------------------------
TEXT = {
    "hold": (
        "Please hold while the MEG recording is being set up.\n\n"
        "(experimenter: press SPACE to show the instructions)"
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
