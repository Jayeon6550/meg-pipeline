"""Head movement between HPI marker measurements of a KIT session (stage 2-b).

The KIT system has no continuous head localisation. The only information on
head movement is the position of the five HPI coils measured in MEG device
space at each marker measurement (``*_markers.mrk``). Comparing measurements
therefore gives the movement *between* two measurements, attributed to the
recordings they bound, never the movement inside a recording or when it
happened.

This module holds the geometry and the figure of stage 2-b
(``2-b-kit_head_movement.py``), kept free of pipeline I/O so the tests can
exercise them with synthetic coil positions.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
def rigid_fit(source: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Rigid transform (rotation R, translation t) mapping ``source`` onto
    ``target`` in the least-squares sense (Kabsch), ``target ~ source @ R.T + t``.
    Both arrays are (n, 3) with n >= 3 points.
    """
    source = np.asarray(source, dtype=float)
    target = np.asarray(target, dtype=float)
    if source.shape != target.shape or source.ndim != 2 or source.shape[1] != 3 or source.shape[0] < 3:
        raise ValueError("rigid_fit needs two (n, 3) arrays with n >= 3")
    centre_s = source.mean(axis=0)
    centre_t = target.mean(axis=0)
    H = (source - centre_s).T @ (target - centre_t)
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    if d == 0:
        d = 1.0
    D = np.diag([1.0, 1.0, d])
    R = Vt.T @ D @ U.T
    t = centre_t - R @ centre_s
    return R, t


def rotation_angle_deg(R: np.ndarray) -> float:
    """Angle of a rotation matrix in degrees."""
    value = (np.trace(R) - 1.0) / 2.0
    return math.degrees(math.acos(max(-1.0, min(1.0, float(value)))))


@dataclass
class Displacement:
    """Movement of the coil set between two marker measurements (millimetres)."""
    per_coil_mm: np.ndarray                 # (n,) distance moved by each coil
    rms_mm: float                           # sqrt(mean(per_coil_mm**2)), as in the manual stage-2 overview
    mean_mm: float
    max_mm: float
    translation_mm: float                   # displacement of the coil centroid
    rotation_deg: float                     # rotation of the rigid fit
    coils: list = field(default_factory=list)


def coil_displacement(before_m: np.ndarray, after_m: np.ndarray, coils=None) -> Displacement:
    """
    Displacement of the HPI coils between two measurements given in metres.

    ``coils`` restricts the calculation to these coil indices (all when None).
    Coils with a non-finite position in either measurement are dropped; fewer
    than three usable coils is an error.
    """
    before_m = np.asarray(before_m, dtype=float)
    after_m = np.asarray(after_m, dtype=float)
    if before_m.shape != after_m.shape or before_m.ndim != 2 or before_m.shape[1] != 3:
        raise ValueError("marker positions must be two (n, 3) arrays")
    indices = list(range(before_m.shape[0])) if coils is None else sorted(set(int(c) for c in coils))
    usable = [i for i in indices if np.isfinite(before_m[i]).all() and np.isfinite(after_m[i]).all()]
    if len(usable) < 3:
        raise ValueError(f"fewer than three usable coils ({len(usable)})")
    b = before_m[usable] * 1000.0
    a = after_m[usable] * 1000.0
    per_coil = np.linalg.norm(a - b, axis=1)
    R, _ = rigid_fit(b, a)
    return Displacement(
        per_coil_mm=per_coil,
        rms_mm=float(np.sqrt(np.mean(per_coil ** 2))),
        mean_mm=float(per_coil.mean()),
        max_mm=float(per_coil.max()),
        translation_mm=float(np.linalg.norm(a.mean(axis=0) - b.mean(axis=0))),
        rotation_deg=rotation_angle_deg(R),
        coils=usable,
    )


# ---------------------------------------------------------------------------
# Session layout (what the figure and the tables are built from)
# ---------------------------------------------------------------------------
@dataclass
class MarkerPoint:
    label: str                      # e.g. "mrk 3"
    file: str
    acq: int
    minutes: float                  # minutes from the session start
    positions_m: np.ndarray         # (5, 3)
    from_reference: Displacement | None = None
    from_previous: Displacement | None = None
    time_text: str = ""
    when: object = None             # datetime of the measurement (set by the stage)


@dataclass
class RecordingBar:
    label: str                      # e.g. "twotones run-01"
    start_minutes: float
    end_minutes: float
    displacement: Displacement | None   # None when only one marker bounds the recording
    status: str                     # success | single_marker | error
    warning: str = ""
    con_path: str = ""
    marker_before: str = ""
    marker_after: str = ""


def describe_markers(markers: list[MarkerPoint]) -> list[MarkerPoint]:
    """Fill ``from_reference`` (first marker) and ``from_previous`` of each marker, in place."""
    if not markers:
        return markers
    reference = markers[0].positions_m
    previous = None
    for marker in markers:
        marker.from_reference = coil_displacement(reference, marker.positions_m)
        marker.from_previous = None if previous is None else coil_displacement(previous, marker.positions_m)
        previous = marker.positions_m
    return markers


