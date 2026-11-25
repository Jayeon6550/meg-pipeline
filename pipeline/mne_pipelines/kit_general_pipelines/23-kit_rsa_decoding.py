# 23-kit_rsa_decoding.py
# Stage 23: multivariate analyses of the conditions: representational
# dissimilarity matrices (RDMs), representational similarity analysis (RSA)
# and time-resolved decoding.
#
# RSA (mne-rsa, Marijn van Vliet; sections ``rsa``)
#   For every subject the condition patterns form an array
#   conditions x locations x times (locations: fsaverage vertices of the
#   stage-21 subject estimates, or the KIT channels of the evoked responses;
#   ``rsa.space``). A sliding window of ``temporal_radius_s`` moves along
#   time; in each window the pairwise distance between the condition
#   patterns (``rsa.metric``, a scipy ``pdist`` metric; ``correlation`` =
#   1 - Pearson r) gives the neural RDM at that time. Each factor of
#   ``events.conditions`` (task, condition, ...) defines a model RDM (0 when
#   two conditions share the level, 1 otherwise). RSA is the rank correlation
#   (``rsa.rsa_metric``: ``spearman``, or ``partial-spearman`` = each model's
#   Spearman correlation with the other models partialled out, the right
#   choice when the factors are crossed and their model RDMs overlap) between
#   the neural RDM and each model RDM at every time point: when it rises
#   above zero, the pattern of brain activity distinguishes the conditions
#   the way that factor does.
#   Group: mean and SEM over subjects, drawn over every subject's own curve;
#   the time points where the RSA value departs from zero across subjects
#   are found with MNE's one-dimensional cluster permutation test
#   (``permutation_cluster_1samp_test``), one test per model.
#
# Decoding (MNE's decoding module; section ``decoding``)
#   For each contrast a classifier (scikit-learn logistic regression after
#   standard scaling) is trained at every time point on the single trials of
#   the two condition sets (the stage-10 epochs; ``SlidingEstimator``) and
#   scored by stratified cross-validation (``cross_val_multiscore``, ROC AUC:
#   0.5 = chance). ``generalization: true`` adds the temporal generalisation
#   matrix (``GeneralizingEstimator``: trained at one time, tested at every
#   other time). Group: mean AUC and SEM drawn over every subject's own curve,
#   with the above-chance spans from the cluster test. Sensor-level decoding
#   across recordings (conditions that
#   were recorded in different splits) is flagged ``cross_recording``: the
#   head position differs between recordings and can be decoded by itself.
#
# Outputs, under derivatives/23-kit_rsa_decoding/:
#   sub-<label>/sub-<label>_desc-rdm.npz, _desc-rsa.tsv, figures/     per subject
#   sub-<label>/sub-<label>_contrast-<name>_desc-decoding.tsv (+ _generalization.npz)
#   group/rsa_group.tsv, group/rdm_group.npz, group/decoding_<contrast>.tsv, group/figures/
#   rsa_decoding_summary.csv       one row per analysis, model/contrast and subject (+ group rows)

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import mne
from mne.stats import permutation_cluster_1samp_test

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    STAGE_RSA,
    ConditionCatalog,
    cluster_rng_kwargs,
    cluster_spans,
    combine_evokeds_nave,
    contrasts_from_config,
    group_settings,
    load_config,
    natural_key,
    now_iso,
    plot_time_courses,
    read_evokeds_by_code,
    resolve_bids_root,
    save_figure,
    select_subjects,
    select_available_subjects,
    snapshot_config,
    stage10_subject_conditions,
    stage6_recordings,
    stage6_subjects,
    stage_root,
    subject_condition_stc,
    t_threshold,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import merge_summary_rows

SUMMARY_COLUMNS = [
    "timestamp", "analysis", "name", "subject", "space", "status", "n_conditions", "conditions", "n_trials",
    "cross_recording", "n_subjects", "sfreq", "tmin", "tmax", "peak_time_s", "peak_value", "mean_value",
    "n_significant_spans", "significant_spans", "file", "figure", "message", "mne_version",
]


def _rsa_settings(cfg) -> dict:
    rsa = cfg.get("rsa") or {}
    space = str(rsa.get("space", "source")).lower()
    if space not in ("source", "sensor"):
        raise ValueError("rsa.space must be source or sensor")
    cl = rsa.get("cluster") or {}
    return {
        "enabled": truthy(rsa.get("enabled", True), True), "space": space, "conditions": list(rsa.get("conditions") or []),
        "window": None if rsa.get("window") in (None, "", []) else [float(v) for v in rsa["window"]],
        "resample_hz": float(rsa.get("resample_hz") or 0.0), "metric": str(rsa.get("metric", "correlation")),
        "temporal_radius_s": float(rsa.get("temporal_radius_s", 0.05)), "models": [str(m) for m in (rsa.get("models") or [])],
        "rsa_metric": str(rsa.get("rsa_metric", "spearman")),
        "rdm_windows": [[float(a), float(b)] for a, b in (rsa.get("rdm_windows") or [[0.1, 0.3]])],
        "p_threshold": float(cl.get("p_threshold", 0.05)), "n_permutations": int(cl.get("n_permutations", 1024)),
        "seed": int(rsa.get("seed", 97)), "save_plots": truthy(rsa.get("save_plots", True), True),
    }


