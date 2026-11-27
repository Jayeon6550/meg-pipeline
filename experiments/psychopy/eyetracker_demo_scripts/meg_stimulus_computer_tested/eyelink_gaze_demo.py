#!/usr/bin/env python
"""
EyeLink + PsychoPy starter demo  (NeuroWaves MEG lab)
=====================================================

What it does, in three steps:

  1. CAMERA SETUP & CALIBRATION
     Opens the standard EyeLink setup screen on the stimulus display so you
     can see the eye image, calibrate (C) and validate (V).

  2. LIVE GAZE
     Draws a dot where the participant is looking, plus the path the eye took
     (a fading trail by default, or the full path since the last clear).
     Nine small circles act as reference points: look at them and check the
     dot lands on them.

  3. ACCURACY CHECK
     Nine targets appear one at a time. For each one we take the median gaze
     position and report the error in degrees of visual angle, then show a
     summary screen (green < 0.5 deg, yellow < 1 deg, red otherwise).
     Press R there to recalibrate and repeat, SPACE to finish.

At the end the EDF file is copied from the EyeLink Host PC into
results/<EDFNAME>_<date>_<time>/ next to this script, together with two CSV
files you can open in Excel/Python without any SR Research software.

No tracker at hand? Tick "Dummy mode" in the start dialog: the mouse then
plays the role of the eye, so you can try the whole script on any computer.

Built from SR Research's official Coder examples (picture.py, GC_window.py)
shipped with psychopy-eyelink 2.2.1.1.0. Requires PsychoPy with the
psychopy-eyelink plugin (which provides pylink and
EyeLinkCoreGraphicsPsychoPy).

Keys
----
  Live gaze:       P  toggle trail / full path      C  clear the path
                   R  recalibrate                   SPACE  next step
  Accuracy check:  R  recalibrate and repeat        SPACE  finish
  Anywhere:        ESC  stop (the EDF is still saved)
"""

import csv
import math
import os
import random
import statistics
import sys
import time
import traceback
from collections import deque, namedtuple
from string import ascii_letters, digits

# We don't use pygame: PsychoPy / the EyeLink libraries import it if it is
# installed, and it prints a greeting. This hides that message.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pylink
from psychopy import core, event, gui, logging, monitors, visual
from psychopy.hardware import keyboard

try:
    from EyeLinkCoreGraphicsPsychoPy import EyeLinkCoreGraphicsPsychoPy
except ImportError:
    print("ERROR: could not import EyeLinkCoreGraphicsPsychoPy.\n"
          "Install the 'psychopy-eyelink' plugin (PsychoPy > Tools > Plugins/"
          "packages manager), or copy EyeLinkCoreGraphicsPsychoPy.py from the "
          "SR Research examples into this folder.")
    raise

# =============================================================================
# SETTINGS - adjust these for your setup
# =============================================================================
TRACKER_IP = "100.1.1.1"     # default EyeLink Host PC address

SCREEN_INDEX = 1             # default screen for the participant display. The lab's other
                             # scripts use screen=1 for the stimulus/projector screen.
                             # The start dialog lists the detected screens so you can change it.
FULL_SCREEN = True           # set False while debugging
WINDOW_SIZE = (1280, 720)    # only used when FULL_SCREEN is False

# Physical display geometry, used to convert pixels to degrees in the accuracy
# check. Values are the MEG-room measurements from the lab's MATLAB MGS task
# (mgs_meg_main...m): 65 x 36.5 cm screen, eyes 56.5 cm from the screen centre.
SCREEN_WIDTH_CM = 65.0       # visible width of the image on the screen (cm)
VIEW_DISTANCE_CM = 56.5      # participant's eyes to screen centre (cm)

# Colours on a 0-255 scale, same as the MATLAB task
BACKGROUND_COLOR_255 = (100, 100, 100)   # dark grey background
CAL_TARGET_COLOR_255 = (200, 200, 200)   # mid-grey calibration target
CAL_TARGET_SIZE_PCT = 1.0                # target diameter, % of screen width

# Calibration: same settings as the MATLAB MGS task
CALIBRATION_TYPE = "HV9"     # 9 points (MATLAB task). HV5 quicker, HV13 more thorough
CALIBRATION_AREA = (0.5, 0.5)  # calibration/validation points span the central
                             # 50% of the screen width/height (EyeLink default is
                             # about 0.88 x 0.83). None = tracker default.
