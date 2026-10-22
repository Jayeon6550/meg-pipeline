"""
Drive MEG160's CALM noise reduction the way a person does it in the program.

MEG160 (``offlineMeg160E.exe``, the KIT/Yokogawa MEG Laboratory software)
has no command line, macro or automation call that runs the noise reduction
(see ``meg160/README.md``), so this module operates the program's own
windows: it opens a recording, runs **Edit > Noise Reduction** with the
values MEG160 pre-fills (or the overrides given), confirms the time
estimate, and saves the result with **File > Save As** ("with Data Part").

Everything is done with Windows messages sent to MEG160's windows (no mouse
or keyboard input), so the computer can be used while it runs. A message box
MEG160 shows that is not part of this sequence (an error or a warning) stops
the run with its text in the error. Windows only; no extra package needed.

Used by ``0-kit_meg160_calm_noise_reduction.py``.
"""
from __future__ import annotations

import ctypes
import hashlib
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable

# ---------------------------------------------------------------------------
# MEG160 identifiers (read from offlineMeg160E.exe, see meg160/README.md)
# ---------------------------------------------------------------------------
EXE_NAME = "offlineMeg160E.exe"
MEG160_HOME = Path(r"C:\Meg160")  # fixed inside the executable
NOISE_REDUCT_TXT = MEG160_HOME / "TempFiles" / "NoiseReduct.txt"
DENOISE_CONFIG = MEG160_HOME / "AppInfo" / "DenoiseConfig.txt"
MEG160_PROGRAMS = ("offlineMeg160E.exe", "offlineMeg160.exe", "Meg160E(USB).exe", "Meg160(USB).exe")

CMD_NOISE_REDUCTION = 34263      # Edit > Noise Reduction (&R)
CMD_SAVE_AS = 57604              # File > Save As (&A)...

DLG_NOISE_REDUCTION = "Noise Reduction"
DLG_SAVE_AS = "Save As"
MAIN_TITLE_PREFIX = "MegLaboratory"

# Noise Reduction dialog
ID_EXECUTE, ID_CANCEL = 1, 2
ID_REF_CHANNELS = 2184           # ComboBox, e.g. "208,209,210"
ID_START_MS = 2206               # ComboBox, Start Time[ms]
ID_END_MS = 2186                 # ComboBox, End Time[ms]
ID_FIXED_RANGE, ID_MOVING_RANGE = 2192, 2198
ID_MOVING_WIDTH = 2208
ID_MEG_CHANNEL, ID_SELECTED_CHANNEL = 2182, 2204
ID_ENV_NOISE, ID_SENSOR_NOISE = 3660, 3341
ID_CALM, ID_TSPCA = 3662, 3663
ID_COMBO_EDIT = 1001             # the edit box inside each ComboBox
# Message boxes
ID_OK, ID_YES, ID_NO = 1, 6, 7
MESSAGE_BOX_BUTTONS = {1, 2, 3, 4, 5, 6, 7, 10, 11}
# Save As dialog
ID_FILE_NAME = 1152
ID_FILE_TYPE = 1136
ID_WITH_DATA_PART = 3638         # in the dialog's custom template (a nested #32770)
ID_SAVE = 1

# ---------------------------------------------------------------------------
# Win32 through ctypes
# ---------------------------------------------------------------------------
WM_NULL, WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH = 0x0000, 0x000C, 0x000D, 0x000E
WM_CLOSE, WM_COMMAND = 0x0010, 0x0111
BM_GETCHECK, BM_CLICK = 0x00F0, 0x00F5
CB_SETCURSEL = 0x014E
SMTO_ABORTIFHUNG = 0x0002

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_EnumProc, wintypes.LPARAM]
    _user32.EnumChildWindows.argtypes = [wintypes.HWND, _EnumProc, wintypes.LPARAM]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetDlgCtrlID.argtypes = [wintypes.HWND]
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
    ]
    _user32.SendMessageTimeoutW.restype = ctypes.c_size_t
else:  # importable elsewhere (docs, tests); running needs Windows
    _user32 = None


class Meg160Error(RuntimeError):
    """MEG160 did not complete the sequence; the message says where and why."""


def _require_windows():
    if _user32 is None:
        raise Meg160Error("MEG160 runs on Windows only; stage 0 cannot run on this system")


def _send(hwnd, msg, wparam=0, lparam=0, timeout_ms=5000):
    """SendMessageTimeout; returns (answered, result)."""
    result = ctypes.c_size_t(0)
    ok = _user32.SendMessageTimeoutW(hwnd, msg, wparam, lparam, SMTO_ABORTIFHUNG, timeout_ms, ctypes.byref(result))
    return bool(ok), result.value


