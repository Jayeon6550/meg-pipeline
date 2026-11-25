# 20-kit_dipole_fit.py
# Stage 20: equivalent current dipole (ECD) fits of the evoked responses.
#
# A dipole fit answers a different question from the distributed estimates of
# stage 18: where is the single (or bilateral) generator of a well-defined
# evoked component, how strong is it and how well does one point source
# explain the field. It is the classical localiser for the primary visual,
# auditory and motor responses, and the quantity clinicians read.
#
# Per fit of ``dipoles.fits`` (a name, a task, the event codes to pool, a time
# window and the number of dipoles):
#   1. Evoked: the stage-10 averages of the chosen codes of every recording of
#      the task, pooled with nave weights (``combine_evokeds_nave``), MEG
#      channels only, bad channels dropped.
#   2. Noise covariance: the stage-18 covariance of the recording when it
#      exists, otherwise computed from the baselines of the stage-10 epochs.
#   3. Head model: the transform of ``source.coregistration`` (stage 15 or 16)
#      and the stage-17 BEM solution of the subject.
#   4. ``mne.fit_dipole`` at every sample of the window: one dipole per time
#      point (free position and orientation). ``n_dipoles: 1`` fits all
#      sensors; ``n_dipoles: 2`` fits the left and the right sensor half
#      separately (sensors split at the head midline), the usual way to get
#      one dipole per hemisphere for bilateral responses (auditory N100m,
#      motor fields).
#   5. The instant of the best goodness of fit (GOF) in the window is the
#      reported dipole: position in head coordinates, in the MRI of the
#      subject and in MNI space, orientation, amplitude (nAm), GOF, and the
#      confidence volume MNE derives. The noise covariance handed to
#      ``fit_dipole`` is divided by the number of averaged trials (nave), so the
#      confidence volume is that of the fitted average (MNE's fit_dipole does
#      not scale it; position, orientation and GOF do not depend on the
#      scale). Fits below ``min_gof`` are flagged.
#   6. How much the dipole explains: MNE's GOF is the explained variance of
#      the WHITENED field (data and model divided by the noise covariance)
#      over the sensors that were fitted (100 % = the dipole reproduces the
#      measured field exactly), at the best instant and averaged over the
#      window; the explained-variance columns below are computed on the raw
#      field, so the two differ slightly. The field each reported dipole produces is computed with
#      ``mne.make_forward_dipole`` and compared with the measured field over
#      ALL sensors (also for a hemisphere fit), per dipole and for the sum of
#      the dipoles: ``explained_all_sensors_percent`` and
#      ``explained_all_dipoles_percent``.
#   7. Topographies: the measured field across the window (a sequence of
#      topomaps), and at the best instant the measured field, the field of
#      each dipole, their sum and the residual, on one colour scale.
#
# Outputs, under derivatives/20-kit_dipole_fit/sub-<label>/:
#   sub-<label>_fit-<name>_hemi-<all|left|right>_desc-dipole.dip       (mne.Dipole, every time point)
#   sub-<label>_fit-<name>_hemi-<...>_desc-dipole_timecourse.tsv       (time, gof, amplitude, position, orientation)
#   sub-<label>_fit-<name>_desc-dipole.json                            (provenance + the reported dipoles)
#   figures/sub-<label>_fit-<name>_desc-dipolegof.png                  (GOF and amplitude over the window)
#   figures/sub-<label>_fit-<name>_hemi-<...>_desc-dipoleloc.png       (orthoview on the MRI)
#   figures/sub-<label>_fit-<name>_desc-dipolefield.png                (measured, dipole field(s), sum, residual)
#   figures/sub-<label>_fit-<name>_desc-topomaps.png                   (measured field across the window)
#   dipole_fit_summary.csv                                             (one row per fit and dipole)

from __future__ import annotations

import argparse
import re
import json
from pathlib import Path

import numpy as np

import mne

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    STAGE_FORWARD,
    STAGE_INVERSE,
    ConditionCatalog,
    combine_evokeds_nave,
    coreg_for_subject,
    load_config,
    natural_key,
    now_iso,
    read_evokeds_by_code,
    resolve_bids_root,
    save_figure,
    select_subjects,
    snapshot_config,
    stage6_recordings,
    stage6_subjects,
    stage_root,
    truthy,
    use_agg,
    read_json,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import load_summary_rows, merge_summary_rows, replace_file

STAGE_DIPOLE = "20-kit_dipole_fit"
SUMMARY_COLUMNS = [
    "timestamp", "subject", "fit", "task", "codes", "hemi", "n_recordings", "nave", "n_channels", "window_tmin",
    "window_tmax", "sensors", "fit_at", "best_time_s", "field_rms_ft", "gof_percent", "gof_window_mean_percent", "explained_all_sensors_percent",
    "explained_all_dipoles_percent", "amplitude_nam", "pos_head_mm", "pos_mri_mm", "pos_mni_mm",
    "ori", "conf_vol_mm3", "cov_source", "coreg_source", "mri_subject", "status", "warning", "message",
    "dip_file", "timecourse_tsv", "mne_version",
]


