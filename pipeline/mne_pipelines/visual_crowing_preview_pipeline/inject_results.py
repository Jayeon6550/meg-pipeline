#!/usr/bin/env python
"""Fill manuscript placeholders from pipeline outputs.

Reads derivatives (QC summaries, behavior stats, cluster tables, ROI stats)
and produces manuscript/manuscript_filled.md from manuscript_draft.md.
Every number in the manuscript is traceable to a derivatives file.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg  # noqa: E402

cfg = Cfg()
HERE = Path(__file__).resolve().parent
SRC = HERE / "manuscript" / "manuscript_draft.md"
DST = HERE / "manuscript" / "manuscript_filled.md"


def fmt_p(p):
    return "p < .001" if p < 0.001 else f"p = {p:.3f}".replace("0.", ".")


def behavior_text():
    f = cfg.deriv_root / "behavior" / "behavior_stats.tsv"
    if not f.exists():
        return None, None
    st = pd.read_csv(f, sep="\t")
    lines = []
    summary_bits = []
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
        sig = d[d.p < 0.05]
        for _, r in sig.iterrows():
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
    parts = []
    for _, r in d.iterrows():
        parts.append(
            f"{r['effect'].replace('_', ' ')}: cluster {r['tmin_ms']:.0f}-"
            f"{r['tmax_ms']:.0f} ms over {int(r['n_channels'])} sensors, "
            f"{fmt_p(r['p'])} (n = {int(r['n_subjects'])})")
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
                bads = q.bads.apply(lambda s: len(eval(s)) if isinstance(
                    s, str) else 0)
                out["BADS_SUMMARY"] = (f"median {int(bads.median())} "
                                       f"channels per participant")
                ica = q.ica_excluded.apply(
                    lambda s: len(eval(s)) if isinstance(s, str) else 0)
                out["ICA_SUMMARY"] = f"{ica.mean():.1f}"
            except Exception:
                pass
    g = cfg.deriv_root / "source"
    if g.exists():
        rows = []
        for j in g.glob("sub-*/*_source_qc.json"):
            rows.append(json.loads(j.read_text()))
        d = [r.get("dig_mri_dist_mm_median") for r in rows
             if r.get("dig_mri_dist_mm_median") is not None]
        if d:
            out["COREG_QC"] = f"{np.mean(d):.1f} (mean across participants)"
        nod = [r["subject"] for r in rows
               if r.get("status") == "no_digitization"]
        if nod:
            out["NO_DIG_LIST"] = "sub-" + ", sub-".join(sorted(nod))
    return out


def main():
    text = SRC.read_text(encoding="utf-8")
    beh, beh_sum = behavior_text()
    repl = qc_numbers()
    if beh:
        repl["RESULTS_BEHAVIOR"] = beh
        repl["BEH_SUMMARY"] = beh_sum or "see Results"
    ct_p = cluster_text("preview")
    ct_t = cluster_text("target")
    if ct_p:
        repl["RESULTS_PREVIEW"] = ct_p
        repl["PREV_RESULT_SUMMARY"] = ct_p
    if ct_t:
        repl["RESULTS_TARGET"] = ct_t
        repl["TGT_RESULT_SUMMARY"] = ct_t
    stx = source_text()
    if stx:
        repl["RESULTS_SOURCE"] = stx
        repl["SOURCE_SUMMARY"] = stx
    n_filled = 0
    for k, v in repl.items():
        if f"{{{{{k}}}}}" in text:
            text = text.replace(f"{{{{{k}}}}}", str(v))
            n_filled += 1
    DST.write_text(text, encoding="utf-8")
    import re
    left = sorted(set(re.findall(r"\{\{([A-Z_]+)\}\}", text)))
    print(f"filled {n_filled} placeholders -> {DST}")
    print("remaining placeholders:", ", ".join(left) if left else "none")


if __name__ == "__main__":
    main()
