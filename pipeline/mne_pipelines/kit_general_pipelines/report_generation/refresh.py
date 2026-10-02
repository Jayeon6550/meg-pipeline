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
import csv
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping, Sequence

import yaml

try:
    from .runner import (
        QMD_PATH,
        QUARTO_YML_PATH,
        _resolve_formats,
        _resolve_workspace,
        _truthy,
        render_pipeline_report,
    )
except ImportError:  # Allow ``python path/to/refresh.py`` as well as ``-m``.
    from runner import (  # type: ignore[no-redef]
        QMD_PATH,
        QUARTO_YML_PATH,
        _resolve_formats,
        _resolve_workspace,
        _truthy,
        render_pipeline_report,
    )


CONFIG_DIR = Path(__file__).resolve().parent.parent / "pipeline_config_files"
STAMP_NAME = ".report_refresh.json"
TRIGGER_NAME = "report_template_refresh"
RETRY_DELAY_SECONDS = 60.0

# Inputs actually displayed by report.qmd. Keep legacy derivative names here so
# refreshing an older dataset also notices its saved summaries and figures.
REPORT_STAGE_DIRS = (
    "1-kit_count_sanity_check_single_channel",
    "1-kit_count_sanity_check_multi_channel",
    "sanity_check",
    "2-kit_con_to_fif",
    "2-kit_con_to_fif_manual",
    "kit2fiff",
    "3-kit_fif_plot_headshape_sensor_alignment",
    "sensor_digitization_coregistration",
    "4-kit_apply_filters",
    "filtered_data",
    "5-a-kit_compute_events_STI014",
    "5-kit_compute_events_multi_channel",
    "5-kit_compute_events_single_channel",
    "triggers_to_events",
    "6-kit_evoked_response_single_channel",
    "epochs_evoked",
    "7-kit_mri_coreg",
    "8-freesurfer_reconstruction_script",
)
REPORT_SUMMARIES = frozenset({
    "sanity_check_overview.csv", "kit2fiff_summary.csv",
    "alignment_summary.csv", "filter_summary.csv", "events_summary.csv",
    "auto_events_index.csv", "epochs_evoked_summary.csv",
    "coreg_summary.csv", "freesurfer_summary.csv",
})
REPORT_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".pdf"})
REPORT_LARGE_SUFFIXES = REPORT_FIGURE_SUFFIXES | {".fif", ".mgz", ".nii", ".gz"}


@dataclass(frozen=True)
class Target:
    config_path: Path
    cfg: Mapping
    bids_root: Path
    workspace: Path
    formats: frozenset[str]

    @property
    def stamp_path(self) -> Path:
        return self.workspace / STAMP_NAME

    def has_any_output(self) -> bool:
        return any(
            (self.workspace / "_output" / f"report.{fmt}").is_file()
            for fmt in ("html", "pdf")
        )

    def has_expected_outputs(self) -> bool:
        return all(
            (self.workspace / "_output" / f"report.{fmt}").is_file()
            for fmt in self.formats
        )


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
    stamp_path = workspace / STAMP_NAME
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
    for log_path in workspace.glob("render_log_*.txt"):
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


def _report_inputs(target: Target) -> list[Path]:
    """Files whose content or presence changes the visible report."""
    paths = [QMD_PATH, QUARTO_YML_PATH, target.config_path]
    derivatives = target.bids_root / "derivatives"
    for stage_name in REPORT_STAGE_DIRS:
        stage_dir = derivatives / stage_name
        if not stage_dir.is_dir():
            continue
        paths.extend(stage_dir.glob("config_*.yml"))
        paths.extend(
            stage_dir / summary_name for summary_name in REPORT_SUMMARIES
            if (stage_dir / summary_name).is_file()
        )
        # Figures can be nested under each subject. Their sidecars record the
        # MNE version and, for stage 3, the source FIF provenance.
        if stage_name in {
            "2-kit_con_to_fif", "2-kit_con_to_fif_manual", "kit2fiff",
            "3-kit_fif_plot_headshape_sensor_alignment",
            "sensor_digitization_coregistration",
            "5-kit_compute_events_single_channel", "triggers_to_events",
        }:
            paths.extend(
                path for path in stage_dir.rglob("*")
                if path.is_file() and (
                    path.suffix.lower() in REPORT_FIGURE_SUFFIXES
                    or path.name.lower().endswith(".png.json")
                )
            )
        if stage_name == "3-kit_fif_plot_headshape_sensor_alignment":
            audit = stage_dir / "alignment_summary.csv"
            if audit.is_file():
                with audit.open("r", encoding="utf-8-sig", newline="") as handle:
                    for row in csv.DictReader(handle):
                        source = row.get("input_fif")
                        if source:
                            paths.append(_local_data_path(source))
        if stage_name == "7-kit_mri_coreg":
            audit = stage_dir / "coreg_summary.csv"
            if audit.is_file():
                with audit.open("r", encoding="utf-8-sig", newline="") as handle:
                    for row in csv.DictReader(handle):
                        transform = row.get("trans_fif")
                        if transform:
                            paths.append(_local_data_path(transform))
                        snapshot = row.get("config_snapshot")
                        if snapshot:
                            paths.append(_local_data_path(snapshot))
                        provenance = row.get("trans_provenance")
                        if not provenance:
                            continue
                        sidecar = _local_data_path(provenance)
                        paths.append(sidecar)
                        try:
                            saved = json.loads(sidecar.read_text(encoding="utf-8"))
                            inputs = saved.get("inputs", {})
                            identities = [
                                saved.get("transform"), inputs.get("inst_fif"),
                                inputs.get("mri_image"),
                                *(inputs.get("source_t1w") or []),
                            ]
                            paths.extend(
                                _local_data_path(item["path"])
                                for item in identities
                                if isinstance(item, Mapping) and item.get("path")
                            )
                        except (OSError, ValueError, TypeError, AttributeError):
                            pass
    return sorted(set(paths))


