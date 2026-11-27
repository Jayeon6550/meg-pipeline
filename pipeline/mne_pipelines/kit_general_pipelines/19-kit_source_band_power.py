# 19-kit_source_band_power.py
# Stage 19: band-limited power in source space, for oscillatory activity that is
# not phase-locked to the event (alpha before an expected stimulus, beta around
# a movement) and therefore averages out of the evoked estimates of stage 18.
#
# Stage 18 localises the *average* response. An oscillation whose phase differs
# from trial to trial is lost in that average; its power is not. Here the power
# is computed trial by trial in source space and then averaged.
#
# Per recording (stage-10 epochs + the stage-18 inverse operator of that recording):
#   1. Power over time per condition and band
#      (``mne.minimum_norm.source_band_induced_power``): every epoch is
#      decomposed with Morlet wavelets at the frequencies of the band
#      (``freq_step_hz`` apart, ``n_cycles`` cycles), projected through the
#      inverse operator (``method`` of stage 18, ``lambda2 = 1 / snr**2`` with
#      the single-trial ``snr`` of this stage), and the power of the three
#      source orientations is summed, then averaged over frequencies and
#      trials. ``subtract_evoked: true`` removes the average response from
#      every trial first (induced power only). The estimate is morphed to
#      fsaverage as in stage 18.
#   2. Trial-by-trial power of two regions of interest, one per hemisphere
#      (``lateralisation.labels``: parcellation labels merged per hemisphere, in
#      the anatomy of the subject), in one time window
#      (``mne.minimum_norm.compute_source_psd_epochs``: multitaper spectrum of
#      the cropped epochs, averaged over the band and the vertices of the
#      region). From them the lateralisation index of every trial,
#      LI = (R - L) / (R + L).
# Per subject:
#   3. The recordings are averaged with nave weights (as stages 21 and 24 do
#      for the evoked estimates). Each condition is expressed as the percent
#      change from its ``baseline.window``; each contrast ``a`` minus ``b`` as
#      the modulation index 100 * (a - b) / (a + b) of the power itself, which
#      needs no baseline.
#   4. Region time courses (percent change per hemisphere, and LI over time)
#      and, per contrast, the comparison of the trial-wise LI of ``a`` and
#      ``b`` (Welch t-test, permutation test, Cohen's d) over all recordings,
#      and of the log power of each region on its own.
#   5. Movies of the maps of step 3, rendered by the functions of stage 24
#      (``source.movies`` settings; a diverging colour scale, the maps being
#      signed).
#
# Outputs, under derivatives/19-kit_source_band_power/sub-<label>/:
#   <recording>_cond-<name>_band-<band>_desc-<method>power_space-fsaverage-{lh,rh}.stc
#   <recording>_band-<band>_desc-<method>power_trials.tsv      (one row per trial: region powers, LI)
#   <recording>_desc-<method>bandpower.json                    (provenance)
#   sub-<label>_cond-<name>_band-<band>_desc-<method>powerchange_space-fsaverage-{lh,rh}.stc
#   sub-<label>_contrast-<name>_band-<band>_desc-<method>powermodulation_space-fsaverage-{lh,rh}.stc
#   sub-<label>_band-<band>_desc-regions.tsv + figures/..._desc-regions.png
#   sub-<label>_contrast-<name>_band-<band>_desc-lateralisation.json
#   <the two kinds of subject maps>_frames/, _slider.html, _movie.mp4|gif, _desc-peakframe.png
#   source_band_power_summary.csv   (one row per subject, band and condition or contrast)
#
# Settings: source.band_power (see pipeline_config_files/config_template.yml).
# Runs after stage 18. It adds outputs of its own and changes nothing of the
# other stages; the group stages (21, 22) work on the evoked estimates only.

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import numpy as np

