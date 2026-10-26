"""
Stage 0: CALM noise reduction of the raw KIT recordings in MEG160.

For every raw ``.con`` of the dataset selected by the YAML config
(``subjects`` and ``bids_selection``), this stage opens the recording in
MEG160 (``offlineMeg160E.exe``), runs **Edit > Noise Reduction** with CALM
and the values MEG160 pre-fills (or the ``calm.parameters`` overrides),
and saves the result next to the original with the BIDS processing label:

    sub-<id>[_ses-<id>]_task-<t>[_acq-..][_run-..]_proc-CALMnoisereduction[_split-..]_meg.con

which is the name the later stages select with
``bids_selection.processings: [CALMnoisereduction]``. The original file is
never changed. The program is operated through its own windows (see
``meg160_calm.py`` and ``meg160/README.md``): MEG160 windows open and close
while the stage runs; do not use MEG160 at the same time. Windows only.

Inputs are the ``.con`` files without a ``proc`` entity:
``bids_selection.processings`` (and its exclude) is ignored here, every other
selector applies.

Outputs:

- ``<bids_root>/sub-*/[ses-*/]meg/*_proc-CALMnoisereduction_*meg.con`` (the
  noise-reduced recording, in the dataset itself);
- under ``<bids_root>/derivatives/0-kit_meg160_calm_noise_reduction/``:
  ``calm_summary.csv`` (one row per recording, merged across runs),
  ``sub-*/[ses-*/]<output stem>_calm.json`` (input and output identity,
  MEG160 version and settings file hashes, the dialog values, timings,
  verification) and ``<output stem>_calmweights.txt`` (the CALM weights MEG160
  computed), ``configs/config_<timestamp>.yml``, ``failed/`` (outputs that
  failed the verification, moved out of the dataset).

Usage:
    python 0-kit_meg160_calm_noise_reduction.py -c pipeline_config_files/<project>_config.yml
        [--overwrite] [--dry-run] [--no-verify] [--check-existing] [--install-meg160-home]
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import sys
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import mne
import yaml

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    file_identity,
    same_identity,
    merge_summary_rows,
    save_config_copy,
)
from pipeline.mne_pipelines.kit_general_pipelines import meg160_calm as meg160

STAGE_NAME = Path(__file__).stem
HERE = Path(__file__).resolve().parent
BUNDLED_MEG160 = HERE / "meg160" / "Meg160_20260723"
DEFAULT_EXE = BUNDLED_MEG160 / "Bin" / meg160.EXE_NAME
SUMMARY_NAME = "calm_summary.csv"
SUMMARY_KEY = ("subject", "session", "task", "acquisition", "run", "split")
SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "acquisition", "run", "split", "proc",
    "con_path", "output_con", "status", "origin", "parameters", "overridden",
    "estimate", "seconds_noise_reduction", "seconds_total",
    "meg_channels_changed", "reference_channels_unchanged", "other_channels_unchanged",
    "rms_before_ft", "rms_after_ft", "rms_reduction_pct", "calm_fit_r2_min", "calm_residual_max_ft", "calm_residual_rms_counts",
    "overflow_channels", "overflow_samples",
    "provenance", "weights_file", "warning", "error", "mne_version",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _resolve_bids_root(cfg: dict, config_path: Path) -> Path:
    project = cfg.get("project", {}) or {}
    override = project.get("root_override")
    if override:
        root = Path(os.path.expandvars(str(override))).expanduser()
    else:
        env_name = project.get("root_env", "MEG_DATA")
        value = os.getenv(env_name)
        if not value:
            raise EnvironmentError(f"{env_name} is not set and project.root_override not provided.")
        root = Path(value).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    return root.resolve() / project["name"]


def _entity_text(value) -> str:
    return "" if value in (None, "") else str(value)


def _row_base(bids_path) -> dict:
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "subject": _entity_text(bids_path.subject),
        "session": _entity_text(bids_path.session),
        "task": _entity_text(bids_path.task),
        "acquisition": _entity_text(bids_path.acquisition),
        "run": _entity_text(bids_path.run),
        "split": _entity_text(bids_path.split),
        "proc": "",
        "con_path": str(bids_path.fpath),
        "mne_version": mne.__version__,
    }


def _record_dir(stage_root: Path, bids_path) -> Path:
    folder = stage_root / f"sub-{bids_path.subject}"
    if bids_path.session:
        folder = folder / f"ses-{bids_path.session}"
    return folder


def _read_json(path: Path) -> dict | None:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def _same_file(identity: dict | None, path: Path) -> bool:
    """Whether the recorded identity still describes ``path`` (size, then content digest; the mtime alone is not trusted)."""
    if not identity:
        return False
    try:
        now = file_identity(path)
    except OSError:
        return False
    return same_identity(identity, now)


def _wait_stable(path: Path, seconds: float = 2.0, timeout_s: float = 600) -> int:
    """Wait until the file size stops changing (Box Drive, antivirus); returns the size."""
    start, last = time.monotonic(), -1
    while time.monotonic() - start < timeout_s:
        size = path.stat().st_size
        if size == last:
            return size
        last = size
        time.sleep(seconds)
    return path.stat().st_size


AD_LIMIT_COUNTS = 32767   # MEG160 stores 16-bit samples
WRAP_COUNTS = 65536       # an overflowing 16-bit sample is stored shifted by this many counts


def _reference_indices(info, reference_channels: str | None) -> list[int]:
    """The dialog's reference channels (KIT numbering from 0 = MNE channel index), else MNE's ref_meg."""
    import mne
    picks = []
    for part in str(reference_channels or "").replace(" ", "").split(","):
        if part.isdigit() and int(part) < len(info["ch_names"]):
            picks.append(int(part))
    return picks or list(mne.pick_types(info, meg=False, ref_meg=True))


def _ad_step(values) -> float:
    """One A/D count of a channel in the data's unit: the smallest step between its sample values."""
    import numpy as np
    steps = np.diff(np.unique(values))
    steps = steps[steps > 0]
    return float(steps.min()) if len(steps) else 0.0