def _local_data_path(value: str) -> Path:
    """Translate shared Windows/WSL paths before checking artifact freshness."""
    normalized = value.replace("\\", "/")
    wsl = re.fullmatch(r"/mnt/([A-Za-z])/(.+)", normalized)
    windows = re.fullmatch(r"([A-Za-z]):/(.+)", normalized)
    if os.name == "nt" and wsl:
        return Path(f"{wsl.group(1).upper()}:/{wsl.group(2)}")
    if os.name != "nt" and windows:
        root = Path(f"/mnt/{windows.group(1).lower()}")
        if root.is_dir():
            return root / windows.group(2)
    return Path(value)


def _fingerprint(target: Target) -> str:
    """Hash templates and report data, including figure inventory changes."""
    digest = hashlib.sha256()
    for path in _report_inputs(target):
        digest.update(str(path).encode("utf-8"))
        digest.update(b"\0")
        try:
            stat = path.stat()
            if path.suffix.lower() in REPORT_LARGE_SUFFIXES:
                # Large plots are immutable render inputs in normal use. Size
                # and nanosecond mtime detect replacement without rereading
                # every image on each two-second watch poll.
                digest.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode("ascii"))
            else:
                with path.open("rb") as handle:
                    while chunk := handle.read(1024 * 1024):
                        digest.update(chunk)
        except FileNotFoundError:
            digest.update(b"<missing>")
        digest.update(b"\0")
    return digest.hexdigest()


def _is_fresh(target: Target, fingerprint: str) -> bool:
    if not target.has_expected_outputs():
        return False
    try:
        stamp = json.loads(target.stamp_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(stamp, Mapping):
        return False
    stamped_formats = stamp.get("formats")
    if not isinstance(stamped_formats, list):
        return False
    return (
        stamp.get("fingerprint") == fingerprint
        and stamp.get("config_path") == str(target.config_path)
        and sorted(stamped_formats) == sorted(target.formats)
    )


def _write_stamp(target: Target, fingerprint: str) -> None:
    stamp = {
        "fingerprint": fingerprint,
        "config_path": str(target.config_path),
        "formats": sorted(target.formats),
        "rendered_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    target.workspace.mkdir(parents=True, exist_ok=True)
    temporary = target.stamp_path.with_name(f"{STAMP_NAME}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")
        temporary.replace(target.stamp_path)
    finally:
        temporary.unlink(missing_ok=True)


def _refresh(target: Target, fingerprint: str) -> bool:
    """Return true when current or successfully rendered; false on failure."""
    label = target.cfg["project"]["name"]
    if _is_fresh(target, fingerprint):
        print(f"[reports] {label}: up to date ({target.workspace})")
        return True
    print(f"[reports] {label}: refreshing from {target.config_path}")
    try:
        return_code = render_pipeline_report(
            target.cfg, target.config_path, TRIGGER_NAME
        )
    except Exception as exc:
        print(f"[reports] {label}: render failed: {exc}")
        return False
    if return_code != 0:
        print(f"[reports] {label}: render failed with exit code {return_code}")
        return False
    if not target.has_expected_outputs():
        print(
            f"[reports] {label}: render returned success, but expected "
            f"{sorted(target.formats)} output is missing; no freshness stamp written"
        )
        return False
    try:
        after = _fingerprint(target)
        if after != fingerprint:
            print(
                f"[reports] {label}: an input changed during rendering; "
                "will refresh again on the next check"
            )
            return False
        _write_stamp(target, fingerprint)
    except OSError as exc:
        print(f"[reports] {label}: could not record freshness: {exc}")
        return False
    print(f"[reports] {label}: refreshed {target.workspace / '_output'}")
    return True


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
        failed = not _refresh(target, fingerprint) or failed
    return 1 if failed else 0


def _watch(explicit: Sequence[Path], *, interval: float, debounce: float) -> int:
    print(
        f"[reports] watching templates, configs, summaries, and figures "
        f"every {interval:g}s; press Ctrl+C to stop"
    )
    observed: dict[Path, str] = {}
    changed_at: dict[Path, float] = {}
    failed_attempt: dict[Path, tuple[str, float]] = {}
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
                    and now - last_failure[1] < RETRY_DELAY_SECONDS
                ):
                    continue
                if not _refresh(target, fingerprint):
                    failed_attempt[path] = (fingerprint, time.monotonic())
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