def _decoding_settings(cfg) -> dict:
    dec = cfg.get("decoding") or {}
    cl = dec.get("cluster") or {}
    return {
        "enabled": truthy(dec.get("enabled", True), True), "contrasts": list(dec.get("contrasts") or []),
        "window": None if dec.get("window") in (None, "", []) else [float(v) for v in dec["window"]],
        "resample_hz": float(dec.get("resample_hz") or 0.0), "scoring": str(dec.get("scoring", "roc_auc")),
        "cv": int(dec.get("cv", 5)), "classifier": str(dec.get("classifier", "logistic")).lower(),
        "generalization": truthy(dec.get("generalization", False)), "n_jobs": int(dec.get("n_jobs", 1) or 1),
        "p_threshold": float(cl.get("p_threshold", 0.05)), "n_permutations": int(cl.get("n_permutations", 1024)),
        "seed": int(dec.get("seed", 97)), "save_plots": truthy(dec.get("save_plots", True), True),
        "max_trials_per_class": int(dec.get("max_trials_per_class", 0) or 0),
    }


def _significant_mask(clusters, cluster_pv, n_times, alpha=0.05):
    """Time points inside a cluster with p < alpha (MNE returns slices for 1-D data, masks otherwise)."""
    mask = np.zeros(n_times, dtype=bool)
    for cluster, p in zip(clusters, cluster_pv):
        if p >= alpha:
            continue
        if isinstance(cluster, np.ndarray) and cluster.dtype == bool:
            mask[: len(cluster)] |= cluster[:n_times]
        else:
            mask[cluster] = True
    return mask


# ---------------------------------------------------------------------------
# RSA
# ---------------------------------------------------------------------------
def _subject_patterns_source(per_subject_entry, names, settings):
    """conditions x vertices x times (resampled, cropped to the window / common window)."""
    stcs = [subject_condition_stc(per_subject_entry[name]) for name in names]
    if settings["resample_hz"]:
        stcs = [s.copy().resample(settings["resample_hz"], verbose=False) if abs(s.sfreq - settings["resample_hz"]) > 1e-6 else s
                for s in stcs]
    tmin = max(s.tmin for s in stcs)
    tmax = min(s.times[-1] for s in stcs)
    if settings["window"]:
        tmin, tmax = max(tmin, settings["window"][0]), min(tmax, settings["window"][1])
    stcs = [s.copy().crop(tmin, tmax, include_tmax=True) for s in stcs]
    n = min(s.data.shape[1] for s in stcs)
    return np.stack([s.data[:, :n] for s in stcs]), stcs[0].times[:n], float(stcs[0].sfreq)


def _subject_patterns_sensor(evokeds_by_name, names, settings):
    evs = [evokeds_by_name[name].copy() for name in names]
    ch_names = [evs[0].ch_names[p] for p in mne.pick_types(evs[0].info, meg=True, ref_meg=False, exclude=[])]
    out = []
    for ev in evs:
        ev.pick("meg", exclude=[]).reorder_channels(ch_names)
        if settings["resample_hz"] and abs(ev.info["sfreq"] - settings["resample_hz"]) > 1e-6:
            ev.resample(settings["resample_hz"], verbose=False)
        out.append(ev)
    tmin = max(e.times[0] for e in out)
    tmax = min(e.times[-1] for e in out)
    if settings["window"]:
        tmin, tmax = max(tmin, settings["window"][0]), min(tmax, settings["window"][1])
    out = [e.crop(tmin, tmax, include_tmax=True) for e in out]
    n = min(e.data.shape[1] for e in out)
    return np.stack([e.data[:, :n] for e in out]), out[0].times[:n], float(out[0].info["sfreq"])


def _model_rdms(catalog: ConditionCatalog, names, factors):
    """{factor: condensed 0/1 RDM} for the factors with at least two levels among ``names``."""
    from scipy.spatial.distance import squareform
    models = {}
    for factor in factors:
        levels = [catalog.factors(name).get(factor) for name in names]
        if any(level is None for level in levels) or len(set(levels)) < 2:
            continue
        levels = np.array(levels)
        models[factor] = squareform((levels[:, None] != levels[None, :]).astype(float), checks=False)
    return models


def _rdm_figure(rdm_windows_data: dict, names, path, title):
    plt = use_agg()
    n = len(rdm_windows_data)
    fig, axes = plt.subplots(1, n, figsize=(4.2 * n, 4), squeeze=False)
    for ax, (label, matrix) in zip(axes[0], rdm_windows_data.items()):
        im = ax.imshow(matrix, cmap="viridis", vmin=0, vmax=max(float(np.nanmax(matrix)), 1e-12))
        ax.set_xticks(range(len(names))); ax.set_yticks(range(len(names)))
        ax.set_xticklabels(names, rotation=90, fontsize=6); ax.set_yticklabels(names, fontsize=6)
        ax.set_title(label, fontsize=8)
        fig.colorbar(im, ax=ax, shrink=0.75)
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return save_figure(fig, path)


