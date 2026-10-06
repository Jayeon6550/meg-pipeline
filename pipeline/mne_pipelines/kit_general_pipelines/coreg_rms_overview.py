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


OVERVIEW_COLUMNS = (
    "subject",
    "recording_count",
    "total_recording_duration_s",
    "weighted_rms_mm",
    "weighted_displacement_mm",
    "n_single_marker_recordings",
    "n_unmeasured_displacement_recordings",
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
    os.replace(temporary, destination)


def _atomic_csv_save(destination: Path, columns: Sequence[str], rows: Sequence[Mapping]):
    temporary = destination.with_name(f"{destination.stem}.tmp{destination.suffix}")
    with open(temporary, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})
    os.replace(temporary, destination)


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
                row.get("prepost_marker_displacement_reason")
                == "single_marker_source_zero_by_convention"
                for row, _, _ in recordings
            ),
            "n_unmeasured_displacement_recordings": unmeasured_count,
            "_rms_mm": weighted_rms,
            "_displacement_mm": weighted_displacement,
        })
    return subjects


def _draw_overview(rows: Sequence[Mapping], destination: Path):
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
        "Final-fit RMS of laser scan headshape to MEG-sensor space coregistration (mm)",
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

    if rows:
        handles = [
            Line2D([], [], marker="o", linestyle="None", color="#2563a6",
                   label="Whole experiment measured displacement for a single participant"),
        ]
        if any(row["_displacement_mm"] is None for row in rows):
            handles.append(
                Line2D([], [], marker="D", linestyle="None", color="#666666",
                       markerfacecolor="white",
                       label="Displacement unavailable")
            )
        ax.legend(
            handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.01),
            ncol=2, frameon=False, fontsize=9,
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
    """Write subject averages, per-recording audit, and a high-resolution plot."""
    derivative_root.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda row: (row["subject"], row["recording_id"]))
    subjects = _subject_rows(rows)

    csv_path = derivative_root / "coreg_rms_overview.csv"
    recordings_csv = derivative_root / "coreg_rms_recordings.csv"
    _atomic_csv_save(csv_path, OVERVIEW_COLUMNS, subjects)
    _atomic_csv_save(recordings_csv, RECORDING_COLUMNS, rows)
    _draw_overview(subjects, derivative_root / "coreg_rms_overview")
    return {
        "recordings": len(rows),
        "participants": len(subjects),
        "unverified_fifs": n_unverified,
        "csv": csv_path,
        "recordings_csv": recordings_csv,
        "png": derivative_root / "coreg_rms_overview.png",
        "svg": derivative_root / "coreg_rms_overview.svg",
    }
