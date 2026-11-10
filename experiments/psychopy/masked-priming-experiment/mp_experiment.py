"""Masked priming lexical decision: the experiment itself.

The run is one continuous frame loop. Every stimulus change happens on a
flip, trigger pulses are placed on exact frames by
:class:`mp_hardware.TriggerController`, and between two flips the response
device is polled every 0.5 ms so reaction times do not depend on the frame
rate.

Trial timeline (times rounded to whole frames of the measured refresh rate)::

    ITI (blank, jittered) | mask ###### | prime | [backward mask] | TARGET ... until response, max 2.5 s
                                         ^ prime pulse (224)      ^ target pulse (225), photodiode patch white
                                                                              ^ response pulse (226) on the
                                                                                first flip after the press

Phases: hold screen (experimenter SPACE) -> instructions (experimenter SPACE)
-> "press any button" (participant) -> practice -> "any questions?"
(experimenter SPACE) -> "press any button" (participant) -> main trials with
breaks -> end screen (experimenter SPACE). ESC on the stimulus-PC keyboard
stops the run at any time; everything recorded so far is saved.
"""

import os
import random
import sys
import time
import traceback

import mp_data
from mp_config import (
    BUTTONS, BUTTON_NAMES, DISPLAY, EVENT_LINES, EXPERIMENTER_KEYS, MODES, TEXT, TIMING,
    TRIGGER_LINE_MNE, PROJECTS,
)
from mp_hardware import (
    AutoResponder, CombinedReader, DataPixx, KeyboardReader, ResponsePixxReader,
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
    return max(int(minimum), int(round(float(ms) / 1000.0 * float(refresh_hz))))


def response_names(mode_cfg, project_cfg):
    """Return the {word}/{nonword}/{go} words for the participant screens."""
    if mode_cfg["response"] == "responsepixx":
        word = BUTTON_NAMES.get(tuple(BUTTONS["word"][0]), str(BUTTONS["word"][0]))
        nonword = BUTTON_NAMES.get(tuple(BUTTONS["nonword"][0]), str(BUTTONS["nonword"][0]))
        go = "any button"
    else:
        word = "the %s key" % str(project_cfg["keys"]["word"]).upper()
        nonword = "the %s key" % str(project_cfg["keys"]["nonword"]).upper()
        go = "the space bar"
    return {"word": word, "nonword": nonword, "go": go}


class Experiment:
    """One run. ``spec`` keys: project, mode, list, participant, session, run
    (None = next), seed (None = random), screen (None = DISPLAY), n_trials
    (None = mode default), prime_ms (None = project default), break_every
    (None = project default, 0 = no breaks), base_dir."""

    def __init__(self, spec, log=print):
        self.spec = dict(spec)
        self.project_cfg = PROJECTS[spec["project"]]
        self.mode_cfg = MODES[spec["mode"]]
        self.base_dir = spec.get("base_dir") or os.path.dirname(os.path.abspath(__file__))
        self.log = log
        self.win = None
        self.dpx = None
        self.trig = None
        self.kb = None
        self.device = None
        self.auto = None
        self.clock = None
        self.frame_n = 0
        self.frame_dur = 1.0 / TIMING["expected_refresh_hz"]
        self.refresh_hz = None
        self.last_flip = None
        self.dropped = 0
        self.beh_rows = []
        self.status = "not started"
        self.paths = None
        self.frames = {}
        self.list_info = {}
        self.names = response_names(self.mode_cfg, self.project_cfg)
        self.rng = random.Random(spec.get("seed"))

    # ------------------------------------------------------------------
    # Set-up
    # ------------------------------------------------------------------
    def prepare_output(self):
        root = os.path.join(self.base_dir, self.mode_cfg["output_root"], self.spec["project"])
        subject = mp_data.bids_label(self.spec["participant"], "participant")
        session = mp_data.bids_label(self.spec.get("session") or "01", "session")
        run = self.spec.get("run") or mp_data.next_run(root, subject, session)
        paths = mp_data.make_paths(root, subject, session, run, create=True)
        if os.path.exists(paths["beh"]) or os.path.exists(paths["console_log"]):
            raise RuntimeError("Output %s exists already; choose another run number."
                               % paths["beh"])
        self.paths = paths           # only now: save() must never touch an existing run
        self.spec["run"] = run
        self._console_fh = open(self.paths["console_log"], "w", encoding="utf-8")
        sys.stdout = Tee(sys.__stdout__, self._console_fh)
        sys.stderr = Tee(sys.__stderr__, self._console_fh)
        self.log("Output base: %s" % self.paths["base"])

    def load_lists(self):
        practice, ppath = mp_data.load_trials(self.project_cfg, None, self.base_dir, practice=True)
        main, mpath = mp_data.load_trials(self.project_cfg, self.spec["list"], self.base_dir)
        self.rng.shuffle(practice)
        self.rng.shuffle(main)
        n_main = self.spec.get("n_trials") or self.mode_cfg["n_trials"]
        n_prac = self.mode_cfg["n_practice"]
        if n_main:
            main = main[:int(n_main)]
        if n_prac:
            practice = practice[:int(n_prac)]
        for i, t in enumerate(practice):
            t["trial_index"] = i
        for i, t in enumerate(main):
            t["trial_index"] = i
        self.practice, self.main = practice, main
        self.list_paths = {"practice": ppath, "main": mpath}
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
        from psychopy import core, logging, visual
        from psychopy.hardware import keyboard
        self.clock = core.Clock()
        logging.setDefaultClock(self.clock)
        logging.console.setLevel(logging.WARNING)
        if self.paths is not None:
            logging.LogFile(self.paths["psychopy_log"], level=logging.INFO, filemode="w")
        screen = self.spec.get("screen")
        if screen is None:
            screen = DISPLAY["screen"]
        full = self.mode_cfg["fullscreen"]
        self.win = visual.Window(
            size=DISPLAY["window_size_px"] if full else DISPLAY["windowed_size_px"],
            fullscr=full, screen=int(screen), monitor=DISPLAY["monitor"],
            color=DISPLAY["background"], colorSpace="rgb", units="height",
            allowGUI=not full, winType="pyglet", useFBO=True, checkTiming=False,
            multiSample=False)
        self.win.mouseVisible = False
        self.kb = keyboard.Keyboard()
        # refresh rate
        rate = self.win.getActualFrameRate(nIdentical=20, nMaxFrames=240,
                                           nWarmUpFrames=20, threshold=1)
        if rate is None:
            self.log("WARNING: refresh rate could not be measured, assuming %.1f Hz"
                     % TIMING["expected_refresh_hz"])
            rate = TIMING["expected_refresh_hz"]
        self.refresh_hz = float(rate)
        self.frame_dur = 1.0 / round(self.refresh_hz)
        self.log("Screen %d, %s, measured refresh %.2f Hz (frame %.2f ms)"
                 % (int(screen), "fullscreen" if full else "windowed", self.refresh_hz,
                    1000 * self.frame_dur))
        self._make_stimuli()

    def _make_stimuli(self):
        from psychopy import visual
        W, H = self.win.size
        self.text_stim = visual.TextStim(
            self.win, text="", font=DISPLAY["instruction_font"],
            height=DISPLAY["instruction_height"], wrapWidth=DISPLAY["instruction_wrap"],
            color=DISPLAY["text_color"], alignText="center")
        self.stim = visual.TextStim(
            self.win, text="", font=DISPLAY["stim_font"], height=DISPLAY["stim_height"],
            color=DISPLAY["text_color"])
        size = DISPLAY["photodiode_size_px"] * (2 if self.mode_cfg["show_patches"] else 1)
        px, py = DISPLAY["photodiode_pos_norm"]
        self.patch = visual.Rect(
            self.win, units="pix", width=size, height=size, lineColor=None,
            fillColor="black", pos=(px * (W / 2.0 - size / 2.0), py * (H / 2.0 - size / 2.0)))
        self.patch_on = DISPLAY["photodiode_patch"] or self.mode_cfg["show_patches"]

    def open_hardware(self):
        self.dpx = DataPixx(self.mode_cfg["use_datapixx"],
                            pixel_mode=self.mode_cfg["trigger_method"] == "pixel",
                            log=self.log)
        self.dpx.open()
        self.trig = TriggerController(
            self.win, self.dpx, enabled=self.mode_cfg["triggers"] and self.mode_cfg["use_datapixx"],
            method=self.mode_cfg["trigger_method"], pulse_frames=TIMING["pulse_frames"],
            min_gap_frames=TIMING["min_frames_between_pulses"], clock=self.clock,
            pixel_size_px=DISPLAY["pixel_mode_size_px"], show_pixel=self.mode_cfg["show_patches"],
            log=self.log)
        from psychopy import core
        readers = []
        if self.mode_cfg["response"] == "responsepixx":
            readers.append(ResponsePixxReader(self.dpx, BUTTONS, core.Clock()))
        else:
            readers.append(KeyboardReader(self.kb, self.project_cfg["keys"],
                                          continue_keys=EXPERIMENTER_KEYS["continue"]))
        if self.mode_cfg["auto_respond"]:
            self.auto = AutoResponder(core.Clock(), seed=self.spec.get("seed"))
            readers.append(self.auto)
        self.device = CombinedReader(*readers)
        self.log("Triggers: %s (%s) prime -> %s, target -> %s, response -> %s. Responses: %s. "
                 "Word = %s, non-word = %s."
                 % ("ON" if self.trig.enabled else "OFF (logged only)", self.mode_cfg["trigger_method"],
                    EVENT_LINES["prime"], EVENT_LINES["target"], EVENT_LINES["response"],
                    self.device.name, self.names["word"], self.names["nonword"]))

    def compute_frames(self):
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
        if not self.mode_cfg["check_refresh"]:
            return
        exp = TIMING["expected_refresh_hz"]
        if abs(self.refresh_hz - exp) <= TIMING["refresh_tolerance_hz"]:
            return
        msg = ("WARNING: measured refresh rate %.2f Hz, expected %.0f Hz.\n\n"
               "Check the PROPixx / display settings.\n\n"
               "Press SPACE to continue anyway (frame counts were computed for %.2f Hz)\n"
               "or ESC to stop." % (self.refresh_hz, exp, self.refresh_hz))
        self.log(msg.replace("\n", " "))
        self.show_text(msg, wait="experimenter", auto=False)

    # ------------------------------------------------------------------
    # Frame loop primitives
    # ------------------------------------------------------------------
    def flip(self, draw=(), patch_white=False):
        for item in draw:
            item.draw()
        if self.patch_on:
            self.patch.fillColor = "white" if patch_white else "black"
            self.patch.draw()
        self.trig.prepare_flip(self.frame_n)      # must be the last draw (pixel mode)
        t = self.win.flip()
        if t is None:
            t = self.clock.getTime()
        if self.last_flip is not None and (t - self.last_flip) > 1.5 * self.frame_dur:
            self.dropped += 1
        self.last_flip = t
        self.frame_n += 1
        self.check_abort()
        return t

    def check_abort(self):
        if self.kb.getKeys(keyList=EXPERIMENTER_KEYS["abort"], waitRelease=False):
            raise Aborted()

    def poll_until_next_flip(self, t_flip):
        """Poll the response device until ~3 ms before the next flip."""
        deadline = t_flip + self.frame_dur - 0.003
        while True:
            events = self.device.poll()
            if events:
                return events
            if self.clock.getTime() >= deadline:
                return []
            time.sleep(0.0005)

    def settle(self):
        """Keep flipping blank frames until every pulse is cleared."""
        n = 0
        while not self.trig.idle() and n < 10:
            self.flip()
            n += 1

    # ------------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------------
    def show_text(self, text, wait="experimenter", auto=None, min_s=0.3):
        """Show a screen. ``wait``: 'experimenter' (SPACE), 'participant' (any
        response button or SPACE), or a number of seconds."""
        self.text_stim.text = text.format(**self.names) if "{" in text else text
        if auto is None:
            auto = self.mode_cfg["auto_respond"]
        self.kb.clearEvents()
        if wait == "participant":
            self.device.start()
            if self.auto is not None:
                self.auto.set_correct(None)
        t0 = None
        while True:
            t = self.flip([self.text_stim])
            if t0 is None:
                t0 = t
            if isinstance(wait, (int, float)):
                if t - t0 >= wait:
                    break
                continue
            if t - t0 < min_s:
                continue
            if self.kb.getKeys(keyList=EXPERIMENTER_KEYS["continue"], waitRelease=False):
                break
            if wait == "participant":
                if any(kind in ("word", "nonword", "continue") for kind, _, _ in self.device.poll()):
                    break
            if auto and t - t0 >= 2.0:
                break
        self.settle()

    # ------------------------------------------------------------------
    # Trials
    # ------------------------------------------------------------------
    def run_trial(self, trial, triggers=True):
        f = self.frames
        iti_frames = self.rng.randint(f["iti_min"], f["iti_max"])
        row = {
            "trial_index": trial["trial_index"], "phase": trial["phase"], "list": trial["list"],
            "prime": trial["prime"], "target": trial["target"], "condition": trial["condition"],
            "correct_response": trial["correct"], "response": None, "response_button": None,
            "response_time": None, "correct": None,
            "triggers_sent": bool(triggers),
            "mask_onset": None, "prime_onset": None, "target_onset": None, "target_offset": None,
            "mask_frames": f["mask"], "prime_frames": f["prime"], "target_frames": None,
            "iti_s": iti_frames * self.frame_dur, "prime_trigger_time": None,
            "target_trigger_time": None, "response_trigger_time": None,
            "response_trigger_delay_frames": None, "frames_dropped": None,
        }
        for key, value in trial.get("extra", {}).items():
            row.setdefault(key, value)       # extra csv columns never overwrite the fixed ones
        dropped_before = self.dropped
        ev_extra = {"phase": trial["phase"], "condition": trial["condition"],
                    "prime": trial["prime"], "target": trial["target"]}
        self.stim.text = DISPLAY["mask_text"]
        # --- ITI: blank -------------------------------------------------
        for _ in range(iti_frames):
            self.flip()
        # --- mask / prime / backward mask / target ----------------------
        pre = f["mask"] + f["prime"] + f["bmask"]
        frame = 0
        response = None
        n_sent_before = len(self.trig.sent)
        target_frames = 0
        while True:
            if frame < f["mask"]:
                self.stim.text = DISPLAY["mask_text"]
                t = self.flip([self.stim])
                if frame == 0:
                    row["mask_onset"] = t
            elif frame < f["mask"] + f["prime"]:
                self.stim.text = trial["prime"]
                if frame == f["mask"] and triggers and EVENT_LINES.get("prime") is not None:
                    self.trig.request([EVENT_LINES["prime"]], "prime", trial["trial_index"],
                                      extra=ev_extra)
                t = self.flip([self.stim])
                if frame == f["mask"]:
                    row["prime_onset"] = t
                    sent = self.trig.sent[n_sent_before:]
                    if sent and sent[-1]["label"] == "prime":
                        row["prime_trigger_time"] = sent[-1]["flip_time"]
            elif frame < pre:
                self.stim.text = DISPLAY["mask_text"]
                self.flip([self.stim])
            else:
                k = frame - pre
                if response is not None or k >= f["target_max"]:
                    break
                self.stim.text = trial["target"]
                if k == 0:
                    if triggers and EVENT_LINES.get("target") is not None:
                        self.trig.request([EVENT_LINES["target"]], "target", trial["trial_index"],
                                          extra=ev_extra)
                    if self.auto is not None:
                        self.auto.set_correct(trial["correct"])
                    self.win.callOnFlip(self.device.start)
                t = self.flip([self.stim], patch_white=True)
                target_frames += 1
                if k == 0:
                    row["target_onset"] = t
                    sent = self.trig.sent[n_sent_before:]
                    if sent and sent[-1]["label"] == "target":
                        row["target_trigger_time"] = sent[-1]["flip_time"]
                for kind, name, rt in self.poll_until_next_flip(t):
                    if kind in ("word", "nonword") and response is None:
                        response = (kind, name, rt)
                        if triggers and EVENT_LINES.get("response") is not None:
                            self.trig.request([EVENT_LINES["response"]], "response_" + kind,
                                              trial["trial_index"],
                                              extra=dict(ev_extra, response=kind, response_time=rt))
                        break
            frame += 1
        # the next flip (blank) removes the target and carries the response pulse
        t_off = self.flip()
        row["target_offset"] = t_off
        row["target_frames"] = target_frames
        if response is not None:
            kind, name, rt = response
            row["response"], row["response_button"], row["response_time"] = kind, name, rt
            row["correct"] = int(kind == trial["correct"]) if trial["correct"] else None
            for rec in self.trig.sent[n_sent_before:]:
                if rec["label"].startswith("response_"):
                    row["response_trigger_time"] = rec["flip_time"]
                    row["response_trigger_delay_frames"] = rec["delay_frames"]
        row["frames_dropped"] = self.dropped - dropped_before
        self.beh_rows.append(row)
        self.log("%s %3d/%d  %-12s %-12s %-16s resp=%-8s rt=%s %s"
                 % (trial["phase"][:4], trial["trial_index"] + 1,
                    len(self.practice if trial["phase"] == "practice" else self.main),
                    trial["prime"], trial["target"], trial["condition"],
                    row["response"], ("%.3f" % rt) if response else "n/a",
                    "ok" if row["correct"] == 1 else ("WRONG" if row["correct"] == 0 else "")))
        return row

    def run_block(self, trials, triggers, break_every=None):
        n = len(trials)
        for i, trial in enumerate(trials):
            self.run_trial(trial, triggers=triggers)
            done = i + 1
            if break_every and done % int(break_every) == 0 and done < n:
                self.settle()
                self.show_text(TEXT["break"].replace("{remaining}", str(n - done)), wait="participant")

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------
    def run(self):
        started = time.time()
        try:
            self.prepare_output()
            self.load_lists()
            self.open_window()
            self.open_hardware()
            self.compute_frames()
            self.status = "running"
            self.flip()
            self.check_refresh()
            self.show_text(TEXT["hold"], wait="experimenter", auto=False)
            self.show_text(TEXT["instructions"], wait="experimenter")
            self.show_text(TEXT["start_practice"], wait="participant")
            self.run_block(self.practice, triggers=False)
            self.show_text(TEXT["after_practice"], wait="experimenter")
            self.show_text(TEXT["start_experiment"], wait="participant")
            break_every = self.spec.get("break_every")
            if break_every is None:
                break_every = self.project_cfg["break_every"]
            self.run_block(self.main, triggers=True, break_every=break_every)
            self.settle()
            self.status = "completed"
            self.show_text(TEXT["end"], wait="experimenter")
        except Aborted:
            self.status = "aborted"
            self.log("ABORTED by the experimenter (ESC).")
            try:
                self.settle()
                self.show_text(TEXT["aborted"], wait=1.0)
            except Exception:   # noqa: BLE001
                pass
        except Exception:   # noqa: BLE001
            self.status = "error"
            self.log("ERROR:\n" + traceback.format_exc())
            raise
        finally:
            try:
                self.save(time.time() - started)
            finally:
                self.close()
        return self.status

    # ------------------------------------------------------------------
    # Save / close
    # ------------------------------------------------------------------
    def summary(self):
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
        }

    def save(self, elapsed_s):
        if self.paths is None:
            return
        extra_cols = []
        for r in self.beh_rows:
            for k in r:
                if k not in mp_data.BEH_COLUMNS and k not in extra_cols:
                    extra_cols.append(k)
        mp_data.write_tsv(self.paths["beh"], self.beh_rows, mp_data.BEH_COLUMNS + extra_cols)
        timing_info = {
            "refresh_hz_measured": self.refresh_hz, "frame_s": self.frame_dur,
            "frames": self.frames, "prime_ms_requested": self.spec.get("prime_ms") or self.project_cfg["prime_ms"],
        }
        mp_data.write_json(self.paths["beh_json"], mp_data.beh_json(
            self.spec["project"], self.spec["mode"], timing_info))
        events = []
        for rec in (self.trig.sent if self.trig else []):
            events.append({
                "onset": None, "duration": TIMING["pulse_frames"] * self.frame_dur,
                "trial_type": rec["label"], "channel": rec["channel"], "value": rec["dout"],
                "trial_index": rec["trial_index"], "phase": rec.get("phase"),
                "condition": rec.get("condition"), "prime": rec.get("prime"), "target": rec.get("target"),
                "stim_time": rec["flip_time"], "delay_frames": rec["delay_frames"],
                "response": rec.get("response"), "response_time": rec.get("response_time"),
                "sent": rec["sent"],
            })
        mp_data.write_tsv(self.paths["events"], events, mp_data.EVENTS_COLUMNS)
        mp_data.write_json(self.paths["events_json"], mp_data.events_json())
        summary = self.summary()
        summary["elapsed_s"] = elapsed_s
        mp_data.write_json(self.paths["snapshot"], mp_data.snapshot(
            self.spec, self.project_cfg, self.mode_cfg, dict(TIMING, **timing_info), DISPLAY,
            {"summary": summary, "lists": self.list_paths,
             "list_info": self.list_info, "buttons": {k: v for k, v in BUTTONS.items()},
             "event_lines": EVENT_LINES, "trigger_lines_mne": TRIGGER_LINE_MNE,
             "break_every": self.spec.get("break_every") if self.spec.get("break_every") is not None
             else self.project_cfg["break_every"]}))
        self.log("Saved %s (%d trials, %d pulses). Summary: %s"
                 % (self.paths["beh"], len(self.beh_rows), summary["pulses_total"], summary))

    def close(self):
        try:
            if self.dpx is not None:
                self.dpx.close()
        finally:
            if self.win is not None:
                self.win.close()
            if getattr(self, "_console_fh", None):
                sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
                self._console_fh.close()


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
    lines = lines or sorted(TRIGGER_LINE_MNE)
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
        for _ in range(3):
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
