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
   need ``-P`` and we don't depend on ``papermill``.
5. Runs ``quarto render report.qmd`` from that temporary directory, then
   publishes ``_output/`` only after all requested formats succeed. A failed
   render leaves the previous report available.
6. Writes a timestamped log at ``<workspace>/render_log_<YYYYMMDD_HHMMSS_microseconds>.txt``.

The scripts directory in the repo is therefore never written to by the render;
all artifacts live under ``derivatives/`` alongside the data.

Configuration (in any pipeline YAML)
------------------------------------
::

    reports:
      enabled: true                   # master switch
      scripts:                        # per-script flags; default = render
        1-kit_count_sanity_check_single_channel: true
        2-kit_con_to_fif: true
        2-kit_con_to_fif_manual: true
        ...
      formats: ["html", "pdf"]        # which formats to render
      fail_on_error: false            # if true, a failing quarto raises
      quarto_env: neurowaves          # fallback conda env when not on PATH
      quarto_path: null               # optional explicit executable path
      output_dir: null                # null = <bids_root>/derivatives/pipeline_report/;
                                      # set to override the workspace location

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
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Mapping, Sequence
from uuid import uuid4


# --- Constants -----------------------------------------------------------
REPORT_DIR = Path(__file__).resolve().parent
QMD_PATH = REPORT_DIR / "report.qmd"
QUARTO_YML_PATH = REPORT_DIR / "_quarto.yml"

DEFAULT_FORMATS: Sequence[str] = ("html", "pdf")
ALL_FORMATS = frozenset({"html", "pdf"})

# The env var name the qmd reads its config path from. Documented in
# report.qmd's first cell; do not change one without changing the other.
CONFIG_PATH_ENV = "KIT_PIPELINE_CONFIG_PATH"
QUARTO_PATH_ENV = "KIT_PIPELINE_QUARTO"
DEFAULT_QUARTO_ENV = "neurowaves"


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
        ``0`` on success or when rendering was disabled (no-op).
        ``-1`` if the ``quarto`` binary is missing, the qmd is missing,
        or the BIDS root could not be resolved.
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

    try:
        lock_handle = _acquire_workspace_lock(workspace)
    except (OSError, TimeoutError) as exc:
        msg = f"[reports] could not acquire render lock in {workspace}: {exc}"
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg) from exc
        return -1
    # Render in a sibling project directory so a failed template refresh leaves the last
    # published HTML/PDF in place. This also avoids stale Quarto cell caches.
    try:
        staging = Path(tempfile.mkdtemp(prefix="pipeline-report-staging-", dir=workspace.parent))
    except OSError as exc:
        lock_handle.close()
        msg = f"[reports] could not create a temporary render directory: {exc}"
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg) from exc
        return -1
    log_path = workspace / (
        f"render_log_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.txt"
    )
    try:
        try:
            shutil.copy2(QMD_PATH, staging / "report.qmd")
            if QUARTO_YML_PATH.exists():
                _write_tailored_quarto_yml(
                    QUARTO_YML_PATH, staging / "_quarto.yml", formats,
                )
        except OSError as exc:
            msg = f"[reports] failed to stage qmd/_quarto.yml: {exc}"
            print(msg)
            if _truthy(reports_cfg.get("fail_on_error", False)):
                raise RuntimeError(msg) from exc
            return -1

        base_cmd = [*quarto_cmd, "render", "report.qmd"]
        cmds = ([base_cmd] if formats == set(ALL_FORMATS) else
                [base_cmd + ["--to", fmt] for fmt in sorted(formats)])
        env = dict(os.environ)
        env[CONFIG_PATH_ENV] = str(config_abs)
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
            )
            for cmd in cmds:
                print(f"[reports] running: {' '.join(cmd)}  (cwd={staging})")
                log_f.write(f"$ cd {staging} && {' '.join(cmd)}\n")
                log_f.flush()
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=str(staging),
                        env=env,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        check=False,
                    )
                except FileNotFoundError as exc:
                    msg = f"[reports] failed to launch quarto: {exc}"
                    print(msg)
                    log_f.write(msg + "\n")
                    if _truthy(reports_cfg.get("fail_on_error", False)):
                        raise RuntimeError(msg) from exc
                    return -1
                log_f.write(proc.stdout or "")
                log_f.write(f"# exit code: {proc.returncode}\n")
                if proc.returncode != 0:
                    overall_rc = proc.returncode
                    if _truthy(reports_cfg.get("fail_on_error", False)):
                        raise RuntimeError(
                            f"[reports] quarto render failed for {script_name} "
                            f"(rc={proc.returncode}). See {log_path}."
                        )

            staged_output = staging / "_output"
            if overall_rc == 0:
                missing = [fmt for fmt in formats if not (staged_output / f"report.{fmt}").is_file()]
                if missing:
                    overall_rc = 1
                    log_f.write(f"# missing rendered format(s): {missing}\n")
            if overall_rc == 0:
                try:
                    _publish_output(staged_output, workspace)
                except OSError as exc:
                    overall_rc = 1
                    log_f.write(f"# publish error: {exc}\n")
                    if _truthy(reports_cfg.get("fail_on_error", False)):
                        raise RuntimeError(f"[reports] could not publish report: {exc}") from exc
                else:
                    for name in ("report.qmd", "_quarto.yml"):
                        source = staging / name
                        if source.is_file():
                            try:
                                shutil.copy2(source, workspace / name)
                            except OSError as exc:
                                log_f.write(f"# could not copy {name} into workspace: {exc}\n")
                                print(f"[reports] warning: could not copy {name} into workspace: {exc}")

        output_dir = workspace / "_output"
        if overall_rc == 0:
            print(f"[reports] render complete; log: {log_path}")
            for fmt in sorted(formats):
                print(f"[reports]   wrote: {output_dir / f'report.{fmt}'}")
        else:
            print(f"[reports] render finished with errors (rc={overall_rc}); "
                  f"last published report preserved; log: {log_path}")
        return overall_rc
    finally:
        try:
            _remove_render_directory(staging, workspace.parent, "pipeline-report-staging-")
        except (OSError, ValueError) as exc:
            print(f"[reports] warning: could not remove temporary render directory {staging}: {exc}")
        finally:
            lock_handle.close()


