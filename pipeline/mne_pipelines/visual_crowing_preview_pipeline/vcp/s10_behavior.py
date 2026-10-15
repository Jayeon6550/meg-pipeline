"""Stage 10 - behavioral analyses.

Inputs: events-stage metadata.tsv per subject (already merges expTable and
trigger log). Computes per subject x crowding x connection:
  accuracy, d' (questionType 0 = same probe -> hit; 1 = different -> FA),
  median RT (correct trials), saccade latency, preview duration.
Then rmANOVAs + linear mixed models (statsmodels), and figures.
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats as sps

from .config import Cfg, load_manifest, subject_list


def load_all_metadata(cfg: Cfg, subs) -> pd.DataFrame:
    frames = []
    for sub in subs:
        f = cfg.deriv_root / "events" / f"sub-{sub}" / \
            f"sub-{sub}_metadata.tsv"
        if f.exists():
            d = pd.read_csv(f, sep="\t", dtype={"subject": str})
            d["subject"] = sub
            frames.append(d)
    return pd.concat(frames, ignore_index=True)


def dprime(hit_rate, fa_rate, n_h, n_f):
    """Log-linear corrected d'."""
    h = (hit_rate * n_h + 0.5) / (n_h + 1)
    f = (fa_rate * n_f + 0.5) / (n_f + 1)
    return sps.norm.ppf(h) - sps.norm.ppf(f)


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man)
    out = cfg.deriv_root / "behavior"
    out.mkdir(parents=True, exist_ok=True)

    df = load_all_metadata(cfg, subs)
    df = df.dropna(subset=["crowding"])
    have_beh = df.dropna(subset=["correctness"]) if "correctness" in df \
        else pd.DataFrame()
    print(f"{df.subject.nunique()} subjects, {len(df)} trials "
          f"({len(have_beh)} with behavior)")

    rows = []
    for (sub, c, k), g in have_beh.groupby(["subject", "crowding",
                                            "connection"]):
        same = g[g.questionType == 0]
        diff = g[g.questionType == 1]
        hit = (same.response == 8).mean() if len(same) else np.nan
        fa = (diff.response == 8).mean() if len(diff) else np.nan
        rows.append(dict(
            subject=sub, crowding=int(c), connection=int(k),
            n=len(g), accuracy=g.correctness.mean(),
            dprime=dprime(hit, fa, len(same), len(diff))
            if len(same) and len(diff) else np.nan,
            rt_ms=g.loc[g.correctness == 1, "rt_ms"].median()
            if "rt_ms" in g else np.nan,
            saccade_latency_ms=g.saccade_latency_ms.median()
            if "saccade_latency_ms" in g else np.nan,
            preview_duration_ms=g.preview_duration_ms.median()
            if "preview_duration_ms" in g else np.nan,
        ))
    cell = pd.DataFrame(rows)
    cell.to_csv(out / "behavior_cells.tsv", sep="\t", index=False)

    # ---------- rmANOVA (accuracy, d', RT) ----------
    import mne
    stats_rows = []
    for dv in ["accuracy", "dprime", "rt_ms", "saccade_latency_ms"]:
        piv = cell.pivot_table(index="subject", columns=["crowding",
                                                         "connection"],
                               values=dv)
        piv = piv.dropna()
        if piv.shape[0] < 5 or piv.shape[1] != 16:
            stats_rows.append(dict(dv=dv, note="insufficient complete cells",
                                   n=piv.shape[0]))
            continue
        X = piv.to_numpy().reshape(piv.shape[0], 4, 4)
        F, p = mne.stats.f_mway_rm(X.reshape(piv.shape[0], 16),
                                   factor_levels=[4, 4], effects="A*B",
                                   return_pvals=True)
        for eff, Fv, pv in zip(["crowding", "connection",
                                "crowding x connection"], F, p):
            stats_rows.append(dict(dv=dv, effect=eff, F=float(Fv),
                                   p=float(pv), n=piv.shape[0]))
    # ---------- mixed models ----------
    try:
        import statsmodels.formula.api as smf
        mdat = have_beh.dropna(subset=["connection"]).copy()
        mdat["crowding_c"] = mdat.crowding - mdat.crowding.mean()
        mdat["connection_c"] = mdat.connection - mdat.connection.mean()
        m = smf.mixedlm("correctness ~ crowding_c * connection_c", mdat,
                        groups=mdat["subject"]).fit(reml=False)
        (out / "mixedlm_accuracy.txt").write_text(str(m.summary()),
                                                  encoding="utf-8")
        rt = mdat[(mdat.correctness == 1) & mdat.rt_ms.notna() &
                  (mdat.rt_ms > 150) & (mdat.rt_ms < 10000)]
        m2 = smf.mixedlm("rt_ms ~ crowding_c * connection_c", rt,
                         groups=rt["subject"]).fit(reml=False)
        (out / "mixedlm_rt.txt").write_text(str(m2.summary()),
                                            encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"mixed models failed: {e}")

    pd.DataFrame(stats_rows).to_csv(out / "behavior_stats.tsv", sep="\t",
                                    index=False)
    print(pd.DataFrame(stats_rows).to_string())

    # ---------- figures ----------
    for dv, ylab in [("accuracy", "Proportion correct"),
                     ("dprime", "d'"), ("rt_ms", "RT (ms)"),
                     ("saccade_latency_ms", "Saccade latency (ms)")]:
        if dv not in cell:
            continue
        fig, ax = plt.subplots(figsize=(6, 4))
        for k in (1, 2, 3, 4):
            g = cell[cell.connection == k].groupby("crowding")[dv]
            mean, sem = g.mean(), g.sem()
            ax.errorbar(mean.index, mean, yerr=sem, marker="o",
                        capsize=3, label=f"conn {k}")
        ax.set(xlabel="Crowding level", ylabel=ylab, xticks=[1, 2, 3, 4])
        ax.legend(title="Connectedness", fontsize=8)
        fig.tight_layout()
        fig.savefig(out / f"behavior_{dv}.png", dpi=150)
        plt.close(fig)
    print(f"Behavior outputs -> {out}")


if __name__ == "__main__":
    main()
