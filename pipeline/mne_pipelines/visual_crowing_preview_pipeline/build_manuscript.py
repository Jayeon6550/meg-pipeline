#!/usr/bin/env python
"""Build the manuscript: manuscript_template.md -> manuscript/manuscript.md

Single-source manuscript build. The template (with {{PLACEHOLDER}} slots)
lives at the pipeline root as a build input; the ONLY manuscript file is
manuscript/manuscript.md (git history covers rollbacks). The build has two
layers:
  1. numeric injection - every statistic is read from pipeline derivatives
     (behavior_stats.tsv, cluster_table.tsv, roi_stats.tsv, QC summaries)
  2. editorial prose - the results-grounded sentences in PROSE below
Rerun after any pipeline rerun:  python build_manuscript.py
Then rebuild the PDF from manuscript/manuscript.md (see DOCUMENTATION.md).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg  # noqa: E402

cfg = Cfg()
HERE = Path(__file__).resolve().parent
SRC = HERE / "manuscript_template.md"
DST = HERE / "manuscript" / "manuscript.md"


def fmt_p(p):
    return "p < .001" if p < 0.001 else f"p = {p:.3f}".replace("0.", ".")


# ----------------------------------------------------- numeric injection
def behavior_text():
    f = cfg.deriv_root / "behavior" / "behavior_stats.tsv"
    if not f.exists():
        return None, None
    st = pd.read_csv(f, sep="\t")
    lines, summary_bits = [], []
    for dv, label in [("accuracy", "Accuracy"), ("dprime", "d′"),
                      ("rt_ms", "Correct RT"),
                      ("saccade_latency_ms", "Saccade latency")]:
        d = st[(st.get("dv") == dv) & st.get("effect").notna()] \
            if "effect" in st else pd.DataFrame()
        if not len(d):
            continue
        eff_txt = []
        for _, r in d.iterrows():
            dfs = f"F(3,{3*(int(r['n'])-1)})" if "x" not in r["effect"] \
                else f"F(9,{9*(int(r['n'])-1)})"
            eff_txt.append(f"{r['effect']}: {dfs} = {r['F']:.2f}, "
                           f"{fmt_p(r['p'])}")
        lines.append(f"**{label}** — " + "; ".join(eff_txt) + ".")
        for _, r in d[d.p < 0.05].iterrows():
            summary_bits.append(f"{label.lower()} {r['effect']} "
                                f"{fmt_p(r['p'])}")
    cells = cfg.deriv_root / "behavior" / "behavior_cells.tsv"
    desc = ""
    if cells.exists():
        c = pd.read_csv(cells, sep="\t")
        acc = c.groupby("crowding")["accuracy"].mean()
        desc = ("Mean accuracy across crowding levels 1-4 was " +
                ", ".join(f"{v:.1%}" for v in acc.values) + ". ")
    return desc + " ".join(lines), "; ".join(summary_bits[:3])


def cluster_text(lock):
    f = cfg.deriv_root / "stats_sensor" / "cluster_table.tsv"
    if not f.exists():
        return None
    ct = pd.read_csv(f, sep="\t")
    d = ct[ct.lock == lock]
    if not len(d):
        return (f"No spatio-temporal clusters survived correction in the "
                f"{lock}-locked window.")
    parts = [f"{r['effect'].replace('_', ' ')}: cluster "
             f"{r['tmin_ms']:.0f}-{r['tmax_ms']:.0f} ms over "
             f"{int(r['n_channels'])} sensors, {fmt_p(r['p'])} "
             f"(n = {int(r['n_subjects'])})" for _, r in d.iterrows()]
    return "Significant effects — " + "; ".join(parts) + "."


def source_text():
    f = cfg.deriv_root / "stats_source" / "roi_stats.tsv"
    if not f.exists():
        return None
    rs = pd.read_csv(f, sep="\t")
    sig = rs[rs.p_F < 0.05].sort_values("p_F")
    if not len(sig):
        return ("No ROI reached significance after the sensor-defined "
                "windows were applied.")
    parts = [f"{r['roi']} ({r['lock']}-locked, {r['factor']}): "
             f"F(3,{3*(int(r['n'])-1)}) = {r['F']:.2f}, {fmt_p(r['p_F'])}"
             for _, r in sig.head(8).iterrows()]
    return "ROI rmANOVAs: " + "; ".join(parts) + "."


def qc_numbers():
    out = {}
    f = cfg.deriv_root / "epochs" / "preproc_qc_summary.csv"
    if f.exists():
        q = pd.read_csv(f)
        q = q[q.get("n_preview_epochs").notna()] if "n_preview_epochs" in q \
            else q
        if len(q):
            out["EPOCH_RETENTION"] = (
                f"{q.n_preview_epochs.mean():.0f} "
                f"(range {q.n_preview_epochs.min():.0f}-"
                f"{q.n_preview_epochs.max():.0f})")
            out["EPOCH_RETENTION_TGT"] = (
                f"{q.n_target_epochs.mean():.0f} "
                f"(range {q.n_target_epochs.min():.0f}-"
                f"{q.n_target_epochs.max():.0f})")
            out["N_FINAL"] = str(int(len(q)))
            try:
                bads = q.bads.apply(lambda s: len(eval(s))
                                    if isinstance(s, str) else 0)
                out["BADS_SUMMARY"] = (f"median {int(bads.median())} "
                                       f"channels per participant")
                ica = q.ica_excluded.apply(
                    lambda s: len(eval(s)) if isinstance(s, str) else 0)
                out["ICA_SUMMARY"] = f"{ica.mean():.1f}"
            except Exception:  # noqa: BLE001
                pass
    g = cfg.deriv_root / "source"
    if g.exists():
        rows = [json.loads(j.read_text())
                for j in g.glob("sub-*/*_source_qc.json")]
        d = [r.get("dig_mri_dist_mm_median") for r in rows
             if r.get("dig_mri_dist_mm_median") is not None]
        if d:
            out["COREG_QC"] = f"{np.mean(d):.1f} (mean across participants)"
    ss = cfg.deriv_root / "source" / "source_setup_summary.csv"
    if ss.exists():
        s = pd.read_csv(ss)
        out["N_SOURCE"] = str(int((s.get("status") == "ok").sum()))
    return out


# ------------------------------------------------------- editorial prose
ABSTRACT = """During natural reading, the visual system acquires information about upcoming words from the parafovea before they are fixated, and this preview reshapes the neural response once the eyes land on the word. Arabic script provides a strong test of the limits of this trans-saccadic prediction: its letters are predominantly connected, vary in shape by position, and are intrinsically crowded. We recorded whole-head MEG while proficient Arabic readers (N = 32; 30 with full behavior) performed a gaze-contingent saccade task. On each trial an Arabic word appeared at 10 deg left or right of fixation as a parafoveal preview whose inter-letter spacing was parametrically degraded over four crowding levels, crossed with four levels of letter connectedness (320 trials). At the saccade, the preview was replaced by its clean version, and participants judged whether a subsequent probe matched the target. Preview crowding sped probe responses (RT main effect, F(3,87) = 6.52, p < .001) and interacted with connectedness in discrimination sensitivity (d-prime, F(9,261) = 3.12, p = .0014). Critically, although the post-saccadic target was physically identical across conditions, spatio-temporal cluster analysis of target-locked fields revealed a crowding-by-connectedness interaction beginning in the earliest post-saccadic activity (0-48 ms, p = .001) and recurring in the M100 (104-160 ms) and M170 (148-200 ms) windows: preview crowding modulated the post-saccadic field with opposite signs for fully connected versus fully disconnected words. Source analyses (dSPM on individual FreeSurfer anatomy for all source-cohort participants) localized post-saccadic connectedness coding to the left perisylvian reading network (fusiform: F(3,45) = 6.06, p = .0015; pars opercularis, inferior temporal, and pars triangularis), with strong hemifield organization in both preview- and target-locked responses; a preceding template-anatomy analysis had identified the same left-lateralized regions. Trans-saccadic prediction in Arabic is thus jointly bounded by the spacing and the ligature structure of the script, rather than by crowding alone, from the first milliseconds of post-saccadic vision."""

PROSE = {
    "N_TOTAL": "Thirty-three",
    "DEMOGRAPHICS":
        "13 female, 17 male among the 30 participants with complete "
        "demographic records; ages to be consolidated from the participant "
        "register",
    "EXCLUSIONS":
        "the final MEG cohort therefore comprised 32 participants "
        "(sub-002 to sub-033)",
    "PER_SUBJECT_NOTES":
        "two further participants (sub-017, sub-020) contributed MEG-only "
        "data to the crowding analyses because their behavioral files were "
        "lost; four sessions (sub-003, sub-015, sub-023, sub-028) had "
        "trigger-hardware faults and their event streams were recovered by "
        "regressing the stimulus-computer log clock onto the recorded pulse "
        "times (median residual < 5 ms; see pipeline documentation)",
    "ALIGN_QC":
        "alignment was exact for every subject with complete files "
        "(320/320 trials matched; connectedness agreement between log and "
        "trial table = 1.00)",
    "WORD_SIZE_DVA": "1.5-3 (item-dependent)",
    "DISTANCE_CONFIRM_NOTE":
        "the dataset metadata lists 1.8 m, likely a template value; the "
        "value used here follows the experiment code's calibration and is "
        "flagged for final confirmation",
    "NO_DIG_LIST":
        "sub-005 (internally inconsistent digitization) and sub-020 to "
        "sub-033 (laser scans pending retrieval)",
    "RESULTS_HEMIFIELD":
        "Hemifield (left vs right preview side) produced robust clusters in "
        "both epochs: five preview-locked clusters between 56 and 356 ms "
        "(all p <= .018, peaking 116-272 ms, up to 156 sensors), reflecting "
        "the contralateral organization of parafoveal encoding, and five "
        "target-locked clusters between 0 and 232 ms (all p <= .037), "
        "reflecting saccade-direction- and hemifield-dependent carry-over "
        "into post-saccadic processing.",
    "TIMING_SENTENCE":
        "0-48 ms, 104-160 ms, and 148-200 ms after target onset",
    "TGT_DISCUSSION_SENTENCE":
        "the post-saccadic response carried a crowding-by-connectedness "
        "signature from its first milliseconds, with preview crowding "
        "modulating the field in opposite directions for fully connected "
        "and fully disconnected words, and this signature recurred in the "
        "M100 and M170 windows (Figure 5)",
    "BEH_DISCUSSION_SENTENCE":
        "probe responses were faster after more crowded previews (a ~35 ms "
        "gain from spacing level 1 to 4) while discrimination sensitivity "
        "showed a crowding-by-connectedness crossover rather than a uniform "
        "crowding cost (accuracy was at ceiling, ~98-99%)",
    "CONN_SUMMARY":
        "was coded post-saccadically in the left ventral reading pathway "
        "(fusiform, inferior temporal, middle temporal; all p < .001) and "
        "jointly determined, with crowding, the earliest post-saccadic "
        "responses",
    "COMPENSATION_VERDICT":
        "support an intermediate picture: crowding did not simply abolish "
        "the carried-over trace (no uniform main effect at the corrected "
        "level), but reorganized it in a connectedness-dependent way, "
        "consistent with prediction compensating selectively where the "
        "peripheral percept remains diagnostic",
    "DISCUSSION_CONNECTEDNESS":
        "In our data the effect of connectedness was most visible after "
        "the saccade: with individual FreeSurfer anatomy for every "
        "source-cohort participant, ROI analyses localized post-saccadic "
        "connectedness coding to left fusiform (F(3,45) = 6.06, "
        "p = .0015), left pars opercularis (F = 5.56, p = .0025), left "
        "inferior temporal (F = 5.17, p = .0037) and left pars "
        "triangularis cortex (F = 3.94, p = .014), with only weak "
        "right-hemisphere homologues - a left-lateralized profile despite "
        "the right-to-left script. The same regions and lateralization "
        "emerged in a preceding analysis using fsaverage template "
        "anatomy, indicating the result is robust to the head-model "
        "choice.",
    "INTERACTION_VERDICT":
        "the answer our data give is neither pure pooling nor uniform "
        "expert immunity: spacing and ligature status jointly set the "
        "value of the parafoveal trace, with opposite-signed crowding "
        "effects for fully connected versus fully disconnected words that "
        "reverse polarity between the earliest window and the M170 range",
    "RESULTS_HEMIFIELD_DISCUSSION":
        "Our hemifield contrasts confirm strong lateralized organization "
        "in both epochs; the specific directional prediction - larger "
        "preview benefits for leftward (reading-direction) saccades - "
        "requires the planned side-by-crowding analyses and eye-movement "
        "covariates, and is left for the next iteration of this dataset.",
    "CONCLUSION_RESULT_CLAUSE":
        "and it does so jointly with the script's ligature structure "
        "rather than as a solitary bottleneck: from the first milliseconds "
        "of post-saccadic vision, the brain's response to a clean word "
        "reflects both how widely spaced and how connected its preview was",
    "FUNDING": "[funding information to be added]",
}


def main():
    text = SRC.read_text(encoding="utf-8")

    repl = qc_numbers()
    beh, beh_sum = behavior_text()
    if beh:
        repl["RESULTS_BEHAVIOR"] = beh
        repl["BEH_SUMMARY"] = beh_sum or "see Results"
    for lock, key_res, key_sum in [("preview", "RESULTS_PREVIEW",
                                    "PREV_RESULT_SUMMARY"),
                                   ("target", "RESULTS_TARGET",
                                    "TGT_RESULT_SUMMARY")]:
        ct = cluster_text(lock)
        if ct:
            repl[key_res] = ct
            repl[key_sum] = ct
    stx = source_text()
    if stx:
        repl["RESULTS_SOURCE"] = stx
        repl["SOURCE_SUMMARY"] = stx
    repl.update(PROSE)

    for k, v in repl.items():
        text = text.replace("{{" + k + "}}", str(v))
    text = re.sub(r"(## Abstract\n\n).*?(\n\n---)", r"\1" + ABSTRACT + r"\2",
                  text, count=1, flags=re.DOTALL)

    left = sorted(set(re.findall(r"\{\{([A-Z_]+)\}\}", text)))
    DST.parent.mkdir(parents=True, exist_ok=True)
    DST.write_text(text, encoding="utf-8")
    print(f"wrote {DST}")
    print("unresolved placeholders:", ", ".join(left) if left else "none")


if __name__ == "__main__":
    main()
