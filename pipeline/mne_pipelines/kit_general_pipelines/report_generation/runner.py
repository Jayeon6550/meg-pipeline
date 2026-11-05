"""
report_generation.runner
========================

Re-render the Quarto pipeline report from inside a pipeline script.

Workflow
--------
At the end of every numbered pipeline script (``1-...``, ``2-...``, ...), the
script calls ``render_pipeline_report(CFG, config_path, Path(__file__).stem)``
after its summary CSV has been written. This module then:

1. Resolves the BIDS root from the configuration (``project.root_override`` or
   the env var named in ``project.root_env``, joined with ``project.name``).
2. Creates a report *workspace* at ``<bids_root>/derivatives/pipeline_report/``
   (or whatever path ``reports.output_dir`` overrides it to).
3. Copies ``report.qmd`` and ``_quarto.yml`` into a fresh temporary render
   directory beside the workspace.
4. Sets the env var ``KIT_PIPELINE_CONFIG_PATH=<abs config path>`` for the
   subprocess. The qmd reads its config path from this env var, so we don't
   need ``-P`` and we don't depend on ``papermill``. ``KIT_PIPELINE_REPO_ROOT``
   (also prepended to ``PYTHONPATH``) lets the report import the pipeline
   package, whose ``results`` module writes the "Reproduce in Python" blocks.
5. Runs ``quarto render report.qmd`` from that temporary directory, then
   publishes ``_output/`` with the formats that succeeded (the HTML is
   published even when another requested format failed; which formats were
   rendered is recorded in the freshness stamp). A render that produces
   nothing leaves the previous report available.
6. Writes a timestamped log at ``<workspace>/logs/render_log_<YYYYMMDD_HHMMSS_microseconds>.txt``
   (the newest ``MAX_RENDER_LOGS`` are kept).

The scripts directory in the repo is therefore never written to by the render;
all artifacts live under ``derivatives/`` alongside the data.

Coordination between producers
------------------------------
Pipeline stages and the template watcher (``refresh.py --watch``) share one
workspace, so they coordinate through a lock file and a freshness stamp
(see ``freshness.py``):

* Only one render runs per workspace at a time (``<workspace>/state/render.lock``).
* Renders happen in ``<workspace>/staging/render-*`` and the previous report is parked in
  ``<workspace>/staging/previous-output-*`` during publication; both are removed afterwards,
  and whatever an interrupted run left behind is removed at the start of the next render.
* A producer that cannot get the lock within ``reports.lock_wait_s`` seconds
  (default 30) does **not** block: it returns ``RENDER_DEFERRED`` because the
  current lock holder re-checks the report inputs after its render and renders
  again if anything changed in the meantime. A stage's outputs therefore end
  up in the report without the stage waiting for another process.
* After taking the lock, a producer skips the render when the stamp shows the
  published report already reflects the current inputs.
* ``quarto render`` is bounded by ``reports.render_timeout_s`` seconds
  (default 600). A hung render is killed together with its Jupyter kernel, the
  lock is released, the last published report is kept, and the run is logged
  with ``RENDER_TIMED_OUT``.

Configuration (in any pipeline YAML)
------------------------------------
::

    reports:
      enabled: true                   # master switch
      scripts:                        # per-script flags; default = render
        1-kit_count_sanity_check_single_channel: true
        2-kit_con_to_fif: true
        ...
      formats: ["html"]               # the report is HTML only
      fail_on_error: false            # if true, a failing quarto raises
      quarto_env: neurowaves          # fallback conda env when not on PATH
      quarto_path: null               # optional explicit executable path
      output_dir: null                # null = <bids_root>/derivatives/pipeline_report/;
                                      # set to override the workspace location
      lock_wait_s: 30                 # seconds to wait for another render before deferring
      render_timeout_s: 600           # kill a quarto render that runs longer than this

Gating rules
------------
* ``reports.enabled: false``                  -> never render (no-op, return 0).
* ``reports.scripts.<script_name>: false``    -> skip this script's render.
* ``reports.scripts.<script_name>`` absent    -> default ``True`` (render).
* If ``quarto`` is not on PATH, the runner tries the registered Conda
  environment named by ``reports.quarto_env`` (default: ``neurowaves``).
* If no usable Quarto installation is found -> log and return -1; the pipeline
  script is not interrupted (unless ``fail_on_error`` is true).
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Mapping, Sequence
from uuid import uuid4

try:
    from . import freshness
except ImportError:  # Allow ``python path/to/runner.py``-style imports as well.
    import freshness  # type: ignore[no-redef]


# --- Constants -----------------------------------------------------------
REPORT_DIR = freshness.REPORT_DIR
QMD_PATH = freshness.QMD_PATH
QUARTO_YML_PATH = freshness.QUARTO_YML_PATH

# The report is HTML only (self-contained, with the videos). PDF output
# (LaTeX) was removed on 2026-10-21; "pdf" in an older config is ignored.
DEFAULT_FORMATS: Sequence[str] = ("html",)
ALL_FORMATS = frozenset({"html"})
REMOVED_FORMATS = frozenset({"pdf"})

# The env var name the qmd reads its config path from. Documented in
# report.qmd's first cell; do not change one without changing the other.
CONFIG_PATH_ENV = "KIT_PIPELINE_CONFIG_PATH"
# The repository root, so the report's kernel can import the pipeline package
# (`results.py` writes the "Reproduce in Python" blocks) whatever the Jupyter
# kernel's working directory is. Also prepended to PYTHONPATH.
REPO_ROOT_ENV = "KIT_PIPELINE_REPO_ROOT"
REPO_ROOT = REPORT_DIR.resolve().parents[3]   # report_generation -> kit_general_pipelines -> mne_pipelines -> pipeline -> root
QUARTO_PATH_ENV = "KIT_PIPELINE_QUARTO"
DEFAULT_QUARTO_ENV = "neurowaves"

# Return codes of render_pipeline_report that are not quarto exit codes.
RENDER_UNAVAILABLE = -1   # quarto/qmd/workspace problem; nothing rendered
RENDER_DEFERRED = -2      # another render holds the lock and will cover our inputs
RENDER_TIMED_OUT = -3     # quarto exceeded reports.render_timeout_s and was killed

DEFAULT_LOCK_WAIT_S = 30.0
DEFAULT_RENDER_TIMEOUT_S = 600.0
# How many times one lock holder re-renders because inputs changed meanwhile.
MAX_CONVERGENCE_RENDERS = 3


# --- Public API ----------------------------------------------------------
def render_pipeline_report(
    cfg: Mapping,
    config_path: str | os.PathLike,
    script_name: str,
) -> int:
    """
    Re-render the Quarto pipeline report after a pipeline script succeeded.

    Parameters
    ----------
    cfg
        The loaded YAML configuration dict (as parsed by ``yaml.safe_load``).
    config_path
        Filesystem path to the YAML configuration file. Resolved to an
        absolute path before being exported to ``KIT_PIPELINE_CONFIG_PATH``.
    script_name
        The calling script's stem (e.g. ``Path(__file__).stem``,
        which yields ``"2-kit_con_to_fif"``).

    Returns
    -------
    int
        ``0`` on success, when rendering was disabled (no-op), or when the
        published report was already up to date.
        ``RENDER_UNAVAILABLE`` (-1) if the ``quarto`` binary is missing, the
        qmd is missing, or the BIDS root could not be resolved.
        ``RENDER_DEFERRED`` (-2) if another process holds the render lock;
        that process re-checks the inputs after its render, so this call's
        outputs will be included without waiting.
        ``RENDER_TIMED_OUT`` (-3) if ``quarto`` ran longer than
        ``reports.render_timeout_s`` and was killed.
        Otherwise the subprocess return code from ``quarto render``.

    Raises
    ------
    RuntimeError
        Only when ``reports.fail_on_error: true`` and the render failed.
    """
    reports_cfg = (cfg or {}).get("reports", {}) or {}

    # Master switch
    if not _truthy(reports_cfg.get("enabled", False)):
        print(f"[reports] disabled by reports.enabled=False; skipping render "
              f"after {script_name}.")
        return 0
    # Batch runs (several stages back to back) set KIT_PIPELINE_SKIP_REPORT=1
    # and refresh once at the end with report_generation.refresh.
    # The refresh command itself always renders (it is what the batch calls at
    # the end, usually from the same environment).
    if _truthy(os.environ.get("KIT_PIPELINE_SKIP_REPORT")) and script_name != "report_template_refresh":
        print(f"[reports] KIT_PIPELINE_SKIP_REPORT is set; skipping render after {script_name} "
              "(run report_generation.refresh when the batch is done).")
        return 0

    # Per-script switch (default = True if absent)
    scripts_cfg = reports_cfg.get("scripts", {}) or {}
    if not _truthy(scripts_cfg.get(script_name, True)):
        print(f"[reports] disabled by reports.scripts.{script_name}=False; "
              f"skipping render.")
        return 0

    # Locate Quarto. The returned command can be either a direct executable or
    # ``conda run ... quarto`` when the pipeline Python was launched without
    # activating the environment that contains Quarto.
    quarto_cmd = _resolve_quarto_command(reports_cfg)
    if not quarto_cmd:
        msg = (
            "[reports] Quarto was not found on PATH, at reports.quarto_path, "
            f"via ${QUARTO_PATH_ENV}, or in the registered Conda environment "
            f"{reports_cfg.get('quarto_env', DEFAULT_QUARTO_ENV)!r}; cannot "
            "render the pipeline report. Set reports.enabled=False to silence "
            "this message."
        )
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg)
        return -1

    if not QMD_PATH.exists():
        msg = f"[reports] report.qmd not found at {QMD_PATH}; cannot render."
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg)
        return -1

    config_abs = Path(config_path).expanduser().resolve()
    # Resolve BIDS root from the configuration (so the workspace lives next
    # to the data, not in the scripts directory).
    try:
        workspace = _resolve_workspace(cfg, reports_cfg, config_abs)
    except Exception as e:
        msg = (f"[reports] could not determine workspace directory from "
               f"the configuration: {e}")
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg) from e
        return -1

    try:
        workspace.mkdir(parents=True, exist_ok=True)
        formats = _resolve_formats(reports_cfg.get("formats"))
    except (OSError, ValueError) as exc:
        msg = f"[reports] invalid workspace or report formats: {exc}"
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg) from exc
        return -1

    fail_on_error = _truthy(reports_cfg.get("fail_on_error", False))
    lock_wait_s = _positive_seconds(
        reports_cfg.get("lock_wait_s"), DEFAULT_LOCK_WAIT_S, "reports.lock_wait_s"
    )
    render_timeout_s = _positive_seconds(
        reports_cfg.get("render_timeout_s"), DEFAULT_RENDER_TIMEOUT_S,
        "reports.render_timeout_s",
    )

    try:
        lock_handle = _acquire_workspace_lock(workspace, wait_s=lock_wait_s)
    except OSError as exc:
        msg = f"[reports] could not open the render lock in {workspace}: {exc}"
        print(msg)
        if fail_on_error:
            raise RuntimeError(msg) from exc
        return RENDER_UNAVAILABLE
    if lock_handle is None:
        # Another stage or the template watcher is rendering this workspace.
        # The lock holder re-checks the report inputs after its render and
        # renders again when they changed, so our outputs will be included.
        print(
            f"[reports] another render is in progress in {workspace}; it will "
            f"re-check the inputs when it finishes, so the outputs of "
            f"{script_name} will be included. Not waiting."
        )
        return RENDER_DEFERRED

    try:
        _tidy_workspace(workspace)  # we hold the lock: every leftover is stale
        bids_root = _resolve_bids_root(cfg, config_abs)
        current = _safe_fingerprint(bids_root, config_abs)
        if current is not None and freshness.is_fresh(
            workspace, config_abs, formats, current
        ):
            print(f"[reports] report already up to date in {workspace}; "
                  f"skipping render after {script_name}.")
            return 0

        rc = 0
        for attempt in range(1, MAX_CONVERGENCE_RENDERS + 1):
            rc, rendered = _render_once(
                quarto_cmd=quarto_cmd,
                workspace=workspace,
                formats=formats,
                config_abs=config_abs,
                script_name=script_name,
                fail_on_error=fail_on_error,
                render_timeout_s=render_timeout_s,
                attempt=attempt,
            )
            if rc != 0:
                return rc
            after = _safe_fingerprint(bids_root, config_abs)
            if after is None:
                # Cannot prove freshness; leave no stamp so the watcher
                # re-renders on its next check.
                return 0
            if after == current:
                try:
                    freshness.write_stamp(
                        workspace, config_abs, formats, current,
                        rendered_by=script_name, rendered=rendered,
                    )
                except OSError as exc:
                    print(f"[reports] warning: could not record report freshness: {exc}")
                return 0
            current = after
            if attempt < MAX_CONVERGENCE_RENDERS:
                print("[reports] report inputs changed while rendering; "
                      "rendering again so the published report is complete.")
        print(f"[reports] inputs kept changing during {MAX_CONVERGENCE_RENDERS} "
              "renders; the next stage or the watcher will refresh the report.")
        return rc
    finally:
        lock_handle.close()


def _render_once(
    *,
    quarto_cmd: Sequence[str],
    workspace: Path,
    formats: set[str],
    config_abs: Path,
    script_name: str,
    fail_on_error: bool,
    render_timeout_s: float,
    attempt: int,
) -> tuple[int, list[str]]:
    """Run quarto once in a fresh staging directory and publish on success.

    Returns ``(rc, rendered_formats)``; the formats actually produced are
    recorded in the freshness stamp.
    """
    rendered: list[str] = []
    # Render in a sibling project directory so a failed template refresh leaves the last
    # published HTML in place. This also avoids stale Quarto cell caches.
    try:
        staging_root = workspace / freshness.STAGING_DIR
        staging_root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix="render-", dir=staging_root))
    except OSError as exc:
        msg = f"[reports] could not create a temporary render directory: {exc}"
        print(msg)
        if fail_on_error:
            raise RuntimeError(msg) from exc
        return RENDER_UNAVAILABLE, []
    log_dir = workspace / freshness.LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / (
        f"render_log_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.txt"
    )
    _prune_render_logs(log_dir)
    try:
        try:
            shutil.copy2(QMD_PATH, staging / "report.qmd")
            if QUARTO_YML_PATH.exists():
                try:
                    import yaml as _yaml  # pylint: disable=import-outside-toplevel
                    with open(config_abs, "r", encoding="utf-8") as handle:
                        render_cfg = _yaml.safe_load(handle) or {}
                    comments_header = comments_header_html(comments_settings(render_cfg))
                except (OSError, ValueError, _yaml.YAMLError) as exc:
                    print(f"[reports] shared comments disabled for this render: {exc}")
                    comments_header = None
                _write_tailored_quarto_yml(
                    QUARTO_YML_PATH, staging / "_quarto.yml", formats,
                    extra_header=comments_header,
                )
        except OSError as exc:
            msg = f"[reports] failed to stage qmd/_quarto.yml: {exc}"
            print(msg)
            if fail_on_error:
                raise RuntimeError(msg) from exc
            return RENDER_UNAVAILABLE, []

        base_cmd = [*quarto_cmd, "render", "report.qmd"]
        # One quarto command per format (a plain `quarto render` writes only
        # the first format declared in _quarto.yml).
        cmds = [base_cmd + ["--to", fmt] for fmt in sorted(formats)]
        env = dict(os.environ)
        env[CONFIG_PATH_ENV] = str(config_abs)
        env[REPO_ROOT_ENV] = str(REPO_ROOT)
        env["PYTHONPATH"] = os.pathsep.join(
            [str(REPO_ROOT)] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and p != str(REPO_ROOT)]
        )
        # The report has no fixed Jupyter kernelspec. Quarto can use the same
        # Python interpreter that ran the pipeline, which already has MNE and
        # the other report dependencies installed. Respect an explicit choice.
        env.setdefault("QUARTO_PYTHON", sys.executable)

        overall_rc = 0
        with open(log_path, "w", encoding="utf-8") as log_f:
            log_f.write(
                f"# render triggered by {script_name} at "
                f"{datetime.now().isoformat(timespec='seconds')}\n"
                f"# workspace : {workspace}\n"
                f"# staging   : {staging}\n"
                f"# qmd source: {QMD_PATH}\n"
                f"# {CONFIG_PATH_ENV}: {config_abs}\n"
                f"# formats   : {sorted(formats)}\n"
                f"# attempt   : {attempt}\n"
                f"# timeout   : {render_timeout_s:g} s per quarto command\n"
            )
            format_rc: dict[str, int] = {}
            for fmt, cmd in zip(sorted(formats), cmds):
                print(f"[reports] running: {' '.join(cmd)}  (cwd={staging})")
                log_f.write(f"$ cd {staging} && {' '.join(cmd)}\n")
                log_f.flush()
                try:
                    returncode, output, timed_out = _run_with_timeout(
                        cmd, cwd=staging, env=env, timeout_s=render_timeout_s,
                        tee=lambda text: (log_f.write(text), log_f.flush()),
                    )
                except FileNotFoundError as exc:
                    msg = f"[reports] failed to launch quarto: {exc}"
                    print(msg)
                    log_f.write(msg + "\n")
                    if fail_on_error:
                        raise RuntimeError(msg) from exc
                    return RENDER_UNAVAILABLE, []
                # (quarto's output was streamed into the log as it arrived)
                if timed_out:
                    log_f.write(
                        f"# TIMED OUT after {render_timeout_s:g} s; quarto and its "
                        "Jupyter kernel were killed. The last published report is kept.\n"
                    )
                    log_f.write(f"# exit code: {RENDER_TIMED_OUT}\n")
                    overall_rc = RENDER_TIMED_OUT
                    format_rc[fmt] = RENDER_TIMED_OUT
                    msg = (
                        f"[reports] quarto render for {script_name} exceeded "
                        f"{render_timeout_s:g} s and was killed; last published "
                        f"report preserved; log: {log_path}. Re-run "
                        "report_generation.refresh once the cause is fixed."
                    )
                    print(msg)
                    if fail_on_error:
                        raise RuntimeError(msg)
                    break
                log_f.write(f"# exit code: {returncode}\n")
                format_rc[fmt] = returncode
                if returncode != 0:
                    overall_rc = returncode
                    if fail_on_error:
                        raise RuntimeError(
                            f"[reports] quarto render failed for {script_name} "
                            f"(rc={returncode}). See {log_path}."
                        )

            staged_output = staging / "_output"
            # A format counts only when its own quarto command succeeded and
            # wrote the file; a file left by a failed or killed command is removed.
            rendered = [fmt for fmt in sorted(formats)
                        if format_rc.get(fmt) == 0 and (staged_output / f"report.{fmt}").is_file()]
            missing = [fmt for fmt in sorted(formats) if fmt not in rendered]
            for fmt in missing:
                try:
                    (staged_output / f"report.{fmt}").unlink(missing_ok=True)
                except OSError:
                    pass
            if missing:
                log_f.write(f"# missing rendered format(s): {missing}\n")
            if "html" in rendered and missing:
                # The HTML report is what the lab reads; another format that
                # failed is reported, not allowed to hide a good HTML.
                print(f"[reports] warning: {', '.join(missing)} not produced (see {log_path}); "
                      f"publishing {', '.join(rendered)}")
                log_f.write(f"# publishing {rendered} without {missing}\n")
                overall_rc = 0
            elif overall_rc == 0 and missing:
                overall_rc = 1
            if overall_rc == 0:
                try:
                    _publish_output(staged_output, workspace)
                except OSError as exc:
                    overall_rc = 1
                    log_f.write(f"# publish error: {exc}\n")
                    if fail_on_error:
                        raise RuntimeError(f"[reports] could not publish report: {exc}") from exc
                else:
                    # A PDF published by an older version would look current; remove it.
                    for stale in REMOVED_FORMATS:
                        try:
                            (workspace / "_output" / f"report.{stale}").unlink(missing_ok=True)
                        except OSError as exc:
                            log_f.write(f"# could not remove the old report.{stale}: {exc}\n")
                    # Keep the template that produced the published report next to it.
                    source_dir = workspace / "_output" / "source"
                    for name in ("report.qmd", "_quarto.yml"):
                        source = staging / name
                        if source.is_file():
                            try:
                                source_dir.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(source, source_dir / name)
                            except OSError as exc:
                                log_f.write(f"# could not copy {name} into {source_dir}: {exc}\n")
                                print(f"[reports] warning: could not copy {name} into {source_dir}: {exc}")

        output_dir = workspace / "_output"
        if overall_rc == 0:
            print(f"[reports] render complete; log: {log_path}")
            for fmt in sorted(formats):
                if (output_dir / f"report.{fmt}").is_file():
                    print(f"[reports]   wrote: {output_dir / f'report.{fmt}'}")
        elif overall_rc != RENDER_TIMED_OUT:
            print(f"[reports] render finished with errors (rc={overall_rc}); "
                  f"last published report preserved; log: {log_path}")
        return overall_rc, (rendered if overall_rc == 0 else [])
    finally:
        try:
            _remove_render_directory(staging, workspace / freshness.STAGING_DIR, "render-")
        except (OSError, ValueError) as exc:
            print(f"[reports] warning: could not remove temporary render directory {staging}: {exc}")


# --- Internals -----------------------------------------------------------
def _positive_seconds(value, default: float, key: str) -> float:
    """Parse a positive duration from the YAML, falling back to ``default``."""
    if value is None or value == "":
        return float(default)
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        print(f"[reports] warning: {key}={value!r} is not a number; using {default:g}")
        return float(default)
    if seconds <= 0:
        print(f"[reports] warning: {key} must be positive; using {default:g}")
        return float(default)
    return seconds


def _resolve_bids_root(cfg: Mapping, config_path: Path) -> Path:
    """``<parent>/<project.name>`` exactly as the pipeline stages compute it."""
    proj = (cfg or {}).get("project", {}) or {}
    root_override = proj.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = config_path.parent / root
    else:
        root_env = proj.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(
                f"{root_env} is not set and project.root_override is not provided"
            )
        root = Path(env_val).expanduser()
        if not root.is_absolute():
            root = config_path.parent / root

    name = proj.get("name")
    if not name:
        raise ValueError("project.name is required in the configuration")
    return (root / name).resolve()


def _safe_fingerprint(bids_root: Path, config_path: Path) -> str | None:
    """Fingerprint the report inputs; ``None`` when they cannot be read."""
    try:
        return freshness.fingerprint(bids_root, config_path)
    except OSError as exc:
        print(f"[reports] warning: could not fingerprint report inputs: {exc}")
        return None


def _run_with_timeout(
    cmd: Sequence[str], *, cwd: Path, env: Mapping[str, str], timeout_s: float,
    tee=None, echo: bool = True,
) -> tuple[int, str, bool]:
    """
    Run ``cmd`` capturing combined stdout/stderr.

    Returns ``(returncode, output, timed_out)``. The output is streamed as it
    arrives: ``tee(text)`` receives every chunk (the render log, so a render
    that is killed by the timeout still shows how far it got) and, with
    ``echo``, Quarto's progress lines (kernel start, ``Cell i/n``, output
    created, errors) are printed so a long render is visibly alive. On
    timeout the whole process tree is killed: Quarto starts a Jupyter kernel
    child, and a hung kernel would otherwise survive and keep files (and
    Box) busy.
    """
    import codecs
    popen_kwargs = dict(
        cwd=str(cwd), env=dict(env), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True  # own process group for killpg
    proc = subprocess.Popen(cmd, **popen_kwargs)
    chunks: list[str] = []
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    pending = {"line": "", "announced": False}

    def _echo(text: str) -> None:
        # Quarto prints "  Cell 3/5: ''..." and appends "Done" when the cell
        # finishes; announce a cell when its "..." arrives, and every finished
        # progress line once.
        pending["line"] += text
        while "\n" in pending["line"]:
            line, pending["line"] = pending["line"].split("\n", 1)
            pending["announced"] = False
            stripped = line.strip()
            if stripped and re.search(
                r"^(Cell \d+/\d+|Executing|Starting .*kernel|Output created|ERROR|Error|Traceback|"
                r"pandoc|NameError|KeyError|TypeError|ValueError)", stripped,
            ):
                print(f"[quarto] {stripped}", flush=True)
        tail = pending["line"].strip()
        if tail.endswith("...") and tail.startswith("Cell ") and not pending["announced"]:
            print(f"[quarto] {tail} running", flush=True)
            pending["announced"] = True

    def _pump() -> None:
        stream = proc.stdout
        while True:
            data = stream.read1(4096) if hasattr(stream, "read1") else stream.read(1)
            if not data:
                break
            text = decoder.decode(data)
            if not text:
                continue
            chunks.append(text)
            if tee is not None:
                try:
                    tee(text)
                except Exception:
                    pass
            if echo:
                try:
                    _echo(text)
                except Exception:
                    pass
        rest = decoder.decode(b"", final=True)
        if rest:
            chunks.append(rest)
            if tee is not None:
                try:
                    tee(rest)
                except Exception:
                    pass

    reader = threading.Thread(target=_pump, name="quarto-output", daemon=True)
    reader.start()
    try:
        proc.wait(timeout=timeout_s)
        reader.join(timeout=10)
        return proc.returncode, "".join(chunks), False
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass
        reader.join(timeout=5)
        return proc.returncode if proc.returncode is not None else -9, "".join(chunks), True


def _kill_process_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        if proc.poll() is None:
            proc.kill()
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        time.sleep(2)
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        if proc.poll() is None:
            proc.kill()


def _acquire_workspace_lock(workspace: Path, *, wait_s: float):
    """
    Serialize renders from pipeline stages and the template watcher.

    Returns an open, locked file handle, or ``None`` when the lock is still
    held by another process after ``wait_s`` seconds. Raises ``OSError`` only
    when the lock file itself cannot be opened.
    """
    state_dir = workspace / freshness.STATE_DIR
    state_dir.mkdir(parents=True, exist_ok=True)
    handle = (state_dir / "render.lock").open("a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        deadline = time.monotonic() + wait_s
        announced = False
        while True:
            handle.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt  # pylint: disable=import-outside-toplevel
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl  # pylint: disable=import-outside-toplevel
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return handle
            except OSError:
                if time.monotonic() >= deadline:
                    handle.close()
                    return None
                if not announced:
                    print(f"[reports] waiting up to {wait_s:g} s for another render in {workspace}")
                    announced = True
                time.sleep(0.5)
    except BaseException:
        handle.close()
        raise


MAX_RENDER_LOGS = 30


def _prune_render_logs(log_dir: Path, keep: int = MAX_RENDER_LOGS) -> None:
    """Keep only the newest render logs."""
    try:
        logs = sorted(log_dir.glob("render_log_*.txt"))
    except OSError:
        return
    for old in logs[:-keep] if keep > 0 else logs:
        try:
            old.unlink()
        except OSError:
            pass


def _tidy_workspace(workspace: Path) -> None:
    """
    Remove what an interrupted render left behind and migrate the layout used
    before 2026-10-07 (logs, lock and stamp in the workspace root, staging
    folders next to it). Called only while holding the render lock, so every
    staging or previous-output folder found is stale.
    """
    staging_root = workspace / freshness.STAGING_DIR
    # A publish interrupted between its two renames leaves the last good
    # report only in staging/previous-output-*: put it back before cleaning.
    output = workspace / "_output"
    if not output.exists():
        try:
            backups = sorted((path for path in staging_root.glob("previous-output-*") if path.is_dir()),
                             key=lambda path: path.stat().st_mtime, reverse=True)
        except OSError:
            backups = []
        if backups:
            try:
                backups[0].rename(output)
                print(f"[reports] restored the last published report from {backups[0].name}")
            except OSError as exc:
                print(f"[reports] warning: could not restore {backups[0]}: {exc}")
    for pattern, parent, prefix in (
        ("render-*", staging_root, "render-"),
        ("previous-output-*", staging_root, "previous-output-"),
        ("pipeline-report-staging-*", workspace.parent, "pipeline-report-staging-"),
        (".previous-output-*", workspace, ".previous-output-"),
    ):
        try:
            leftovers = [path for path in parent.glob(pattern) if path.is_dir()]
        except OSError:
            continue
        for path in leftovers:
            try:
                _remove_render_directory(path, parent, prefix)
                print(f"[reports] removed stale render folder {path}")
            except (OSError, ValueError) as exc:
                print(f"[reports] warning: could not remove stale render folder {path}: {exc}")
    log_dir = workspace / freshness.LOG_DIR
    try:
        legacy_logs = sorted(workspace.glob("render_log_*.txt"))
    except OSError:
        legacy_logs = []
    if legacy_logs:
        log_dir.mkdir(parents=True, exist_ok=True)
        for log in legacy_logs:
            try:
                log.replace(log_dir / log.name)
            except OSError:
                pass
        _prune_render_logs(log_dir)
    legacy_stamp = workspace / ".report_refresh.json"
    if legacy_stamp.is_file():
        target = freshness.stamp_path(workspace)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file():
                legacy_stamp.unlink()
            else:
                legacy_stamp.replace(target)
        except OSError:
            pass
    for legacy_name in ("_quarto.yml", "report.qmd"):  # kept in _output/source/ since 2026-10-07
        legacy_file = workspace / legacy_name
        if legacy_file.is_file():
            try:
                legacy_file.unlink()
            except OSError:
                pass
    legacy_lock = workspace / ".render.lock"
    if legacy_lock.is_file():
        try:
            legacy_lock.unlink()  # fails while an older watcher still holds it; retried next time
        except OSError:
            pass


def _remove_render_directory(path: Path, parent: Path, prefix: str) -> None:
    """Delete only a generated child directory of the expected parent."""
    if not os.path.lexists(path):
        return
    if path.resolve().parent != parent.resolve() or not path.name.startswith(prefix):
        raise ValueError(f"Refusing to remove unexpected report directory: {path}")
    shutil.rmtree(path)


def _rename_with_retries(source: Path, destination: Path, attempts: int = 6, delay: float = 0.5) -> None:
    """``rename`` that tolerates the short locks Box Drive, OneDrive and antivirus
    scanners hold on a folder that was just written (``[WinError 5] Access is
    denied`` on the rename of ``_output``)."""
    last: OSError | None = None
    for attempt in range(attempts):
        try:
            source.rename(destination)
            return
        except PermissionError as exc:
            last = exc
            time.sleep(delay * (attempt + 1))
    raise last if last is not None else OSError(f"could not rename {source} to {destination}")


def _publish_output(staged_output: Path, workspace: Path) -> None:
    """Keep the previous report until the new output is ready to publish.

    The published folder is swapped in by renames (atomic on a local disk).
    When a sync client refuses the rename even after retries, the new output
    is copied over the published folder file by file, which is not atomic
    but leaves a complete report at the end.
    """
    output = workspace / "_output"
    staging_root = workspace / freshness.STAGING_DIR
    staging_root.mkdir(parents=True, exist_ok=True)
    previous = staging_root / f"previous-output-{uuid4().hex}"
    moved_previous = False
    if os.path.lexists(output):
        try:
            _rename_with_retries(output, previous)
            moved_previous = True
        except PermissionError as exc:
            print(f"[reports] warning: the published folder is locked ({exc}); copying the new report over it")
            shutil.copytree(staged_output, output, dirs_exist_ok=True)
            shutil.rmtree(staged_output, ignore_errors=True)
            return
    try:
        _rename_with_retries(staged_output, output)
    except OSError as exc:
        if moved_previous:
            try:
                _rename_with_retries(previous, output)
            except OSError:
                # last resort: copy the new output into place
                shutil.copytree(staged_output, output, dirs_exist_ok=True)
                shutil.rmtree(staged_output, ignore_errors=True)
                return
        print(f"[reports] warning: could not move the new report into place ({exc}); copying it instead")
        shutil.copytree(staged_output, output, dirs_exist_ok=True)
        shutil.rmtree(staged_output, ignore_errors=True)
        moved_previous = moved_previous and os.path.lexists(previous)
    if moved_previous:
        try:
            _remove_render_directory(previous, staging_root, "previous-output-")
        except (OSError, ValueError) as exc:
            print(f"[reports] warning: could not remove previous output backup {previous}: {exc}")


def _resolve_quarto_command(reports_cfg: Mapping) -> list[str] | None:
    """Return a runnable Quarto command without requiring it on ``PATH``.

    Resolution order:

    1. ``reports.quarto_path`` in the pipeline YAML.
    2. ``KIT_PIPELINE_QUARTO`` in the process environment.
    3. ``quarto`` on ``PATH``.
    4. Quarto in a registered Conda environment named by
       ``reports.quarto_env`` (default: ``neurowaves``), launched through
       ``conda run`` so the package's activation hooks are applied.
    """
    explicit_values = (
        ("reports.quarto_path", reports_cfg.get("quarto_path")),
        (f"${QUARTO_PATH_ENV}", os.getenv(QUARTO_PATH_ENV)),
    )
    for source, value in explicit_values:
        if not value:
            continue
        expanded = os.path.expandvars(str(value))
        candidate = Path(expanded).expanduser()
        if candidate.is_file():
            return [str(candidate.resolve())]
        discovered = shutil.which(expanded)
        if discovered:
            return [discovered]
        print(f"[reports] {source} does not identify an executable: {value!r}; "
              "trying automatic fallbacks.")

    on_path = shutil.which("quarto")
    if on_path:
        return [on_path]

    env_name = str(
        reports_cfg.get("quarto_env", DEFAULT_QUARTO_ENV)
        or DEFAULT_QUARTO_ENV
    ).strip()
    env_prefix = _find_conda_environment(env_name)
    if env_prefix is None or _find_quarto_in_prefix(env_prefix) is None:
        return None

    conda_exe = _find_conda_executable(env_prefix)
    if conda_exe is None:
        return None

    print(
        f"[reports] 'quarto' is not on PATH; using Quarto from Conda "
        f"environment {env_name!r}: {env_prefix}"
    )
    return [
        str(conda_exe),
        "run",
        "--no-capture-output",
        "--prefix",
        str(env_prefix),
        "quarto",
    ]


def _find_conda_environment(name_or_path: str) -> Path | None:
    """Find a Conda prefix by explicit path, active prefix, or registry."""
    requested = Path(os.path.expandvars(name_or_path)).expanduser()
    if requested.is_dir():
        return requested.resolve()

    candidates: list[Path] = []
    active_prefix = os.getenv("CONDA_PREFIX")
    if active_prefix:
        candidates.append(Path(active_prefix))

    registry = Path.home() / ".conda" / "environments.txt"
    try:
        candidates.extend(
            Path(line.strip())
            for line in registry.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    except OSError:
        pass

    wanted = name_or_path.casefold()
    for candidate in candidates:
        if candidate.name.casefold() == wanted and candidate.is_dir():
            return candidate.resolve()
    return None


def _find_quarto_in_prefix(prefix: Path) -> Path | None:
    """Return the platform-specific Quarto launcher in a Conda prefix."""
    candidates = (
        prefix / "Library" / "bin" / "quarto.cmd",
        prefix / "Scripts" / "quarto.exe",
        prefix / "bin" / "quarto",
    )
    return next((path for path in candidates if path.is_file()), None)


def _find_conda_executable(env_prefix: Path) -> Path | None:
    """Find a Conda executable capable of activating ``env_prefix``."""
    on_path = shutil.which("conda")
    if on_path:
        return Path(on_path).resolve()

    for root in (env_prefix, *env_prefix.parents):
        candidates = (
            root / "Scripts" / "conda.exe",
            root / "bin" / "conda",
        )
        for candidate in candidates:
            if candidate.is_file():
                return candidate.resolve()
    return None


def _resolve_workspace(
    cfg: Mapping, reports_cfg: Mapping, config_path: Path
) -> Path:
    """
    Where the render runs and where its outputs land.

    Resolution order:
      1. ``reports.output_dir`` if explicitly set in the YAML. Relative paths
         are resolved from the BIDS root.
      2. Otherwise: ``<bids_root>/derivatives/pipeline_report/``, where
         ``bids_root`` is computed the same way the pipeline scripts compute it
         (``project.root_override`` or ``$<project.root_env>``, joined with
          ``project.name``). Relative ``project.root_override`` values are
          resolved from the directory containing the YAML config.
    """
    bids_root = _resolve_bids_root(cfg, config_path)
    explicit = reports_cfg.get("output_dir")
    if explicit:
        output = Path(str(explicit)).expanduser()
        return (output if output.is_absolute() else bids_root / output).resolve()
    return bids_root / "derivatives" / "pipeline_report"


HYPOTHESIS_CLIENT_URL = "https://hypothes.is/embed.js"
COMMENTS_ID_PREFIX = "urn:x-neurowaves-report:"


def comments_settings(cfg: Mapping | None) -> dict | None:
    """
    ``reports.comments`` of a dataset config, resolved; None when disabled.

    The document identity (``document_id``) is what Hypothesis attaches the
    notes to instead of the file location, so every copy of the report shares
    one set of notes. Default: ``urn:x-neurowaves-report:<project.name>``. A
    custom value must be an absolute URI (``urn:...``, ``https://...``).
    """
    from urllib.parse import quote
    reports = (cfg or {}).get("reports", {}) or {}
    block = reports.get("comments") or {}
    if not isinstance(block, Mapping) or not _truthy(block.get("enabled", False)):
        return None
    project = str(((cfg or {}).get("project", {}) or {}).get("name") or "report")
    doc_id = str(block.get("document_id") or "").strip()
    if not doc_id:
        doc_id = COMMENTS_ID_PREFIX + quote(project, safe="-._~")
    elif ":" not in doc_id:
        raise ValueError(f"reports.comments.document_id must be an absolute URI (urn:... or https://...), got {doc_id!r}")
    highlights = block.get("show_highlights", "always")
    if highlights is True:
        highlights = "always"
    elif highlights is False:
        highlights = "never"
    if highlights not in ("always", "never", "whenSidebarOpen"):
        raise ValueError("reports.comments.show_highlights must be always, never or whenSidebarOpen")
    return {
        "document_id": doc_id,
        "group_name": str(block.get("group_name") or "").strip(),
        "group_url": str(block.get("group_url") or "").strip(),
        "client": {
            # The classic theme keeps a toolbar on the right edge of the window
            # (open arrow, highlight toggle, the strip marking where notes are)
            # while the panel is closed; the "clean" theme hides it entirely.
            "theme": "classic",
            "openSidebar": _truthy(block.get("open_sidebar", False)),
            "showHighlights": highlights,
            "branding": {"accentColor": "#1f3a5f"},
        },
    }


def comments_header_html(settings: Mapping | None) -> str | None:
    """
    The HTML head lines that enable shared comments: the fixed document
    identity (``<link rel="canonical">``, which the Hypothesis client uses as
    the document URI in place of the file location), the client settings and
    the client itself. ``data-external`` keeps Pandoc from embedding the
    client into the self-contained report: it stays a live link, so readers
    always load the current Hypothesis client.
    """
    if not settings:
        return None
    import html as _html
    import json as _json
    config = _json.dumps(settings["client"]).replace("</", "<\\/")
    return (
        f'<link rel="canonical" href="{_html.escape(settings["document_id"], quote=True)}" data-external="1">\n'
        f'<script type="application/json" class="js-hypothesis-config">{config}</script>\n'
        f'<script async src="{HYPOTHESIS_CLIENT_URL}" data-external="1"></script>\n'
    )


def _write_tailored_quarto_yml(
    src: Path,
    dst: Path,
    formats: set,
    extra_header: str | None = None,
) -> None:
    """
    Copy `_quarto.yml` from ``src`` to ``dst``, restricting the ``format:``
    block to only the formats actually being rendered, and appending
    ``extra_header`` (dataset-specific HTML head lines, such as the shared
    comments) to the HTML format's ``include-in-header``.

    Why: when the source `_quarto.yml` declares more formats than are
    rendered, Quarto's HTML advertises "Other Formats" links to files that
    were never produced. Declaring only the active formats keeps those links
    honest.
    """
    try:
        import yaml as _yaml  # pylint: disable=import-outside-toplevel
        with open(src, "r", encoding="utf-8") as f:
            data = _yaml.safe_load(f) or {}
    except Exception as exc:
        # If we can't parse the source for any reason, fall back to a plain
        # copy so the user still gets *something*.
        print(f"[reports] could not parse _quarto.yml ({exc}); copying as-is"
              + ("; shared comments not added." if extra_header else "."))
        shutil.copy2(src, dst)
        return

    fmt_block = data.get("format")
    if isinstance(fmt_block, dict) and formats:
        kept = {k: v for k, v in fmt_block.items() if k in formats}
        if kept:
            data["format"] = kept
        # else: leave the original dict untouched -- the user asked for a
        # format that isn't declared in _quarto.yml; let Quarto raise its
        # own error so the misconfiguration is visible.
    if extra_header:
        html_fmt = (data.get("format") or {}).get("html") if isinstance(data.get("format"), dict) else None
        if isinstance(html_fmt, dict):
            header = html_fmt.get("include-in-header") or []
            if not isinstance(header, list):
                header = [header]
            html_fmt["include-in-header"] = header + [{"text": extra_header}]
        else:
            print("[reports] _quarto.yml has no html format block; shared comments not added.")

    try:
        with open(dst, "w", encoding="utf-8") as f:
            _yaml.dump(data, f, default_flow_style=False, sort_keys=False)
    except Exception as exc:
        print(f"[reports] could not write tailored _quarto.yml ({exc}); "
              f"copying as-is.")
        shutil.copy2(src, dst)


def _truthy(x) -> bool:
    """Permissive YAML-friendly truthiness."""
    if isinstance(x, bool):
        return x
    if x is None:
        return False
    if isinstance(x, str):
        return x.strip().lower() in {"1", "true", "yes", "on"}
    return bool(x)


def _resolve_formats(value) -> set[str]:
    """
    Normalize and validate ``reports.formats``. Missing or empty uses defaults;
    ``pdf`` (no longer produced) is ignored with a notice; any other unsupported
    name is an error.
    """
    if value is None or value == [] or value == "":
        return set(DEFAULT_FORMATS)
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set, frozenset)):
        raise ValueError("reports.formats must be a list (only html is supported)")
    normalized = {str(v).strip().lower() for v in value if str(v).strip()}
    removed = normalized & REMOVED_FORMATS
    if removed:
        print(f"[reports] note: reports.formats {sorted(removed)} is no longer produced "
              "(the report is HTML only); remove it from the config.")
        normalized -= REMOVED_FORMATS
    invalid = normalized - ALL_FORMATS
    if invalid:
        raise ValueError(
            f"unsupported reports.formats {sorted(invalid)}; "
            f"supported: {sorted(ALL_FORMATS)}"
        )
    return normalized or set(DEFAULT_FORMATS)
