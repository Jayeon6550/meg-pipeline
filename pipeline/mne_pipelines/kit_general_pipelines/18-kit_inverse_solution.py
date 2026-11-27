# 18-kit_inverse_solution.py
# Stage 18: from the stage-10 evoked responses to cortical source estimates.
#
# Per recording (the stage-17 forward belongs to that recording):
#   1. Noise covariance (``mne.compute_covariance``) from the baseline period
#      of every stage-10 epoch of the recording, all conditions pooled. The
#      window is each condition's baseline (``source.inverse.noise_cov.window``
#      pins one window instead). Several estimators are fitted and the one
#      with the best cross-validated log-likelihood is kept (``method``:
#      shrunk, diagonal_fixed, empirical).
#   2. Inverse operator (``mne.minimum_norm.make_inverse_operator``) from the
#      evoked's info, the forward and that covariance: ``loose`` (orientation
#      constraint: 0.2 = mostly normal to the cortex, 0 = strictly normal),
#      ``depth`` (0.8 = depth weighting that counters the bias towards
#      superficial sources; ``null`` = none), ``fixed`` (true = strictly normal
#      orientation, which MNE requires ``loose: 0`` for: the stage sets the
#      two consistently from either one).
#   3. Source estimate per condition (``apply_inverse`` with
#      ``lambda2 = 1 / snr**2``; ``method`` dSPM | sLORETA | eLORETA | MNE).
#      dSPM and sLORETA are noise-normalised (unitless), MNE is in Am. With
#      ``pick_ori: null`` and a loose orientation the estimate is the vector
#      norm at every source (non-negative, "magnitude"); it is signed only
#      with ``fixed: true`` or ``pick_ori: normal``.
#   4. Morph to fsaverage (``mne.compute_source_morph``, ``morph.spacing``
#      = fsaverage ico grade), so every subject is expressed on the same
#      vertices for the group stages.
#   5. ROI time courses (``mne.extract_label_time_course``, ``labels.mode``)
#      on the fsaverage parcellation ``labels.parc`` (aparc = Desikan-Killiany).
#      The mode must fit the estimate: ``mean`` (or ``max``) for magnitudes,
#      ``mean_flip`` / ``pca_flip`` only for signed estimates (a sign flip on
#      a non-negative map cancels one part of the label against the other).
#      The default follows the estimate; a mismatch is refused.
#   6. Whitened-evoked check (``evoked.plot_white``): with the right
#      covariance and rank the baseline of the whitened data is ~N(0, 1) and
#      its global field power ~1; a GFP far from 1 in the baseline means the
#      covariance (or the rank) is wrong and the noise normalisation with it.
#
# Outputs, under derivatives/18-kit_inverse_solution/sub-<label>/:
#   <recording>_desc-noise_cov.fif, <recording>_desc-<method>_inv.fif
#   <recording>_cond-<name>_desc-<method>_space-fsaverage-{lh,rh}.stc   (per condition)
#   <recording>_cond-<name>_desc-<method>_labels.tsv                     (ROI time courses)
#   <recording>_desc-<method>_inverse.json                               (provenance + peaks)
#   figures/<recording>_desc-noisecov.png, _desc-covspectrum.png, ..._cond-<name>_desc-stc.png,
#   ..._cond-<name>_desc-whitened.png, ..._desc-labels.png
#   inverse_summary.csv   (one row per recording and condition, merged across runs)

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import mne
from mne.minimum_norm import apply_inverse, make_inverse_operator, write_inverse_operator

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    FSAVERAGE,
    STAGE_FORWARD,
    STAGE_INVERSE,
    ConditionCatalog,
    coreg_for_subject,
    load_config,
    morph_subjects_dir,
    natural_key,
    now_iso,
    read_evokeds_by_code,
    read_json,
    recording_key,
    resolve_bids_root,
    save_figure,
    select_subjects,
    snapshot_config,
    stage6_recordings,
    stage6_subjects,
    stage_root,
    stc_brain_views,
    template_subjects_dir,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    RECORDING_KEY_COLUMNS,
    file_identity,
    same_identity,
    identities_match,
    load_summary_rows,
    merge_summary_rows,
    parse_bids_entities_from_name,
)

SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "run", "split", "proc", "condition", "code", "status", "action",
    "nave", "method", "snr", "loose", "depth", "fixed", "cov_method", "cov_rank", "whitened_baseline_gfp", "n_sources",
    "sfreq", "tmin", "tmax", "peak_time_s", "peak_hemi", "peak_value", "stc", "labels_tsv", "message", "mne_version",
]
METHODS = ("MNE", "dSPM", "sLORETA", "eLORETA")


def _settings(cfg) -> dict:
    inv = ((cfg.get("source") or {}).get("inverse") or {})
    method = str(inv.get("method", "dSPM"))
    if method not in METHODS:
        raise ValueError(f"source.inverse.method must be one of {METHODS}")
    cov = inv.get("noise_cov") or {}
    methods = cov.get("method", ["shrunk", "diagonal_fixed", "empirical"])
    methods = [str(m) for m in (methods if isinstance(methods, (list, tuple)) else [methods])]
    labels = inv.get("labels") or {}
    morph = inv.get("morph") or {}
    pick_ori = inv.get("pick_ori")
    pick_ori = None if pick_ori in (None, "", "null", "none") else str(pick_ori)
    # depth: absent -> MNE's usual 0.8; an explicit null -> no depth weighting
    depth = 0.8 if "depth" not in inv else (None if inv["depth"] in (None, "", "null", "none") else float(inv["depth"]))
    # fixed and loose describe one thing: MNE needs loose 0 with fixed=True and
    # fixed=True with loose 0, so either spelling sets both.
    loose = float(inv.get("loose", 0.2))
    fixed = truthy(inv.get("fixed", False))
    if fixed:
        loose = 0.0
    elif loose == 0.0:
        fixed = True
    signed = bool(fixed or pick_ori == "normal")
    label_mode = str(labels.get("mode") or ("mean_flip" if signed else "mean"))
    if not signed and label_mode in ("mean_flip", "pca_flip"):
        raise ValueError(
            f"source.inverse.labels.mode: {label_mode} flips the sign of half the vertices of a label, which only "
            "makes sense for a signed estimate (fixed: true or pick_ori: normal). With pick_ori: null the estimate is "
            "a non-negative magnitude: use mode: mean (or max).")
    return {
        "method": method, "snr": float(inv.get("snr", 3.0)), "loose": loose, "depth": depth,
        "fixed": fixed, "pick_ori": pick_ori, "signed": signed,
        "resample_hz": float(inv.get("resample_hz") or 0.0),
        "cov_window": None if cov.get("window") in (None, "", []) else [float(v) for v in cov["window"]],
        "cov_methods": methods, "cov_rank": cov.get("rank"),
        "morph_to": str(morph.get("subject_to", FSAVERAGE)), "morph_spacing": int(morph.get("spacing", 4)),
        "parc": str(labels.get("parc", "aparc")), "label_names": [str(n) for n in (labels.get("names") or [])],
        "label_mode": label_mode,
        "peak_window": [float(v) for v in (((cfg.get("source") or {}).get("group") or {}).get("peak_window") or [0.0, 1.0])],
        "save_plots": truthy(inv.get("save_plots", True), True),
        # conditions with fewer trials than this get no estimate (run markers
        # such as run_start/run_end have one trial and would only add noise
        # to the group and movie stages)
        "min_nave": int(inv.get("min_nave", 1) or 1),
    }


def _forwards_for_subject(bids_root, subject) -> dict[tuple, dict]:
    """Stage-17 rows by recording key (the forward and the anatomy it was built on)."""
    out = {}
    for row in load_summary_rows(stage_root(bids_root, STAGE_FORWARD, create=False) / "forward_summary.csv"):
        if str(row.get("subject", "")) != subject or row.get("status") not in ("created", "skipped_existing_output"):
            continue
        fwd = Path(row.get("fwd_fif") or "")
        if fwd.is_file():
            out[recording_key(parse_bids_entities_from_name(fwd))] = dict(row, fwd_path=fwd)
    return out