TRACKED_EYE = "RIGHT"        # monocular right eye, like the MATLAB task.
                             # "LEFT", "RIGHT", or None to keep the Host PC setting.
SACCADE_VELOCITY_THRESHOLD = 35        # deg/s  (conservative parser, as in MATLAB)
SACCADE_ACCELERATION_THRESHOLD = 9500  # deg/s^2
SAMPLE_RATE = None           # e.g. 1000. None = keep the Host PC setting.

TRAIL_SECONDS = 1.5          # length of the fading trail in live-gaze mode
MAX_PATH_POINTS = 3000       # cap for "full path" mode

# The live-gaze reference circles and the accuracy-check dots sit on the same
# 3x3 grid as the calibration points (set by CALIBRATION_AREA).
ACC_SETTLE_S = 0.8           # ignore gaze for this long after a target appears
ACC_COLLECT_S = 0.8          # then average gaze over this window
GOOD_DEG = 0.5               # SR Research rule of thumb: mean < 0.5 deg is good
OK_DEG = 1.0
# =============================================================================

MISSING = getattr(pylink, "MISSING_DATA", -32768)  # value EyeLink uses during blinks
DEFAULT_CAL_AREA = (0.88, 0.83)  # EyeLink's default calibration_area_proportion


def rgb255(color):
    """0-255 colour -> PsychoPy's default -1..1 rgb."""
    return tuple(c / 127.5 - 1.0 for c in color)

GazeSample = namedtuple("GazeSample", "x y gx gy pupil time new")
# x, y   : PsychoPy 'pix' coordinates (0,0 = centre, +y = up)
# gx, gy : EyeLink screen coordinates (0,0 = top-left, +y = down)
# time   : tracker timestamp in ms (PsychoPy time in dummy mode)
# new    : True if this sample was not returned before


class QuitDemo(Exception):
    """Raised when ESC is pressed, so we can shut down cleanly."""


