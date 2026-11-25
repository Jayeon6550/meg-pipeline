# 10-kit_evoked_response_single_channel.py
# Build epochs and evoked responses from the stage-9 filtered FIF and the
# stage-3 .eve of each recording, configurable via YAML (per-event-type epoch
# windows via epoching.windows).
#
# What the input already carries (and this stage records, never recomputes):
#   * bad channels: the human decision of stage 7, written by stage 9 into
#     info['bads'] of the filtered FIF. MNE keeps those channels in the epochs
#     (marked bad) and ignores them for the peak-to-peak rejection;
#   * ICA: the reviewed components of stage 8, removed by stage 9 before
#     filtering;
#   * notch + band-pass of stage 9.
# Stage 10 therefore only accepts filtered FIFs that stage 9 lists as valid in
# filter_summary.csv (a FIF whose bad-channel list or ICA changed since it was
# filtered is reported, not epoched). epoching.input: raw epochs the stage-2
# FIF instead (bad channels still applied, no ICA, no filter) for explicit
# unfiltered analyses.
#
# Sensor-level figures and peaks (epoching.plots, on by default), per event code:
#   figures/<recording>_ev<code>_desc-evokedjoint.png   butterfly of every sensor + topographies at the peaks
#   figures/<recording>_ev<code>_desc-epochsimage.png   single epochs as an image (GFP) with the average below
#   figures/<recording>_ev<code>_desc-droplog.png       why epochs were dropped (only when some were)
# and in the summary / record: the largest absolute peak (sensor, time, fT) and
# the global-field-power peak (time, fT) of the evoked response.

import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path
from datetime import datetime
import yaml
import pandas as pd
import numpy as np
import mne
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    current_summary_output_paths,
    file_identity,
    same_identity,
    filter_provenance_for_output,
    final_bad_channels_for_recording,
    merge_summary_rows,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
    RECORDING_KEY_COLUMNS,
)

DESC_EPOCHS = "epo"   # desc-epo in output epochs names
DESC_EVOKED = "evk"   # desc-evk in output evoked names
INPUT_KINDS = ("filtered", "raw")

SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "run", "split", "proc",
    "input_kind", "raw_in", "eve_in", "bad_channels", "ica_excluded",
    "ev_code", "tmin", "tmax", "baseline", "window_source",
    "n_events", "n_epochs", "n_dropped", "drop_reasons",
    "peak_channel", "peak_time_s", "peak_ft", "gfp_peak_time_s", "gfp_peak_ft",
    "epochs_out", "evoked_out", "status", "message", "mne_version",
]

# ------------------------------- helpers -------------------------------
def _ts():
    return datetime.now().isoformat(timespec="seconds")


def _plot_settings(ep_cfg: dict) -> dict:
    """``epoching.plots``: figures and peaks of every evoked response (on by default)."""
    plots = ep_cfg.get("plots")
    if plots is None or plots is True:
        plots = {}
    elif plots is False:
        plots = {"enabled": False}
    plots = plots or {}
    times = plots.get("topomap_times", "peaks")
    if isinstance(times, (list, tuple)):
        times = [float(t) for t in times]
    elif times not in ("peaks", "auto"):
        times = "peaks"
    return {
        "enabled": bool(plots.get("enabled", True)),
        "joint": bool(plots.get("joint", True)),
        "image": bool(plots.get("image", True)),
        "drop_log": bool(plots.get("drop_log", True)),
        "topomap_times": times,
        "ch_type": str(plots.get("ch_type", "mag")),
        "dpi": int(plots.get("dpi", 110)),
    }


def _evoked_peaks(evoked: "mne.Evoked", ch_type: str = "mag") -> dict:
    """Largest absolute peak over the sensors and the global-field-power peak, in fT and seconds.

    The KIT axial gradiometers are typed ``mag`` in MNE (tesla); the reference
    magnetometers (``ref_meg``) are left out. Bad channels are left out too.
    """
    picks = mne.pick_types(evoked.info, meg=ch_type, ref_meg=False, exclude="bads")
    out = {"peak_channel": "", "peak_time_s": "", "peak_ft": "", "gfp_peak_time_s": "", "gfp_peak_ft": ""}
    if len(picks) == 0:
        return out
    data = evoked.data[picks]
    flat = np.abs(data)
    index = np.unravel_index(int(np.argmax(flat)), flat.shape)
    out["peak_channel"] = evoked.ch_names[picks[index[0]]]
    out["peak_time_s"] = round(float(evoked.times[index[1]]), 4)
    out["peak_ft"] = round(float(data[index]) * 1e15, 2)
    gfp = data.std(axis=0)               # MNE's GFP for MEG: the standard deviation across sensors
    k = int(np.argmax(gfp))
    out["gfp_peak_time_s"] = round(float(evoked.times[k]), 4)
    out["gfp_peak_ft"] = round(float(gfp[k]) * 1e15, 2)
    return out


