"""Subject-level review of manual KIT coregistration, weighted by recording time."""

from __future__ import annotations

import csv
import math
import os
from collections import defaultdict
from pathlib import Path
from typing import Mapping, Sequence

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
from pipeline.mne_pipelines.kit_general_pipelines.utilities import replace_file


# Reasons a recording has no measured displacement because one marker file bounds it
# (the second spelling is what records written before 2026-10-23 carry, with 0 mm).
SINGLE_MARKER_REASONS = ("single_marker_source_no_displacement", "single_marker_source_zero_by_convention")

OVERVIEW_COLUMNS = (
    "subject",
    "recording_count",
    "total_recording_duration_s",
    "weighted_rms_mm",
    "weighted_displacement_mm",
    "n_single_marker_recordings",
    "n_unmeasured_displacement_recordings",
)

GROUP_STATS_COLUMNS = (
    "metric",
    "level",
    "unit",
    "n",
    "mean",
    "sd",
    "median",
    "min",
    "max",
    "note",
)

RECORDING_COLUMNS = (
    "subject",
    "recording_id",
    "fif_out",
    "recording_duration_s",
    "rms_mm",
    "prepost_marker_displacement_mm",
    "prepost_marker_coils",
    "prepost_marker_displacement_reason",
    "n_final_fit_coils",
    "coreg_dropped",
    "source_marker_1_unchecked",
    "source_marker_2_unchecked",
    "selection_captured_at",
)


def _atomic_figure_save(fig, destination: Path, image_format: str):
    temporary = destination.with_name(f"{destination.stem}.tmp{destination.suffix}")
    fig.savefig(
        temporary, format=image_format, dpi=300, bbox_inches="tight",
        facecolor="white",
    )
    replace_file(temporary, destination)


def _atomic_csv_save(destination: Path, columns: Sequence[str], rows: Sequence[Mapping]):
    temporary = destination.with_name(f"{destination.stem}.tmp{destination.suffix}")
    with open(temporary, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})
    replace_file(temporary, destination)


def _displacement_mm(row: Mapping) -> float | None:
    value = row.get("prepost_marker_displacement_mm")
    if value is None or value == "":
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _subject_rows(rows: Sequence[Mapping]) -> list[dict]:
    grouped = defaultdict(list)
    for row in rows:
        duration = float(row["recording_duration_s"])
        rms = float(row["rms_mm"])
        if not (math.isfinite(duration) and duration > 0):
            raise ValueError("every plotted recording needs a positive duration")
        if not (math.isfinite(rms) and rms >= 0):
            raise ValueError("every plotted recording needs a nonnegative RMS")
        grouped[row["subject"]].append((row, duration, rms))

    subjects = []
    for subject, recordings in sorted(grouped.items()):
        total_duration = sum(duration for _, duration, _ in recordings)
        weighted_rms = sum(
            duration * rms for _, duration, rms in recordings
        ) / total_duration
        displacement_values = [
            _displacement_mm(row) for row, _, _ in recordings
        ]
        unmeasured_count = sum(value is None for value in displacement_values)
        known_displacements = [
            (duration, displacement)
            for (_, duration, _), displacement in zip(
                recordings, displacement_values
            )
            if displacement is not None
        ]
        displacement_duration = sum(
            duration for duration, _ in known_displacements
        )
        weighted_displacement = (
            sum(
                duration * displacement
                for duration, displacement in known_displacements
            ) / displacement_duration
            if known_displacements else None
        )
        subjects.append({
            "subject": subject,
            "recording_count": len(recordings),
            "total_recording_duration_s": round(total_duration, 3),
            "weighted_rms_mm": round(weighted_rms, 3),
            "weighted_displacement_mm": (
                "" if weighted_displacement is None
                else round(weighted_displacement, 3)
            ),
            "n_single_marker_recordings": sum(
                row.get("prepost_marker_displacement_reason") in SINGLE_MARKER_REASONS
                for row, _, _ in recordings
            ),
            "n_unmeasured_displacement_recordings": unmeasured_count,
            "_rms_mm": weighted_rms,
            "_displacement_mm": weighted_displacement,
        })
    return subjects


def _describe(values: Sequence[float]) -> dict:
    """Sample statistics (SD with n-1 denominator; blank when n < 2)."""
    values = [float(value) for value in values if value is not None]
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": "", "sd": "", "median": "", "min": "", "max": ""}
    mean = sum(values) / n
    sd = (
        math.sqrt(sum((value - mean) ** 2 for value in values) / (n - 1))
        if n > 1 else None
    )
    ordered = sorted(values)
    middle = n // 2
    median = ordered[middle] if n % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        "n": n,
        "mean": round(mean, 3),
        "sd": "" if sd is None else round(sd, 3),
        "median": round(median, 3),
        "min": round(ordered[0], 3),
        "max": round(ordered[-1], 3),
    }


