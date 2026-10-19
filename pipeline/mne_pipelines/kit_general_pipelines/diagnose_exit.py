"""
Run a pipeline stage with exit diagnostics.

    python diagnose_exit.py <stage script> [stage arguments...]

The stage runs exactly as if started directly (same ``sys.argv``, same
``__main__`` semantics, background processes keep working), but every way the
process can end is written to a log file with a stack trace:

* uncaught exceptions in the main thread and in other threads,
* ``sys.exit`` / ``os._exit`` calls (who called them),
* console control events (Ctrl+C, Ctrl+Break, console closed, logoff),
* fatal errors in C extensions (segmentation faults and friends),
* a normal end of the interpreter,
* and, every 3 seconds, where every thread is (so a process killed from the
  outside still leaves a trace of what it was doing).

The log is ``<stage name>_exit_diagnostic_<timestamp>.log`` in the system
temporary folder; its path is printed first. Use it when a stage stops
without any message, as happened with ``3-b-kit_ica.py`` on 2026-10-08.
"""

from __future__ import annotations

import atexit
import faulthandler
import os
import runpy
import signal
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path


def install_exit_diagnostics(stage_name: str, *, note: str = "", dump_interval: float = 3.0) -> Path:
    """
    Install every exit hook described in the module docstring and return the
    log path. Safe to call from a stage's ``__main__`` block; costs nothing
    unless the process ends abnormally (plus one thread dump every
    ``dump_interval`` seconds, 0 disables it).
    """
    if getattr(sys, "_exit_diagnostics_log", None):
        return Path(sys._exit_diagnostics_log)  # already installed in this process
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = Path(tempfile.gettempdir()) / f"{stage_name}_exit_diagnostic_{stamp}.log"
    sys._exit_diagnostics_log = str(log_path)
    log_file = open(log_path, "a", encoding="utf-8", buffering=1)  # kept open for faulthandler
    lock = threading.Lock()

    def log(message: str) -> None:
        with lock:
            log_file.write(f"[{time.strftime('%H:%M:%S')}] {message}\n")
            log_file.flush()

    print(f"[exit diagnostics] log: {log_path}", flush=True)
    log(f"start pid={os.getpid()} python={sys.version.split()[0]} stage={stage_name} {note}")

    # 1. Fatal errors in C code (access violations, aborts): traceback of all threads
    faulthandler.enable(file=log_file, all_threads=True)

    # 2. Uncaught exceptions, main thread and other threads
    def excepthook(exc_type, exc, tb):
        log("UNCAUGHT EXCEPTION in main thread:\n" + "".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    def thread_excepthook(args):
        log(f"UNCAUGHT EXCEPTION in thread {args.thread.name if args.thread else '?'}:\n"
            + "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
        threading.__excepthook__(args)

    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook

    # 3. Explicit exits
    original_exit, original_os_exit = sys.exit, os._exit

    def logged_exit(code=None):
        log(f"sys.exit({code!r}) called from:\n" + "".join(traceback.format_stack()))
        original_exit(code)

    def logged_os_exit(code):
        log(f"os._exit({code!r}) called from:\n" + "".join(traceback.format_stack()))
        original_os_exit(code)

    sys.exit, os._exit = logged_exit, logged_os_exit

    # 4. Signals and console control events
    for name in ("SIGINT", "SIGBREAK", "SIGTERM", "SIGABRT"):
        signum = getattr(signal, name, None)
        if signum is None:
            continue
        previous = signal.getsignal(signum)

        def handler(sig, frame, _name=name, _previous=previous):
            log(f"SIGNAL {_name} received; main-thread stack:\n" + "".join(traceback.format_stack(frame)))
            if callable(_previous):
                _previous(sig, frame)
            elif _name == "SIGINT":
                raise KeyboardInterrupt
            else:
                original_exit(128)

        try:
            signal.signal(signum, handler)
        except Exception as exc:  # pragma: no cover
            log(f"could not install a handler for {name}: {exc}")

    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            names = {0: "CTRL_C", 1: "CTRL_BREAK", 2: "CTRL_CLOSE", 5: "CTRL_LOGOFF", 6: "CTRL_SHUTDOWN"}
            handler_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

            def console_handler(event):
                log(f"CONSOLE CONTROL EVENT {names.get(event, event)} received")
                return False  # let the next handler (Python's / the default) act

            console_handler_ref = handler_type(console_handler)  # keep alive
            ctypes.windll.kernel32.SetConsoleCtrlHandler(console_handler_ref, True)
            install_exit_diagnostics._console_handler_ref = console_handler_ref  # type: ignore[attr-defined]
        except Exception as exc:  # pragma: no cover
            log(f"could not install the console control handler: {exc}")

    # 5. Normal end
    atexit.register(lambda: log("atexit: interpreter shutting down (normal end or SystemExit)"))

    # 6. Where every thread is, every few seconds: if the process is killed from
    #    outside (no Python code runs), the last dump shows what it was doing.
    if dump_interval and dump_interval > 0:
        faulthandler.dump_traceback_later(float(dump_interval), repeat=True, file=log_file)
    install_exit_diagnostics.log = log  # type: ignore[attr-defined]
    return log_path


def main() -> None:
    if len(sys.argv) < 2 or not Path(sys.argv[1]).is_file():
        print(__doc__)
        raise SystemExit(2)
    stage = Path(sys.argv[1]).resolve()
    install_exit_diagnostics(stage.stem, note=f"stage={stage} argv={sys.argv[2:]}")
    log = install_exit_diagnostics.log  # type: ignore[attr-defined]

    # Run the stage as __main__: sys.argv[0] is the stage path, exactly as when it is
    # started directly, so multiprocessing's spawned children re-import the stage
    # (not this wrapper) and find their worker functions.
    sys.argv = [str(stage)] + sys.argv[2:]
    sys.path.insert(0, str(stage.parent))
    log("running the stage")
    try:
        runpy.run_path(str(stage), run_name="__main__")
    except SystemExit as exc:
        log(f"SystemExit({exc.code!r}) reached the top level:\n" + "".join(traceback.format_exc()))
        raise
    except BaseException:
        log("exception reached the top level:\n" + traceback.format_exc())
        raise
    log("stage returned normally")


if __name__ == "__main__":
    main()