# -------------------------------
# Settings
# -------------------------------
def dipole_settings(cfg) -> dict:
    block = cfg.get("dipoles") or {}
    fits = []
    for item in block.get("fits") or []:
        item = item or {}
        name = str(item.get("name") or "").strip()
        if not name:
            raise ValueError("every entry of dipoles.fits needs a name")
        window = [float(v) for v in (item.get("window") or [0.05, 0.15])]
        if len(window) != 2 or window[1] <= window[0]:
            raise ValueError(f"dipoles.fits[{name}].window must be [tmin, tmax] with tmax > tmin")
        n_dip = int(item.get("n_dipoles", 1))
        if n_dip not in (1, 2):
            raise ValueError(f"dipoles.fits[{name}].n_dipoles must be 1 (all sensors) or 2 (one per hemisphere)")
        sensors = str(item.get("sensors") or "all").strip().lower()
        if sensors not in ("all", "left", "right"):
            raise ValueError(f"dipoles.fits[{name}].sensors must be all, left or right")
        if n_dip == 2 and sensors != "all":
            raise ValueError(f"dipoles.fits[{name}]: sensors {sensors} needs n_dipoles 1 (2 already splits the array)")
        fit_at = str(item.get("fit_at") or "best_gof").strip().lower()
        if fit_at not in ("best_gof", "field_peak"):
            raise ValueError(f"dipoles.fits[{name}].fit_at must be best_gof or field_peak")
        fits.append({
            "name": name, "task": str(item.get("task") or ""), "codes": [str(c) for c in (item.get("codes") or [])],
            "window": window, "n_dipoles": n_dip, "sensors": sensors, "fit_at": fit_at,
            "description": str(item.get("description") or ""),
        })
    return {
        "enabled": truthy(block.get("enabled", True), True),
        "fits": fits,
        "noise_cov": str(block.get("noise_cov") or "stage15").lower(),
        "cov_method": str(block.get("cov_method") or "shrunk"),
        "min_gof": float(block.get("min_gof", 70.0)),
        "min_separation_mm": float(block.get("min_separation_mm", 30.0)),
        "save_plots": truthy(block.get("save_plots", True), True),
        "n_jobs": int(block.get("n_jobs", 1)),
    }


# -------------------------------
# Inputs
# -------------------------------
def _bem_for_subject(bids_root: Path, subject: str) -> Path | None:
    for row in load_summary_rows(stage_root(bids_root, STAGE_FORWARD, create=False) / "forward_summary.csv"):
        if str(row.get("subject", "")) != subject or row.get("status") not in ("created", "skipped_existing_output"):
            continue
        bem = Path(row.get("bem_fif") or "")
        if bem.is_file():
            return bem
    return None


def _stage15_cov(bids_root: Path, subject: str, stem: str) -> Path | None:
    path = stage_root(bids_root, STAGE_INVERSE, create=False) / f"sub-{subject}" / f"{stem}_desc-noise_cov.fif"
    return path if path.is_file() else None


def _baseline_covariance(recordings: list[dict], codes: list[str], method: str,
                         ch_names: list[str]) -> tuple[mne.Covariance, dict]:
    """Covariance of the baseline samples of the stage-10 epochs of the chosen codes, all recordings
    pooled, on ``ch_names`` (the channels of the evoked that is fitted, in its order)."""
    pieces, used = [], []
    for rec in recordings:
        for code in codes:
            cond = rec["conditions"].get(code)
            if not cond or not cond.get("epochs_fif") or not Path(cond["epochs_fif"]).is_file():
                continue
            epochs = mne.read_epochs(str(cond["epochs_fif"]), preload=True, verbose=False)
            baseline = cond.get("baseline")
            if isinstance(baseline, str):
                baseline = [float(v) for v in baseline.strip("()[] ").split(",")] if baseline.strip("()[] ") else None
            if baseline:
                lo, hi = float(baseline[0]), float(baseline[1])
            elif epochs.tmin < 0:
                lo, hi = float(epochs.tmin), 0.0
            else:
                continue
            lo, hi = max(lo, float(epochs.tmin)), min(hi, float(epochs.tmax))
            if hi <= lo:
                continue
            if not all(name in epochs.ch_names for name in ch_names):
                continue  # this recording lacks a fitted channel
            epochs.pick(list(ch_names))
            epochs.info["bads"] = []
            pieces.append(epochs.crop(lo, hi, include_tmax=False))
            used.append({"recording": rec["stem"], "code": code, "window": [lo, hi], "n_epochs": len(epochs)})
    if not pieces:
        raise RuntimeError("no stage-10 epochs with a baseline are available for the noise covariance")
    n = min(len(p.times) for p in pieces)
    data = np.concatenate([p.get_data()[:, :, :n] for p in pieces], axis=0)
    pooled = mne.EpochsArray(data, pieces[0].info.copy(), tmin=0.0, verbose=False)
    # data rank with a relative tolerance: ICA leaves the data rank-deficient (see stage 18)
    rank = {k: int(v) for k, v in mne.compute_rank(pooled, rank=None, tol=1e-6, tol_kind="relative",
                                                    verbose=False).items()}
    cov = mne.compute_covariance(pooled, method=method, rank=rank, verbose=False)
    return cov, {"source": "baseline", "method": method, "n_epochs": int(data.shape[0]), "pieces": used}


