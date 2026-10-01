"""Project-wide visualization of saved manual KIT coregistration fit residuals."""

from __future__ import annotations

import csv
import math
import os
from pathlib import Path
from statistics import median
from typing import Mapping, Sequence

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator


OVERVIEW_COLUMNS = (
    "subject",
    "recording_id",
    "fif_out",
    "rms_mm",
    "prepost_marker_displacement_mm",
    "prepost_marker_coils",
    "prepost_marker_displacement_reason",
    "participant_median_rms_mm",
    "n_final_fit_coils",
    "coreg_dropped",
    "source_marker_1_unchecked",
    "source_marker_2_unchecked",
    "selection_captured_at",
    "high_relative_to_cohort",
    "relative_cutoff_mm",
)


def _atomic_figure_save(fig, destination: Path, image_format: str):
    temporary = destination.with_name(f"{destination.stem}.tmp{destination.suffix}")
    fig.savefig(
        temporary,
        format=image_format,
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )
    os.replace(temporary, destination)


def _displacement_mm(row: Mapping) -> float | None:
    """Return a measured pre/post displacement, never a placeholder zero."""
    value = row.get("prepost_marker_displacement_mm")
    if value is None or value == "":
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _coil_style(row: Mapping) -> tuple[str, str]:
    try:
        n_coils = int(row["n_final_fit_coils"])
    except (KeyError, TypeError, ValueError):
        n_coils = None
    if n_coils == 5:
        return "o", "#2563a6"
    if n_coils in (3, 4):
        return "^", "#d98218"
    return "s", "#777777"


def _draw_overview(rows: Sequence[Mapping], destination: Path, cutoff):
    with_displacement = [(row, _displacement_mm(row)) for row in rows]
    measured = [(row, value) for row, value in with_displacement if value is not None]
    unavailable = [row for row, value in with_displacement if value is None]
    measured_height = 5.5
    unavailable_height = min(20.0, max(1.5, 0.34 * len(unavailable)))
    height = (
        measured_height + unavailable_height + 0.8
        if measured and unavailable
        else (unavailable_height if unavailable else measured_height) + 0.8
    )
    fig = plt.figure(figsize=(13.5, height))
    if measured and unavailable:
        grid = fig.add_gridspec(
            2, 1, height_ratios=(measured_height, unavailable_height),
            hspace=0.08,
        )
        ax = fig.add_subplot(grid[0])
        ax_unavailable = fig.add_subplot(grid[1], sharex=ax)
        ax.tick_params(axis="x", labelbottom=False)
    elif unavailable:
        ax = None
        ax_unavailable = fig.add_subplot(111)
    else:
        ax = fig.add_subplot(111)
        ax_unavailable = None

    for row, displacement in measured:
        marker, color = _coil_style(row)
        ax.scatter(
            row["rms_mm"], displacement, marker=marker, s=55,
            color=color, edgecolor="white", linewidth=0.6, zorder=4,
        )
        ax.annotate(
            row["subject"], (row["rms_mm"], displacement),
            xytext=(5, 4), textcoords="offset points", fontsize=8,
            color="#28313f", zorder=6,
        )
        if row["high_relative_to_cohort"]:
            ax.scatter(
                row["rms_mm"], displacement, marker="o", s=170,
                facecolors="none", edgecolors="#c53131",
                linewidth=1.8, zorder=5,
            )

    if not rows:
        ax.text(
            0.5, 0.5,
            "No saved FIF with a verified coregistration RMS yet",
            ha="center", va="center", fontsize=11, transform=ax.transAxes,
        )

    if ax is not None:
        ax.set_ylabel(
            "Pre/post HPI coil displacement in MEG-sensor space (mm)", fontsize=11
        )
        ax.set_ylim(
            0,
            max(1.0, max((value for _, value in measured), default=0) * 1.16),
        )

    if ax_unavailable is not None:
        for index, row in enumerate(unavailable):
            marker, color = _coil_style(row)
            # Each missing value gets a separate categorical lane.
            strip_y = index
            ax_unavailable.scatter(
                row["rms_mm"], strip_y, marker=marker, s=55,
                color=color, edgecolor="white", linewidth=0.6, zorder=4,
            )
            if row["high_relative_to_cohort"]:
                ax_unavailable.scatter(
                    row["rms_mm"], strip_y, marker="o", s=170,
                    facecolors="none", edgecolors="#c53131",
                    linewidth=1.8, zorder=5,
                )
        ax_unavailable.set_ylim(-0.6, len(unavailable) - 0.4)
        ax_unavailable.invert_yaxis()
        ax_unavailable.set_yticks(range(len(unavailable)))
        ax_unavailable.set_yticklabels(
            [row["subject"] for row in unavailable], fontsize=8,
        )
        ax_unavailable.set_ylabel("Displacement\nunavailable", fontsize=10)
        ax_unavailable.tick_params(axis="y", length=0)

    x_limit = max(
        1.0,
        max((row["rms_mm"] for row in rows), default=0) * 1.12,
        cutoff * 1.08 if cutoff is not None else 0,
    )
    x_axis = ax_unavailable if ax_unavailable is not None else ax
    x_axis.set_xlim(0, x_limit)
    x_axis.set_xlabel(
        "Final-fit RMS of coregistration laser scan headshape to MEG-sensor space (mm)",
        fontsize=11,
    )
    x_axis.xaxis.set_major_locator(MaxNLocator(nbins=8))
    for axis in (ax, ax_unavailable):
        if axis is None:
            continue
        axis.grid(axis="x", color="#dce1e8", linewidth=0.8)
        axis.set_axisbelow(True)
        for spine in ("top", "right"):
            axis.spines[spine].set_visible(False)
        if cutoff is not None:
            axis.axvline(cutoff, color="#c53131", linestyle="--", linewidth=1.2)

    if rows:
        handles = [
            Line2D([], [], marker="o", linestyle="None", color="#2563a6",
                   label="5 final-fit coils"),
            Line2D([], [], marker="^", linestyle="None", color="#d98218",
                   label="3 or 4 final-fit coils"),
        ]
        if any(_coil_style(row)[0] == "s" for row in rows):
            handles.append(
                Line2D([], [], marker="s", linestyle="None", color="#777777",
                       label="Other or unknown coil count")
            )
        if cutoff is not None:
            handles.extend([
                Line2D([], [], linestyle="--", color="#c53131",
                       label=f"Relative review line: {cutoff:.3f} mm"),
                Line2D([], [], marker="o", linestyle="None", color="#c53131",
                       markerfacecolor="none", markersize=10,
                       label="High relative RMS"),
            ])
        legend_axis = ax if ax is not None else ax_unavailable
        legend_axis.legend(
            handles=handles, loc="upper right", frameon=False, fontsize=9
        )

    fig.subplots_adjust(left=0.20, right=0.96, bottom=0.13, top=0.96)
    try:
        _atomic_figure_save(fig, destination.with_suffix(".png"), "png")
        _atomic_figure_save(fig, destination.with_suffix(".svg"), "svg")
    finally:
        plt.close(fig)