def _evoked_figures(evoked: "mne.Evoked", epochs: "mne.Epochs", figure_dir: Path, prefix: str,
                    settings: dict, n_dropped: int) -> dict:
    """Save the sensor-level figures of one condition; returns {kind: path}."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figure_dir.mkdir(parents=True, exist_ok=True)
    paths: dict = {}
    ch_type = settings["ch_type"]
    picks = mne.pick_types(evoked.info, meg=ch_type, ref_meg=False, exclude="bads")
    if len(picks) == 0:
        return paths

    def _save(fig, name):
        path = figure_dir / f"{prefix}_desc-{name}.png"
        fig.savefig(path, dpi=settings["dpi"], bbox_inches="tight")
        plt.close(fig)
        paths[name] = str(path)

    if settings["joint"]:
        try:
            times = settings["topomap_times"]
            fig = evoked.plot_joint(times=times, picks=ch_type, show=False,
                                    title=f"{prefix}: evoked response ({evoked.nave} epochs)",
                                    ts_args=dict(gfp=True, spatial_colors=True),
                                    topomap_args=dict(time_unit="ms"))
            fig = fig[0] if isinstance(fig, (list, tuple)) else fig
            _save(fig, "evokedjoint")
        except Exception as exc:  # noqa: BLE001  (figures never stop the stage)
            print(f"  joint figure failed: {type(exc).__name__}: {exc}")
    if settings["image"]:
        try:
            figs = epochs.plot_image(picks=ch_type, combine="gfp", show=False, colorbar=True,
                                     title=f"{prefix}: single epochs (GFP over sensors)")
            fig = figs[0] if isinstance(figs, (list, tuple)) else figs
            _save(fig, "epochsimage")
        except Exception as exc:  # noqa: BLE001
            print(f"  epochs image failed: {type(exc).__name__}: {exc}")
    if settings["drop_log"] and n_dropped:
        try:
            fig = epochs.plot_drop_log(show=False, subject=prefix)
            _save(fig, "droplog")
        except Exception as exc:  # noqa: BLE001
            print(f"  drop-log figure failed: {type(exc).__name__}: {exc}")
    return paths

def _append_subject_log(sub_log_path: Path, lines: list[str]):
    sub_log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sub_log_path, "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln.rstrip() + "\n")

def _events_basename_from_entities(ent: dict, events_desc: str) -> str:
    # replicate triggers_to_events filename assembly (ordering & prefixes)
    key_order = ["subject", "session", "task", "acq", "run", "proc", "rec", "split"]
    prefix = {"subject": "sub", "session": "ses", "task": "task", "acq": "acq",
              "run": "run", "proc": "proc", "rec": "rec", "split": "split"}
    parts = []
    for k in key_order:
        v = ent.get(k)
        if v not in (None, "", "n/a"):
            parts.append(f"{prefix[k]}-{v}")
    parts.append(f"desc-{events_desc}_events")
    return "_".join(parts)


_RECORDING_ENTITIES = (
    "subject", "session", "task", "acq", "run", "proc", "rec", "space", "split"
)


def _same_recording(candidate: Path, input_entities: dict, events_desc: str) -> bool:
    """Match BIDS entities without depending on the filename entity order."""
    event_entities = parse_bids_entities_from_name(candidate)
    return (
        event_entities.get("description") == events_desc
        and all(
            event_entities.get(key) == input_entities.get(key)
            for key in _RECORDING_ENTITIES
        )
    )


def _recording_key(ent: dict) -> tuple:
    return tuple(str(ent.get(key) or "") for key in _RECORDING_ENTITIES)


def _threshold_dict(value, what: str):
    """``reject`` / ``flat`` as {channel type: float}. PyYAML reads ``5e-12`` as the
    string '5e-12' (YAML 1.1 wants ``5.0e-12``), which mne.Epochs refuses."""
    if value in (None, "", {}, "null", "none"):
        return None
    if not isinstance(value, dict):
        raise ValueError(f"epoching.{what} must be a mapping of channel type to threshold, got {value!r}")
    out = {}
    for key, item in value.items():
        try:
            out[str(key)] = float(item)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"epoching.{what}.{key} must be a number (write 5.0e-12, not 5e-12): {item!r}") from exc
    return out


def _baseline_value(value, default):
    """``None`` for an explicit "no baseline", ``default`` when the key is absent."""
    if value is _MISSING:
        return default
    if value in (None, "", [], "null", "none"):
        return None
    # MNE's form: None for the start (end) of the epoch, e.g. [null, 0]
    return tuple(None if v in (None, "null", "none", "") else float(v) for v in value[:2])


_MISSING = object()


def _normalize_windows_dict(wins_cfg):
    """
    Return {event_code_str: {'tmin', 'tmax', 'baseline'}} where a key that the
    YAML does not give is ``_MISSING`` (resolved against the next level by
    ``_window_for``).
    """
    if not wins_cfg:
        return {}
    out = {}
    for k, v in (wins_cfg or {}).items():
        v = v or {}
        out[str(k)] = {
            "tmin": float(v["tmin"]) if "tmin" in v else _MISSING,
            "tmax": float(v["tmax"]) if "tmax" in v else _MISSING,
            "baseline": _baseline_value(v["baseline"], _MISSING) if "baseline" in v else _MISSING,
            "reject": _threshold_dict(v["reject"], f"windows.{k}.reject") if "reject" in v else _MISSING,
            "flat": _threshold_dict(v["flat"], f"windows.{k}.flat") if "flat" in v else _MISSING,
            "decim": (v["decim"] or 1) if "decim" in v else _MISSING,
            "picks": (v["picks"] or None) if "picks" in v else _MISSING,
        }
    return out


def _normalize_tasks_dict(tasks_cfg):
    """
    ``epoching.tasks``: per BIDS task label, its own tmin / tmax / baseline,
    per-code ``windows`` and optionally reject / flat / decim / picks. Keys the
    YAML does not give fall back to the global values.
    """
    out = {}
    for task, v in (tasks_cfg or {}).items():
        v = v or {}
        out[str(task)] = {
            "tmin": float(v["tmin"]) if "tmin" in v else _MISSING,
            "tmax": float(v["tmax"]) if "tmax" in v else _MISSING,
            "baseline": _baseline_value(v["baseline"], _MISSING) if "baseline" in v else _MISSING,
            "windows": _normalize_windows_dict(v.get("windows")),
            "reject": _threshold_dict(v["reject"], f"tasks.{task}.reject") if "reject" in v else _MISSING,
            "flat": _threshold_dict(v["flat"], f"tasks.{task}.flat") if "flat" in v else _MISSING,
            "decim": (v["decim"] or 1) if "decim" in v else _MISSING,
            "picks": (v["picks"] or None) if "picks" in v else _MISSING,
        }
    return out


def _window_for(task: str, code_str: str, defaults: dict, windows: dict, tasks: dict) -> dict:
    """
    The epoch window of one event code in one task. Precedence, per field, from
    the most specific level: ``epoching.tasks.<task>.windows.<code>`` >
    ``epoching.windows.<code>`` > ``epoching.tasks.<task>`` > ``epoching``
    (global). A window given for a code applies in every task (a task block
    only supplies the fields the code's window leaves out); a task that needs
    another window for that code gives it in its own ``windows`` block.
    ``source`` names the most specific level that supplied any field.
    """
    task_cfg = tasks.get(task or "", {})
    levels = [
        (f"tasks.{task}.windows.{code_str}", task_cfg.get("windows", {}).get(code_str, {})),
        (f"windows.{code_str}", windows.get(code_str, {})),
        (f"tasks.{task}", task_cfg),
        ("epoching", defaults),
    ]
    resolved, used = {}, set()
    for field in ("tmin", "tmax", "baseline", "reject", "flat", "decim", "picks"):
        for name, level in levels:
            value = level.get(field, _MISSING)
            if value is not _MISSING:
                resolved[field] = value
                used.add(name)
                break
    resolved["source"] = next(name for name, _ in levels if name in used)
    return resolved


def _drop_statistics(epochs, n_events: int) -> tuple[int, dict]:
    """(number of events that did not become an epoch, {reason: count}).

    MNE's drop log names the first channel over ``reject``/``flat`` for an
    amplitude rejection, ``TOO_SHORT`` / ``NO_DATA`` for windows outside the
    recording and ``IGNORED`` for events skipped on purpose.
    """
    reasons = Counter()
    for log in epochs.drop_log:
        if log:
            reasons[str(log[0])] += 1
    n_dropped = max(0, int(n_events) - int(len(epochs)))
    return n_dropped, dict(sorted(reasons.items()))


def _reasons_text(reasons: dict) -> str:
    return "; ".join(f"{reason}:{count}" for reason, count in reasons.items())


def _base_row(ent: dict, sub: str, input_kind: str, fif_path, eve_path="", provenance=None) -> dict:
    provenance = provenance or {}
    return {
        "timestamp": _ts(), "subject": ent.get("subject", sub),
        "session": ent.get("session", ""), "task": ent.get("task", ""),
        "run": ent.get("run", ""), "split": ent.get("split", ""),
        "proc": ent.get("proc", ""), "input_kind": input_kind,
        "raw_in": str(fif_path), "eve_in": str(eve_path) if eve_path else "",
        "bad_channels": ";".join(provenance.get("bad_channels", [])),
        "ica_excluded": ";".join(str(i) for i in provenance.get("ica_excluded", [])),
    }

# ------------------------------- main -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Compute epochs and evoked from the stage-9 filtered FIF + stage-3 .eve; supports per-event windows."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Overwrite existing epochs/evoked files."
    )
    parser.add_argument("--no-plots", action="store_true", help="Skip the evoked figures (epoching.plots).")
    args = parser.parse_args()

    cfg_path = Path(args.config).expanduser()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with open(cfg_path, "r") as f:
        CFG = yaml.safe_load(f) or {}
    print(f"Loaded config from: {cfg_path.resolve()}")

    # Project root
    proj = CFG.get("project", {}) or {}
    root_override = proj.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = cfg_path.resolve().parent / root
    else:
        env_name = proj.get("root_env", "MEG_DATA")
        env_val = os.getenv(env_name)
        if not env_val:
            raise EnvironmentError(f"{env_name} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = cfg_path.resolve().parent / root
    root = root.resolve()
    project_name = proj["name"]
    bids_root = str(root / project_name)
    print(f"Resolved BIDS root: {bids_root}")

    # Subject selection
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []   # [] => all subjects found under derivatives
    exclude = set(sub_cfg.get("exclude") or [])

    # Optional BIDS selectors
    selection = BidsSelection.from_config(CFG)

    # Events desc used when writing .eve
    events_cfg = CFG.get("events", {}) or {}
    events_desc = str(
        events_cfg.get("desc")
        or ("sti014" if events_cfg.get("source") == "sti014" else "autopulses")
    )

    # Epoching parameters
    ep_cfg = CFG.get("epoching", {}) or {}
    input_kind = str(ep_cfg.get("input") or "filtered").lower()
    if input_kind not in INPUT_KINDS:
        raise ValueError(f"epoching.input must be one of {INPUT_KINDS} (got {input_kind!r})")
    # Global defaults (used when code not in windows)
    tmin_def = float(ep_cfg.get("tmin", -0.2))
    tmax_def = float(ep_cfg.get("tmax", 0.8))
    baseline_def = _baseline_value(ep_cfg.get("baseline", [-0.2, 0.0]), None)
    preload = bool(ep_cfg.get("preload", True))
    decim = ep_cfg.get("decim") or 1
    reject = _threshold_dict(ep_cfg.get("reject", None), "reject")
    flat = _threshold_dict(ep_cfg.get("flat", None), "flat")
    picks = ep_cfg.get("picks") or None  # An empty YAML list means MNE's default data picks.
    epoch_settings = {
        "input": input_kind, "tmin": tmin_def, "tmax": tmax_def,
        "baseline": None if baseline_def is None else list(baseline_def),
        "decim": decim, "reject": reject, "flat": flat, "picks": picks,
        "windows": ep_cfg.get("windows", {}) or {},
        "tasks": ep_cfg.get("tasks", {}) or {},
    }
    plot_settings = _plot_settings(ep_cfg)
    save_plots = plot_settings["enabled"] and not args.no_plots

    # Per-event windows (all tasks) and per-task overrides, see _window_for.
    windows_cfg = _normalize_windows_dict(ep_cfg.get("windows", {}))
    tasks_cfg = _normalize_tasks_dict(ep_cfg.get("tasks", {}))
    window_defaults = {"tmin": tmin_def, "tmax": tmax_def, "baseline": baseline_def,
                       "reject": reject, "flat": flat, "decim": decim, "picks": picks}
    if tasks_cfg:
        print(f"Per-task epoch settings for: {', '.join(sorted(tasks_cfg))}")

    # Input roots
    SRC_FILTERED = Path(bids_root) / "derivatives" / "9-kit_apply_filters"
    if not SRC_FILTERED.exists():
        SRC_FILTERED = Path(bids_root) / "derivatives" / "filtered_data"
    SRC_KIT2FIFF = resolve_kit2fiff_derivative_root(bids_root, CFG)
    current_step2_outputs = current_summary_output_paths(
        SRC_KIT2FIFF, "kit2fiff_summary.csv", "fif_out"
    )
    # Stage 9's own view of its outputs: one row per recording, status
    # "success"/"skipped" (valid), or "error" (failed, or an existing FIF whose
    # bad channels / ICA / settings no longer match: existing_output_unverified).
    filter_summary_path = SRC_FILTERED / "filter_summary.csv"
    filter_rows = []
    if filter_summary_path.is_file():
        try:
            with filter_summary_path.open("r", newline="", encoding="utf-8-sig") as stream:
                filter_rows = list(csv.DictReader(stream))
        except (OSError, csv.Error) as exc:
            print(f"Could not read {filter_summary_path}: {exc}")
    current_filtered_outputs = current_summary_output_paths(
        SRC_FILTERED, "filter_summary.csv", "out_fif"
    )
    if input_kind == "filtered":
        print(f"Input: stage-9 filtered FIFs from {SRC_FILTERED}")
        if not SRC_FILTERED.exists():
            raise FileNotFoundError(
                f"No stage-9 output at {SRC_FILTERED}; run 9-kit_apply_filters.py first "
                "(or set epoching.input: raw for an explicit unfiltered analysis)."
            )
    else:
        print(f"Input: UNFILTERED stage-2 FIFs from {SRC_KIT2FIFF} (epoching.input: raw): "
              "stage 7 bad channels are applied, the stage 8 ICA and the stage 9 filters are NOT.")

    # The single-channel, multi-channel, and STI014 branches each write their
    # own event tree. Resolve the matching recording, and reject ambiguity.
    event_sources = {
        "single_channel": "3-kit_compute_events_single_channel",
        "multi_channel": "3-kit_compute_events_multi_channel",
        "sti014": "3-kit_compute_events_STI014",
        "legacy": "triggers_to_events",
    }
    requested_source = events_cfg.get("source")
    if requested_source is not None and requested_source not in event_sources:
        raise ValueError(
            f"events.source must be one of {', '.join(event_sources)} or null"
        )
    source_names = (
        [event_sources[requested_source]] if requested_source is not None
        else list(event_sources.values())
    )
    event_roots = [Path(bids_root) / "derivatives" / name for name in source_names]

    # Output root
    script_name = Path(__file__).stem
    OUT_ROOT = Path(bids_root) / "derivatives" / script_name
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    # Save a copy of the config file with timestamp
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(OUT_ROOT) / f"config_{timestamp_str}.yml"
    with open(config_save_path, 'w') as f:
        yaml.dump(CFG, f, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    # Discover subjects from the input tree
    source_root = SRC_FILTERED if input_kind == "filtered" else SRC_KIT2FIFF
    sub_dirs = [p for p in source_root.glob("sub-*") if p.is_dir()] if source_root.exists() else []
    subjects_all = sorted({p.name.replace("sub-", "") for p in sub_dirs})
    subjects = sorted(s for s in (include or subjects_all) if s not in exclude)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    summary_rows = []

    def _step2_recordings(sub: str) -> dict:
        """{recording key: stage-2 FIF} of the selected recordings of a subject."""
        out = {}
        kit_subject = SRC_KIT2FIFF / f"sub-{sub}"
        if not kit_subject.exists():
            return out
        for path in sorted(kit_subject.rglob("*.fif")):
            if current_step2_outputs is not None and path.resolve() not in current_step2_outputs:
                continue
            if path.stem.rsplit("-", 1)[-1].isdigit() or not selection.matches(path):
                continue  # MNE reads split part files through the base FIF.
            out[_recording_key(parse_bids_entities_from_name(path))] = path
        return out

    for sub in subjects:
        print("\n" + "=" * 70)
        print(f"Subject: {sub}")
        print("=" * 70)

        # ---- Which FIFs to epoch, and which recordings cannot be
        step2 = _step2_recordings(sub)
        jobs = []  # (fif_path, entities)
        if input_kind == "filtered":
            filtered_subject = SRC_FILTERED / f"sub-{sub}"
            seen = set()
            if filter_rows:
                for row in filter_rows:
                    if str(row.get("subject", "")) != sub:
                        continue
                    out_fif = Path(row.get("out_fif") or "")
                    if not str(out_fif) or str(out_fif) == "." or not selection.matches(out_fif):
                        continue
                    ent = parse_bids_entities_from_name(out_fif)
                    seen.add(_recording_key(ent))
                    if row.get("status") == "error" or not out_fif.is_file():
                        message = (
                            f"stage 9 reports: {row.get('error') or row.get('status')}"
                            if row.get("status") == "error"
                            else "stage 9 lists this FIF but it is missing on disk"
                        )
                        print(f"  {out_fif.name}: {message}; rerun stage 9 with --overwrite.")
                        summary_rows.append({
                            **_base_row(ent, sub, input_kind, out_fif),
                            "status": "blocked_unverified_filter",
                            "message": message + "; rerun 9-kit_apply_filters.py with --overwrite",
                        })
                        continue
                    if current_filtered_outputs is not None and out_fif.resolve() not in current_filtered_outputs:
                        continue
                    jobs.append((out_fif, ent))
            elif filtered_subject.exists():
                # Filtered tree without a summary (runs before the summary existed)
                for path in sorted(filtered_subject.rglob("*.fif")):
                    if path.stem.rsplit("-", 1)[-1].isdigit() or not selection.matches(path):
                        continue
                    ent = parse_bids_entities_from_name(path)
                    seen.add(_recording_key(ent))
                    jobs.append((path, ent))
            for key, path in step2.items():
                if key not in seen:
                    ent = parse_bids_entities_from_name(path)
                    print(f"  {path.name}: no stage-9 filtered output; run 9-kit_apply_filters.py.")
                    summary_rows.append({
                        **_base_row(ent, sub, input_kind, path),
                        "status": "missing_filtered_input",
                        "message": "no stage-9 filtered FIF for this recording; run 9-kit_apply_filters.py",
                    })
        else:
            for key, path in step2.items():
                jobs.append((path, parse_bids_entities_from_name(path)))

        if not jobs:
            print(f"No FIFF files to epoch for sub-{sub}; skipping.")
            continue

        sub_out_root = OUT_ROOT / f"sub-{sub}"
        sub_log = sub_out_root / "epochs_evoked_log.txt"

        for fif_path, ent in jobs:
            out_dir = sub_out_root
            if ent.get("session"):
                out_dir = out_dir / f"ses-{ent['session']}"
            out_dir.mkdir(parents=True, exist_ok=True)

            # ---- What the input carries: bad channels and ICA (from stage 9's
            #      sidecar), or the stage 7 decision for an unfiltered input.
            provenance = {"bad_channels": [], "ica_excluded": [], "bad_channel_source": "",
                          "ica_source": "", "filter_settings": None, "stage4_sidecar": ""}
            stage_bads = []
            if input_kind == "filtered":
                sidecar = filter_provenance_for_output(fif_path)
                if sidecar:
                    provenance.update({
                        "bad_channels": sorted(sidecar.get("bad_channels_in_output", sidecar.get("bad_channels", []))),
                        "ica_excluded": [int(i) for i in sidecar.get("ica_excluded", [])],
                        "bad_channel_source": str(sidecar.get("bad_channel_source", "")),
                        "ica_source": str(sidecar.get("ica_source", "")),
                        "filter_settings": sidecar.get("settings"),
                        "stage4_sidecar": str(Path(str(fif_path) + ".json")),
                    })
                else:
                    print("  NOTE: no stage-9 provenance sidecar; bad channels taken from the FIF itself.")
            else:
                stage_bads, bads_status, bads_record = final_bad_channels_for_recording(bids_root, ent, fif_path)
                provenance.update({"bad_channels": sorted(stage_bads), "bad_channel_source": bads_status,
                                   "ica_source": "not_applied_raw_input"})
                if bads_status == "pending_review":
                    print("  WARNING: stage 7 has unconfirmed candidates for this recording; only "
                          "human-provided bad channels are applied.")

            event_candidates = []
            for event_root in event_roots:
                eve_dir = event_root / f"sub-{sub}"
                if ent.get("session"):
                    eve_dir /= f"ses-{ent['session']}"
                event_candidates.extend(
                    candidate for candidate in eve_dir.glob("*_events.eve")
                    if _same_recording(candidate, ent, events_desc)
                )
            if len(event_candidates) != 1:
                if event_candidates:
                    message = (
                        f"Ambiguous events: {', '.join(map(str, event_candidates))}; "
                        "set events.source in the config to choose one."
                    )
                    status = "ambiguous_events"
                else:
                    message = f"Missing desc-{events_desc} events"
                    status = "missing_events"
                print(f"{message} for {fif_path.name} — skipping.")
                summary_rows.append({
                    **_base_row(ent, sub, input_kind, fif_path, provenance=provenance),
                    "status": status, "message": message,
                })
                continue
            eve_path = event_candidates[0]

            # Base output names (we'll add _ev<code> for epochs files when windows differ)
            ent_for_names = ent.copy()
            base_epochs_fname = build_fif_output_name_from_entities(ent_for_names, DESC_EPOCHS).replace(".fif", "_epo.fif")
            evoked_fname = build_fif_output_name_from_entities(ent_for_names, DESC_EVOKED).replace(".fif", "_ave.fif")
            evoked_out = out_dir / evoked_fname
            record_path = evoked_out.with_suffix(".json")
            saved_record = {}
            if evoked_out.exists() and not args.overwrite and record_path.is_file():
                try:
                    saved_record = json.loads(record_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    saved_record = {}
            # Recompute when the epoch settings, the input FIF or the events
            # file changed since the existing output was made (records written
            # before these were stored are trusted).
            changed = []
            if saved_record.get("epoch_settings") is not None and saved_record["epoch_settings"] != json.loads(
                    json.dumps(epoch_settings, sort_keys=True, default=str)):
                changed.append("epoch settings")
            if saved_record.get("events_identity") is not None and not same_identity(
                    saved_record["events_identity"], file_identity(eve_path, digest=False)):
                changed.append("events file")
            if saved_record.get("input") is not None and not same_identity(
                    saved_record["input"], file_identity(fif_path, digest=False)):
                changed.append("input FIF (stage 9 rewrote it)")
            if saved_record.get("plot_settings") is not None and save_plots and saved_record["plot_settings"] != plot_settings:
                changed.append("plot settings")
            # An existing output whose inputs or settings changed is replaced
            # (as with --overwrite); the record is written after the files.
            replace_existing = args.overwrite or bool(changed)
            if evoked_out.exists() and not args.overwrite and changed:
                print(f"  {', '.join(changed)} changed since {evoked_out.name} was made; recomputing.")
            if evoked_out.exists() and not args.overwrite and not changed:
                print(f"Existing evoked output for {fif_path.name}; skipping (use --overwrite).")
                summary_rows.append({
                    **_base_row(ent, sub, input_kind, fif_path, eve_path, provenance),
                    "evoked_out": str(evoked_out),
                    "status": "skipped_existing_output",
                    "message": "Complete evoked output already exists",
                })
                continue

            # Load raw and all events
            raw = None
            try:
                raw = mne.io.read_raw_fif(fif_path, preload=True, verbose=False)
                events_all = mne.read_events(str(eve_path))
                if input_kind == "raw" and stage_bads:
                    raw.info["bads"] = sorted(set(raw.info["bads"]) | {name for name in stage_bads if name in raw.ch_names})
                if input_kind == "filtered" and not provenance["stage4_sidecar"]:
                    provenance["bad_channels"] = sorted(raw.info["bads"])
            except Exception as e:
                if raw is not None:
                    raw.close()
                print(f"Error loading inputs for {fif_path.name}: {e}")
                summary_rows.append({
                    **_base_row(ent, sub, input_kind, fif_path, eve_path, provenance),
                    "status": "failed_loading_input", "message": str(e),
                })
                continue
            bads_in_data = sorted(raw.info["bads"])
            print(f"IN : {fif_path}\n     events {eve_path.name}; bad channels (kept, marked): "
                  f"{', '.join(bads_in_data) or 'none'}; ICA removed: "
                  f"{', '.join(f'ICA{i:03d}' for i in provenance['ica_excluded']) or 'none'}")

            # Group by event code (3rd column)
            codes_present = np.unique(events_all[:, 2]).tolist()

            evokeds_for_file = []
            per_code_info = []

            for code in codes_present:
                code_str = str(int(code))

                # Window for this code in this task (per-task settings win)
                window = _window_for(str(ent.get("task") or ""), code_str, window_defaults, windows_cfg, tasks_cfg)
                tmin, tmax, baseline = window["tmin"], window["tmax"], window["baseline"]
                message = ""
                if tmax <= tmin:
                    message = f"epoch window for code {code_str} ({window['source']}): tmax {tmax} <= tmin {tmin}"
                elif baseline is not None:
                    b0 = tmin if baseline[0] is None else baseline[0]
                    b1 = tmax if baseline[1] is None else baseline[1]
                    if b0 < tmin - 1e-9 or b1 > tmax + 1e-9 or b1 <= b0:
                        message = (f"baseline {list(baseline)} of code {code_str} ({window['source']}) is not inside "
                                   f"its epoch [{tmin}, {tmax}]")
                if message:
                    print(f"  {message}; code skipped")
                    summary_rows.append({
                        **_base_row(ent, sub, input_kind, fif_path, eve_path, provenance),
                        "ev_code": code_str, "tmin": tmin, "tmax": tmax,
                        "baseline": "" if baseline is None else f"{baseline}", "window_source": window["source"],
                        "status": "failed_epoching", "message": message,
                    })
                    continue

                # Select events for this code
                ev_code = events_all[events_all[:, 2] == code]

                if ev_code.size == 0:
                    continue
                n_events = int(len(ev_code))

                # Build epochs for this event type
                try:
                    epochs = mne.Epochs(
                        raw,
                        ev_code,
                        event_id=None,  # event codes are embedded in events
                        tmin=tmin,
                        tmax=tmax,
                        baseline=baseline,
                        preload=True if preload else False,
                        picks=window["picks"],
                        decim=window["decim"],
                        reject=window["reject"],
                        flat=window["flat"],
                        verbose=False,
                    )
                    # MNE applies the configured baseline in the Epochs constructor.
                    epochs.drop_bad()
                    n_dropped, drop_reasons = _drop_statistics(epochs, n_events)
                    if len(epochs) == 0:
                        print(f"No usable epochs for code {code_str} in {fif_path.name}; skipping.")
                        summary_rows.append({
                            **_base_row(ent, sub, input_kind, fif_path, eve_path, provenance),
                            "ev_code": code_str, "tmin": tmin, "tmax": tmax,
                            "baseline": "" if baseline is None else f"{baseline}",
                            "window_source": window["source"],
                            "n_events": n_events, "n_epochs": 0, "n_dropped": n_dropped,
                            "drop_reasons": _reasons_text(drop_reasons),
                            "status": "no_usable_epochs",
                            "message": "All candidate epochs were rejected or fell outside the recording",
                        })
                        continue

                    # Average this condition
                    evk = epochs.average()
                    # Label it with the code in the comment so it's easy to spot later
                    evk.comment = f"code-{code_str}"

                    evokeds_for_file.append(evk)

                    # Save epochs per-condition (so mixed windows are allowed)
                    # Append _ev<code> before _epo.fif
                    epochs_fname = base_epochs_fname.replace("_epo.fif", f"_ev{code_str}_epo.fif")
                    epochs_out = out_dir / epochs_fname
                    if epochs_out.exists() and not replace_existing:
                        print(f"  Exists → {epochs_out.name} (skip; use --overwrite)")
                    else:
                        epochs.save(str(epochs_out), overwrite=True)
                        print(f"✓ Saved epochs: {epochs_out}  (n={len(epochs)} of {n_events} events"
                              + (f"; dropped {n_dropped}: {_reasons_text(drop_reasons)}" if n_dropped else "") + ")")

                    peaks = _evoked_peaks(evk, plot_settings["ch_type"])
                    figures = {}
                    if save_plots:
                        prefix = epochs_fname.replace("_desc-epo_raw", "").replace("_epo.fif", "")
                        figures = _evoked_figures(evk, epochs, out_dir / "figures", prefix, plot_settings, n_dropped)
                        if figures:
                            print(f"  figures: {', '.join(Path(p).name for p in figures.values())}")
                    print(f"  peak: {peaks['peak_channel']} at {peaks['peak_time_s']} s ({peaks['peak_ft']} fT); "
                          f"GFP peak at {peaks['gfp_peak_time_s']} s ({peaks['gfp_peak_ft']} fT)")
                    per_code_info.append({
                        "code": code_str, "tmin": tmin, "tmax": tmax,
                        "baseline": "" if baseline is None else f"{baseline}",
                        "baseline_value": None if baseline is None else list(baseline),
                        "window_source": window["source"],
                        "reject": window["reject"], "flat": window["flat"], "decim": window["decim"],
                        "n_events": n_events, "n_epochs": int(len(epochs)),
                        "n_dropped": n_dropped, "drop_reasons": drop_reasons,
                        "epochs_out": str(epochs_out),
                        "peaks": peaks, "figures": figures,
                    })

                except Exception as e:
                    print(f"Epoching failed for code {code_str} in {fif_path.name}: {e}")
                    summary_rows.append({
                        **_base_row(ent, sub, input_kind, fif_path, eve_path, provenance),
                        "ev_code": code_str, "n_events": n_events,
                        "status": "failed_epoching", "message": str(e),
                    })

            # Save all evokeds (one file containing multiple conditions)
            evoked_error = ""
            if evokeds_for_file:
                if evoked_out.exists() and not replace_existing:
                    print(f"Exists → {evoked_out.name} (skip; use --overwrite)")
                    evoked_error = "Evoked output appeared during processing and was not overwritten"
                else:
                    try:
                        mne.write_evokeds(str(evoked_out), evokeds_for_file, overwrite=True)
                        print(f"Saved evoked: {evoked_out}  (n={len(evokeds_for_file)})")
                    except Exception as exc:
                        evoked_error = str(exc)
                        print(f"Failed to save evoked for {fif_path.name}: {exc}")

            # Provenance record next to the evoked file: what went in, what came out
            # (only when the evoked file was written: a record must describe the files)
            if per_code_info and not evoked_error:
                try:
                    record = {
                        "stage": script_name, "timestamp": _ts(),
                        "subject": ent.get("subject", sub),
                        "entities": {key: value for key, value in ent.items() if value not in (None, "")},
                        "input_kind": input_kind,
                        "input": file_identity(fif_path), "events": str(eve_path),
                        "events_identity": file_identity(eve_path),
                        "bad_channels_in_data": bads_in_data,
                        "bad_channel_source": provenance["bad_channel_source"],
                        "ica_excluded": provenance["ica_excluded"], "ica_source": provenance["ica_source"],
                        "filter_settings": provenance["filter_settings"],
                        "stage4_sidecar": provenance["stage4_sidecar"],
                        "epoch_settings": epoch_settings,
                        "conditions": [
                            {
                                "code": info["code"], "tmin": info["tmin"], "tmax": info["tmax"],
                                "baseline": info["baseline_value"], "window_source": info["window_source"],
                                "reject": info["reject"], "flat": info["flat"], "decim": info["decim"],
                                "n_events": info["n_events"],
                                "n_epochs": info["n_epochs"], "n_dropped": info["n_dropped"],
                                "drop_reasons": info["drop_reasons"], "epochs_out": info["epochs_out"],
                                "peaks": info["peaks"], "figures": info["figures"],
                            }
                            for info in per_code_info
                        ],
                        "plot_settings": plot_settings,
                        "evoked_out": str(evoked_out), "evoked_error": evoked_error,
                        "mne_version": mne.__version__,
                    }
                    record_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                except Exception as exc:
                    print(f"  Could not write the provenance record {record_path.name}: {exc}")

            # Log & summary
            for info in per_code_info:
                row = {
                    **_base_row(ent, sub, input_kind, fif_path, eve_path, provenance),
                    "ev_code": info["code"],
                    "tmin": info["tmin"],
                    "tmax": info["tmax"],
                    "baseline": info["baseline"],
                    "window_source": info["window_source"],
                    "n_events": info["n_events"],
                    "n_epochs": info["n_epochs"],
                    "n_dropped": info["n_dropped"],
                    "drop_reasons": _reasons_text(info["drop_reasons"]),
                    **info["peaks"],
                    "epochs_out": info["epochs_out"],
                    "evoked_out": str(evoked_out),
                    "status": "failed_evoked" if evoked_error else "created",
                    "message": evoked_error,
                }
                summary_rows.append(row)

                _append_subject_log(sub_log, [
                    f"[{row['timestamp']}] sub={row['subject']} ses={row['session']} run={row['run']} split={row['split']} code={row['ev_code']}",
                    f"  RAW : {row['raw_in']}  ({input_kind})",
                    f"  EVE : {row['eve_in']}",
                    f"  BADS: {', '.join(bads_in_data) or 'none'}   ICA removed: "
                    f"{', '.join(f'ICA{i:03d}' for i in provenance['ica_excluded']) or 'none'}",
                    f"  OUT : epochs={row['epochs_out']}  evoked={row['evoked_out']}",
                    f"  WIN : tmin={row['tmin']}, tmax={row['tmax']}, baseline={row['baseline']}",
                    f"  N   : epochs={row['n_epochs']} of {row['n_events']} events"
                    + (f"  dropped={row['n_dropped']} ({row['drop_reasons']})" if row['n_dropped'] else ""),
                    ""
                ])

            # free memory
            try:
                raw.close()
            except Exception:
                pass

    # Root summary: the rows of the recordings processed now replace their
    # previous rows (all event codes of a recording together); every other
    # recording keeps its rows, so subject-by-subject runs add up.
    summary_csv = OUT_ROOT / "epochs_evoked_summary.csv"
    for row in summary_rows:
        row["mne_version"] = mne.__version__
    merged = merge_summary_rows(summary_csv, summary_rows, RECORDING_KEY_COLUMNS, SUMMARY_COLUMNS)
    print(f"\nWrote summary table: {summary_csv} ({len(merged)} rows, {len(summary_rows)} from this run)")

    render_pipeline_report(CFG, cfg_path, Path(__file__).stem)
    print("Done.")


if __name__ == "__main__":
    main()