def _post(hwnd, msg, wparam=0, lparam=0):
    if not _user32.PostMessageW(hwnd, msg, wparam, lparam):
        raise Meg160Error(f"PostMessage {msg:#x} to window {hwnd} failed (error {ctypes.get_last_error()})")


def _class_name(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _text(hwnd, timeout_ms=2000) -> str:
    """Window or control text through WM_GETTEXT (marshalled across processes)."""
    ok, length = _send(hwnd, WM_GETTEXTLENGTH, timeout_ms=timeout_ms)
    if not ok:
        return ""
    buf = ctypes.create_unicode_buffer(int(length) + 2)
    _send(hwnd, WM_GETTEXT, int(length) + 1, ctypes.cast(buf, ctypes.c_void_p).value, timeout_ms=timeout_ms)
    return buf.value


def _set_text(hwnd, value: str):
    buf = ctypes.create_unicode_buffer(value)
    ok, _ = _send(hwnd, WM_SETTEXT, 0, ctypes.cast(buf, ctypes.c_void_p).value)
    if not ok:
        raise Meg160Error("MEG160 did not accept text input (window not responding)")


def _top_windows(pid: int) -> list:
    """Visible top-level windows of a process."""
    found = []

    def callback(hwnd, _lparam):
        owner = wintypes.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    _user32.EnumWindows(_EnumProc(callback), 0)
    return found


def _descendants(hwnd) -> list:
    found = []

    def callback(child, _lparam):
        found.append(child)
        return True

    _user32.EnumChildWindows(hwnd, _EnumProc(callback), 0)
    return found


def _control(dialog, control_id: int, class_name: str | None = None):
    """Control with this ID (and class): a direct child first, else any nested one."""
    matches = [c for c in _descendants(dialog)
               if _user32.GetDlgCtrlID(c) == control_id and (class_name is None or _class_name(c) == class_name)]
    direct = [c for c in matches if _user32.GetParent(c) == dialog]
    if direct or matches:
        return (direct or matches)[0]
    raise Meg160Error(f"control {control_id} not found in the MEG160 dialog '{_text(dialog)}'")


def _checked(button) -> bool:
    return _send(button, BM_GETCHECK)[1] == 1


def _click(button):
    """Click a button and wait for the dialog to handle it."""
    ok, _ = _send(button, BM_CLICK, timeout_ms=10000)
    if not ok:
        raise Meg160Error("MEG160 did not respond to a button click")


def _click_later(button):
    """Click without waiting: for buttons that start long work or close a modal dialog."""
    _post(button, BM_CLICK)


def _dialog_texts(dialog) -> list[str]:
    return [t for t in (_text(c) for c in _descendants(dialog) if _class_name(c) == "Static") if t.strip()]


def _is_message_box(dialog) -> bool:
    """A Windows message box: a text, the standard buttons, nothing else.

    MEG160's start-up splash (a picture with a button, no text) is not one."""
    children = _descendants(dialog)
    classes = {_class_name(c) for c in children}
    if not classes or classes - {"Static", "Button"}:
        return False
    buttons = {_user32.GetDlgCtrlID(c) for c in children if _class_name(c) == "Button"}
    return bool(buttons) and buttons <= MESSAGE_BOX_BUTTONS and bool(_dialog_texts(dialog))


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
@dataclass
class CalmParameters:
    """What the Noise Reduction dialog held when Execute was pressed."""
    method: str = ""                 # CALM | TSPCA
    environmental_noise: bool = False
    sensor_noise: bool = False
    channels: str = ""               # "MEG Channel" | "Selected Channel"
    reference_channels: str = ""
    start_ms: str = ""
    end_ms: str = ""
    range: str = ""                  # fixed | moving
    moving_width_ms: str = ""
    prefilled: dict = field(default_factory=dict)   # the same, as MEG160 opened the dialog
    overridden: list = field(default_factory=list)  # settings changed from the pre-filled values

    def signature(self) -> str:
        """The settings that change the result, as one comparable string."""
        width = f", width {self.moving_width_ms} ms" if self.range == "moving" else ""
        return (f"{self.method} env={self.environmental_noise} sensor={self.sensor_noise} {self.channels}; "
                f"refs {self.reference_channels}; {self.range} {self.start_ms}-{self.end_ms} ms{width}")

    def consistency_key(self) -> str:
        """The settings that should be equal across recordings. MEG160 pre-fills
        the time range with the length of each recording, so a time range left
        as pre-filled is compared as 'whole recording', not by its numbers."""
        times = ("pre-filled range" if not {"start_ms", "end_ms"} & set(self.overridden)
                 else f"{self.start_ms}-{self.end_ms} ms")
        width = f", width {self.moving_width_ms} ms" if self.range == "moving" else ""
        return (f"{self.method} env={self.environmental_noise} sensor={self.sensor_noise} {self.channels}; "
                f"refs {self.reference_channels}; {self.range} {times}{width}")


@dataclass
class CalmRun:
    parameters: CalmParameters
    estimate_message: str = ""
    weights_text: str = ""           # C:\Meg160\TempFiles\NoiseReduct.txt after the run
    seconds_open: float = 0.0
    seconds_noise_reduction: float = 0.0
    seconds_save: float = 0.0
    warnings: list = field(default_factory=list)

    def as_dict(self) -> dict:
        record = asdict(self)
        record.pop("weights_text", None)
        return record


# ---------------------------------------------------------------------------
# One recording
# ---------------------------------------------------------------------------
class Meg160Calm:
    """Run CALM on one ``.con`` in MEG160 and save it under a new name.

    ``overrides`` may set ``reference_channels`` (``"208,209,210"`` or a list),
    ``start_ms``, ``end_ms``, ``range`` (``fixed``/``moving``) and
    ``moving_width_ms``; a missing or ``None`` value keeps what MEG160
    pre-fills. The method is always CALM on the environmental noise of the
    MEG channels.
    """

    def __init__(self, exe: str | Path, *, overrides: dict | None = None,
                 open_timeout_s: float = 900, noise_reduction_timeout_s: float = 7200,
                 save_timeout_s: float = 1800, log: Callable[[str], None] = print):
        _require_windows()
        self.exe = Path(exe)
        self.overrides = {k: v for k, v in (overrides or {}).items() if v not in (None, "", [])}
        self.open_timeout_s = float(open_timeout_s)
        self.nr_timeout_s = float(noise_reduction_timeout_s)
        self.save_timeout_s = float(save_timeout_s)
        self.log = log
        self.process: subprocess.Popen | None = None
        self._seen_windows: set = set()

    # -- process ----------------------------------------------------------
    @property
    def pid(self) -> int:
        return self.process.pid

    def _alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def _main_window(self):
        for hwnd in _top_windows(self.pid):
            if _class_name(hwnd).startswith("Afx:") and _text(hwnd).startswith(MAIN_TITLE_PREFIX):
                return hwnd
        return None

    def _dialogs(self) -> list:
        return [h for h in _top_windows(self.pid) if _class_name(h) == "#32770"]

    def _responsive(self, hwnd) -> bool:
        return _send(hwnd, WM_NULL, timeout_ms=1500)[0]

    def _check_windows(self, allowed_titles=(), expected_box=None):
        """Fail on an unexpected message box (dismissed first); log other new windows.

        A message box whose text contains ``expected_box`` is left for the caller."""
        for dialog in self._dialogs():
            title = _text(dialog)
            if title in allowed_titles:
                continue
            if expected_box and any(expected_box in t for t in _dialog_texts(dialog)):
                continue
            if not _is_message_box(dialog):
                if (dialog, title) not in self._seen_windows:
                    self._seen_windows.add((dialog, title))
                    self.log(f"  (MEG160 window '{title}' is open; waiting)")
                continue
            message = " ".join(_dialog_texts(dialog)) or "(no text)"
            for button_id in (ID_OK, ID_NO, ID_CANCEL):
                try:
                    _click_later(_control(dialog, button_id, "Button"))
                    break
                except Meg160Error:
                    continue
            raise Meg160Error(f"MEG160 message '{title}': {message}")

    def _wait(self, condition, timeout_s, what, allowed_titles=(), poll_s=0.25, expected_box=None):
        start = time.monotonic()
        while True:
            if not self._alive():
                raise Meg160Error(f"MEG160 closed unexpectedly while {what}")
            value = condition()
            if value:
                return value
            self._check_windows(allowed_titles, expected_box)
            if time.monotonic() - start > timeout_s:
                raise Meg160Error(f"timed out after {timeout_s:.0f} s while {what}")
            time.sleep(poll_s)

    def _wait_idle(self, main, timeout_s, what, settle_polls=3):
        """No dialog open and the main window answering, several polls in a row."""
        state = {"n": 0}

        def idle():
            if self._dialogs() or not self._responsive(main):
                state["n"] = 0
                return False
            state["n"] += 1
            return state["n"] >= settle_polls

        self._wait(idle, timeout_s, what, poll_s=0.5)

    def close(self):
        """Close MEG160 (answering No to a save prompt); end it if it does not exit."""
        if not self._alive():
            return
        main = self._main_window()
        if main:
            try:
                _post(main, WM_CLOSE)
            except Meg160Error:
                pass
            deadline = time.monotonic() + 30
            while self._alive() and time.monotonic() < deadline:
                for dialog in self._dialogs():
                    try:
                        _click_later(_control(dialog, ID_NO, "Button"))
                    except Meg160Error:
                        pass
                time.sleep(0.3)
        if self._alive():
            self.process.kill()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass

    # -- the sequence -----------------------------------------------------
    def run(self, input_con: str | Path, output_con: str | Path) -> CalmRun:
        input_con, output_con = Path(input_con).resolve(), Path(output_con).resolve()
        if output_con.exists():
            raise Meg160Error(f"output already exists: {output_con}")
        warnings: list[str] = []
        try:
            t0 = time.monotonic()
            self.log(f"  Opening in MEG160: {input_con.name}")
            self.process = subprocess.Popen([str(self.exe), str(input_con)], cwd=str(self.exe.parent))

            def loaded():
                main = self._main_window()
                return main if main and input_con.name.lower() in _text(main).lower() else None

            main = self._wait(loaded, self.open_timeout_s, "opening the recording")
            self._wait_idle(main, self.open_timeout_s, "loading the recording")
            seconds_open = time.monotonic() - t0

            # Edit > Noise Reduction
            t1 = time.monotonic()
            _post(main, WM_COMMAND, CMD_NOISE_REDUCTION, 0)
            dialog = self._wait(lambda: next((h for h in self._dialogs() if _text(h) == DLG_NOISE_REDUCTION), None),
                                60, "opening the Noise Reduction dialog")
            parameters = self._prepare_dialog(dialog)
            self.log(f"  {parameters.signature()}"
                     + (f" (changed from MEG160's values: {', '.join(parameters.overridden)})"
                        if parameters.overridden else " (MEG160's pre-filled values)"))

            before = NOISE_REDUCT_TXT.stat().st_mtime_ns if NOISE_REDUCT_TXT.exists() else 0
            _click_later(_control(dialog, ID_EXECUTE, "Button"))
            estimate = {"text": ""}

            def confirm_estimate():
                for box in self._dialogs():
                    texts = _dialog_texts(box)
                    if _is_message_box(box) and any("It will take" in t for t in texts):
                        estimate["text"] = " ".join(texts).strip()
                        _click_later(_control(box, ID_YES, "Button"))
                        return True
                return False

            self._wait(confirm_estimate, 120, "waiting for the time estimate",
                       allowed_titles=(DLG_NOISE_REDUCTION,), expected_box="It will take")
            self.log(f"  MEG160: {estimate['text']} -> Yes")

            def weights_written():
                return NOISE_REDUCT_TXT.exists() and NOISE_REDUCT_TXT.stat().st_mtime_ns > before

            self._wait(weights_written, self.nr_timeout_s, "running the noise reduction",
                       allowed_titles=(DLG_NOISE_REDUCTION,), poll_s=0.5)
            self._wait_idle(main, self.nr_timeout_s, "finishing the noise reduction")
            weights_text = NOISE_REDUCT_TXT.read_text(encoding="latin-1", errors="replace")
            seconds_nr = time.monotonic() - t1
            self.log(f"  Noise reduction done ({seconds_nr:.0f} s)")

            # File > Save As, with the data part
            t2 = time.monotonic()
            _post(main, WM_COMMAND, CMD_SAVE_AS, 0)
            save = self._wait(lambda: next((h for h in self._dialogs() if _text(h) == DLG_SAVE_AS), None),
                              60, "opening the Save As dialog")
            with_data = _control(save, ID_WITH_DATA_PART, "Button")
            if not _checked(with_data):
                _click(with_data)
                warnings.append("'with Data Part' was unticked in Save As; the stage ticked it")
            if not _checked(with_data):
                raise Meg160Error("could not tick 'with Data Part' in the Save As dialog")
            _send(_control(save, ID_FILE_TYPE, "ComboBox"), CB_SETCURSEL, 0, 0)  # *.con
            name_box = _control(save, ID_FILE_NAME, "Edit")
            _set_text(name_box, str(output_con))
            if _text(name_box) != str(output_con):
                raise Meg160Error("the output path could not be entered in the Save As dialog")
            _click_later(_control(save, ID_SAVE, "Button"))
            self.log(f"  Saving {output_con.name}")
            self._wait(lambda: output_con.name.lower() in _text(main).lower() and output_con.exists(),
                       self.save_timeout_s, "saving the file", allowed_titles=(DLG_SAVE_AS,))
            self._wait_idle(main, self.save_timeout_s, "finishing the save")
            seconds_save = time.monotonic() - t2
            return CalmRun(parameters, estimate["text"], weights_text, seconds_open, seconds_nr,
                           seconds_save, warnings)
        finally:
            self.close()

    def _prepare_dialog(self, dialog) -> CalmParameters:
        def combo_text(control_id):
            return _text(_control(dialog, control_id, "ComboBox")).strip()

        def radio(control_id):
            return _checked(_control(dialog, control_id, "Button"))

        def read() -> dict:
            return {
                "method": "CALM" if radio(ID_CALM) else ("TSPCA" if radio(ID_TSPCA) else ""),
                "environmental_noise": radio(ID_ENV_NOISE),
                "sensor_noise": radio(ID_SENSOR_NOISE),
                "channels": "MEG Channel" if radio(ID_MEG_CHANNEL) else "Selected Channel",
                "reference_channels": combo_text(ID_REF_CHANNELS),
                "start_ms": combo_text(ID_START_MS),
                "end_ms": combo_text(ID_END_MS),
                "range": "moving" if radio(ID_MOVING_RANGE) else "fixed",
                "moving_width_ms": combo_text(ID_MOVING_WIDTH),
            }

        prefilled = read()
        overridden = []

        def ensure(control_id, wanted: bool, name):
            if radio(control_id) != wanted:
                _click(_control(dialog, control_id, "Button"))
                overridden.append(name)

        # Stage 0 always runs CALM on the environmental noise of the MEG channels.
        ensure(ID_ENV_NOISE, True, "environmental_noise")
        ensure(ID_SENSOR_NOISE, False, "sensor_noise")
        ensure(ID_CALM, True, "method")
        ensure(ID_MEG_CHANNEL, True, "channels")

        wanted_range = str(self.overrides.get("range", "")).strip().lower()
        if wanted_range in ("fixed", "moving"):
            ensure(ID_MOVING_RANGE if wanted_range == "moving" else ID_FIXED_RANGE, True, "range")
        elif wanted_range:
            raise Meg160Error(f"calm.parameters.range must be fixed or moving, not {wanted_range!r}")
        for key, control_id in (("reference_channels", ID_REF_CHANNELS), ("start_ms", ID_START_MS),
                                ("end_ms", ID_END_MS), ("moving_width_ms", ID_MOVING_WIDTH)):
            if key not in self.overrides:
                continue
            value = self.overrides[key]
            if isinstance(value, (list, tuple)):
                value = ",".join(str(v) for v in value)
            value = str(value).strip()
            if combo_text(control_id) != value:
                _set_text(_control(_control(dialog, control_id, "ComboBox"), ID_COMBO_EDIT, "Edit"), value)
                if combo_text(control_id) != value:
                    raise Meg160Error(f"could not set {key} to {value!r} in the Noise Reduction dialog")
                overridden.append(key)

        final = read()
        if final["method"] != "CALM" or not final["environmental_noise"] or final["sensor_noise"]:
            raise Meg160Error(f"the Noise Reduction dialog is not set to CALM on environmental noise: {final}")
        return CalmParameters(prefilled=prefilled, overridden=overridden, **final)


# ---------------------------------------------------------------------------
# Helpers for the stage
# ---------------------------------------------------------------------------
def running_meg160_processes() -> list[tuple[str, int]]:
    """MEG160 programs already running (they share C:\\Meg160\\TempFiles)."""
    if sys.platform != "win32":
        return []
    try:
        output = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                                timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    wanted = {name.lower() for name in MEG160_PROGRAMS}
    found = []
    for line in output.splitlines():
        parts = [p.strip('"') for p in line.strip().split('","')]
        if len(parts) > 1 and parts[0].lower() in wanted:
            try:
                found.append((parts[0], int(parts[1])))
            except ValueError:
                pass
    return found


def parse_weights(weights_text: str) -> list[dict]:
    """Rows of NoiseReduct.txt: channel, weight per reference channel, offset (A/D units)."""
    rows = []
    for line in weights_text.splitlines():
        match = re.match(r"\s*Noise estimation of ch\.#(\d+):\s*(.*)\[A/D\]", line)
        if not match:
            continue
        body = match.group(2).strip()
        terms = re.findall(r"\[ch\.#(\d+)\]\s*\*\s*(-?[\d.eE+-]+)", body)
        offset = re.findall(r"\+\s*(-?[\d.eE+-]+)\s*$", body)
        rows.append({
            "channel": int(match.group(1)),
            "weights": {int(ch): float(value) for ch, value in terms},
            "offset": float(offset[0]) if offset else None,
        })
    return rows