# =============================================================================
# EyeLink wrapper: everything that talks to the tracker lives here.
# Copy this class into your own experiment to get started quickly.
# =============================================================================
class EyeLinkSession:

    def __init__(self, edf_name, dummy, session_folder, session_id):
        self.edf_name = edf_name
        self.edf_file = edf_name + ".EDF"      # name on the Host PC (max 8 chars + .EDF)
        self.dummy = dummy
        self.session_folder = session_folder
        self.session_id = session_id
        self.tracker = None
        self.genv = None
        self.win = None
        self.mouse = None
        self.version = 0
        self.eye_used = None
        self.eye_name = "MOUSE" if dummy else "?"
        self._last_time = None

    # ---- step 1: connect, open the EDF, set data filters --------------------
    def connect(self):
        # pylink.EyeLink(None) gives a "dummy" tracker that accepts all calls
        self.tracker = pylink.EyeLink(None if self.dummy else TRACKER_IP)
        try:
            self.tracker.openDataFile(self.edf_file)
        except RuntimeError:
            self.tracker.close()
            raise
        self.tracker.sendCommand("add_file_preamble_text 'RECORDED BY %s'"
                                 % os.path.basename(__file__))
        self.tracker.setOfflineMode()   # change settings only while offline

        # Monocular tracking must be set before calibration (filters alone are not enough)
        if TRACKED_EYE:
            for cmd in ("binocular_enabled = NO", "active_eye = %s" % TRACKED_EYE):
                status = self.tracker.sendCommand(cmd)
                if status:
                    print("WARNING: tracker rejected '%s' (status %s)" % (cmd, status))

        if not self.dummy:
            vstr = self.tracker.getTrackerVersionString()
            self.version = int(vstr.split()[-1].split(".")[0])
            print("Connected to %s (version %d)" % (vstr, self.version))

        # what to save in the EDF and what to send over the link
        eyes = TRACKED_EYE or "LEFT,RIGHT"
        file_events = eyes + ",FIXATION,SACCADE,BLINK,MESSAGE,BUTTON,INPUT"
        link_events = eyes + ",FIXATION,SACCADE,BLINK,BUTTON,FIXUPDATE,INPUT"
        if self.version > 3:
            file_samples = eyes + ",GAZE,HREF,RAW,AREA,HTARGET,GAZERES,BUTTON,STATUS,INPUT"
            link_samples = eyes + ",GAZE,GAZERES,AREA,HTARGET,STATUS,INPUT"
        else:
            file_samples = eyes + ",GAZE,HREF,PUPIL,AREA,GAZERES,BUTTON,STATUS,INPUT"
            link_samples = eyes + ",GAZE,GAZERES,AREA,STATUS,INPUT"
        self.tracker.sendCommand("file_event_filter = %s" % file_events)
        self.tracker.sendCommand("file_sample_data = %s" % file_samples)
        self.tracker.sendCommand("link_event_filter = %s" % link_events)
        self.tracker.sendCommand("link_sample_data = %s" % link_samples)

        self.tracker.sendCommand("calibration_type = %s" % CALIBRATION_TYPE)
        if CALIBRATION_AREA:
            self.tracker.sendCommand("calibration_area_proportion = %.2f %.2f" % CALIBRATION_AREA)
            self.tracker.sendCommand("validation_area_proportion = %.2f %.2f" % CALIBRATION_AREA)
        self.tracker.sendCommand("saccade_velocity_threshold = %d" % SACCADE_VELOCITY_THRESHOLD)
        self.tracker.sendCommand("saccade_acceleration_threshold = %d" % SACCADE_ACCELERATION_THRESHOLD)
        if SAMPLE_RATE and self.version > 2:
            self.tracker.sendCommand("sample_rate %d" % SAMPLE_RATE)
        # gamepad / button box on the Host PC can accept calibration targets
        self.tracker.sendCommand("button_function 5 'accept_target_fixation'")

    # ---- step 2: tell the tracker about our window, hook up calibration -----
    def attach_window(self, win):
        self.win = win
        w, h = win.size
        self.tracker.sendCommand("screen_pixel_coords = 0 0 %d %d" % (w - 1, h - 1))
        self.tracker.sendMessage("DISPLAY_COORDS 0 0 %d %d" % (w - 1, h - 1))

        self.genv = EyeLinkCoreGraphicsPsychoPy(self.tracker, win)
        print(self.genv)  # prints the CoreGraphics version
        # mid-grey target on the dark-grey background, as in the MATLAB task
        self.genv.setCalibrationColors(rgb255(CAL_TARGET_COLOR_255), win.color)
        self.genv.setTargetType("circle")
        self.genv.setTargetSize(max(8, int(round(w * CAL_TARGET_SIZE_PCT / 100.0))))
        self.genv.setCalibrationSounds("", "", "")
        pylink.openGraphicsEx(self.genv)   # calibration now draws in our PsychoPy window

        self.mouse = event.Mouse(visible=False, win=win)   # used as "gaze" in dummy mode

    # ---- calibration --------------------------------------------------------
    def calibrate(self):
        if self.dummy:
            return
        self.tracker.setOfflineMode()
        try:
            self.tracker.doTrackerSetup()
        except RuntimeError as err:
            print("ERROR during calibration:", err)
            self.tracker.exitCalibration()

    # ---- recording ----------------------------------------------------------
    def start_recording(self):
        self.tracker.setOfflineMode()
        # args: samples to file, events to file, samples over link, events over link
        self.tracker.startRecording(1, 1, 1, 1)
        pylink.pumpDelay(100)   # let a few samples arrive
        self._last_time = None
        if self.dummy:
            return
        eye = self.tracker.eyeAvailable()   # 0 left, 1 right, 2 binocular
        if eye == 1:
            self.eye_used, self.eye_name = 1, "RIGHT"
            self.tracker.sendMessage("EYE_USED 1 RIGHT")
        elif eye in (0, 2):
            self.eye_used, self.eye_name = 0, "LEFT"   # binocular: show the left eye
            self.tracker.sendMessage("EYE_USED 0 LEFT")
        else:
            raise RuntimeError("Could not tell which eye is being tracked.")

    def stop_recording(self):
        if self.tracker is not None and self.tracker.isRecording() == pylink.TRIAL_OK:
            pylink.pumpDelay(100)   # catch the last events
            self.tracker.stopRecording()

    def recording_ok(self):
        return self.dummy or self.tracker.isRecording() == pylink.TRIAL_OK

    # ---- real-time gaze -----------------------------------------------------
    def get_gaze(self):
        """Newest gaze position, or None during blinks / track loss."""
        if self.dummy:
            x, y = self.mouse.getPos()
            gx, gy = self.psy_to_el(x, y)
            return GazeSample(float(x), float(y), gx, gy, float("nan"),
                              core.getTime() * 1000.0, True)

        s = self.tracker.getNewestSample()
        if s is None:
            return None
        if self.eye_used == 1 and s.isRightSample():
            eye = s.getRightEye()
        elif self.eye_used == 0 and s.isLeftSample():
            eye = s.getLeftEye()
        else:
            return None
        gx, gy = eye.getGaze()
        pupil = eye.getPupilSize()
        if gx == MISSING or gy == MISSING or pupil == 0:
            return None
        t = s.getTime()
        new = t != self._last_time
        self._last_time = t
        x, y = self.el_to_psy(gx, gy)
        return GazeSample(x, y, gx, gy, pupil, t, new)

    # ---- coordinate helpers -------------------------------------------------
    def el_to_psy(self, gx, gy):
        w, h = self.win.size
        return gx - w / 2.0, h / 2.0 - gy

    def psy_to_el(self, x, y):
        w, h = self.win.size
        return x + w / 2.0, h / 2.0 - y

    # ---- messages & Host PC display -----------------------------------------
    def message(self, text):
        self.tracker.sendMessage(text)

    def host_status(self, text):
        self.tracker.sendCommand("record_status_message '%s'" % text)

    def host_draw_crosses(self, points):
        """Draw landmarks on the Host PC screen (call while not recording)."""
        self.tracker.sendCommand("clear_screen 0")
        for x, y in points:
            gx, gy = self.psy_to_el(x, y)
            self.tracker.sendCommand("draw_cross %d %d 15" % (gx, gy))

    def keep_alive(self):
        """Tell Windows the PsychoPy window is still responsive."""
        if self.genv is not None and hasattr(self.genv, "touch_msg_queue"):
            self.genv.touch_msg_queue()

    # ---- shutdown: close EDF and copy it to this computer -------------------
    def close(self):
        if self.tracker is None:
            return
        try:
            self.stop_recording()
            self.tracker.setOfflineMode()
            self.tracker.sendCommand("clear_screen 0")
            pylink.msecDelay(500)
            self.tracker.closeDataFile()
            if self.dummy:
                print("Dummy mode: no EDF file was recorded.")
            else:
                local_edf = os.path.join(self.session_folder, self.session_id + ".EDF")
                try:
                    self.tracker.receiveDataFile(self.edf_file, local_edf, 6)
                except TypeError:   # older pylink takes two arguments
                    self.tracker.receiveDataFile(self.edf_file, local_edf)
                print("EDF saved to", os.path.abspath(local_edf))
        except RuntimeError as err:
            print("ERROR while closing the tracker:", err)
        finally:
            try:
                self.tracker.close()
            except RuntimeError:
                pass
            self.tracker = None