def write_coreg_rms_overview(
    rows: Sequence[Mapping], derivative_root: Path, n_unverified: int = 0
) -> dict:
    """Write a cumulative CSV and high-resolution plot from verified FIF rows."""
    derivative_root.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda row: (row["subject"], row["recording_id"]))
    subject_medians = {
        subject: median(row["rms_mm"] for row in rows if row["subject"] == subject)
        for subject in {row["subject"] for row in rows}
    }
    center = median(subject_medians.values()) if subject_medians else None
    mad = (
        median(abs(value - center) for value in subject_medians.values())
        if center is not None else None
    )
    cutoff = (
        center + 3 * 1.4826 * mad
        if len(subject_medians) >= 10 and mad is not None and mad > 0
        else None
    )
    records = []
    for row in rows:
        record = dict(row)
        record["participant_median_rms_mm"] = round(
            subject_medians[row["subject"]], 3
        )
        record["high_relative_to_cohort"] = (
            cutoff is not None and row["rms_mm"] > cutoff
        )
        record["relative_cutoff_mm"] = (
            "" if cutoff is None else cutoff
        )
        records.append(record)

    csv_path = derivative_root / "coreg_rms_overview.csv"
    temporary = csv_path.with_name(f"{csv_path.stem}.tmp{csv_path.suffix}")
    with open(temporary, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=OVERVIEW_COLUMNS)
        writer.writeheader()
        for record in records:
            writer.writerow({key: record.get(key, "") for key in OVERVIEW_COLUMNS})
    os.replace(temporary, csv_path)

    _draw_overview(
        records, derivative_root / "coreg_rms_overview", cutoff,
    )
    return {
        "recordings": len(records),
        "participants": len(subject_medians),
        "high_relative": sum(row["high_relative_to_cohort"] for row in records),
        "cutoff_mm": cutoff,
        "unverified_fifs": n_unverified,
        "csv": csv_path,
        "png": derivative_root / "coreg_rms_overview.png",
        "svg": derivative_root / "coreg_rms_overview.svg",
    }
