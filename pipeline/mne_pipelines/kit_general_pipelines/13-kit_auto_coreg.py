# 13-kit_auto_coreg.py
# Stage 13: automatic MEG-MRI coregistration, on the subject's own FreeSurfer
# reconstruction or on the fsaverage template.
#
# ``coregistration.automatic.mri`` picks the anatomy:
#   template                  fsaverage, scaled to the head shape (default; below)
#   individual                the stage-10 reconstruction sub-<label> (no scaling);
#                             subjects without one are reported, not fitted
#   individual_then_template  the reconstruction when there is one, else the template
# On the individual anatomy the MRI fiducials are bem/sub-<label>-fiducials.fif
# when stage 12 saved them, else estimated from fsaverage's through the
# talairach transform (MNE ``fiducials="auto"``), and the scalp is the stage-11
# bem/sub-<label>-head-dense.fif. ``require_qc_verdict`` (true by default)
# uses a reconstruction only once stage 11 accepted it (pass or
# pass_with_note); ``qc_pending_allowed: [<labels>]`` lifts that for the
# listed subjects only, and ``require_qc_verdict: false`` for every subject;
# a pending verdict used this way is recorded in the provenance and the
# summary (``qc_status``). A verdict of fail is never used.
#
# Stage 12 is the reviewed coregistration (a human fits the head shape in the
# MNE GUI, on the subject's own reconstruction or on fsaverage). This stage
# gives every selected subject a transform without a GUI session, for the
# cases stage 12 cannot cover yet: participants without an MRI, reconstructions
# whose stage 11 verdict is still pending, or a first pass of the source
# stages before the coregistration session. Its transforms are marked
# ``automatic`` everywhere downstream; a complete stage-12 transform always
# wins over them (``source.coregistration: manual_then_auto``).
#
# What MNE does here (``mne.coreg.Coregistration``):
#   1. the three digitised fiducials are matched to the template fiducials
#      (``fit_fiducials``: a rigid fit of LPA, nasion and RPA);
#   2. iterative closest point on the digitised head-shape points
#      (``fit_icp``): each iteration moves every point to its nearest scalp
#      vertex and refits; with ``scale_mode`` the template is also scaled
#      (``uniform``: one factor, ``3-axis``: one factor per axis, as the lab
#      did in the GUI for children);
#   3. points farther than ``omit_distance_mm`` from the scalp after that fit
#      (hair, cap edges, digitiser slips) are dropped and the ICP repeated;
#   4. when the template was scaled, ``mne.scale_mri`` writes a scaled copy of
#      fsaverage named ``sub-<label>`` (surfaces, BEM surfaces, fiducials,
#      source spaces, T1) next to fsaverage, so stage 14 builds the forward
#      model on anatomy of the right size and the morph back to fsaverage
#      is exact (same vertices).
#
# Outputs, under derivatives/13-kit_auto_coreg/:
#   sub-<label>/sub-<label>_trans.fif        head -> MRI transform (MNE format)
#   sub-<label>/sub-<label>_trans.json       provenance: inputs, settings, scale, fit, QA
#   sub-<label>/figures/*_desc-autocoregqa.png   head shape on the (scaled) scalp, coloured by distance
#   subjects/fsaverage, subjects/sub-<label> the template and its scaled copies
#   auto_coreg_summary.csv                   one row per subject, merged across runs
#
# A transform is reused (no refit) while the coregistration instance FIF, the
# template and the settings match the saved provenance; --redo refits anyway.

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import numpy as np

import mne

from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import COREG_STAGE
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    FSAVERAGE,
    STAGE_AUTO_COREG,
    coreg_qa,
    ensure_fsaverage,
    load_config,
    natural_key,
    now_iso,
    read_json,
    resolve_bids_root,
    save_figure,
    select_subjects,
    snapshot_config,
    stage8_coreg,
    stage_root,
    strip_sub,
    subjects_dir_from_config,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    current_summary_output_paths,
    file_identity,
    merge_summary_rows,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
)

SUMMARY_COLUMNS = [
    "timestamp", "subject", "status", "action", "mri_source", "mri_subject", "subjects_dir", "qc_status", "inst_fif",
    "trans_fif", "scale_mode", "scale_x", "scale_y", "scale_z", "n_headshape_points", "n_points_omitted",
    "dist_mean_mm", "dist_median_mm", "dist_p95_mm", "dist_max_mm", "n_points_over_5mm",
    "nasion_err_mm", "lpa_err_mm", "rpa_err_mm", "qa_figure", "message", "mne_version",
]
SCALE_MODES = {"none": None, "uniform": "uniform", "3-axis": "3-axis", "3axis": "3-axis"}