def _mds_figure(rdm, names, catalog, path, title):
    """2-D multidimensional scaling of the group RDM (sklearn MDS, precomputed dissimilarities)."""
    from sklearn.manifold import MDS
    plt = use_agg()
    rdm = np.asarray(rdm, float)
    rdm = 0.5 * (rdm + rdm.T)
    np.fill_diagonal(rdm, 0.0)
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            coords = MDS(n_components=2, dissimilarity="precomputed", random_state=0, n_init=4,
                         normalized_stress="auto").fit_transform(rdm)
    except TypeError:  # the keyword changed in a newer scikit-learn: classical (Torgerson) MDS instead
        n = rdm.shape[0]
        J = np.eye(n) - np.ones((n, n)) / n
        B = -0.5 * J @ (rdm ** 2) @ J
        vals, vecs = np.linalg.eigh(B)
        order = np.argsort(vals)[::-1][:2]
        coords = vecs[:, order] * np.sqrt(np.maximum(vals[order], 0.0))
    factors = catalog.factor_names()
    fig, ax = plt.subplots(figsize=(5, 4.5))
    markers = "osD^v<>ph"
    colour_factor = factors[0] if factors else None
    marker_factor = factors[1] if len(factors) > 1 else None
    colour_levels = sorted({catalog.factors(n).get(colour_factor, "") for n in names}) if colour_factor else [""]
    marker_levels = sorted({catalog.factors(n).get(marker_factor, "") for n in names}) if marker_factor else [""]
    cmap = plt.get_cmap("tab10")
    for (x, y), name in zip(coords, names):
        f = catalog.factors(name)
        ci = colour_levels.index(f.get(colour_factor, "")) if colour_factor else 0
        mi = marker_levels.index(f.get(marker_factor, "")) if marker_factor else 0
        ax.scatter(x, y, color=cmap(ci % 10), marker=markers[mi % len(markers)], s=60)
        ax.annotate(name, (x, y), fontsize=6, xytext=(3, 3), textcoords="offset points")
    legend = []
    if colour_factor:
        legend.append(f"colour = {colour_factor}")
    if marker_factor:
        legend.append(f"marker = {marker_factor}")
    ax.set_title(title + ("\n" + ", ".join(legend) if legend else ""), fontsize=9)
    ax.set_xlabel("MDS dimension 1"); ax.set_ylabel("MDS dimension 2")
    fig.tight_layout()
    return save_figure(fig, path)


