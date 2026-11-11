"""EyeLink eye tracking for the masked priming experiment.

Everything that talks to the tracker lives in :class:`EyeTracker`. It is the
``EyeLinkSession`` class of the lab's tested starter script
(``experiments/psychopy/eyetracker_demo_scripts/meg_stimulus_computer_tested/
eyelink_gaze_demo.py``) adapted to this experiment: same connection, data
filters, monocular tracking, calibration type and area, saccade thresholds
and calibration graphics. The values are in ``mp_config.EYETRACKER``.

What is different from the starter script
-----------------------------------------
* Once the run has started nothing here raises: a tracker that stops
  recording or a lost link is logged and the MEG run goes on.
* The window of the experiment works in 'height' units. The EyeLink
  calibration graphics switch the window to 'pix' and leave it there, so the
  units are put back after the graphics are created and after every visit of
  the set-up screen. Their on-screen help texts are switched off again too.
* The set-up screen reads the same keyboard buffer as the experiment. Its
  record of keys "still held down" is reset before each visit, so the key
  that closed the previous visit is not ignored the next time.
* :meth:`EyeTracker.finish` closes the EDF on the Host PC, copies it under a
  short temporary name, checks that the copy exists and is not empty, gives
  it its final name and reports what happened.

``pylink`` and ``EyeLinkCoreGraphicsPsychoPy`` (PsychoPy's EyeLink plugin)
are imported only when eye tracking is switched on, so the experiment still
runs without them when it is off.
"""

import importlib.util
import os

from mp_hardware import HardwareError


def rgb255(color):
    """0-255 colour -> PsychoPy's -1..1 rgb."""
    return [c / 127.5 - 1.0 for c in color]


def clean(value, limit=60, blanks="_"):
    """Text that is safe inside an EyeLink message or command: plain ASCII,
    no quotes, blanks replaced by ``blanks``."""
    text = "" if value is None else str(value)
    text = text.encode("ascii", "replace").decode("ascii")
    text = blanks.join(text.replace("'", "").replace('"', "").split())
    return text[:limit] if text else "n/a"


