"""Masked priming lexical decision: the experiment itself.

The run is one continuous frame loop. Every stimulus change happens on a
flip, trigger pulses are placed on exact frames by
:class:`mp_hardware.TriggerController`, and between two flips the response
device is polled every 0.5 ms so reaction times do not depend on the frame
rate.

Trial timeline (times rounded to whole frames of the measured refresh rate)::

    ITI (blank, jittered) | mask ##### | prime  | [backward mask] | TARGET ... until response, max 2.5 s
                                         ^ prime pulse (224)      ^ target pulse (225)
                                                                              ^ response pulse (226) on the
                                                                                first flip after the press

Phases: hold screen (experimenter SPACE) -> [eye tracker set-up: camera,
calibration, validation] -> instructions (experimenter SPACE) -> "press any
button" (participant) -> practice -> "any questions?" (experimenter SPACE) ->
"press any button" (participant) -> main trials with breaks -> end screen
(experimenter SPACE). ESC on the stimulus-PC keyboard stops the run at any
time; everything recorded so far is saved.

Eye tracking (when the run has it, see ``mp_eyetracker``): the tracker and
the DataPixx are reached before anything is written or shown. The EyeLink
records each stretch of trials between two waiting screens and is stopped
during the breaks; C on a waiting screen opens the set-up again. Every event
of a trial is also a message in the EDF (``TRIALID``, ``MASK_ONSET``,
``PRIME_ONSET``, ``TARGET_ONSET``, ``RESPONSE_WORD`` / ``RESPONSE_NONWORD``,
``TARGET_OFFSET``, the trial variables, ``TRIAL_RESULT``); the onset messages
are sent on the flip, after the trigger of that flip. The EDF is copied from
the Host PC when the run ends, however it ends.

How to read this file
---------------------
Everything is in the class :class:`Experiment`; ``main.py`` creates one and
calls ``run()``. Start with ``Experiment.run`` (near the end of the class): it
is the run from top to bottom, and each line of it calls one of the methods
above it. The methods are grouped in this order:

==================== ========================================================
Set-up               ``connect_hardware``, ``prepare_output``, ``load_lists``,
                     ``open_window``, ``open_hardware``, ``compute_frames``
One frame            ``flip`` (every frame of the run goes through it),
                     ``check_abort``, ``poll_until_next_flip``, ``settle``
Screens              ``show_text`` (instructions, breaks...), ``countdown``
Eye tracker          ``eyetracker_setup``, ``eye_start`` / ``eye_stop``,
                     ``eye_trial_start`` / ``eye_trial_end``, ``finish_eyetracker``
Trials               ``run_trial`` (one trial, frame by frame), ``run_block``
The run              ``run``, ``trigger_test_report``
Saving               ``summary``, ``save``, ``close``
==================== ========================================================

After the class come the three hardware checks of the launcher
(``test_buttons``, ``test_triggers``, ``screen_info``).

Words used in the code: a *flip* shows the next video frame; a *frame* is one
refresh of the screen (8.33 ms at 120 Hz); a *pulse* is a trigger sent to the
MEG; the *device* is whatever gives the answers (button box, keyboard or the
simulated participant).
"""

import os
import random
import sys
import time
import traceback

import mp_data
from mp_config import (
    BUTTONS, BUTTON_NAMES, DISPLAY, EVENT_LINES, EXPERIMENTER_KEYS, EYETRACKER, PROJECTS, TEXT,
    TIMING, TRIGGER_LINE_MNE, TRIGGER_TEST, describe_run, run_settings,
)
from mp_eyetracker import EyeTracker, clean
from mp_hardware import (
    AutoResponder, CombinedReader, DataPixx, HardwareError, KeyboardReader, ResponsePixxReader,
    TriggerController,
)


class Aborted(Exception):
    """Raised when the experimenter presses ESC."""