# =============================================================================
# Small helpers
# =============================================================================
def pix_to_deg(pix, screen_width_px):
    cm = pix * SCREEN_WIDTH_CM / float(screen_width_px)
    return math.degrees(math.atan2(cm, VIEW_DISTANCE_CM))


def text_stim(win, text, pos=(0, 0), height=26, color="white"):
    return visual.TextStim(win, text=text, pos=pos, height=height, color=color,
                           wrapWidth=win.size[0] * 0.85)


def wait_for_keys(win, kb, el, stims, keys=("space",)):
    """Keep drawing `stims` until one of `keys` is pressed. ESC quits."""
    kb.clearEvents()
    while True:
        for s in stims:
            s.draw()
        win.flip()
        el.keep_alive()
        pressed = [k.name for k in kb.getKeys(waitRelease=False)]
        if "escape" in pressed:
            raise QuitDemo()
        for k in pressed:
            if k in keys:
                return k


def wait_for_window_keys(win, el, stims, keys=("space",)):
    """Like wait_for_keys, but reads keys through the PsychoPy window, the same
    way the EyeLink setup screen does. If this does not respond, the window
    does not have keyboard focus (click on it once)."""
    event.clearEvents()
    while True:
        for s in stims:
            s.draw()
        win.flip()
        el.keep_alive()
        pressed = event.getKeys()
        if "escape" in pressed:
            raise QuitDemo()
        for k in pressed:
            if k in keys:
                return k