def _robust_calm_fit(removed, design, step, rows, iterations=4):
    """Least squares of removed = design @ coef on ``rows``, dropping samples more than 10 A/D counts off."""
    import numpy as np
    rows = rows.copy()
    allowed = rows.copy()
    coef = None
    for _ in range(iterations):
        if rows.sum() < design.shape[1] + 2:
            break
        coef, *_ = np.linalg.lstsq(design[rows], removed[rows], rcond=None)
        resid = removed - design @ coef
        new_rows = allowed & (np.abs(resid) <= 10 * step)
        if np.array_equal(new_rows, rows):
            break
        rows = new_rows
    return coef, rows


def verify_output(input_con: Path, output_con: Path, window_s: float = 10.0, max_rms_counts: float = 0.5,
                  reference_channels: str | None = None) -> tuple[dict, list[str], list[str]]:
    """Compare the CALM output with its input in MNE.

    On the first and last ``window_s`` the change of every MEG channel is
    fitted as a linear combination of the reference channels plus a constant
    (what CALM subtracts). Problems (the output is not kept): different
    channels, sampling rate or sample count; fewer than 90 % of the MEG
    channels changed; reference or trigger channels changed; a fit residual
    above ``max_rms_counts`` A/D counts RMS on a channel (MEG160 rounds to
    integers: a real CALM file leaves 1/sqrt(12) = 0.29 counts), or samples
    more than 10 counts off the fit that overflow does not explain. R2 is
    recorded but not used: it is low wherever CALM removes only a few counts.

    Overflow: MEG160 stores 16-bit samples without saturating, so a sample
    whose noise-reduced value exceeds the range is stored shifted by 65536
    counts (a sign flip; the same happens when the CALM file is made by hand).
    With the fitted weights the whole recording is scanned for such samples;
    they are reported in ``metrics['overflow']`` and as a warning.
    Returns (metrics, problems, warnings)."""
    import mne
    import numpy as np

    problems, warnings = [], []
    a = mne.io.read_raw_kit(str(input_con), preload=False, verbose="ERROR")
    b = mne.io.read_raw_kit(str(output_con), preload=False, verbose="ERROR")
    try:
        if a.ch_names != b.ch_names:
            problems.append("channel names differ from the input")
        if a.n_times != b.n_times:
            problems.append(f"sample count {b.n_times} differs from the input ({a.n_times})")
        if float(a.info["sfreq"]) != float(b.info["sfreq"]):
            problems.append("sampling frequency differs from the input")
        if problems:
            return {}, problems, warnings
        sfreq = float(a.info["sfreq"])
        n = max(1, min(a.n_times, int(window_s * sfreq)))
        windows = [(0, n)] if a.n_times <= 2 * n else [(0, n), (a.n_times - n, a.n_times)]
        meg = mne.pick_types(a.info, meg=True, ref_meg=False)
        all_ref = mne.pick_types(a.info, meg=False, ref_meg=True)
        ref = _reference_indices(a.info, reference_channels)
        other = np.setdiff1d(np.arange(len(a.ch_names)), np.r_[meg, all_ref])
        steps = None
        changed, rms_a, rms_b, r2s, resid_max, weights = [], [], [], [], 0.0, []
        worst_rms_counts, worst_rms_channel = 0.0, ""
        unexplained = {}
        ref_same = other_same = True
        for start, stop in windows:
            x = a.get_data(start=start, stop=stop) * 1e15  # fT: tesla values defeat lstsq
            y = b.get_data(start=start, stop=stop) * 1e15
            if steps is None:
                steps = np.array([_ad_step(x[c]) for c in meg])
            changed.append(float(np.mean(np.any(x[meg] != y[meg], axis=1))) if len(meg) else 0.0)
            ref_same &= bool(np.array_equal(x[all_ref], y[all_ref]))
            other_same &= bool(np.array_equal(x[other], y[other]))
            rms_a.append(float(np.median(x[meg].std(axis=1))))
            rms_b.append(float(np.median(y[meg].std(axis=1))))
            design = np.c_[x[ref].T, np.ones(stop - start)]
            coefs = np.full((len(ref) + 1, len(meg)), np.nan)
            window_r2 = []
            for column, channel in enumerate(meg):
                step = steps[column] or 1.0
                period = WRAP_COUNTS * step
                # Undo MEG160's 16-bit wrap-around in time: a real signal never jumps by half the period.
                unwrapped = np.unwrap(y[channel], period=period)
                unwrapped -= np.round(np.median(unwrapped - y[channel]) / period) * period
                wrapped = np.abs(unwrapped - y[channel]) > 0.5 * period
                saturated = np.abs(x[channel]) >= (AD_LIMIT_COUNTS - 0.5) * step
                candidates = ~wrapped & ~saturated
                if candidates.sum() < max(20, 0.5 * len(candidates)):
                    continue  # too few clean samples to judge this channel
                removed = x[channel] - y[channel]
                coef, rows = _robust_calm_fit(removed, design, step, candidates)
                if coef is None or rows.sum() < 20:
                    unexplained[a.ch_names[channel]] = int(candidates.sum())
                    continue
                resid = removed - design @ coef
                wrap_off = np.abs(np.abs(resid) - period) <= 3 * step  # wraps next to saturated input
                other_off = candidates & ~rows & ~wrap_off
                if other_off.sum() > 0.001 * len(rows):
                    unexplained[a.ch_names[channel]] = int(other_off.sum())
                clean = removed[rows]
                total = float(np.sum((clean - clean.mean()) ** 2))
                window_r2.append(1.0 - float(np.sum(resid[rows] ** 2)) / total if total > 0 else 1.0)
                resid_max = max(resid_max, float(np.abs(resid[rows]).max()))
                rms_counts = float(np.sqrt(np.mean(resid[rows] ** 2))) / step
                if rms_counts > worst_rms_counts:
                    worst_rms_counts, worst_rms_channel = rms_counts, a.ch_names[channel]
                coefs[:, column] = coef
            if window_r2:
                r2s.append(min(window_r2))
            weights.append(coefs)

        # Overflow over the whole recording, predicted from the input with the fitted weights.
        fitted = weights[0]
        usable = ~np.isnan(fitted).any(axis=0)
        overflow = {}
        if usable.any():
            limits = (AD_LIMIT_COUNTS + 0.5) * np.where(steps > 0, steps, np.inf)
            chunk = int(60 * sfreq)
            picks = np.r_[meg, ref]
            for start in range(0, a.n_times, chunk):
                data = a.get_data(picks=picks, start=start, stop=min(a.n_times, start + chunk)) * 1e15
                xm, xr = data[: len(meg)], data[len(meg):]
                predicted = xm - (fitted[:-1].T @ xr + fitted[-1][:, None])
                over = (np.abs(predicted) > limits[:, None]) & usable[:, None]
                for column in np.where(over.any(axis=1))[0]:
                    name = a.ch_names[meg[column]]
                    overflow[name] = overflow.get(name, 0) + int(over[column].sum())

        fraction = min(changed)
        before, after = float(np.mean(rms_a)), float(np.mean(rms_b))
        metrics = {
            "meg_channels_changed": round(fraction, 4),
            "reference_channels_unchanged": ref_same,
            "other_channels_unchanged": other_same,
            "rms_before_ft": round(before, 2),
            "rms_after_ft": round(after, 2),
            "rms_reduction_pct": round(100.0 * (before - after) / before, 1) if before else None,
            "calm_fit_r2_min": round(min(r2s), 6) if r2s else None,
            "calm_residual_max_ft": round(resid_max, 3) if r2s else None,
            "calm_residual_rms_counts": round(worst_rms_counts, 3) if r2s else None,
            "overflow_channels": len(overflow),
            "overflow_samples": int(sum(overflow.values())),
            "overflow": dict(sorted(overflow.items())),
            "reference_channels_used": [a.ch_names[k] for k in ref],
            "windows_checked_s": [[s / sfreq, e / sfreq] for s, e in windows],
        }
        if fraction < 0.9:
            problems.append(f"only {fraction:.0%} of the MEG channels changed (CALM not applied to the whole file?)")
        elif fraction < 1.0:
            warnings.append(f"{1 - fraction:.0%} of the MEG channels unchanged")
        if not ref_same:
            problems.append("reference channels changed")
        if not other_same:
            problems.append("trigger/misc channels changed")
        if worst_rms_counts > max_rms_counts:
            problems.append(f"the change is not a linear combination of the reference channels "
                            f"({worst_rms_channel}: residual {worst_rms_counts:.2f} A/D counts RMS > {max_rms_counts})")
        if unexplained:
            problems.append(f"samples off the CALM fit not explained by overflow on {len(unexplained)} channels: "
                            + ", ".join(f"{k} ({v})" for k, v in list(unexplained.items())[:5]))
        if len(weights) == 2:
            both = ~np.isnan(weights[0]).any(axis=0) & ~np.isnan(weights[1]).any(axis=0)
            if both.any():
                w0, w1 = weights[0][:-1, both], weights[1][:-1, both]
                drift = float(np.max(np.abs(w1 - w0))) / (float(np.max(np.abs(w0))) or 1.0)
                metrics["calm_weights_drift"] = round(drift, 6)
                if drift > 0.01:
                    warnings.append(f"CALM weights differ between the start and the end ({drift:.1%}): moving "
                                    "range? (the overflow count assumes fixed weights)")
        if overflow:
            worst = sorted(overflow.items(), key=lambda item: -item[1])[:6]
            warnings.append(f"16-bit overflow: {metrics['overflow_samples']} samples on {len(overflow)} MEG "
                            f"channels are stored sign-flipped by MEG160 (e.g. "
                            + ", ".join(f"{k} {v}" for k, v in worst) + "); mark them bad or use the raw file")
        if before and after > before:
            warnings.append(f"median MEG RMS went up ({before:.1f} -> {after:.1f} fT)")
        return metrics, problems, warnings
    finally:
        for raw in (a, b):
            try:
                raw.close()
            except Exception:
                pass