class Tee:
    """Mirror stdout/stderr into the console log file."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for s in self.streams:
            try:
                s.write(text)
                s.flush()
            except Exception:   # noqa: BLE001
                pass

    def flush(self):
        for s in self.streams:
            try:
                s.flush()
            except Exception:   # noqa: BLE001
                pass


def ms_to_frames(ms, refresh_hz, minimum=0):
    """A duration in ms as a whole number of frames (rounded to the nearest
    frame, never fewer than ``minimum``): 50 ms at 120 Hz -> 6 frames."""
    return max(int(minimum), int(round(float(ms) / 1000.0 * float(refresh_hz))))


def extra_columns(rows, fixed):
    """Names of the columns found in ``rows`` that are not in ``fixed``, in
    the order they first appear: the extra columns of the stimulus list, which
    are written after the fixed columns of a table."""
    extra = []
    for row in rows:
        for key in row:
            if key not in fixed and key not in extra:
                extra.append(key)
    return extra


def response_names(run_cfg, project_cfg):
    """Return the {word}/{nonword}/{go} words for the participant screens:
    button names with the ResponsePixx ("the RED button"), key names with the
    keyboard ("the J key")."""
    if run_cfg["response"] == "responsepixx":
        word = BUTTON_NAMES.get(tuple(BUTTONS["word"][0]), str(BUTTONS["word"][0]))
        nonword = BUTTON_NAMES.get(tuple(BUTTONS["nonword"][0]), str(BUTTONS["nonword"][0]))
        go = "any button"
    else:
        word = "the %s key" % str(project_cfg["keys"]["word"]).upper()
        nonword = "the %s key" % str(project_cfg["keys"]["nonword"]).upper()
        go = "the space bar"
    return {"word": word, "nonword": nonword, "go": go}


class Experiment:
    """One run. ``spec`` keys: project, list, participant, session, run
    (None = next), seed (None = random), screen (None = DISPLAY), n_trials
    and n_practice (None = all), prime_ms (None = project default), mask
    (None = ``DISPLAY['mask_text']``),
    break_every (None = project default, 0 = no breaks), base_dir, and the
    run options of ``mp_config.run_settings``: eyetracker, responsepixx,
    triggers, debug, auto_respond (None = ``mp_config.RUN_OPTIONS``) and
    trigger_test (the run without participant of ``mp_config.TRIGGER_TEST``)."""

    def __init__(self, spec, log=print):
        # --- what to run ---------------------------------------------------
        self.spec = dict(spec)                           # the choices of the launcher / command line
        self.project_cfg = PROJECTS[spec["project"]]     # the project's entry in mp_config
        self.run_cfg = run_settings(spec)                # the run options turned into settings
        self.base_dir = spec.get("base_dir") or os.path.dirname(os.path.abspath(__file__))
        # --- console log ------------------------------------------------------
        self._out = log
        self._early_log = []         # lines printed before the console log file exists
        self._console_fh = None      # the console log file of the run, once it is open
        # --- window and devices (created in the set-up methods) -----------------
        self.win = None              # PsychoPy window
        self.dpx = None              # mp_hardware.DataPixx
        self.trig = None             # mp_hardware.TriggerController
        self.kb = None               # keyboard of the stimulus PC (SPACE, ESC, C)
        self.device = None           # where the answers come from (mp_hardware.CombinedReader)
        self.auto = None             # mp_hardware.AutoResponder when the answers are simulated
        self.clock = None            # the clock of the run: every time in the output files
        # --- eye tracker ----------------------------------------------------------
        self.eye = None              # mp_eyetracker.EyeTracker when the run has eye tracking
        self.eye_info = {"enabled": bool(self.run_cfg["eyetracker"])}   # goes into the snapshot
        self._eye_done = False       # the EDF was closed and copied
        self._eye_warned = False     # "not recording" was already said for this stretch of trials
        self._eye_hint = False       # the "press C to recalibrate" line was already printed
        self._eye_label = ""         # name of the stretch of trials being recorded
        self._trial_number = 0       # TRIALID of the EDF: counts practice and main trials
        self._abort_blocked_until = 0.0   # ESC is ignored until this time (after the eye set-up)
        # --- frames and timing -------------------------------------------------------
        self.frame_n = 0             # number of the next frame (counts every flip of the run)
        self.frame_dur = 1.0 / TIMING["expected_refresh_hz"]   # replaced by the measured value
        self.refresh_hz = None       # refresh rate measured when the window opens
        self.last_flip = None        # time of the previous flip (None = do not count a dropped frame)
        self.dropped = 0             # frames that came late
        self.frames = {}             # duration of each part of a trial, in frames (compute_frames)
        # --- trials and results ---------------------------------------------------------
        self.practice, self.main = [], []    # the trials to run (load_lists)
        self.list_paths = {}
        self.list_info = {}          # which list, its fingerprint and validation (snapshot)
        self.beh_rows = []           # one dict per finished trial (-> beh.tsv)
        self.status = "not started"  # running / completed / aborted / error
        self.paths = None            # every output path of the run (prepare_output)
        # --- what the screens say ---------------------------------------------------------
        self.names = response_names(self.run_cfg, self.project_cfg)
        self.mask_text = str(spec.get("mask") or DISPLAY["mask_text"])
        # with simulated answers the waiting screens pass by themselves after this long
        self.auto_screen_s = float(TRIGGER_TEST["screen_s"]) if self.run_cfg["trigger_test"] else 2.0
        self.rng = random.Random(spec.get("seed"))       # trial order and blank durations

    def log(self, text):
        """Print a line. Once the run has its folder, everything printed is
        also written to its console log file (see ``prepare_output``)."""
        self._out(text)
        if self._console_fh is None:
            self._early_log.append(str(text))

    # ------------------------------------------------------------------
    # Set-up
    # ------------------------------------------------------------------
    def connect_hardware(self):
        """Reach the eye tracker and the DataPixx before anything is written
        or shown. A device that is off raises HardwareError: no file exists
        yet and no window is open, so the run can simply be started again."""
        cfg = self.run_cfg
        self.log("Run: %s" % describe_run(cfg))
        if cfg["eyetracker"]:
            self.eye = EyeTracker(EYETRACKER, dummy=cfg["eyetracker_dummy"], log=self.log)
            # the name on the Host PC (at most 8 characters): project letter, participant,
            # session, run (P0010101), as the lab's Psychtoolbox experiments do; the start
            # time (month day hour minute) when the labels are too long for that
            root = os.path.join(self.base_dir, cfg["output_root"], self.spec["project"])
            subject = mp_data.bids_label(self.spec["participant"], "participant")
            session = mp_data.bids_label(self.spec.get("session") or "01", "session")
            run = self.spec.get("run") or mp_data.next_run(root, subject, session)
            host_name = mp_data.edf_host_name(self.spec["project"], subject, session, run)
            self.eye.connect(host_name or time.strftime("%m%d%H%M"),
                             note="masked-priming-experiment %s" % self.spec["project"])
        self.dpx = DataPixx(cfg["use_datapixx"], pixel_mode=cfg["trigger_method"] == "pixel",
                            log=self.log)
        try:
            self.dpx.open()
        except Exception as exc:   # noqa: BLE001
            library, self.dpx.dp = self.dpx.dp, None     # every later DataPixx call is a no-op
            try:
                if library is not None:
                    library.DPxClose()
            except Exception:   # noqa: BLE001
                pass
            raise HardwareError(
                "datapixx",
                "The DataPixx cannot be used (%s: %s).\n"
                "It is needed for the ResponsePixx buttons and for the MEG triggers. Check "
                "that the Vpixx boxes are on and connected (see restart_vpixx.py) and that "
                "pypixxlib is installed in this Python." % (type(exc).__name__, exc))

    def prepare_output(self):
        """Create the folders of the run, pick its run number and start the
        console log. A run never writes over the files of another run."""
        root = os.path.join(self.base_dir, self.run_cfg["output_root"], self.spec["project"])
        subject = mp_data.bids_label(self.spec["participant"], "participant")
        session = mp_data.bids_label(self.spec.get("session") or "01", "session")
        run = self.spec.get("run") or mp_data.next_run(root, subject, session)
        paths = mp_data.make_paths(root, subject, session, run, create=True)
        if any(os.path.exists(paths[k]) for k in ("beh", "console_log", "edf")):
            raise RuntimeError("Output %s exists already; choose another run number."
                               % paths["beh"])
        self.paths = paths           # only now: save() must never touch an existing run
        self.spec["run"] = run
        self._console_fh = open(self.paths["console_log"], "w", encoding="utf-8")
        for line in self._early_log:     # what was printed while the hardware was reached
            self._console_fh.write(line + "\n")
        # from here on everything printed (also error messages) goes to the
        # console and to the log file
        sys.stdout = Tee(sys.__stdout__, self._console_fh)
        sys.stderr = Tee(sys.__stderr__, self._console_fh)
        self.log("Output base: %s" % self.paths["base"])

    def load_lists(self):
        """Read the practice file and the chosen list, shuffle each (the seed
        of the run decides the order), keep the first N trials when the
        experimenter asked for fewer, and number the trials."""
        practice, ppath = mp_data.load_trials(self.project_cfg, None, self.base_dir, practice=True)
        main, mpath = mp_data.load_trials(self.project_cfg, self.spec["list"], self.base_dir)
        self.rng.shuffle(practice)
        self.rng.shuffle(main)
        n_main = self.spec.get("n_trials")       # None = the whole list
        n_prac = self.spec.get("n_practice")     # None = every practice trial
        if n_main:
            main = main[:int(n_main)]
        if n_prac:
            practice = practice[:int(n_prac)]
        # trial_index: position of the trial in its block, from 0. It links the
        # rows of beh.tsv and events.tsv.
        for i, t in enumerate(practice):
            t["trial_index"] = i
        for i, t in enumerate(main):
            t["trial_index"] = i
        self.practice, self.main = practice, main
        self.list_paths = {"practice": ppath, "main": mpath}
        # a copy of the code and of the two lists of this run, kept with its logs
        try:
            stored = mp_data.save_code_copy(self.paths["code"], self.base_dir, [ppath, mpath])
            self.log("Code of this run saved: %s (%d files)"
                     % (os.path.basename(self.paths["code"]), len(stored)))
        except Exception as exc:   # noqa: BLE001  (never a reason to stop a run)
            self.log("WARNING: the copy of the code could not be saved: %s" % exc)
        # which list this is, for the snapshot: its fingerprint and whether it
        # was approved with validate_lists.py
        fingerprint = mp_data.list_fingerprint(self.project_cfg, self.spec["list"], self.base_dir)
        status, record = mp_data.validation_status(self.project_cfg, self.spec["list"], self.base_dir,
                                                   fingerprint)
        self.list_info = {
            "list": str(self.spec["list"]), "file": os.path.basename(mpath),
            "fingerprint": fingerprint, "validation": status,
            "validated": (record or {}).get("validated"),
            "validated_by": (record or {}).get("validated_by"),
        }
        self.log("List %s: %s, fingerprint %s" % (self.spec["list"], mp_data.STATUS_TEXT[status],
                                                  fingerprint[:12]))
        self.log("Lists: practice %s (%d trials), main %s (%d trials), seed %s"
                 % (os.path.basename(ppath), len(practice), os.path.basename(mpath),
                    len(main), self.spec.get("seed")))

    def open_window(self):
        """Open the PsychoPy window, measure the refresh rate of the screen and
        create the stimuli. PsychoPy is imported here, not at the top of the
        file, so that ``main.py --validate`` works without it."""
        from psychopy import core, logging, visual
        from psychopy.hardware import keyboard
        self.clock = core.Clock()
        logging.setDefaultClock(self.clock)      # win.flip() then returns times of this clock
        logging.console.setLevel(logging.WARNING)
        if self.paths is not None:
            logging.LogFile(self.paths["psychopy_log"], level=logging.INFO, filemode="w")
        screen = self.spec.get("screen")
        if screen is None:
            screen = DISPLAY["screen"]
        full = self.run_cfg["fullscreen"]
        # units="height": sizes and positions are fractions of the screen
        # height, the same on any screen. checkTiming=False: we measure the
        # refresh rate ourselves just below.
        self.win = visual.Window(
            size=DISPLAY["window_size_px"] if full else DISPLAY["windowed_size_px"],
            fullscr=full, screen=int(screen), monitor=DISPLAY["monitor"],
            color=DISPLAY["background"], colorSpace="rgb", units="height",
            allowGUI=not full, winType="pyglet", useFBO=True, checkTiming=False,
            multiSample=False)
        self.win.mouseVisible = False
        try:        # keyboard focus: the keys are read while this window is the active one
            self.win.winHandle.activate()
        except Exception:   # noqa: BLE001
            pass
        self.kb = keyboard.Keyboard()
        # Refresh rate: measured, because every duration of the trial is a
        # whole number of frames of the screen that is really there.
        rate = self.win.getActualFrameRate(nIdentical=20, nMaxFrames=240,
                                           nWarmUpFrames=20, threshold=1)
        if rate is None:
            self.log("WARNING: refresh rate could not be measured, assuming %.1f Hz"
                     % TIMING["expected_refresh_hz"])
            rate = TIMING["expected_refresh_hz"]
        self.refresh_hz = float(rate)
        self.frame_dur = 1.0 / round(self.refresh_hz)    # 119.98 Hz measured -> frames of 1/120 s
        self.log("Screen %d, %s, measured refresh %.2f Hz (frame %.2f ms)"
                 % (int(screen), "fullscreen" if full else "windowed", self.refresh_hz,
                    1000 * self.frame_dur))
        self._make_stimuli()

    def _make_stimuli(self):
        """The things that are drawn: the text of the screens, the mask, the
        prime, the target and the photodiode patch."""
        from psychopy import visual
        W, H = self.win.size                 # window size in pixels
        # instructions, breaks and every other screen of text
        self.text_stim = visual.TextStim(
            self.win, text="", font=DISPLAY["instruction_font"],
            height=DISPLAY["instruction_height"], wrapWidth=DISPLAY["instruction_wrap"],
            color=DISPLAY["text_color"], alignText="center", units="height")
        # One text object per stimulus. The mask never changes; the prime and
        # the target get their word during the blank before the trial, so
        # nothing is laid out on the frame a stimulus appears, and no object
        # ever holds the text of another stimulus.
        def word(text=""):
            """A text object for the mask, the prime or the target."""
            return visual.TextStim(
                self.win, text=text, font=DISPLAY["stim_font"], height=DISPLAY["stim_height"],
                color=DISPLAY["text_color"], units="height")
        self.mask_stim = word(self.mask_text)
        self.prime_stim = word()
        self.target_stim = word()
        # Photodiode patch: a square in a corner of the screen, white on the
        # frames a trigger pulse is high and black otherwise (see flip()).
        # (px, py) = (1, 1) is the top-right corner; the square is moved in by
        # half its size so that it lies fully on the screen.
        size = DISPLAY["photodiode_size_px"] * (2 if self.run_cfg["show_patches"] else 1)
        px, py = DISPLAY["photodiode_pos_norm"]
        self.patch = visual.Rect(
            self.win, units="pix", width=size, height=size, lineColor=None,
            fillColor="black", pos=(px * (W / 2.0 - size / 2.0), py * (H / 2.0 - size / 2.0)))
        self.patch_on = DISPLAY["photodiode_patch"] or self.run_cfg["show_patches"]
        self.log("Display: %s text on background %s, words in %s, mask %s (%d characters)"
                 % (DISPLAY["text_color"], DISPLAY["background"], DISPLAY["stim_font"],
                    self.mask_text, len(self.mask_text)))

    def open_hardware(self):
        """The parts that need the window: trigger controller, response
        devices and the calibration screen of the eye tracker."""
        self.trig = TriggerController(
            self.win, self.dpx, enabled=self.run_cfg["triggers"] and self.run_cfg["use_datapixx"],
            method=self.run_cfg["trigger_method"], pulse_frames=TIMING["pulse_frames"],
            min_gap_frames=TIMING["min_frames_between_pulses"], clock=self.clock,
            pixel_size_px=DISPLAY["pixel_mode_size_px"], show_pixel=self.run_cfg["show_patches"],
            log=self.log)
        from psychopy import core
        # Where the answers come from: the button box or the keyboard, plus the
        # simulated participant when the run has one. They are read as one device.
        readers = []
        if self.run_cfg["response"] == "responsepixx":
            readers.append(ResponsePixxReader(self.dpx, BUTTONS, core.Clock()))
        else:
            readers.append(KeyboardReader(self.kb, self.project_cfg["keys"],
                                          continue_keys=EXPERIMENTER_KEYS["continue"]))
        if self.run_cfg["auto_respond"]:
            if self.run_cfg["trigger_test"]:
                self.auto = AutoResponder(core.Clock(), delay_s=tuple(TRIGGER_TEST["response_s"]),
                                          p_miss=TRIGGER_TEST["p_miss"], seed=self.spec.get("seed"))
            else:
                self.auto = AutoResponder(core.Clock(), seed=self.spec.get("seed"))
            readers.append(self.auto)
        self.device = CombinedReader(*readers)
        self.log("Triggers: %s (%s) prime -> %s, target -> %s, response -> %s. Responses: %s. "
                 "Word = %s, non-word = %s."
                 % ("ON" if self.trig.enabled else "OFF (logged only)", self.run_cfg["trigger_method"],
                    EVENT_LINES["prime"], EVENT_LINES["target"], EVENT_LINES["response"],
                    self.device.name, self.names["word"], self.names["nonword"]))
        if self.eye is not None:
            # the calibration will be drawn in our window; the first messages of
            # the EDF say which run this is
            self.eye.attach_window(self.win)
            self.eye.message("MASKED_PRIMING %s" % self.paths["base"])
            self.eye.message("MASKED_PRIMING project %s list %s"
                             % (clean(self.spec["project"]), clean(self.spec["list"])))
            self.eye_info.update({
                "dummy": self.eye.dummy, "tracker": self.eye.version_string,
                "host_file": self.eye.host_file, "settings": EYETRACKER,
            })

    def compute_frames(self):
        """Turn the durations of the trial (ms, from mp_config.TIMING and the
        project) into whole numbers of frames of the measured refresh rate.
        ``self.frames`` is what ``run_trial`` counts with."""
        prime_ms = self.spec.get("prime_ms") or self.project_cfg["prime_ms"]
        hz = self.refresh_hz
        self.frames = {
            "mask": ms_to_frames(TIMING["mask_ms"], hz, 1),
            "prime": ms_to_frames(prime_ms, hz, 1),
            "bmask": ms_to_frames(TIMING["backward_mask_ms"], hz, 0),
            "target_max": ms_to_frames(TIMING["target_max_ms"], hz, 1),
            "iti_min": ms_to_frames(TIMING["iti_min_ms"], hz, 1),
            "iti_max": ms_to_frames(TIMING["iti_max_ms"], hz, 1),
        }
        f = self.frames
        self.log("Frames at %.2f Hz: mask %d (%.1f ms), prime %d (%.1f ms, requested %.1f), "
                 "backward mask %d, target max %d (%.0f ms), ITI %d-%d"
                 % (hz, f["mask"], 1000 * f["mask"] * self.frame_dur, f["prime"],
                    1000 * f["prime"] * self.frame_dur, prime_ms, f["bmask"], f["target_max"],
                    1000 * f["target_max"] * self.frame_dur, f["iti_min"], f["iti_max"]))

    def check_refresh(self):
        """Full-screen runs: warn when the screen is not at the expected
        120 Hz (the PROPixx was left in another mode). The experimenter
        decides: SPACE goes on with the measured rate, ESC stops."""
        if not self.run_cfg["check_refresh"]:
            return
        exp = TIMING["expected_refresh_hz"]
        if abs(self.refresh_hz - exp) <= TIMING["refresh_tolerance_hz"]:
            return
        msg = ("WARNING: measured refresh rate %.2f Hz, expected %.0f Hz.\n\n"
               "Check the PROPixx / display settings.\n\n"
               "Press SPACE to continue anyway (frame counts were computed for %.2f Hz)\n"
               "or ESC to stop." % (self.refresh_hz, exp, self.refresh_hz))
        self.log(msg.replace("\n", " "))
        if self.run_cfg["trigger_test"]:     # nobody to press SPACE: say it, then go on
            self.show_text(msg.split("\n\nPress SPACE")[0], wait=5.0)
            return
        self.show_text(msg, wait="experimenter", auto=False)

    # ------------------------------------------------------------------
    # Frame loop primitives
    # ------------------------------------------------------------------
    def flip(self, draw=(), messages=()):
        """Show one frame and return the time it appeared. EVERY frame of the
        run goes through here, so this is where the triggers, the photodiode
        patch, the dropped-frame count and the ESC key are taken care of.

        ``draw``      the stimuli of this frame (nothing = a blank screen)
        ``messages``  written into the eye tracker's EDF right after the flip,
                      once the trigger of this flip has been sent
        """
        # 1. draw the frame
        for item in draw:
            item.draw()
        # 2. the trigger lines of this frame. They are written by PsychoPy at
        #    the flip itself (callOnFlip), as are the eye tracker messages:
        #    whatever is registered first is done first, so the trigger goes
        #    out before the messages.
        pulse_high = self.trig.prepare_flip(self.frame_n)
        # 3. the photodiode patch follows the triggers exactly: white on the
        #    frames a pulse is high (prime, target, response: one frame each),
        #    black on every other frame. Trials without pulses (practice) have
        #    no flash. (In pixel mode the trigger pixel is in the top-left
        #    corner and the patch in another one: neither covers the other.)
        if self.patch_on:
            self.patch.fillColor = "white" if pulse_high else "black"
            self.patch.draw()
        if messages and self.eye is not None and not self._eye_done:
            for text in messages:
                self.win.callOnFlip(self.eye.message, text)
        # 4. show it: flip() waits for the next refresh of the screen
        t = self.win.flip()
        if t is None:
            t = self.clock.getTime()
        # 5. a frame that comes more than half a frame late was dropped
        if self.last_flip is not None and (t - self.last_flip) > 1.5 * self.frame_dur:
            self.dropped += 1
        self.last_flip = t
        self.frame_n += 1
        # 6. ESC stops the run
        self.check_abort()
        return t

    def check_abort(self):
        """Raise ``Aborted`` when the experimenter pressed ESC. ``run()``
        catches it, saves what was recorded and closes everything."""
        if self.kb.getKeys(keyList=EXPERIMENTER_KEYS["abort"], waitRelease=False):
            if self.clock.getTime() < self._abort_blocked_until:
                return      # one ESC too many while leaving the eye tracker set-up
            raise Aborted()

    def poll_until_next_flip(self, t_flip):
        """Poll the response device until ~3 ms before the next flip. Returns
        what the device reported, as soon as it reports something, or an empty
        list when the frame went by without a press.

        The device is read every 0.5 ms, so the time of a press does not
        depend on the frame rate. The last 3 ms of the frame are left to draw
        the next one."""
        deadline = t_flip + self.frame_dur - 0.003
        while True:
            events = self.device.poll()
            if events:
                return events
            if self.clock.getTime() >= deadline:
                return []
            time.sleep(0.0005)

    def settle(self):
        """Keep flipping blank frames until every pulse is cleared (at most 10
        frames). Called before anything that pauses the frame loop, so that no
        trigger line stays high during the pause."""
        n = 0
        while not self.trig.idle() and n < 10:
            self.flip()
            n += 1

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------
    def _arm_screen(self, wait):
        """Forget the keys pressed so far and, on a "press any button" screen,
        start listening to the response device."""
        self.kb.clearEvents()
        if wait == "participant":
            self.device.start()
            if self.auto is not None:
                self.auto.set_correct(None)
                if self.run_cfg["trigger_test"]:
                    self.auto.fired = True      # the screen passes after screen_s, not on a simulated press

    def show_text(self, text, wait="experimenter", auto=None, min_s=0.3, eyetracker_key=False):
        """Show a screen. ``wait``: 'experimenter' (SPACE), 'participant' (any
        response button or SPACE), or a number of seconds. With
        ``eyetracker_key`` the experimenter can press C on this screen to open
        the eye tracker set-up (calibrate again); the screen comes back
        afterwards. ``auto``: the screen also passes by itself after
        ``self.auto_screen_s`` (None = when the answers are simulated).
        ``min_s``: the screen stays at least this long, so that a key still
        held from the previous screen does not skip it."""
        shown = text.format(**self.names) if "{" in text else text    # {word}, {nonword}, {go}
        self.text_stim.text = shown
        if auto is None:
            auto = self.run_cfg["auto_respond"]
        can_setup = eyetracker_key and self.eye is not None and not self._eye_done
        if can_setup and not self._eye_hint:
            self._eye_hint = True
            self.log("Eye tracker: on the waiting screens (instructions, breaks...) the "
                     "experimenter can press C to open the set-up and calibrate again.")
        self._arm_screen(wait)
        t0 = None                        # time of the first frame of the screen
        while True:
            t = self.flip([self.text_stim])
            if t0 is None:
                t0 = t
            # a screen shown for a fixed time: nothing else is looked at
            if isinstance(wait, (int, float)):
                if t - t0 >= wait:
                    break
                continue
            if t - t0 < min_s:
                continue
            # SPACE on the stimulus-PC keyboard always goes on
            if self.kb.getKeys(keyList=EXPERIMENTER_KEYS["continue"], waitRelease=False):
                break
            # C: eye tracker set-up, then this screen again from the start
            if can_setup and self.kb.getKeys(keyList=EXPERIMENTER_KEYS["eyetracker"],
                                             waitRelease=False):
                self.eyetracker_setup("C on a waiting screen")
                self.text_stim.text = shown      # back to this screen
                self._arm_screen(wait)
                t0 = None
                continue
            # "press any button": any button of either box
            if wait == "participant":
                if any(kind in ("word", "nonword", "continue") for kind, _, _ in self.device.poll()):
                    break
            # simulated run: the screen passes by itself
            if auto and t - t0 >= self.auto_screen_s:
                break
        self.settle()

    def countdown(self, text, seconds):
        """A screen that counts the seconds down (``%d`` in ``text``) and goes
        on by itself; SPACE ends it at once, ESC stops the run."""
        self.kb.clearEvents()
        t0, shown = None, None
        while True:
            left = seconds if t0 is None else seconds - (self.last_flip - t0)
            if left <= 0:
                break
            whole = int(left) + (0 if left == int(left) else 1)     # seconds left, rounded up
            if whole != shown:           # new text only once per second
                shown = whole
                self.text_stim.text = text % whole
            t = self.flip([self.text_stim])
            if t0 is None:
                t0 = t
            if t - t0 >= 0.3 and self.kb.getKeys(keyList=EXPERIMENTER_KEYS["continue"],
                                                 waitRelease=False):
                break
        self.settle()

    # ------------------------------------------------------------------
    # Eye tracker (every method does nothing when the run has no eye tracking)
    # ------------------------------------------------------------------
    def eyetracker_setup(self, reason):
        """Hand the screen to the EyeLink set-up: camera image, calibration,
        validation. Comes back when the experimenter leaves it (O or ESC)."""
        if self.eye is None or self._eye_done:
            return
        self.settle()                    # no trigger line stays high while we wait
        self.eye.stop_recording()
        if not self.eye.dummy:
            # The EyeLink screen draws nothing until a key is pressed, so leave
            # the list of keys on screen: without it nobody knows that ENTER
            # shows the camera image.
            self.text_stim.text = TEXT["eyetracker_keys"]
            self.flip([self.text_stim])
        self.log("Eye tracker set-up (%s). Keys on this keyboard: ENTER camera image, "
                 "C calibrate, V validate, O (or ESC) when done." % reason)
        self.kb.clearEvents()            # the set-up screen reads the same keyboard buffer
        record = self.eye.calibrate(reason)
        # let go of the key that closed the set-up, so that it is not read as
        # "stop the experiment" on the next frame
        deadline = self.clock.getTime() + 1.5
        while self.clock.getTime() < deadline:
            held = [k for k in self.kb.getKeys(waitRelease=False, clear=False)
                    if getattr(k, "duration", None) is None]
            if not held:
                break
            time.sleep(0.01)
        self.kb.clearEvents()
        self._abort_blocked_until = self.clock.getTime() + EYETRACKER["esc_grace_s"]
        self.last_flip = None            # the pause is not a dropped frame
        self.log("Eye tracker set-up closed: %s" % record["result"])

    def eye_start(self, label):
        """Start recording a stretch of trials (the Host PC shows ``label``)."""
        if self.eye is None or self._eye_done:
            return
        self._eye_label = label
        self._eye_warned = False
        self.settle()
        if not self.eye.start_recording(label):
            self._eye_warned = True
            self.log("WARNING: the eye tracker is NOT recording (%s). The experiment goes on "
                     "without eye data until it records again." % label)
        self.eye.message("BLOCK_START %s" % clean(label))
        self.last_flip = None

    def eye_stop(self):
        """Stop recording (before a break or at the end of a block)."""
        if self.eye is None or self._eye_done:
            return
        self.settle()
        self.eye.message("BLOCK_END")
        self.eye.stop_recording()
        self.last_flip = None

    def eye_message(self, text):
        """Write a message into the EDF now (does nothing without eye tracker)."""
        if self.eye is not None and not self._eye_done:
            self.eye.message(text)

    def eye_trial_start(self, trial):
        """Check that the tracker still records and mark the trial in the EDF.
        Returns 1 / 0, or None when the run has no eye tracking."""
        if self.eye is None or self._eye_done:
            return None
        ok = self.eye.is_recording()
        if not ok and not self._eye_warned:
            self._eye_warned = True      # one warning and one new start per stretch of trials
            self.log("WARNING: the eye tracker stopped recording (%s trial %d). Starting it "
                     "again; the experiment goes on either way."
                     % (trial["phase"], trial["trial_index"] + 1))
            self.settle()
            ok = self.eye.start_recording(self._eye_label)
            self.last_flip = None
            self.log("Eye tracker: %s." % ("recording again" if ok else "still NOT recording"))
            self._eye_warned = not ok
        self.eye.message("TRIALID %d" % self._trial_number)
        return int(bool(ok))

    def eye_trial_end(self, row):
        """Trial variables and TRIAL_RESULT, in the blank after the target."""
        if self.eye is None or self._eye_done:
            return
        self.settle()                    # the response pulse is over before we pause
        rt = row["response_time"]
        variables = [
            ("phase", row["phase"]), ("trial_index", row["trial_index"]), ("list", row["list"]),
            ("condition", row["condition"]), ("prime", row["prime"]), ("target", row["target"]),
            ("correct_response", row["correct_response"]), ("response", row["response"] or "none"),
            ("correct", "n/a" if row["correct"] is None else row["correct"]),
            ("rt_ms", "n/a" if rt is None else "%.1f" % (1000.0 * rt)),
        ]
        self.eye.send_batch(["!V TRIAL_VAR %s %s" % (name, clean(value))
                             for name, value in variables] + ["TRIAL_RESULT 0"])
        self.last_flip = None

    def finish_eyetracker(self):
        """Close the EDF on the Host PC and copy it into the folder of the
        run. Called as soon as the task is over and again on every way out,
        so the recording is fetched whether the run was completed, stopped
        with ESC or failed. Does nothing the second time."""
        if self.eye is None or self._eye_done:
            return
        self._eye_done = True
        if self.eye.tracker is None:         # the Host PC was never reached
            return
        if self.paths:
            self.log("Eye tracker: closing the recording and copying the EDF from the Host PC...")
        try:
            result = self.eye.finish(self.paths["edf"] if self.paths else None)
        except Exception:   # noqa: BLE001
            result = {"host_file": self.eye.host_file, "local_file": None, "bytes": None,
                      "transferred": False, "note": traceback.format_exc()}
        self.last_flip = None
        local = result["local_file"]
        self.eye_info.update({
            "dummy": self.eye.dummy, "tracker": self.eye.version_string,
            "host_file": result["host_file"], "eye": self.eye.eye_name,
            "edf": os.path.relpath(local, self.base_dir) if local else None,
            "edf_bytes": result["bytes"], "edf_copied": result["transferred"],
            "note": result["note"], "setups": self.eye.calibrations,
            "messages_not_sent": self.eye.failed_messages,
        })
        if result["transferred"]:
            self.log("Eye tracker: EDF saved, %s (%.1f MB)%s"
                     % (local, result["bytes"] / 1e6,
                        "; " + result["note"] if result["note"] else "."))
        elif not self.paths:
            self.log("Eye tracker: link closed (the run did not start).")
        elif self.eye.dummy:
            self.log("Eye tracker: %s." % result["note"])
        else:
            self.log("WARNING: the EDF was NOT copied to this computer (%s). It is still on "
                     "the EyeLink Host PC as %s: copy it from there."
                     % (result["note"], result["host_file"]))

    # ------------------------------------------------------------------
    # Trials
    # ------------------------------------------------------------------
    def run_trial(self, trial, triggers=True):
        """One trial, frame by frame. Returns its row of ``beh.tsv``.

        The trial is five stretches of frames, one after the other::

            1. blank             a random number of frames (the ITI)
            2. forward mask      ##########
            3. prime             its pulse goes out with its first frame
            4. backward mask     only when TIMING['backward_mask_ms'] is not 0
            5. target            its pulse goes out with its first frame; it
                                 stays until the answer, 2.5 s at most
            6. one blank frame   removes the target and carries the response pulse

        ``triggers=False`` (practice) sends no pulse; the rest is the same.
        """
        frames = self.frames                 # how many frames each stretch lasts
        index = trial["trial_index"]
        iti_frames = self.rng.randint(frames["iti_min"], frames["iti_max"])

        # ---- the row of beh.tsv for this trial; filled in as the trial goes ----
        row = {
            "trial_index": index, "phase": trial["phase"], "list": trial["list"],
            "prime": trial["prime"], "target": trial["target"], "condition": trial["condition"],
            "correct_response": trial["correct"], "response": None, "response_button": None,
            "response_time": None, "correct": None,
            "triggers_sent": bool(triggers),
            "mask_onset": None, "prime_onset": None, "target_onset": None, "target_offset": None,
            "mask_frames": frames["mask"], "prime_frames": frames["prime"], "target_frames": None,
            "iti_s": iti_frames * self.frame_dur, "prime_trigger_time": None,
            "target_trigger_time": None, "response_trigger_time": None,
            "response_trigger_delay_frames": None, "frames_dropped": None,
            "eye_recording": None,
        }
        for key, value in trial.get("extra", {}).items():
            row.setdefault(key, value)       # extra csv columns never overwrite the fixed ones
        dropped_before = self.dropped
        # what every pulse of this trial carries with it into events.tsv
        pulse_info = {"phase": trial["phase"], "condition": trial["condition"],
                      "prime": trial["prime"], "target": trial["target"],
                      "list_columns": dict(trial.get("extra", {}))}
        # the words are given to their text objects now, during the blank, so
        # that nothing has to be laid out on the frame a word appears
        self.prime_stim.text = trial["prime"]
        self.target_stim.text = trial["target"]
        self._trial_number += 1
        row["eye_recording"] = self.eye_trial_start(trial)

        # ---- 1. blank between trials ---------------------------------------
        for _ in range(iti_frames):
            self.flip()

        first_pulse = len(self.trig.sent)    # the pulses of this trial are self.trig.sent[first_pulse:]

        def pulse_time(label):
            """Time of the pulse that just went out for this trial (None when
            the trial sends no pulse)."""
            sent = self.trig.sent[first_pulse:]
            return sent[-1]["flip_time"] if sent and sent[-1]["label"] == label else None

        # ---- 2. forward mask ------------------------------------------------
        for i in range(frames["mask"]):
            first = i == 0
            t = self.flip([self.mask_stim], messages=("MASK_ONSET",) if first else ())
            if first:
                row["mask_onset"] = t

        # ---- 3. prime: the pulse is asked for before the flip of its first
        #         frame and goes out with that flip -----------------------------
        for i in range(frames["prime"]):
            first = i == 0
            if first and triggers and EVENT_LINES.get("prime") is not None:
                self.trig.request([EVENT_LINES["prime"]], "prime", index, extra=pulse_info)
            t = self.flip([self.prime_stim], messages=("PRIME_ONSET",) if first else ())
            if first:
                row["prime_onset"] = t
                row["prime_trigger_time"] = pulse_time("prime")

        # ---- 4. backward mask (0 frames by default: prime -> target directly) --
        for i in range(frames["bmask"]):
            self.flip([self.mask_stim], messages=("BACKWARD_MASK_ONSET",) if i == 0 else ())

        # ---- 5. target: until the answer, target_max frames at most ------------
        response = None                      # (kind, button, reaction time) once answered
        target_frames = 0                    # how many frames the target was shown
        for i in range(frames["target_max"]):
            first = i == 0
            if first:
                if triggers and EVENT_LINES.get("target") is not None:
                    self.trig.request([EVENT_LINES["target"]], "target", index, extra=pulse_info)
                if self.auto is not None:
                    self.auto.set_correct(trial["correct"])
                # the response device is started by PsychoPy at the flip that
                # shows the target: reaction times count from the target onset
                self.win.callOnFlip(self.device.start)
            t = self.flip([self.target_stim], messages=("TARGET_ONSET",) if first else ())
            target_frames += 1
            if first:
                row["target_onset"] = t
                row["target_trigger_time"] = pulse_time("target")
            # listen to the device until just before the next frame; only a
            # word / non-word button is an answer (any other button is ignored)
            for kind, name, rt in self.poll_until_next_flip(t):
                if kind in ("word", "nonword"):
                    response = (kind, name, rt)
                    self.eye_message("RESPONSE_%s" % kind.upper())
                    if triggers and EVENT_LINES.get("response") is not None:
                        self.trig.request([EVENT_LINES["response"]], "response_" + kind, index,
                                          extra=dict(pulse_info, response=kind, response_time=rt))
                    break
            if response is not None:
                break                        # answered: the target goes away with the next flip

        # ---- 6. the next flip (blank) removes the target and carries the
        #         response pulse ------------------------------------------------
        t_off = self.flip(messages=("TARGET_OFFSET",))
        row["target_offset"] = t_off
        row["target_frames"] = target_frames

        # ---- the result of the trial ----------------------------------------------
        if response is not None:
            kind, name, rt = response
            row["response"], row["response_button"], row["response_time"] = kind, name, rt
            row["correct"] = int(kind == trial["correct"]) if trial["correct"] else None
            for rec in self.trig.sent[first_pulse:]:
                if rec["label"].startswith("response_"):
                    row["response_trigger_time"] = rec["flip_time"]
                    row["response_trigger_delay_frames"] = rec["delay_frames"]
        row["frames_dropped"] = self.dropped - dropped_before
        self.beh_rows.append(row)
        self.eye_trial_end(row)
        # one line per trial on the console
        self.log("%s %3d/%d  %-12s %-12s %-16s resp=%-8s rt=%s %s"
                 % (trial["phase"][:4], index + 1,
                    len(self.practice if trial["phase"] == "practice" else self.main),
                    trial["prime"], trial["target"], trial["condition"],
                    row["response"], ("%.3f" % response[2]) if response else "n/a",
                    "ok" if row["correct"] == 1 else ("WRONG" if row["correct"] == 0 else "")))
        return row

    def run_block(self, trials, triggers, break_every=None):
        """A block of trials with its breaks. The eye tracker records each
        stretch of trials and is stopped while a break screen is shown."""
        n = len(trials)
        if not n:
            return
        step = int(break_every) if break_every else n    # trials between two breaks
        name = "%s %s" % (self.spec["project"].upper(), trials[0]["phase"])

        def label(first):
            """Name of a stretch of trials on the Host PC: "PLP main 21-40 of 80"."""
            return "%s %d-%d of %d" % (name, first + 1, min(first + step, n), n)

        self.eye_start(label(0))
        for i, trial in enumerate(trials):
            self.run_trial(trial, triggers=triggers)
            done = i + 1
            # a break after every ``break_every`` trials, but not after the last one
            if break_every and done % int(break_every) == 0 and done < n:
                self.settle()
                self.eye_stop()
                self.show_text(TEXT["break"].replace("{remaining}", str(n - done)),
                               wait="participant", eyetracker_key=True)
                self.eye_start(label(done))
        self.settle()
        self.eye_stop()

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------
    def run(self):
        """The whole run, from reaching the hardware to closing the window.
        Returns the final status ('completed', 'aborted'...).

        Whatever happens (the task is finished, ESC, an error), the ``finally``
        part at the end puts the trigger lines low, fetches the eye tracker
        recording, saves the data and closes the hardware and the window."""
        started = time.time()
        try:
            # ---- set-up -----------------------------------------------------
            self.connect_hardware()      # HardwareError: nothing written, nothing shown yet
            self.prepare_output()
            self.load_lists()
            self.open_window()
            self.open_hardware()
            self.compute_frames()
            self.status = "running"
            self.flip()
            self.check_refresh()

            # ---- before the task: wait for the MEG, set up the eye tracker --------
            trigger_test = self.run_cfg["trigger_test"]
            if trigger_test:
                # nobody in the MSR and nothing to press: a countdown in place of
                # the hold screen, then the run as it is, every waiting screen
                # passing by itself
                self.log("Trigger test: the whole run (%d practice trials, %d trials), starts in %s s. "
                         "The MEG recording must be running."
                         % (len(self.practice), len(self.main), TRIGGER_TEST["start_delay_s"]))
                self.countdown(TEXT["trigger_test_start"], float(TRIGGER_TEST["start_delay_s"]))
            else:
                self.show_text(TEXT["hold"], wait="experimenter", auto=False)
            if self.eye is not None:
                self.show_text(TEXT["eyetracker_setup"], wait="experimenter", auto=False)
                self.eyetracker_setup("before the task")

            # ---- instructions and practice (no pulses) ----------------------------
            self.show_text(TEXT["instructions"], wait="experimenter", eyetracker_key=True)
            self.show_text(TEXT["start_practice"], wait="participant", eyetracker_key=True)
            self.run_block(self.practice, triggers=False)

            # ---- the experiment: the main trials, with pulses and breaks -----------
            self.show_text(TEXT["after_practice"], wait="experimenter", eyetracker_key=True)
            self.show_text(TEXT["start_experiment"], wait="participant", eyetracker_key=True)
            break_every = self.spec.get("break_every")
            if break_every is None:
                break_every = self.project_cfg["break_every"]
            self.run_block(self.main, triggers=True, break_every=break_every)
            self.settle()
            self.status = "completed"

            # ---- the end ----------------------------------------------------------------
            # The task is over: bring the data to safety before waiting for the
            # experimenter. The end screen stays up while the EDF is copied.
            end = TEXT["trigger_test_end"] if trigger_test else TEXT["end"]
            self.text_stim.text = end.format(**self.names) if "{" in end else end
            self.flip([self.text_stim])
            self.finish_eyetracker()
            self.save(time.time() - started, final=False)
            if trigger_test:
                self.show_text(end, wait=4.0)
                self.trigger_test_report()
            else:
                self.show_text(end, wait="experimenter")
        except Aborted:
            # ESC: not an error. What was recorded is saved below, in ``finally``.
            self.status = "aborted"
            self.log("ABORTED by the experimenter (ESC).")
            try:
                self.settle()
                self.show_text(TEXT["aborted"], wait=1.0)
            except Exception:   # noqa: BLE001
                pass
        except HardwareError:
            # the eye tracker or the DataPixx is off: main.py tells the experimenter
            self.status = "hardware not available"
            raise
        except Exception:   # noqa: BLE001
            # anything unexpected: write it into the console log, then pass it on
            self.status = "error"
            self.log("ERROR:\n" + traceback.format_exc())
            raise
        finally:
            try:
                try:                     # no trigger line stays high while the EDF is copied
                    if self.dpx is not None:
                        self.dpx.set_dout(0)
                except Exception:   # noqa: BLE001
                    pass
                self.finish_eyetracker()
                self.save(time.time() - started)
            finally:
                self.close()
        return self.status

    def trigger_test_report(self):
        """What was sent, and what to do with the recording."""
        counts = self.summary()["pulses_sent_per_channel"]
        lines = ", ".join("%s on %s (%s)" % (counts.get(str(line), 0), line, event)
                          for event, line in EVENT_LINES.items() if line is not None)
        base = self.paths["base"]
        self.log("\nTRIGGER TEST DONE. Pulses sent: %s.\n"
                 "Stop the MEG recording. For the trigger count of the KIT general pipeline, save "
                 "the recording next to the events files of this run, under the same name:\n"
                 "    %s\n"
                 "    %s_meg.con      <- the recording\n"
                 "    %s_events.tsv   (written)\n"
                 "    %s_events.json  (written)\n"
                 "then run 1-kit_count_sanity_check_single_channel.py on that dataset (README, "
                 "\"Trigger test\")."
                 % (lines, os.path.abspath(self.paths["meg_dir"]), base, base, base))

    # ------------------------------------------------------------------
    # Save / close
    # ------------------------------------------------------------------
    def summary(self):
        """A few numbers about the run so far (for the snapshot and the last
        line of the console): trials, accuracy, pulses per line, dropped frames."""
        main = [r for r in self.beh_rows if r["phase"] == "main"]
        answered = [r for r in main if r["response"] is not None]
        per_channel = {}
        for rec in (self.trig.sent if self.trig else []):
            for ln in rec["lines"]:
                per_channel[str(ln)] = per_channel.get(str(ln), 0) + 1
        return {
            "status": self.status,
            "n_practice": len([r for r in self.beh_rows if r["phase"] == "practice"]),
            "n_main": len(main),
            "n_answered": len(answered),
            "accuracy": (sum(r["correct"] or 0 for r in answered) / len(answered)) if answered else None,
            "mean_rt_s": (sum(r["response_time"] for r in answered) / len(answered)) if answered else None,
            "frames_dropped_total": self.dropped,
            "pulses_sent_per_channel": per_channel,
            "pulses_total": sum(per_channel.values()),
            "pulses_delayed": sum(1 for rec in (self.trig.sent if self.trig else []) if rec["delay_frames"]),
            "eye_trials_recorded": sum(1 for r in self.beh_rows if r["eye_recording"] == 1),
            "eye_trials_not_recorded": sum(1 for r in self.beh_rows if r["eye_recording"] == 0),
        }

    def save(self, elapsed_s, final=True):
        """Write every output file of the run. Called once when the task is
        complete (``final=False``) and again on the way out."""
        if self.paths is None:           # the run stopped before it had a folder
            return
        # ---- beh.tsv: one row per trial -------------------------------------
        beh_columns = mp_data.BEH_COLUMNS + extra_columns(self.beh_rows, mp_data.BEH_COLUMNS)
        mp_data.write_tsv(self.paths["beh"], self.beh_rows, beh_columns)
        timing_info = {
            "refresh_hz_measured": self.refresh_hz, "frame_s": self.frame_dur,
            "frames": self.frames, "prime_ms_requested": self.spec.get("prime_ms") or self.project_cfg["prime_ms"],
            "mask": self.mask_text,
        }
        mp_data.write_json(self.paths["beh_json"], mp_data.beh_json(
            self.spec["project"], self.run_cfg["name"], timing_info))
        # ---- events.tsv: one row per trigger pulse (read by the KIT pipeline) ----
        events = mp_data.events_rows(self.trig.sent if self.trig else [], self.frame_dur,
                                     TIMING["pulse_frames"], trials=self.beh_rows,
                                     bmask_frames=self.frames.get("bmask", 0))
        event_columns = mp_data.EVENTS_COLUMNS + extra_columns(events, mp_data.EVENTS_COLUMNS)
        mp_data.write_tsv(self.paths["events"], events, event_columns)
        mp_data.write_json(self.paths["events_json"], mp_data.events_json(timing={
            "frame_ms": 1000.0 * self.frame_dur,
            "prime_to_target_frames": self.frames["prime"] + self.frames["bmask"],
            "target_max_frames": self.frames["target_max"],
            "pulse_frames": TIMING["pulse_frames"],
        }))
        # ---- snapshot: every setting of the run and a summary ----------------------
        summary = self.summary()
        summary["elapsed_s"] = elapsed_s
        mp_data.write_json(self.paths["snapshot"], mp_data.snapshot(
            self.spec, self.project_cfg, self.run_cfg, dict(TIMING, **timing_info), DISPLAY,
            {"summary": summary, "lists": self.list_paths,
             "list_info": self.list_info, "eyetracker": self.eye_info,
             "buttons": {k: v for k, v in BUTTONS.items()},
             "event_lines": EVENT_LINES, "trigger_lines_mne": TRIGGER_LINE_MNE,
             "break_every": self.spec.get("break_every") if self.spec.get("break_every") is not None
             else self.project_cfg["break_every"]}))
        if final:
            self.log("Saved %s (%d trials, %d pulses). Summary: %s"
                     % (self.paths["beh"], len(self.beh_rows), summary["pulses_total"], summary))
        else:
            self.log("Run complete: data saved (%d trials)." % len(self.beh_rows))

    def close(self):
        """Release the DataPixx, close the window and the console log. Each
        step is tried even when the one before failed."""
        try:
            if self.dpx is not None:
                try:
                    self.dpx.close()
                except Exception as exc:   # noqa: BLE001
                    self.log("WARNING: closing the DataPixx failed: %s" % exc)
        finally:
            try:
                if self.win is not None:
                    self.win.close()
            finally:
                if self._console_fh is not None:
                    sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
                    self._console_fh.close()
                    self._console_fh = None


# ---------------------------------------------------------------------------
# Utilities offered by the launcher
# ---------------------------------------------------------------------------
def test_buttons(seconds=30, log=print):
    """Print every ResponsePixx press (box, colour) for ``seconds`` seconds."""
    from psychopy import core
    from mp_config import DIN_BITS
    dpx = DataPixx(True, log=log)
    dpx.open()
    reader = ResponsePixxReader(dpx, BUTTONS, core.Clock())
    reader.start()
    log("Press buttons on the ResponsePixx boxes (%d s). Word = %s, non-word = %s."
        % (seconds, BUTTONS["word"], BUTTONS["nonword"]))
    log("DIN bit mapping: %s" % {"%s %s" % k: v for k, v in DIN_BITS.items()})
    t0 = time.time()
    try:
        while time.time() - t0 < seconds:
            for kind, name, t in reader.poll():
                log("  %6.3f s  %-22s -> %s  (raw DIN 0x%06X)" % (t, name, kind, reader.prev))
            time.sleep(0.002)
    finally:
        dpx.close()


def test_triggers(lines=None, pulses=3, gap_s=1.0, method="dout", screen=None, log=print):
    """Pulse each KIT line in turn (watch MEG160 channels 224-231)."""
    from psychopy import core, visual
    from psychopy.hardware import keyboard
    lines = lines or sorted(TRIGGER_LINE_MNE)        # default: all eight lines, 224..231
    clock = core.Clock()
    screen = DISPLAY["screen"] if screen is None else int(screen)
    win = visual.Window(size=DISPLAY["windowed_size_px"] if method != "pixel" else DISPLAY["window_size_px"],
                        fullscr=(method == "pixel"), screen=screen, color=DISPLAY["background"],
                        colorSpace="rgb", units="height", checkTiming=False)
    kb = keyboard.Keyboard()
    txt = visual.TextStim(win, text="", height=0.05)
    dpx = DataPixx(True, pixel_mode=(method == "pixel"), log=log)
    dpx.open()
    trig = TriggerController(win, dpx, True, method=method, pulse_frames=TIMING["pulse_frames"],
                             min_gap_frames=TIMING["min_frames_between_pulses"], clock=clock, log=log)
    frame = 0
    try:
        for ln in lines:
            for p in range(pulses):
                txt.text = "Trigger test: line %d (%s), pulse %d/%d\nESC to stop" % (
                    ln, TRIGGER_LINE_MNE[ln], p + 1, pulses)
                trig.request([ln], "test_%d" % ln)
                # keep flipping for gap_s: the pulse goes out with the first of
                # these flips and the line is low again one frame later
                t_end = clock.getTime() + gap_s
                while clock.getTime() < t_end:
                    txt.draw()
                    trig.prepare_flip(frame)
                    win.flip()
                    frame += 1
                    if kb.getKeys(["escape"]):
                        raise Aborted()
                log("  line %d (%s): pulse %d sent on frame %d" % (ln, TRIGGER_LINE_MNE[ln], p + 1,
                                                                   trig.sent[-1]["frame"]))
        log("Sent %d pulses: %s" % (len(trig.sent), {ln: pulses for ln in lines}))
    except Aborted:
        log("Trigger test stopped.")
    finally:
        for _ in range(3):               # a few more frames, so that no line stays high
            trig.prepare_flip(frame)
            win.flip()
            frame += 1
        dpx.close()
        win.close()


def screen_info(log=print):
    """Print the screens seen by pyglet and the measured refresh of DISPLAY['screen']."""
    import pyglet
    from psychopy import visual
    display = pyglet.canvas.get_display()
    for i, s in enumerate(display.get_screens()):
        log("  screen %d: %dx%d at (%d, %d)" % (i, s.width, s.height, s.x, s.y))
    win = visual.Window(size=DISPLAY["window_size_px"], fullscr=True, screen=DISPLAY["screen"],
                        color=DISPLAY["background"], colorSpace="rgb", checkTiming=False)
    rate = win.getActualFrameRate(nIdentical=20, nMaxFrames=240, nWarmUpFrames=20, threshold=1)
    log("  DISPLAY['screen'] = %d, window %s, measured refresh: %s Hz"
        % (DISPLAY["screen"], tuple(win.size), rate))
    win.close()
