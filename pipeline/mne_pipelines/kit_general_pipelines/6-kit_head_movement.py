"""
Stage 6: head movement between the HPI marker measurements of a session.

Reads the stage-2 summary (``kit2fiff_summary.csv``, ``mrk_paths`` column)
to know which marker files bound each converted recording, measures the HPI
coil positions of every marker file of the
session, and draws one figure per subject and session:

1. the distance of every coil (and their mean) from its position at the first
   marker measurement, over the session clock;
2. one bar per recording, from its start to its end, at the height of the coil
   displacement between the two markers that bound it.

What this measures: the movement of the head between two marker measurements,
attributed to the recordings they bound (the KIT has no continuous head
localisation). What it does not measure: movement inside a recording, or when
it happened; a recording bounded by a single marker gets no value.

Outputs under ``<bids_root>/derivatives/6-kit_head_movement/``:

- ``head_movement_summary.csv``: one row per recording (displacement between
  its markers, rigid translation and rotation, position after the recording
  relative to the first marker, status, warning);
- ``head_movement_markers.csv``: one row per marker measurement;
- ``sub-<id>/[ses-<id>/]sub-<id>[_ses-<id>]_desc-headmovement.png`` (and
  ``.svg`` when ``head_movement.save_svg`` is true);
- ``configs/config_<timestamp>.yml``.

Usage:
    python 6-kit_head_movement.py -c pipeline_config_files/<project>_config.yml [--no-plots]
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import yaml
import mne

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    replace_file,
    BidsSelection,
    config_copy_dir,
    load_summary_rows,
    merge_summary_rows,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
    scans_tsv_path,
)
from pipeline.mne_pipelines.kit_general_pipelines.head_movement import (
    MarkerPoint, RecordingBar, coil_displacement, describe_markers, flag_text, plot_session,
)

STAGE_NAME = Path(__file__).stem
SUMMARY_NAME = "head_movement_summary.csv"
MARKERS_NAME = "head_movement_markers.csv"
SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "run", "split", "proc", "con_path",
    "recording_start", "recording_end", "duration_s", "marker_before", "marker_after",
    "displacement_rms_mm", "displacement_mean_mm", "displacement_max_coil_mm",
    "translation_mm", "rotation_deg", "position_after_vs_first_marker_mm", "coils_used",
    "status", "warning", "error", "plot", "mne_version",
]
MARKERS_COLUMNS = [
    "subject", "session", "marker_file", "acq", "time", "minutes_from_session_start",
    "mean_from_first_marker_mm", "max_from_first_marker_mm", "translation_from_first_marker_mm",
    "rotation_from_first_marker_deg", "mean_from_previous_marker_mm",
    "translation_from_previous_marker_mm", "rotation_from_previous_marker_deg",
    "coil_distances_from_first_marker_mm",
]
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _read_mrk(path: Path) -> np.ndarray:
    try:
        from mne.io.kit import read_mrk
    except ImportError:  # older MNE
        from mne.io.kit.coreg import read_mrk
    points = np.asarray(read_mrk(str(path)), dtype=float)
    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError(f"unexpected marker shape {points.shape} in {path.name}")
    return points


# Every time in this stage is on the UTC clock, naive: scans.tsv acq_time values
# (mne-bids and the stage-2 draft write UTC with a trailing Z; a value without a
# zone is taken as UTC as well), marker-file modification times and the KIT
# header stamp (which MNE reads as a UTC epoch). Stage 12 uses the same
# convention, so the session clocks of the two stages agree. The figure axis is
# minutes from the first marker, so the zone only has to be the same everywhere.
def _parse_time(text: str) -> datetime | None:
    text = (text or "").strip()
    if not text or text.lower() in ("n/a", "nan"):
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).replace(tzinfo=None)


def _con_header(path: Path) -> tuple[datetime | None, float | None]:
    """Start time (UTC, naive) and duration in seconds from the KIT header."""
    raw = mne.io.read_raw_kit(str(path), preload=False, verbose="ERROR")
    try:
        meas = raw.info.get("meas_date")
        start = meas.astimezone(timezone.utc).replace(tzinfo=None) if meas else None
        duration = float(raw.n_times) / float(raw.info["sfreq"])
    finally:
        try:
            raw.close()
        except Exception:
            pass
    return start, duration


def _read_scans(bids_root: Path, subject: str, session: str | None) -> dict[str, dict]:
    """``scans.tsv`` rows keyed by file name (not path), or ``{}``."""
    path = scans_tsv_path(bids_root, subject, session)
    if not path.is_file():
        return {}
    with open(path, "r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    return {Path((row.get("filename") or "").strip()).name: row for row in rows if row.get("filename")}


def _acq_number(path: Path) -> int:
    try:
        return int(parse_bids_entities_from_name(path).get("acq", "0"))
    except (TypeError, ValueError):
        return 0


def _label(entities: dict) -> str:
    parts = []
    if entities.get("task"):
        parts.append(entities["task"])
    if entities.get("run"):
        parts.append(f"run-{entities['run']}")
    if entities.get("split"):
        parts.append(f"split-{entities['split']}")
    if entities.get("proc"):
        parts.append(f"proc-{entities['proc']}")
    return " ".join(parts) or "recording"


def _fmt(value, digits=2):
    if value is None:
        return ""
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return ""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Stage 6: head movement between the HPI marker measurements of each session."
    )
    parser.add_argument("--config", "-c", type=str, default="pipeline_config_files/config_template.yml",
                        help="Path to YAML config (default: pipeline_config_files/config_template.yml)")
    parser.add_argument("--no-plots", action="store_true", help="Write the tables only, no figures.")
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as handle:
        CFG = yaml.safe_load(handle) or {}
    print(f"Loaded config from: {config_path.resolve()}")
    selection = BidsSelection.from_config(CFG)

    proj_cfg = CFG.get("project", {}) or {}
    root_override = proj_cfg.get("root_override")
    if root_override:
        root = Path(root_override).expanduser()
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    bids_root = (root.resolve() / proj_cfg["name"])
    print(f"Resolved BIDS root: {bids_root}")

    hm_cfg = CFG.get("head_movement", {}) or {}
    enabled = hm_cfg.get("enabled", True)
    warn_mm = float(hm_cfg.get("warn_mm", 5.0))
    save_plots = bool(hm_cfg.get("save_plots", True)) and not args.no_plots
    save_svg = bool(hm_cfg.get("save_svg", False))

    out_dir = bids_root / "derivatives" / STAGE_NAME
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with open(config_copy_dir(out_dir) / f"config_{stamp}.yml", "w", encoding="utf-8") as handle:
        yaml.dump(CFG, handle, default_flow_style=False)
    summary_path = out_dir / SUMMARY_NAME
    markers_path = out_dir / MARKERS_NAME
    summary_rows: list[dict] = []
    marker_rows: list[dict] = []

    def finish():
        merged = merge_summary_rows(summary_path, summary_rows,
                                    ("subject", "session", "task", "run", "split", "proc"), SUMMARY_COLUMNS)
        print(f"Wrote {summary_path} ({len(merged)} rows, {len(summary_rows)} from this run)")
        render_pipeline_report(CFG, config_path, STAGE_NAME)

    if not enabled:
        print("head_movement.enabled is false; nothing to do.")
        finish()
        return

    kit2fiff_dir = resolve_kit2fiff_derivative_root(bids_root, CFG)
    stage2_rows = load_summary_rows(kit2fiff_dir / "kit2fiff_summary.csv")
    if not stage2_rows:
        print(f"No stage-2 summary under {kit2fiff_dir}; run 2-kit_con_to_fif first.")
        finish()
        return

    subject_cfg = CFG.get("subjects", {}) or {}
    include = {str(v) for v in subject_cfg.get("include") or []}
    exclude = {str(v) for v in subject_cfg.get("exclude") or []}

    # Converted recordings with their paired markers, grouped per subject and session.
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in stage2_rows:
        if str(row.get("status", "")).strip().lower() not in ("success", "skipped"):
            continue
        con_path = (row.get("con_path") or "").strip()
        mrk_paths = [p for p in (row.get("mrk_paths") or "").split(";") if p.strip()]
        if not con_path or not mrk_paths:
            continue
        subject = str(row.get("subject") or parse_bids_entities_from_name(con_path).get("subject") or "")
        session = str(row.get("session") or "").strip() or None
        if session in ("nan", "None"):
            session = None
        if (include and subject not in include) or subject in exclude or not selection.matches(con_path):
            continue
        groups[(subject, session)].append(row)

    if not groups:
        print("No converted recordings selected.")
        finish()
        return

    for (subject, session), rows in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1] or "")):
        label = f"sub-{subject}" + (f" ses-{session}" if session else "")
        print("\n" + "=" * 70 + f"\n{label}\n" + "=" * 70)
        meg_dir = bids_root / f"sub-{subject}" / (f"ses-{session}" if session else "") / "meg"
        scans = _read_scans(bids_root, subject, session)

        # Every marker measurement of the session, ordered by acq.
        marker_files = sorted(meg_dir.glob("*_markers.mrk"), key=lambda p: (_acq_number(p), p.name))
        if session is None:
            # single-session subjects may keep session-level files one level down
            marker_files += sorted(
                (p for p in bids_root.glob(f"sub-{subject}/ses-*/meg/*_markers.mrk")),
                key=lambda p: (_acq_number(p), p.name),
            )
        markers: list[MarkerPoint] = []
        marker_by_path: dict[str, MarkerPoint] = {}
        for path in marker_files:
            try:
                positions = _read_mrk(path)
            except Exception as exc:
                print(f"  Cannot read {path.name}: {type(exc).__name__}: {exc}")
                continue
            scan_row = scans.get(path.name)
            when = _parse_time(scan_row.get("acq_time", "")) if scan_row else None
            if when is None:
                when = _mtime(path)
            point = MarkerPoint(label=f"mrk {_acq_number(path)}", file=str(path), acq=_acq_number(path),
                                minutes=0.0, positions_m=positions, time_text=when.strftime(TIME_FORMAT),
                                when=when)
            markers.append(point)
            marker_by_path[str(path.resolve())] = point
            marker_by_path[path.name] = point
        if not markers:
            print("  No marker file found; nothing to measure.")
            for row in rows:
                ent = parse_bids_entities_from_name(row["con_path"])
                summary_rows.append({
                    "timestamp": datetime.now().isoformat(timespec="seconds"), "subject": subject,
                    "session": session or "", "task": ent.get("task", ""), "run": ent.get("run", ""),
                    "split": ent.get("split", ""), "proc": ent.get("proc", ""), "con_path": row["con_path"], "status": "error",
                    "error": "no_marker_files_in_session", "mne_version": mne.__version__,
                })
            continue

        # Recording times: scans.tsv first, the KIT header otherwise.
        recordings_info = []
        for row in rows:
            con = Path(row["con_path"])
            ent = parse_bids_entities_from_name(con)
            scan_row = scans.get(con.name)
            start = _parse_time(scan_row.get("acq_time", "")) if scan_row else None
            duration = None
            if scan_row:
                try:
                    duration = float(scan_row.get("duration", "") or "nan")
                    if not np.isfinite(duration):
                        duration = None
                except ValueError:
                    duration = None
            error = ""
            if start is None or duration is None:
                try:
                    h_start, h_duration = _con_header(con)
                    start = start or h_start
                    duration = duration if duration is not None else h_duration
                except Exception as exc:
                    error = f"cannot_read_con_header: {type(exc).__name__}: {exc}"
            recordings_info.append((row, con, ent, start, duration, error))

        times = [m.when for m in markers] + [s for _, _, _, s, _, _ in recordings_info if s is not None]
        t0 = min(times)
        for marker in markers:
            marker.minutes = (marker.when - t0).total_seconds() / 60.0
        describe_markers(markers)
        for marker in markers:
            ref, prev = marker.from_reference, marker.from_previous
            marker_rows.append({
                "subject": subject, "session": session or "", "marker_file": marker.file, "acq": marker.acq,
                "time": marker.time_text, "minutes_from_session_start": _fmt(marker.minutes),
                "mean_from_first_marker_mm": _fmt(ref.mean_mm), "max_from_first_marker_mm": _fmt(ref.max_mm),
                "translation_from_first_marker_mm": _fmt(ref.translation_mm),
                "rotation_from_first_marker_deg": _fmt(ref.rotation_deg),
                "mean_from_previous_marker_mm": _fmt(prev.mean_mm) if prev else "",
                "translation_from_previous_marker_mm": _fmt(prev.translation_mm) if prev else "",
                "rotation_from_previous_marker_deg": _fmt(prev.rotation_deg) if prev else "",
                "coil_distances_from_first_marker_mm": ";".join(f"{v:.2f}" for v in ref.per_coil_mm),
            })
            print(f"  {marker.label:7s} {marker.time_text}  from first: mean {ref.mean_mm:5.2f} mm, "
                  f"translation {ref.translation_mm:5.2f} mm, rotation {ref.rotation_deg:4.2f} deg")

        bars: list[RecordingBar] = []
        plot_path = out_dir / f"sub-{subject}" / (f"ses-{session}" if session else "")
        plot_path = plot_path / (f"sub-{subject}" + (f"_ses-{session}" if session else "") + "_desc-headmovement.png")
        for row, con, ent, start, duration, error in sorted(
                recordings_info, key=lambda item: (item[3] or t0, item[1].name)):
            mrk_paths = [p.strip() for p in (row.get("mrk_paths") or "").split(";") if p.strip()]
            resolved = []
            for p in mrk_paths:
                point = marker_by_path.get(str(Path(p).resolve())) or marker_by_path.get(Path(p).name)
                if point is not None and point not in resolved:
                    resolved.append(point)
            before = resolved[0] if resolved else None
            after = resolved[-1] if len(resolved) > 1 else None
            entry = {
                "timestamp": datetime.now().isoformat(timespec="seconds"), "subject": subject,
                "session": session or "", "task": ent.get("task", ""), "run": ent.get("run", ""),
                "split": ent.get("split", ""), "proc": ent.get("proc", ""), "con_path": str(con),
                "recording_start": start.strftime(TIME_FORMAT) if start else "",
                "recording_end": (start + timedelta(seconds=duration)).strftime(TIME_FORMAT)
                if (start and duration is not None) else "",
                "duration_s": _fmt(duration, 1), "marker_before": before.file if before else "",
                "marker_after": after.file if after else "", "status": "success", "warning": "", "error": error,
                "plot": str(plot_path) if save_plots else "", "mne_version": mne.__version__,
            }
            displacement = None
            status = "success"
            if before is None:
                status, entry["error"] = "error", (entry["error"] or "paired_marker_files_not_found_in_session")
            elif after is None:
                status = "single_marker"
                entry["position_after_vs_first_marker_mm"] = _fmt(before.from_reference.mean_mm)
            else:
                try:
                    displacement = coil_displacement(before.positions_m, after.positions_m)
                    entry.update({
                        "displacement_rms_mm": _fmt(displacement.rms_mm),
                        "displacement_mean_mm": _fmt(displacement.mean_mm),
                        "displacement_max_coil_mm": _fmt(displacement.max_mm),
                        "translation_mm": _fmt(displacement.translation_mm),
                        "rotation_deg": _fmt(displacement.rotation_deg),
                        "position_after_vs_first_marker_mm": _fmt(after.from_reference.mean_mm),
                        "coils_used": ";".join(str(c) for c in displacement.coils),
                        "warning": flag_text(displacement, warn_mm),
                    })
                except Exception as exc:
                    status, entry["error"] = "error", f"displacement_failed: {type(exc).__name__}: {exc}"
            entry["status"] = status
            if start is None or duration is None:
                entry["warning"] = " | ".join(w for w in (entry["warning"], "recording_time_unknown") if w)
            start_min = ((start - t0).total_seconds() / 60.0) if start else (before.minutes if before else 0.0)
            end_min = start_min + ((duration or 0.0) / 60.0)
            bars.append(RecordingBar(label=_label(ent), start_minutes=start_min, end_minutes=end_min,
                                     displacement=displacement, status=status, warning=entry["warning"],
                                     con_path=str(con), marker_before=entry["marker_before"],
                                     marker_after=entry["marker_after"]))
            summary_rows.append(entry)
            moved = f"{displacement.rms_mm:.2f} mm" if displacement else status
            print(f"  {_label(ent):28s} {entry['recording_start'] or '?':19s} {moved:>12s} "
                  f"{('  ' + entry['warning']) if entry['warning'] else ''}")

        if save_plots:
            plot_path.parent.mkdir(parents=True, exist_ok=True)
            date_text = t0.strftime("%Y-%m-%d")
            title = f"{label}: head movement between HPI marker measurements ({date_text})"
            try:
                plot_session(markers, bars, warn_mm=warn_mm, title=title, out_path=plot_path)
                if save_svg:
                    plot_session(markers, bars, warn_mm=warn_mm, title=title,
                                 out_path=plot_path.with_suffix(".svg"), image_format="svg")
                print(f"  Saved {plot_path}")
            except Exception as exc:
                print(f"  Could not draw the figure: {type(exc).__name__}: {exc}")
                for entry in summary_rows:
                    if entry["subject"] == subject and entry["session"] == (session or ""):
                        entry["plot"] = ""
                        entry["warning"] = " | ".join(w for w in (entry["warning"], "figure_failed") if w)

    # Marker table: rows of the sessions processed now replace their previous rows
    # (strict: a momentarily unreadable table must not be rewritten without its rows).
    existing = load_summary_rows(markers_path, strict=True)
    done = {(r["subject"], r["session"]) for r in marker_rows}
    kept = [r for r in existing if (r.get("subject", ""), r.get("session", "")) not in done]
    with open(markers_path.with_name(markers_path.name + ".tmp"), "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MARKERS_COLUMNS)
        writer.writeheader()
        for r in kept + marker_rows:
            writer.writerow({c: r.get(c, "") for c in MARKERS_COLUMNS})
    replace_file(markers_path.with_name(markers_path.name + ".tmp"), markers_path)
    print(f"\nWrote {markers_path} ({len(kept) + len(marker_rows)} rows)")
    finish()
    print("Done.")


if __name__ == "__main__":
    main()
