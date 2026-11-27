# 21-kit_group_source.py
# Stage 21: group-level source estimates: one estimate per subject and
# condition, grand averages, contrasts and ROI time courses with their
# between-subject spread.
#
# Input: the stage-18 source estimates on fsaverage (one per recording and
# condition) and their ROI time courses. A subject whose condition was
# recorded more than once (two splits of the same task) contributes the
# nave-weighted average of its recordings' estimates, so every subject
# counts once. Conditions and contrasts are named in ``events.conditions``
# and ``source.group.contrasts`` (names, codes or factor selectors such as
# ``{condition: phrase}``, which selects every condition with that level).
#
# Outputs, under derivatives/21-kit_group_source/:
#   subjects_manifest.json          per subject and condition: the recordings,
#                                   their nave and STC files (for the reader; stages 22 and 23
#                                   read inverse_summary.csv themselves)
#   group/cond-<name>_desc-<method>_space-fsaverage-{lh,rh}.stc   grand averages
#   group/contrast-<name>_desc-<method>_space-fsaverage-{lh,rh}.stc
#   group/cond-<name>_desc-labels_mean.tsv (+ _sem.tsv)     ROI time courses
#   group/subjects_desc-peaks.tsv  every subject's own peak per condition and contrast
#   group/figures/*.png            brain views at the peak, ROI time courses (group),
#                                  per-subject ROI time courses of each contrast
#   group_source_summary.csv       one row per condition / contrast
#
# Group and individual level: next to every group map the stage keeps the
# individual values that went into it (the per-subject peaks table and, for
# each contrast, the subjects' own ROI time courses in the labels where the
# group effect is largest), so a group average can be read against the
# subjects it summarises. The full individual estimates are stage 18's.

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import mne

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    STAGE_GROUP,
    ConditionCatalog,
    contrasts_from_config,
    group_settings,
    load_config,
    natural_key,
    now_iso,
    plot_time_courses,
    read_json,
    resolve_bids_root,
    save_figure,
    select_subjects,
    select_available_subjects,
    snapshot_config,
    stage10_subject_conditions,
    stage_root,
    stc_brain_views,
    subject_condition_stc,
    subject_label_courses,
    template_subjects_dir,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import merge_summary_rows

SUMMARY_COLUMNS = [
    "timestamp", "kind", "name", "definition", "status", "n_subjects", "subjects", "n_recordings", "nave_total",
    "method", "sfreq", "tmin", "tmax", "peak_time_s", "peak_hemi", "peak_value", "stc", "labels_mean_tsv",
    "figure", "subjects_figure", "message", "mne_version",
]


def _grand_average(subject_stcs: list) -> mne.SourceEstimate:
    data = np.mean([stc.data for stc in subject_stcs], axis=0)
    first = subject_stcs[0]
    return mne.SourceEstimate(data, vertices=first.vertices, tmin=first.tmin, tstep=first.tstep, subject=first.subject)


def _peak(stc, window) -> tuple[float, str, float]:
    """(time, hemisphere, signed value) of the largest |value| inside the peak window.

    The value is the one at the reported time (not the vertex's maximum over
    every sample), and keeps its sign so a contrast says which way it goes.
    """
    tmin_p, tmax_p = max(window[0], stc.tmin), min(window[1], stc.times[-1])
    if tmax_p <= tmin_p:
        tmin_p, tmax_p = stc.tmin, stc.times[-1]
    vertex, time_index = stc.get_peak(tmin=tmin_p, tmax=tmax_p, vert_as_index=True, time_as_index=True, mode="abs")
    hemi = "lh" if vertex < len(stc.vertices[0]) else "rh"
    return float(stc.times[time_index]), hemi, float(stc.data[vertex, time_index])


def _label_mode_problems(per_subject: dict, method: str) -> list[str]:
    """Subjects whose stage-18 ROI courses were extracted with a sign-flipping mode from
    magnitude estimates (records before INVERSE_VERSION 3): their ROI curves are not means."""
    problems = []
    for subject, conditions in per_subject.items():
        for entry in conditions.values():
            for rec in entry["recordings"]:
                stc = Path(str(rec.get("stc") or ""))
                stem = stc.name.split("_cond-")[0]
                record = read_json(stc.parent / f"{stem}_desc-{method}_inverse.json") or {}
                mode = str((record.get("labels") or {}).get("mode") or "")
                settings = ((record.get("inputs") or {}).get("settings") or {})
                signed = bool(settings.get("fixed")) or settings.get("pick_ori") == "normal" or bool(settings.get("signed"))
                if mode in ("mean_flip", "pca_flip") and not signed:
                    problems.append(f"sub-{subject} {stem}")
                break
            break
    return sorted(set(problems))


