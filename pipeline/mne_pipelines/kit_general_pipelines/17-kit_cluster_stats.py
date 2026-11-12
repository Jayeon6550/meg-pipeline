# 17-kit_cluster_stats.py
# Stage 17: spatio-temporal cluster permutation tests of the group contrasts,
# at the sensor level (evoked fields) and at the source level (fsaverage
# estimates), with MNE's ``spatio_temporal_cluster_1samp_test``.
#
# The question each test answers: where and when does condition set ``a``
# differ from ``b`` across subjects? Per subject the difference ``a - b`` is
# formed (sensor: nave-weighted evoked responses with bad channels
# interpolated; source: the stage-16 subject estimates), giving an array
# subjects x times x locations. A one-sample t-test against zero at every
# (time, location) is thresholded (``p_threshold`` -> t value with
# n_subjects - 1 degrees of freedom); neighbouring supra-threshold points
# (in time and in space, the adjacency of channels or of source vertices)
# form clusters whose mass (sum of t) is compared with the mass of the
# largest cluster obtained under ``n_permutations`` random sign flips of the
# subjects' differences. A cluster whose mass is exceeded in fewer than
# ``cluster_alpha`` of the permutations is significant, corrected for all
# the comparisons made (Maris & Oostenveld, 2007).
#
# Outputs, under derivatives/17-kit_cluster_stats/group/<level>/contrast-<name>/:
#   clusters.json                 every cluster: p, extent in time and space, peak; per-subject effects
#   tobs.npz                      the t map (times x locations) and the axes
#   clusters_desc-summary_space-fsaverage-{lh,rh}.stc   (source) MNE's summarize_clusters_stc: one column
#                                 per significant cluster (its duration at every vertex), their sum first;
#                                 the figure's signed-duration map is drawn from clusters.json
#   cluster_subjects.tsv          per subject: a, b and a - b averaged over the largest cluster
#   figures/*.png                 cluster map, the a/b time courses on the cluster, per-subject effects
#   cluster_stats_summary.csv     one row per (level, contrast)
#
# Group and individual level: the permutation test is a group result; the
# per-subject figure and TSV show every subject's own difference on the
# cluster, so a group effect carried by one participant is visible as such.

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import mne
from mne.stats import spatio_temporal_cluster_1samp_test, summarize_clusters_stc

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    FSAVERAGE,
    STAGE_CLUSTER,
    STAGE_INVERSE,
    ConditionCatalog,
    cluster_rng_kwargs,
    combine_evokeds_nave,
    contrasts_from_config,
    group_settings,
    load_config,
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
    stc_brain_views,
    subject_condition_stc,
    t_threshold,
    template_subjects_dir,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import merge_summary_rows

SUMMARY_COLUMNS = [
    "timestamp", "level", "contrast", "definition", "status", "n_subjects", "subjects", "n_times", "n_locations",
    "sfreq", "tmin", "tmax", "threshold_t", "n_permutations", "n_permutations_effective", "min_attainable_p", "tail",
    "n_clusters", "n_significant", "min_p",
    "cluster_p", "cluster_tmin", "cluster_tmax", "cluster_size", "cluster_peak_t", "cluster_peak_location",
    "n_subjects_same_sign", "figure", "message", "mne_version",
]


def _settings(cfg) -> dict:
    cl = ((cfg.get("stats") or {}).get("cluster") or {})
    levels = cl.get("levels") or ["sensor", "source"]
    levels = [str(level).lower() for level in (levels if isinstance(levels, list) else [levels])]
    for level in levels:
        if level not in ("sensor", "source"):
            raise ValueError("stats.cluster.levels entries must be sensor or source")
    hemi = str(cl.get("hemi", "both")).lower()
    if hemi not in ("both", "lh", "rh"):
        raise ValueError("stats.cluster.hemi must be both, lh or rh")
    return {
        "enabled": truthy(cl.get("enabled", True), True), "levels": levels, "contrasts": list(cl.get("contrasts") or []),
        "tmin": cl.get("tmin"), "tmax": cl.get("tmax"), "resample_hz": float(cl.get("resample_hz") or 0.0),
        "p_threshold": float(cl.get("p_threshold", 0.05)), "n_permutations": int(cl.get("n_permutations", 1024)),
        "tail": int(cl.get("tail", 0)), "cluster_alpha": float(cl.get("cluster_alpha", 0.05)), "hemi": hemi,
        "exclude_medial_wall": truthy(cl.get("exclude_medial_wall", True), True),
        "interpolate_bads": truthy((cl.get("sensor") or {}).get("interpolate_bads", True), True),
        "n_jobs": int(cl.get("n_jobs", 1) or 1), "seed": int(cl.get("seed", 97)),
        "save_plots": truthy(cl.get("save_plots", True), True),
    }