def install_meg160_home():
    """Create C:\\Meg160 from the bundled copy (AppInfo, SysFiles, empty TempFiles); never overwrites."""
    home = meg160.MEG160_HOME
    if home.exists():
        print(f"{home} already exists; nothing installed (it is never overwritten).")
        return
    for name in ("AppInfo", "SysFiles"):
        shutil.copytree(BUNDLED_MEG160 / name, home / name)
    (home / "TempFiles").mkdir(parents=True, exist_ok=True)
    print(f"Created {home} from {BUNDLED_MEG160} (AppInfo, SysFiles, TempFiles).")


def _move_aside(path: Path, folder: Path, tag: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{path.stem}_{tag}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}"
    shutil.move(str(path), str(target))
    return target


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 0: CALM noise reduction of the raw KIT recordings in MEG160.")
    parser.add_argument("--config", "-c", type=str, default="pipeline_config_files/config_template.yml",
                        help="Path to YAML config (default: pipeline_config_files/config_template.yml)")
    parser.add_argument("--overwrite", action="store_true",
                        help="Redo recordings whose CALM file exists (the old file is replaced only after a verified new one)")
    parser.add_argument("--dry-run", action="store_true", help="List what would be processed; run nothing")
    parser.add_argument("--no-verify", action="store_true", help="Skip the MNE comparison of output and input")
    parser.add_argument("--check-existing", action="store_true",
                        help="Also run the MNE check on CALM files that already exist (e.g. made by hand), without redoing them")
    parser.add_argument("--install-meg160-home", action="store_true",
                        help=r"Create C:\Meg160 from the bundled MEG160 copy when it is missing")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as handle:
        CFG = yaml.safe_load(handle) or {}
    print(f"Loaded config from: {config_path.resolve()}")
    bids_root = _resolve_bids_root(CFG, config_path)
    print(f"Resolved BIDS root: {bids_root}")

    calm_cfg = CFG.get("calm", {}) or {}
    label = str(calm_cfg.get("processing_label") or C.NOISE_PROCESSING_LABEL)
    exe = Path(os.path.expandvars(str(calm_cfg.get("meg160_exe") or DEFAULT_EXE))).expanduser()
    if not exe.is_absolute():
        exe = config_path.resolve().parent / exe
    overrides = dict(calm_cfg.get("parameters") or {})
    timeouts = calm_cfg.get("timeouts_s") or {}
    verify = bool(calm_cfg.get("verify", True)) and not args.no_verify
    on_overflow = str(calm_cfg.get("on_overflow") or "warn").strip().lower()
    if on_overflow not in ("warn", "fail"):
        raise ValueError(f"calm.on_overflow must be warn or fail, not {on_overflow!r}")

    stage_root = bids_root / "derivatives" / STAGE_NAME
    summary_path = stage_root / SUMMARY_NAME
    rows: list[dict] = []

    def finish():
        if args.dry_run:
            return
        merged = merge_summary_rows(summary_path, rows, SUMMARY_KEY, SUMMARY_COLUMNS)
        print(f"\nWrote {summary_path} ({len(merged)} rows, {len(rows)} from this run)")
        render_pipeline_report(CFG, config_path, STAGE_NAME)

    if not args.dry_run:
        stage_root.mkdir(parents=True, exist_ok=True)
        print(f"Saved copy of config to: {save_config_copy(CFG, stage_root)}")
    if not calm_cfg.get("enabled", True):
        print("calm.enabled is false; nothing to do.")
        finish()
        return

    # ---- inputs: raw .con without proc, all other selectors apply
    from mne_bids import get_entity_vals

    selection = BidsSelection.from_config(CFG)
    if selection.processings is not None or selection.exclude.get("processings") is not None:
        print("Note: bids_selection.processings is ignored by stage 0 (its inputs are the files without proc).")
    selection = replace(selection, processings=None, exclude={**selection.exclude, "processings": None})
    subjects_cfg = CFG.get("subjects", {}) or {}
    include = [str(s) for s in subjects_cfg.get("include") or []]
    exclude = {str(s) for s in subjects_cfg.get("exclude") or []}
    # sub-emptyroom is included (MNE-BIDS hides it by default): empty-room recordings get
    # the same noise reduction as the data; list it in subjects.exclude to leave it out.
    found = get_entity_vals(str(bids_root), entity_key="subject", ignore_subjects=None)
    subjects = sorted(s for s in (include or found) if s not in exclude)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    todo = []
    for subject in subjects:
        matches = selection.find_matching_paths(bids_root, datatypes=C.DATATYPE, subjects=subject,
                                                extensions=tuple(C.MEG_EXTENSIONS))
        raw = [m for m in matches if m.processing in (None, "")]
        if not raw:
            print(f"sub-{subject}: no raw .con selected")
        todo.extend(raw)
    print(f"Recordings selected: {len(todo)}")

    # ---- environment checks
    problems = []
    if sys.platform != "win32":
        problems.append("MEG160 runs on Windows only")
    if not exe.is_file():
        problems.append(f"MEG160 executable not found: {exe} (calm.meg160_exe)")
    if args.install_meg160_home and not args.dry_run:
        install_meg160_home()
    if not meg160.MEG160_HOME.is_dir():
        problems.append(rf"{meg160.MEG160_HOME} is missing (MEG160 keeps its settings there); "
                        "rerun with --install-meg160-home to create it from the bundled copy")
    running = meg160.running_meg160_processes()
    if running:
        problems.append("MEG160 is already running (" + ", ".join(f"{n} pid {p}" for n, p in running)
                        + "); close it first, both instances would share C:\\Meg160\\TempFiles")

    environment = {
        "host": socket.gethostname(), "platform": platform.platform(), "python": sys.version.split()[0],
        "meg160_exe": str(exe),
    }
    if exe.is_file():
        environment["meg160_exe_sha256"] = meg160.sha256_file(exe)
    if meg160.DENOISE_CONFIG.is_file():
        environment["denoise_config_sha256"] = meg160.sha256_file(meg160.DENOISE_CONFIG)

    first_signature = None
    for index, bids_path in enumerate(todo, start=1):
        input_con = Path(bids_path.fpath)
        output_con = Path(bids_path.copy().update(processing=label).fpath)
        record_dir = _record_dir(stage_root, bids_path)
        provenance_path = record_dir / f"{output_con.stem}_calm.json"
        weights_path = record_dir / f"{output_con.stem}_calmweights.txt"
        row = _row_base(bids_path)
        row["output_con"] = str(output_con)
        print(f"\n[{index}/{len(todo)}] {input_con.name}")

        if output_con.exists() and not args.overwrite:
            record = _read_json(provenance_path)
            if record is None:
                row.update(status="skipped_existing_output", origin="outside_stage_0",
                           warning="CALM file made outside this stage (no provenance); --overwrite redoes it")
            elif not _same_file(record.get("input"), input_con):
                row.update(status="existing_output_unverified", origin="stage_0", provenance=str(provenance_path),
                           warning="the input changed after the CALM file was made; rerun with --overwrite")
            else:
                row.update(status="skipped_existing_output", origin="stage_0", provenance=str(provenance_path))
            if args.check_existing and not args.dry_run:
                try:
                    recorded = ((record or {}).get("calm") or {}).get("parameters") or {}
                    metrics, check_problems, check_warnings = verify_output(
                        input_con, output_con, reference_channels=recorded.get("reference_channels"))
                    row.update({k: v for k, v in metrics.items() if k in SUMMARY_COLUMNS})
                    notes = [row.get("warning", "")] + check_warnings
                    if check_problems:
                        row["status"] = "existing_output_not_calm"
                        notes = [n for n in notes if "--overwrite" not in n]
                        notes = notes + ["check failed: " + "; ".join(check_problems) + "; --overwrite redoes it"]
                    row["warning"] = "; ".join(n for n in notes if n)
                except Exception as exc:  # noqa: BLE001
                    row["warning"] = "; ".join(n for n in (row.get("warning", ""), f"check could not run: {exc}") if n)
            print(f"  exists: {output_con.name} ({row['status']})"
                  + (f": {row['warning']}" if row.get("warning") else ""))
            rows.append(row)
            continue
        if args.dry_run:
            print(f"  would write {output_con.name}" + (" (replacing the existing file)" if output_con.exists() else ""))
            continue
        if problems:
            row.update(status="error", error="; ".join(problems))
            rows.append(row)
            continue

        previous = None
        try:
            if output_con.exists():  # --overwrite: keep the old file until the new one is verified
                previous = _move_aside(output_con, stage_root / "replaced", "previous")
                print(f"  previous CALM file moved to {previous}")
            input_identity = file_identity(input_con)
            started = time.monotonic()
            runner = meg160.Meg160Calm(
                exe, overrides=overrides,
                open_timeout_s=timeouts.get("open", 900),
                noise_reduction_timeout_s=timeouts.get("noise_reduction", 7200),
                save_timeout_s=timeouts.get("save", 1800),
            )
            result = runner.run(input_con, output_con)
            _wait_stable(output_con)
            signature = result.parameters.signature()
            consistency = result.parameters.consistency_key()
            warnings = list(result.warnings)
            if first_signature is None:
                first_signature = consistency
            elif consistency != first_signature:
                warnings.append(f"CALM settings differ from the first recording of this run ({first_signature})")
            if result.parameters.start_ms not in ("", "0"):
                warnings.append(f"the CALM range starts at {result.parameters.start_ms} ms, not at the recording start")
            metrics, verify_problems, verify_warnings = ({}, [], [])
            if verify:
                metrics, verify_problems, verify_warnings = verify_output(
                    input_con, output_con, reference_channels=result.parameters.reference_channels)
                warnings += verify_warnings
                if on_overflow == "fail" and metrics.get("overflow_samples"):
                    verify_problems.append(f"16-bit overflow on {metrics['overflow_channels']} channels "
                                           "(calm.on_overflow: fail)")
            if verify_problems:
                moved = _move_aside(output_con, stage_root / "failed", "failed")
                raise meg160.Meg160Error("verification failed: " + "; ".join(verify_problems)
                                         + f" (output moved to {moved})")

            record_dir.mkdir(parents=True, exist_ok=True)
            weights_path.write_text(result.weights_text, encoding="utf-8")
            record = {
                "stage": STAGE_NAME,
                "created": datetime.now().isoformat(timespec="seconds"),
                "input": input_identity,
                "output": file_identity(output_con),
                "processing_label": label,
                "meg160": {**environment, "denoise_config": str(meg160.DENOISE_CONFIG)},
                "calm": result.as_dict(),
                "config_parameters": overrides,
                "verification": metrics if verify else "skipped (--no-verify or calm.verify: false)",
                "weights_file": str(weights_path),
                "warnings": warnings,
            }
            provenance_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            if previous is not None:
                previous.unlink(missing_ok=True)
            row.update(
                status="success", origin="stage_0", parameters=signature,
                overridden=";".join(result.parameters.overridden), estimate=result.estimate_message,
                seconds_noise_reduction=round(result.seconds_noise_reduction, 1),
                seconds_total=round(time.monotonic() - started, 1),
                provenance=str(provenance_path), weights_file=str(weights_path),
                warning="; ".join(warnings), **{k: v for k, v in metrics.items() if k in SUMMARY_COLUMNS},
            )
            print(f"  OK: {output_con.name}"
                  + (f" (median MEG RMS {metrics['rms_before_ft']} -> {metrics['rms_after_ft']} fT)" if metrics else ""))
        except Exception as exc:  # noqa: BLE001 - one recording must not stop the others
            row.update(status="error", error=f"{type(exc).__name__}: {exc}")
            print(f"  FAILED: {row['error']}")
            # An unverified output never stays in the dataset; later stages select by file name.
            if output_con.exists():
                try:
                    moved = _move_aside(output_con, stage_root / "failed", "failed")
                    print(f"  incomplete output moved to {moved}")
                except OSError as move_exc:
                    row["error"] += f"; could not move the incomplete output aside ({move_exc}): delete {output_con}"
            if previous is not None and not output_con.exists():
                shutil.move(str(previous), str(output_con))
                print("  previous CALM file restored")
        rows.append(row)

    if problems:
        print(("\nWould not run: " if args.dry_run else "\nNot run: ") + "; ".join(problems))
    finish()
    failed = [r for r in rows if r.get("status") == "error"]
    print(f"Done: {sum(r.get('status') == 'success' for r in rows)} processed, "
          f"{sum(str(r.get('status', '')).startswith('skipped') for r in rows)} skipped, {len(failed)} failed.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
