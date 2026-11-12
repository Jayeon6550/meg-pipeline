"""Hardware layer: DataPixx triggers, ResponsePixx buttons, keyboard, auto-responder.

What is in this file, in reading order
--------------------------------------
``HardwareError``        the error raised when a device the run needs is off
``DataPixx``             opens the Vpixx box; writes the trigger lines, reads the buttons
``TriggerController``    decides, frame by frame, which trigger lines are high
``ResponsePixxReader``   button presses of the ResponsePixx boxes
``KeyboardReader``       key presses (runs without the button box)
``AutoResponder``        simulated answers (trigger test)
``CombinedReader``       several of the readers above, read as one device

Everything here degrades gracefully: when a run uses neither the ResponsePixx
nor the MEG triggers the :class:`DataPixx` object is a no-op, triggers are
only logged and the responses come from the keyboard (or from
:class:`AutoResponder`). The eye tracker has its own module, ``mp_eyetracker``.

Trigger pulses
--------------
:class:`TriggerController` is driven by the frame loop of ``mp_experiment``:

* ``request(lines, ...)`` asks for a pulse on the *next* flip.
* ``prepare_flip(frame)`` is called just before ``win.flip()``; it decides the
  DOUT value of the coming frame (pulse or clear), registers it with
  ``win.callOnFlip`` so that the register is written right after the vertical
  blank, and in pixel mode draws the top-left trigger pixel.

A pulse lasts ``pulse_frames`` frames and two pulses are never on adjacent
frames (``min_frames_between_pulses``); a request that would violate that is
moved to the next free frame and the delay (in frames) is logged with the
pulse. Target-onset pulses are requested on the target frame itself, so they
are never delayed in practice (the previous pulse is at least one ITI away).
"""

import random
import time

from mp_config import DIN_BITS, TRIGGER_LINE_DOUT


class HardwareError(RuntimeError):
    """A device the run needs cannot be used. ``device`` is 'eyetracker' or
    'datapixx'; the text is written for the experimenter. It is raised before
    anything is written or shown, so the run can simply be started again."""

    def __init__(self, device, message):
        RuntimeError.__init__(self, message)
        self.device = device


def rgb_from_dout(value):
    """24-bit DOUT value -> pixel-mode RGB255 colour (R = low byte)."""
    return [value % 256, (value >> 8) % 256, (value >> 16) % 256]


def dout_from_lines(lines):
    """KIT lines (224..231) -> the DOUT value that raises exactly those lines.
    Each line is one bit of the register, so several lines are OR-ed together."""
    value = 0
    for line in lines:
        value |= TRIGGER_LINE_DOUT[int(line)]
    return value


# ---------------------------------------------------------------------------
# DataPixx
# ---------------------------------------------------------------------------
class DataPixx:
    """Thin wrapper around ``pypixxlib._libdpx``, the Vpixx library.

    The DataPixx does two things for this experiment: its digital OUTPUT
    register drives the KIT trigger lines, and its digital INPUT register
    shows which ResponsePixx buttons are down.

    With ``enabled=False`` (a run with neither triggers nor button box) the
    library is never loaded and every method does nothing, so the rest of the
    code does not have to ask whether the hardware is there.
    """

    def __init__(self, enabled, pixel_mode=False, log=print):
        self.enabled = bool(enabled)
        self.pixel_mode = bool(pixel_mode)   # True: triggers come from the top-left pixel, not from us
        self.log = log
        self.dp = None                       # the pypixxlib module, once the box is open
        self.dout_value = None               # last value written to the trigger lines

    def open(self):
        """Connect to the box and put every trigger line low. Raises when the
        box does not answer (the caller turns that into a HardwareError)."""
        if not self.enabled:
            self.log("DataPixx: not used in this run (no triggers, no ResponsePixx).")
            return
        from pypixxlib import _libdpx as dp   # import here so runs without the hardware work
        self.dp = dp
        dp.DPxOpen()
        if hasattr(dp, "DPxIsReady") and not dp.DPxIsReady():
            raise RuntimeError("DataPixx not ready: check that the Vpixx boxes are on and "
                               "the USB cable is connected (see restart_vpixx.py).")
        if self.pixel_mode:
            dp.DPxEnableDoutPixelMode()
        else:
            dp.DPxDisableDoutPixelMode()
        dp.DPxWriteRegCache()                # send the mode change to the box
        if not self.pixel_mode:
            self.set_dout(0)                 # start with every trigger line low
        self.log("DataPixx: connection established (pixel mode %s)."
                 % ("ON" if self.pixel_mode else "OFF"))

    def set_dout(self, value):
        """Write the 24-bit digital output register immediately."""
        if self.dp is None or self.pixel_mode:
            self.dout_value = value          # nothing to write: only remember the value
            return
        self.dp.DPxSetDoutValue(int(value), 0xFFFFFF)   # 0xFFFFFF: all 24 bits are ours to set
        self.dp.DPxUpdateRegCache()          # send it now (this is the moment the lines change)
        self.dout_value = value

    def read_din(self):
        """Return the raw digital input register (buttons: pressed bit = 1)."""
        if self.dp is None:
            return 0
        self.dp.DPxUpdateRegCache()          # fetch the current state of the inputs from the box
        return int(self.dp.DPxGetDinValue())

    def close(self):
        """Put every trigger line low and release the box."""
        if self.dp is None:
            return
        try:
            if not self.pixel_mode:
                self.set_dout(0)
            else:
                self.dp.DPxDisableDoutPixelMode()
            self.dp.DPxStopAllScheds()
            self.dp.DPxWriteRegCache()
        finally:
            self.dp.DPxClose()
            self.dp = None
            self.log("DataPixx: closed.")