def group_statistics(subjects: Sequence[Mapping], rows: Sequence[Mapping]) -> list[dict]:
    """
    Cohort-level mean, SD, median and range of the two plotted quantities.

    ``subject`` rows summarise the duration-weighted per-subject values that
    appear as points in the overview plot (one value per participant), so the
    mean +/- SD describes the spread between participants. ``recording`` rows
    use the raw per-recording values. Displacement statistics only include
    recordings or subjects with a measured displacement: a recording bounded
    by one marker measurement has none (records written before 2026-10-23
    stored 0 mm for them "by convention"; the ``measured_only`` variant drops
    those too).
    """
    single_marker = SINGLE_MARKER_REASONS
    subject_rms = [row["_rms_mm"] for row in subjects]
    subject_disp = [
        row["_displacement_mm"] for row in subjects
        if row["_displacement_mm"] is not None
    ]
    recording_rms = [float(row["rms_mm"]) for row in rows]
    recording_disp = [
        value for value in (_displacement_mm(row) for row in rows)
        if value is not None
    ]
    measured_disp = [
        value for row, value in zip(rows, (_displacement_mm(row) for row in rows))
        if value is not None
        and row.get("prepost_marker_displacement_reason") not in single_marker
    ]
    specs = (
        ("final_fit_rms", "subject", subject_rms,
         "duration-weighted mean per subject; one value per plotted point"),
        ("final_fit_rms", "recording", recording_rms,
         "one value per saved recording"),
        ("prepost_marker_displacement", "subject", subject_disp,
         "duration-weighted mean per subject; subjects with unknown displacement excluded"),
        ("prepost_marker_displacement", "recording", recording_disp,
         "one value per recording with a measured displacement (single-marker recordings have none)"),
        ("prepost_marker_displacement_measured_only", "recording", measured_disp,
         "recordings with two valid marker sources only (also drops the 0 mm of pre-2026-10-23 single-marker records)"),
    )
    table = []
    for metric, level, values, note in specs:
        stats = _describe(values)
        table.append({
            "metric": metric, "level": level, "unit": "mm", "note": note, **stats,
        })
    return table


def format_group_statistics(table: Sequence[Mapping]) -> str:
    """One console line: subject-level mean +/- SD of both quantities."""
    def pick(metric):
        for row in table:
            if row["metric"] == metric and row["level"] == "subject":
                return row
        return None

    parts = []
    for metric, label in (
        ("final_fit_rms", "RMS"),
        ("prepost_marker_displacement", "displacement"),
    ):
        row = pick(metric)
        if not row or not row["n"]:
            parts.append(f"{label}: n/a")
            continue
        sd = f" +/- {row['sd']}" if row["sd"] != "" else ""
        parts.append(f"{label}: {row['mean']}{sd} mm (n={row['n']} subjects)")
    return "; ".join(parts)


def _stat_row(table: Sequence[Mapping], metric: str, level: str = "subject"):
    for row in table:
        if row["metric"] == metric and row["level"] == level:
            return row
    return None