def _window(settings, times) -> tuple[float, float]:
    tmin = float(times[0]) if settings["tmin"] in (None, "") else max(float(settings["tmin"]), float(times[0]))
    tmax = float(times[-1]) if settings["tmax"] in (None, "") else min(float(settings["tmax"]), float(times[-1]))
    if tmax <= tmin:
        raise ValueError(f"stats.cluster window [{settings['tmin']}, {settings['tmax']}] is outside the data")
    return tmin, tmax


def _subject_sensor_conditions(bids_root, cfg, subject, settings) -> dict[str, mne.Evoked]:
    """{condition name: Evoked} of one subject, recordings combined (nave weights, bads interpolated)."""
    catalog = ConditionCatalog(cfg, bids_root)
    collected: dict[str, list] = {}
    for rec in stage6_recordings(bids_root, cfg, subject):
        for code, evoked in read_evokeds_by_code(rec["evoked_fif"]).items():
            evoked.pick("meg", exclude=[])  # KIT gradiometers only (reference channels are not in the forward either)
            collected.setdefault(catalog.name(code, rec), []).append(evoked)
    return {name: combine_evokeds_nave(evs, interpolate_bads=settings["interpolate_bads"]) for name, evs in collected.items()}


def _mean_evoked(evokeds: list[mne.Evoked]) -> mne.Evoked:
    """Equal-weight mean of evokeds that may differ by a sample after cropping (common samples kept)."""
    if len(evokeds) == 1:
        return evokeds[0].copy()
    n = min(len(e.times) for e in evokeds)
    aligned = []
    for e in evokeds:
        e = e.copy()
        if len(e.times) != n:
            e.crop(e.times[0], e.times[n - 1], include_tmax=True)
        aligned.append(e)
    first = aligned[0]
    for e in aligned[1:]:
        if abs(e.times[0] - first.times[0]) > 1e-9:
            e.shift_time(first.times[0] - e.times[0], relative=True)  # same window up to floating-point error
    return mne.combine_evoked(aligned, weights="equal")


def _prepare_evoked(evoked, settings, window):
    evoked = evoked.copy()
    if settings["resample_hz"] and abs(evoked.info["sfreq"] - settings["resample_hz"]) > 1e-6:
        evoked.resample(settings["resample_hz"], verbose=False)
    return evoked.crop(max(window[0], evoked.times[0]), min(window[1], evoked.times[-1]), include_tmax=True)


def _prepare_stc(stc, settings, window):
    stc = stc.copy()
    if settings["resample_hz"] and abs(stc.sfreq - settings["resample_hz"]) > 1e-6:
        stc.resample(settings["resample_hz"], verbose=False)
    return stc.crop(max(window[0], stc.tmin), min(window[1], stc.times[-1]), include_tmax=True)


def _cluster_records(T_obs, clusters, cluster_pv, times, location_names, alpha):
    records = []
    for index, (cluster, p_value) in enumerate(zip(clusters, cluster_pv)):
        t_idx, s_idx = cluster
        t_vals = T_obs[t_idx, s_idx]
        peak = int(np.argmax(np.abs(t_vals)))
        records.append({
            "index": index, "p": float(p_value), "significant": bool(p_value < alpha),
            "n_points": int(len(t_idx)), "n_locations": int(len(np.unique(s_idx))),
            "n_times": int(len(np.unique(t_idx))), "tmin": float(times[t_idx.min()]), "tmax": float(times[t_idx.max()]),
            "peak_t": float(t_vals[peak]), "peak_time": float(times[t_idx[peak]]),
            "peak_location_index": int(s_idx[peak]), "peak_location": str(location_names[s_idx[peak]]),
            "mass": float(np.sum(t_vals)),
        })
    records.sort(key=lambda r: (r["p"], -abs(r["mass"])))
    return records


def _run_test(X, adjacency, settings, n_subjects, spatial_exclude=None):
    threshold = t_threshold(settings["p_threshold"], n_subjects, settings["tail"])
    T_obs, clusters, cluster_pv, H0 = spatio_temporal_cluster_1samp_test(
        X, adjacency=adjacency, threshold=threshold, n_permutations=settings["n_permutations"], tail=settings["tail"],
        n_jobs=settings["n_jobs"], **cluster_rng_kwargs(settings["seed"]), spatial_exclude=spatial_exclude, out_type="indices",
        verbose=False,
    )
    return threshold, T_obs, clusters, cluster_pv, H0