def _labels_grid(courses: dict, label_names, path, title, unit):
    """One panel per label: group mean per condition (line) and SEM (shade); ``courses``: name -> (times, mean, sem)."""
    import matplotlib.pyplot as plt
    n = len(label_names)
    n_cols = min(3, n)
    n_rows = int(np.ceil(n / n_cols))
    n_cols = 4 if n > 12 else n_cols
    n_rows = int(np.ceil(n / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(4.0 * n_cols, 2.2 * n_rows), squeeze=False, sharex=True)
    for index, (ax, label) in enumerate(zip(axes.ravel(), label_names)):
        for cond, (times, matrix, sem) in courses.items():
            line, = ax.plot(times, matrix[index], lw=1.1, label=cond)
            ax.fill_between(times, matrix[index] - sem[index], matrix[index] + sem[index],
                            color=line.get_color(), alpha=0.18, lw=0)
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


def _subject_labels_figure(times, stack, subs, label_names, label_idx, path, title, unit, window=None):
    """
    Individual view of a contrast: one panel per label (the labels where the
    group effect is largest), every subject's own time course (thin coloured
    line) and the group mean (black). ``stack``: subjects x labels x times.
    """
    import matplotlib.pyplot as plt
    n = len(label_idx)
    n_cols = min(3, n)
    n_rows = int(np.ceil(n / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(4.2 * n_cols, 2.4 * n_rows), squeeze=False, sharex=True)
    cmap = plt.get_cmap("tab10" if len(subs) <= 10 else "tab20")
    for ax, index in zip(axes.ravel(), label_idx):
        for i, sub in enumerate(subs):
            ax.plot(times, stack[i, index], lw=0.7, alpha=0.75, color=cmap(i % cmap.N), label=f"sub-{sub}")
        ax.plot(times, stack[:, index].mean(0), lw=1.8, color="k", label="group mean")
        if window is not None and window[0] < times[-1] and window[1] > times[0]:
            ax.axvspan(max(window[0], times[0]), min(window[1], times[-1]), color="gold", alpha=0.15, lw=0)
        ax.axhline(0, color="k", lw=0.5, ls="--")
        ax.axvline(0, color="k", lw=0.5)
        ax.set_title(label_names[index], fontsize=8)
        ax.tick_params(labelsize=7)
    for ax in axes.ravel()[n:]:
        ax.axis("off")
    handles, labels = axes.ravel()[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=min(7, len(labels)), fontsize=7, frameon=False,
               bbox_to_anchor=(0.5, 0.0))
    fig.supxlabel("Time (s)", fontsize=8, y=0.06)
    fig.supylabel(unit, fontsize=8)
    fig.suptitle(title, fontsize=10)
    fig.tight_layout(rect=(0, 0.07, 1, 0.96))
    return save_figure(fig, path, dpi=80)


def _top_labels(mean_courses, times, window, n_top=6) -> list[int]:
    """Indices of the labels with the largest |group mean| inside the peak window (all time points if it is empty)."""
    sel = (times >= window[0]) & (times <= window[1])
    if not sel.any():
        sel = np.ones(len(times), dtype=bool)
    score = np.abs(mean_courses[:, sel]).max(axis=1)
    return [int(i) for i in np.argsort(score)[::-1][:n_top]]


def _write_subject_peaks(records, path):
    header = "kind\tname\tsubject\tn_recordings\tnave\tpeak_time_s\tpeak_hemi\tpeak_value"
    lines = [header] + ["\t".join(str(rec[k]) for k in header.split("\t")) for rec in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="Stage 21: group averages, contrasts and ROI time courses in source space.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = group_settings(cfg)
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_GROUP)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    group_dir = out_root / "group"
    group_dir.mkdir(parents=True, exist_ok=True)
    template_dir = template_subjects_dir(cfg, bids_root)
    method = settings["method"]

    # ---- Per subject: which recordings carry which condition (nave-weighted later)
    per_subject = stage10_subject_conditions(bids_root, cfg)
    subjects = select_available_subjects(cfg, list(per_subject), "stage-18 estimates")
    per_subject = {sub: per_subject[sub] for sub in subjects}
    print(f"Subjects with stage-18 estimates ({len(subjects)}): {subjects}")
    label_problems = _label_mode_problems(per_subject, method)
    if label_problems:
        print("WARNING: the stage-18 ROI time courses of " + ", ".join(label_problems) + " were extracted with a "
              "sign-flipping mode (mean_flip/pca_flip) from magnitude estimates: they are geometry-dependent "
              "cancellations, not label means. Rerun 18-kit_inverse_solution.py (its records are now version 3) "
              "before using the ROI curves of this stage.")
    manifest = {"stage": STAGE_GROUP, "timestamp": now_iso(), "method": method, "subjects": per_subject,
                "conditions": catalog.entries, "mne_version": mne.__version__}
    write_json(out_root / "subjects_manifest.json", manifest)

    all_conditions = sorted({name for conds in per_subject.values() for name in conds}, key=natural_key)
    wanted = catalog.expand(settings["conditions"]) if settings["conditions"] else all_conditions
    wanted = [name for name in wanted if name in all_conditions]
    contrasts = contrasts_from_config(cfg, catalog, all_conditions)
    print(f"Conditions: {wanted}; contrasts: {[c['name'] for c in contrasts]}")

    rows = []
    label_names = None
    group_courses = {}  # condition -> (times, mean labels x times, sem)
    subject_level = {}  # (subject, condition) -> STC (kept in memory: ico-4 x ~300 samples is small)
    subject_peaks = []  # individual level: every subject's own peak per condition and contrast

    def load_subject_condition(subject, name):
        key = (subject, name)
        if key not in subject_level:
            subject_level[key] = subject_condition_stc(per_subject[subject][name])
        return subject_level[key]

    # ---- Conditions
    for name in wanted:
        subs = [sub for sub in subjects if name in per_subject[sub]]
        definition = f"code {catalog.code(name)}" + (f", {catalog.factors(name)}" if catalog.factors(name) else "")
        row = {"timestamp": now_iso(), "kind": "condition", "name": name, "definition": definition, "method": method,
               "n_subjects": len(subs), "subjects": ";".join(subs), "mne_version": mne.__version__, "status": "incomplete"}
        rows.append(row)
        if len(subs) < settings["min_subjects"]:
            row.update(status="too_few_subjects", message=f"{len(subs)} subject(s) < min_subjects {settings['min_subjects']}")
            print(f"  {name}: {row['message']}")
            continue
        try:
            stcs = [load_subject_condition(sub, name) for sub in subs]
            stcs = _align_times(stcs)
            for sub, stc in zip(subs, stcs):
                p_time, p_hemi, p_value = _peak(stc, settings["peak_window"])
                subject_peaks.append({"kind": "condition", "name": name, "subject": sub,
                                      "n_recordings": len(per_subject[sub][name]["recordings"]),
                                      "nave": sum(r["nave"] for r in per_subject[sub][name]["recordings"]),
                                      "peak_time_s": round(p_time, 4), "peak_hemi": p_hemi, "peak_value": round(p_value, 4)})
            grand = _grand_average(stcs)
            base = group_dir / f"cond-{name}_desc-{method}_space-{grand.subject}"
            grand.save(str(base), ftype="stc", overwrite=True, verbose=False)
            peak_time, peak_hemi, peak_value = _peak(grand, settings["peak_window"])
            n_rec = sum(len(per_subject[sub][name]["recordings"]) for sub in subs)
            nave = sum(r["nave"] for sub in subs for r in per_subject[sub][name]["recordings"])
            row.update(status="created", n_recordings=n_rec, nave_total=nave, sfreq=float(grand.sfreq),
                       tmin=round(float(grand.tmin), 4), tmax=round(float(grand.times[-1]), 4), peak_time_s=round(peak_time, 4),
                       peak_hemi=peak_hemi, peak_value=round(peak_value, 4), stc=str(base), message="")
            # ROI time courses: subject means (nave-weighted over recordings) -> group mean and SEM
            courses, label_names_here, times_here = subject_label_courses(per_subject, subs, name)
            if label_names is None:
                label_names = label_names_here
            if courses is not None and label_names_here == label_names:
                stack = np.stack(courses)  # subjects x labels x times (this condition's own time axis)
                mean = stack.mean(axis=0)
                sem = stack.std(axis=0, ddof=1) / np.sqrt(len(courses)) if len(courses) > 1 else np.zeros_like(mean)
                group_courses[name] = (times_here, mean, sem)
                mean_tsv = group_dir / f"cond-{name}_desc-labels_mean.tsv"
                header = "time\t" + "\t".join(label_names)
                np.savetxt(str(mean_tsv), np.column_stack([times_here, mean.T]), delimiter="\t", header=header, comments="", fmt="%.6g")
                np.savetxt(str(group_dir / f"cond-{name}_desc-labels_sem.tsv"), np.column_stack([times_here, sem.T]),
                           delimiter="\t", header=header, comments="", fmt="%.6g")
                row["labels_mean_tsv"] = str(mean_tsv)
            if save_plots:
                fig = stc_brain_views(grand, grand.subject, template_dir, initial_time=peak_time,
                                      title=f"Grand average {name} ({len(subs)} subjects, {method}) at {peak_time * 1000:.0f} ms; "
                                            f"peak {peak_value:.2f} ({peak_hemi})")
                row["figure"] = str(save_figure(fig, group_dir / "figures" / f"cond-{name}_desc-grandavg.png", dpi=80))
            print(f"  {name}: {len(subs)} subjects, peak {peak_value:.2f} at {peak_time * 1000:.0f} ms ({peak_hemi})")
        except Exception as exc:
            row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
            print(f"  {name}: FAILED {row['message']}")

    if save_plots and group_courses and label_names:
        try:
            unit = method if method != "MNE" else "Am"
            path = _labels_grid(group_courses, label_names, group_dir / "figures" / "conditions_desc-labels.png",
                                f"Group ROI time courses (mean and SEM over subjects, {method})", unit)
            print(f"  ROI figure: {path}")
        except Exception as exc:
            print(f"  ROI figure skipped ({type(exc).__name__}: {exc})")

    # ---- Contrasts: per subject (mean of a) - (mean of b), then the group mean
    contrast_courses = {}  # contrast -> (times, mean, sem)
    for contrast in contrasts:
        name = contrast["name"]
        row = {"timestamp": now_iso(), "kind": "contrast", "name": name, "method": method, "mne_version": mne.__version__,
               "definition": f"{' + '.join(contrast['a'])} minus {' + '.join(contrast['b'])}", "status": "incomplete"}
        rows.append(row)
        subs = [sub for sub in subjects if all(c in per_subject[sub] for c in contrast["a"] + contrast["b"])]
        row.update(n_subjects=len(subs), subjects=";".join(subs))
        if not contrast["a"] or not contrast["b"]:
            row.update(status="undefined", message="a or b selects no condition stage 18 produced")
            print(f"  contrast {name}: {row['message']}")
            continue
        if len(subs) < settings["min_subjects"]:
            row.update(status="too_few_subjects", message=f"{len(subs)} subject(s) with all conditions < min_subjects")
            print(f"  contrast {name}: {row['message']}")
            continue
        try:
            diffs, course_diffs, course_subs, course_times = [], [], [], None
            for sub in subs:
                a = _align_times([load_subject_condition(sub, c) for c in contrast["a"]])
                b = _align_times([load_subject_condition(sub, c) for c in contrast["b"]])
                a_mean, b_mean = _grand_average(a), _grand_average(b)
                a_mean, b_mean = _align_times([a_mean, b_mean])
                diff = a_mean.copy()
                diff.data = a_mean.data - b_mean.data
                diffs.append(diff)
                if label_names:
                    ca, _, ta = subject_label_courses(per_subject, [sub], contrast["a"])
                    cb, _, tb = subject_label_courses(per_subject, [sub], contrast["b"])
                    if ca is not None and cb is not None:
                        # the a and b conditions may have different epoch windows: keep their common samples
                        lo = max(ta[0], tb[0])
                        ia, ib = int(np.searchsorted(ta, lo - 1e-9)), int(np.searchsorted(tb, lo - 1e-9))
                        n = min(ca[0].shape[1] - ia, cb[0].shape[1] - ib)
                        course_diffs.append(ca[0][:, ia:ia + n] - cb[0][:, ib:ib + n])
                        course_subs.append(sub)
                        course_times = ta[ia:ia + n] if course_times is None else course_times[:n]
            diffs = _align_times(diffs)
            for sub, diff in zip(subs, diffs):
                p_time, p_hemi, p_value = _peak(diff, settings["peak_window"])
                subject_peaks.append({"kind": "contrast", "name": name, "subject": sub, "n_recordings": "", "nave": "",
                                      "peak_time_s": round(p_time, 4), "peak_hemi": p_hemi, "peak_value": round(p_value, 4)})
            grand = _grand_average(diffs)
            base = group_dir / f"contrast-{name}_desc-{method}_space-{grand.subject}"
            grand.save(str(base), ftype="stc", overwrite=True, verbose=False)
            peak_time, peak_hemi, peak_value = _peak(grand, settings["peak_window"])
            row.update(status="created", n_recordings="", nave_total="", sfreq=float(grand.sfreq), tmin=round(float(grand.tmin), 4),
                       tmax=round(float(grand.times[-1]), 4), peak_time_s=round(peak_time, 4), peak_hemi=peak_hemi, peak_value=round(peak_value, 4),
                       stc=str(base), message="")
            if course_diffs and label_names:
                n = min(c.shape[1] for c in course_diffs)
                stack = np.stack([c[:, :n] for c in course_diffs])
                mean = stack.mean(axis=0)
                sem = stack.std(axis=0, ddof=1) / np.sqrt(len(stack)) if len(stack) > 1 else np.zeros_like(mean)
                t_contrast = course_times[:n]
                contrast_courses[name] = (t_contrast, mean, sem)
                mean_tsv = group_dir / f"contrast-{name}_desc-labels_mean.tsv"
                header = "time\t" + "\t".join(label_names)
                np.savetxt(str(mean_tsv), np.column_stack([t_contrast, mean.T]), delimiter="\t", header=header, comments="", fmt="%.6g")
                np.savetxt(str(group_dir / f"contrast-{name}_desc-labels_sem.tsv"), np.column_stack([t_contrast, sem.T]),
                           delimiter="\t", header=header, comments="", fmt="%.6g")
                row["labels_mean_tsv"] = str(mean_tsv)
                if save_plots:
                    unit = f"{method} difference" if method != "MNE" else "Am difference"
                    top = _top_labels(mean, t_contrast, settings["peak_window"])
                    row["subjects_figure"] = str(_subject_labels_figure(
                        t_contrast, stack, course_subs, label_names, top,
                        group_dir / "figures" / f"contrast-{name}_desc-labels_subjects.png",
                        f"Contrast {name}: every subject's ROI time course (thin) and the group mean (black) in the "
                        f"{len(top)} labels with the largest group effect", unit, window=settings["peak_window"]))
            if save_plots:
                lim = float(np.percentile(np.abs(grand.data), 99.5)) or 1.0
                fig = stc_brain_views(grand, grand.subject, template_dir, initial_time=peak_time, colormap="mne",
                                      clim=dict(kind="value", pos_lims=[lim * 0.3, lim * 0.6, lim]),
                                      title=f"Contrast {name} ({len(subs)} subjects, {method}) at {peak_time * 1000:.0f} ms; "
                                            f"peak |diff| {peak_value:.2f} ({peak_hemi})")
                row["figure"] = str(save_figure(fig, group_dir / "figures" / f"contrast-{name}_desc-grandavg.png", dpi=80))
            print(f"  contrast {name}: {len(subs)} subjects, peak |diff| {peak_value:.2f} at {peak_time * 1000:.0f} ms ({peak_hemi})")
        except Exception as exc:
            row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
            print(f"  contrast {name}: FAILED {row['message']}")

    if save_plots and contrast_courses and label_names:
        try:
            unit = f"{method} difference" if method != "MNE" else "Am difference"
            _labels_grid(contrast_courses, label_names, group_dir / "figures" / "contrasts_desc-labels.png",
                         "Group ROI contrasts (mean and SEM over subjects)", unit)
        except Exception as exc:
            print(f"  contrast ROI figure skipped ({type(exc).__name__}: {exc})")

    if subject_peaks:
        _write_subject_peaks(subject_peaks, group_dir / "subjects_desc-peaks.tsv")
        print(f"  per-subject peaks: {group_dir / 'subjects_desc-peaks.tsv'} ({len(subject_peaks)} rows)")

    summary = out_root / "group_source_summary.csv"
    merged = merge_summary_rows(summary, rows, ("kind", "name"), SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


def _align_times(stcs: list) -> list:
    """Crop estimates to their common window; their sampling rates must match."""
    if len(stcs) <= 1:
        return stcs
    sfreqs = {round(float(stc.sfreq), 6) for stc in stcs}
    if len(sfreqs) > 1:
        raise ValueError(f"source estimates have different sampling rates {sorted(sfreqs)}; rerun stage 18 with one resample_hz")
    tmin = max(float(stc.tmin) for stc in stcs)
    tmax = min(float(stc.times[-1]) for stc in stcs)
    out = []
    for stc in stcs:
        if abs(stc.tmin - tmin) > 1e-9 or abs(stc.times[-1] - tmax) > 1e-9:
            stc = stc.copy().crop(tmin, tmax, include_tmax=True)
        out.append(stc)
    n = min(stc.data.shape[1] for stc in out)
    for stc in out:
        if stc.data.shape[1] != n:
            stc.crop(stc.tmin, stc.times[n - 1], include_tmax=True)
    return out


if __name__ == "__main__":
    main()