# 2: the data rank is estimated with a relative tolerance and used for the
#    covariance and the inverse (ICA leaves the data rank-deficient; stored in
#    single precision, the removed dimensions are not exactly zero and MNE's
#    default estimate saw full rank, so the whitener inflated them).
# 3: ROI time courses of magnitude estimates use mode "mean" (mean_flip
#    cancelled parts of every label); the peak value is the value at the peak
#    time; the transform the forward was built with is part of the inputs.
# 4: whitened_baseline_gfp follows mne.viz.plot_evoked_white (evoked scaled by
#    sqrt(nave), GFP = sum of squares / rank) over the window the covariance
#    was computed from; version 3 lacked both factors and used every t < 0.
INVERSE_VERSION = 5


def data_rank(inst) -> dict:
    """Rank of MEG data (Epochs/Raw) per channel type, relative tolerance 1e-6:
    dimensions removed by ICA (or SSS/SSP) count as missing although single
    precision storage leaves them at about 1e-7 of the largest singular value."""
    return {k: int(v) for k, v in mne.compute_rank(inst, rank=None, tol=1e-6, tol_kind="relative",
                                                    verbose=False).items()}


def _noise_covariance(rec, settings) -> tuple[mne.Covariance, dict]:
    """Baseline-window covariance pooled over the recording's conditions (stage-10 epochs)."""
    pieces, used = [], []
    for code, cond in sorted(rec["conditions"].items(), key=lambda kv: natural_key(kv[0])):
        epochs_fif = cond.get("epochs_fif")
        if not epochs_fif or not Path(epochs_fif).is_file():
            continue
        epochs = mne.read_epochs(str(epochs_fif), preload=True, verbose=False)
        window = settings["cov_window"]
        if window is None:
            baseline = cond.get("baseline")
            if isinstance(baseline, str):
                baseline = [float(v) for v in baseline.strip("()[] ").split(",")] if baseline else None
            if baseline:
                window = [float(baseline[0]), float(baseline[1])]
            elif epochs.tmin < 0:
                window = [float(epochs.tmin), 0.0]
            else:
                continue
        lo, hi = max(window[0], float(epochs.tmin)), min(window[1], float(epochs.tmax))
        if hi <= lo:
            continue
        pieces.append(epochs.crop(lo, hi, include_tmax=True))
        used.append({"code": code, "window": [lo, hi], "n_epochs": len(epochs), "epochs_fif": str(epochs_fif)})
    if not pieces:
        raise RuntimeError("no stage-10 epochs with a baseline window are available for the noise covariance")
    rank = settings["cov_rank"]
    if isinstance(rank, dict):
        rank = {k: int(v) for k, v in rank.items()}
    # Conditions may have baseline windows of different lengths (KidLang: 200 ms
    # for the comprehension tasks, 100 ms for production). compute_covariance
    # needs equal-length epochs, so every window is cut into chunks of their
    # greatest common length (1 sample in the worst case); the covariance is
    # the second moment of the baseline-corrected samples (X X^T / (N - 1)),
    # so chunking changes nothing and no sample is lost.
    import math
    chunk = math.gcd(*[p.get_data(copy=False).shape[2] for p in pieces])
    chunks = []
    for p in pieces:
        data = p.get_data(copy=False)
        n_chunks = data.shape[2] // chunk
        chunks.append(np.concatenate([data[:, :, i * chunk:(i + 1) * chunk] for i in range(n_chunks)], axis=0))
    pooled = mne.EpochsArray(np.concatenate(chunks, axis=0), pieces[0].info.copy(), tmin=0.0, verbose=False)
    pooled.set_annotations(None)
    if rank is None:
        rank = data_rank(pooled)
    estimators = mne.compute_covariance(pooled, method=settings["cov_methods"], rank=rank,
                                        return_estimators=True, verbose=False)
    best = estimators[0]
    n_samples = int(pooled.get_data(copy=False).shape[0] * chunk)
    return best, {"epochs": used, "method": best["method"], "loglik": float(best["loglik"]),
                  "candidates": [{"method": c["method"], "loglik": float(c["loglik"])} for c in estimators],
                  "n_samples": n_samples, "chunk_samples": int(chunk), "window_setting": settings["cov_window"],
                  "rank": rank if isinstance(rank, (dict, str)) or rank is None else int(rank)}