def _hemisphere_picks(info) -> dict[str, list[str]]:
    """Channel names of the left and the right sensor half (x < 0 / x >= 0 in head coordinates)."""
    from mne.transforms import apply_trans
    picks = mne.pick_types(info, meg=True, ref_meg=False, exclude="bads")
    left, right = [], []
    for index in picks:
        ch = info["chs"][index]
        loc = apply_trans(info["dev_head_t"], ch["loc"][:3])
        (left if loc[0] < 0 else right).append(ch["ch_name"])
    return {"left": left, "right": right}


def _ica_maps(task_recs: list[dict], ch_names: list[str]) -> tuple[np.ndarray | None, list[str]]:
    """
    Sensor topographies of the ICA components stage 9 removed from the recordings
    of a fit (rows, over ``ch_names``), read through the stage-10 record (its input,
    the stage-9 FIF, names the ICA solution in its provenance file).

    ICA removes those components from the data but not from the forward model:
    a dipole's field still contains them, so the fit would try to explain parts
    of the field the data no longer have. They are therefore applied as SSP
    projectors to the data and the model alike (MNE projects the gain with the
    evoked's projectors), the standard way to make a forward model match
    ICA-cleaned data.
    """
    rows, notes = [], []
    for rec in task_recs:
        record = rec.get("record") or {}
        excluded = [int(i) for i in (record.get("ica_excluded") or [])]
        if not excluded:
            continue
        filtered = Path(str((record.get("input") or {}).get("path") or ""))
        provenance = read_json(filtered.with_name(filtered.name + ".json")) or {}
        ica_path = Path(str(provenance.get("ica_fif") or ""))
        if not ica_path.is_file():
            notes.append(f"{rec['stem']}: ICA solution not found ({ica_path}); its components are not projected")
            continue
        ica = mne.preprocessing.read_ica(str(ica_path), verbose=False)
        maps = ica.get_components()  # channels x components, ica.ch_names order
        missing = [name for name in ch_names if name not in ica.ch_names]
        if missing:
            notes.append(f"{rec['stem']}: the ICA lacks {len(missing)} channel(s); its components are not projected")
            continue
        index = [ica.ch_names.index(name) for name in ch_names]
        rows.extend(maps[index, component] for component in excluded if component < maps.shape[1])
    return (np.asarray(rows, float) if rows else None), notes


def _projector_basis(maps: np.ndarray | None, ch_names: list[str], subset: list[str]) -> np.ndarray | None:
    """Orthonormal basis (channels of ``subset`` x k) of the ICA maps restricted to ``subset``."""
    if maps is None or not len(maps):
        return None
    index = [ch_names.index(name) for name in subset]
    u, singular, _ = np.linalg.svd(maps[:, index].T, full_matrices=False)
    keep = singular > singular[0] * 1e-6
    return u[:, keep] if keep.any() else None


def _ica_projections(basis: np.ndarray, names: list[str]) -> list:
    return [mne.Projection(data={"nrow": 1, "ncol": len(names), "row_names": None, "col_names": list(names),
                                 "data": basis[:, k][None, :]},
                           desc=f"ICA-removed component space {k + 1}", kind=1, active=False)
            for k in range(basis.shape[1])]


# -------------------------------
# Fitting and reporting
# -------------------------------
def _fit(evoked: mne.Evoked, cov: mne.Covariance, bem_path: Path, trans_path: Path, window, n_jobs: int,
         ica_basis: np.ndarray | None = None):
    part = evoked.copy().crop(window[0], window[1], include_tmax=True)
    if ica_basis is not None:
        # the removed ICA components as projectors: applied to the data here and
        # to the forward model by fit_dipole; the rank follows from the info
        part.add_proj(_ica_projections(ica_basis, part.ch_names), remove_existing=False)
        part.apply_proj()
        rank = "info"
    else:
        # whiten in the subspace the noise covariance spans (rank-deficient after ICA)
        rank = {k: int(v) for k, v in mne.compute_rank(cov, info=part.info, verbose=False).items()}
    # the covariance describes single trials; the fitted data is an average of
    # nave trials, whose noise covariance is cov / nave (fit_dipole leaves the
    # scale alone: it only changes the confidence volume, not the fit)
    cov_fit = cov.copy()
    cov_fit["data"] = cov_fit["data"] / max(int(getattr(part, "nave", 1) or 1), 1)
    dip, residual = mne.fit_dipole(part, cov_fit, str(bem_path), str(trans_path), n_jobs=n_jobs, rank=rank, verbose=False)
    return part, dip, residual


