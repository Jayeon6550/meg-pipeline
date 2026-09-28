#!/usr/bin/env python3
"""Run FreeSurfer recon-all for BIDS subjects selected by the pipeline YAML.

On Windows this entry point forwards the run into the configured WSL distro;
the reconstruction itself and all FreeSurfer commands run inside Linux.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import queue
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


SCRIPT_NAME = "8-freesurfer_reconstruction_script"
SCRIPT_VERSION = "2.1"
DEFAULT_WSL_DISTRO = "Ubuntu-22.04"
MEMORY_GIB_PER_ADDITIONAL_SUBJECT = 4.0
MIN_SINGLE_RECON_MEMORY_GIB = 8.0
MEMORY_RESERVE_FRACTION = 0.10
MIN_MEMORY_RESERVE_GIB = 2.0
WINDOWS_PATH_RE = re.compile(r"^([A-Za-z]):[\\/](.*)$")
SUBJECT_RE = re.compile(r"^sub-[A-Za-z0-9]+$")
SUCCESS_RE = re.compile(r"recon-all.*(?:finished without error|exited without errors)", re.I)
REQUIRED_OUTPUTS = (
    "mri/orig/001.mgz",
    "mri/T1.mgz",
    "mri/brain.mgz",
    "mri/aseg.mgz",
    "surf/lh.white",
    "surf/rh.white",
    "surf/lh.pial",
    "surf/rh.pial",
    "label/lh.aparc.annot",
    "label/rh.aparc.annot",
    "stats/aseg.stats",
)

SUMMARY_FIELDS = (
    "run_id",
    "config_path",
    "start_time_utc",
    "end_time_utc",
    "subject",
    "t1_path",
    "subjects_dir",
    "freesurfer_subject_dir",
    "status",
    "action",
    "exit_code",
    "elapsed_seconds",
    "recon_all_log",
    "pipeline_log",
    "completion_marker",
    "command",
    "message",
    "parallel_jobs",
    "threads_per_subject",
    "resource_plan",
    "hostname",
    "slurm_job_id",
    "slurm_array_task_id",
    "freesurfer_version",
)

_ACTIVE_PROCESSES: set[subprocess.Popen[Any]] = set()
_PROCESS_LOCK = threading.Lock()


def _is_windows_host() -> bool:
    return os.name == "nt"


def _windows_to_wsl_path(value: str) -> str:
    """Translate a normal Windows drive path to WSL's default /mnt mount."""
    match = WINDOWS_PATH_RE.match(value)
    if not match:
        return value
    drive, rest = match.groups()
    return f"/mnt/{drive.lower()}/{rest.replace(chr(92), '/').lstrip('/')}"


def _windows_path_argument(value: str) -> str:
    """Resolve relative path options against the Windows launch directory."""
    if WINDOWS_PATH_RE.match(value):
        return _windows_to_wsl_path(value)
    return _windows_to_wsl_path(str(Path(value).expanduser().resolve()))