def _run_rsa(cfg, bids_root, out_root, catalog, settings, save_plots, rows):
    import mne_rsa
    from scipy.spatial.distance import squareform

    gsettings = group_settings(cfg)
    if settings["space"] == "source":
        per_subject = stage10_subject_conditions(bids_root, cfg)
        subjects = select_available_subjects(cfg, list(per_subject), "stage-18 estimates")
        available_per_subject = {sub: set(per_subject[sub]) for sub in subjects}
    else:
        subjects = select_subjects(cfg, stage6_subjects(bids_root))
        sensor_data = {}
        for sub in subjects:
            collected = {}
            for rec in stage6_recordings(bids_root, cfg, sub):
                for code, evoked in read_evokeds_by_code(rec["evoked_fif"]).items():
                    collected.setdefault(catalog.name(code, rec), []).append(evoked)
            sensor_data[sub] = {name: combine_evokeds_nave(evs) for name, evs in collected.items()}
        available_per_subject = {sub: set(sensor_data[sub]) for sub in subjects}
    all_names = sorted(set().union(*available_per_subject.values()) if available_per_subject else set(), key=natural_key)
    names = catalog.expand(settings["conditions"]) if settings["conditions"] else all_names
    names = [n for n in names if n in all_names]
    factors = settings["models"] or catalog.factor_names()
    # Only conditions that carry every model factor enter the RDMs (a condition
    # without a level for a factor cannot be placed in that model RDM).
    dropped = [n for n in names if not all(f in catalog.factors(n) for f in factors)]
    names = [n for n in names if n not in dropped]
    if dropped:
        print(f"  conditions without all the model factors {factors} are left out of the RSA: {dropped}")
    models = _model_rdms(catalog, names, factors)
    print(f"\nRSA ({settings['space']}): {len(subjects)} subjects, {len(names)} conditions, models {list(models)}")
    if len(names) < 3 or not models:
        rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": "all", "subject": "group", "space": settings["space"],
                     "status": "undefined", "message": "RSA needs at least 3 conditions and one factor with 2+ levels",
                     "mne_version": mne.__version__})
        print("  " + rows[-1]["message"])
        return
    model_names = list(models)
    model_list = [models[m] for m in model_names]
    if settings["rsa_metric"].startswith("partial") and len(model_list) < 2:
        fallback = "pearson" if settings["rsa_metric"] == "partial" else "spearman"
        print(f"  rsa_metric {settings['rsa_metric']} needs at least two model RDMs; using {fallback}")
        settings = dict(settings, rsa_metric=fallback)
    rsa_per_subject = {}
    rdm_group = []
    rdm_window_group = {f"{a:.2f}-{b:.2f} s": [] for a, b in settings["rdm_windows"]}
    times_ref = None
    for sub in subjects:
        if not set(names) <= available_per_subject[sub]:
            print(f"  sub-{sub}: lacks {sorted(set(names) - available_per_subject[sub])}; skipped")
            rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": "all", "subject": sub, "space": settings["space"],
                         "status": "missing_conditions", "message": f"lacks {sorted(set(names) - available_per_subject[sub])}",
                         "mne_version": mne.__version__})
            continue
        sub_dir = out_root / f"sub-{sub}"
        try:
            if settings["space"] == "source":
                X, times, sfreq = _subject_patterns_source(per_subject[sub], names, settings)
            else:
                X, times, sfreq = _subject_patterns_sensor(sensor_data[sub], names, settings)
            radius = max(int(round(settings["temporal_radius_s"] * sfreq)), 1)
            patches = mne_rsa.searchlight(X.shape, spatial_radius=None, temporal_radius=radius)
            rdms = np.array(list(mne_rsa.rdm_array(X, patches, dist_metric=settings["metric"])))  # times' x pairs
            patches = mne_rsa.searchlight(X.shape, spatial_radius=None, temporal_radius=radius)
            vals = np.atleast_2d(mne_rsa.rsa_array(X, model_list, patches, data_rdm_metric=settings["metric"],
                                                   rsa_metric=settings["rsa_metric"], verbose=False))
            if vals.shape[0] != len(model_list):
                vals = vals.T
            t_valid = times[radius:len(times) - radius] if rdms.shape[0] == len(times) - 2 * radius else times[:rdms.shape[0]]
            if times_ref is None:
                times_ref = t_valid
            n = min(len(t_valid), len(times_ref))
            rsa_per_subject[sub] = vals[:, :n]
            rdm_group.append(rdms[:n])
            sub_dir.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(sub_dir / f"sub-{sub}_desc-rdm.npz", rdms=rdms.astype(np.float32), times=t_valid,
                                conditions=np.array(names), metric=settings["metric"])
            tsv = sub_dir / f"sub-{sub}_desc-rsa.tsv"
            np.savetxt(str(tsv), np.column_stack([t_valid, vals.T]), delimiter="\t", header="time\t" + "\t".join(model_names),
                       comments="", fmt="%.6g")
            windows = {}
            for (a, b), label in zip(settings["rdm_windows"], rdm_window_group):
                sel = (t_valid >= a) & (t_valid <= b)
                if sel.any():
                    matrix = squareform(rdms[sel].mean(0))
                    windows[label] = matrix
                    rdm_window_group[label].append(matrix)
            figure = ""
            if save_plots:
                try:
                    figure = str(_rdm_figure(windows, names, sub_dir / "figures" / f"sub-{sub}_desc-rdm.png",
                                             f"sub-{sub}: neural RDM ({settings['metric']}, {settings['space']})"))
                    fig = plot_time_courses(t_valid, {m: vals[i] for i, m in enumerate(model_names)},
                                            title=f"sub-{sub}: RSA ({settings['rsa_metric']}) per model RDM",
                                            ylabel=f"{settings['rsa_metric']} correlation", hline=0.0)
                    save_figure(fig, sub_dir / "figures" / f"sub-{sub}_desc-rsa.png")
                except Exception as exc:
                    print(f"  sub-{sub}: figure skipped ({type(exc).__name__}: {exc})")
            for i, model in enumerate(model_names):
                peak = int(np.argmax(vals[i]))
                rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": model, "subject": sub, "space": settings["space"],
                             "status": "created", "n_conditions": len(names), "conditions": ";".join(names), "sfreq": sfreq,
                             "tmin": round(float(t_valid[0]), 4), "tmax": round(float(t_valid[-1]), 4), "peak_time_s": round(float(t_valid[peak]), 4),
                             "peak_value": round(float(vals[i, peak]), 4), "mean_value": round(float(vals[i].mean()), 4),
                             "file": str(tsv), "figure": figure, "message": "", "mne_version": mne.__version__})
            print(f"  sub-{sub}: " + "; ".join(f"{m} peak {vals[i].max():.2f} at {t_valid[int(np.argmax(vals[i]))] * 1000:.0f} ms"
                                              for i, m in enumerate(model_names)))
        except Exception as exc:
            # one failed row per model: the merge key is (analysis, name, subject), so the
            # earlier "created" rows of every model of this subject are replaced
            for model in list(model_names) + ["all"]:
                rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": model, "subject": sub, "space": settings["space"],
                             "status": "failed", "message": f"{type(exc).__name__}: {exc}", "mne_version": mne.__version__})
            print(f"  sub-{sub}: FAILED {type(exc).__name__}: {exc}")

    # ---- group
    group_dir = out_root / "group"
    group_dir.mkdir(parents=True, exist_ok=True)
    subs = list(rsa_per_subject)
    if len(subs) < 2:
        rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": "all", "subject": "group", "space": settings["space"],
                     "status": "too_few_subjects", "n_subjects": len(subs), "message": "fewer than 2 subjects with RSA results",
                     "mne_version": mne.__version__})
        return
    n = min(v.shape[1] for v in rsa_per_subject.values())
    times = times_ref[:n]
    stack = np.stack([rsa_per_subject[s][:, :n] for s in subs])  # subjects x models x times
    mean = stack.mean(0)
    sem = stack.std(0, ddof=1) / np.sqrt(len(subs))
    np.savetxt(str(group_dir / "rsa_group.tsv"), np.column_stack([times, mean.T, sem.T]), delimiter="\t",
               header="time\t" + "\t".join(model_names) + "\t" + "\t".join(f"{m}_sem" for m in model_names), comments="", fmt="%.6g")
    rdm_mean = np.mean([r[:n] for r in rdm_group], axis=0)
    np.savez_compressed(group_dir / "rdm_group.npz", rdms=rdm_mean.astype(np.float32), times=times, conditions=np.array(names),
                        **{f"window_{i}": np.mean(v, axis=0) for i, v in enumerate(rdm_window_group.values()) if v})
    spans_per_model = {}
    threshold = t_threshold(settings["p_threshold"], len(subs), tail=1)
    for i, model in enumerate(model_names):
        X = stack[:, i, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            T_obs, clusters, cluster_pv, _ = permutation_cluster_1samp_test(
                X, threshold=threshold, n_permutations=settings["n_permutations"], tail=1, **cluster_rng_kwargs(settings["seed"]),
                out_type="mask", verbose=False)
        spans = cluster_spans(_significant_mask(clusters, cluster_pv, n), times)
        spans_per_model[model] = spans
        peak = int(np.argmax(mean[i]))
        rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": model, "subject": "group", "space": settings["space"],
                     "status": "created", "n_conditions": len(names), "conditions": ";".join(names), "n_subjects": len(subs),
                     "sfreq": "", "tmin": round(float(times[0]), 4), "tmax": round(float(times[-1]), 4), "peak_time_s": round(float(times[peak]), 4),
                     "peak_value": round(float(mean[i, peak]), 4), "mean_value": round(float(mean[i].mean()), 4),
                     "n_significant_spans": len(spans), "significant_spans": ";".join(f"{a:.3f}-{b:.3f}" for a, b in spans),
                     "file": str(group_dir / "rsa_group.tsv"), "message": "", "mne_version": mne.__version__})
        print(f"  group {model}: peak {mean[i, peak]:.3f} at {times[peak] * 1000:.0f} ms; significant spans {spans}")
    if save_plots:
        try:
            _group_subjects_figure(
                times, stack, subs, group_dir / "figures" / "rsa_group.png",
                title=f"Group RSA ({len(subs)} subjects, {settings['space']}, {settings['rsa_metric']})\nthin lines = subjects, "
                      f"black = mean ± SEM, gold = cluster p < 0.05 (one-sided, {settings['n_permutations']} permutations)",
                ylabel=f"{settings['rsa_metric']} correlation", hline=0.0,
                spans=[spans_per_model[m] for m in model_names], panel_names=[f"model RDM: {m}" for m in model_names])
            windows = {label: np.mean(v, axis=0) for label, v in rdm_window_group.items() if v}
            if windows:
                _rdm_figure(windows, names, group_dir / "figures" / "rdm_group.png",
                            f"Group mean neural RDM ({settings['metric']}, {settings['space']}, {len(subs)} subjects)")
                label, matrix = next(iter(windows.items()))
                _mds_figure(matrix, names, catalog, group_dir / "figures" / "rdm_group_mds.png",
                            f"MDS of the group RDM ({label})")
            model_fig = {m: squareform(models[m]) for m in model_names}
            _rdm_figure(model_fig, names, group_dir / "figures" / "rdm_models.png", "Model RDMs (0 = same level, 1 = different)")
        except Exception as exc:
            print(f"  group figures skipped ({type(exc).__name__}: {exc})")