def _settings(cfg) -> dict:
    auto = ((cfg.get("coregistration") or {}).get("automatic") or {})
    mode = str(auto.get("scale_mode", "3-axis")).strip().lower()
    if mode not in SCALE_MODES:
        raise ValueError("coregistration.automatic.scale_mode must be none, uniform or 3-axis")
    apply_to = str(auto.get("apply_to", "missing")).strip().lower()
    if apply_to not in {"missing", "all"}:
        raise ValueError("coregistration.automatic.apply_to must be missing or all")
    mri = str(auto.get("mri", "template")).strip().lower()
    if mri not in {"template", "individual", "individual_then_template"}:
        raise ValueError("coregistration.automatic.mri must be template, individual or individual_then_template")
    return {
        "enabled": truthy(auto.get("enabled", True), True),
        "mri": mri,
        "require_qc_verdict": truthy(auto.get("require_qc_verdict", True), True),
        "qc_pending_allowed": sorted({str(v).strip().removeprefix("sub-") for v in (auto.get("qc_pending_allowed") or [])}),
        "apply_to": apply_to,
        "scale_mode": SCALE_MODES[mode],
        "icp_iterations": int(auto.get("icp_iterations", 20)),
        "omit_distance_mm": float(auto.get("omit_distance_mm", 10.0) or 0.0),
        "subjects_dir": auto.get("subjects_dir"),
        "save_plots": truthy(auto.get("save_plots", True), True),
    }


def _coreg_instance(bids_root, cfg, subject) -> tuple[Path | None, str]:
    """The stage-2 FIF whose digitisation is fitted (same rule as stage 12)."""
    selection = BidsSelection.from_config(cfg)
    step2_root = resolve_kit2fiff_derivative_root(bids_root, cfg)
    current = current_summary_output_paths(step2_root, "kit2fiff_summary.csv", "fif_out")
    subject_root = step2_root / f"sub-{subject}"
    if not subject_root.exists():
        return None, f"no stage-2 output for sub-{subject} under {step2_root}"
    fifs = sorted(
        path for path in subject_root.rglob("*.fif")
        if not path.stem.rsplit("-", 1)[-1].isdigit() and selection.matches(path)
        and (current is None or path.resolve() in current)
    )
    if not fifs:
        return None, f"no selected stage-2 FIF for sub-{subject}"
    sessions = {parse_bids_entities_from_name(path).get("session") for path in fifs}
    if len(sessions) > 1:
        return None, "several MEG sessions are selected; set bids_selection.sessions to pick the instance"
    if len(fifs) > 1:
        print(f"  {len(fifs)} FIFs match; the first ({fifs[0].name}) provides the digitisation.")
    return fifs[0], ""


def _individual_anatomy(bids_root, freesurfer_dir: Path, subject: str, settings) -> tuple[bool, str, str]:
    """(usable, qc_status, reason) for the stage-10 reconstruction of a subject."""
    from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import (
        QC_ACCEPTED, head_surface_paths, read_mri_qc,
    )
    name = f"sub-{subject}"
    subject_dir = freesurfer_dir / name
    if not (subject_dir / "surf" / "lh.white").is_file() or not (subject_dir / "mri" / "T1.mgz").is_file():
        return False, "", f"no FreeSurfer reconstruction {name} in {freesurfer_dir}"
    if not head_surface_paths(freesurfer_dir, name)["dense"].is_file():
        return False, "", f"{name} has no scalp surface bem/{name}-head-dense.fif (run 11-freesurfer_qc.py)"
    qc = read_mri_qc(bids_root, freesurfer_dir, name)
    qc_status = qc["status"] if qc["status"] != "reviewed" else f"reviewed:{qc['verdict']}"
    # A verdict that rejects the reconstruction (fail_needs_edit, use_fsaverage)
    # is final, also when the files changed since (stale) and await a new review.
    if qc["verdict"] and qc["verdict"] not in QC_ACCEPTED and qc["status"] in ("reviewed", "stale"):
        return False, qc_status, f"stage 11 verdict {qc['verdict']}: the reconstruction is not used"
    if qc["status"] != "reviewed" and settings["require_qc_verdict"] and subject not in settings["qc_pending_allowed"]:
        return False, qc_status, (f"stage 11 verdict is {qc['status']}; give it (11-freesurfer_qc.py) or list the "
                                  "subject in coregistration.automatic.qc_pending_allowed")
    return True, qc_status, ""


