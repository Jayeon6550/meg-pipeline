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
2. Creates a render *workspace* at ``<bids_root>/derivatives/pipeline_report/``
   (or whatever path ``reports.output_dir`` overrides it to).
3. Copies ``report.qmd`` and ``_quarto.yml`` into the workspace.
4. Sets the env var ``KIT_PIPELINE_CONFIG_PATH=<abs config path>`` for the
   subprocess. The qmd reads its config path from this env var, so we don't
   need ``-P`` and we don't depend on ``papermill``.
5. Runs ``quarto render report.qmd`` from the workspace; output, ``.quarto/``
   cache, and ``_output/`` all land inside the workspace.
6. Appends to a timestamped log at ``<workspace>/render_log_<YYYYMMDD_HHMMSS>.txt``.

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
      output_dir: null                # null = <bids_root>/derivatives/pipeline_report/;
                                      # set to override the workspace location

Gating rules
------------
* ``reports.enabled: false``                  -> never render (no-op, return 0).
* ``reports.scripts.<script_name>: false``    -> skip this script's render.
* ``reports.scripts.<script_name>`` absent    -> default ``True`` (render).
* If the ``quarto`` binary is not on PATH     -> log and return -1; the pipeline
  script is not interrupted (unless ``fail_on_error`` is true).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Mapping, Sequence


# --- Constants -----------------------------------------------------------
REPORT_DIR = Path(__file__).resolve().parent
QMD_PATH = REPORT_DIR / "report.qmd"
QUARTO_YML_PATH = REPORT_DIR / "_quarto.yml"

DEFAULT_FORMATS: Sequence[str] = ("html", "pdf")
ALL_FORMATS = frozenset({"html", "pdf"})

# The env var name the qmd reads its config path from. Documented in
# report.qmd's first cell; do not change one without changing the other.
CONFIG_PATH_ENV = "KIT_PIPELINE_CONFIG_PATH"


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

    # Locate quarto
    quarto_bin = shutil.which("quarto")
    if not quarto_bin:
        msg = ("[reports] 'quarto' executable not found on PATH; "
               "cannot render the pipeline report. Install Quarto or set "
               "reports.enabled=False to silence this message.")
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

    # Resolve BIDS root from the configuration (so the workspace lives next
    # to the data, not in the scripts directory).
    try:
        workspace = _resolve_workspace(cfg, reports_cfg)
    except Exception as e:
        msg = (f"[reports] could not determine workspace directory from "
               f"the configuration: {e}")
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg) from e
        return -1

    workspace.mkdir(parents=True, exist_ok=True)

    formats = _resolve_formats(reports_cfg.get("formats"))

    # Copy report.qmd into the workspace; write a tailored _quarto.yml that
    # only declares the formats we'll actually render. We always overwrite
    # so a stale copy in the workspace can never shadow a newer source.
    try:
        shutil.copy2(QMD_PATH, workspace / "report.qmd")
        if QUARTO_YML_PATH.exists():
            _write_tailored_quarto_yml(
                QUARTO_YML_PATH,
                workspace / "_quarto.yml",
                formats,
            )
    except OSError as e:
        msg = f"[reports] failed to copy qmd/_quarto.yml into workspace: {e}"
        print(msg)
        if _truthy(reports_cfg.get("fail_on_error", False)):
            raise RuntimeError(msg) from e
        return -1

    # Wipe Quarto caches so a previous render's cell output (executed against
    # an older version of report.qmd) cannot resurface. The first time you saw
    # this matter: a sanitizer was added to the qmd, but `_freeze/` still
    # contained pre-sanitizer cell output, which Quarto happily reused and
    # piped straight into the LaTeX writer -- causing the same `Undefined
    # control sequence` failure on Windows path strings even after the qmd
    # was patched. Clearing these directories on every render is cheap and
    # guarantees a fresh execution against the current qmd.
    for cache_name in (".quarto", "_freeze", "_output"):
        cache_path = workspace / cache_name
        if cache_path.exists():
            try:
                shutil.rmtree(cache_path)
            except OSError as e:
                print(f"[reports] could not remove {cache_path}: {e} "
                      f"(continuing anyway; a stale cache may produce "
                      f"stale output)")
    # Also remove the intermediate notebook -- Quarto regenerates it each render.
    stale_ipynb = workspace / "report.quarto_ipynb"
    if stale_ipynb.exists():
        try:
            stale_ipynb.unlink()
        except OSError:
            pass

    # `formats` was already resolved above (we used it to tailor _quarto.yml).
    log_path = workspace / (
        f"render_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    )

    config_abs = Path(config_path).expanduser().resolve()

    # Build the command. Note: we render the *copy* in the workspace, with
    # cwd=workspace, so Quarto's caches (.quarto/, _freeze/, _output/) all
    # land inside the workspace -- never in the scripts directory.
    base_cmd = [quarto_bin, "render", "report.qmd"]

    if formats == set(ALL_FORMATS):
        # Single invocation; Quarto produces every format declared in _quarto.yml
        cmds: list[list[str]] = [base_cmd]
    else:
        cmds = [base_cmd + ["--to", fmt] for fmt in sorted(formats)]

    # The qmd reads CONFIG_PATH_ENV; export it for the subprocess.
    env = dict(os.environ)
    env[CONFIG_PATH_ENV] = str(config_abs)

    overall_rc = 0
    with open(log_path, "a", encoding="utf-8") as log_f:
        log_f.write(
            f"# render triggered by {script_name} at "
            f"{datetime.now().isoformat(timespec='seconds')}\n"
            f"# workspace : {workspace}\n"
            f"# qmd source: {QMD_PATH}\n"
            f"# {CONFIG_PATH_ENV}: {config_abs}\n"
            f"# formats   : {sorted(formats)}\n"
        )
        for cmd in cmds:
            print(f"[reports] running: {' '.join(cmd)}  (cwd={workspace})")
            log_f.write(f"$ cd {workspace} && {' '.join(cmd)}\n")
            log_f.flush()
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(workspace),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    check=False,
                )
            except FileNotFoundError as e:
                msg = f"[reports] failed to launch quarto: {e}"
                print(msg)
                log_f.write(msg + "\n")
                if _truthy(reports_cfg.get("fail_on_error", False)):
                    raise RuntimeError(msg) from e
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

    # Report what landed where.
    output_dir = workspace / "_output"
    if overall_rc == 0:
        print(f"[reports] render complete; log: {log_path}")
        for fmt in sorted(formats):
            candidate = output_dir / f"report.{fmt}"
            if candidate.exists():
                print(f"[reports]   wrote: {candidate}")
    else:
        print(f"[reports] render finished with errors (rc={overall_rc}); "
              f"log: {log_path}")

    return overall_rc