# ---------------------------------------------------------------------------
# Decoding
# ---------------------------------------------------------------------------
def _subject_trials(bids_root, cfg, subject, catalog, names_a, names_b, settings):
    """Single trials (trials x channels x times), labels, and whether the classes come from different recordings."""
    recordings = stage6_recordings(bids_root, cfg, subject)
    pieces, labels, rec_of = [], [], {}
    ch_names = None
    for rec in recordings:
        for code, cond in rec["conditions"].items():
            name = catalog.name(code, rec)
            if name not in names_a and name not in names_b:
                continue
            path = Path(cond.get("epochs_fif") or "")
            if not path.is_file():
                continue
            epochs = mne.read_epochs(str(path), preload=True, verbose=False)
            if epochs.info["bads"]:
                epochs.interpolate_bads(reset_bads=True, verbose=False)
            epochs.pick("meg", exclude=[])
            if ch_names is None:
                ch_names = epochs.ch_names
            epochs.reorder_channels(ch_names)
            if settings["resample_hz"] and abs(epochs.info["sfreq"] - settings["resample_hz"]) > 1e-6:
                epochs.resample(settings["resample_hz"], verbose=False)
            pieces.append((epochs, 0 if name in names_a else 1))
            rec_of.setdefault(0 if name in names_a else 1, set()).add(rec["stem"])
    if not pieces:
        return None
    tmin = max(e.times[0] for e, _ in pieces)
    tmax = min(e.times[-1] for e, _ in pieces)
    if settings["window"]:
        tmin, tmax = max(tmin, settings["window"][0]), min(tmax, settings["window"][1])
    data, y = [], []
    rng = np.random.default_rng(settings["seed"])
    for epochs, label in pieces:
        epochs.crop(tmin, tmax, include_tmax=True)
        arr = epochs.get_data(copy=False)
        data.append(arr); y.extend([label] * len(arr))
    n = min(d.shape[2] for d in data)
    X = np.concatenate([d[:, :, :n] for d in data])
    y = np.array(y)
    times = pieces[0][0].times[:n]
    cap = settings["max_trials_per_class"]
    if cap:
        # the cap is per class over every recording pooled (not per epochs file)
        keep = np.concatenate([
            (idx if len(idx) <= cap else rng.choice(idx, cap, replace=False))
            for idx in (np.flatnonzero(y == label) for label in np.unique(y))])
        keep.sort()
        X, y = X[keep], y[keep]
    cross = bool(rec_of.get(0, set()) and rec_of.get(1, set()) and rec_of[0].isdisjoint(rec_of[1]))
    return X, y, times, float(pieces[0][0].info["sfreq"]), cross