def _qa_figure(info, trans, mri_subject, subjects_dir, distances, path, *, scale, title):
    """Scalp vertices (grey) and head-shape points coloured by scalp distance, three views."""
    from mne.bem import get_fitting_dig
    from mne.surface import get_head_surf
    from mne.transforms import apply_trans
    plt = use_agg()
    head = get_head_surf(mri_subject, ("head-dense", "head", "bem"), subjects_dir=str(subjects_dir),
                         on_defects="warn", verbose=False)
    scalp = head["rr"] * 1000.0
    points = apply_trans(trans, get_fitting_dig(info, "auto", exclude_frontal=False)) * 1000.0
    rng = np.random.default_rng(0)
    keep = rng.choice(len(scalp), size=min(len(scalp), 15000), replace=False)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    views = (("left (y-z)", 1, 2), ("front (x-z)", 0, 2), ("top (x-y)", 0, 1))
    for ax, (name, i, j) in zip(axes, views):
        ax.scatter(scalp[keep, i], scalp[keep, j], s=1, c="#c9c9c9", lw=0)
        sc = ax.scatter(points[:, i], points[:, j], s=4, c=distances, cmap="viridis", vmin=0, vmax=10, lw=0)
        ax.set_aspect("equal")
        ax.set_title(name, fontsize=9)
        ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(sc, ax=axes, label="distance to scalp (mm)", shrink=0.8)
    sub = f"scale {scale[0]:.3f} / {scale[1]:.3f} / {scale[2]:.3f}" if scale is not None else "no scaling"
    fig.suptitle(f"{title}: head shape on {mri_subject} ({sub}); median {np.median(distances):.1f} mm, "
                 f"95th pct {np.percentile(distances, 95):.1f} mm", fontsize=10)
    return save_figure(fig, path)