def make_path_stim(win):
    """An open line through the gaze samples. BaseShapeStim skips the
    tesselation step of ShapeStim, which keeps long paths fast."""
    kwargs = dict(vertices=[(0, 0), (0, 1)], closeShape=False, lineWidth=3,
                  lineColor="orange", fillColor=None)
    try:
        from psychopy.visual.shape import BaseShapeStim
        return BaseShapeStim(win, **kwargs)
    except Exception:
        return visual.ShapeStim(win, **kwargs)


def calibration_grid(win):
    """The 3x3 grid of HV9 calibration points, in PsychoPy pix coordinates."""
    w, h = win.size
    ax, ay = CALIBRATION_AREA or DEFAULT_CAL_AREA
    xs = (-ax / 2.0 * w, 0, ax / 2.0 * w)
    ys = (ay / 2.0 * h, 0, -ay / 2.0 * h)
    return [(x, y) for y in ys for x in xs]


def list_screens():
    """Screens Windows reports, e.g. ['0: 1920x1080 at (0, 0)', '1: 1920x1080 at (1920, 0)']."""
    try:
        import pyglet
        try:
            display = pyglet.canvas.Display()               # pyglet 1.5 (PsychoPy default)
        except AttributeError:
            display = pyglet.display.get_display()          # pyglet 2.x
        return ["%d: %dx%d at (%d, %d)" % (i, s.width, s.height, s.x, s.y)
                for i, s in enumerate(display.get_screens())]
    except Exception as err:
        print("Could not list screens:", err)
        return []


def ask_session_info():
    """Dialog shown before the fullscreen window opens."""
    allowed = set(ascii_letters + digits + "_")
    screens = list_screens()
    print("Detected screens:", screens or "unknown")
    while True:
        dlg = gui.Dlg(title="EyeLink gaze demo")
        dlg.addText("EDF name: up to 8 characters, letters / numbers / _ only")
        dlg.addField("edf", initial="TEST", label="EDF file name")
        dlg.addField("dummy", initial=False, label="Dummy mode (no tracker, mouse = eye)")
        if screens:
            # put the default screen first so it is pre-selected
            default = min(SCREEN_INDEX, len(screens) - 1)
            choices = [screens[default]] + [s for i, s in enumerate(screens) if i != default]
            dlg.addField("screen", initial=choices[0], choices=choices,
                         label="Participant screen")
        else:
            dlg.addField("screen", initial=SCREEN_INDEX, label="Screen index (0 = main display)")
        data = dlg.show()
        if not dlg.OK:
            core.quit()
            sys.exit()
        edf = str(data["edf"]).strip().split(".")[0] or "TEST"
        if len(edf) > 8 or not set(edf) <= allowed:
            print("Invalid EDF name '%s' - try again." % edf)
            continue
        screen = int(str(data["screen"]).split(":")[0])
        print("Using screen", screen)
        return {"edf": edf, "dummy": bool(data["dummy"]), "screen": screen}


def ask_continue_in_dummy(error):
    dlg = gui.Dlg(title="EyeLink not found")
    dlg.addText("Could not connect to the EyeLink Host PC at %s:" % TRACKER_IP)
    dlg.addText(str(error))
    dlg.addText("Check that the Host PC is on and showing the EyeLink software,\n"
                "and that this computer's tracker network port is 100.1.1.2 / 255.255.255.0.")
    dlg.addText("OK = continue in DUMMY mode (mouse = eye)    Cancel = quit")
    dlg.show()
    return dlg.OK