# --- Internals -----------------------------------------------------------
def _resolve_workspace(cfg: Mapping, reports_cfg: Mapping) -> Path:
    """
    Where the render runs and where its outputs land.

    Resolution order:
      1. ``reports.output_dir`` if explicitly set in the YAML -> used verbatim.
      2. Otherwise: ``<bids_root>/derivatives/pipeline_report/``, where
         ``bids_root`` is computed the same way the pipeline scripts compute it
         (``project.root_override`` or ``$<project.root_env>``, joined with
         ``project.name``).
    """
    explicit = reports_cfg.get("output_dir")
    if explicit:
        return Path(str(explicit)).expanduser().resolve()

    proj = (cfg or {}).get("project", {}) or {}
    root_override = proj.get("root_override")
    if root_override:
        root = Path(str(root_override)).expanduser()
    else:
        root_env = proj.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(
                f"{root_env} is not set and project.root_override is not provided"
            )
        root = Path(env_val)

    name = proj.get("name")
    if not name:
        raise ValueError("project.name is required in the configuration")
    return (root / name / "derivatives" / "pipeline_report").resolve()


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
    Normalize and validate ``reports.formats``. Falls back to the default set
    on missing / empty / invalid values.
    """
    if not value:
        return set(DEFAULT_FORMATS)
    if isinstance(value, str):
        value = [value]
    normalized = {str(v).strip().lower() for v in value if str(v).strip()}
    invalid = normalized - ALL_FORMATS
    if invalid:
        print(f"[reports] ignoring unknown format(s) in reports.formats: "
              f"{sorted(invalid)}; supported: {sorted(ALL_FORMATS)}")
    chosen = normalized & ALL_FORMATS
    return chosen or set(DEFAULT_FORMATS)
