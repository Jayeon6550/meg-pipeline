"""Refresh existing dataset reports when their inputs change.

Run from the repository root with::

    python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh
    python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh \
        --config pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml
    python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh --watch

Without ``--config``, only enabled configs with an existing rendered report are
considered. No pipeline processing stage is run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

import yaml

try:
    from . import freshness
    from .runner import (
        RENDER_DEFERRED,
        RENDER_TIMED_OUT,
        _resolve_formats,
        _resolve_workspace,
        _truthy,
        render_pipeline_report,
    )
except ImportError:  # Allow ``python path/to/refresh.py`` as well as ``-m``.
    import freshness  # type: ignore[no-redef]
    from runner import (  # type: ignore[no-redef]
        RENDER_DEFERRED,
        RENDER_TIMED_OUT,
        _resolve_formats,
        _resolve_workspace,
        _truthy,
        render_pipeline_report,
    )


CONFIG_DIR = Path(__file__).resolve().parent.parent / "pipeline_config_files"
STAMP_NAME = freshness.STAMP_NAME
TRIGGER_NAME = "report_template_refresh"
RETRY_DELAY_SECONDS = 60.0
# A deferred render (another process holds the lock) is re-checked sooner than
# a failed one: the lock holder is expected to publish within a render or two.
DEFERRED_RETRY_SECONDS = 10.0



@dataclass(frozen=True)
class Target:
    config_path: Path
    cfg: Mapping
    bids_root: Path
    workspace: Path
    formats: frozenset[str]

    @property
    def stamp_path(self) -> Path:
        return freshness.stamp_path(self.workspace)

    def has_any_output(self) -> bool:
        return any(
            (self.workspace / "_output" / f"report.{fmt}").is_file()
            for fmt in ("html",)
        )

    def has_expected_outputs(self) -> bool:
        return freshness.has_expected_outputs(self.workspace, self.formats)


def _bids_root(cfg: Mapping, config_path: Path) -> Path:
    project = cfg.get("project", {}) or {}
    if not isinstance(project, Mapping):
        raise ValueError("project must be a mapping")
    name = project.get("name")
    if not name:
        raise ValueError("project.name is required")
    if project.get("root_override"):
        parent = Path(os.path.expandvars(str(project["root_override"]))).expanduser()
        if not parent.is_absolute():
            parent = config_path.parent / parent
    else:
        env_name = str(project.get("root_env", "MEG_DATA"))
        env_value = os.getenv(env_name)
        if not env_value:
            raise ValueError(f"{env_name} is not set")
        parent = Path(env_value).expanduser()
        if not parent.is_absolute():
            parent = config_path.parent / parent
    return (parent / str(name)).resolve()


def _load_target(path: Path, *, require_existing_report: bool, quiet: bool) -> Target | None:
    try:
        config_path = path.expanduser().resolve(strict=True)
        with config_path.open("r", encoding="utf-8") as handle:
            cfg = yaml.safe_load(handle) or {}
        if not isinstance(cfg, Mapping):
            raise ValueError("YAML root must be a mapping")
        reports = cfg.get("reports", {}) or {}
        if not isinstance(reports, Mapping):
            raise ValueError("reports must be a mapping")
        if not _truthy(reports.get("enabled", False)):
            if not quiet:
                print(f"[reports] skip {config_path}: reports.enabled is false or absent")
            return None
        scripts = reports.get("scripts", {}) or {}
        if not isinstance(scripts, Mapping):
            raise ValueError("reports.scripts must be a mapping")
        if not _truthy(scripts.get(TRIGGER_NAME, True)):
            if not quiet:
                print(f"[reports] skip {config_path}: {TRIGGER_NAME} is disabled")
            return None
        bids_root = _bids_root(cfg, config_path)
        if not bids_root.is_dir():
            if not quiet:
                print(f"[reports] skip {config_path}: dataset does not exist: {bids_root}")
            return None
        workspace = _resolve_workspace(cfg, reports, config_path)
        target = Target(
            config_path=config_path,
            cfg=cfg,
            bids_root=bids_root,
            workspace=workspace,
            formats=frozenset(_resolve_formats(reports.get("formats"))),
        )
        if require_existing_report and not target.has_any_output():
            if not quiet:
                print(f"[reports] skip {config_path}: no existing report in {workspace}")
            return None
        return target
    except (OSError, TypeError, ValueError, yaml.YAMLError) as exc:
        if not quiet:
            print(f"[reports] skip {path}: {exc}")
        return None


def _config_paths(explicit: Sequence[Path]) -> list[Path]:
    if explicit:
        return list(dict.fromkeys(explicit))
    return sorted((*CONFIG_DIR.glob("*.yml"), *CONFIG_DIR.glob("*.yaml")))


def _targets(explicit: Sequence[Path], *, quiet: bool) -> list[Target]:
    by_workspace: dict[Path, list[Target]] = {}
    for path in _config_paths(explicit):
        target = _load_target(
            path,
            require_existing_report=not bool(explicit),
            quiet=quiet,
        )
        if target is None:
            continue
        by_workspace.setdefault(target.workspace, []).append(target)
    targets: list[Target] = []
    for workspace, candidates in by_workspace.items():
        if len(candidates) == 1:
            targets.append(candidates[0])
            continue
        if explicit:
            chosen = candidates[0]
            if not quiet:
                print(
                    f"[reports] multiple requested configs use {workspace}; "
                    f"using the first: {chosen.config_path}"
                )
        else:
            chosen = _current_report_config(candidates)
            if chosen is None:
                if not quiet:
                    options = ", ".join(str(item.config_path) for item in candidates)
                    print(
                        f"[reports] skip ambiguous report at {workspace}; "
                        f"use --config to choose between: {options}"
                    )
                continue
            if not quiet:
                print(
                    f"[reports] {workspace}: using config from the most "
                    f"recent successful render: {chosen.config_path}"
                )
        targets.append(chosen)
    return targets


def _current_report_config(candidates: Sequence[Target]) -> Target | None:
    """Choose the config that most recently produced this shared workspace."""
    workspace = candidates[0].workspace
    known = {target.config_path: target for target in candidates}
    stamped: tuple[float, Target] | None = None
    stamp_path = freshness.stamp_path(workspace)
    if not stamp_path.is_file() and (workspace / ".report_refresh.json").is_file():
        stamp_path = workspace / ".report_refresh.json"  # layout before 2026-10-07
    try:
        stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
        if not isinstance(stamp, Mapping):
            raise ValueError("invalid freshness stamp")
        if stamp.get("config_path"):
            path = Path(stamp["config_path"]).expanduser().resolve()
            if path in known:
                stamped = (stamp_path.stat().st_mtime, known[path])
    except (OSError, ValueError, TypeError):
        pass
    logs: list[tuple[float, Path]] = []
    for log_path in list((workspace / freshness.LOG_DIR).glob("render_log_*.txt")) + list(workspace.glob("render_log_*.txt")):
        try:
            logs.append((log_path.stat().st_mtime, log_path))
        except OSError:
            continue
    for modified, log_path in sorted(logs, reverse=True):
        if stamped is not None and modified <= stamped[0]:
            break
        try:
            body = log_path.read_text(encoding="utf-8")
            exit_codes = [
                line.removeprefix("# exit code: ").strip()
                for line in body.splitlines()
                if line.startswith("# exit code: ")
            ]
            if not exit_codes or any(code != "0" for code in exit_codes):
                continue
            config_lines = [
                line.removeprefix("# KIT_PIPELINE_CONFIG_PATH: ").strip()
                for line in body.splitlines()
                if line.startswith("# KIT_PIPELINE_CONFIG_PATH: ")
            ]
            if config_lines:
                path = Path(config_lines[-1]).expanduser().resolve()
                if path in known:
                    return known[path]
        except (OSError, ValueError):
            continue
    return stamped[1] if stamped is not None else None


def _fingerprint(target: Target) -> str:
    """Hash templates and report data (shared with the pipeline stages)."""
    return freshness.fingerprint(target.bids_root, target.config_path)


def _is_fresh(target: Target, fingerprint: str) -> bool:
    return freshness.is_fresh(
        target.workspace, target.config_path, target.formats, fingerprint
    )


def _write_stamp(target: Target, fingerprint: str) -> None:
    freshness.write_stamp(
        target.workspace, target.config_path, target.formats, fingerprint,
        rendered_by=TRIGGER_NAME,
    )


REFRESH_OK = 0        # up to date, or rendered and stamped
REFRESH_FAILED = 1    # render failed; retry after RETRY_DELAY_SECONDS
REFRESH_DEFERRED = 2  # another process is rendering; re-check soon


def _refresh(target: Target, fingerprint: str) -> int:
    """Return REFRESH_OK, REFRESH_FAILED or REFRESH_DEFERRED."""
    label = target.cfg["project"]["name"]
    if _is_fresh(target, fingerprint):
        print(f"[reports] {label}: up to date ({target.workspace})")
        return REFRESH_OK
    print(f"[reports] {label}: refreshing from {target.config_path}")
    try:
        return_code = render_pipeline_report(
            target.cfg, target.config_path, TRIGGER_NAME
        )
    except Exception as exc:
        print(f"[reports] {label}: render failed: {exc}")
        return REFRESH_FAILED
    if return_code == RENDER_DEFERRED:
        print(
            f"[reports] {label}: another process is rendering this report; "
            "it will pick up the current inputs"
        )
        return REFRESH_DEFERRED
    if return_code == RENDER_TIMED_OUT:
        print(f"[reports] {label}: render timed out and was killed; will retry")
        return REFRESH_FAILED
    if return_code != 0:
        print(f"[reports] {label}: render failed with exit code {return_code}")
        return REFRESH_FAILED
    # The report is HTML only; require it.
    required = ["html"] if "html" in target.formats else sorted(target.formats)
    if not freshness.has_expected_outputs(target.workspace, required):
        print(
            f"[reports] {label}: render returned success, but expected "
            f"{required} output is missing; no freshness stamp written"
        )
        return REFRESH_FAILED
    if not target.has_expected_outputs():
        present = [f for f in sorted(target.formats) if freshness.has_expected_outputs(target.workspace, [f])]
        print(f"[reports] {label}: published {present}; "
              f"{[f for f in sorted(target.formats) if f not in present]} failed to render (see the render log)")
    try:
        after = _fingerprint(target)
        if after != fingerprint:
            # The runner re-renders when inputs change under it and stamps the
            # fingerprint it finally rendered; trust that stamp when present.
            if _is_fresh(target, after):
                print(f"[reports] {label}: refreshed {target.workspace / '_output'}")
                return REFRESH_OK
            print(
                f"[reports] {label}: an input changed during rendering; "
                "will refresh again on the next check"
            )
            return REFRESH_FAILED
        if not _is_fresh(target, fingerprint):
            _write_stamp(target, fingerprint)
    except OSError as exc:
        print(f"[reports] {label}: could not record freshness: {exc}")
        return REFRESH_FAILED
    print(f"[reports] {label}: refreshed {target.workspace / '_output'}")
    return REFRESH_OK


def _once(explicit: Sequence[Path]) -> int:
    targets = _targets(explicit, quiet=False)
    if not targets:
        print("[reports] no eligible datasets found")
        return 1
    failed = False
    for target in targets:
        try:
            fingerprint = _fingerprint(target)
        except OSError as exc:
            print(f"[reports] {target.config_path}: cannot read inputs: {exc}")
            failed = True
            continue
        failed = _refresh(target, fingerprint) != REFRESH_OK or failed
    return 1 if failed else 0


def _watch(explicit: Sequence[Path], *, interval: float, debounce: float) -> int:
    print(
        f"[reports] watching templates, configs, summaries, and figures "
        f"every {interval:g}s; press Ctrl+C to stop"
    )
    observed: dict[Path, str] = {}
    changed_at: dict[Path, float] = {}
    failed_attempt: dict[Path, tuple[str, float, float]] = {}
    watched: set[Path] = set()
    try:
        while True:
            targets = _targets(explicit, quiet=True)
            now = time.monotonic()
            active = {target.config_path for target in targets}
            for target in targets:
                if target.config_path not in watched:
                    print(f"[reports] watching {target.cfg['project']['name']}: {target.workspace}")
            for path in watched - active:
                print(f"[reports] no longer watching {path}")
            watched = active
            for path in set(observed) - active:
                observed.pop(path, None)
                changed_at.pop(path, None)
                failed_attempt.pop(path, None)
            for target in targets:
                try:
                    fingerprint = _fingerprint(target)
                except OSError as exc:
                    print(f"[reports] {target.config_path}: cannot read inputs: {exc}")
                    continue
                path = target.config_path
                if observed.get(path) != fingerprint:
                    observed[path] = fingerprint
                    changed_at[path] = now
                    failed_attempt.pop(path, None)
                if now - changed_at[path] < debounce:
                    continue
                if _is_fresh(target, fingerprint):
                    continue
                last_failure = failed_attempt.get(path)
                if (
                    last_failure is not None
                    and last_failure[0] == fingerprint
                    and now - last_failure[1] < last_failure[2]
                ):
                    continue
                outcome = _refresh(target, fingerprint)
                if outcome == REFRESH_FAILED:
                    failed_attempt[path] = (fingerprint, time.monotonic(), RETRY_DELAY_SECONDS)
                elif outcome == REFRESH_DEFERRED:
                    failed_attempt[path] = (fingerprint, time.monotonic(), DEFERRED_RETRY_SECONDS)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[reports] watcher stopped")
        return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", action="append", type=Path, default=[],
        help="Dataset YAML config; repeat for multiple datasets. By default, "
             "discover configs with existing reports.",
    )
    parser.add_argument(
        "--watch", action="store_true",
        help="Keep checking for changes and refresh reports automatically.",
    )
    parser.add_argument(
        "--interval", type=float, default=2.0,
        help="Seconds between checks in watch mode (default: 2).",
    )
    parser.add_argument(
        "--debounce", type=float, default=2.0,
        help="Seconds to wait for edits to settle in watch mode (default: 2).",
    )
    args = parser.parse_args(argv)
    if args.interval <= 0 or args.debounce < 0:
        parser.error("--interval must be positive and --debounce nonnegative")
    if args.watch:
        return _watch(args.config, interval=args.interval, debounce=args.debounce)
    return _once(args.config)


if __name__ == "__main__":
    sys.exit(main())