# --- Internals -----------------------------------------------------------
def _acquire_workspace_lock(workspace: Path):
    """Serialize renders from pipeline stages and the template watcher."""
    handle = (workspace / ".render.lock").open("a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        deadline = time.monotonic() + 600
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
                    raise TimeoutError(f"Timed out waiting for report render lock in {workspace}")
                if not announced:
                    print(f"[reports] waiting for another render in {workspace}")
                    announced = True
                time.sleep(0.5)
    except BaseException:
        handle.close()
        raise


def _remove_render_directory(path: Path, parent: Path, prefix: str) -> None:
    """Delete only a generated child directory of the expected parent."""
    if not os.path.lexists(path):
        return
    if path.resolve().parent != parent.resolve() or not path.name.startswith(prefix):
        raise ValueError(f"Refusing to remove unexpected report directory: {path}")
    shutil.rmtree(path)


def _publish_output(staged_output: Path, workspace: Path) -> None:
    """Keep the previous report until the new output is ready to publish."""
    output = workspace / "_output"
    previous = workspace / f".previous-output-{uuid4().hex}"
    moved_previous = False
    if os.path.lexists(output):
        output.rename(previous)
        moved_previous = True
    try:
        staged_output.rename(output)
    except OSError:
        if moved_previous:
            previous.rename(output)
        raise
    if moved_previous:
        try:
            _remove_render_directory(previous, workspace, ".previous-output-")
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
    bids_root = (root / name).resolve()
    explicit = reports_cfg.get("output_dir")
    if explicit:
        output = Path(str(explicit)).expanduser()
        return (output if output.is_absolute() else bids_root / output).resolve()
    return bids_root / "derivatives" / "pipeline_report"


def _write_tailored_quarto_yml(
    src: Path,
    dst: Path,
    formats: set,
) -> None:
    """
    Copy `_quarto.yml` from ``src`` to ``dst``, restricting the ``format:``
    block to only the formats actually being rendered.

    Why: the source `_quarto.yml` declares ``html:`` and ``pdf:`` at the same
    time so that a "render everything" invocation gives you both. But when
    ``reports.formats`` requests a subset (e.g. just ``["html"]``), Quarto's
    HTML output would still advertise an "Other Formats: PDF" link in its
    sidebar, even though no PDF was produced. Tailoring the workspace copy
    of `_quarto.yml` to declare only the active formats keeps those
    cross-format links honest.
    """
    try:
        import yaml as _yaml  # pylint: disable=import-outside-toplevel
        with open(src, "r", encoding="utf-8") as f:
            data = _yaml.safe_load(f) or {}
    except Exception as exc:
        # If we can't parse the source for any reason, fall back to a plain
        # copy so the user still gets *something*.
        print(f"[reports] could not parse _quarto.yml ({exc}); copying as-is.")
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
    an unsupported name is an error so a typo cannot request an unwanted PDF.
    """
    if value is None or value == [] or value == "":
        return set(DEFAULT_FORMATS)
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set, frozenset)):
        raise ValueError("reports.formats must be a list of html and/or pdf")
    normalized = {str(v).strip().lower() for v in value if str(v).strip()}
    invalid = normalized - ALL_FORMATS
    if invalid:
        raise ValueError(
            f"unsupported reports.formats {sorted(invalid)}; "
            f"supported: {sorted(ALL_FORMATS)}"
        )
    return normalized or set(DEFAULT_FORMATS)