# =============================================================================
# Demo steps
# =============================================================================
def run_live_gaze(win, kb, el, sample_writer):
    w, h = win.size
    markers = calibration_grid(win)
    marker_stims = [visual.Circle(win, radius=9, pos=p, lineColor="white",
                                  fillColor=None, lineWidth=2) for p in markers]
    path = make_path_stim(win)
    dot = visual.Circle(win, radius=14, fillColor="deepskyblue", lineColor="white", lineWidth=2)
    lost = text_stim(win, "no gaze (blink or eye lost)", pos=(0, h / 2.0 - 50), color="red")
    hud = text_stim(win, "", pos=(0, -h / 2.0 + 70), height=20)

    el.host_draw_crosses(markers)
    el.message("TRIALID 1")
    el.host_status("LIVE GAZE")
    el.start_recording()
    el.message("LIVE_GAZE_START")
    el.message("!V TRIAL_VAR phase live_gaze")

    points = deque()
    full_path = False
    clock = core.Clock()
    last_hud = -1.0
    kb.clearEvents()

    while True:
        el.keep_alive()
        if not el.recording_ok():
            raise RuntimeError("The tracker stopped recording (link lost?).")

        now = clock.getTime()
        g = el.get_gaze()
        if g is not None and g.new:
            points.append((now, g.x, g.y))
            sample_writer.writerow(["live_gaze", "%.4f" % core.getTime(), "%.1f" % g.time,
                                    "%.1f" % g.gx, "%.1f" % g.gy, "%.1f" % g.x,
                                    "%.1f" % g.y, "%.1f" % g.pupil])
        if full_path:
            while len(points) > MAX_PATH_POINTS:
                points.popleft()
        else:
            while points and now - points[0][0] > TRAIL_SECONDS:
                points.popleft()

        # draw
        for m in marker_stims:
            m.draw()
        if len(points) >= 2:
            path.vertices = [(x, y) for _, x, y in points]
            path.draw()
        if g is not None:
            dot.pos = (g.x, g.y)
            dot.draw()
        else:
            lost.draw()
        if now - last_hud > 0.1:   # updating text is slow, so only 10x per second
            last_hud = now
            gaze_txt = ("gaze %4.0f, %4.0f px   pupil %s" %
                        (g.gx, g.gy, "-" if math.isnan(g.pupil) else "%.0f" % g.pupil)
                        if g is not None else "gaze -")
            hud.text = ("%s eye   |   %s   |   showing: %s\n"
                        "P: trail / full path    C: clear    R: recalibrate    "
                        "SPACE: accuracy check    ESC: quit"
                        % (el.eye_name, gaze_txt, "full path" if full_path else "trail"))
        hud.draw()
        win.flip()

        # keys
        pressed = [k.name for k in kb.getKeys(waitRelease=False)]
        if "escape" in pressed:
            raise QuitDemo()
        if "space" in pressed:
            break
        if "c" in pressed:
            points.clear()
            el.message("PATH_CLEARED")
        if "p" in pressed:
            full_path = not full_path
            el.message("SHOW_%s" % ("FULL_PATH" if full_path else "TRAIL"))
        if "r" in pressed:
            el.message("RECALIBRATE")
            el.stop_recording()
            el.calibrate()
            el.host_draw_crosses(markers)
            el.start_recording()
            points.clear()
            kb.clearEvents()

    el.message("LIVE_GAZE_END")
    el.stop_recording()
    el.message("TRIAL_RESULT %d" % pylink.TRIAL_OK)


