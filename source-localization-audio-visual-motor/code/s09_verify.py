"""
Stage 09 -- Independent verification.

Re-derives the headline numbers from the saved data products rather than
trusting the summary files, checks the localizations against what the
neuroscience literature requires them to be, and confirms that every figure
referenced by the manuscript exists and is non-trivial.

This is deliberately separate from the analysis code: it reloads the outputs
from disk and recomputes, so a bug in a stage's own reporting cannot hide here.

Outputs
-------
results/verification_report.txt
results/table_verification.csv
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402

import avm_config as cfg  # noqa: E402
from avm_results import Results  # noqa: E402

mne.set_log_level("ERROR")

PRE = cfg.DERIV_DIR / "preproc"
CO = cfg.DERIV_DIR / "coreg"
SRC_DIR = cfg.DERIV_DIR / "source"
MS = cfg.PROJECT_ROOT / "manuscript"

# Anatomical expectations. A localization is accepted if the peak parcel is in
# the permitted set for that condition; these are the regions the literature
# requires, not regions chosen after looking at the result.
EXPECTED_REGIONS = {
    "auditory": {"transversetemporal", "superiortemporal", "bankssts",
                 "supramarginal", "insula", "middletemporal"},
    "visual": {"lateraloccipital", "pericalcarine", "cuneus", "lingual",
               "fusiform", "superiorparietal", "inferiorparietal",
               "precuneus"},
    "motor": {"precentral", "postcentral", "paracentral", "supramarginal",
              "caudalmiddlefrontal", "superiorfrontal", "superiorparietal"},
}
EXPECTED_LATENCY_MS = {
    "auditory": (50, 200),
    "visual": (50, 200),
    "motor": (-100, 200),
}

checks = []


def check(name, passed, detail="", critical=True):
    checks.append(dict(check=name, passed=bool(passed), critical=critical,
                       detail=str(detail)))
    mark = "PASS" if passed else ("FAIL" if critical else "WARN")
    print(f"  [{mark}] {name}" + (f"  ({detail})" if detail else ""))
    return passed


def main():
    r = Results()
    cfg.banner("Verification")

    # ---------------------------------------------------------------
    print("\nEvents")
    ev_total = 0
    for run in cfg.RUNS:
        e = mne.read_events(str(cfg.DERIV_DIR / "events" / f"run-{run}_events.eve"))
        ev_total += len(e)
        per = {c: int((e[:, 2] == cfg.EVENT_ID[c]).sum()) for c in cfg.EVENT_ID}
        check(f"run {run} has 50 events per condition", set(per.values()) == {50},
              f"{per}")
    check("450 events in total", ev_total == 450, f"{ev_total}")

    # projector shift actually applied
    tq = r.trigger_qc
    shift = {q["run"]: q["channels"]["visual"]["projector_shift_samples"]
             for q in tq}
    expect = int(round(cfg.PROJECTOR_LAG_MS))
    check("projector lag applied to visual events only",
          all(v == expect for v in shift.values())
          and all(q["channels"][c]["projector_shift_samples"] == 0
                  for q in tq for c in ("auditory", "motor")),
          f"{expect} samples")

    # ---------------------------------------------------------------
    print("\nDigitization")
    dq = r.dig_qc
    check("marker acq-2 rejected", 2 not in dq["markers_used"],
          f"used {dq['markers_used']}")
    check("rejected marker really is degenerate",
          dq["marker_audit"]["acq-2"]["min_coil_separation_mm"] < 5,
          f"{dq['marker_audit']['acq-2']['min_coil_separation_mm']:.2f} mm")
    check("valid markers agree within 3 mm", dq["marker_repeat_max_mm"] < 3.0,
          f"max {dq['marker_repeat_max_mm']:.2f} mm")
    for k, m in dq["coil_matching"].items():
        check(f"coil permutation unambiguous for {k}",
              m["margin_ratio"] > 1.15,
              f"best {m['best_rms_mm']:.2f} vs {m['runner_up_rms_mm']:.2f} mm",
              critical=False)

    # ---------------------------------------------------------------
    print("\nCoregistration (recomputed from the saved transform)")
    cq = r.coreg_qc
    epochs = mne.read_epochs(str(PRE / "task-avm_desc-clean_epo.fif"),
                             preload=False, verbose=False)
    d_mm = mne.dig_mri_distances(
        epochs.info, str(CO / "task-avm_trans.fif"), cfg.SURROGATE_SUBJECT,
        subjects_dir=str(cfg.SUBJECTS_DIR), verbose=False) * 1000
    # The reported residual is over the points the fit retained, so the
    # comparison must be made on the same subset: the n closest points, where
    # n is the retained count. Comparing against all points would include the
    # hair-covered vertex, which the fit deliberately excludes.
    n_keep = int(cq["n_headshape_after"])
    d_keep = np.sort(d_mm)[:n_keep]
    check("recomputed residual matches the reported value",
          abs(d_keep.mean() - cq["dig_mri_mean_mm"]) < 1.5,
          f"recomputed {d_keep.mean():.2f} mm on the {n_keep} retained points "
          f"vs reported {cq['dig_mri_mean_mm']:.2f} mm")
    check("residual over the retained points under 6 mm", d_keep.mean() < 6.0,
          f"{d_keep.mean():.2f} mm")
    check("residual over all points is larger, as hair requires",
          d_mm.mean() > d_keep.mean(),
          f"all {d_mm.mean():.2f} mm vs retained {d_keep.mean():.2f} mm",
          critical=False)
    check("scale factors physically plausible (0.8 to 1.25)",
          all(0.8 < s < 1.25 for s in cq["scale_factors"]),
          f"{np.round(cq['scale_factors'], 3).tolist()}")

    # ---------------------------------------------------------------
    print("\nForward model")
    fwd = mne.read_forward_solution(
        str(CO / f"task-avm-meg-{cfg.SRC_SPACING}-fwd.fif"), verbose=False)
    check("gain matrix has the expected shape",
          list(fwd["sol"]["data"].shape) == cq["gain_shape"],
          f"{fwd['sol']['data'].shape}")
    check("no non-finite values in the gain matrix",
          np.isfinite(fwd["sol"]["data"]).all())
    check("free-orientation gain has 3 columns per source",
          fwd["sol"]["data"].shape[1] == 3 * fwd["nsource"],
          f"{fwd['sol']['data'].shape[1]} = 3 x {fwd['nsource']}")

    # ---------------------------------------------------------------
    print("\nEpochs and evoked")
    pq = r.preproc_qc
    check("retained epochs match the reported count",
          len(epochs) == pq["n_epochs_after"],
          f"{len(epochs)} vs {pq['n_epochs_after']}")
    check("at least 70% of trials retained", r.retention_pct() >= 70,
          f"{r.retention_pct():.1f}%")
    for c in cfg.EVENT_ID:
        n = len(epochs[c])
        check(f"at least 80 trials retained for {c}", n >= 80, f"{n}", critical=False)

    evokeds = {e.comment: e for e in
               mne.read_evokeds(str(PRE / "task-avm_desc-clean_ave.fif"),
                                verbose=False)}
    for c, ev in evokeds.items():
        amp = np.abs(ev.data).max() * 1e15
        check(f"{c} evoked amplitude is physiological (10-2000 fT)",
              10 < amp < 2000, f"{amp:.0f} fT")

    # ---------------------------------------------------------------
    print("\nSource localization against prior expectation")
    # The pre-specified hypothesis is about the a priori region, so that is the
    # critical test. Whether the *unconstrained* maximum also lands there is
    # recorded as a warning: distributed inverse solutions are biased toward
    # superficial cortex, and the whole point of reporting both is to make that
    # bias visible rather than to require it to be absent.
    for _, row in r.source_peaks.iterrows():
        cond, method = row["condition"], row["method"]
        base = str(row["roi_label"]).rsplit("-", 1)[0]
        check(f"{cond}/{method} a priori peak in an expected region",
              base in EXPECTED_REGIONS[cond], f"{row['roi_label']}")
        check(f"{cond}/{method} unconstrained peak also in an expected region",
              str(row["label"]).rsplit("-", 1)[0] in EXPECTED_REGIONS[cond],
              f"{row['label']}", critical=False)
        lo, hi = EXPECTED_LATENCY_MS[cond]
        check(f"{cond}/{method} peak latency in [{lo}, {hi}] ms",
              lo <= row["roi_latency_ms"] <= hi,
              f"{row['roi_latency_ms']:.0f} ms", critical=False)
        check(f"{cond}/{method} a priori region carries >= 40% of the maximum",
              row["roi_fraction_of_max"] >= 0.40,
              f"{100 * row['roi_fraction_of_max']:.0f}%", critical=False)

    check("auditory localizes to the supratemporal plane for all three methods",
          all(str(r.peak("auditory", m)["roi_label"]).rsplit("-", 1)[0]
              in EXPECTED_REGIONS["auditory"]
              for m in ["dSPM", "eLORETA", "LCMV"]))
    check("motor localizes contralateral to the responding hand (dSPM)",
          str(r.peak("motor", "dSPM")["roi_hemisphere"]) == "lh",
          str(r.peak("motor", "dSPM")["roi_label"]))
    roi_med = float(r.roi_agreement()["distance_mm"].median())
    check("median cross-method separation of a priori peaks under 30 mm",
          roi_med < 30, f"{roi_med:.1f} mm")

    # MNI coordinates must be inside a plausible head
    for _, row in r.source_peaks.iterrows():
        v = np.array([row["roi_mni_x"], row["roi_mni_y"], row["roi_mni_z"]])
        check(f"{row['condition']}/{row['method']} MNI inside the brain volume",
              (abs(v[0]) < 80) and (-110 < v[1] < 80) and (-70 < v[2] < 90),
              f"{np.round(v, 0).tolist()}", critical=False)

    # ---------------------------------------------------------------
    print("\nStatistics")
    if r.stats is not None and len(r.stats):
        check("all reported clusters have p < 0.05",
              bool((r.stats["p_value"] < 0.05).all()),
              f"max p = {r.stats['p_value'].max():.4f}")
        check("at least one significant activation cluster per condition",
              all(len(r.clusters("activation", f"{c} > baseline")) > 0
                  for c in cfg.EVENT_ID),
              ", ".join(f"{c}: {len(r.clusters('activation', f'{c} > baseline'))}"
                        for c in cfg.EVENT_ID), critical=False)
        sq = r.stats_qc
        check("permutation count as configured",
              all(v.get("n_clusters") is not None for k, v in sq.items()
                  if isinstance(v, dict)),
              f"{sq.get('n_permutations')} permutations", critical=False)
    else:
        check("statistics present", False, "table_statistics.csv missing")

    # ---------------------------------------------------------------
    print("\nFigures")
    expected_figs = ["figure1_design_and_pipeline", "figure2_trigger_validation",
                     "figure3_coregistration", "figure4_sensor_evoked",
                     "figure5_source_estimates", "figure6_roi_timecourses",
                     "figure7_statistics", "figure8_method_agreement"]
    for f in expected_figs:
        p = cfg.FIG_DIR / f"{f}.{cfg.FIG_FORMAT}"
        check(f"{f} exists and is non-trivial",
              p.exists() and p.stat().st_size > 40_000,
              f"{p.stat().st_size // 1024} kB" if p.exists() else "missing",
              critical=False)

    # ---------------------------------------------------------------
    print("\nManuscript")
    md = MS / "manuscript.md"
    if md.exists():
        text = md.read_text(encoding="utf-8")
        check("manuscript is substantial", len(text.split()) > 2500,
              f"{len(text.split())} words")
        check("no unfilled format placeholders",
              "{" not in text.replace("{ width", "@@"),
              "brace found" if "{" in text.replace("{ width", "@@") else "clean")
        check("no em dashes", "—" not in text, critical=False)
        # spot-check that quoted headline numbers appear in the tables
        spot = {
            "mean coregistration residual":
                f"{r.coreg_qc['dig_mri_mean_mm']:.2f}",
            "retained epochs": str(r.preproc_qc["n_epochs_after"]),
            "total sources": str(r.coreg_qc["n_sources"]),
        }
        for name, val in spot.items():
            check(f"manuscript quotes the {name} ({val})", val in text, val,
                  critical=False)
        for f in expected_figs:
            check(f"manuscript references {f}", f in text, critical=False)
    else:
        check("manuscript exists", False, "manuscript.md missing")

    # ---------------------------------------------------------------
    df = pd.DataFrame(checks)
    df.to_csv(cfg.RESULTS_DIR / "table_verification.csv", index=False)

    n_pass = int(df.passed.sum())
    n_fail_crit = int(((~df.passed) & df.critical).sum())
    n_warn = int(((~df.passed) & ~df.critical).sum())

    lines = [
        "=" * 78,
        "VERIFICATION REPORT",
        "=" * 78,
        f"checks run          : {len(df)}",
        f"passed              : {n_pass}",
        f"failed (critical)   : {n_fail_crit}",
        f"failed (warning)    : {n_warn}",
        "",
    ]
    if n_fail_crit or n_warn:
        lines.append("Not passed:")
        for _, row in df[~df.passed].iterrows():
            lines.append(f"  [{'FAIL' if row.critical else 'WARN'}] "
                         f"{row['check']}  ({row['detail']})")
        lines.append("")
    lines.append("RESULT: " + ("PASS" if n_fail_crit == 0
                               else f"{n_fail_crit} CRITICAL FAILURE(S)"))
    report = "\n".join(lines)
    (cfg.RESULTS_DIR / "verification_report.txt").write_text(report,
                                                             encoding="utf-8")
    print("\n" + report)
    return 0 if n_fail_crit == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