def flag_text(displacement: Displacement | None, warn_mm: float) -> str:
    if displacement is None:
        return ""
    if displacement.rms_mm > warn_mm:
        return f"movement_above_{warn_mm:g}_mm"
    return ""


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def plot_session(markers: list[MarkerPoint], recordings: list[RecordingBar], *, warn_mm: float,
                 title: str, out_path, image_format: str = "png", dpi: int = 200) -> None:
    """
    Two panels over the session clock (minutes from the first measurement):

    1. the distance of every HPI coil, and their mean, from its position at the
       first marker measurement (head position drift over the session);
    2. one bar per recording from its start to its end, at the height of the
       coil displacement between the two markers that bound it (RMS over the
       coils). Recordings bounded by a single marker are hatched at zero.
    """
    import matplotlib
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D

    fig, (ax_pos, ax_rec) = plt.subplots(
        2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [1.1, 1.0], "hspace": 0.12},
    )
    fig.suptitle(title, fontsize=12, fontweight="bold")

    # Panel 1: coil positions relative to the first marker
    if markers:
        minutes = np.array([m.minutes for m in markers])
        n_coils = max(len(m.from_reference.per_coil_mm) for m in markers if m.from_reference is not None)
        coil_curves = np.full((len(markers), n_coils), np.nan)
        for row, marker in enumerate(markers):
            if marker.from_reference is not None:
                d = marker.from_reference
                for col, index in enumerate(d.coils):
                    if index < n_coils:
                        coil_curves[row, index] = d.per_coil_mm[col]
        for index in range(n_coils):
            ax_pos.plot(minutes, coil_curves[:, index], color="0.6", linewidth=0.9, marker=".",
                        markersize=4, zorder=2)
        means = np.array([m.from_reference.mean_mm if m.from_reference else np.nan for m in markers])
        ax_pos.plot(minutes, means, color="#1f4e79", linewidth=2.2, marker="o", markersize=5, zorder=3,
                    label="mean of the coils")
        for index, (marker, mean) in enumerate(zip(markers, means)):
            ax_pos.annotate(marker.label, (marker.minutes, mean), textcoords="offset points",
                            xytext=(0, 7 if index % 2 == 0 else 17), ha="center", fontsize=7.5, color="#1f4e79")
            ax_rec.axvline(marker.minutes, color="#1f4e79", linewidth=0.7, linestyle=":", zorder=1)
    ax_pos.axhline(warn_mm, color="#c0392b", linewidth=1.0, linestyle="--", zorder=1)
    ax_pos.set_ylabel("distance from the first\nmarker measurement (mm)")
    highest = [warn_mm]
    if markers:
        highest.append(float(np.nanmax(coil_curves)) if np.isfinite(coil_curves).any() else 0.0)
    ax_pos.set_ylim(0, max(highest) * 1.18 + 0.5)
    ax_pos.grid(True, axis="y", linewidth=0.4, alpha=0.5)
    ax_pos.legend(handles=[
        Line2D([], [], color="#1f4e79", linewidth=2.2, marker="o", markersize=5, label="mean of the HPI coils"),
        Line2D([], [], color="0.6", linewidth=0.9, marker=".", markersize=4, label="single coils"),
        Line2D([], [], color="#c0392b", linewidth=1.0, linestyle="--", label=f"warning level {warn_mm:g} mm"),
    ], loc="upper left", fontsize=8, frameon=False)

    # Panel 2: displacement between the markers bounding each recording
    heights = []
    for rec in recordings:
        width = max(rec.end_minutes - rec.start_minutes, 0.05)
        if rec.displacement is None:
            ax_rec.bar(rec.start_minutes, 0.0, width=width, align="edge", color="none",
                       edgecolor="0.5", hatch="////", linewidth=0.8, zorder=2)
            label_y, value_text = 0.0, "n/a"
        else:
            value = rec.displacement.rms_mm
            heights.append(value)
            flagged = value > warn_mm
            ax_rec.bar(rec.start_minutes, value, width=width, align="edge",
                       color="#e67e22" if flagged else "#5b9bd5", edgecolor="white", linewidth=0.6, zorder=2)
            label_y, value_text = value, f"{value:.1f} mm"
        ax_rec.annotate(f"{rec.label}  {value_text}", (rec.start_minutes + width / 2.0, label_y),
                        textcoords="offset points", xytext=(0, 3), ha="center", va="bottom", fontsize=7,
                        rotation=90)
    ax_rec.axhline(warn_mm, color="#c0392b", linewidth=1.0, linestyle="--", zorder=1)
    # Room above the tallest bar (and the warning line) for the rotated labels.
    top = max([warn_mm] + heights) * 2.3 if (heights or warn_mm) else 1.0
    ax_rec.set_ylim(0, top)
    ax_rec.set_ylabel("coil displacement between the\nmarkers bounding the recording (mm)")
    ax_rec.set_xlabel("minutes from the first marker measurement")
    ax_rec.grid(True, axis="y", linewidth=0.4, alpha=0.5)
    ax_rec.legend(handles=[
        Patch(facecolor="#5b9bd5", label="measured (two markers)"),
        Patch(facecolor="#e67e22", label=f"above {warn_mm:g} mm"),
        Patch(facecolor="none", edgecolor="0.5", hatch="////", label="one marker only: not measurable"),
        Line2D([], [], color="#1f4e79", linewidth=0.7, linestyle=":", label="marker measurement"),
    ], loc="upper right", fontsize=7.5, frameon=False, ncol=2)
    if markers or recordings:
        xs = [m.minutes for m in markers] + [r.end_minutes for r in recordings] + [r.start_minutes for r in recordings]
        ax_rec.set_xlim(min(xs) - 1.0, max(xs) + 1.0)

    fig.savefig(out_path, format=image_format, dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