def _run_decoding(cfg, bids_root, out_root, catalog, settings, save_plots, rows):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import LinearSVC
    from mne.decoding import GeneralizingEstimator, SlidingEstimator, cross_val_multiscore

    gsettings = group_settings(cfg)
    subjects = select_subjects(cfg, stage6_subjects(bids_root))
    available = set()
    for sub in subjects:
        for rec in stage6_recordings(bids_root, cfg, sub):
            available |= {catalog.name(code, rec) for code in rec["conditions"]}
    contrasts = contrasts_from_config(cfg, catalog, available, settings["contrasts"] or None)
    print(f"\nDecoding: {len(subjects)} subjects, contrasts {[c['name'] for c in contrasts]}, scoring {settings['scoring']}")
    # chance level of the score: 0.5 for AUC and balanced accuracy whatever the
    # class sizes; plain accuracy's chance is the majority-class proportion, so
    # it is computed per subject below and the group test uses the mean
    chance = 0.5 if settings["scoring"] in ("roc_auc", "balanced_accuracy") else 0.0
    if settings["scoring"] == "accuracy":
        print("  note: scoring 'accuracy' has a class-size dependent chance level (majority proportion); "
              "roc_auc or balanced_accuracy are safer with unequal classes")
    group_dir = out_root / "group"
    group_dir.mkdir(parents=True, exist_ok=True)
    for contrast in contrasts:
        if not contrast["a"] or not contrast["b"]:
            rows.append({"timestamp": now_iso(), "analysis": "decoding", "name": contrast["name"], "subject": "group",
                         "space": "sensor", "status": "undefined", "message": "a or b selects no condition", "mne_version": mne.__version__})
            continue
        scores_per_subject, gen_per_subject, times_ref = {}, {}, None
        chance_per_subject = {}
        for sub in subjects:
            sub_dir = out_root / f"sub-{sub}"
            try:
                loaded = _subject_trials(bids_root, cfg, sub, catalog, contrast["a"], contrast["b"], settings)
                if loaded is None or len(set(loaded[1])) < 2:
                    rows.append({"timestamp": now_iso(), "analysis": "decoding", "name": contrast["name"], "subject": sub,
                                 "space": "sensor", "status": "missing_conditions", "message": "no trials for one of the classes",
                                 "mne_version": mne.__version__})
                    continue
                X, y, times, sfreq, cross = loaded
                n_per_class = np.bincount(y)
                if settings["scoring"] == "accuracy":
                    chance = float(n_per_class.max() / n_per_class.sum())
                chance_per_subject[sub] = chance
                cv = StratifiedKFold(min(settings["cv"], int(n_per_class.min())), shuffle=True, random_state=settings["seed"])
                if settings["classifier"] == "svm":
                    clf = make_pipeline(StandardScaler(), LinearSVC(C=1.0))
                else:
                    clf = make_pipeline(StandardScaler(), LogisticRegression(solver="liblinear", C=1.0))
                sliding = SlidingEstimator(clf, scoring=settings["scoring"], n_jobs=settings["n_jobs"], verbose=False)
                scores = cross_val_multiscore(sliding, X, y, cv=cv, n_jobs=settings["n_jobs"], verbose=False).mean(0)
                if times_ref is None:
                    times_ref = times
                scores_per_subject[sub] = scores
                sub_dir.mkdir(parents=True, exist_ok=True)
                tsv = sub_dir / f"sub-{sub}_contrast-{contrast['name']}_desc-decoding.tsv"
                np.savetxt(str(tsv), np.column_stack([times, scores]), delimiter="\t", header=f"time\t{settings['scoring']}",
                           comments="", fmt="%.6g")
                gen_file = ""
                if settings["generalization"]:
                    gen = GeneralizingEstimator(clf, scoring=settings["scoring"], n_jobs=settings["n_jobs"], verbose=False)
                    gen_scores = cross_val_multiscore(gen, X, y, cv=cv, n_jobs=settings["n_jobs"], verbose=False).mean(0)
                    gen_per_subject[sub] = gen_scores
                    gen_file = sub_dir / f"sub-{sub}_contrast-{contrast['name']}_desc-generalization.npz"
                    np.savez_compressed(gen_file, scores=gen_scores.astype(np.float32), times=times)
                figure = ""
                if save_plots:
                    try:
                        fig = plot_time_courses(times, {settings["scoring"]: scores}, hline=chance,
                                                title=f"sub-{sub}: decoding {contrast['name']} ({len(y)} trials: "
                                                      f"{n_per_class[0]} vs {n_per_class[1]}{', cross-recording' if cross else ''})",
                                                ylabel=settings["scoring"])
                        figure = str(save_figure(fig, sub_dir / "figures" / f"sub-{sub}_contrast-{contrast['name']}_desc-decoding.png"))
                        if settings["generalization"]:
                            _generalization_figure(gen_per_subject[sub], times, chance,
                                                   sub_dir / "figures" / f"sub-{sub}_contrast-{contrast['name']}_desc-generalization.png",
                                                   f"sub-{sub}: temporal generalisation {contrast['name']}")
                    except Exception as exc:
                        print(f"  sub-{sub}: figure skipped ({type(exc).__name__}: {exc})")
                peak = int(np.argmax(scores))
                rows.append({"timestamp": now_iso(), "analysis": "decoding", "name": contrast["name"], "subject": sub,
                             "space": "sensor", "status": "created", "n_conditions": len(contrast["a"]) + len(contrast["b"]),
                             "conditions": ";".join(contrast["a"]) + " vs " + ";".join(contrast["b"]), "n_trials": int(len(y)),
                             "cross_recording": cross, "sfreq": sfreq, "tmin": round(float(times[0]), 4), "tmax": round(float(times[-1]), 4),
                             "peak_time_s": round(float(times[peak]), 4), "peak_value": round(float(scores[peak]), 4),
                             "mean_value": round(float(scores.mean()), 4), "file": str(tsv), "figure": figure, "message": "",
                             "mne_version": mne.__version__})
                print(f"  sub-{sub} {contrast['name']}: {len(y)} trials, peak {settings['scoring']} {scores[peak]:.3f} at "
                      f"{times[peak] * 1000:.0f} ms{' (cross-recording)' if cross else ''}")
            except Exception as exc:
                rows.append({"timestamp": now_iso(), "analysis": "decoding", "name": contrast["name"], "subject": sub,
                             "space": "sensor", "status": "failed", "message": f"{type(exc).__name__}: {exc}",
                             "mne_version": mne.__version__})
                print(f"  sub-{sub} {contrast['name']}: FAILED {type(exc).__name__}: {exc}")
        # ---- group
        subs = list(scores_per_subject)
        if len(subs) < 2:
            rows.append({"timestamp": now_iso(), "analysis": "decoding", "name": contrast["name"], "subject": "group",
                         "space": "sensor", "status": "too_few_subjects", "n_subjects": len(subs),
                         "message": "fewer than 2 subjects decoded", "mne_version": mne.__version__})
            continue
        n = min(len(s) for s in scores_per_subject.values())
        times = times_ref[:n]
        stack = np.stack([scores_per_subject[s][:n] for s in subs])
        mean, sem = stack.mean(0), stack.std(0, ddof=1) / np.sqrt(len(subs))
        chance_vector = np.array([chance_per_subject.get(s, chance) for s in subs])[:, None]   # per subject (accuracy)
        chance = float(chance_vector.mean())
        with np.errstate(divide="ignore", invalid="ignore"):
            T_obs, clusters, cluster_pv, _ = permutation_cluster_1samp_test(
                stack - chance_vector, threshold=t_threshold(settings["p_threshold"], len(subs), tail=1),
                n_permutations=settings["n_permutations"], tail=1, **cluster_rng_kwargs(settings["seed"]), out_type="mask", verbose=False)
        spans = cluster_spans(_significant_mask(clusters, cluster_pv, n), times)
        tsv = group_dir / f"decoding_{contrast['name']}.tsv"
        np.savetxt(str(tsv), np.column_stack([times, mean, sem]), delimiter="\t",
                   header=f"time\t{settings['scoring']}\tsem", comments="", fmt="%.6g")
        figure = ""
        if save_plots:
            try:
                figure = str(_group_subjects_figure(
                    times, stack, subs, group_dir / "figures" / f"decoding_{contrast['name']}.png",
                    title=f"Group decoding {contrast['name']} ({len(subs)} subjects)\nthin lines = subjects, black = mean ± SEM, "
                          f"gold = above chance (cluster p < 0.05)", ylabel=settings["scoring"], hline=chance, spans=spans))
                if gen_per_subject:
                    m = min(g.shape[0] for g in gen_per_subject.values())
                    gen_mean = np.mean([gen_per_subject[s][:m, :m] for s in gen_per_subject], axis=0)
                    _generalization_figure(gen_mean, times[:m], chance,
                                           group_dir / "figures" / f"generalization_{contrast['name']}.png",
                                           f"Group temporal generalisation {contrast['name']} ({len(gen_per_subject)} subjects)")
            except Exception as exc:
                print(f"  group figure skipped ({type(exc).__name__}: {exc})")
        peak = int(np.argmax(mean))
        rows.append({"timestamp": now_iso(), "analysis": "decoding", "name": contrast["name"], "subject": "group", "space": "sensor",
                     "status": "created", "n_conditions": len(contrast["a"]) + len(contrast["b"]),
                     "conditions": ";".join(contrast["a"]) + " vs " + ";".join(contrast["b"]), "n_subjects": len(subs),
                     "cross_recording": "", "tmin": round(float(times[0]), 4), "tmax": round(float(times[-1]), 4), "peak_time_s": round(float(times[peak]), 4),
                     "peak_value": round(float(mean[peak]), 4), "mean_value": round(float(mean.mean()), 4),
                     "n_significant_spans": len(spans), "significant_spans": ";".join(f"{a:.3f}-{b:.3f}" for a, b in spans),
                     "file": str(tsv), "figure": figure, "message": "", "mne_version": mne.__version__})
        print(f"  group {contrast['name']}: peak {mean[peak]:.3f} at {times[peak] * 1000:.0f} ms; above-chance spans {spans}")