def run_accuracy_check(win, kb, el, acc_writer, attempt):
    w, h = win.size
    targets = calibration_grid(win)
    random.shuffle(targets)
    outer = visual.Circle(win, radius=14, fillColor="white", lineColor="white")
    inner = visual.Circle(win, radius=4, fillColor="black", lineColor="black")

    el.host_draw_crosses(targets)
    el.message("TRIALID %d" % (attempt + 1))
    el.host_status("ACCURACY CHECK %d" % attempt)
    el.start_recording()
    el.message("ACCURACY_CHECK_START %d" % attempt)
    el.message("!V TRIAL_VAR phase accuracy_check")

    # drop keys left over from the setup screen (ESC/O used to exit it)
    kb.clearEvents()
    results = []
    for i, (tx, ty) in enumerate(targets, start=1):
        outer.pos = inner.pos = (tx, ty)
        samples = []
        clock = core.Clock()
        onset_sent = False
        while clock.getTime() < ACC_SETTLE_S + ACC_COLLECT_S:
            outer.draw()
            inner.draw()
            win.flip()
            if not onset_sent:
                clock.reset()
                gx, gy = el.psy_to_el(tx, ty)
                el.message("TARGET_ON %d %d %d" % (i, gx, gy))
                onset_sent = True
            el.keep_alive()
            if not el.recording_ok():
                raise RuntimeError("The tracker stopped recording (link lost?).")
            g = el.get_gaze()
            if g is not None and g.new and clock.getTime() >= ACC_SETTLE_S:
                samples.append((g.x, g.y))
            if "escape" in [k.name for k in kb.getKeys(waitRelease=False)]:
                raise QuitDemo()
        el.message("TARGET_OFF %d" % i)

        r = {"target": (tx, ty), "gaze": None, "err_px": float("nan"),
             "err_deg": float("nan"), "n": len(samples)}
        if samples:
            mx = statistics.median(s[0] for s in samples)
            my = statistics.median(s[1] for s in samples)
            r["gaze"] = (mx, my)
            r["err_px"] = math.hypot(mx - tx, my - ty)
            r["err_deg"] = pix_to_deg(r["err_px"], w)
        results.append(r)
        acc_writer.writerow([attempt, i, "%.1f" % tx, "%.1f" % ty,
                             "" if r["gaze"] is None else "%.1f" % r["gaze"][0],
                             "" if r["gaze"] is None else "%.1f" % r["gaze"][1],
                             "%.1f" % r["err_px"], "%.3f" % r["err_deg"], r["n"]])

    valid = [r["err_deg"] for r in results if r["gaze"] is not None]
    if valid:
        el.message("ACCURACY_RESULT mean %.2f max %.2f deg" % (statistics.mean(valid), max(valid)))
    el.message("ACCURACY_CHECK_END %d" % attempt)
    el.stop_recording()
    el.message("TRIAL_RESULT %d" % pylink.TRIAL_OK)
    return results


def show_accuracy_summary(win, kb, el, results):
    h = win.size[1]
    stims = []
    for r in results:
        stims.append(visual.Circle(win, radius=12, pos=r["target"], lineColor="white",
                                   fillColor=None, lineWidth=2))
        if r["gaze"] is None:
            stims.append(text_stim(win, "no data", pos=(r["target"][0], r["target"][1] - 30),
                                   height=18, color="red"))
            continue
        e = r["err_deg"]
        col = "lime" if e < GOOD_DEG else ("gold" if e < OK_DEG else "red")
        stims.append(visual.Line(win, start=r["target"], end=r["gaze"], lineColor=col, lineWidth=2))
        stims.append(visual.Circle(win, radius=7, pos=r["gaze"], fillColor=col, lineColor=col))
        stims.append(text_stim(win, "%.2f°" % e, pos=(r["target"][0], r["target"][1] - 32),
                               height=18, color=col))

    valid = [r["err_deg"] for r in results if r["gaze"] is not None]
    if valid:
        mean_e, max_e = statistics.mean(valid), max(valid)
        if mean_e < GOOD_DEG and max_e < OK_DEG:
            verdict, col = "GOOD", "lime"
        elif mean_e < OK_DEG:
            verdict, col = "FAIR - consider recalibrating", "gold"
        else:
            verdict, col = "POOR - recalibrate", "red"
        head = "Mean error %.2f°   max %.2f°   ->  %s" % (mean_e, max_e, verdict)
        print("Accuracy check: " + head)
    else:
        head, col = "No gaze data recorded - check the camera image and recalibrate", "red"
    stims.append(text_stim(win, head, pos=(0, h / 2.0 - 45), height=28, color=col))
    stims.append(text_stim(win, "white circle = target, dot = where the eye was "
                                "(degrees assume %.0f cm wide screen at %.1f cm)\n"
                                "R: recalibrate and repeat     SPACE: finish     ESC: quit"
                                % (SCREEN_WIDTH_CM, VIEW_DISTANCE_CM),
                           pos=(0, -h / 2.0 + 60), height=20))
    return wait_for_keys(win, kb, el, stims, keys=("space", "r"))


