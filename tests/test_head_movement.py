# tests/test_head_movement.py
"""Unit tests of the stage 2-b geometry and figure (synthetic HPI coils, no data needed)."""
import math
from pathlib import Path

import numpy as np
import pytest

from pipeline.mne_pipelines.kit_general_pipelines.head_movement import (
    MarkerPoint, RecordingBar, coil_displacement, describe_markers, flag_text, plot_session,
    rigid_fit, rotation_angle_deg,
)

COILS_M = np.array([  # five coils around a head, in metres (device space)
    [0.09, 0.00, 0.02], [-0.07, 0.06, 0.03], [-0.07, -0.06, 0.03], [0.02, 0.07, 0.09], [0.02, -0.07, 0.09],
])


def _rotation(axis, angle_deg):
    axis = np.asarray(axis, dtype=float)
    axis = axis / np.linalg.norm(axis)
    a = math.radians(angle_deg)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * (K @ K)


def test_rigid_fit_recovers_rotation_and_translation():
    R_true = _rotation([0, 0, 1], 7.5)
    t_true = np.array([0.004, -0.002, 0.001])
    moved = COILS_M @ R_true.T + t_true
    R, t = rigid_fit(COILS_M, moved)
    assert np.allclose(R, R_true, atol=1e-9)
    assert np.allclose(t, t_true, atol=1e-9)
    assert abs(rotation_angle_deg(R) - 7.5) < 1e-6


def test_coil_displacement_pure_translation():
    moved = COILS_M + np.array([0.003, 0.004, 0.0])  # 5 mm
    d = coil_displacement(COILS_M, moved)
    assert d.coils == [0, 1, 2, 3, 4]
    assert abs(d.rms_mm - 5.0) < 1e-9 and abs(d.mean_mm - 5.0) < 1e-9 and abs(d.max_mm - 5.0) < 1e-9
    assert abs(d.translation_mm - 5.0) < 1e-9
    assert d.rotation_deg < 1e-6
    assert flag_text(d, 5.5) == ""
    assert flag_text(d, 4.9) == "movement_above_4.9_mm"


def test_coil_displacement_rotation_has_no_centroid_translation():
    R = _rotation([1, 0, 0], 3.0)
    centre = COILS_M.mean(axis=0)
    moved = (COILS_M - centre) @ R.T + centre
    d = coil_displacement(COILS_M, moved)
    assert abs(d.rotation_deg - 3.0) < 1e-6
    assert d.translation_mm < 1e-9
    assert d.max_mm > 0


def test_coil_displacement_drops_bad_coils_and_needs_three():
    moved = COILS_M.copy()
    moved[4] = np.nan
    d = coil_displacement(COILS_M, moved)
    assert d.coils == [0, 1, 2, 3]
    with pytest.raises(ValueError):
        coil_displacement(COILS_M, moved, coils=[0, 1, 4])


def test_describe_markers_and_plot(tmp_path: Path):
    markers = []
    for k, (minutes, shift) in enumerate([(0, 0.0), (8, 0.002), (25, 0.006), (40, 0.0065)], start=1):
        positions = COILS_M + np.array([shift, 0.0, 0.0])
        markers.append(MarkerPoint(label=f"mrk {k}", file=f"m{k}.mrk", acq=k, minutes=minutes,
                                   positions_m=positions, time_text=f"t{k}"))
    describe_markers(markers)
    assert markers[0].from_reference.mean_mm == 0.0 and markers[0].from_previous is None
    assert abs(markers[2].from_reference.mean_mm - 6.0) < 1e-9
    assert abs(markers[2].from_previous.mean_mm - 4.0) < 1e-9
    bars = [
        RecordingBar("taskA run-01", 1, 7, coil_displacement(markers[0].positions_m, markers[1].positions_m), "success"),
        RecordingBar("taskB run-01", 9, 24, coil_displacement(markers[1].positions_m, markers[2].positions_m), "success",
                     warning="movement_above_3_mm"),
        RecordingBar("sleep run-01", 26, 39, None, "single_marker"),
    ]
    out = tmp_path / "session.png"
    plot_session(markers, bars, warn_mm=3.0, title="sub-01 ses-01", out_path=out)
    assert out.is_file() and out.stat().st_size > 10_000
    svg = tmp_path / "session.svg"
    plot_session(markers, bars, warn_mm=3.0, title="sub-01 ses-01", out_path=svg, image_format="svg")
    assert svg.is_file()