def _time_course_figure(times, a_courses, b_courses, cluster, names, path, title, unit):
    """Mean over the cluster's locations: a and b (mean, SEM over subjects) with the cluster span shaded."""
    a = np.stack(a_courses)
    b = np.stack(b_courses)
    n = a.shape[0]
    series = {names[0]: a.mean(0), names[1]: b.mean(0), "difference": (a - b).mean(0)}
    sem = {names[0]: a.std(0, ddof=1) / np.sqrt(n), names[1]: b.std(0, ddof=1) / np.sqrt(n),
           "difference": (a - b).std(0, ddof=1) / np.sqrt(n)} if n > 1 else None
    fig = plot_time_courses(times, series, title=title, ylabel=unit, sem=sem,
                            spans=[(cluster["tmin"], cluster["tmax"])], hline=0.0)
    return save_figure(fig, path)


def _sensor_figure(T_obs, info, cluster, times, path, title):
    """t map at the cluster's peak time; cluster channels marked."""
    plt = use_agg()
    fig, ax = plt.subplots(figsize=(4.5, 4))
    t_index = int(np.argmin(np.abs(times - cluster["peak_time"])))
    t_idx, s_idx = cluster["_indices"]
    mask = np.zeros(T_obs.shape[1], dtype=bool)
    mask[np.unique(s_idx[t_idx == t_index])] = True
    if not mask.any():
        mask[np.unique(s_idx)] = True
    lim = float(np.max(np.abs(T_obs[t_index]))) or 1.0
    im, _ = mne.viz.plot_topomap(T_obs[t_index], info, mask=mask, axes=ax, show=False, vlim=(-lim, lim), cmap="RdBu_r",
                                 mask_params=dict(markersize=6, markerfacecolor="k"))
    fig.colorbar(im, ax=ax, shrink=0.7, label="t")
    ax.set_title(f"{title}\nt at {cluster['peak_time'] * 1000:.0f} ms, cluster p = {cluster['p']:.3f}", fontsize=9)
    return save_figure(fig, path)


def _subject_effects(a_list, b_list, subs, cluster, indices, n_times, scale=1.0):
    """
    Individual view of the largest cluster: for every subject, ``a``, ``b`` and
    ``a - b`` averaged over the cluster's (time, location) points, and the
    subject's difference time course averaged over the cluster's locations.
    ``a_list``/``b_list``: per subject, locations x times. Returns
    (records, {subject: difference course}).
    """
    t_idx, s_idx = indices
    locations = np.unique(s_idx)
    group_sign = float(np.sign(cluster["peak_t"]) or 1.0)
    records, courses = [], {}
    for sub, a_, b_ in zip(subs, a_list, b_list):
        a_in = float(a_[s_idx, t_idx].mean()) * scale
        b_in = float(b_[s_idx, t_idx].mean()) * scale
        diff = a_in - b_in
        records.append({"subject": sub, "a_mean": a_in, "b_mean": b_in, "difference": diff,
                        "same_sign_as_group": bool(np.sign(diff) == group_sign)})
        courses[sub] = (a_[locations, :n_times].mean(0) - b_[locations, :n_times].mean(0)) * scale
    return records, courses