def _draw_overview(rows: Sequence[Mapping], destination: Path, stats: Sequence[Mapping] = ()):
    height = min(11, max(5.5, 4.5 + 0.15 * len(rows)))
    fig, ax = plt.subplots(figsize=(13.5, height))
    for row in rows:
        rms = row["_rms_mm"]
        displacement = row["_displacement_mm"]
        unmeasured = displacement is None
        y = 0.0 if unmeasured else displacement
        ax.scatter(
            rms, y,
            marker="D" if unmeasured else "o",
            s=70 if unmeasured else 65,
            facecolor="white" if unmeasured else "#2563a6",
            edgecolor="#666666" if unmeasured else "white",
            linewidth=1.3 if unmeasured else 0.7,
            zorder=4,
        )

    if not rows:
        ax.text(
            0.5, 0.5, "No saved FIF with verified RMS and duration yet",
            ha="center", va="center", fontsize=11, transform=ax.transAxes,
        )
    ax.set_xlim(
        0,
        max(
            1.0,
            max((row["_rms_mm"] for row in rows), default=0) * 1.12,
        ),
    )
    ax.set_ylim(
        -0.05,
        max(
            1.0,
            max(
                (row["_displacement_mm"] or 0.0 for row in rows),
                default=0.0,
            ) * 1.16,
        ),
    )
    ax.set_xlabel(
        "RMS of the HPI marker-coil fit: coils measured by the MEG vs their digitised positions (mm)",
        fontsize=11,
    )
    ax.set_ylabel(
        "Recording-time-weighted mean pre/post HPI coil displacement (mm)",
        fontsize=11,
    )
    ax.xaxis.set_major_locator(MaxNLocator(nbins=8))
    ax.grid(color="#dce1e8", linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    rms_stats = _stat_row(stats, "final_fit_rms")
    disp_stats = _stat_row(stats, "prepost_marker_displacement")
    summary_lines = []
    if rms_stats and rms_stats["n"]:
        ax.axvline(rms_stats["mean"], color="#2563a6", linestyle="--", linewidth=1.1, zorder=2)
        if rms_stats["sd"] != "":
            ax.axvspan(
                max(0.0, rms_stats["mean"] - rms_stats["sd"]),
                rms_stats["mean"] + rms_stats["sd"],
                color="#2563a6", alpha=0.08, zorder=1, linewidth=0,
            )
        sd_text = f" ± {rms_stats['sd']:.2f}" if rms_stats["sd"] != "" else ""
        summary_lines.append(
            f"RMS: {rms_stats['mean']:.2f}{sd_text} mm (n = {rms_stats['n']} subjects)"
        )
    if disp_stats and disp_stats["n"]:
        ax.axhline(disp_stats["mean"], color="#b45309", linestyle="--", linewidth=1.1, zorder=2)
        if disp_stats["sd"] != "":
            ax.axhspan(
                max(0.0, disp_stats["mean"] - disp_stats["sd"]),
                disp_stats["mean"] + disp_stats["sd"],
                color="#b45309", alpha=0.08, zorder=1, linewidth=0,
            )
        sd_text = f" ± {disp_stats['sd']:.2f}" if disp_stats["sd"] != "" else ""
        summary_lines.append(
            f"Displacement: {disp_stats['mean']:.2f}{sd_text} mm "
            f"(n = {disp_stats['n']} subjects)"
        )
    if summary_lines:
        ax.text(
            0.99, 0.98, "\n".join(summary_lines), transform=ax.transAxes,
            ha="right", va="top", fontsize=9.5,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white",
                      edgecolor="#b8c0cc", linewidth=0.8),
            zorder=5,
        )

    if rows:
        handles = [
            Line2D([], [], marker="o", linestyle="None", color="#2563a6",
                   label="Whole experiment measured displacement for a single participant"),
        ]
        if summary_lines:
            handles.append(
                Line2D([], [], linestyle="--", color="#555555",
                       label="Mean across subjects (shaded: ± 1 SD)")
            )
        if any(row["_displacement_mm"] is None for row in rows):
            handles.append(
                Line2D([], [], marker="D", linestyle="None", color="#666666",
                       markerfacecolor="white",
                       label="Displacement unavailable")
            )
        ax.legend(
            handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.01),
            ncol=min(3, len(handles)), frameon=False, fontsize=9,
        )

    fig.tight_layout(pad=1.2)
    try:
        _atomic_figure_save(fig, destination.with_suffix(".png"), "png")
        _atomic_figure_save(fig, destination.with_suffix(".svg"), "svg")
    finally:
        plt.close(fig)


def write_coreg_rms_overview(
    rows: Sequence[Mapping], derivative_root: Path, n_unverified: int = 0
) -> dict:
    """Write subject averages, per-recording audit, cohort statistics, and a plot."""
    derivative_root.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda row: (row["subject"], row["recording_id"]))
    subjects = _subject_rows(rows)

    stats = group_statistics(subjects, rows)

    csv_path = derivative_root / "coreg_rms_overview.csv"
    recordings_csv = derivative_root / "coreg_rms_recordings.csv"
    stats_csv = derivative_root / "coreg_rms_group_stats.csv"
    _atomic_csv_save(csv_path, OVERVIEW_COLUMNS, subjects)
    _atomic_csv_save(recordings_csv, RECORDING_COLUMNS, rows)
    _atomic_csv_save(stats_csv, GROUP_STATS_COLUMNS, stats)
    _draw_overview(subjects, derivative_root / "coreg_rms_overview", stats)
    return {
        "recordings": len(rows),
        "participants": len(subjects),
        "unverified_fifs": n_unverified,
        "csv": csv_path,
        "recordings_csv": recordings_csv,
        "group_stats_csv": stats_csv,
        "group_stats": stats,
        "group_stats_text": format_group_statistics(stats),
        "png": derivative_root / "coreg_rms_overview.png",
        "svg": derivative_root / "coreg_rms_overview.svg",
    }