def _generalization_figure(matrix, times, chance, path, title):
    plt = use_agg()
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    lim = max(abs(float(np.nanmax(matrix)) - chance), abs(float(np.nanmin(matrix)) - chance), 0.05)
    im = ax.imshow(matrix, origin="lower", cmap="RdBu_r", vmin=chance - lim, vmax=chance + lim,
                   extent=[times[0], times[-1], times[0], times[-1]])
    ax.set_xlabel("Testing time (s)"); ax.set_ylabel("Training time (s)")
    ax.axhline(0, color="k", lw=0.5); ax.axvline(0, color="k", lw=0.5)
    ax.set_title(title, fontsize=9)
    fig.colorbar(im, ax=ax, shrink=0.8)
    fig.tight_layout()
    return save_figure(fig, path)


def _group_subjects_figure(times, stack, subs, path, *, title, ylabel, hline, spans=None, panel_names=None):
    """
    Group curve over the individual curves: ``stack`` is subjects x times (one
    panel) or subjects x panels x times (one panel per model); every subject
    is a thin coloured line, the group mean a black line with its SEM shaded,
    and the cluster-significant spans of that panel are shaded in gold.
    """
    plt = use_agg()
    stack = np.asarray(stack)
    if stack.ndim == 2:
        stack = stack[:, None, :]
        panel_names = panel_names or [""]
        spans = [spans or []]
    n_panels = stack.shape[1]
    fig, axes = plt.subplots(n_panels, 1, figsize=(8.6, 2.9 * n_panels), squeeze=False, sharex=True)
    cmap = plt.get_cmap("tab10" if len(subs) <= 10 else "tab20")
    for p, ax in enumerate(axes[:, 0]):
        for i, sub in enumerate(subs):
            ax.plot(times, stack[i, p], lw=0.9, alpha=0.85, color=cmap(i % cmap.N), label=f"sub-{sub}")
        mean = stack[:, p].mean(0)
        sem = stack[:, p].std(0, ddof=1) / np.sqrt(len(subs)) if len(subs) > 1 else np.zeros_like(mean)
        ax.fill_between(times, mean - sem, mean + sem, color="k", alpha=0.15, lw=0)
        ax.plot(times, mean, lw=1.9, color="k", label="group mean ± SEM")
        for a, b in (spans[p] if spans else []):
            ax.axvspan(a, b, color="gold", alpha=0.35, lw=0)
        ax.axhline(hline, color="k", lw=0.6, ls="--")
        ax.axvline(0.0, color="k", lw=0.6)
        ax.set_ylabel(ylabel, fontsize=8)
        if panel_names and panel_names[p]:
            ax.set_title(panel_names[p], fontsize=9)
        ax.tick_params(labelsize=8)
    axes[-1, 0].set_xlabel("Time (s)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=min(7, len(labels)), fontsize=7, frameon=False,
               bbox_to_anchor=(0.5, 0.0))
    fig.suptitle(title, fontsize=9.5)
    fig.tight_layout(rect=(0, 0.05 + 0.03 / n_panels, 1, 0.95))
    return save_figure(fig, path)