def _write_subject_effects(records, path, unit):
    lines = [f"subject\ta_mean_{unit}\tb_mean_{unit}\tdifference_{unit}\tsame_sign_as_group"]
    for rec in records:
        lines.append(f"{rec['subject']}\t{rec['a_mean']:.6g}\t{rec['b_mean']:.6g}\t{rec['difference']:.6g}\t"
                     f"{'yes' if rec['same_sign_as_group'] else 'no'}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _subject_figure(times, courses, records, cluster, path, title, unit):
    """
    Left: every subject's difference time course on the cluster's locations
    (thin lines) with the group mean (black) and the cluster's time span
    shaded. Right: each subject's mean difference inside the cluster (dots)
    with the group mean and SEM (bar).
    """
    plt = use_agg()
    subs = [rec["subject"] for rec in records]
    fig, (ax_t, ax_s) = plt.subplots(1, 2, figsize=(10.5, 3.4), gridspec_kw={"width_ratios": [3, 1.25]})
    cmap = plt.get_cmap("tab10" if len(subs) <= 10 else "tab20")
    stack = np.stack([courses[s] for s in subs])
    for i, sub in enumerate(subs):
        ax_t.plot(times, stack[i], lw=0.8, alpha=0.8, color=cmap(i % cmap.N), label=f"sub-{sub}")
    ax_t.plot(times, stack.mean(0), lw=1.8, color="k", label="group mean")
    ax_t.axvspan(cluster["tmin"], cluster["tmax"], color="gold", alpha=0.3, lw=0)
    ax_t.axhline(0.0, color="k", lw=0.6, ls="--")
    ax_t.axvline(0.0, color="k", lw=0.6)
    ax_t.set_xlabel("Time (s)")
    ax_t.set_ylabel(f"a - b ({unit})")
    ax_t.set_title("Difference on the cluster's locations, per subject", fontsize=9)
    ax_t.legend(fontsize=6, ncol=min(5, len(subs) + 1), frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.24))
    values = np.array([rec["difference"] for rec in records])
    mean = float(values.mean())
    sem = float(values.std(ddof=1) / np.sqrt(len(values))) if len(values) > 1 else 0.0
    ax_s.bar([0], [mean], yerr=[sem], color="lightgrey", edgecolor="k", width=0.5, capsize=4, label="mean ± SEM")
    rng = np.random.default_rng(0)
    for i, (sub, value) in enumerate(zip(subs, values)):
        ax_s.scatter(0.2 + rng.uniform(-0.05, 0.05), value, s=22, color=cmap(i % cmap.N), zorder=3)
        ax_s.annotate(sub, (0.2, value), fontsize=5.5, xytext=(6, 0), textcoords="offset points", va="center")
    ax_s.axhline(0.0, color="k", lw=0.6, ls="--")
    ax_s.set_xlim(-0.5, 0.8)
    ax_s.set_xticks([])
    ax_s.set_ylabel(f"mean a - b inside the cluster ({unit})")
    n_same = sum(rec["same_sign_as_group"] for rec in records)
    ax_s.set_title(f"{n_same}/{len(records)} subjects in the group direction", fontsize=9)
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return save_figure(fig, path)