import mne
from mne.minimum_norm import compute_source_psd_epochs, read_inverse_operator, source_band_induced_power

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report  # noqa: E402
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (  # noqa: E402
    FSAVERAGE,
    STAGE_FORWARD,
    STAGE_INVERSE,
    ConditionCatalog,
    contrasts_from_config,
    load_config,
    morph_subjects_dir,
    natural_key,
    now_iso,
    read_json,
    read_stc,
    recording_key,
    resolve_bids_root,
    save_figure,
    select_subjects,
    snapshot_config,
    stage6_recordings,
    stage6_subjects,
    stage_root,
    template_subjects_dir,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (  # noqa: E402
    file_identity,
    identities_match,
    load_summary_rows,
    merge_summary_rows,
    parse_bids_entities_from_name,
)

STAGE_BAND_POWER = "19-kit_source_band_power"
BAND_POWER_VERSION = 1
SUMMARY_COLUMNS = [
    "timestamp", "subject", "band", "kind", "name", "definition", "status", "message", "method", "snr", "n_recordings",
    "n_trials", "tmin", "tmax", "peak_time_s", "peak_hemi", "peak_value", "unit", "stc",
    "li_window", "li_a", "li_b", "li_diff_a_minus_b", "li_cohen_d", "li_t", "li_p", "li_p_perm", "li_n_a", "li_n_b",
    "regions_tsv", "regions_figure", "html", "mp4", "gif", "peak_frame", "mne_version",
]


# -------------------------------
# Settings
# -------------------------------
def _settings(cfg) -> dict:
    source = cfg.get("source") or {}
    bp = source.get("band_power") or {}
    inv = source.get("inverse") or {}
    bands = bp.get("bands") or {"alpha": [8.0, 14.0]}
    if not isinstance(bands, dict) or not bands:
        raise ValueError("source.band_power.bands must be a mapping such as {alpha: [8, 14]}")
    bands = {str(name): [float(lims[0]), float(lims[1])] for name, lims in bands.items()}
    for name, (lo, hi) in bands.items():
        if not name.isalnum():
            raise ValueError(f"source.band_power.bands: '{name}' must be letters and digits only (it enters file names)")
        if hi <= lo:
            raise ValueError(f"source.band_power.bands.{name}: fmax must be above fmin")
    baseline = bp.get("baseline") or {}
    window = baseline.get("window")
    lat = bp.get("lateralisation") or {}
    lat_labels = [str(n) for n in (lat.get("labels") or ["lateraloccipital", "cuneus", "pericalcarine", "lingual"])]
    lat_window = lat.get("window")
    return {
        "enabled": truthy(bp.get("enabled", True), True),
        "conditions": list(bp.get("conditions") or []),
        "contrasts": bp.get("contrasts"),
        "bands": bands,
        "freq_step_hz": float(bp.get("freq_step_hz", 1.0)),
        "n_cycles": float(bp.get("n_cycles", 4.0)),
        "snr": float(bp.get("snr", 1.0)),
        "decim": max(1, int(bp.get("decim", 20))),
        "subtract_evoked": truthy(bp.get("subtract_evoked", False), False),
        "crop_edges_s": float(bp.get("crop_edges_s", 0.1)),
        "baseline_window": None if window in (None, "", []) else [float(window[0]), float(window[1])],
        "min_nave": int(bp.get("min_nave", inv.get("min_nave", 1)) or 1),
        "lat_enabled": truthy(lat.get("enabled", True), True),
        "lat_labels": lat_labels,
        "lat_window": None if lat_window in (None, "", []) else [float(lat_window[0]), float(lat_window[1])],
        "lat_permutations": int(lat.get("n_permutations", 5000)),
        "lat_seed": int(lat.get("seed", 97)),
        "movies": truthy(bp.get("movies", True), True),
        "save_plots": truthy(bp.get("save_plots", True), True),
        "n_jobs": int(bp.get("n_jobs", 1)),
        # from stage 18: the inverse operator used and the morph target
        "method": str(inv.get("method", "dSPM")),
        "parc": str((inv.get("labels") or {}).get("parc", "aparc")),
        "morph_to": str((inv.get("morph") or {}).get("subject_to", FSAVERAGE)),
        "morph_spacing": int((inv.get("morph") or {}).get("spacing", 4)),
    }


def _movie_stage():
    """The module of stage 24 (its file name starts with a digit, so it is loaded by path)."""
    path = Path(__file__).resolve().parent / "24-kit_source_movie.py"
    spec = importlib.util.spec_from_file_location("kit_source_movie_stage19", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -------------------------------
# Inputs: stage-18 inverse operators and the anatomy they were built on
# -------------------------------
def _inverses_for_subject(bids_root: Path, subject: str, method: str) -> dict[tuple, dict]:
    """Per recording key: the stage-18 inverse operator, with the anatomy of its stage-17 forward."""
    anatomy = {}
    for row in load_summary_rows(stage_root(bids_root, STAGE_FORWARD, create=False) / "forward_summary.csv"):
        if str(row.get("subject", "")) != subject or row.get("status") not in ("created", "skipped_existing_output"):
            continue
        fwd = Path(row.get("fwd_fif") or "")
        if fwd.is_file():
            anatomy[recording_key(parse_bids_entities_from_name(fwd))] = {
                "mri_subject": str(row.get("mri_subject") or ""), "subjects_dir": str(row.get("subjects_dir") or "")}
    out = {}
    sub_dir = stage_root(bids_root, STAGE_INVERSE, create=False) / f"sub-{subject}"
    for record_path in sorted(sub_dir.glob(f"*_desc-{method}_inverse.json")):
        record = read_json(record_path) or {}
        inv_path = Path(str(record.get("inverse_operator") or ""))
        key = recording_key(record.get("entities") or parse_bids_entities_from_name(record_path))
        if not inv_path.is_file() or key not in anatomy:
            continue
        mri_subject = anatomy[key]["mri_subject"] or str((record.get("coreg") or {}).get("mri_subject") or "")
        out[key] = {"inv_path": inv_path, "mri_subject": mri_subject, "subjects_dir": Path(anatomy[key]["subjects_dir"])}
    return out


def _region_labels(mri_subject: str, subjects_dir: Path, settings: dict):
    """(left label, right label): the parcellation labels of ``lateralisation.labels`` merged per hemisphere."""
    merged = []
    for hemi in ("lh", "rh"):
        labels = mne.read_labels_from_annot(mri_subject, settings["parc"], hemi=hemi, subjects_dir=str(subjects_dir),
                                            verbose=False)
        by_name = {lab.name: lab for lab in labels}
        missing = [n for n in settings["lat_labels"] if f"{n}-{hemi}" not in by_name]
        if missing:
            raise ValueError(f"source.band_power.lateralisation.labels not in {settings['parc']} of {mri_subject}: {missing}")
        label = by_name[f"{settings['lat_labels'][0]}-{hemi}"]
        for name in settings["lat_labels"][1:]:
            label = label + by_name[f"{name}-{hemi}"]
        merged.append(label)
    return merged[0], merged[1]


def _compare(a: np.ndarray, b: np.ndarray, n_perm: int, seed: int) -> dict:
    """a minus b over trials: Welch t-test, permutation test of the difference of means, Cohen's d."""
    from scipy import stats
    diff = float(a.mean() - b.mean())
    pooled = float(np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2.0))
    t, p = stats.ttest_ind(a, b, equal_var=False)
    rng = np.random.default_rng(seed)
    both, n_a = np.r_[a, b], len(a)
    perm = np.empty(n_perm)
    for k in range(n_perm):
        z = rng.permutation(both)
        perm[k] = z[:n_a].mean() - z[n_a:].mean()
    return {"li_a": float(a.mean()), "li_b": float(b.mean()), "li_diff_a_minus_b": diff,
            "li_cohen_d": diff / pooled if pooled > 0 else float("nan"), "li_t": float(t), "li_p": float(p),
            "li_p_perm": float((np.sum(np.abs(perm) >= abs(diff)) + 1) / (n_perm + 1)),
            "li_n_a": int(len(a)), "li_n_b": int(len(b))}


def _weighted_stc(entries: list[dict]) -> mne.SourceEstimate:
    """The recordings' estimates of one condition averaged with nave weights (common time window)."""
    stcs = [read_stc(e["stc"]) for e in entries]
    tmin, tmax = max(float(s.tmin) for s in stcs), min(float(s.times[-1]) for s in stcs)
    stcs = [s.crop(tmin, tmax, include_tmax=True) for s in stcs]
    n = min(s.data.shape[1] for s in stcs)
    weights = np.array([max(float(e["nave"]), 1.0) for e in entries])
    data = np.tensordot(weights / weights.sum(), np.stack([s.data[:, :n] for s in stcs]), axes=1)
    first = stcs[0]
    return mne.SourceEstimate(data, vertices=first.vertices, tmin=first.tmin, tstep=first.tstep, subject=first.subject)


def _peak(stc: mne.SourceEstimate) -> dict:
    vertex, time_index = stc.get_peak(vert_as_index=True, time_as_index=True, mode="abs")
    return {"peak_time_s": round(float(stc.times[time_index]), 4),
            "peak_hemi": "lh" if vertex < len(stc.vertices[0]) else "rh",
            "peak_value": round(float(stc.data[vertex, time_index]), 4)}


def _regions_figure(times, courses: dict, li: dict, window, path: Path, title: str):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(15, 3.8))
    colours = ["#2a78d6", "#d64a3a", "#3a9d5d", "#8a5fbf", "#c98a1b", "#555555"]
    for ax, hemi, name in zip(axes[:2], ("lh", "rh"), ("Left", "Right")):
        for k, (cond, by_hemi) in enumerate(courses.items()):
            ax.plot(times, by_hemi[hemi], color=colours[k % len(colours)], label=cond)
        ax.set(title=f"{name} region: power", xlabel="Time (s)", ylabel="% change from baseline")
    for k, (cond, values) in enumerate(li.items()):
        axes[2].plot(times, values, color=colours[k % len(colours)], label=cond)
    axes[2].set(title="Lateralisation index (R - L) / (R + L)", xlabel="Time (s)")
    for ax in axes:
        ax.axvline(0, color="k", lw=0.6)
        if window:
            ax.axvspan(window[0], window[1], color="0.9", zorder=0)
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3)
    fig.suptitle(title, fontsize=10)
    return save_figure(fig, path)


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 19: band-limited power in source space (per condition, contrasts, lateralisation).")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--overwrite", action="store_true", help="Recompute recordings whose inputs are unchanged, and re-render the movies.")
    parser.add_argument("--no-plots", action="store_true")
    parser.add_argument("--no-movies", action="store_true", help="Maps, tables and figures only.")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = _settings(cfg)
    if not settings["enabled"]:
        print("source.band_power.enabled is false; nothing to do.")
        return
    use_agg()
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_BAND_POWER)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    make_movies = settings["movies"] and not args.no_movies
    method, lambda2 = settings["method"], 1.0 / settings["snr"] ** 2
    template_dir = template_subjects_dir(cfg, bids_root)
    wanted = set(catalog.expand(settings["conditions"])) if settings["conditions"] else None
    subjects = select_subjects(cfg, stage6_subjects(bids_root))
    print(f"Subjects to process ({len(subjects)}): {subjects}")
    print(f"Bands {settings['bands']} (step {settings['freq_step_hz']} Hz, {settings['n_cycles']} cycles); inverse {method}, "
          f"single-trial snr {settings['snr']}; baseline {settings['baseline_window']}; "
          f"regions {settings['lat_labels']} in {settings['lat_window']}")
    fs_labels = {}
    for hemi in ("lh", "rh"):
        by_name = {lab.name: lab for lab in mne.read_labels_from_annot(settings["morph_to"], settings["parc"], hemi=hemi,
                                                                       subjects_dir=str(template_dir), verbose=False)}
        label = by_name[f"{settings['lat_labels'][0]}-{hemi}"]
        for name in settings["lat_labels"][1:]:
            label = label + by_name[f"{name}-{hemi}"]
        fs_labels[hemi] = label

    movie_stage = movie_settings = None
    if make_movies:
        movie_stage = _movie_stage()
        movie_settings = dict(movie_stage.movie_settings(cfg), colormap="mne", diverging=True)

    rows = []
    for subject in subjects:
        print(f"\nsub-{subject}")
        sub_dir = out_root / f"sub-{subject}"
        inverses = _inverses_for_subject(bids_root, subject, method)
        recordings = stage6_recordings(bids_root, cfg, subject)
        base_row = {"timestamp": now_iso(), "subject": subject, "method": method, "snr": settings["snr"],
                    "mne_version": mne.__version__, "status": "incomplete", "message": ""}
        if not inverses:
            rows.append({**base_row, "status": "missing_inverse",
                         "message": "no stage-18 inverse operator for this subject; run 18-kit_inverse_solution.py"})
            print("  no stage-18 inverse operator; skipped")
            continue
        # ---- per recording: power maps and trial-wise region power
        per_condition: dict[tuple, list] = {}      # (band, condition) -> [{"stc", "nave"}]
        trial_tables: dict[str, list] = {}         # band -> [rows]
        codes = {}
        for rec in recordings:
            anat = inverses.get(rec["key"])
            if anat is None:
                print(f"  {rec['stem']}: no stage-18 inverse operator; skipped")
                continue
            names = {code: catalog.name(code, rec) for code in rec["conditions"]}
            todo = {code: name for code, name in names.items()
                    if (wanted is None or name in wanted) and Path(rec["conditions"][code]["epochs_fif"]).is_file()
                    and rec["conditions"][code]["n_epochs"] >= settings["min_nave"]}
            if not todo:
                continue
            codes.update({name: code for code, name in todo.items()})
            record_path = sub_dir / f"{rec['stem']}_desc-{method}bandpower.json"
            inputs = {"inverse": file_identity(anat["inv_path"]),
                      "epochs": {code: file_identity(rec["conditions"][code]["epochs_fif"]) for code in todo},
                      "names": todo, "version": BAND_POWER_VERSION,
                      "settings": {k: settings[k] for k in ("bands", "freq_step_hz", "n_cycles", "snr", "decim", "subtract_evoked",
                                                             "crop_edges_s", "lat_enabled", "lat_labels", "lat_window", "parc",
                                                             "method", "morph_to", "morph_spacing")}}
            saved = read_json(record_path) or {}
            present = all(Path(str(c.get("stc")) + "-lh.stc").is_file() for c in saved.get("conditions", [])) and \
                all(Path(str(p)).is_file() for p in (saved.get("trials_tsv") or {}).values())
            if not args.overwrite and saved.get("conditions") and present and identities_match(saved.get("inputs"), inputs):
                print(f"  {rec['stem']}: up to date ({len(saved['conditions'])} maps)")
            else:
                try:
                    saved = _process_recording(rec, anat, todo, settings, lambda2, sub_dir, template_dir, out_root)
                    saved["inputs"] = inputs
                    write_json(record_path, saved)
                except Exception as exc:  # noqa: BLE001
                    rows.append({**base_row, "kind": "recording", "name": rec["stem"], "status": "failed",
                                 "message": f"{type(exc).__name__}: {exc}"})
                    print(f"  {rec['stem']}: FAILED {type(exc).__name__}: {exc}")
                    continue
            for cond in saved.get("conditions", []):
                per_condition.setdefault((cond["band"], cond["condition"]), []).append({"stc": cond["stc"], "nave": cond["nave"]})
            for band, tsv in (saved.get("trials_tsv") or {}).items():
                import pandas as pd
                trial_tables.setdefault(band, []).append(pd.read_csv(tsv, sep="\t"))

        # ---- per subject: percent change, contrasts, regions, lateralisation, movies
        for band in settings["bands"]:
            names = sorted({cond for (b, cond) in per_condition if b == band}, key=natural_key)
            if not names:
                continue
            power = {name: _weighted_stc(per_condition[(band, name)]) for name in names}
            n_trials = {name: int(sum(e["nave"] for e in per_condition[(band, name)])) for name in names}
            maps = {}
            for name in names:
                stc = power[name]
                row = {**base_row, "band": band, "kind": "condition", "name": name, "definition": f"code {codes.get(name, '')}",
                       "n_recordings": len(per_condition[(band, name)]), "n_trials": n_trials[name]}
                window = settings["baseline_window"]
                if window is None:
                    rows.append({**row, "status": "no_baseline", "message": "source.band_power.baseline.window is not set: "
                                 "no percent-change map for the conditions (contrasts do not need one)"})
                    continue
                sel = (stc.times >= window[0] - 1e-9) & (stc.times <= window[1] + 1e-9)
                if not sel.any():
                    rows.append({**row, "status": "baseline_outside_estimate",
                                 "message": f"baseline {window} is outside the estimate ({stc.tmin:.2f} to {stc.times[-1]:.2f} s)"})
                    continue
                ref = stc.data[:, sel].mean(axis=1, keepdims=True)
                change = stc.copy()
                change.data = 100.0 * (stc.data / ref - 1.0)
                base = sub_dir / f"sub-{subject}_cond-{name}_band-{band}_desc-{method}powerchange_space-{settings['morph_to']}"
                change.save(str(base), ftype="stc", overwrite=True, verbose=False)
                maps[("condition", name)] = (change, base, row | {"unit": "% change from baseline", "stc": str(base),
                                                                 "tmin": round(float(change.tmin), 4),
                                                                 "tmax": round(float(change.times[-1]), 4), **_peak(change)},
                                             [Path(e["stc"] + f"-{h}.stc") for e in per_condition[(band, name)] for h in ("lh", "rh")])
            contrasts = contrasts_from_config(cfg, catalog, names, settings["contrasts"])
            trials = None
            if trial_tables.get(band):
                import pandas as pd
                trials = pd.concat(trial_tables[band], ignore_index=True)
            for contrast in contrasts:
                a, b = [n for n in contrast["a"] if n in power], [n for n in contrast["b"] if n in power]
                if not a or not b:
                    continue
                definition = f"{'+'.join(a)} minus {'+'.join(b)}"
                row = {**base_row, "band": band, "kind": "contrast", "name": contrast["name"], "definition": definition,
                       "n_recordings": min(len(per_condition[(band, n)]) for n in a + b),
                       "n_trials": int(sum(n_trials[n] for n in a + b))}
                pa = np.mean([power[n].data for n in a], axis=0)
                pb = np.mean([power[n].data for n in b], axis=0)
                first = power[a[0]]
                mod = mne.SourceEstimate(100.0 * (pa - pb) / (pa + pb), vertices=first.vertices, tmin=first.tmin,
                                         tstep=first.tstep, subject=first.subject)
                base = sub_dir / f"sub-{subject}_contrast-{contrast['name']}_band-{band}_desc-{method}powermodulation_space-{settings['morph_to']}"
                mod.save(str(base), ftype="stc", overwrite=True, verbose=False)
                row.update({"unit": "100 (a - b) / (a + b)", "stc": str(base), "tmin": round(float(mod.tmin), 4),
                            "tmax": round(float(mod.times[-1]), 4), **_peak(mod)})
                if trials is not None and settings["lat_window"]:
                    la = trials.loc[trials.condition.isin(a), "li"].to_numpy(float)
                    lb = trials.loc[trials.condition.isin(b), "li"].to_numpy(float)
                    if len(la) > 2 and len(lb) > 2:
                        stats = _compare(la, lb, settings["lat_permutations"], settings["lat_seed"])
                        row.update({k: v for k, v in stats.items() if k.startswith("li_")}, li_window=str(settings["lat_window"]))
                        # the same comparison for each region on its own (log power): which hemisphere carries the difference
                        from scipy import stats as _st
                        for hemi in ("lh", "rh"):
                            xa = np.log(trials.loc[trials.condition.isin(a), f"power_{hemi}"].to_numpy(float))
                            xb = np.log(trials.loc[trials.condition.isin(b), f"power_{hemi}"].to_numpy(float))
                            t_h, p_h = _st.ttest_ind(xa, xb, equal_var=False)
                            stats[f"power_{hemi}_a_over_b_pct"] = float(100.0 * (np.exp(xa.mean() - xb.mean()) - 1.0))
                            stats[f"power_{hemi}_t"], stats[f"power_{hemi}_p"] = float(t_h), float(p_h)
                        write_json(sub_dir / f"sub-{subject}_contrast-{contrast['name']}_band-{band}_desc-lateralisation.json",
                                   {"subject": subject, "band": band, "contrast": contrast["name"], "a": a, "b": b,
                                    "definition": "LI = (R - L) / (R + L) of the trial-wise power of the two regions; a minus b",
                                    "regions": settings["lat_labels"], "window": settings["lat_window"], **stats,
                                    "timestamp": now_iso()})
                        print(f"  {band} {contrast['name']}: LI {stats['li_a']:+.4f} ({'+'.join(a)}) vs {stats['li_b']:+.4f} ({'+'.join(b)}), "
                              f"difference {stats['li_diff_a_minus_b']:+.4f}, d = {stats['li_cohen_d']:+.3f}, "
                              f"p = {stats['li_p']:.3f} (permutation {stats['li_p_perm']:.3f}), n = {stats['li_n_a']} + {stats['li_n_b']}")
                        print(f"    region power, a over b: left {stats['power_lh_a_over_b_pct']:+.1f} % (p = {stats['power_lh_p']:.3f}), "
                              f"right {stats['power_rh_a_over_b_pct']:+.1f} % (p = {stats['power_rh_p']:.3f})")
                sources = [Path(e["stc"] + f"-{h}.stc") for n in a + b for e in per_condition[(band, n)] for h in ("lh", "rh")]
                maps[("contrast", contrast["name"])] = (mod, base, row, sources)
            # region time courses (on the fsaverage maps of the power itself)
            regions_tsv = regions_fig = ""
            try:
                times = next(iter(power.values())).times
                courses, li, columns, table = {}, {}, ["time"], [times]
                for name in names:
                    raw = {h: power[name].in_label(fs_labels[h]).data.mean(axis=0) for h in ("lh", "rh")}
                    window = settings["baseline_window"]
                    if window is not None:
                        sel = (times >= window[0] - 1e-9) & (times <= window[1] + 1e-9)
                        courses[name] = {h: 100.0 * (raw[h] / raw[h][sel].mean() - 1.0) for h in raw} if sel.any() else None
                    li[name] = (raw["rh"] - raw["lh"]) / (raw["rh"] + raw["lh"])
                    columns += [f"{name}_power_lh", f"{name}_power_rh", f"{name}_li"]
                    table += [raw["lh"], raw["rh"], li[name]]
                tsv = sub_dir / f"sub-{subject}_band-{band}_desc-regions.tsv"
                np.savetxt(str(tsv), np.column_stack(table), delimiter="\t", header="\t".join(columns), comments="", fmt="%.6g")
                regions_tsv = str(tsv)
                courses = {k: v for k, v in courses.items() if v is not None}
                if save_plots and courses:
                    regions_fig = str(_regions_figure(
                        times, courses, li, settings["lat_window"], sub_dir / "figures" / f"sub-{subject}_band-{band}_desc-regions.png",
                        f"sub-{subject}: {band} power ({settings['bands'][band][0]:g}-{settings['bands'][band][1]:g} Hz) in the regions "
                        f"{'+'.join(settings['lat_labels'])} ({method}, fsaverage)"))
            except Exception as exc:  # noqa: BLE001
                print(f"  {band}: region time courses skipped ({type(exc).__name__}: {exc})")
            for (kind, name), (stc, base, row, sources) in maps.items():
                row = {**row, "status": "created", "regions_tsv": regions_tsv, "regions_figure": regions_fig}
                if make_movies:
                    try:
                        label = (f"sub-{subject} {band} power, {name}"
                                 + (" (% change from baseline" if kind == "condition" else " (modulation index 100 (a - b) / (a + b)")
                                 + f"; {row.get('n_trials', '')} trials)")
                        movie = movie_stage._make_movie(stc, base, label, movie_settings, template_dir,
                                                        f"{band} power", args.overwrite, sources)
                        row.update({k: movie.get(k, "") for k in ("html", "mp4", "gif", "peak_frame")})
                        if movie.get("message"):
                            row["message"] = movie["message"]
                    except Exception as exc:  # noqa: BLE001
                        row["message"] = f"movie not rendered: {type(exc).__name__}: {exc}"
                        print(f"  {band} {name}: movie FAILED {type(exc).__name__}: {exc}")
                rows.append(row)
                print(f"  {band} {kind} {name}: peak {row.get('peak_value')} at {row.get('peak_time_s')} s ({row.get('peak_hemi')})")

    summary = out_root / "source_band_power_summary.csv"
    merged = merge_summary_rows(summary, rows, ("subject", "band", "kind", "name"), SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    try:
        render_pipeline_report(cfg, config_path, Path(__file__).stem)
    except Exception as exc:  # noqa: BLE001  (the report has no section for this stage yet)
        print(f"Report not refreshed ({type(exc).__name__}: {exc})")


def _process_recording(rec, anat, todo, settings, lambda2, sub_dir: Path, template_dir: Path, out_root: Path) -> dict:
    """Power maps (morphed) per condition and band, and the trial-wise region powers, of one recording."""
    import pandas as pd
    method = settings["method"]
    inv = read_inverse_operator(str(anat["inv_path"]), verbose=False)
    morph_dir = morph_subjects_dir(anat["mri_subject"], anat["subjects_dir"], settings["morph_to"], template_dir,
                                   stage_root(out_root.parent.parent, STAGE_INVERSE, create=False) / "subjects")
    morph = mne.compute_source_morph(inv["src"], subject_from=anat["mri_subject"], subject_to=settings["morph_to"],
                                     subjects_dir=str(morph_dir), spacing=settings["morph_spacing"], verbose=False)
    regions = None
    if settings["lat_enabled"] and settings["lat_window"]:
        try:
            regions = _region_labels(anat["mri_subject"], anat["subjects_dir"], settings)
        except Exception as exc:  # noqa: BLE001
            print(f"  {rec['stem']}: no trial-wise region power ({type(exc).__name__}: {exc})")
    sub_dir.mkdir(parents=True, exist_ok=True)
    conditions, trial_rows = [], {band: [] for band in settings["bands"]}
    for code, name in sorted(todo.items(), key=lambda kv: natural_key(kv[0])):
        epochs = mne.read_epochs(str(rec["conditions"][code]["epochs_fif"]), preload=True, verbose=False)
        if settings["subtract_evoked"]:
            epochs.subtract_evoked()
        stcs = source_band_induced_power(epochs, inv, settings["bands"], lambda2=lambda2, method=method, nave=1,
                                         n_cycles=settings["n_cycles"], df=settings["freq_step_hz"], decim=settings["decim"],
                                         baseline=None, pca=True, n_jobs=settings["n_jobs"], verbose=False)
        for band, stc in stcs.items():
            edge = settings["crop_edges_s"]
            if edge > 0 and stc.times[-1] - stc.tmin > 2 * edge + 4 * stc.tstep:
                stc.crop(stc.tmin + edge, stc.times[-1] - edge, include_tmax=True)
            stc_fs = morph.apply(stc)
            base = sub_dir / f"{rec['stem']}_cond-{name}_band-{band}_desc-{method}power_space-{settings['morph_to']}"
            stc_fs.save(str(base), ftype="stc", overwrite=True, verbose=False)
            conditions.append({"condition": name, "code": code, "band": band, "nave": int(len(epochs)), "stc": str(base),
                               "tmin": round(float(stc_fs.tmin), 4), "tmax": round(float(stc_fs.times[-1]), 4)})
        if regions is not None:
            lo, hi = max(settings["lat_window"][0], float(epochs.tmin)), min(settings["lat_window"][1], float(epochs.tmax))
            if hi > lo:
                cropped = epochs.copy().crop(lo, hi, include_tmax=True)
                for band, (fmin, fmax) in settings["bands"].items():
                    import warnings
                    with warnings.catch_warnings():
                        # a window of a few hundred ms leaves one taper: MNE says so for every call
                        warnings.filterwarnings("ignore", message=".*low_bias.*")
                        left, right = [np.array([s.data.mean() for s in compute_source_psd_epochs(
                            cropped, inv, lambda2=lambda2, method=method, fmin=fmin, fmax=fmax, label=label, nave=1,
                            return_generator=False, verbose=False)]) for label in regions]
                    for k, (pl, pr) in enumerate(zip(left, right)):
                        trial_rows[band].append({"recording": rec["stem"], "condition": name, "code": code,
                                                 "epoch": int(epochs.selection[k]), "power_lh": pl, "power_rh": pr,
                                                 "li": (pr - pl) / (pr + pl)})
        print(f"    {rec['stem']} {name}: {len(epochs)} trials")
    trials_tsv = {}
    for band, table in trial_rows.items():
        if table:
            path = sub_dir / f"{rec['stem']}_band-{band}_desc-{method}power_trials.tsv"
            pd.DataFrame(table).to_csv(path, sep="\t", index=False, float_format="%.6g")
            trials_tsv[band] = str(path)
    return {"stage": STAGE_BAND_POWER, "timestamp": now_iso(), "recording": rec["stem"],
            "inverse_operator": str(anat["inv_path"]), "mri_subject": anat["mri_subject"], "lambda2": lambda2,
            "conditions": conditions, "trials_tsv": trials_tsv, "mne_version": mne.__version__}


if __name__ == "__main__":
    main()