# ---------------------------------------------------------------------------
# Trigger controller
# ---------------------------------------------------------------------------
class TriggerController:
    """Puts trigger pulses on exact video frames.

    The experiment calls ``request()`` when an event is about to happen and
    ``prepare_flip()`` right before every ``win.flip()``. This class works out
    what the trigger lines must be during the coming frame and arranges for
    the DataPixx to be written the instant the frame appears
    (``win.callOnFlip``). Every pulse is also kept in ``self.sent``: that list
    becomes ``events.tsv``.

    ``enabled=False`` (triggers switched off) changes one thing only: nothing
    is written to the DataPixx. The pulses are still worked out and logged,
    with ``sent = False``.

    ``method`` is ``'dout'`` (we write the digital output, the normal way) or
    ``'pixel'`` (the DataPixx reads the colour of the top-left pixel, which we
    draw here).
    """

    def __init__(self, win, datapixx, enabled, method="dout", pulse_frames=1,
                 min_gap_frames=1, clock=None, pixel_size_px=1, show_pixel=False,
                 log=print):
        self.win = win
        self.dpx = datapixx
        self.enabled = bool(enabled)
        self.method = method
        self.pulse_frames = int(pulse_frames)   # how many frames a pulse stays high
        self.min_gap = int(min_gap_frames)      # trigger-free frames between two pulses
        self.clock = clock
        self.log = log
        self.pending = []           # requests waiting for a frame: dicts made by request()
        self.active = []            # pulses that are high now: (first frame after the pulse, DOUT value)
        self.last_pulse_frame = -10 ** 9        # frame on which the latest pulse started (none yet)
        self.sent = []              # one dict per pulse placed on a frame, in order (-> events.tsv)
        self.current_value = 0      # what the trigger lines are showing right now
        self._pixel = None          # the trigger pixel (pixel mode only)
        if method == "pixel":
            from psychopy import visual
            size = max(1, int(pixel_size_px))
            self._pixel = visual.Rect(
                win, units="pix", width=size, height=size, interpolate=False,
                colorSpace="rgb255", fillColor=[0, 0, 0], lineColor=None,
                pos=(-win.size[0] / 2 + size / 2, win.size[1] / 2 - size / 2))
            if show_pixel:
                self._pixel.width = self._pixel.height = 50

    # -- requests ----------------------------------------------------------
    def request(self, lines, label, trial_index=None, extra=None):
        """Ask for a pulse on the given KIT lines on the next flip.

        ``label`` names the event (``prime``, ``target``, ``response_word``...),
        ``extra`` is anything else to keep with the pulse (condition, prime,
        target...); both end up in ``events.tsv``."""
        lines = sorted(set(int(l) for l in lines))
        if not lines:
            return
        self.pending.append({
            "lines": lines, "label": label, "trial_index": trial_index,
            "requested_frame": None, "extra": extra or {},
        })

    # -- frame loop --------------------------------------------------------
    def prepare_flip(self, frame):
        """Call right before ``win.flip()`` of frame number ``frame``.

        Works out the value of the trigger lines during that frame and
        registers the write with ``win.callOnFlip``, so that the lines change
        when the frame appears, not when this method runs.

        Returns that value: 0 when every line is low during the frame, not 0
        when a pulse is high. The experiment uses it for the photodiode patch,
        which is white on exactly the frames of a pulse."""
        # 1. Pulses that have lasted long enough end with this frame.
        self.active = [(end, v) for end, v in self.active if end > frame]
        value = 0                                # the lines during the coming frame
        for _, v in self.active:
            value |= v

        # 2. Can the waiting requests start on this frame? A pulse may start
        #    only when the previous one is over and ``min_gap`` trigger-free
        #    frames lie between them. Otherwise the requests wait one more frame.
        placed = []                              # the requests that start on this frame
        if self.pending:
            free = (frame - self.last_pulse_frame) >= self.pulse_frames + self.min_gap
            if free:
                for req in self.pending:
                    if req["requested_frame"] is None:
                        req["requested_frame"] = frame
                    v = dout_from_lines(req["lines"])
                    value |= v
                    placed.append(req)
                self.pending = []
                self.active.append((frame + self.pulse_frames, value))
                self.last_pulse_frame = frame
            else:
                # remember the frame each request was meant for: the delay of
                # the pulse (delay_frames) is counted from there
                for req in self.pending:
                    if req["requested_frame"] is None:
                        req["requested_frame"] = frame

        # 3. Pixel mode: the trigger is the colour of the top-left pixel.
        if self.method == "pixel" and self._pixel is not None:
            self._pixel.fillColor = rgb_from_dout(value if self.enabled else 0)
            self._pixel.draw()

        # 4. Digital output: write the register only when the value changes
        #    (a pulse starts or ends), at the moment of the flip.
        if value != self.current_value:
            self.current_value = value
            if self.enabled and self.method == "dout":
                self.win.callOnFlip(self.dpx.set_dout, value)

        # 5. Keep a record of every pulse that starts on this frame. Its time
        #    is filled in by _stamp(), also at the moment of the flip.
        for req in placed:
            record = {
                "frame": frame,
                "lines": req["lines"],
                "channel": ",".join(str(l) for l in req["lines"]),
                "dout": dout_from_lines(req["lines"]),
                "label": req["label"],
                "trial_index": req["trial_index"],
                "delay_frames": frame - req["requested_frame"],   # 0 = on the frame it was asked for
                "flip_time": None,
                "sent": self.enabled,                             # False: triggers off, logged only
            }
            record.update(req["extra"])
            self.sent.append(record)
            self.win.callOnFlip(self._stamp, record)
        return value

    def _stamp(self, record):
        """Called by PsychoPy right after the flip: the time of the pulse."""
        record["flip_time"] = self.clock.getTime() if self.clock is not None else time.time()

    def idle(self):
        """True when nothing is pending or still high (safe to stop flipping)."""
        return not self.pending and not self.active and self.current_value == 0