def main():
    parser = argparse.ArgumentParser(description="Stage 17: spatio-temporal cluster permutation tests (sensor and source).")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = _settings(cfg)
    if not settings["enabled"]:
        print("stats.cluster.enabled is false; nothing to do.")
        return
    gsettings = group_settings(cfg)
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_CLUSTER)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    print(f"Levels {settings['levels']}; cluster-forming p {settings['p_threshold']}, {settings['n_permutations']} permutations, "
          f"tail {settings['tail']}, cluster alpha {settings['cluster_alpha']}")

    rows = []
    # ------------------------------------------------------------------ sensor level
    if "sensor" in settings["levels"]:
        subjects = select_subjects(cfg, stage6_subjects(bids_root))
        sensor_data = {sub: _subject_sensor_conditions(bids_root, cfg, sub, settings) for sub in subjects}
        available = sorted({name for conds in sensor_data.values() for name in conds})
        contrasts = contrasts_from_config(cfg, catalog, available, settings["contrasts"] or None)
        print(f"\nSensor level: {len(subjects)} subjects, contrasts {[c['name'] for c in contrasts]}")
        for contrast in contrasts:
            rows.append(_sensor_contrast(contrast, sensor_data, settings, gsettings, out_root, save_plots))
    # ------------------------------------------------------------------ source level
    if "source" in settings["levels"]:
        per_subject = stage10_subject_conditions(bids_root, cfg)
        subjects = select_available_subjects(cfg, list(per_subject), "stage-15 estimates")
        per_subject = {sub: per_subject[sub] for sub in subjects}
        available = sorted({name for conds in per_subject.values() for name in conds})
        contrasts = contrasts_from_config(cfg, catalog, available, settings["contrasts"] or None)
        template_dir = template_subjects_dir(cfg, bids_root)
        src_path = stage_root(bids_root, STAGE_INVERSE, create=False) / f"{gsettings['morph_to']}_ico4_src.fif"
        candidates = sorted(stage_root(bids_root, STAGE_INVERSE, create=False).glob(f"{gsettings['morph_to']}_ico*_src.fif"))
        if not src_path.is_file() and candidates:
            src_path = candidates[0]
        if src_path.is_file():
            fs_src = mne.read_source_spaces(str(src_path), verbose=False)
        else:
            fs_src = mne.setup_source_space(gsettings["morph_to"], spacing="ico4", add_dist=False,
                                            subjects_dir=str(template_dir), verbose=False)
        print(f"\nSource level: {len(subjects)} subjects, contrasts {[c['name'] for c in contrasts]}")
        for contrast in contrasts:
            rows.append(_source_contrast(contrast, per_subject, settings, gsettings, fs_src, template_dir, out_root, save_plots))

    summary = out_root / "cluster_stats_summary.csv"
    merged = merge_summary_rows(summary, rows, ("level", "contrast"), SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


def _base_row(level, contrast, settings) -> dict:
    return {"timestamp": now_iso(), "level": level, "contrast": contrast["name"],
            "definition": f"{' + '.join(contrast['a'])} minus {' + '.join(contrast['b'])}", "status": "incomplete",
            "n_permutations": settings["n_permutations"], "tail": settings["tail"], "mne_version": mne.__version__,
            "message": ""}


def _same_sign_text(subject_effects) -> str:
    if not subject_effects:
        return ""
    return f"{sum(rec['same_sign_as_group'] for rec in subject_effects)}/{len(subject_effects)}"


def _finish_row(row, records, settings, extra, H0=None):
    significant = [r for r in records if r["significant"]]
    row.update(n_clusters=len(records), n_significant=len(significant),
               min_p=(min(r["p"] for r in records) if records else ""), **extra)
    if records:
        top = records[0]
        row.update(cluster_p=top["p"], cluster_tmin=round(top["tmin"], 4), cluster_tmax=round(top["tmax"], 4), cluster_size=top["n_locations"],
                   cluster_peak_t=round(top["peak_t"], 3), cluster_peak_location=top["peak_location"])
    if H0 is not None and len(H0):
        # With few subjects MNE enumerates every sign flip (2**n, half for a
        # two-sided test): the smallest p a cluster can reach is 1/len(H0).
        row.update(n_permutations_effective=int(len(H0)), min_attainable_p=round(1.0 / len(H0), 5))
        if 1.0 / len(H0) > settings["cluster_alpha"]:
            note = (f"underpowered: {len(H0)} distinct permutations, smallest attainable p {1.0 / len(H0):.3g} > "
                    f"cluster_alpha {settings['cluster_alpha']}; no cluster can be significant with this many subjects")
            row["message"] = "; ".join(m for m in (row.get("message", ""), note) if m)
            print(f"  WARNING {note}")
    row["status"] = "created"
    return row


def _sensor_contrast(contrast, sensor_data, settings, gsettings, out_root, save_plots) -> dict:
    row = _base_row("sensor", contrast, settings)
    subs = [sub for sub, conds in sensor_data.items() if all(c in conds for c in contrast["a"] + contrast["b"])]
    row.update(n_subjects=len(subs), subjects=";".join(subs))
    if not contrast["a"] or not contrast["b"]:
        row.update(status="undefined", message="a or b selects no available condition")
        return row
    if len(subs) < max(gsettings["min_subjects"], 2):
        row.update(status="too_few_subjects", message=f"{len(subs)} subject(s) with all conditions")
        print(f"  {contrast['name']}: {row['message']}")
        return row
    out_dir = out_root / "group" / "sensor" / f"contrast-{contrast['name']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        first = sensor_data[subs[0]][contrast["a"][0]]
        ch_names = [first.ch_names[p] for p in mne.pick_types(first.info, meg=True, ref_meg=False, exclude=[])]
        if not settings["interpolate_bads"]:
            # bad channels are not interpolated: the union over subjects and
            # conditions leaves the test (their data is noise, not signal)
            union_bads = sorted({name for sub in subs for c in contrast["a"] + contrast["b"]
                                 for name in sensor_data[sub][c].info["bads"]})
            if union_bads:
                ch_names = [name for name in ch_names if name not in union_bads]
                row["message"] = f"{len(union_bads)} bad channel(s) left out (interpolate_bads: false): {';'.join(union_bads)}"
        windows = [(e.times[0], e.times[-1]) for sub in subs for e in (sensor_data[sub][c] for c in contrast["a"] + contrast["b"])]
        tmin, tmax = max(w[0] for w in windows), min(w[1] for w in windows)
        window = _window(settings, np.array([tmin, tmax]))
        diffs, a_list, b_list = [], [], []
        for sub in subs:
            # crop every condition to the common window first: conditions may have different epoch windows
            a = _mean_evoked([_prepare_evoked(sensor_data[sub][c], settings, window) for c in contrast["a"]]).reorder_channels(ch_names)
            b = _mean_evoked([_prepare_evoked(sensor_data[sub][c], settings, window) for c in contrast["b"]]).reorder_channels(ch_names)
            n = min(a.data.shape[1], b.data.shape[1])
            a_list.append(a.data[:, :n]); b_list.append(b.data[:, :n])
            diffs.append(a.data[:, :n] - b.data[:, :n])
        n = min(d.shape[1] for d in diffs)
        X = np.stack([d[:, :n].T for d in diffs])  # subjects x times x channels
        times = a.times[:n]
        info = a.info
        adjacency, adj_names = mne.channels.find_ch_adjacency(info, "mag")
        adj_names = [str(name) for name in adj_names]
        order = [adj_names.index(name) for name in ch_names]
        adjacency = adjacency.tocsr()[order][:, order]
        threshold, T_obs, clusters, cluster_pv, H0 = _run_test(X, adjacency, settings, len(subs))
        records = _cluster_records(T_obs, clusters, cluster_pv, times, ch_names, settings["cluster_alpha"])
        np.savez_compressed(out_dir / "tobs.npz", T_obs=T_obs.astype(np.float32), times=times, locations=np.array(ch_names),
                            H0=H0)
        figures = {}
        subject_effects = []
        if records:
            top = records[0]
            indices = clusters[top["index"]]
            subject_effects, courses = _subject_effects(a_list, b_list, subs, top, indices, len(times), scale=1e15)
            _write_subject_effects(subject_effects, out_dir / "cluster_subjects.tsv", "fT")
            if save_plots:
                top["_indices"] = indices
                try:
                    figures["map"] = str(_sensor_figure(T_obs, info, top, times, out_dir / "figures" / "cluster_map.png",
                                                        f"{contrast['name']} (sensor): largest cluster"))
                    s_idx = np.unique(indices[1])
                    figures["time_course"] = str(_time_course_figure(
                        times, [a_[s_idx].mean(0) * 1e15 for a_ in a_list], [b_[s_idx].mean(0) * 1e15 for b_ in b_list], top,
                        (" + ".join(contrast["a"]), " + ".join(contrast["b"])), out_dir / "figures" / "cluster_time_course.png",
                        f"{contrast['name']} (sensor): mean over the {len(s_idx)} cluster channels", "fT"))
                    figures["subjects"] = str(_subject_figure(
                        times, courses, subject_effects, top, out_dir / "figures" / "cluster_subjects.png",
                        f"{contrast['name']} (sensor): individual subjects on the largest cluster "
                        f"({len(s_idx)} channels, p = {top['p']:.3f})", "fT"))
                except Exception as exc:
                    figures["error"] = f"{type(exc).__name__}: {exc}"
                    print(f"  figure skipped ({figures['error']})")
                top.pop("_indices", None)
        write_json(out_dir / "clusters.json", {
            "stage": STAGE_CLUSTER, "timestamp": now_iso(), "level": "sensor", "contrast": contrast, "subjects": subs,
            "settings": settings, "threshold_t": threshold, "times": times, "n_channels": len(ch_names),
            "clusters": records, "subject_effects": subject_effects, "subject_effects_unit": "fT",
            "figures": figures, "mne_version": mne.__version__,
        })
        _finish_row(row, records, settings, {
            "n_times": len(times), "n_locations": len(ch_names), "sfreq": float(info["sfreq"]), "tmin": round(float(times[0]), 4),
            "tmax": round(float(times[-1]), 4), "threshold_t": round(threshold, 3), "figure": figures.get("map", ""),
            "n_subjects_same_sign": _same_sign_text(subject_effects),
        }, H0=H0)
        print(f"  {contrast['name']} (sensor): {len(subs)} subjects, {len(records)} clusters, "
              f"{row['n_significant']} significant (min p {row['min_p'] if records else 'n/a'})")
    except Exception as exc:
        row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
        print(f"  {contrast['name']} (sensor): FAILED {row['message']}")
    return row


def _source_contrast(contrast, per_subject, settings, gsettings, fs_src, template_dir, out_root, save_plots) -> dict:
    row = _base_row("source", contrast, settings)
    subs = [sub for sub, conds in per_subject.items() if all(c in conds for c in contrast["a"] + contrast["b"])]
    row.update(n_subjects=len(subs), subjects=";".join(subs))
    if not contrast["a"] or not contrast["b"]:
        row.update(status="undefined", message="a or b selects no available condition")
        return row
    if len(subs) < max(gsettings["min_subjects"], 2):
        row.update(status="too_few_subjects", message=f"{len(subs)} subject(s) with all conditions")
        print(f"  {contrast['name']}: {row['message']}")
        return row
    out_dir = out_root / "group" / "source" / f"contrast-{contrast['name']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        subject_stcs = {}
        for sub in subs:
            a = [subject_condition_stc(per_subject[sub][c]) for c in contrast["a"]]
            b = [subject_condition_stc(per_subject[sub][c]) for c in contrast["b"]]
            subject_stcs[sub] = (a, b)
        tmin = max(s.tmin for a, b in subject_stcs.values() for s in a + b)
        tmax = min(s.times[-1] for a, b in subject_stcs.values() for s in a + b)
        window = _window(settings, np.array([tmin, tmax]))
        diffs, a_list, b_list = [], [], []
        vertices = None
        for sub in subs:
            a, b = subject_stcs[sub]
            a = [_prepare_stc(s, settings, window) for s in a]
            b = [_prepare_stc(s, settings, window) for s in b]
            n = min(s.data.shape[1] for s in a + b)
            a_mean = np.mean([s.data[:, :n] for s in a], axis=0)
            b_mean = np.mean([s.data[:, :n] for s in b], axis=0)
            if vertices is None:
                vertices, times, tstep = a[0].vertices, a[0].times[:n], a[0].tstep
            a_list.append(a_mean); b_list.append(b_mean); diffs.append(a_mean - b_mean)
        n = min(d.shape[1] for d in diffs)
        times = times[:n]
        n_lh = len(vertices[0])
        X = np.stack([d[:, :n].T for d in diffs])  # subjects x times x vertices
        adjacency = mne.spatial_src_adjacency(fs_src, verbose=False)
        location_names = np.array([f"lh:{v}" for v in vertices[0]] + [f"rh:{v}" for v in vertices[1]])
        keep = np.arange(X.shape[2])
        if settings["hemi"] != "both":
            keep = np.arange(0, n_lh) if settings["hemi"] == "lh" else np.arange(n_lh, X.shape[2])
            X = X[:, :, keep]
            adjacency = adjacency.tocsr()[keep][:, keep]
            location_names = location_names[keep]
            a_list = [a_[keep] for a_ in a_list]  # the cluster indices refer to the kept vertices
            b_list = [b_[keep] for b_ in b_list]
        spatial_exclude = None
        labels = mne.read_labels_from_annot(gsettings["morph_to"], "aparc", subjects_dir=str(template_dir), verbose=False)
        if settings["exclude_medial_wall"]:
            # The medial wall is what the aparc parcellation does not label (plus
            # its small 'unknown' label): vertices of the source space outside
            # every cortical label are kept out of the clusters.
            exclude = []
            for hemi_index, hemi in enumerate(("lh", "rh")):
                labelled = np.concatenate([lab.vertices for lab in labels
                                           if lab.hemi == hemi and "unknown" not in lab.name.lower()] or [np.array([], int)])
                outside = np.setdiff1d(vertices[hemi_index], labelled)
                idx = np.searchsorted(vertices[hemi_index], outside) + (0 if hemi_index == 0 else n_lh)
                exclude.extend(idx.tolist())
            if settings["hemi"] != "both":
                keep_set = set(keep.tolist())
                exclude = [int(np.searchsorted(keep, i)) for i in exclude if i in keep_set]
            spatial_exclude = sorted(set(int(i) for i in exclude)) or None
        threshold, T_obs, clusters, cluster_pv, H0 = _run_test(X, adjacency, settings, len(subs), spatial_exclude)
        records = _cluster_records(T_obs, clusters, cluster_pv, times, location_names, settings["cluster_alpha"])
        # name the peak vertex by its aparc label
        for rec in records:
            hemi, vert = rec["peak_location"].split(":")
            rec["peak_label"] = next((lab.name for lab in labels if lab.hemi == hemi and int(vert) in lab.vertices), "")
            rec["peak_location"] = f"{rec['peak_label'] or hemi} (vertex {vert})"
        np.savez_compressed(out_dir / "tobs.npz", T_obs=T_obs.astype(np.float32), times=times, locations=location_names, H0=H0)
        figures = {}
        stc_summary = None
        if records:
            try:
                clu = (T_obs, clusters, cluster_pv, H0)
                full_vertices = vertices if settings["hemi"] == "both" else (
                    [vertices[0], np.array([], int)] if settings["hemi"] == "lh" else [np.array([], int), vertices[1]])
                stc_summary = summarize_clusters_stc(clu, p_thresh=settings["cluster_alpha"], tstep=tstep, tmin=0,
                                                     subject=gsettings["morph_to"], vertices=full_vertices)
                stc_summary.save(str(out_dir / f"clusters_desc-summary_space-{gsettings['morph_to']}"), ftype="stc",
                                 overwrite=True, verbose=False)
            except Exception as exc:
                figures["summary_error"] = f"{type(exc).__name__}: {exc}"  # no significant cluster -> MNE raises
        subject_effects = []
        if records:
            top = records[0]
            subject_effects, courses = _subject_effects(a_list, b_list, subs, top, clusters[top["index"]], len(times))
            _write_subject_effects(subject_effects, out_dir / "cluster_subjects.tsv", gsettings["method"])
        if save_plots and records:
            top = records[0]
            try:
                if stc_summary is not None:
                    # Signed duration per vertex: sign(t) x tstep summed over the
                    # (time, vertex) points of every significant cluster, computed
                    # here (summarize_clusters_stc changed its unit from ms to s
                    # across MNE releases) and shown on a diverging scale: red a > b,
                    # blue a < b.
                    signed = np.zeros(X.shape[2])
                    for rec in records:
                        if rec["significant"]:
                            t_idx, s_idx = clusters[rec["index"]]
                            np.add.at(signed, s_idx, np.sign(T_obs[t_idx, s_idx]) * float(tstep))
                    duration_stc = mne.SourceEstimate(signed[:, None], vertices=stc_summary.vertices, tmin=0, tstep=1,
                                                      subject=gsettings["morph_to"])
                    lim = float(np.abs(signed).max()) or float(tstep)
                    fig = stc_brain_views(duration_stc, gsettings["morph_to"], template_dir, initial_time=0.0, colormap="mne",
                                          clim=dict(kind="value", pos_lims=[tstep * 0.5, lim / 2, lim]), time_label=None,
                                          title=f"{contrast['name']} (source): significant clusters (p < {settings['cluster_alpha']}), "
                                                f"signed duration (s): red a > b, blue a < b")
                    figures["map"] = str(save_figure(fig, out_dir / "figures" / "cluster_map.png", dpi=80))
                else:
                    t_index = int(np.argmin(np.abs(times - top["peak_time"])))
                    t_stc = mne.SourceEstimate(np.zeros((len(location_names), 1)), vertices=vertices if settings["hemi"] == "both"
                                               else ([vertices[0], np.array([], int)] if settings["hemi"] == "lh"
                                                     else [np.array([], int), vertices[1]]),
                                               tmin=0, tstep=1, subject=gsettings["morph_to"])
                    t_stc.data[:, 0] = T_obs[t_index]
                    lim = float(np.max(np.abs(T_obs[t_index]))) or 1.0
                    fig = stc_brain_views(t_stc, gsettings["morph_to"], template_dir, initial_time=0.0, colormap="mne",
                                          clim=dict(kind="value", pos_lims=[lim * 0.3, lim * 0.6, lim]), time_label=None,
                                          title=f"{contrast['name']} (source): t at {top['peak_time'] * 1000:.0f} ms "
                                                f"(no cluster below alpha; largest p = {top['p']:.3f})")
                    figures["map"] = str(save_figure(fig, out_dir / "figures" / "cluster_map.png", dpi=80))
                s_idx = np.unique(clusters[top["index"]][1])
                figures["time_course"] = str(_time_course_figure(
                    times, [a_[s_idx].mean(0) for a_ in a_list], [b_[s_idx].mean(0) for b_ in b_list], top,
                    (" + ".join(contrast["a"]), " + ".join(contrast["b"])), out_dir / "figures" / "cluster_time_course.png",
                    f"{contrast['name']} (source): mean over the {len(s_idx)} vertices of the largest cluster "
                    f"({top['peak_label'] or 'n/a'})", gsettings["method"]))
                figures["subjects"] = str(_subject_figure(
                    times, courses, subject_effects, top, out_dir / "figures" / "cluster_subjects.png",
                    f"{contrast['name']} (source): individual subjects on the largest cluster "
                    f"({len(s_idx)} vertices, {top['peak_label'] or 'n/a'}, p = {top['p']:.3f})", gsettings["method"]))
            except Exception as exc:
                figures["error"] = f"{type(exc).__name__}: {exc}"
                print(f"  figure skipped ({figures['error']})")
        write_json(out_dir / "clusters.json", {
            "stage": STAGE_CLUSTER, "timestamp": now_iso(), "level": "source", "contrast": contrast, "subjects": subs,
            "settings": settings, "threshold_t": threshold, "times": times, "n_vertices": int(X.shape[2]),
            "n_excluded_vertices": len(spatial_exclude or []), "clusters": records, "subject_effects": subject_effects,
            "subject_effects_unit": gsettings["method"], "figures": figures, "mne_version": mne.__version__,
        })
        _finish_row(row, records, settings, {
            "n_times": len(times), "n_locations": int(X.shape[2]), "sfreq": round(1.0 / tstep, 3), "tmin": round(float(times[0]), 4),
            "tmax": round(float(times[-1]), 4), "threshold_t": round(threshold, 3), "figure": figures.get("map", ""),
            "n_subjects_same_sign": _same_sign_text(subject_effects),
        }, H0=H0)
        print(f"  {contrast['name']} (source): {len(subs)} subjects, {len(records)} clusters, "
              f"{row['n_significant']} significant (min p {row['min_p'] if records else 'n/a'})")
    except Exception as exc:
        row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
        print(f"  {contrast['name']} (source): FAILED {row['message']}")
    return row


if __name__ == "__main__":
    main()
