"""nw_psychopy: window, triggers, buttons and eye tracker of an experiment (PsychoPy).

Part of the experiment template of the NYUAD MEG lab. It does the hardware
work that is the same in every experiment, and tells nw_save what it did, so
that what is sent and what is logged cannot differ. What the experiment is
comes from experiment.json; what is switched on comes from the launcher.

You draw your stimuli on ``hw.win`` as usual (``stim.draw()``). You do not call
``win.flip()`` yourself: one of the two flips below puts your drawing on the
screen.

    hw = nw_psychopy.Hardware(launch, run)
        Opens the window, the DataPixx (Pixel Mode stays off until the
        introduction page), the button box and the eye tracker, as chosen in
        the launcher. hw.win, hw.ifi (seconds per frame), hw.width, hw.height,
        hw.text_color and hw.background are for your drawing code. The window
        uses pixels ("pix", origin at the centre) and colours 0-255 ("rgb255").

    hw.introduction_page(text)
        Shows the text, then switches Pixel Mode on, and waits until the
        operator presses SPACE. Start the MEG recording while it is shown.

    t = hw.flip()                 t = hw.flip(when=time)
        Shows what you drew, with no trigger. Returns the time of the flip.

    t = hw.flip_trigger(name, column=value, ...)
        Shows what you drew and sends the trigger <name> of experiment.json:
        the pulse (and the photodiode patch) is on for PulseFrames frames, then
        off, while your drawing stays on the screen. The pulse is logged with
        run.trigger(), with the columns you give. Returns the time of the first
        frame; the call itself ends PulseFrames frames later. Special names:
        when=time (flip at that time), event_time=time (the pulse marks
        something that happened earlier, a button press: trigger_delay is
        worked out), trial_index=k.

    r = hw.wait_response(seconds, reference=t0, trial_index=k)
        Waits for one of the responses of experiment.json (button box, or the
        keyboard keys when the button box is off). r.pressed, r.name (the name
        in experiment.json), r.button, r.time, r.rt (from reference, default
        the moment of the call). Every press is logged with run.press().
        names=["left"] restricts the accepted responses.

    hw.page(text, wait_for="operator")
        Shows a text. wait_for: "operator" (SPACE), "participant" (any
        response) or a number of seconds.

    hw.text(text)                 draws a centred text (it appears at the next flip)
    hw.wait(until_time)           waits until that time, watching for ESC
    hw.now()                      the time now, on the clock of the flips
    hw.close()                    closes everything; safe to call twice

ESC at any moment stops the run: the call in progress raises ``Quit``, which
main.py turns into an "aborted" run.

Times are on PsychoPy's clock, the one ``win.flip()`` and ``core.getTime()`` use.
Button and key presses are read every millisecond while waiting for a response;
their time is the time of the read.
"""

import os
import random

from psychopy import core, logging, visual
from psychopy.hardware import keyboard

# Pixel Mode: the colour of the top left pixel sets the trigger lines.
LINE_RGB = {224: (4, 0, 0), 225: (16, 0, 0), 226: (64, 0, 0), 227: (0, 1, 0),
            228: (0, 4, 0), 229: (0, 16, 0), 230: (0, 64, 0), 231: (0, 0, 1)}
# ResponsePixx buttons: bit of the DataPixx digital input.
BUTTON_BIT = {"right box/red": 0, "right box/yellow": 1, "right box/green": 2, "right box/blue": 3,
              "right box/white": 4, "left box/red": 5, "left box/yellow": 6, "left box/green": 7,
              "left box/blue": 8, "left box/white": 9}
EYELINK_IP = "100.1.1.1"                                  # EyeLink Host PC


class Quit(Exception):
    """The run was stopped with ESC."""


class Response(object):
    """What wait_response returns."""

    def __init__(self, pressed=False, name=None, button=None, time=None, rt=None):
        self.pressed, self.name, self.button, self.time, self.rt = pressed, name, button, time, rt


