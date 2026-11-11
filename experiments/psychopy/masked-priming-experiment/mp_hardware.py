"""Hardware layer: DataPixx triggers, ResponsePixx buttons, keyboard, auto-responder.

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
    value = 0
    for line in lines:
        value |= TRIGGER_LINE_DOUT[int(line)]
    return value


# ---------------------------------------------------------------------------
# DataPixx
# ---------------------------------------------------------------------------
class DataPixx:
    """Thin wrapper around ``pypixxlib._libdpx`` (no-op when disabled)."""

    def __init__(self, enabled, pixel_mode=False, log=print):
        self.enabled = bool(enabled)
        self.pixel_mode = bool(pixel_mode)
        self.log = log
        self.dp = None
        self.dout_value = None

    def open(self):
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
        dp.DPxWriteRegCache()
        if not self.pixel_mode:
            self.set_dout(0)
        self.log("DataPixx: connection established (pixel mode %s)."
                 % ("ON" if self.pixel_mode else "OFF"))

    def set_dout(self, value):
        """Write the 24-bit digital output register immediately."""
        if self.dp is None or self.pixel_mode:
            self.dout_value = value
            return
        self.dp.DPxSetDoutValue(int(value), 0xFFFFFF)
        self.dp.DPxUpdateRegCache()
        self.dout_value = value

    def read_din(self):
        """Return the raw digital input register (buttons: pressed bit = 1)."""
        if self.dp is None:
            return 0
        self.dp.DPxUpdateRegCache()
        return int(self.dp.DPxGetDinValue())

    def close(self):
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
    def __init__(self, win, datapixx, enabled, method="dout", pulse_frames=1,
                 min_gap_frames=1, clock=None, pixel_size_px=1, show_pixel=False,
                 log=print):
        self.win = win
        self.dpx = datapixx
        self.enabled = bool(enabled)
        self.method = method
        self.pulse_frames = int(pulse_frames)
        self.min_gap = int(min_gap_frames)
        self.clock = clock
        self.log = log
        self.pending = []           # requests not yet placed on a frame
        self.active = []            # (frame_end_exclusive, value)
        self.last_pulse_frame = -10 ** 9
        self.sent = []              # one dict per pulse actually sent
        self.current_value = 0
        self._pixel = None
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
        """Ask for a pulse on the given KIT lines on the next flip."""
        lines = sorted(set(int(l) for l in lines))
        if not lines:
            return
        self.pending.append({
            "lines": lines, "label": label, "trial_index": trial_index,
            "requested_frame": None, "extra": extra or {},
        })

    # -- frame loop --------------------------------------------------------
    def prepare_flip(self, frame):
        """Call right before ``win.flip()`` of frame ``frame``."""
        # expire finished pulses
        self.active = [(end, v) for end, v in self.active if end > frame]
        value = 0
        for _, v in self.active:
            value |= v
        placed = []
        if self.pending:
            # a pulse may start only when the previous one is over and
            # ``min_gap`` trigger-free frames separate them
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
                for req in self.pending:
                    if req["requested_frame"] is None:
                        req["requested_frame"] = frame
        if self.method == "pixel" and self._pixel is not None:
            self._pixel.fillColor = rgb_from_dout(value if self.enabled else 0)
            self._pixel.draw()
        if value != self.current_value:
            self.current_value = value
            if self.enabled and self.method == "dout":
                self.win.callOnFlip(self.dpx.set_dout, value)
        for req in placed:
            record = {
                "frame": frame,
                "lines": req["lines"],
                "channel": ",".join(str(l) for l in req["lines"]),
                "dout": dout_from_lines(req["lines"]),
                "label": req["label"],
                "trial_index": req["trial_index"],
                "delay_frames": frame - req["requested_frame"],
                "flip_time": None,
                "sent": self.enabled,
            }
            record.update(req["extra"])
            self.sent.append(record)
            self.win.callOnFlip(self._stamp, record)

    def _stamp(self, record):
        record["flip_time"] = self.clock.getTime() if self.clock is not None else time.time()

    def idle(self):
        """True when nothing is pending or still high (safe to stop flipping)."""
        return not self.pending and not self.active and self.current_value == 0


# ---------------------------------------------------------------------------
# Response devices. All of them expose:
#   start(clock_reset=True)  -> arm the device (called via win.callOnFlip on
#                               the target frame so t=0 is the target onset)
#   poll()                   -> list of (kind, name, rt) since the last poll
#   kind is 'word' | 'nonword' | 'continue' | 'other'
# ---------------------------------------------------------------------------
class ResponsePixxReader:
    def __init__(self, datapixx, buttons, clock):
        self.dpx = datapixx
        self.clock = clock
        self.prev = None
        self.kind_of = {}
        for kind in ("word", "nonword"):
            for b in buttons[kind]:
                self.kind_of[tuple(b)] = kind
        self.continue_buttons = set(tuple(b) for b in buttons["continue"])
        self.name = "responsepixx"

    def start(self):
        self.clock.reset()
        self.prev = self.dpx.read_din()     # buttons already down do not count

    def poll(self):
        raw = self.dpx.read_din()
        t = self.clock.getTime()
        prev = self.prev if self.prev is not None else raw
        rising = raw & ~prev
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
        return self.dpx.read_din()


class KeyboardReader:
    def __init__(self, keyboard, keys, continue_keys=("space",)):
        self.kb = keyboard
        self.keys = {str(keys["word"]).lower(): "word", str(keys["nonword"]).lower(): "nonword"}
        for k in continue_keys:
            self.keys.setdefault(k, "continue")
        self.name = "keyboard"

    def start(self):
        self.kb.clock.reset()
        self.kb.clearEvents()

    def poll(self):
        out = []
        for key in self.kb.getKeys(keyList=list(self.keys.keys()), waitRelease=False, clear=True):
            out.append((self.keys.get(key.name, "other"), "key %s" % key.name, key.rt))
        return out


class AutoResponder:
    """Answers for the participant (trigger tests, unattended runs)."""

    def __init__(self, clock, delay_s=(0.4, 0.9), p_correct=0.9, p_miss=0.0, seed=None):
        self.clock = clock
        self.delay_s = delay_s
        self.p_correct = p_correct
        self.p_miss = p_miss
        self.rng = random.Random(seed)
        self.correct = None
        self.due = None
        self.fired = True
        self.name = "auto"

    def set_correct(self, kind):
        self.correct = kind

    def start(self):
        self.clock.reset()
        self.fired = False
        if self.rng.random() < self.p_miss:
            self.fired = True   # miss this trial
        self.due = self.rng.uniform(*self.delay_s)

    def poll(self):
        if self.fired:
            return []
        t = self.clock.getTime()
        if t < self.due:
            return []
        self.fired = True
        if self.correct in ("word", "nonword"):
            kind = self.correct if self.rng.random() < self.p_correct else \
                ("nonword" if self.correct == "word" else "word")
        else:
            kind = "continue"
        return [(kind, "auto", t)]


class CombinedReader:
    """Polls several devices (e.g. ResponsePixx + experimenter keyboard)."""

    def __init__(self, *readers):
        self.readers = [r for r in readers if r is not None]
        self.name = "+".join(r.name for r in self.readers)

    def start(self):
        for r in self.readers:
            r.start()

    def poll(self):
        out = []
        for r in self.readers:
            out.extend(r.poll())
        return out