# =============================================================================
# Main
# =============================================================================
def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)
    logging.console.setLevel(logging.CRITICAL)

    info = ask_session_info()
    session_id = info["edf"] + time.strftime("_%Y_%m_%d_%H_%M")
    session_folder = os.path.join("results", session_id)
    os.makedirs(session_folder, exist_ok=True)

    # --- connect (falls back to dummy mode if the tracker is not reachable) ---
    el = EyeLinkSession(info["edf"], info["dummy"], session_folder, session_id)
    try:
        el.connect()
    except RuntimeError as err:
        print("ERROR:", err)
        if info["dummy"] or not ask_continue_in_dummy(err):
            core.quit()
            sys.exit()
        el = EyeLinkSession(info["edf"], True, session_folder, session_id)
        el.connect()

    # --- window ---
    mon = monitors.Monitor("eyelinkDemo", width=SCREEN_WIDTH_CM, distance=VIEW_DISTANCE_CM)
    win_args = dict(fullscr=FULL_SCREEN, screen=info["screen"], monitor=mon, units="pix",
                    color=rgb255(BACKGROUND_COLOR_255), colorSpace="rgb", winType="pyglet")
    if not FULL_SCREEN:
        win_args["size"] = WINDOW_SIZE
    win = visual.Window(**win_args)
    try:
        # give the window keyboard focus: the EyeLink setup screen reads keys
        # through it (matters when it opens on a second screen)
        win.winHandle.activate()
    except Exception:
        pass
    win.mouseVisible = False
    kb = keyboard.Keyboard()

    samples_file = open(os.path.join(session_folder, session_id + "_gaze_samples.csv"),
                        "w", newline="")
    acc_file = open(os.path.join(session_folder, session_id + "_accuracy_check.csv"),
                    "w", newline="")
    sample_writer = csv.writer(samples_file)
    sample_writer.writerow(["phase", "psychopy_time_s", "tracker_time_ms",
                            "gaze_x_eyelink_px", "gaze_y_eyelink_px",
                            "gaze_x_psychopy_px", "gaze_y_psychopy_px", "pupil"])
    acc_writer = csv.writer(acc_file)
    acc_writer.writerow(["attempt", "target_n", "target_x_psychopy_px", "target_y_psychopy_px",
                         "gaze_x_psychopy_px", "gaze_y_psychopy_px",
                         "error_px", "error_deg", "n_samples"])

    try:
        el.attach_window(win)

        intro = ("EyeLink gaze demo\n\n"
                 "1.  Camera setup and calibration\n"
                 "2.  Live gaze: see where you look and the path your eye takes\n"
                 "3.  Accuracy check: 9 dots, error in degrees\n\n"
                 "ESC stops at any time (the data is still saved).\n\n"
                 "Press SPACE to begin.")
        if el.dummy:
            intro += "\n\nDUMMY MODE: no tracker, move the mouse to play the eye."
        wait_for_keys(win, kb, el, [text_stim(win, intro)])

        if not el.dummy:
            setup_txt = ("Camera setup (keys on this keyboard):\n\n"
                         "ENTER  show / hide the camera image\n"
                         "C  calibrate        V  validate\n"
                         "ESC or O  leave setup when calibration looks good\n\n"
                         "Press SPACE to open the setup screen.\n\n"
                         "If SPACE does nothing here, click once on this screen:\n"
                         "the window needs keyboard focus for the setup keys to work.")
            # read SPACE the same way the setup screen reads keys, so a focus
            # problem shows up here instead of inside the setup screen
            wait_for_window_keys(win, el, [text_stim(win, setup_txt)])
            el.calibrate()

        run_live_gaze(win, kb, el, sample_writer)

        wait_for_keys(win, kb, el, [text_stim(
            win, "Accuracy check\n\nLook at the centre of each dot until it moves.\n\n"
                 "Press SPACE to start.")])
        attempt = 1
        while True:
            results = run_accuracy_check(win, kb, el, acc_writer, attempt)
            if show_accuracy_summary(win, kb, el, results) == "r":
                el.calibrate()
                attempt += 1
            else:
                break

    except QuitDemo:
        print("Stopped with ESC.")
    except Exception:
        traceback.print_exc()
    finally:
        try:
            text_stim(win, "Saving data, please wait...").draw()
            win.flip()
        except Exception:
            pass
        el.close()
        samples_file.close()
        acc_file.close()
        print("Session files are in", os.path.abspath(session_folder))
        win.close()
        core.quit()


if __name__ == "__main__":
    main()