class EyeTracker:
    """One EyeLink recording: ``connect`` -> ``attach_window`` ->
    ``calibrate`` -> ``start_recording`` / ``message`` / ``stop_recording``
    -> ``finish``. ``dummy=True`` uses pylink's dummy tracker: every call is
    accepted, there is no set-up screen and no EDF."""

    def __init__(self, settings, dummy=False, log=print):
        self.cfg = dict(settings)    # mp_config.EYETRACKER
        self.dummy = bool(dummy)
        self.log = log
        self.pylink = None           # the pylink module, imported in connect()
        self.tracker = None          # the link to the Host PC (None = not connected)
        self.genv = None             # the calibration graphics drawn in our window
        self.win = None              # the PsychoPy window of the experiment
        self.win_units = None        # the units of that window, to put them back
        self.version = 0             # EyeLink software version (a number: 4 for 4.594)
        self.version_string = "dummy mode (no tracker)" if self.dummy else None
        self.host_file = None        # name of the EDF on the Host PC
        self.file_open = False       # an EDF is open on the Host PC
        self.eye_name = None         # the eye the tracker reports: LEFT / RIGHT / BINOCULAR
        self.recording = False
        self.calibrations = []       # one dict per visit of the set-up screen
        self.failed_messages = 0     # messages the tracker did not take (lost link)
        self.result = None           # what finish() did

    # ---- connect, open the EDF, send the settings -----------------------
    def connect(self, name, note=""):
        """Open the link to the Host PC, open ``name``.EDF on it (``name``: at
        most 8 letters / digits / _) and send the recording settings.

        Raises :class:`mp_hardware.HardwareError`, with a text meant for the
        experimenter, when the libraries are missing or the tracker does not
        answer."""
        cfg = self.cfg
        # 1. the two libraries
        try:
            import pylink
        except Exception as exc:   # noqa: BLE001
            raise HardwareError(
                "eyetracker",
                "The EyeLink library (pylink) cannot be imported in this Python: %s\n"
                "Install PsychoPy's EyeLink plugin (psychopy-eyelink), or run without "
                "the eye tracker." % exc)
        self.pylink = pylink
        if not self.dummy and importlib.util.find_spec("EyeLinkCoreGraphicsPsychoPy") is None:
            raise HardwareError(
                "eyetracker",
                "EyeLinkCoreGraphicsPsychoPy (the calibration screen) is not installed in "
                "this Python.\nInstall PsychoPy's EyeLink plugin (psychopy-eyelink), or run "
                "without the eye tracker.")
        # 2. the link to the Host PC
        try:
            # pylink.EyeLink(None) gives the dummy tracker
            self.tracker = pylink.EyeLink(None if self.dummy else cfg["tracker_ip"])
        except Exception as exc:   # noqa: BLE001
            self.tracker = None
            raise HardwareError(
                "eyetracker",
                "Could not connect to the EyeLink Host PC at %s: %s\n"
                "Check that the Host PC is on and showing the EyeLink software, and that "
                "this computer's tracker network port is 100.1.1.2 / 255.255.255.0."
                % (cfg["tracker_ip"], exc))
        tracker = self.tracker
        # 3. the data file on the Host PC
        self.host_file = name + ".EDF"
        try:
            tracker.openDataFile(self.host_file)
        except Exception as exc:   # noqa: BLE001
            self._close_link()
            raise HardwareError(
                "eyetracker",
                "The EyeLink Host PC could not open the data file %s: %s"
                % (self.host_file, exc))
        self.file_open = True
        tracker.sendCommand("add_file_preamble_text 'RECORDED BY %s'" % clean(note or "masked-priming"))
        tracker.setOfflineMode()            # change settings only while offline

        # 4. the recording settings
        # monocular tracking must be set before calibration (filters alone are not enough)
        eye = cfg["tracked_eye"]
        if eye:
            for cmd in ("binocular_enabled = NO", "active_eye = %s" % eye):
                status = tracker.sendCommand(cmd)
                if status:
                    self.log("WARNING: the tracker rejected '%s' (status %s)" % (cmd, status))

        if not self.dummy:
            try:
                self.version_string = tracker.getTrackerVersionString()
                self.version = int(self.version_string.split()[-1].split(".")[0])
            except Exception as exc:   # noqa: BLE001
                self.log("WARNING: could not read the tracker version (%s)" % exc)

        # what to save in the EDF and what to send over the link
        eyes = eye or "LEFT,RIGHT"
        file_events = eyes + ",FIXATION,SACCADE,BLINK,MESSAGE,BUTTON,INPUT"
        link_events = eyes + ",FIXATION,SACCADE,BLINK,BUTTON,FIXUPDATE,INPUT"
        if self.version > 3:
            file_samples = eyes + ",GAZE,HREF,RAW,AREA,HTARGET,GAZERES,BUTTON,STATUS,INPUT"
            link_samples = eyes + ",GAZE,GAZERES,AREA,HTARGET,STATUS,INPUT"
        else:
            file_samples = eyes + ",GAZE,HREF,PUPIL,AREA,GAZERES,BUTTON,STATUS,INPUT"
            link_samples = eyes + ",GAZE,GAZERES,AREA,STATUS,INPUT"
        tracker.sendCommand("file_event_filter = %s" % file_events)
        tracker.sendCommand("file_sample_data = %s" % file_samples)
        tracker.sendCommand("link_event_filter = %s" % link_events)
        tracker.sendCommand("link_sample_data = %s" % link_samples)

        tracker.sendCommand("calibration_type = %s" % cfg["calibration_type"])
        if cfg["calibration_area"]:
            area = tuple(cfg["calibration_area"])
            tracker.sendCommand("calibration_area_proportion = %.2f %.2f" % area)
            tracker.sendCommand("validation_area_proportion = %.2f %.2f" % area)
        tracker.sendCommand("saccade_velocity_threshold = %d" % cfg["saccade_velocity_threshold"])
        tracker.sendCommand("saccade_acceleration_threshold = %d"
                            % cfg["saccade_acceleration_threshold"])
        if cfg["sample_rate"] and self.version > 2:
            tracker.sendCommand("sample_rate %d" % cfg["sample_rate"])
        # gamepad / button box on the Host PC can accept calibration targets
        tracker.sendCommand("button_function 5 'accept_target_fixation'")
        self.log("Eye tracker: %s, data file %s on the Host PC."
                 % (self.version_string or "connected", self.host_file))

    # ---- tell the tracker about the window, hook up the calibration ------
    def attach_window(self, win):
        """Give the tracker the size of the screen and let its set-up screen
        (camera image, calibration targets) draw in the window of the
        experiment."""
        self.win = win
        self.win_units = win.units
        w, h = [int(v) for v in win.size]
        self.tracker.sendCommand("screen_pixel_coords = 0 0 %d %d" % (w - 1, h - 1))
        self.tracker.sendMessage("DISPLAY_COORDS 0 0 %d %d" % (w - 1, h - 1))
        if self.dummy:
            return
        from EyeLinkCoreGraphicsPsychoPy import EyeLinkCoreGraphicsPsychoPy
        self.genv = EyeLinkCoreGraphicsPsychoPy(self.tracker, win)
        self.log(str(self.genv))
        # target colour on the background of the experiment
        self.genv.setCalibrationColors(rgb255(self.cfg["target_color_255"]), win.color)
        self.genv.setTargetType("circle")
        self.genv.setTargetSize(max(8, int(round(w * self.cfg["target_size_pct"] / 100.0))))
        self.genv.setCalibrationSounds("", "", "")
        self.pylink.openGraphicsEx(self.genv)   # the calibration now draws in our window
        self._restore_window()

    def _restore_window(self):
        """Undo what the calibration graphics leave behind in the window."""
        win = self.win
        if win is None:
            return
        if self.win_units and win.units != self.win_units:
            win.units = self.win_units
        # the help texts of the set-up screen draw themselves on every frame
        # (autoDraw): switch that off, or they would cover the experiment
        for name in ("_calibInst", "_title", "_msgMouseSim", "_camImgRect"):
            stim = getattr(self.genv, name, None)
            if stim is not None and getattr(stim, "autoDraw", False):
                stim.autoDraw = False
        win.mouseVisible = False

    def _reset_setup_keys(self):
        """Forget the keys the set-up screen believes are still held down."""
        names = getattr(self.genv, "_keyPressNameList", None)
        if isinstance(names, list):
            del names[:]
        modifiers = getattr(self.genv, "_modifiers", None)
        if isinstance(modifiers, dict):
            for key in modifiers:
                modifiers[key] = False

    # ---- camera set-up, calibration, validation --------------------------
    def calibrate(self, reason=""):
        """Open the EyeLink set-up screen (ENTER camera image, C calibrate,
        V validate). Returns when the experimenter leaves it (O or ESC) with a
        record ``{'reason', 'result'}``."""
        record = {"reason": reason, "result": None}
        self.calibrations.append(record)
        if self.dummy:
            record["result"] = "dummy mode: no set-up screen"
            return record
        tracker = self.tracker
        self.recording = False
        try:
            tracker.setOfflineMode()
            self._reset_setup_keys()
            try:
                tracker.doTrackerSetup()
            except RuntimeError as err:
                self.log("ERROR during the eye tracker set-up: %s" % err)
                record["result"] = "error: %s" % err
                tracker.exitCalibration()
        except Exception as exc:   # noqa: BLE001
            self.log("ERROR: the eye tracker set-up failed: %s" % exc)
            record["result"] = "error: %s" % exc
        finally:
            self._restore_window()
        if record["result"] is None:
            try:
                text = str(tracker.getCalibrationMessage() or "").strip()
            except Exception:   # noqa: BLE001
                text = ""
            record["result"] = text or "closed (no calibration message)"
        self.message("EYETRACKER_SETUP_END")
        return record

    # ---- recording --------------------------------------------------------
    def start_recording(self, status=""):
        """Start recording samples and events (to the file and over the
        link). Returns True when the tracker records afterwards."""
        tracker = self.tracker
        if tracker is None:
            return False
        try:
            tracker.setOfflineMode()
            if status:
                tracker.sendCommand("record_status_message '%s'" % clean(status, blanks=" "))
            if self.win is not None:        # a cross at the place of the words, on the Host PC
                w, h = [int(v) for v in self.win.size]
                tracker.sendCommand("clear_screen 0")
                tracker.sendCommand("draw_cross %d %d 15" % (w // 2, h // 2))
            # samples to file, events to file, samples over link, events over link
            tracker.startRecording(1, 1, 1, 1)
            self.pylink.pumpDelay(100)      # let a few samples arrive
            self.recording = True
            if not self.dummy:
                self.recording = tracker.isRecording() == self.pylink.TRIAL_OK
                eye = tracker.eyeAvailable()    # 0 left, 1 right, 2 binocular
                if eye == 1:
                    self.eye_name = "RIGHT"
                    tracker.sendMessage("EYE_USED 1 RIGHT")
                elif eye in (0, 2):
                    self.eye_name = "LEFT" if eye == 0 else "BINOCULAR"
                    tracker.sendMessage("EYE_USED 0 LEFT")
                else:
                    self.log("WARNING: the tracker does not say which eye it is tracking.")
        except Exception as exc:   # noqa: BLE001
            self.recording = False
            self.log("WARNING: the eye tracker did not start recording: %s" % exc)
        return self.recording

    def stop_recording(self):
        """Stop recording (the EDF stays open). Never raises."""
        tracker = self.tracker
        if tracker is None:
            return
        try:
            if tracker.isRecording() == self.pylink.TRIAL_OK:
                self.pylink.pumpDelay(100)  # catch the last events
                tracker.stopRecording()
        except Exception as exc:   # noqa: BLE001
            self.log("WARNING: stopping the eye tracker recording failed: %s" % exc)
        self.recording = False

    def is_recording(self):
        """True when the tracker says it is recording right now."""
        if self.tracker is None:
            return False
        if self.dummy:
            return self.recording
        try:
            return self.tracker.isRecording() == self.pylink.TRIAL_OK
        except Exception:   # noqa: BLE001
            return False

    # ---- messages (the event markers of the EDF) ---------------------------
    def message(self, text):
        """Write a time-stamped message into the EDF. Never raises."""
        if self.tracker is None:
            return
        try:
            self.tracker.sendMessage(text)
        except Exception as exc:   # noqa: BLE001
            self.failed_messages += 1
            if self.failed_messages in (1, 10, 100, 1000):      # warn, but do not fill the console
                self.log("WARNING: eye tracker message not sent (%d so far): %s"
                         % (self.failed_messages, exc))

    def send_batch(self, texts):
        """Several messages in a row, with a short pause every five so that
        the Host PC does not drop any."""
        for i, text in enumerate(texts):
            self.message(text)
            if i % 5 == 4 and self.pylink is not None:
                self.pylink.msecDelay(1)

    # ---- shutdown: close the EDF and copy it to this computer ---------------
    def _close_link(self):
        """Close the link to the Host PC. Never raises."""
        try:
            if self.tracker is not None:
                self.tracker.close()
        except Exception:   # noqa: BLE001
            pass
        self.tracker = None

    def finish(self, local_path=None):
        """Stop recording, close the EDF on the Host PC, copy it to
        ``local_path`` and close the link. Never raises. Returns (and keeps in
        ``self.result``) ``{'host_file', 'local_file', 'bytes', 'transferred',
        'note'}``; the file stays on the Host PC as well."""
        result = {"host_file": self.host_file, "local_file": None, "bytes": None,
                  "transferred": False, "note": None}
        self.result = result
        tracker = self.tracker
        if tracker is None:
            result["note"] = "the tracker was not connected"
            return result
        try:
            self.stop_recording()
            tracker.setOfflineMode()
            tracker.sendCommand("clear_screen 0")
            self.pylink.msecDelay(500)       # give the Host PC time to write the last data
            if not self.file_open:
                result["note"] = "no data file was open"
            else:
                tracker.closeDataFile()
                self.file_open = False
                if self.dummy:
                    result["note"] = "dummy mode: no EDF is recorded"
                elif not local_path:
                    result["note"] = "the run did not start: nothing to copy"
                else:
                    self._receive(local_path, result)
        except Exception as exc:   # noqa: BLE001
            result["note"] = "%s: %s" % (type(exc).__name__, exc)
        finally:
            self._close_link()
        return result

    def _receive(self, local_path, result):
        """Copy the EDF from the Host PC: first under a short name next to its
        final place, then, once it is there and not empty, under its name."""
        folder = os.path.dirname(os.path.abspath(local_path))
        os.makedirs(folder, exist_ok=True)
        final = os.path.abspath(local_path)
        root, ext = os.path.splitext(final)
        n = 1
        while os.path.exists(final):            # never overwrite a recording
            n += 1
            final = "%s_%d%s" % (root, n, ext)
        temp = os.path.join(folder, self.host_file)
        try:                                     # a short relative path for the EyeLink library
            short = os.path.relpath(temp)
            if len(short) < len(temp):
                temp = short
        except ValueError:                       # another drive: keep the full path
            pass
        try:
            self.tracker.receiveDataFile(self.host_file, temp, 6)
        except TypeError:                        # older pylink takes two arguments
            self.tracker.receiveDataFile(self.host_file, temp)
        size = os.path.getsize(temp) if os.path.isfile(temp) else 0
        if size <= 0:
            if os.path.isfile(temp):
                os.remove(temp)
            result["note"] = "the copy of %s is missing or empty" % self.host_file
            return
        try:
            os.replace(temp, final)
        except OSError as exc:
            final = os.path.abspath(temp)
            result["note"] = "copied, but could not be renamed (%s)" % exc
        result.update({"local_file": final, "bytes": size, "transferred": True})