def _cov_figure(noise_cov, info, path, title):
    plt = use_agg()
    fig_cov, fig_svd = noise_cov.plot(info, show=False, verbose=False)
    fig_cov.suptitle(f"{title}: noise covariance ({noise_cov['method']})", fontsize=10)
    fig_svd.suptitle(f"{title}: covariance eigenvalue spectrum (rank {mne.compute_rank(noise_cov, info=info, verbose=False)})",
                     fontsize=10)
    path_cov = save_figure(fig_cov, path)
    path_svd = save_figure(fig_svd, path.with_name(path.stem.replace("noisecov", "covspectrum") + ".png"))
    plt.close("all")
    return path_cov, path_svd


def _labels_figure(courses: dict, label_names, path, title, unit):
    """One panel per label, one line per condition (``courses``: name -> (times, labels x times))."""
    plt = use_agg()
    n = len(label_names)
    n_cols = min(3, n)
    n_rows = int(np.ceil(n / n_cols))
    n_cols = 4 if n > 12 else n_cols
    n_rows = int(np.ceil(n / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(4.0 * n_cols, 2.2 * n_rows), squeeze=False, sharex=True)
    for ax, label in zip(axes.ravel(), label_names):
        for cond, (times, matrix) in courses.items():
            ax.plot(times, matrix[label_names.index(label)], lw=1.1, label=cond)
        ax.axvline(0, color="k", lw=0.5)
        ax.set_title(label, fontsize=8)
        ax.tick_params(labelsize=7)
    for ax in axes.ravel()[n:]:
        ax.axis("off")
    handles, labels = axes.ravel()[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=min(6, max(1, len(labels))), fontsize=7, frameon=False,
               bbox_to_anchor=(0.5, 0.965))
    fig.supxlabel("Time (s)", fontsize=8)
    fig.supylabel(unit, fontsize=8)
    fig.suptitle(title, fontsize=10, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    return save_figure(fig, path, dpi=80)


def main():
    parser = argparse.ArgumentParser(description="Stage 18: noise covariance, inverse operator and source estimates.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--overwrite", action="store_true", help="Recompute recordings whose inputs are unchanged.")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = _settings(cfg)
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_INVERSE)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    subjects = select_subjects(cfg, stage6_subjects(bids_root))
    print(f"Subjects to process ({len(subjects)}): {subjects}")
    print(f"Inverse: {settings['method']}, snr {settings['snr']}, loose {settings['loose']}, depth {settings['depth']}, "
          f"fixed {settings['fixed']}; covariance {settings['cov_methods']}; morph to {settings['morph_to']} "
          f"spacing {settings['morph_spacing']}; labels {settings['parc']}")
    lambda2 = 1.0 / settings["snr"] ** 2

    template_dir = template_subjects_dir(cfg, bids_root)
    fs_src_path = out_root / f"{settings['morph_to']}_ico{settings['morph_spacing']}_src.fif"
    if fs_src_path.is_file():
        fs_src = mne.read_source_spaces(str(fs_src_path), verbose=False)
    else:
        fs_src = mne.setup_source_space(settings["morph_to"], spacing=f"ico{settings['morph_spacing']}", add_dist=False,
                                        subjects_dir=str(template_dir), verbose=False)
        mne.write_source_spaces(str(fs_src_path), fs_src, overwrite=True, verbose=False)
    labels = mne.read_labels_from_annot(settings["morph_to"], settings["parc"], subjects_dir=str(template_dir),
                                        verbose=False)
    labels = [lab for lab in labels if "unknown" not in lab.name.lower()]
    if settings["label_names"]:
        wanted = set(settings["label_names"])
        missing = wanted - {lab.name for lab in labels}
        if missing:
            raise ValueError(f"source.inverse.labels.names not in {settings['parc']}: {sorted(missing)}")
        labels = [lab for lab in labels if lab.name in wanted]
    label_names = [lab.name for lab in labels]
    print(f"Template {settings['morph_to']} in {template_dir}; {len(labels)} labels for the ROI time courses")

    rows = []
    for subject in subjects:
        print(f"\nsub-{subject}")
        recordings = stage6_recordings(bids_root, cfg, subject)
        forwards = _forwards_for_subject(bids_root, subject)
        coreg, _ = coreg_for_subject(bids_root, cfg, subject)
        sub_dir = out_root / f"sub-{subject}"
        for rec in recordings:
            ent = rec["entities"]
            base = {"timestamp": now_iso(), "subject": subject, "session": ent.get("session") or "",
                    "task": ent.get("task") or "", "run": ent.get("run") or "", "split": ent.get("split") or "",
                    "proc": ent.get("processing") or ent.get("proc") or "", "method": settings["method"],
                    "snr": settings["snr"], "loose": settings["loose"], "depth": settings["depth"],
                    "fixed": settings["fixed"], "mne_version": mne.__version__, "status": "incomplete",
                    "action": "", "message": ""}
            fwd_row = forwards.get(rec["key"])
            fwd_path = fwd_row["fwd_path"] if fwd_row else None
            if coreg is None:
                rows.append({**base, "status": "missing_coregistration",
                             "message": "no usable head-to-MRI transform for this subject; run 15-kit_mri_coreg.py "
                                        "or 16-kit_auto_coreg.py (then 17-kit_forward_model.py)"})
                print(f"  {rec['stem']}: no coregistration")
                continue
            if fwd_path is None:
                rows.append({**base, "status": "missing_forward",
                             "message": "no stage-17 forward for this recording; run 17-kit_forward_model.py"})
                print(f"  {rec['stem']}: no forward")
                continue
            # The source space (and the morph) belong to the anatomy the forward
            # was built on, which differs from the current coregistration when
            # stage 17 was not rerun after it changed: another transform file,
            # or the same file re-saved (stage 15 always writes sub-X-trans.fif,
            # so the identity recorded in the forward's sidecar is compared).
            trans_identity = file_identity(coreg["trans_fif"])
            fwd_sidecar = read_json(fwd_path.with_suffix(".json")) or {}
            saved_trans = (fwd_sidecar.get("inputs") or {}).get("trans")
            stale = str(fwd_row.get("trans_fif") or "") not in ("", str(coreg["trans_fif"]))
            if not stale and saved_trans is not None and not same_identity(saved_trans, trans_identity):
                stale = True
            if stale:
                rows.append({**base, "status": "blocked_stale_forward",
                             "message": "the coregistration changed since the stage-17 forward was built; "
                                        "rerun 17-kit_forward_model.py"})
                print(f"  {rec['stem']}: forward built with another transform; rerun stage 17")
                continue
            anatomy = {"mri_subject": fwd_row.get("mri_subject") or coreg["mri_subject"],
                       "subjects_dir": Path(fwd_row.get("subjects_dir") or coreg["subjects_dir"])}
            record_path = sub_dir / f"{rec['stem']}_desc-{settings['method']}_inverse.json"
            inputs = {
                "evoked_fif": file_identity(rec["evoked_fif"]), "fwd_fif": file_identity(fwd_path),
                "trans": trans_identity,
                "epochs": {code: (file_identity(c["epochs_fif"]) if Path(c["epochs_fif"]).is_file() else None)
                           for code, c in rec["conditions"].items()},
                # min_nave enters only when set (records written before it existed stay valid)
                "settings": {k: v for k, v in settings.items()
                             if k not in ("save_plots", "peak_window") and not (k == "min_nave" and v <= 1)},
                "label_names": label_names,
                "version": INVERSE_VERSION,
            }
            saved = read_json(record_path) or {}
            # A renamed condition (events.conditions, the run's events.json)
            # changes the output names: recompute when a saved name differs.
            names_now = {str(code): catalog.name(code, rec) for code in rec["conditions"]}
            names_saved = {str(c.get("code")): c.get("condition") for c in saved.get("conditions", [])}
            names_match = all(names_now.get(code) == name for code, name in names_saved.items())
            outputs_present = all(
                Path(c.get("stc", "") + "-lh.stc").is_file() and Path(c.get("stc", "") + "-rh.stc").is_file()
                and Path(c.get("labels_tsv") or "").is_file()
                and (not save_plots or Path(c.get("figure") or "").is_file())
                for c in saved.get("conditions", []))
            if not args.overwrite and identities_match(saved.get("inputs"), inputs) and names_match and outputs_present:
                for cond in saved.get("conditions", []):
                    rows.append({**base, **{k: cond.get(k) for k in SUMMARY_COLUMNS if k in cond},
                                 "status": "skipped_existing_output", "action": "reused",
                                 "cov_method": (saved.get("noise_cov") or {}).get("method"),
                                 "cov_rank": saved.get("rank"), "message": "up to date"})
                print(f"  {rec['stem']}: up to date ({len(saved.get('conditions', []))} conditions)")
                continue
            try:
                evokeds = read_evokeds_by_code(rec["evoked_fif"])
                fwd = mne.read_forward_solution(str(fwd_path), verbose=False)
                noise_cov, cov_info = _noise_covariance(rec, settings)
                cov_path = sub_dir / f"{rec['stem']}_desc-noise_cov.fif"
                sub_dir.mkdir(parents=True, exist_ok=True)
                mne.write_cov(str(cov_path), noise_cov, overwrite=True, verbose=False)
                first = next(iter(evokeds.values()))
                inv = make_inverse_operator(first.info, fwd, noise_cov, loose=settings["loose"], depth=settings["depth"],
                                            fixed=settings["fixed"], rank=cov_info["rank"], verbose=False)
                inv_path = sub_dir / f"{rec['stem']}_desc-{settings['method']}_inv.fif"
                write_inverse_operator(str(inv_path), inv, overwrite=True, verbose=False)
                rank = int((cov_info["rank"] or {}).get("mag", 0)) if isinstance(cov_info["rank"], dict) else \
                    int(mne.compute_rank(noise_cov, info=first.info, verbose=False).get("mag", 0))
                morph_dir = morph_subjects_dir(anatomy["mri_subject"], anatomy["subjects_dir"], settings["morph_to"],
                                               template_dir, out_root / "subjects")
                morph = mne.compute_source_morph(inv["src"], subject_from=anatomy["mri_subject"], subject_to=settings["morph_to"],
                                                 subjects_dir=str(morph_dir), spacing=settings["morph_spacing"], verbose=False)
                print(f"  {rec['stem']}: covariance {cov_info['method']} (rank {rank}), inverse {settings['method']} "
                      f"on {inv['nsource']} sources; {len(evokeds)} conditions")
                figures = {}
                if save_plots:
                    try:
                        cov_fig, svd_fig = _cov_figure(noise_cov, first.info, sub_dir / "figures" / f"{rec['stem']}_desc-noisecov.png",
                                                       rec["stem"])
                        figures["noise_cov"], figures["cov_spectrum"] = str(cov_fig), str(svd_fig)
                    except Exception as exc:
                        figures["noise_cov_error"] = f"{type(exc).__name__}: {exc}"
                conditions = []
                courses = {}
                for code, evoked in sorted(evokeds.items(), key=lambda kv: natural_key(kv[0])):
                    name = catalog.name(code, rec)
                    if int(evoked.nave) < settings["min_nave"]:
                        print(f"    {name}: nave {int(evoked.nave)} < source.inverse.min_nave {settings['min_nave']}; skipped")
                        continue
                    evoked = evoked.copy()
                    if settings["resample_hz"] and abs(evoked.info["sfreq"] - settings["resample_hz"]) > 1e-6:
                        evoked.resample(settings["resample_hz"], verbose=False)
                    stc = apply_inverse(evoked, inv, lambda2=lambda2, method=settings["method"],
                                        pick_ori=settings["pick_ori"], verbose=False)
                    stc_fs = morph.apply(stc)
                    stc_base = sub_dir / f"{rec['stem']}_cond-{name}_desc-{settings['method']}_space-{settings['morph_to']}"
                    stc_fs.save(str(stc_base), ftype="stc", overwrite=True, verbose=False)
                    pw = settings["peak_window"]
                    tmin_p, tmax_p = max(pw[0], stc_fs.tmin), min(pw[1], stc_fs.times[-1])
                    if tmax_p <= tmin_p:
                        tmin_p, tmax_p = stc_fs.tmin, stc_fs.times[-1]
                    vertex, time_index = stc_fs.get_peak(tmin=tmin_p, tmax=tmax_p, vert_as_index=True, time_as_index=True,
                                                         mode="abs")
                    peak_time = float(stc_fs.times[time_index])
                    peak_hemi = "lh" if vertex < len(stc_fs.vertices[0]) else "rh"
                    peak_value = float(stc_fs.data[vertex, time_index])   # the (signed) value at the reported time
                    course = mne.extract_label_time_course(stc_fs, labels, fs_src, mode=settings["label_mode"],
                                                           allow_empty=True, verbose=False)
                    courses[name] = (stc_fs.times, course)
                    tsv = sub_dir / f"{rec['stem']}_cond-{name}_desc-{settings['method']}_labels.tsv"
                    header = "time\t" + "\t".join(label_names)
                    np.savetxt(str(tsv), np.column_stack([stc_fs.times, course.T]), delimiter="\t", header=header,
                               comments="", fmt="%.6g")
                    cond_record = {
                        "condition": name, "code": code, "nave": int(evoked.nave), "stc": str(stc_base),
                        "labels_tsv": str(tsv), "n_sources": int(stc_fs.data.shape[0]), "sfreq": float(stc_fs.sfreq),
                        "tmin": round(float(stc_fs.tmin), 4), "tmax": round(float(stc_fs.times[-1]), 4),
                        "peak_time_s": round(float(peak_time), 4), "peak_hemi": peak_hemi, "peak_value": round(peak_value, 4),
                        "peak_vertex_index": int(vertex),
                    }
                    if save_plots:
                        try:
                            fig = stc_brain_views(
                                stc_fs, settings["morph_to"], template_dir, initial_time=float(peak_time),
                                spacing=f"ico{settings['morph_spacing']}",
                                title=f"{rec['stem']} {name}: {settings['method']} at {peak_time * 1000:.0f} ms "
                                      f"(nave {evoked.nave}, peak {peak_value:.2f} {peak_hemi})")
                            cond_record["figure"] = str(save_figure(fig, sub_dir / "figures" / f"{rec['stem']}_cond-{name}_desc-stc.png", dpi=80))
                        except Exception as exc:
                            cond_record["figure_error"] = f"{type(exc).__name__}: {exc}"
                            print(f"    STC figure for {name} skipped ({cond_record['figure_error']})")
                        try:
                            # Whitened evoked: the data divided by the noise covariance. With a
                            # right covariance and rank the baseline is ~N(0,1) and the GFP ~1.
                            white = evoked.copy().pick(mne.pick_types(evoked.info, meg=True, ref_meg=False, exclude="bads"))
                            fig_w = white.plot_white(noise_cov, rank=cov_info["rank"], show=False, verbose=False)
                            fig_w.suptitle(f"{rec['stem']} {name}: whitened evoked (baseline GFP should be ~1)", fontsize=9)
                            cond_record["whitened_figure"] = str(save_figure(
                                fig_w, sub_dir / "figures" / f"{rec['stem']}_cond-{name}_desc-whitened.png", dpi=80))
                            # the window the covariance came from for this code (else every t < 0)
                            _win = next((u.get("window") for u in cov_info.get("epochs", []) if str(u.get("code")) == str(code)), None)
                            if _win and len(_win) == 2 and float(_win[1]) > float(_win[0]):
                                baseline = (white.times >= float(_win[0]) - 1e-9) & (white.times <= float(_win[1]) + 1e-9)
                            else:
                                baseline = white.times < 0
                            if baseline.any():
                                # As mne.viz.plot_evoked_white: whiten_evoked scales by sqrt(nave)
                                # (the covariance is single-trial noise, the evoked an average of
                                # nave trials) and the GFP is sum(x^2) / rank, ~1 for white noise.
                                from mne.cov import whiten_evoked
                                whitened = whiten_evoked(white, noise_cov, rank=cov_info["rank"], verbose=False)
                                rank_used = cov_info["rank"]
                                if isinstance(rank_used, dict):
                                    rank_used = sum(int(v) for v in rank_used.values())
                                if not isinstance(rank_used, (int, np.integer)) or rank_used <= 0:
                                    rank_used = len(whitened.ch_names)
                                gfp = np.sum(whitened.data ** 2, axis=0) / rank_used
                                cond_record["whitened_baseline_gfp"] = round(float(np.mean(gfp[baseline])), 3)
                        except Exception as exc:
                            cond_record["whitened_figure_error"] = f"{type(exc).__name__}: {exc}"
                            print(f"    whitened figure for {name} skipped ({cond_record['whitened_figure_error']})")
                    conditions.append(cond_record)
                    print(f"    {name}: nave {evoked.nave}, peak {peak_value:.2f} at {peak_time * 1000:.0f} ms ({peak_hemi})")
                if save_plots and courses:
                    try:
                        unit = settings["method"] if settings["method"] != "MNE" else "Am"
                        figures["labels"] = str(_labels_figure(courses, label_names,
                                                               sub_dir / "figures" / f"{rec['stem']}_desc-labels.png",
                                                               f"{rec['stem']}: ROI time courses ({settings['parc']}, {settings['label_mode']})",
                                                               unit))
                    except Exception as exc:
                        figures["labels_error"] = f"{type(exc).__name__}: {exc}"
                record = {
                    "stage": STAGE_INVERSE, "timestamp": now_iso(), "subject": subject,
                    "entities": {k: v for k, v in ent.items() if v not in (None, "")}, "inputs": inputs,
                    "coreg": {"source": coreg["source"], "mri_subject": coreg["mri_subject"], "reviewed": coreg["reviewed"]},
                    "noise_cov": {**cov_info, "file": str(cov_path)}, "rank": rank, "lambda2": lambda2,
                    "inverse_operator": str(inv_path), "n_sources": int(inv["nsource"]),
                    "morph": {"subject_to": settings["morph_to"], "spacing": settings["morph_spacing"]},
                    "labels": {"parc": settings["parc"], "mode": settings["label_mode"], "names": label_names},
                    "conditions": conditions, "figures": figures, "mne_version": mne.__version__,
                }
                # Estimates of this recording written under names no longer in
                # use (a renamed condition) would otherwise linger next to the
                # current ones.
                current = {str(c.get("stc")) for c in conditions}
                for old in saved.get("conditions") or []:
                    old_base = str(old.get("stc") or "")
                    if old_base and old_base not in current:
                        for hemi in ("lh", "rh"):
                            Path(old_base + f"-{hemi}.stc").unlink(missing_ok=True)
                        for key in ("labels_tsv", "figure"):
                            if old.get(key):
                                Path(str(old[key])).unlink(missing_ok=True)
                write_json(record_path, record)
                for cond in conditions:
                    rows.append({**base, **{k: cond.get(k) for k in SUMMARY_COLUMNS if k in cond}, "status": "created",
                                 "action": "computed", "cov_method": cov_info["method"], "cov_rank": rank})
                if not conditions:
                    # one row so the merge replaces the rows of estimates removed above
                    rows.append({**base, "status": "no_conditions", "action": "computed",
                                 "message": f"no condition with at least source.inverse.min_nave={settings['min_nave']} trials"})
            except Exception as exc:
                rows.append({**base, "status": "failed", "message": f"{type(exc).__name__}: {exc}"})
                print(f"  {rec['stem']}: FAILED {type(exc).__name__}: {exc}")

    summary = out_root / "inverse_summary.csv"
    merged = merge_summary_rows(summary, rows, RECORDING_KEY_COLUMNS, SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