def main():
    parser = argparse.ArgumentParser(description="Stage 13: automatic coregistration to fsaverage (MNE Coregistration API).")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--redo", action="store_true", help="Refit subjects whose transform is up to date.")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = _settings(cfg)
    if not settings["enabled"]:
        print("coregistration.automatic.enabled is false; nothing to do.")
        return
    bids_root = resolve_bids_root(cfg, config_path)
    out_root = stage_root(bids_root, STAGE_AUTO_COREG)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots

    subjects_dir = Path(settings["subjects_dir"]).expanduser() if settings["subjects_dir"] else out_root / "subjects"
    if not subjects_dir.is_absolute():
        subjects_dir = (bids_root / subjects_dir).resolve()
    print(f"Template SUBJECTS_DIR: {subjects_dir}")
    # The scaled template of a subject is written as sub-<label> and replaced
    # on every fit: never let that happen inside the FreeSurfer SUBJECTS_DIR,
    # where sub-<label> is the subject's own reconstruction.
    freesurfer_dir = subjects_dir_from_config(cfg, bids_root)
    try:
        same_dir = subjects_dir.resolve() == Path(freesurfer_dir).resolve()
    except OSError:
        same_dir = False
    if same_dir and settings["scale_mode"]:
        raise SystemExit(
            f"coregistration.automatic.subjects_dir ({subjects_dir}) is the FreeSurfer SUBJECTS_DIR; the scaled "
            "templates sub-<label> would overwrite the reconstructions. Point it at another folder "
            "(default: derivatives/13-kit_auto_coreg/subjects) or set scale_mode: none."
        )
    template_dir = ensure_fsaverage(subjects_dir)
    template_t1 = template_dir / "mri" / "T1.mgz"

    step2_root = resolve_kit2fiff_derivative_root(bids_root, cfg)
    discovered = [p.name[4:] for p in step2_root.glob("sub-*") if p.is_dir()] if step2_root.exists() else []
    subjects = select_subjects(cfg, discovered)
    print(f"Subjects to process ({len(subjects)}): {subjects}")
    print(f"Scale mode: {settings['scale_mode'] or 'none'}; ICP iterations: {settings['icp_iterations']}; "
          f"omit points beyond {settings['omit_distance_mm']} mm; apply to: {settings['apply_to']}")

    rows = []
    for subject in subjects:
        print(f"\nsub-{subject}")
        row = {"timestamp": now_iso(), "subject": subject, "status": "incomplete", "action": "",
               "mri_source": "fsaverage", "mri_subject": "", "subjects_dir": str(subjects_dir),
               "scale_mode": settings["scale_mode"] or "none", "message": "", "mne_version": mne.__version__}
        rows.append(row)

        if settings["apply_to"] == "missing":
            reviewed = stage8_coreg(bids_root, cfg, subject)
            if reviewed:
                row.update(status="skipped", action="manual_coreg_complete",
                           message=f"reviewed stage-12 transform exists ({reviewed['trans_fif'].name}); not refitted")
                print("  " + row["message"])
                continue

        inst, problem = _coreg_instance(bids_root, cfg, subject)
        if inst is None:
            row.update(status="incomplete", message=problem)
            print("  " + problem)
            continue
        row["inst_fif"] = str(inst)
        sub_dir = out_root / f"sub-{subject}"
        trans_path = sub_dir / f"sub-{subject}_trans.fif"
        sidecar_path = trans_path.with_suffix(".json")
        figure_path = sub_dir / "figures" / f"sub-{subject}_desc-autocoregqa.png"
        individual = False
        if settings["mri"] in ("individual", "individual_then_template"):
            individual, qc_status, reason = _individual_anatomy(bids_root, Path(freesurfer_dir), subject, settings)
            row["qc_status"] = qc_status
            if not individual:
                if settings["mri"] == "individual":
                    row.update(status="incomplete", message=reason)
                    print("  " + reason)
                    continue
                print(f"  {reason}; using the template")
        if individual:
            fit_dir, mri_subject, scale_mode, mri_source = Path(freesurfer_dir), f"sub-{subject}", None, "individual"
            anatomy_t1 = fit_dir / mri_subject / "mri" / "T1.mgz"
        else:
            fit_dir, scale_mode = subjects_dir, settings["scale_mode"]
            mri_subject = f"sub-{subject}" if scale_mode else FSAVERAGE
            mri_source = "fsaverage_scaled" if scale_mode else "fsaverage"
            anatomy_t1 = template_t1
        row.update(trans_fif=str(trans_path), mri_subject=mri_subject, mri_source=mri_source,
                   subjects_dir=str(fit_dir), scale_mode=scale_mode or "none")

        inputs = {
            "inst_fif": file_identity(inst), "template_t1": file_identity(anatomy_t1),
            "settings": {k: settings[k] for k in ("scale_mode", "icp_iterations", "omit_distance_mm")},
        }
        if individual:
            # the fit also depends on the scalp (stage 11) and on the MRI
            # fiducials (stage 12 GUI), when they exist
            bem_dir = fit_dir / mri_subject / "bem"
            inputs["mri_source"] = mri_source
            inputs["scalp"] = file_identity(bem_dir / f"{mri_subject}-head-dense.fif")
            fid = bem_dir / f"{mri_subject}-fiducials.fif"
            inputs["fiducials"] = file_identity(fid) if fid.is_file() else None
        saved = read_json(sidecar_path) or {}
        scaled_ready = (fit_dir / mri_subject / "surf" / "lh.white").is_file()
        if (not args.redo and saved.get("inputs") == inputs and trans_path.is_file() and scaled_ready
                and (not save_plots or Path(saved.get("qa", {}).get("qa_figure", "")).is_file())):
            row.update(status="complete", action="reused", message="transform up to date (inputs and settings unchanged)")
            qa = saved.get("qa") or {}
            scale = saved.get("scale") or [1.0, 1.0, 1.0]
            row.update({k: qa.get(k) for k in SUMMARY_COLUMNS if k in qa})
            row.update(scale_x=scale[0], scale_y=scale[1], scale_z=scale[2],
                       n_points_omitted=(saved.get("fit") or {}).get("n_points_omitted", ""))
            print("  " + row["message"])
            continue

        try:
            info = mne.io.read_info(str(inst), verbose=False)
            n_dig = len(info["dig"] or [])
            if n_dig < 10:
                raise RuntimeError(f"the instance FIF carries only {n_dig} digitised points")
            coreg = mne.coreg.Coregistration(info, mri_subject if individual else FSAVERAGE,
                                             subjects_dir=str(fit_dir), fiducials="auto")
            if scale_mode:
                coreg.set_scale_mode(scale_mode)
            coreg.fit_fiducials(verbose=False)
            coreg.fit_icp(n_iterations=settings["icp_iterations"], verbose=False)
            n_before = int(len(coreg._extra_points_filter)) if getattr(coreg, "_extra_points_filter", None) is not None else None
            n_omitted = 0
            if settings["omit_distance_mm"] > 0:
                distances = coreg.compute_dig_mri_distances() * 1000.0
                n_omitted = int(np.sum(distances > settings["omit_distance_mm"]))
                if n_omitted:
                    coreg.omit_head_shape_points(distance=settings["omit_distance_mm"] / 1000.0)
                    coreg.fit_icp(n_iterations=settings["icp_iterations"], verbose=False)
            scale = [float(v) for v in np.atleast_1d(coreg.scale)] if scale_mode else [1.0, 1.0, 1.0]
            if len(scale) == 1:
                scale = scale * 3
            fit_distances = coreg.compute_dig_mri_distances() * 1000.0
            fit = {"n_points_used": int(len(fit_distances)), "n_points_omitted": n_omitted,
                   "fit_median_mm": float(np.median(fit_distances)), "fit_p95_mm": float(np.percentile(fit_distances, 95)),
                   "n_dig_total": n_dig}
            print(f"  fit: scale {scale[0]:.3f}/{scale[1]:.3f}/{scale[2]:.3f}; {fit['n_points_used']} points "
                  f"({n_omitted} omitted); median {fit['fit_median_mm']:.1f} mm, 95th pct {fit['fit_p95_mm']:.1f} mm")

            if scale_mode:
                target = subjects_dir / mri_subject
                if target.exists():
                    # Only a folder mne.scale_mri wrote (it leaves "MRI scaling
                    # parameters.cfg", a reconstruction never has it) is replaced.
                    made_by_scale_mri = (target / "MRI scaling parameters.cfg").is_file()
                    looks_like_recon = any((target / "scripts" / n).exists() for n in ("recon-all.done", "recon-all.log"))
                    if looks_like_recon or not made_by_scale_mri:
                        raise RuntimeError(f"{target} is not a scaled template written by this stage (no 'MRI scaling "
                                           "parameters.cfg'); refusing to replace it. Check "
                                           "coregistration.automatic.subjects_dir or remove the folder by hand.")
                    shutil.rmtree(target)
                print(f"  writing the scaled template {mri_subject} (mne.scale_mri)...")
                mne.scale_mri(FSAVERAGE, mri_subject, scale=np.asarray(scale), overwrite=True,
                              subjects_dir=str(subjects_dir), skip_fiducials=False, labels=False, annot=False,
                              on_defects="ignore", verbose=False)
            trans = coreg.trans  # head -> MRI (of the scaled template when scaling)
            sub_dir.mkdir(parents=True, exist_ok=True)
            mne.write_trans(str(trans_path), trans, overwrite=True, verbose=False)

            qa, distances = coreg_qa(info, trans, mri_subject, fit_dir)
            if save_plots:
                try:
                    qa["qa_figure"] = str(_qa_figure(info, trans, mri_subject, fit_dir, distances, figure_path,
                                                     scale=scale if scale_mode else None,
                                                     title=f"sub-{subject}"))
                except Exception as exc:
                    qa["qa_figure_error"] = f"{type(exc).__name__}: {exc}"
                    print(f"  QA figure skipped ({qa['qa_figure_error']})")
            write_json(sidecar_path, {
                "stage": STAGE_AUTO_COREG, "timestamp": now_iso(), "subject": subject, "inputs": inputs,
                "mri_subject": mri_subject, "subjects_dir": str(fit_dir), "mri_source": mri_source,
                "template": None if individual else FSAVERAGE, "qc_status": row.get("qc_status", ""),
                "scale": scale, "fit": fit, "qa": qa, "trans": file_identity(trans_path),
                "reviewed": False, "mne_version": mne.__version__,
            })
            anatomy = ("the subject's own reconstruction" + (f" (stage 11: {row['qc_status']})" if row.get("qc_status") else "")
                       if individual else "the template")
            row.update(status="complete", action="fitted", scale_x=scale[0], scale_y=scale[1], scale_z=scale[2],
                       n_points_omitted=n_omitted,
                       message=f"automatic fit on {anatomy} (not reviewed); stage 12 replaces it when run")
            row.update({k: qa.get(k) for k in SUMMARY_COLUMNS if k in qa})
            print(f"  QA: all {qa['n_headshape_points']} points: median {qa['dist_median_mm']:.1f} mm, "
                  f"95th pct {qa['dist_p95_mm']:.1f} mm, max {qa['dist_max_mm']:.1f} mm; saved {trans_path.name}")
        except Exception as exc:
            row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
            print(f"  FAILED: {row['message']}")

    summary = out_root / "auto_coreg_summary.csv"
    merged = merge_summary_rows(summary, rows, ("subject",), SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