def main():
    parser = argparse.ArgumentParser(description="Stage 23: RDMs, RSA and time-resolved decoding.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--skip-rsa", action="store_true")
    parser.add_argument("--skip-decoding", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    rsa_settings = _rsa_settings(cfg)
    dec_settings = _decoding_settings(cfg)
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_RSA)
    snapshot_config(cfg, out_root, config_path)
    rows = []
    if rsa_settings["enabled"] and not args.skip_rsa:
        try:
            import mne_rsa  # noqa: F401
        except ImportError:
            print("mne-rsa is not installed (pip install mne-rsa); RSA skipped.")
            rows.append({"timestamp": now_iso(), "analysis": "rsa", "name": "all", "subject": "group", "status": "unavailable",
                         "message": "mne-rsa is not installed", "mne_version": mne.__version__})
        else:
            _run_rsa(cfg, bids_root, out_root, catalog, rsa_settings, rsa_settings["save_plots"] and not args.no_plots, rows)
    if dec_settings["enabled"] and not args.skip_decoding:
        _run_decoding(cfg, bids_root, out_root, catalog, dec_settings, dec_settings["save_plots"] and not args.no_plots, rows)
    summary = out_root / "rsa_decoding_summary.csv"
    merged = merge_summary_rows(summary, rows, ("analysis", "name", "subject"), SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