class Hardware(object):

    def __init__(self, launch, run):
        if run.definition is None:
            raise ValueError("nw_psychopy needs the experiment definition: open the run with "
                             'nw_save.start_run(..., definition="experiment.json", launch=launch).')
        self.run = run
        definition = run.definition
        self.simulate = bool(launch.get("simulate"))
        self.full_screen = bool(launch.get("full_screen", True))
        self.pulse_frames = definition["pulse_frames"]
        use = launch.get("use", {})
        self.use = {
            "triggers": bool(use.get("triggers")) and definition["trigger_mode"] != "none",
            "responsepixx": bool(use.get("responsepixx")) and "responsepixx" in definition["devices"],
            "eyelink": bool(use.get("eyelink")) and "eyelink" in definition["devices"],
            "photodiode": bool(use.get("photodiode")) and "photodiode" in definition["devices"],
        }
        self.dp = None                # the pypixxlib module, once the DataPixx is open
        self.pixel_mode = False
        self.tracker = None           # the EyeLink, once connected
        self.pylink = None
        self.win = None
        self.intro_shown = False
        self.pending = []             # presses not yet used: (time, button, device)
        self.last_din = 0
        self.rng = random.Random()
        try:
            self._open(launch, definition)
        except Exception:
            self.close()
            raise

    # -- open and close -------------------------------------------------------
    def _open(self, launch, definition):
        display = definition["display"]
        # triggers: the pixel colour of every trigger of experiment.json
        self.triggers = {}
        for name, spec in definition["triggers"].items():
            lines = [spec["line"]] if "line" in spec else nw_lines(spec["code"])
            rgb = [sum(LINE_RGB[line][i] for line in lines) for i in range(3)]
            self.triggers[name] = {"rgb": rgb, "patch": bool(spec.get("photodiode_patch", True))}
        # responses: name -> button of the box, key of the keyboard
        self.responses = {}
        for name, spec in definition["responses"].items():
            button = str(spec.get("Button", "") or "").lower()
            if button and button not in BUTTON_BIT:
                raise ValueError('experiment.json, Responses "%s": Button "%s" is not a button of the ResponsePixx. '
                                 'Write it as "<left|right> box/<red|yellow|green|blue|white>".' % (name, spec["Button"]))
            self.responses[name] = {"button": button, "key": str(spec.get("Key", "") or "").lower()}

        # DataPixx: open with Pixel Mode OFF
        if self.use["triggers"] or self.use["responsepixx"]:
            from pypixxlib import _libdpx as dp
            dp.DPxOpen()
            self.dp = dp
            dp.DPxDisableDoutPixelMode()
            dp.DPxWriteRegCache()
            if self.use["responsepixx"]:
                self.last_din = self._read_din()

        # window
        screen = display["Screen"]
        if screen is None:
            screen = _last_screen()
        size = _screen_size(screen) if self.full_screen else list(display["DebugWindowSize"])
        self.win = visual.Window(size=size, fullscr=self.full_screen, screen=int(screen),
                                 color=list(display["BackgroundColor"]), colorSpace="rgb255", units="pix",
                                 allowGUI=not self.full_screen, winType="pyglet", useFBO=True,
                                 checkTiming=False, multiSample=False)
        self.win.mouseVisible = False                    # a cursor on the top left pixel would raise trigger lines
        try:
            self.win.winHandle.activate()                # keyboard focus
        except Exception:
            pass
        self.width, self.height = int(self.win.size[0]), int(self.win.size[1])
        self.background = list(display["BackgroundColor"])
        self.text_color = list(display["TextColor"])
        self.text_size = display["TextSize"]
        self.kb = keyboard.Keyboard()
        level = logging.console.level
        logging.console.setLevel(logging.ERROR)          # no "dropped frame" warnings while the rate is measured
        rate = self.win.getActualFrameRate(nIdentical=20, nMaxFrames=240, nWarmUpFrames=20, threshold=1)
        logging.console.setLevel(level)
        self.win.recordFrameIntervals = False
        expected = float(display["RefreshRateHz"])
        if rate is None or abs(rate - expected) > 0.5:
            message = ("the display runs at %s Hz, not %g Hz (experiment.json, Display.RefreshRateHz)"
                       % ("an unmeasurable rate" if rate is None else "%.2f" % rate, expected))
            if launch.get("official") and self.full_screen:
                raise RuntimeError("An official run cannot start: %s." % message)
            print("nw_psychopy: note - %s." % message)
        self.frame_rate = float(rate) if rate else expected
        self.ifi = 1.0 / self.frame_rate

        # trigger pixel (a visible square in a debugging window) and photodiode patch
        side = 1 if self.full_screen else 40
        self._pixel = visual.Rect(self.win, units="pix", width=side, height=side, interpolate=False,
                                  colorSpace="rgb255", fillColor=[0, 0, 0], lineColor=None,
                                  pos=(-self.width / 2.0 + side / 2.0, self.height / 2.0 - side / 2.0))
        self._patch = None
        patch_rect = [0, 0, 0, 0]
        if self.use["photodiode"]:
            side = int(definition["devices"]["photodiode"].get("SizePx", 100))
            self._patch = visual.Rect(self.win, units="pix", width=side, height=side, interpolate=False,
                                      colorSpace="rgb255", fillColor=[0, 0, 0], lineColor=None,
                                      pos=(self.width / 2.0 - side / 2.0, self.height / 2.0 - side / 2.0))
            patch_rect = [self.width - side, 0, self.width, side]
        self._text = visual.TextStim(self.win, text="", units="pix", height=self.text_size,
                                     color=self.text_color, colorSpace="rgb255", wrapWidth=self.width * 0.8)

        # eye tracker: set-up and calibration, while Pixel Mode is still off
        if self.use["eyelink"]:
            self._eyelink_open(definition["devices"]["eyelink"])

        if self.triggers:
            # how long a pulse is meant to stay on, with the frame duration measured on this display
            self.run.set_trigger_duration(frames=self.pulse_frames, frame_ms=self.ifi * 1000.0)
        self.run.info["Display"] = {
            "ScreenNumber": int(screen), "WindowSize": [self.width, self.height], "FullScreen": self.full_screen,
            "MeasuredRefreshRateHz": rate, "FrameDurationS": self.ifi, "PhotodiodeRect": patch_rect,
            "PulseFrames": self.pulse_frames}
        print("nw_psychopy: window open, %.2f Hz. On for this run: %s.%s"
              % (self.frame_rate, ", ".join(k for k, v in self.use.items() if v) or "nothing",
                 " Responses are SIMULATED." if self.simulate else ""))

    def close(self):
        """Close the eye tracker (the EDF is received), the DataPixx and the window."""
        if self.tracker is not None:
            tracker, self.tracker = self.tracker, None
            try:
                tracker.sendMessage("RUN_END")
                if tracker.isRecording() == self.pylink.TRIAL_OK:
                    self.pylink.pumpDelay(100)
                    tracker.stopRecording()
                tracker.setOfflineMode()
                self.pylink.msecDelay(500)               # give the Host PC time to write the last data
                tracker.closeDataFile()
                target = self.run.path("edf")
                tracker.receiveDataFile(self.run.eyelink_host_name(), target)
                if os.path.isfile(target):
                    print("nw_psychopy: eye-tracking data saved to %s" % target)
            except Exception as exc:
                print("nw_psychopy: WARNING - EyeLink file transfer failed (%s). Copy %s from the host PC by hand."
                      % (exc, self.run.eyelink_host_name()))
            try:
                tracker.close()
            except Exception:
                pass
        if self.dp is not None:
            dp, self.dp = self.dp, None
            try:
                dp.DPxDisableDoutPixelMode()
                dp.DPxWriteRegCache()
                dp.DPxClose()
            except Exception:
                pass
            self.pixel_mode = False
        if self.win is not None:
            win, self.win = self.win, None
            try:
                win.close()
            except Exception:
                pass

    # -- flips ------------------------------------------------------------------
    def now(self):
        return logging.defaultClock.getTime()

    def flip(self, when=None):
        """Show what was drawn, with no trigger. Returns the time of the flip."""
        self._check_quit()
        return self._flip(when, [0, 0, 0], False, True)

    def flip_trigger(self, name, when=None, event_time=None, **columns):
        """Show what was drawn and send the trigger ``name``; the pulse is logged."""
        if name not in self.triggers:
            raise KeyError('Trigger "%s" is not in experiment.json. Triggers: %s.' % (name, ", ".join(self.triggers)))
        if not self.intro_shown:
            raise RuntimeError("Call hw.introduction_page(text) before the first trigger: Pixel Mode is switched on there.")
        self._check_quit()
        trigger = self.triggers[name]
        t = self._flip(when, trigger["rgb"], trigger["patch"], False)      # the drawing is kept for the next frames
        if self.tracker is not None:
            self.tracker.sendMessage("TRIGGER %s" % name)
        for _ in range(self.pulse_frames - 1):
            self._flip(None, trigger["rgb"], trigger["patch"], False)
        t_off = self._flip(None, [0, 0, 0], False, True)                   # pulse off, the drawing stays on screen
        if event_time is not None:
            columns["trigger_delay"] = t - event_time
        self.run.trigger(name, stim_time=t, sent=self.use["triggers"], trigger_duration=t_off - t, **columns)
        return t

    def _flip(self, when, trigger_rgb, patch_on, clear):
        """Draw the trigger pixel and the photodiode patch over what the experiment drew, then flip."""
        self._pixel.fillColor = trigger_rgb
        self._pixel.draw()
        if self._patch is not None:
            self._patch.fillColor = [255, 255, 255] if patch_on else [0, 0, 0]
            self._patch.draw()
        if when is not None:
            core.wait(max(0.0, when - 0.5 * self.ifi - self.now()), hogCPUperiod=0.2)
        return self.win.flip(clearBuffer=clear)

    def text(self, text):
        self._text.text = text
        self._text.draw()

    def wait(self, until_time):
        while self.now() < until_time:
            self._check_quit()
            core.wait(min(0.005, max(0.0, until_time - self.now())), hogCPUperiod=0.005)

    # -- pages --------------------------------------------------------------------
    def introduction_page(self, text):
        self.text(text)
        self._flip(None, [0, 0, 0], False, True)
        if self.use["triggers"] and not self.pixel_mode:
            # the trigger pixel is black on the screen now: Pixel Mode can be switched on
            self.dp.DPxEnableDoutPixelMode()
            self.dp.DPxWriteRegCache()
            self.pixel_mode = True
            print("nw_psychopy: DataPixx Pixel Mode is on.")
        self.intro_shown = True
        print("nw_psychopy: introduction page. Start the MEG recording, then press SPACE (ESC stops the run).")
        self._wait_for("operator")
        self.run.write("running")                         # the complete save happens here, not during the first trial

    def page(self, text, wait_for="operator"):
        self.text(text)
        self._flip(None, [0, 0, 0], False, True)
        self._wait_for(wait_for)

    def _wait_for(self, wait_for):
        start = self.now()
        if isinstance(wait_for, (int, float)):
            self.wait(start + wait_for)
            return
        self._flush()
        while True:
            self._check_quit()
            if self.simulate and self.now() - start > 1:  # a simulated run does not wait for a key
                return
            space = bool(self.kb.getKeys(keyList=["space"], waitRelease=False, clear=True))
            if wait_for == "operator":
                if space:
                    return
            else:
                self._read_presses()
                if self.pending or space:
                    self.pending = []
                    return
            core.wait(0.005, hogCPUperiod=0.005)

    # -- responses ----------------------------------------------------------------
    def wait_response(self, seconds, reference=None, trial_index=None, names=None, since=None):
        """Wait for one of the responses of experiment.json; every press is logged."""
        start = self.now()
        deadline = start + seconds
        if reference is None:
            reference = start
        accepted = list(self.responses) if names is None else ([names] if isinstance(names, str) else list(names))
        for name in accepted:
            if name not in self.responses:
                raise KeyError('Response "%s" is not in experiment.json. Responses: %s.'
                               % (name, ", ".join(self.responses)))
        if not accepted:
            raise RuntimeError('experiment.json has no "Responses": nothing to wait for.')
        if since is None:
            self._flush()                                 # presses from before this call do not count
        else:
            self.pending = [p for p in self.pending if p[0] >= since]
        simulated = None
        if self.simulate and self.rng.random() < 0.9:     # a simulated participant answers 9 times out of 10
            simulated = start + min(0.3 + 0.5 * self.rng.random(), 0.8 * seconds)
        while True:
            self._check_quit()
            self._read_presses()
            if simulated is not None and self.now() >= simulated:
                pick = self.responses[self.rng.choice(accepted)]
                self.pending.append((simulated, pick["button"] or pick["key"], "simulated"))
                simulated = None
            while self.pending:
                time, button, device = self.pending.pop(0)
                name = next((n for n, spec in self.responses.items() if button in (spec["button"], spec["key"])), None)
                is_answer = name in accepted and time <= deadline
                rt = time - reference if is_answer else None
                self.run.press(stim_time=time, button=button, trial_index=trial_index, response_time=rt,
                               device=device, response=name)
                if is_answer:
                    return Response(True, name, button, time, rt)
            if self.now() >= deadline:
                return Response()
            core.wait(0.001, hogCPUperiod=0.001)

    def _read_presses(self):
        """Presses since the last call: the button box, or the keyboard when the box is off."""
        t = self.now()
        if self.use["responsepixx"]:
            value = self._read_din()
            rising = value & ~self.last_din               # bits that are 1 now and were 0 at the last read
            self.last_din = value
            for button, bit in BUTTON_BIT.items():
                if rising & (1 << bit):
                    self.pending.append((t, button, "responsepixx"))
        else:
            keys = [spec["key"] for spec in self.responses.values() if spec["key"]]
            if keys:
                for key in self.kb.getKeys(keyList=keys, waitRelease=False, clear=True):
                    self.pending.append((t, key.name, "keyboard"))

    def _read_din(self):
        self.dp.DPxUpdateRegCache()
        return int(self.dp.DPxGetDinValue())

    def _flush(self):
        self.pending = []
        if self.use["responsepixx"]:
            self.last_din = self._read_din()
        self.kb.clearEvents()

    def _check_quit(self):
        if self.kb.getKeys(keyList=["escape"], waitRelease=False, clear=True):
            raise Quit("The run was stopped with ESC.")

    # -- eye tracker (same steps as the lab's masked priming experiment) -------------
    def _eyelink_open(self, settings):
        import pylink
        self.pylink = pylink
        dummy = bool(settings.get("Dummy", False))
        calibration = settings.get("CalibrationType", "HV9")
        if calibration in ("", "n/a"):
            calibration = "HV9"
        try:
            self.tracker = pylink.EyeLink(None if dummy else settings.get("TrackerIP", EYELINK_IP))
        except RuntimeError as exc:
            raise RuntimeError("EyeLink initialisation failed (%s). Check the tracker and the network cable, "
                               "or untick the eye tracker in the start-up window." % exc)
        tracker = self.tracker
        tracker.openDataFile(self.run.eyelink_host_name())
        tracker.setOfflineMode()
        tracker.sendCommand("screen_pixel_coords = 0 0 %d %d" % (self.width - 1, self.height - 1))
        tracker.sendMessage("DISPLAY_COORDS 0 0 %d %d" % (self.width - 1, self.height - 1))
        tracker.sendCommand("calibration_type = %s" % calibration)
        tracker.sendCommand("calibration_area_proportion = 0.50 0.50")
        tracker.sendCommand("validation_area_proportion = 0.50 0.50")
        tracker.sendCommand("file_event_filter = LEFT,RIGHT,FIXATION,SACCADE,BLINK,MESSAGE,BUTTON")
        tracker.sendCommand("link_sample_data = LEFT,RIGHT,GAZE,AREA")
        tracker.sendCommand("link_event_filter = LEFT,RIGHT,FIXATION,BLINK,SACCADE,BUTTON")
        version = "n/a"
        try:
            version = tracker.getTrackerVersionString()
        except Exception:
            pass
        if not dummy:
            from EyeLinkCoreGraphicsPsychoPy import EyeLinkCoreGraphicsPsychoPy
            graphics = EyeLinkCoreGraphicsPsychoPy(tracker, self.win)
            pylink.openGraphicsEx(graphics)               # the calibration draws in our window
            tracker.doTrackerSetup()                      # calibration and validation
        tracker.sendMessage("RUN_START")
        tracker.startRecording(1, 1, 1, 1)
        pylink.pumpDelay(100)
        self.run.set_device("eyelink", CalibrationType=calibration, Tracker=version, Dummy=dummy,
                            Messages="RUN_START, RUN_END, and TRIGGER <name> on the frame of every trigger pulse")


def nw_lines(code):
    """The KIT lines that are high for a binary code (KIT 224 = bit 0)."""
    return [224 + bit for bit in range(8) if code >> bit & 1]


def _last_screen():
    """Index of the last screen: the stimulus display on the MEG stimulus computer."""
    try:
        import pyglet
        try:
            display = pyglet.canvas.get_display()
        except AttributeError:
            display = pyglet.display.get_display()
        return len(display.get_screens()) - 1
    except Exception:
        return 0


def _screen_size(index):
    try:
        import pyglet
        try:
            display = pyglet.canvas.get_display()
        except AttributeError:
            display = pyglet.display.get_display()
        screen = display.get_screens()[int(index)]
        return [screen.width, screen.height]
    except Exception:
        return [1920, 1080]