def _report_dipole(dip: mne.Dipole, index: int, trans, mri_subject: str, subjects_dir: Path) -> dict:
    from mne.transforms import apply_trans, invert_transform
    pos_head = dip.pos[index]  # metres, head coordinates
    head_mri = trans if trans["from"] == mne.io.constants.FIFF.FIFFV_COORD_HEAD else invert_transform(trans)
    pos_mri = apply_trans(head_mri, pos_head)
    mni_note = ""
    try:
        pos_mni = mne.head_to_mni(pos_head[np.newaxis, :], mri_subject, trans, subjects_dir=str(subjects_dir))[0]
    except Exception as exc:  # noqa: BLE001 (a template or scaled copy without talairach.xfm, a wrong subjects_dir)
        pos_mni = np.full(3, np.nan)
        mni_note = f"no MNI coordinates: {type(exc).__name__}: {exc}"
    conf = {}
    if getattr(dip, "conf", None):
        for key, values in dip.conf.items():
            try:
                conf[key] = float(values[index])
            except (TypeError, IndexError, ValueError):
                continue
    return {
        "time_s": float(dip.times[index]), "gof_percent": float(dip.gof[index]),
        "amplitude_nam": float(dip.amplitude[index] * 1e9),
        "pos_head_mm": [round(float(v) * 1000.0, 2) for v in pos_head],
        "pos_mri_mm": [round(float(v) * 1000.0, 2) for v in pos_mri],
        "pos_mni_mm": [None if not np.isfinite(v) else round(float(v), 2) for v in pos_mni],
        "ori": [round(float(v), 4) for v in dip.ori[index]],
        "conf_vol_mm3": round(conf["vol"] * 1e9, 2) if "vol" in conf else None,
        "conf": conf, "mni_note": mni_note,
    }


def _field_rms(evoked_part: mne.Evoked) -> np.ndarray:
    """Root mean square of the field over the fitted sensors at every sample (fT)."""
    return np.sqrt(np.mean(evoked_part.data ** 2, axis=0)) * 1e15


def _plot_gof(results: dict, window, out_path: Path, title: str, min_gof: float):
    plt = use_agg()
    fig, (ax0, ax1, ax2) = plt.subplots(3, 1, figsize=(7.5, 7.0), sharex=True)
    for hemi, item in results.items():
        dip = item["dip"]
        ax0.plot(dip.times * 1000, _field_rms(item["evoked_part"]), label=f"{hemi} sensors", lw=1.4)
        ax1.plot(dip.times * 1000, dip.gof, label=hemi, lw=1.4)
        ax2.plot(dip.times * 1000, dip.amplitude * 1e9, label=hemi, lw=1.4)
        best = item["best"]
        for ax in (ax0, ax1, ax2):
            ax.axvline(best["time_s"] * 1000, color="0.5", lw=0.8, ls=":")
    if any(t <= 0 <= u for t, u in [window]):
        for ax in (ax0, ax1, ax2):
            ax.axvline(0, color="k", lw=0.8, alpha=0.6)
    ax0.set_ylabel("field RMS (fT)")
    ax0.legend(fontsize=8, frameon=False)
    ax1.axhline(min_gof, color="#c0392b", lw=0.9, ls="--", label=f"min GOF {min_gof:g} %")
    ax1.set_ylabel("goodness of fit (%)")
    ax1.set_ylim(0, 100)
    ax1.legend(fontsize=8, frameon=False)
    ax2.set_ylabel("dipole amplitude (nAm)")
    ax2.set_xlabel("time (ms; dotted: reported instant)")
    ax0.set_title(title, fontsize=10)
    for ax in (ax0, ax1, ax2):
        ax.grid(True, lw=0.3, alpha=0.5)
    fig.tight_layout()
    save_figure(fig, out_path)


def _plot_location(dip: mne.Dipole, index: int, trans_path: Path, mri_subject: str, subjects_dir: Path,
                   out_path: Path, title: str):
    plt = use_agg()
    fig = dip.plot_locations(str(trans_path), mri_subject, subjects_dir=str(subjects_dir), mode="orthoview",
                             idx=index, show_all=False, show=False, title=title)
    save_figure(fig, out_path)


def _predicted_field(dip: mne.Dipole, index: int, bem_path: Path, trans_path: Path, evoked: mne.Evoked) -> np.ndarray:
    """The field (one value per channel of ``evoked``, in the order of ``evoked``) that the
    dipole at sample ``index`` produces on every sensor: the forward of one dipole."""
    one = dip[index]
    fwd, stc = mne.make_forward_dipole(one, str(bem_path), evoked.info, str(trans_path), verbose=False)
    # the forward of a dipole has fixed orientation (the fitted one): no cps
    import warnings
    with warnings.catch_warnings():
        # the dipole's amplitude is positive by construction (its orientation carries the sign)
        warnings.filterwarnings("ignore", message="Source estimate only contains currents with positive values")
        warnings.filterwarnings("ignore", message="The maximum current magnitude is")
        pred = mne.apply_forward(fwd, stc, evoked.info, use_cps=False, verbose=False)
    pred.reorder_channels([name for name in evoked.ch_names if name in pred.ch_names])
    out = np.zeros(len(evoked.ch_names))
    rows = {name: i for i, name in enumerate(pred.ch_names)}
    for i, name in enumerate(evoked.ch_names):
        if name in rows:
            out[i] = pred.data[rows[name], 0]
    return out


def _explained_variance(data: np.ndarray, predicted: np.ndarray) -> float:
    """1 - ||data - predicted||^2 / ||data||^2 in percent (MNE's GOF for one sensor set),
    floored at 0: a negative value means the dipole's field is further from the
    measurement than no source at all (a poor fit, or a dipole evaluated at an
    instant other than its own best one), which reads as 0 % explained."""
    denominator = float(np.sum(data ** 2))
    if denominator <= 0:
        return float("nan")
    return float(max(0.0, 100.0 * (1.0 - np.sum((data - predicted) ** 2) / denominator)))