# ---------------------------------------------------------------------------
# Response devices. The experiment does not care where an answer comes from:
# every reader below has the same two methods.
#
#   start()  arm the device and set its clock to zero. The experiment calls it
#            at the flip that shows the target (win.callOnFlip), so every
#            reaction time is counted from the target onset.
#   poll()   what happened since the last call: a list of (kind, name, time)
#            kind  'word' | 'nonword' | 'continue' | 'other'
#            name  the button or key, for the behavioural file
#            time  seconds since start()
# ---------------------------------------------------------------------------
class ResponsePixxReader:
    """The ResponsePixx button boxes, read through the DataPixx digital inputs.

    A press is a bit of the input register going from 0 to 1 between two
    polls. A button that is already down when ``start()`` is called therefore
    never counts: only a new press does."""

    def __init__(self, datapixx, buttons, clock):
        self.dpx = datapixx
        self.clock = clock
        self.prev = None                    # the input register at the previous poll
        self.kind_of = {}                   # (box, colour) -> 'word' | 'nonword'
        for kind in ("word", "nonword"):
            for b in buttons[kind]:
                self.kind_of[tuple(b)] = kind
        self.continue_buttons = set(tuple(b) for b in buttons["continue"])
        self.name = "responsepixx"

    def start(self):
        """Set the clock to zero and note which buttons are down already."""
        self.clock.reset()
        self.prev = self.dpx.read_din()     # buttons already down do not count

    def poll(self):
        """The buttons pressed since the last poll: [(kind, name, time)]."""
        raw = self.dpx.read_din()
        t = self.clock.getTime()
        prev = self.prev if self.prev is not None else raw
        rising = raw & ~prev                # bits that are 1 now and were 0 at the previous poll
        self.prev = raw
        out = []
        if rising:
            for (box, colour), bit in DIN_BITS.items():
                if rising & (1 << bit):
                    kind = self.kind_of.get((box, colour))
                    if kind is None:
                        kind = "continue" if (box, colour) in self.continue_buttons else "other"
                    out.append((kind, "%s box %s" % (box, colour), t))
        return out

    def pressed_now(self):
        """The raw input register (which buttons are down at this moment)."""
        return self.dpx.read_din()


