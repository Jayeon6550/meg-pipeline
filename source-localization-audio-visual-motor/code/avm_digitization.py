"""
Head digitization handling for the NYUAD KIT system.

The FastSCAN II stylus file (``acq-points_headshape.pos``) contains eight
points in the NYUAD laboratory order

    1 NAS   nasion              (anatomical fiducial)
    2 LT    left tragus         (anatomical fiducial, LPA surrogate)
    3 RT    right tragus        (anatomical fiducial, RPA surrogate)
    4 LPA   coil near left PA
    5 RPA   coil near right PA
    6 CF    centre-forehead coil
    7 LF    left-forehead coil
    8 RF    right-forehead coil

while the KIT ``.mrk`` file stores the five marker coils in the acquisition
order (black, red, yellow, white, blue). The lab notes
(``coregistration_KT.m``) give the correspondence

    black  = mrk 1 <-> CF  (stylus 6)
    red    = mrk 2 <-> LPA (stylus 4)
    yellow = mrk 3 <-> RPA (stylus 5)
    white  = mrk 4 <-> LF  (stylus 7)
    blue   = mrk 5 <-> RF  (stylus 8)

so the stylus coils must be permuted to ``[CF, LPA, RPA, LF, RF]`` before being
handed to MNE, which pairs ``elp[3 + i]`` with ``mrk[i]`` positionally.

Rather than trusting the documented order blindly, :func:`match_coils` verifies
it: the five marker coils form a rigid constellation, so the correct
permutation is the one that minimises the residual of a Procrustes fit between
the ``.mrk`` and stylus point sets. All 120 permutations are evaluated and the
residual of the winner versus the runner-up is reported as a confidence margin.
"""

from __future__ import annotations

from itertools import permutations

import numpy as np


# --------------------------------------------------------------------------
# File readers
# --------------------------------------------------------------------------
def read_fastscan_points(path):
    """Read a FastSCAN II ASCII stylus/surface file.

    Comment lines start with ``%``. Stylus files carry six columns
    (x y z dx dy dz); only the first three are positions. Returns metres.
    """
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("%"):
                continue
            parts = line.split()
            try:
                vals = [float(v) for v in parts[:3]]
            except ValueError:
                continue
            if len(vals) == 3:
                rows.append(vals)
    pts = np.asarray(rows, dtype=float)
    if pts.size == 0:
        raise RuntimeError(f"No numeric points parsed from {path}")
    # FastSCAN exports millimetres.
    return pts / 1000.0


def read_markers(path):
    """Read a KIT ``.mrk`` marker file -> (5, 3) array in metres, MEG device
    coordinates."""
    from mne.io.kit.coreg import read_mrk

    return np.asarray(read_mrk(str(path)), dtype=float)


# --------------------------------------------------------------------------
# Rigid alignment utilities
# --------------------------------------------------------------------------
def procrustes_rigid(src, dst):
    """Least-squares rigid (rotation + translation, no scaling) fit of ``src``
    onto ``dst``. Returns ``(R, t, rms)`` with residual RMS in the units of the
    inputs."""
    src = np.asarray(src, float)
    dst = np.asarray(dst, float)
    cs, cd = src.mean(0), dst.mean(0)
    A = (src - cs).T @ (dst - cd)
    U, _, Vt = np.linalg.svd(A)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1.0, 1.0, d]) @ U.T
    t = cd - R @ cs
    resid = (src @ R.T + t) - dst
    rms = float(np.sqrt((resid ** 2).sum(axis=1).mean()))
    return R, t, rms


def match_coils(mrk, stylus_coils, expected=(2, 0, 1, 3, 4)):
    """Find the permutation of ``stylus_coils`` that best matches ``mrk``.

    Parameters
    ----------
    mrk : (5, 3) array
        Marker coil positions from the ``.mrk`` file (MEG device coordinates).
    stylus_coils : (5, 3) array
        The last five stylus points, in file order ``[LPA, RPA, CF, LF, RF]``.
    expected : tuple
        The documented permutation, reported alongside the empirical winner.

    Returns
    -------
    dict with the best permutation, its RMS residual, the runner-up residual,
    whether the empirical winner agrees with the documented order, and the full
    ranked table.
    """
    mrk = np.asarray(mrk, float)
    stylus_coils = np.asarray(stylus_coils, float)
    scores = []
    for perm in permutations(range(5)):
        _, _, rms = procrustes_rigid(stylus_coils[list(perm)], mrk)
        scores.append((rms, perm))
    scores.sort()
    best_rms, best_perm = scores[0]
    second_rms, second_perm = scores[1]
    return dict(
        best_permutation=list(best_perm),
        best_rms_mm=best_rms * 1000.0,
        runner_up_permutation=list(second_perm),
        runner_up_rms_mm=second_rms * 1000.0,
        margin_ratio=float(second_rms / best_rms) if best_rms > 0 else np.inf,
        expected_permutation=list(expected),
        agrees_with_documentation=bool(tuple(best_perm) == tuple(expected)),
        top5=[dict(permutation=list(p), rms_mm=r * 1000.0) for r, p in scores[:5]],
    )


def build_elp(points8, coil_permutation):
    """Assemble the 8-row ELP array MNE expects.

    Rows 0-2 are the anatomical fiducials (nasion, LPA, RPA); rows 3-7 are the
    five HPI coils in ``.mrk`` order.
    """
    points8 = np.asarray(points8, float)
    if points8.shape != (8, 3):
        raise ValueError(f"Expected 8 stylus points, got {points8.shape}")
    fiducials = points8[:3]                       # NAS, LT, RT
    coils = points8[3:][list(coil_permutation)]   # -> mrk order
    return np.vstack([fiducials, coils])


# --------------------------------------------------------------------------
# Device -> head transform averaging
# --------------------------------------------------------------------------
def average_transforms(trans_list):
    """Average a list of 4x4 rigid transforms.

    Translations are averaged arithmetically; rotations are averaged by
    orthogonalising the mean rotation matrix via SVD (the closest orthogonal
    matrix in the Frobenius sense, i.e. the chordal L2 mean on SO(3)).
    """
    mats = np.asarray([np.asarray(t) for t in trans_list], float)
    R_mean = mats[:, :3, :3].mean(axis=0)
    U, _, Vt = np.linalg.svd(R_mean)
    d = np.sign(np.linalg.det(U @ Vt))
    R = U @ np.diag([1.0, 1.0, d]) @ Vt
    t = mats[:, :3, 3].mean(axis=0)
    out = np.eye(4)
    out[:3, :3] = R
    out[:3, 3] = t
    return out


def transform_discrepancy_mm(trans_a, trans_b, points):
    """Maximum and RMS displacement (mm) induced at ``points`` by using
    ``trans_a`` instead of ``trans_b``."""
    pts = np.asarray(points, float)
    ones = np.ones((pts.shape[0], 1))
    ph = np.hstack([pts, ones])
    a = (np.asarray(trans_a) @ ph.T).T[:, :3]
    b = (np.asarray(trans_b) @ ph.T).T[:, :3]
    d = np.linalg.norm(a - b, axis=1) * 1000.0
    return dict(max_mm=float(d.max()), rms_mm=float(np.sqrt((d ** 2).mean())),
                mean_mm=float(d.mean()))