def _plot_field(evoked: mne.Evoked, predicted: dict, best_time: float, out_path: Path, title: str) -> dict:
    """
    Measured field at the best time, the field of each fitted dipole at that
    instant (``predicted``: hemi -> field vector), their sum (two-dipole fits)
    and the residual, all on the same colour scale, with the explained
    variance over all sensors in the panel titles. Returns those numbers.
    """
    plt = use_agg()
    measured = evoked.copy().crop(best_time, best_time)
    data = measured.data[:, 0]
    panels = [("measured", measured)]
    total = None
    explained = {}
    for hemi, vec in predicted.items():
        explained[hemi] = _explained_variance(data, vec)
        pred_t = measured.copy()
        pred_t.data[:, 0] = vec
        panels.append((f"dipole {hemi}  ({explained[hemi]:.0f} % of the field)", pred_t))
        total = vec.copy() if total is None else total + vec
    explained["all_dipoles"] = _explained_variance(data, total)
    if len(predicted) > 1:
        summed = measured.copy()
        summed.data[:, 0] = total
        panels.append((f"all dipoles  ({explained['all_dipoles']:.0f} %)", summed))
    residual = measured.copy()
    residual.data[:, 0] = data - total
    panels.append((f"residual  ({100 - explained['all_dipoles']:.0f} % left)", residual))
    # plot_topomap draws magnetometer data in fT (scaling 1e15); the limits
    # must be given in those units, else every panel saturates
    scale = 1e15
    vmax = float(np.abs(data).max()) * scale
    fig, axes = plt.subplots(1, len(panels), figsize=(3.2 * len(panels), 3.6))
    for ax, (label, ev) in zip(np.atleast_1d(axes), panels):
        ev.plot_topomap(times=[best_time], axes=ax, colorbar=False, show=False, vlim=(-vmax, vmax), time_format="",
                        extrapolate="local", sensors=False, contours=6, cmap="RdBu_r", scalings={"mag": scale})
        ax.set_title(label, fontsize=9)
    fig.suptitle(f"{title}  (t = {best_time * 1000:.0f} ms, same colour scale, +/- {vmax:.0f} fT)", fontsize=10)
    fig.tight_layout()
    save_figure(fig, out_path)
    return explained