class KeyboardReader:
    """The keyboard of the stimulus PC as response device: the project's two
    keys (J = word, F = non-word) and SPACE to continue."""

    def __init__(self, keyboard, keys, continue_keys=("space",)):
        self.kb = keyboard
        # key name -> kind
        self.keys = {str(keys["word"]).lower(): "word", str(keys["nonword"]).lower(): "nonword"}
        for k in continue_keys:
            self.keys.setdefault(k, "continue")
        self.name = "keyboard"

    def start(self):
        """Set the keyboard clock to zero and forget earlier key presses."""
        self.kb.clock.reset()
        self.kb.clearEvents()

    def poll(self):
        """The response keys pressed since the last poll: [(kind, name, time)]."""
        out = []
        # key.rt is the time of the press on the keyboard's own clock, set to
        # zero in start(): it does not depend on when we poll
        for key in self.kb.getKeys(keyList=list(self.keys.keys()), waitRelease=False, clear=True):
            out.append((self.keys.get(key.name, "other"), "key %s" % key.name, key.rt))
        return out


class AutoResponder:
    """Answers for the participant (trigger test, unattended runs).

    It is a response device like the others: after ``start()`` it "presses"
    once, at a random time, and ``poll()`` reports that press when its time
    has come.

    ``delay_s``    the answer comes between these two times after the target
    ``p_correct``  share of answers that are the correct one
    ``p_miss``     share of trials left without an answer
    """

    def __init__(self, clock, delay_s=(0.4, 0.9), p_correct=0.9, p_miss=0.0, seed=None):
        self.clock = clock
        self.delay_s = delay_s
        self.p_correct = p_correct
        self.p_miss = p_miss
        self.rng = random.Random(seed)
        self.correct = None     # the correct answer of the current trial; None on a waiting screen
        self.due = None         # when the answer of this trial will come (s after start)
        self.fired = True       # True = nothing (more) to answer until the next start()
        self.name = "auto"

    def set_correct(self, kind):
        """Tell the responder what the right answer of the coming trial is
        ('word' / 'nonword'), or None for a "press any button" screen."""
        self.correct = kind

    def start(self):
        """A new trial (or waiting screen): decide whether and when to answer."""
        self.clock.reset()
        self.fired = False
        if self.rng.random() < self.p_miss:
            self.fired = True   # miss this trial
        self.due = self.rng.uniform(*self.delay_s)

    def poll(self):
        """The simulated press, once, when its time has come: [(kind, 'auto', time)]."""
        if self.fired:
            return []
        t = self.clock.getTime()
        if t < self.due:
            return []           # not yet
        self.fired = True       # one answer per start()
        if self.correct in ("word", "nonword"):
            # the correct answer most of the time, the other one otherwise
            kind = self.correct if self.rng.random() < self.p_correct else \
                ("nonword" if self.correct == "word" else "word")
        else:
            kind = "continue"
        return [(kind, "auto", t)]


class CombinedReader:
    """Several readers behind one ``start()`` / ``poll()``: the experiment reads
    a single "device" whether the answers come from the button box, the
    keyboard, the auto-responder or two of them together."""

    def __init__(self, *readers):
        self.readers = [r for r in readers if r is not None]
        self.name = "+".join(r.name for r in self.readers)

    def start(self):
        """Start every reader."""
        for r in self.readers:
            r.start()

    def poll(self):
        """Everything the readers report, in the order of the readers."""
        out = []
        for r in self.readers:
            out.extend(r.poll())
        return out