def _dispatch_windows_to_wsl(argv: list[str]) -> int:
    """Bridge a local debugpy launch into WSL without doing work on Windows."""
    wsl = shutil.which("wsl.exe") or "wsl.exe"
    distro = os.environ.get("FREESURFER_WSL_DISTRO") or DEFAULT_WSL_DISTRO
    script_path = _windows_to_wsl_path(str(Path(__file__).resolve()))
    try:
        cwd = _windows_to_wsl_path(str(Path.cwd().resolve()))
    except OSError:
        cwd = str(Path(script_path).parent)

    path_options = {
        "-c",
        "--config",
        "--bids-root",
        "--subjects-dir",
        "--freesurfer-home",
        "--license-file",
    }
    wsl_argv: list[str] = []
    translate_next = False
    for item in argv:
        if translate_next:
            wsl_argv.append(_windows_path_argument(item))
            translate_next = False
            continue
        if item in path_options:
            wsl_argv.append(item)
            translate_next = True
        elif item.startswith("--config="):
            wsl_argv.append("--config=" + _windows_path_argument(item.split("=", 1)[1]))
        else:
            wsl_argv.append(item)

    env_assignments: list[str] = []
    path_environment = {
        "MEG_DATA",
        "FS_LICENSE",
        "FREESURFER_HOME",
        "FREESURFER_SUBJECTS_DIR",
    }
    for key in sorted(path_environment):
        value = os.environ.get(key)
        if value:
            env_assignments.append(f"{key}={_windows_to_wsl_path(value)}")
    for key in ("FREESURFER_JOBS", "FREESURFER_THREADS_PER_SUBJECT"):
        value = os.environ.get(key)
        if value:
            env_assignments.append(f"{key}={value}")

    command = [wsl, "-d", distro, "--cd", cwd, "--exec", "env"]
    command.extend(env_assignments)
    command.extend(["python3", script_path, *wsl_argv])
    print(f"Launching {SCRIPT_NAME} in WSL distro {distro}...", flush=True)
    try:
        return subprocess.call(command)
    except FileNotFoundError as exc:
        print(f"ERROR: Could not start WSL ({exc}).", file=sys.stderr)
        return 2


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _truthy(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _labels(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(value, Iterable):
        raise ValueError("subjects.include and subjects.exclude must be lists or comma-separated strings")
    return [str(item).strip() for item in value if str(item).strip()]


def _normalize_subject(value: str) -> str:
    label = re.sub(r"\s+", "", str(value))
    if not label.startswith("sub-"):
        label = f"sub-{label}"
    if not SUBJECT_RE.fullmatch(label):
        raise ValueError(f"Invalid BIDS subject label: {value!r}")
    return label


def _natural_key(value: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", value)]


def _resolve_path(value: Any, relative_to: Path) -> Path | None:
    if value in (None, ""):
        return None
    text = os.path.expandvars(os.path.expanduser(str(value)))
    text = _windows_to_wsl_path(text)
    path = Path(text)
    if not path.is_absolute():
        path = relative_to / path
    return path.resolve()


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("PyYAML is required in WSL; install it with `python3 -m pip install pyyaml`.") from exc
    with path.open("r", encoding="utf-8") as stream:
        result = yaml.safe_load(stream) or {}
    if not isinstance(result, dict):
        raise ValueError(f"Pipeline config must contain a YAML mapping: {path}")
    return result


def _positive_int(name: str, value: Any, default: int) -> int:
    if value in (None, ""):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive integer (got {value!r})") from exc
    if parsed < 1:
        raise ValueError(f"{name} must be a positive integer (got {value!r})")
    return parsed


def _file_integer(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def _cgroup_directories(controller: str) -> list[Path]:
    """Return the current cgroup and its ancestors for a v1 or v2 controller."""
    process_paths: dict[str, str] = {}
    try:
        for line in Path("/proc/self/cgroup").read_text(encoding="ascii").splitlines():
            hierarchy, controllers, path = line.split(":", 2)
            if hierarchy == "0" and not controllers:
                process_paths["unified"] = path
            else:
                for item in controllers.split(","):
                    process_paths[item] = path
    except (OSError, ValueError):
        pass

    result: list[Path] = []
    try:
        mount_lines = Path("/proc/self/mountinfo").read_text(encoding="ascii").splitlines()
    except OSError:
        mount_lines = []
    for line in mount_lines:
        try:
            before, after = line.split(" - ", 1)
            mount_fields = before.split()
            fs_fields = after.split()
            fs_type = fs_fields[0]
            if fs_type == "cgroup2":
                cgroup_path = process_paths.get("unified")
            else:
                if fs_type != "cgroup":
                    continue
                options = set(fs_fields[2].split(","))
                cgroup_path = process_paths.get(controller)
                if controller not in options:
                    continue
            if cgroup_path is None:
                continue

            unescape = lambda value: re.sub(
                r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), value
            )
            mount_root = unescape(mount_fields[3]).rstrip("/") or "/"
            mount_point = Path(unescape(mount_fields[4]))
            if cgroup_path == mount_root:
                relative = ""
            elif mount_root == "/" and cgroup_path.startswith("/"):
                relative = cgroup_path.lstrip("/")
            elif cgroup_path.startswith(mount_root + "/"):
                relative = cgroup_path[len(mount_root) + 1 :]
            else:
                continue

            current = mount_point / relative
            while current == mount_point or mount_point in current.parents:
                if current not in result:
                    result.append(current)
                if current == mount_point:
                    break
                current = current.parent
        except (IndexError, ValueError):
            continue

    if result:
        return result
    if controller == "cpu":
        return [Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/cpu")]
    if controller == "memory":
        return [Path("/sys/fs/cgroup"), Path("/sys/fs/cgroup/memory")]
    return []


def _available_cpu_count() -> int:
    """Respect Linux CPU affinity and cgroup quotas when available."""
    try:
        count = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        count = os.cpu_count() or 1

    quota_counts: list[int] = []
    for directory in _cgroup_directories("cpu"):
        try:
            quota, period = (directory / "cpu.max").read_text(encoding="ascii").split()[:2]
            if quota != "max" and int(period) > 0:
                quota_counts.append(max(1, math.floor(int(quota) / int(period))))
        except (OSError, ValueError):
            quota = _file_integer(directory / "cpu.cfs_quota_us")
            period = _file_integer(directory / "cpu.cfs_period_us")
            if quota is not None and quota > 0 and period:
                quota_counts.append(max(1, math.floor(quota / period)))
    if quota_counts:
        count = min(count, *quota_counts)
    return max(1, count)


def _available_memory_gib() -> tuple[float | None, float | None]:
    """Return available and total memory, including visible cgroup limits."""
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, value = line.split(":", 1)
            if key in {"MemTotal", "MemAvailable"}:
                values[key] = int(value.strip().split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    total_bytes = values.get("MemTotal")
    available_bytes = values.get("MemAvailable")

    cgroup_limits: list[int] = []
    cgroup_available: list[int] = []
    for directory in _cgroup_directories("memory"):
        limit = _file_integer(directory / "memory.max")
        if limit is None:
            limit = _file_integer(directory / "memory.limit_in_bytes")
        if limit is None or not 0 < limit < 1_000_000_000_000_000:
            continue
        cgroup_limits.append(limit)
        usage = _file_integer(directory / "memory.current")
        if usage is None:
            usage = _file_integer(directory / "memory.usage_in_bytes")
        cgroup_available.append(max(0, limit - usage) if usage is not None else limit)
    if cgroup_limits:
        cgroup_limit = min(cgroup_limits)
        total_bytes = cgroup_limit if total_bytes is None else min(total_bytes, cgroup_limit)
        cgroup_free = min(cgroup_available)
        available_bytes = cgroup_free if available_bytes is None else min(available_bytes, cgroup_free)

    gib = 1024 ** 3
    available_gib = available_bytes / gib if available_bytes is not None else None
    total_gib = total_bytes / gib if total_bytes is not None else None
    return available_gib, total_gib


def _parallelism_plan(
    subject_count: int,
    jobs_override: Any,
    threads_override: Any,
) -> tuple[int, int, str]:
    detected_cpus = _available_cpu_count()
    slurm_cpus = os.environ.get("SLURM_CPUS_PER_TASK", "")
    cpu_capacity = min(detected_cpus, int(slurm_cpus)) if slurm_cpus.isdigit() and int(slurm_cpus) > 0 else detected_cpus
    reserved_cpus = 1 if cpu_capacity > 1 else 0
    usable_cpus = max(1, cpu_capacity - reserved_cpus)

    available_gib, total_gib = _available_memory_gib()
    slurm_memory_mb = os.environ.get("SLURM_MEM_PER_NODE", "")
    if not slurm_memory_mb.isdigit():
        slurm_memory_cpu_mb = os.environ.get("SLURM_MEM_PER_CPU", "")
        if slurm_memory_cpu_mb.isdigit() and slurm_cpus.isdigit():
            slurm_memory_mb = str(int(slurm_memory_cpu_mb) * int(slurm_cpus))
    if slurm_memory_mb.isdigit() and int(slurm_memory_mb) > 0:
        slurm_memory_gib = int(slurm_memory_mb) / 1024
        available_gib = slurm_memory_gib if available_gib is None else min(available_gib, slurm_memory_gib)
        total_gib = slurm_memory_gib if total_gib is None else min(total_gib, slurm_memory_gib)

    if available_gib is None:
        memory_jobs = usable_cpus
        memory_description = "memory capacity unavailable"
    else:
        reserve_gib = max(MIN_MEMORY_RESERVE_GIB, (total_gib or available_gib) * MEMORY_RESERVE_FRACTION)
        usable_memory_gib = max(0.0, available_gib - reserve_gib)
        if usable_memory_gib < MIN_SINGLE_RECON_MEMORY_GIB:
            memory_jobs = 1
            memory_note = f"; below {MIN_SINGLE_RECON_MEMORY_GIB:g} GiB for one recon, limiting to one"
        else:
            memory_jobs = 1 + int(
                (usable_memory_gib - MIN_SINGLE_RECON_MEMORY_GIB) // MEMORY_GIB_PER_ADDITIONAL_SUBJECT
            )
            memory_note = ""
        memory_description = (
            f"{available_gib:.1f} GiB available, reserving {reserve_gib:.1f} GiB, "
            f"budgeting {MIN_SINGLE_RECON_MEMORY_GIB:g} GiB for the first subject and "
            f"{MEMORY_GIB_PER_ADDITIONAL_SUBJECT:g} GiB for each additional one{memory_note}"
        )

    subject_limit = max(1, min(subject_count, usable_cpus, memory_jobs))
    explicit_jobs = jobs_override not in (None, "")
    explicit_threads = threads_override not in (None, "")
    jobs_value = _positive_int("jobs", jobs_override, 1) if explicit_jobs else None
    threads_value = _positive_int("threads", threads_override, 1) if explicit_threads else None

    if explicit_jobs and explicit_threads:
        jobs, threads = jobs_value, threads_value
    elif explicit_jobs:
        jobs = jobs_value
        active_jobs = max(1, min(jobs, subject_count))
        threads = max(1, usable_cpus // active_jobs)
    elif explicit_threads:
        threads = threads_value
        jobs = max(1, min(subject_limit, usable_cpus // threads))
    else:
        jobs = subject_limit
        threads = max(1, usable_cpus // jobs)

    if explicit_jobs and explicit_threads:
        mode = "explicit"
    elif explicit_jobs or explicit_threads:
        mode = "partly configured"
    else:
        mode = "automatic"
    details = (
        f"{mode}: {jobs} subject job(s) x {threads} thread(s); "
        f"{detected_cpus} CPU(s) detected, reserving {reserved_cpus}; {memory_description}"
    )
    return jobs, threads, details


@dataclass(frozen=True)
class RunSettings:
    config_path: Path
    project_name: str
    bids_root: Path
    subjects_dir: Path
    freesurfer_home: Path | None
    license_file: Path | None
    jobs: int
    threads: int
    resource_plan: str
    force: bool
    dry_run: bool
    subjects: tuple[str, ...]
    hostname: str
    slurm_job_id: str
    slurm_array_task_id: str


def _resolve_freesurfer_home(config_value: Any, config_path: Path) -> Path | None:
    configured = _resolve_path(config_value, config_path.parent)
    if configured is not None:
        return configured
    from_environment = _resolve_path(os.environ.get("FREESURFER_HOME"), Path.cwd())
    if from_environment is not None:
        return from_environment
    install_root = Path("/usr/local/freesurfer")
    if install_root.is_dir():
        candidates = sorted(
            (entry for entry in install_root.iterdir() if (entry / "SetUpFreeSurfer.sh").is_file()),
            key=lambda entry: _natural_key(entry.name),
        )
        if candidates:
            return candidates[-1].resolve()
    return None


def _load_settings(args: argparse.Namespace) -> tuple[RunSettings | None, bool]:
    config_path = Path(args.config).expanduser().resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    config = _load_yaml(config_path)
    freesurfer = config.get("freesurfer", {}) or {}
    if not isinstance(freesurfer, dict):
        raise ValueError("freesurfer must be a YAML mapping")
    if not _truthy(freesurfer.get("enabled"), False):
        return None, False

    project = config.get("project", {}) or {}
    if not isinstance(project, dict):
        raise ValueError("project must be a YAML mapping")
    project_name = str(project.get("name", "")).strip()
    if not project_name:
        raise ValueError("project.name is required in the pipeline config")

    if args.bids_root:
        bids_root = Path(args.bids_root).expanduser().resolve()
    else:
        root_override = project.get("root_override")
        if root_override:
            project_parent = _resolve_path(root_override, config_path.parent)
        else:
            root_env = str(project.get("root_env", "MEG_DATA"))
            root_value = os.environ.get(root_env)
            if not root_value:
                raise ValueError(f"{root_env} is not set and project.root_override is not provided")
            project_parent = _resolve_path(root_value, Path.cwd())
        assert project_parent is not None
        bids_root = (project_parent / project_name).resolve()
    if not bids_root.is_dir():
        raise FileNotFoundError(f"BIDS root does not exist: {bids_root}")

    subject_config = config.get("subjects", {}) or {}
    if not isinstance(subject_config, dict):
        raise ValueError("subjects must be a YAML mapping")
    requested = [_normalize_subject(value) for value in _labels(subject_config.get("include"))]
    excluded = {_normalize_subject(value) for value in _labels(subject_config.get("exclude"))}
    if requested:
        candidates = requested
    else:
        candidates = [
            path.name
            for path in bids_root.glob("sub-*")
            if path.is_dir() and SUBJECT_RE.fullmatch(path.name)
        ]
    subjects = tuple(sorted(dict.fromkeys(subject for subject in candidates if subject not in excluded), key=_natural_key))
    if not subjects:
        raise ValueError("No BIDS subjects matched subjects.include / subjects.exclude in the config")

    subjects_dir = _resolve_path(
        args.subjects_dir
        or freesurfer.get("subjects_dir")
        or os.environ.get("FREESURFER_SUBJECTS_DIR"),
        bids_root,
    )
    if subjects_dir is None:
        subjects_dir = bids_root / "derivatives" / SCRIPT_NAME / "subjects"

    fs_home = _resolve_freesurfer_home(args.freesurfer_home or freesurfer.get("freesurfer_home"), config_path)
    license_file = _resolve_path(
        args.license_file or freesurfer.get("license_file") or os.environ.get("FS_LICENSE"),
        config_path.parent,
    )
    if license_file is None and fs_home is not None and (fs_home / "license.txt").is_file():
        license_file = fs_home / "license.txt"
    if license_file is None and Path("/home/license.txt").is_file():
        license_file = Path("/home/license.txt")

    configured_threads = args.threads
    if configured_threads in (None, ""):
        configured_threads = freesurfer.get("threads_per_subject")
    if configured_threads in (None, ""):
        configured_threads = os.environ.get("FREESURFER_THREADS_PER_SUBJECT")
    configured_jobs = args.jobs
    if configured_jobs in (None, ""):
        configured_jobs = freesurfer.get("jobs")
    if configured_jobs in (None, ""):
        configured_jobs = os.environ.get("FREESURFER_JOBS")
    jobs, threads, resource_plan = _parallelism_plan(
        subject_count=len(subjects),
        jobs_override=configured_jobs,
        threads_override=configured_threads,
    )

    return (
        RunSettings(
            config_path=config_path,
            project_name=project_name,
            bids_root=bids_root,
            subjects_dir=subjects_dir,
            freesurfer_home=fs_home,
            license_file=license_file,
            jobs=jobs,
            threads=threads,
            resource_plan=resource_plan,
            force=args.force or _truthy(freesurfer.get("force"), False),
            dry_run=args.dry_run or _truthy(freesurfer.get("dry_run"), False),
            subjects=subjects,
            hostname=socket.getfqdn() or socket.gethostname(),
            slurm_job_id=os.environ.get("SLURM_JOB_ID", ""),
            slurm_array_task_id=os.environ.get("SLURM_ARRAY_TASK_ID", ""),
        ),
        True,
    )


def _freesurfer_command(command: list[str], settings: RunSettings) -> list[str]:
    if settings.freesurfer_home is None:
        return command
    setup = settings.freesurfer_home / "SetUpFreeSurfer.sh"
    if not setup.is_file():
        raise FileNotFoundError(f"FreeSurfer setup script not found: {setup}")
    shell_code = (
        'set +u; export FREESURFER_HOME="$1"; '
        'source "$1/SetUpFreeSurfer.sh" >/dev/null || exit $?; '
        'shift; export SUBJECTS_DIR="$1"; shift; exec "$@"'
    )
    return [
        "bash",
        "-c",
        shell_code,
        "kidlang-freesurfer",
        str(settings.freesurfer_home),
        str(settings.subjects_dir),
        *command,
    ]


def _base_environment(settings: RunSettings) -> dict[str, str]:
    env = os.environ.copy()
    env["SUBJECTS_DIR"] = str(settings.subjects_dir)
    env["OMP_NUM_THREADS"] = str(settings.threads)
    env["ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS"] = str(settings.threads)
    env["MKL_NUM_THREADS"] = str(settings.threads)
    env["OPENBLAS_NUM_THREADS"] = str(settings.threads)
    if settings.freesurfer_home is not None:
        env["FREESURFER_HOME"] = str(settings.freesurfer_home)
    if settings.license_file is not None:
        if not settings.license_file.is_file():
            raise FileNotFoundError(f"FreeSurfer license file not found: {settings.license_file}")
        env["FS_LICENSE"] = str(settings.license_file)
    return env


def _run_version(settings: RunSettings, env: dict[str, str]) -> str:
    executable = ["recon-all", "-version"]
    command = _freesurfer_command(executable, settings)
    if settings.freesurfer_home is None and shutil.which("recon-all") is None:
        raise FileNotFoundError("recon-all was not found. Set freesurfer.freesurfer_home or install FreeSurfer in WSL.")
    completed = subprocess.run(command, env=env, text=True, capture_output=True, timeout=30, check=False)
    output = (completed.stdout + "\n" + completed.stderr).strip()
    version = next((line.strip() for line in output.splitlines() if line.strip()), "")
    if completed.returncode != 0 or not version:
        raise RuntimeError(f"Could not query `recon-all -version` (exit {completed.returncode}): {output[-1000:]}")
    return version


def _completion_status(subject_dir: Path) -> tuple[bool, str]:
    scripts = subject_dir / "scripts"
    done_file = scripts / "recon-all.done"
    error_file = scripts / "recon-all.error"
    log_file = scripts / "recon-all.log"
    issues: list[str] = []
    if not done_file.is_file():
        issues.append("missing scripts/recon-all.done")
    if error_file.exists():
        issues.append("scripts/recon-all.error exists")
    try:
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-100:]
    except OSError:
        lines = []
    if not any(SUCCESS_RE.search(line) for line in lines):
        issues.append("no successful completion line in the last 100 recon-all log lines")
    for relative in REQUIRED_OUTPUTS:
        output = subject_dir / relative
        try:
            valid = output.is_file() and output.stat().st_size > 0
        except OSError:
            valid = False
        if not valid:
            issues.append(f"missing or empty {relative}")
    if issues:
        return False, "; ".join(issues)
    return True, "done marker, successful final log line, no error marker, and all required outputs verified"


def _active_freesurfer_pids(subject: str, fs_subject_dir: Path) -> list[int]:
    """Find FreeSurfer worker processes associated with this subject on Linux."""
    subject_path = fs_subject_dir.resolve()
    active: list[int] = []
    for process_dir in Path("/proc").glob("[0-9]*"):
        if not process_dir.name.isdigit() or int(process_dir.name) == os.getpid():
            continue
        try:
            raw_command = (process_dir / "cmdline").read_bytes()
            command_parts = [part.decode("utf-8", errors="replace") for part in raw_command.split(b"\0") if part]
            if not command_parts:
                continue
            command = " ".join(command_parts)
            executable_names = {Path(part).name for part in command_parts[:3]}
            is_freesurfer = any(
                name.startswith(("recon-all", "mri_", "mris_", "talairach", "surf2surf", "asegstats"))
                for name in executable_names
            )
            if not is_freesurfer:
                continue
            try:
                cwd = Path(os.readlink(process_dir / "cwd")).resolve()
            except OSError:
                cwd = None
            cwd_in_subject = cwd is not None and (cwd == subject_path or subject_path in cwd.parents)
            if subject in command or str(subject_path) in command or cwd_in_subject:
                active.append(int(process_dir.name))
        except OSError:
            continue
    return active


def _prepare_subject_locks(subject: str, fs_subject_dir: Path) -> tuple[bool, str]:
    """Reject active/remote locks and clear same-host stale FreeSurfer locks."""
    scripts_dir = fs_subject_dir / "scripts"
    markers = sorted(scripts_dir.glob("IsRunning*"))
    if not markers:
        return True, ""

    local_hosts = {
        socket.gethostname().split(".", 1)[0].lower(),
        socket.getfqdn().split(".", 1)[0].lower(),
    }
    cleaned: list[str] = []
    for marker in markers:
        try:
            lines = marker.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            return False, f"Could not read FreeSurfer running marker {marker}: {exc}"
        fields = {}
        for line in lines:
            key, separator, value = line.strip().partition(" ")
            if separator:
                fields[key] = value.strip()
        host = fields.get("HOST", "").split(".", 1)[0].lower()
        if not host or host not in local_hosts:
            return False, f"FreeSurfer marker {marker.name} belongs to host {fields.get('HOST') or 'unknown'}; confirm it is inactive before removing it"
        try:
            process_id = int(fields.get("PROCESSID", ""))
        except ValueError:
            return False, f"FreeSurfer marker {marker.name} has no valid process ID; confirm it is inactive before removing it"

        active_pids = _active_freesurfer_pids(subject, fs_subject_dir)
        if active_pids:
            return False, f"FreeSurfer is already active for {subject} (PID(s): {', '.join(map(str, active_pids))}); leaving {marker.name} in place"
        process_dir = Path("/proc") / str(process_id)
        if process_dir.exists():
            try:
                process_command = (process_dir / "cmdline").read_bytes()
            except OSError as exc:
                return False, f"Cannot verify PID {process_id} from {marker.name}; leaving the marker in place ({exc})"
            if not process_command:
                return False, f"PID {process_id} from {marker.name} still exists; leaving the marker in place"
            process_text = process_command.replace(b"\0", b" ").decode("utf-8", errors="replace")
            if "recon-all" in process_text or subject in process_text or str(fs_subject_dir.resolve()) in process_text:
                return False, f"PID {process_id} from {marker.name} may still be processing {subject}; leaving the marker in place"

        try:
            marker.unlink()
            cleaned.append(marker.name)
        except OSError as exc:
            return False, f"Could not remove stale FreeSurfer marker {marker}: {exc}"

    return True, f"Removed stale FreeSurfer lock marker(s): {', '.join(cleaned)}"


def _command_for_subject(subject: str, t1_path: Path, fs_subject_dir: Path, settings: RunSettings) -> tuple[list[str], str]:
    if (fs_subject_dir / "mri" / "orig" / "001.mgz").is_file():
        action = "rerun_complete" if (fs_subject_dir / "scripts" / "recon-all.done").is_file() else "resume"
        command = ["recon-all", "-sd", str(settings.subjects_dir), "-subjid", subject, "-all"]
    else:
        action = "fresh"
        command = ["recon-all", "-sd", str(settings.subjects_dir), "-subjid", subject, "-i", str(t1_path), "-all"]
    if settings.threads > 1:
        command.extend(["-openmp", str(settings.threads)])
    return command, action


def _stop_active_processes(announce: bool = True) -> None:
    if announce:
        print("\nInterrupted; stopping active recon-all jobs...", file=sys.stderr, flush=True)
    with _PROCESS_LOCK:
        active = list(_ACTIVE_PROCESSES)
    for process in active:
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
        except (OSError, ProcessLookupError):
            pass


def _handle_signal(_signum: int, _frame: Any) -> None:
    _stop_active_processes()
    raise KeyboardInterrupt


def _run_logged(
    command: list[str],
    env: dict[str, str],
    log_stream: Any,
    settings: RunSettings,
    subject: str,
) -> int:
    full_command = _freesurfer_command(command, settings)
    process = subprocess.Popen(
        full_command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        start_new_session=(os.name == "posix"),
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    with _PROCESS_LOCK:
        _ACTIVE_PROCESSES.add(process)

    output_queue: queue.Queue[str | None] = queue.Queue()

    def collect_output() -> None:
        assert process.stdout is not None
        try:
            for line in process.stdout:
                output_queue.put(line)
        finally:
            output_queue.put(None)

    reader = threading.Thread(target=collect_output, name=f"{subject}-recon-all-output", daemon=True)
    reader.start()
    started = time.monotonic()
    last_output = started
    try:
        while True:
            try:
                line = output_queue.get(timeout=30)
            except queue.Empty:
                now = time.monotonic()
                elapsed = int(now - started)
                idle = int(now - last_output)
                print(
                    f"[{subject}] Still running ({elapsed // 60}m {elapsed % 60:02d}s elapsed; "
                    f"no new FreeSurfer output for {idle}s).",
                    flush=True,
                )
                continue
            if line is None:
                break
            log_stream.write(line)
            log_stream.flush()
            last_output = time.monotonic()
            message = line.rstrip("\r\n")
            if message:
                print(f"[{subject}] {message}", flush=True)
        reader.join()
        return process.wait()
    except BaseException:
        if process.poll() is None:
            try:
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGTERM)
                else:
                    process.terminate()
            except (OSError, ProcessLookupError):
                pass
            process.wait()
        raise
    finally:
        reader.join(timeout=5)
        if process.stdout is not None:
            process.stdout.close()
        with _PROCESS_LOCK:
            _ACTIVE_PROCESSES.discard(process)


def _csv_row(path: Path, row: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=SUMMARY_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerow(row)


def _process_subject(
    subject: str,
    settings: RunSettings,
    run_id: str,
    run_root: Path,
    result_root: Path,
    log_root: Path,
    freesurfer_version: str,
    env: dict[str, str],
) -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    start_text = _utc_now()
    started_clock = time.monotonic()
    subject_dir = settings.bids_root / subject
    anat_dir = subject_dir / "anat"
    fs_subject_dir = settings.subjects_dir / subject
    done_file = fs_subject_dir / "scripts" / "recon-all.done"
    recon_log = fs_subject_dir / "scripts" / "recon-all.log"
    pipeline_log = log_root / f"{subject}.log"
    result_csv = result_root / f"{subject}.csv"
    status = "failed"
    action = "validate"
    exit_code = 1
    message = ""
    t1_path: Path | None = None
    command: list[str] = []
    command_text = ""

    if not subject_dir.is_dir():
        status, message = "missing_subject_dir", f"Subject directory not found: {subject_dir}"
    elif not anat_dir.is_dir():
        status, message = "missing_t1", f"Anatomical directory not found: {anat_dir}"
    else:
        candidates = sorted([*anat_dir.glob("*_T1w.nii"), *anat_dir.glob("*_T1w.nii.gz")])
        if not candidates:
            status, message = "missing_t1", f"No *_T1w.nii or *_T1w.nii.gz found in {anat_dir}"
        elif len(candidates) > 1:
            status, message = "ambiguous_t1", "Multiple T1w files found: " + "; ".join(map(str, candidates))
        else:
            t1_path = candidates[0]
            complete, completion_message = _completion_status(fs_subject_dir)
            if complete and not settings.force:
                status, action, exit_code = "skipped_complete", "skip", 0
                message = f"Verified complete: {completion_message}"
            else:
                command, action = _command_for_subject(subject, t1_path, fs_subject_dir, settings)
                command_text = shlex.join(command)
                if settings.dry_run:
                    status, exit_code = "dry_run", 0
                    message = "Command validated but not executed"
                else:
                    lock_ready, lock_message = _prepare_subject_locks(subject, fs_subject_dir)
                    if not lock_ready:
                        status, exit_code, message = "failed", 1, lock_message
                    else:
                        print(f"[{subject}] Starting FreeSurfer ({action}); live output follows.", flush=True)
                        with pipeline_log.open("w", encoding="utf-8") as log_stream:
                            log_stream.write(
                                f"run_id={run_id}\nsubject={subject}\nt1={t1_path}\naction={action}\n"
                                f"started_utc={start_text}\ncommand={command_text}\n"
                                f"lock_check={lock_message or 'no stale lock markers'}\n\n"
                            )
                            log_stream.flush()
                            try:
                                exit_code = _run_logged(command, env, log_stream, settings, subject)
                            except OSError as exc:
                                exit_code = 127
                                log_stream.write(f"\nCould not start recon-all: {exc}\n")
                        if exit_code == 0:
                            verified, completion_message = _completion_status(fs_subject_dir)
                            if verified:
                                status = "success"
                                message = f"Verified complete: {completion_message}"
                            else:
                                status, exit_code = "failed", 1
                                message = "recon-all exited 0 but completion verification failed: " + completion_message
                        else:
                            status = "failed"
                            message = f"recon-all exited {exit_code}; inspect pipeline and recon-all logs"
                        if lock_message:
                            message = f"{lock_message}; {message}"

    elapsed = round(time.monotonic() - started_clock, 3)
    end_text = _utc_now()
    if not pipeline_log.exists():
        pipeline_log.write_text(
            f"run_id={run_id}\nsubject={subject}\nt1={t1_path or ''}\naction={action}\n"
            f"started_utc={start_text}\ncommand={command_text}\n",
            encoding="utf-8",
        )
    with pipeline_log.open("a", encoding="utf-8") as log_stream:
        log_stream.write(
            f"\nfinished_utc={end_text}\nstatus={status}\nexit_code={exit_code}\n"
            f"elapsed_seconds={elapsed}\nmessage={message}\n"
        )
    row = {
        "run_id": run_id,
        "config_path": str(settings.config_path),
        "start_time_utc": start_text,
        "end_time_utc": end_text,
        "subject": subject,
        "t1_path": str(t1_path or ""),
        "subjects_dir": str(settings.subjects_dir),
        "freesurfer_subject_dir": str(fs_subject_dir),
        "status": status,
        "action": action,
        "exit_code": exit_code,
        "elapsed_seconds": elapsed,
        "recon_all_log": str(recon_log),
        "pipeline_log": str(pipeline_log),
        "completion_marker": str(done_file),
        "command": command_text,
        "message": message,
        "parallel_jobs": settings.jobs,
        "threads_per_subject": settings.threads,
        "resource_plan": settings.resource_plan,
        "hostname": settings.hostname,
        "slurm_job_id": settings.slurm_job_id,
        "slurm_array_task_id": settings.slurm_array_task_id,
        "freesurfer_version": freesurfer_version,
    }
    _csv_row(result_csv, row)
    print(f"[{subject}] status={status} action={action} elapsed={elapsed:g}s", flush=True)
    return row


def _atomic_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=SUMMARY_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def _write_metadata(path: Path, settings: RunSettings, run_id: str, config_snapshot: Path, version: str, argv: list[str]) -> None:
    values = {
        "script_name": SCRIPT_NAME,
        "script_version": SCRIPT_VERSION,
        "run_id": run_id,
        "started_utc": _utc_now(),
        "config_path": settings.config_path,
        "config_snapshot": config_snapshot,
        "project_name": settings.project_name,
        "bids_root": settings.bids_root,
        "subjects_dir": settings.subjects_dir,
        "subject_count": len(settings.subjects),
        "subjects": ";".join(settings.subjects),
        "parallel_jobs": settings.jobs,
        "threads_per_subject": settings.threads,
        "resource_plan": settings.resource_plan,
        "force": settings.force,
        "dry_run": settings.dry_run,
        "hostname": settings.hostname,
        "slurm_job_id": settings.slurm_job_id,
        "slurm_array_task_id": settings.slurm_array_task_id,
        "slurm_cpus_per_task": os.environ.get("SLURM_CPUS_PER_TASK", ""),
        "freesurfer_home": settings.freesurfer_home or "",
        "license_file": settings.license_file or "",
        "freesurfer_version": version,
        "invocation": shlex.join([sys.argv[0], *argv]),
    }
    path.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")


def _run(args: argparse.Namespace, original_argv: list[str]) -> int:
    settings, enabled = _load_settings(args)
    if not enabled:
        print(f"FreeSurfer reconstruction is disabled by freesurfer.enabled=false in {args.config}")
        return 0
    assert settings is not None

    settings.subjects_dir.mkdir(parents=True, exist_ok=True)
    env = _base_environment(settings)
    freesurfer_version = "not checked (dry-run)"
    if not settings.dry_run or settings.freesurfer_home is not None or shutil.which("recon-all"):
        try:
            freesurfer_version = _run_version(settings, env)
        except (FileNotFoundError, RuntimeError, subprocess.TimeoutExpired) as exc:
            if not settings.dry_run:
                raise
            print(f"WARNING: FreeSurfer version check skipped during dry-run: {exc}", file=sys.stderr)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{timestamp}_{settings.slurm_job_id or 'local'}_{os.getpid()}"
    stage_root = settings.bids_root / "derivatives" / SCRIPT_NAME
    run_root = stage_root / "runs" / run_id
    log_root = run_root / "logs"
    result_root = run_root / "results"
    log_root.mkdir(parents=True, exist_ok=False)
    result_root.mkdir(parents=True, exist_ok=True)
    run_root.mkdir(parents=True, exist_ok=True)
    config_snapshot = stage_root / f"config_{run_id}.yml"
    shutil.copy2(settings.config_path, config_snapshot)
    run_config_snapshot = run_root / "config.yml"
    shutil.copy2(settings.config_path, run_config_snapshot)
    _write_metadata(run_root / "run_metadata.txt", settings, run_id, config_snapshot, freesurfer_version, original_argv)

    slurm_cpus = os.environ.get("SLURM_CPUS_PER_TASK", "")
    if slurm_cpus.isdigit() and settings.jobs * settings.threads > int(slurm_cpus):
        print(
            f"WARNING: jobs x threads = {settings.jobs * settings.threads}, greater than "
            f"SLURM_CPUS_PER_TASK={slurm_cpus}.",
            file=sys.stderr,
        )
    if not settings.dry_run and not settings.license_file:
        print("WARNING: no FS_LICENSE or license.txt was found; recon-all may fail its license check.", file=sys.stderr)

    print(f"FreeSurfer batch run {run_id}")
    print(f"Config:           {settings.config_path}")
    print(f"BIDS root:        {settings.bids_root}")
    print(f"SUBJECTS_DIR:     {settings.subjects_dir}")
    print(f"Subjects from config: {len(settings.subjects)} ({', '.join(settings.subjects)})")
    print(f"Parallel jobs:    {settings.jobs}")
    print(f"Threads/subject:  {settings.threads}")
    print(f"Resource plan:    {settings.resource_plan}")
    print(f"FreeSurfer:       {freesurfer_version}")
    print(f"Force rerun:      {settings.force}")
    print(f"Dry run:          {settings.dry_run}")

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=settings.jobs, thread_name_prefix="recon-all") as executor:
        futures = {
            executor.submit(
                _process_subject,
                subject,
                settings,
                run_id,
                run_root,
                result_root,
                log_root,
                freesurfer_version,
                env,
            ): subject
            for subject in settings.subjects
        }
        try:
            for future in as_completed(futures):
                rows.append(future.result())
        except KeyboardInterrupt:
            _stop_active_processes(announce=False)
            for future in futures:
                future.cancel()
            raise
    rows.sort(key=lambda row: _natural_key(str(row["subject"])))
    run_summary = run_root / "freesurfer_summary.csv"
    latest_summary = stage_root / "freesurfer_summary.csv"
    _atomic_csv(run_summary, rows)
    _atomic_csv(latest_summary, rows)
    failed = [row for row in rows if int(row["exit_code"]) != 0]
    status_counts = {status: sum(row["status"] == status for row in rows) for status in (
        "success", "skipped_complete", "dry_run", "failed", "missing_t1", "missing_subject_dir", "ambiguous_t1"
    )}
    metadata_tail = {
        "finished_utc": _utc_now(),
        "success_count": status_counts["success"],
        "skipped_complete_count": status_counts["skipped_complete"],
        "dry_run_count": status_counts["dry_run"],
        "failed_count": status_counts["failed"],
        "missing_input_count": status_counts["missing_t1"] + status_counts["missing_subject_dir"],
        "ambiguous_input_count": status_counts["ambiguous_t1"],
        "summary_csv": run_summary,
    }
    with (run_root / "run_metadata.txt").open("a", encoding="utf-8") as metadata:
        metadata.write("".join(f"{key}={value}\n" for key, value in metadata_tail.items()))
    print(f"Wrote summary table: {run_summary}")
    print(f"Updated latest summary: {latest_summary}")
    print(
        "success={success} skipped_complete={skipped_complete} dry_run={dry_run} "
        "failed={failed} missing={missing} ambiguous={ambiguous}".format(
            success=status_counts["success"],
            skipped_complete=status_counts["skipped_complete"],
            dry_run=status_counts["dry_run"],
            failed=status_counts["failed"],
            missing=status_counts["missing_t1"] + status_counts["missing_subject_dir"],
            ambiguous=status_counts["ambiguous_t1"],
        )
    )
    return 1 if failed else 0


def _parser() -> argparse.ArgumentParser:
    default_config = Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"
    parser = argparse.ArgumentParser(
        description="Run FreeSurfer recon-all for subjects selected in the pipeline YAML config.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("-c", "--config", default=str(default_config), help="Pipeline YAML; subjects come from subjects.include/exclude.")
    parser.add_argument("--bids-root", help="Override the BIDS root resolved from the project config.")
    parser.add_argument("--subjects-dir", help="Override FreeSurfer SUBJECTS_DIR.")
    parser.add_argument("--freesurfer-home", help="Directory containing SetUpFreeSurfer.sh.")
    parser.add_argument("--license-file", help="FreeSurfer license file (otherwise FS_LICENSE or license.txt is used).")
    parser.add_argument("--jobs", help="Number of subjects to process concurrently.")
    parser.add_argument("--threads", help="OpenMP threads for each recon-all subject.")
    parser.add_argument("--force", action="store_true", help="Rerun even subjects whose outputs pass completion verification.")
    parser.add_argument("--dry-run", action="store_true", help="Write an audit summary without launching recon-all.")
    return parser


def main(argv: list[str] | None = None) -> int:
    actual_argv = list(sys.argv[1:] if argv is None else argv)
    if _is_windows_host():
        return _dispatch_windows_to_wsl(actual_argv)
    args = _parser().parse_args(actual_argv)
    try:
        return _run(args, actual_argv)
    except KeyboardInterrupt:
        return 130
    except (FileNotFoundError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