def _plot_topomap_sequence(evoked: mne.Evoked, window, out_path: Path, title: str, n: int = 8):
    """The measured field at n instants across the fit window (the component's topography over time)."""
    plt = use_agg()
    times = np.linspace(window[0], window[1], n)
    fig = evoked.plot_topomap(times=times, ncols=n, nrows=1, show=False, colorbar=True, time_unit="ms",
                              extrapolate="local", sensors=False)
    fig.suptitle(title, fontsize=10)
    save_figure(fig, out_path)


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 20: equivalent current dipole fits of the evoked responses.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--fits", nargs="+", help="Only these fit names.")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = dipole_settings(cfg)
    if not settings["enabled"]:
        print("dipoles.enabled is false; nothing to do.")
        return
    if not settings["fits"]:
        print("dipoles.fits is empty; nothing to fit. Add entries (name, task, codes, window, n_dipoles).")
        return
    fits = [f for f in settings["fits"] if not args.fits or f["name"] in args.fits]
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_DIPOLE)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    subjects = select_subjects(cfg, stage6_subjects(bids_root))
    print(f"Subjects with stage-10 evoked responses: {subjects}; fits: {[f['name'] for f in fits]}")

    rows = []
    for subject in subjects:
        print(f"\n[sub-{subject}]")
        sub_dir = out_root / f"sub-{subject}"
        fig_dir = sub_dir / "figures"
        sub_dir.mkdir(parents=True, exist_ok=True)
        coreg, coreg_message = coreg_for_subject(bids_root, cfg, subject)
        bem_path = _bem_for_subject(bids_root, subject)
        recordings = stage6_recordings(bids_root, cfg, subject)
        for fit in fits:
            base_row = {"timestamp": now_iso(), "subject": subject, "fit": fit["name"], "task": fit["task"],
                        "codes": ";".join(fit["codes"]), "window_tmin": fit["window"][0], "window_tmax": fit["window"][1],
                        "mne_version": mne.__version__, "status": "failed", "warning": "", "message": ""}
            fit_rows = []
            record_file = sub_dir / f"sub-{subject}_fit-{fit['name']}_desc-dipole.json"
            # the outputs of an earlier run of this fit go first, so a failed
            # run never leaves its predecessor's figures next to a failed row
            record_file.unlink(missing_ok=True)
            for old in sub_dir.glob(f"sub-{subject}_fit-{fit['name']}_hemi-*"):
                old.unlink(missing_ok=True)
            if fig_dir.is_dir():
                # exact continuations only: "_fit-visual_*" must not take the
                # figures of "_fit-visual_bilateral" with it
                for pattern in (f"sub-{subject}_fit-{fit['name']}_desc-*", f"sub-{subject}_fit-{fit['name']}_hemi-*"):
                    for old in fig_dir.glob(pattern):
                        old.unlink(missing_ok=True)
            try:
                if coreg is None:
                    raise RuntimeError(coreg_message)
                if bem_path is None:
                    raise RuntimeError("no stage-17 BEM solution for this subject (run 17-kit_forward_model.py)")
                task_recs = [r for r in recordings if not fit["task"] or str(r["entities"].get("task") or "") == fit["task"]]
                if not task_recs:
                    raise RuntimeError(f"no stage-10 recording of task {fit['task']!r}")
                codes = fit["codes"] or sorted({c for r in task_recs for c in r["conditions"]}, key=natural_key)
                evokeds, naves = [], 0
                for rec in task_recs:
                    by_code = read_evokeds_by_code(rec["evoked_fif"])
                    for code in codes:
                        if code in by_code:
                            evokeds.append(by_code[code])
                            naves += int(by_code[code].nave or 0)
                if not evokeds:
                    raise RuntimeError(f"none of the codes {codes} has an evoked response in task {fit['task']!r}")
                evoked = combine_evokeds_nave(evokeds, interpolate_bads=False)
                evoked.pick(mne.pick_types(evoked.info, meg=True, ref_meg=False, exclude="bads"))
                print(f"  {fit['name']}: {len(evokeds)} evoked(s) of {len(task_recs)} recording(s), codes {codes}, "
                      f"nave {naves}, {len(evoked.ch_names)} channels, window {fit['window']} s")
                # noise covariance
                cov_source, cov = "", None
                if settings["noise_cov"] == "stage15":
                    for rec in task_recs:
                        path = _stage15_cov(bids_root, subject, rec["stem"])
                        if path is not None:
                            cov = mne.read_cov(str(path), verbose=False)
                            cov_source = f"stage15:{path.name}"
                            break
                if cov is not None:
                    missing = [name for name in evoked.ch_names if name not in cov.ch_names]
                    if missing:
                        # bad channels re-reviewed after stage 18: its covariance
                        # lacks channels of the evoked; use the epoch baselines
                        print(f"  the stage-18 covariance lacks {len(missing)} channel(s) of the evoked "
                              f"({', '.join(missing[:5])}...); using the epoch baselines")
                        cov, cov_source = None, ""
                if cov is None:
                    cov, info = _baseline_covariance(task_recs, codes, settings["cov_method"], evoked.ch_names)
                    cov_source = f"baseline ({info['n_epochs']} epochs, {info['method']})"
                print(f"  noise covariance: {cov_source}")
                ica_rows, ica_notes = _ica_maps(task_recs, list(evoked.ch_names))
                for note in ica_notes:
                    print(f"  WARNING: {note}")
                n_ica = 0 if ica_rows is None else int(len(ica_rows))
                full_basis = _projector_basis(ica_rows, list(evoked.ch_names), list(evoked.ch_names))
                if full_basis is not None:
                    print(f"  ICA: {n_ica} removed component(s) projected out of the data and the dipole fields")
                    projector = np.eye(len(evoked.ch_names)) - full_basis @ full_basis.T
                    evoked_measured = evoked.copy()
                    evoked_measured.data = projector @ evoked_measured.data
                else:
                    projector, evoked_measured = None, evoked
                trans_path = Path(coreg["trans_fif"])
                trans = mne.read_trans(str(trans_path), verbose=False)
                mri_subject, subjects_dir = coreg["mri_subject"], Path(coreg["subjects_dir"])

                if fit["n_dipoles"] == 2:
                    groups = _hemisphere_picks(evoked.info)
                elif fit["sensors"] in ("left", "right"):
                    # one dipole on one half of the array (e.g. the hemisphere
                    # opposite the moving hand for the motor field)
                    groups = {fit["sensors"]: _hemisphere_picks(evoked.info)[fit["sensors"]]}
                else:
                    groups = {"all": evoked.ch_names}
                results, predicted = {}, {}
                for hemi, names in groups.items():
                    if len(names) < 20:
                        raise RuntimeError(f"only {len(names)} channels on the {hemi} side; cannot fit")
                    part = evoked.copy().pick(names)
                    # fit_dipole uses the channels common to the evoked and the covariance
                    evoked_part, dip, residual = _fit(part, cov, bem_path, trans_path, fit["window"], settings["n_jobs"],
                                                      _projector_basis(ica_rows, list(evoked.ch_names), list(names)))
                    if fit["fit_at"] == "field_peak":
                        # the instant where the field over the fitted sensors is
                        # strongest (the component's peak), not the best GOF
                        index = int(np.argmax(_field_rms(evoked_part)))
                    else:
                        index = int(np.argmax(dip.gof))
                    best = _report_dipole(dip, index, trans, mri_subject, subjects_dir)
                    best["gof_window_mean_percent"] = float(np.mean(dip.gof))
                    best["fit_at"] = fit["fit_at"]
                    best["field_rms_ft"] = float(_field_rms(evoked_part)[index])
                    results[hemi] = {"dip": dip, "best": best, "n_channels": len(names), "evoked_part": evoked_part,
                                     "index": index}
                    tag = f"sub-{subject}_fit-{fit['name']}_hemi-{hemi}"
                    dip_file = sub_dir / f"{tag}_desc-dipole.dip"
                    dip.save(str(dip_file), overwrite=True, verbose=False)
                    tsv = sub_dir / f"{tag}_desc-dipole_timecourse.tsv"
                    with tsv.open("w", encoding="utf-8") as handle:
                        handle.write("time_s\tgof_percent\tamplitude_nam\tx_head_mm\ty_head_mm\tz_head_mm\tox\toy\toz\n")
                        for k in range(len(dip.times)):
                            handle.write("\t".join([f"{dip.times[k]:.4f}", f"{dip.gof[k]:.2f}", f"{dip.amplitude[k] * 1e9:.2f}"]
                                                   + [f"{v * 1000:.2f}" for v in dip.pos[k]] + [f"{v:.4f}" for v in dip.ori[k]]) + "\n")
                    flagged = best["gof_percent"] < settings["min_gof"]
                    edge = ""
                    if fit["fit_at"] == "field_peak" and index in (0, len(dip.times) - 1):
                        # no peak inside the window: the field is still rising
                        # (or decaying) at its edge
                        edge = "field_peak_at_window_edge"
                        print(f"    WARNING: the field is strongest at the {'start' if index == 0 else 'end'} of the window "
                              f"({best['time_s'] * 1000:.0f} ms): there is no peak inside it; check the window")
                    print(f"    {hemi}: {'field peak' if fit['fit_at'] == 'field_peak' else 'best'} at {best['time_s'] * 1000:.0f} ms, GOF {best['gof_percent']:.1f} %, "
                          f"{best['amplitude_nam']:.1f} nAm, head {best['pos_head_mm']} mm, MNI {best['pos_mni_mm']}"
                          + ("  LOW GOF" if flagged else ""))
                    fit_rows.append({
                        **base_row, "hemi": hemi, "n_recordings": len(task_recs), "nave": naves,
                        "n_channels": len(names), "sensors": fit["sensors"] if fit["n_dipoles"] == 1 else "halves",
                        "fit_at": fit["fit_at"], "field_rms_ft": round(best["field_rms_ft"], 1),
                        "best_time_s": round(best["time_s"], 4),
                        "gof_percent": round(best["gof_percent"], 2),
                        "gof_window_mean_percent": round(best["gof_window_mean_percent"], 2),
                        "amplitude_nam": round(best["amplitude_nam"], 2),
                        "pos_head_mm": ";".join(f"{v:.1f}" for v in best["pos_head_mm"]),
                        "pos_mri_mm": ";".join(f"{v:.1f}" for v in best["pos_mri_mm"]),
                        "pos_mni_mm": ";".join("" if v is None else f"{v:.1f}" for v in best["pos_mni_mm"]),
                        "ori": ";".join(f"{v:.3f}" for v in best["ori"]),
                        "conf_vol_mm3": best["conf_vol_mm3"], "cov_source": cov_source,
                        "coreg_source": coreg["source"], "mri_subject": mri_subject, "status": "created",
                        "warning": ";".join(w for w in (f"gof_below_{settings['min_gof']:g}" if flagged else "", edge,
                                                         "ica_not_projected" if ica_notes else "",
                                                         "no_mni_coordinates" if best.get("mni_note") else "") if w),
                        "dip_file": str(dip_file), "timecourse_tsv": str(tsv),
                    })
                    if save_plots:
                        try:
                            _plot_location(dip, index, trans_path, mri_subject, subjects_dir,
                                           fig_dir / f"{tag}_desc-dipoleloc.png",
                                           f"sub-{subject} {fit['name']} ({hemi}) at {best['time_s'] * 1000:.0f} ms, "
                                           f"GOF {best['gof_percent']:.0f} %")
                        except Exception as exc:  # noqa: BLE001
                            print(f"    location figure skipped: {type(exc).__name__}: {exc}")
                figures, explained = {}, {}
                converged = ""
                if len(results) == 2:
                    # Two hemisphere fits that land on the same spot found one
                    # source seen by both halves of the array (typically an
                    # ocular or other midline artefact); their sum counts it twice.
                    first, second = (np.asarray(item["best"]["pos_head_mm"], float) for item in results.values())
                    distance = float(np.linalg.norm(first - second))
                    if distance < settings["min_separation_mm"]:
                        converged = f"dipoles_converged_{distance:.0f}mm"
                        print(f"    WARNING: the two dipoles are {distance:.0f} mm apart: both halves of the array fitted "
                              "the same source (ocular or midline artefact?); a one-dipole fit describes it better")
                        for row in fit_rows:
                            if row.get("fit") == fit["name"] and row.get("subject") == subject:
                                row["warning"] = ";".join(w for w in (row.get("warning"), converged) if w)
                best_hemi = max(results, key=lambda h: results[h]["best"]["gof_percent"])
                best_time = results[best_hemi]["best"]["time_s"]
                # How much of the measured field over ALL sensors each dipole
                # explains: per dipole at its own best instant, and for the sum
                # of the dipoles at the common instant (the best one of the
                # better-fitting dipole), each dipole taken at that instant.
                for hemi, res in results.items():
                    dip = res["dip"]
                    try:
                        own = _predicted_field(dip, res["index"], bem_path, trans_path, evoked)
                        if projector is not None:
                            own = projector @ own
                        own_time = float(dip.times[res["index"]])
                        explained[hemi] = _explained_variance(evoked_measured.copy().crop(own_time, own_time).data[:, 0], own)
                        common = int(np.argmin(np.abs(dip.times - best_time)))
                        predicted[hemi] = _predicted_field(dip, common, bem_path, trans_path, evoked)
                        if projector is not None:
                            predicted[hemi] = projector @ predicted[hemi]
                    except Exception as exc:  # noqa: BLE001
                        print(f"    predicted field of the {hemi} dipole skipped: {type(exc).__name__}: {exc}")
                if predicted:
                    measured = evoked_measured.copy().crop(best_time, best_time).data[:, 0]
                    explained["all_dipoles"] = _explained_variance(measured, np.sum(list(predicted.values()), axis=0))
                    print(f"    explained variance of the full field: "
                          + ", ".join(f"{k} {v:.1f} %" for k, v in explained.items())
                          + f" (all dipoles at {best_time * 1000:.0f} ms)")
                if save_plots:
                    try:
                        gof_png = fig_dir / f"sub-{subject}_fit-{fit['name']}_desc-dipolegof.png"
                        _plot_gof(results, fit["window"], gof_png, f"sub-{subject} {fit['name']}: dipole fit over the window",
                                  settings["min_gof"])
                        figures["gof"] = str(gof_png)
                    except Exception as exc:  # noqa: BLE001
                        print(f"  GOF figure skipped: {type(exc).__name__}: {exc}")
                    try:
                        seq_png = fig_dir / f"sub-{subject}_fit-{fit['name']}_desc-topomaps.png"
                        _plot_topomap_sequence(evoked, fit["window"], seq_png,
                                               f"sub-{subject} {fit['name']}: measured field across the fit window")
                        figures["topomaps"] = str(seq_png)
                    except Exception as exc:  # noqa: BLE001
                        print(f"  topomap sequence skipped: {type(exc).__name__}: {exc}")
                    if predicted:
                        try:
                            field_png = fig_dir / f"sub-{subject}_fit-{fit['name']}_desc-dipolefield.png"
                            _plot_field(evoked_measured, predicted, best_time, field_png,
                                        f"sub-{subject} {fit['name']}: measured field, fitted dipole field(s) and residual")
                            figures["field"] = str(field_png)
                        except Exception as exc:  # noqa: BLE001
                            print(f"  field figure skipped: {type(exc).__name__}: {exc}")
                    for hemi in results:
                        loc = fig_dir / f"sub-{subject}_fit-{fit['name']}_hemi-{hemi}_desc-dipoleloc.png"
                        if loc.is_file():
                            figures[f"location_{hemi}"] = str(loc)
                for row in fit_rows:
                    if row.get("fit") == fit["name"] and row.get("subject") == subject:
                        row["explained_all_sensors_percent"] = (round(explained[row["hemi"]], 2)
                                                                if row["hemi"] in explained else "")
                        row["explained_all_dipoles_percent"] = (round(explained["all_dipoles"], 2)
                                                                if "all_dipoles" in explained else "")
                record = {
                    "stage": STAGE_DIPOLE, "timestamp": now_iso(), "subject": subject, "fit": fit,
                    "condition_names": {code: catalog.name(code, task_recs[0]) for code in codes},
                    "recordings": [r["stem"] for r in task_recs], "nave": naves, "n_channels": len(evoked.ch_names),
                    "noise_cov": cov_source, "ica_components_projected": n_ica, "ica_notes": ica_notes, "coreg": {"source": coreg["source"], "trans_fif": str(trans_path),
                                                       "mri_subject": mri_subject, "subjects_dir": str(subjects_dir)},
                    "bem": str(bem_path), "min_gof": settings["min_gof"],
                    "dipoles": {hemi: {**item["best"], "n_channels": item["n_channels"]} for hemi, item in results.items()},
                    "explained_variance_percent": {"time_s": best_time, **explained},
                    "figures": figures, "mne_version": mne.__version__,
                }
                write_json(record_file, record)
                rows.extend(fit_rows)
            except Exception as exc:  # noqa: BLE001
                base_row.update(status="failed", message=f"{type(exc).__name__}: {exc}", hemi="")
                print(f"  {fit['name']}: FAILED {base_row['message']}")
                rows.append(base_row)

    summary = out_root / "dipole_fit_summary.csv"
    # keyed per fit, not per dipole: a rerun replaces every row of the fit (a
    # failed row without hemisphere, a fit that changed from 1 to 2 dipoles)
    merged = merge_summary_rows(summary, rows, ("subject", "fit"), SUMMARY_COLUMNS)
    # Fits removed from dipoles.fits leave no rows, records or figures behind.
    configured = {f["name"] for f in settings["fits"]}
    stale = [row for row in merged if str(row.get("fit") or "") not in configured]
    if stale:
        import pandas as pd
        kept = [row for row in merged if str(row.get("fit") or "") in configured]
        temporary = summary.with_name(summary.name + ".tmp")
        pd.DataFrame(kept, columns=SUMMARY_COLUMNS, dtype=str).fillna("").to_csv(temporary, index=False)
        replace_file(temporary, summary)
        merged = kept
        print(f"  removed {len(stale)} row(s) of fits no longer in dipoles.fits: "
              f"{sorted({str(r.get('fit')) for r in stale})}")
    for record in out_root.glob("sub-*/sub-*_fit-*_desc-dipole.json"):
        match = re.search(r"_fit-(.+)_desc-dipole\.json$", record.name)
        if match and match.group(1) not in configured:
            record.unlink(missing_ok=True)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
