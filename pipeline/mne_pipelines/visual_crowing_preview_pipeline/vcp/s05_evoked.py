"""Stage 05 - per-condition evoked responses and grand averages.

Condition sets (both preview- and target-locked):
  crowding 1..4, connection 1..4, side L/R, and the 4x4 cells.
Writes per-subject -ave.fif and group grand averages + summary figures.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import mne

from .config import Cfg, load_manifest, subject_list

LOCKS = ("preview", "target")


def condition_queries():
    q = {}
    for c in range(1, 5):
        q[f"crwd{c}"] = f"crowding == {c}"
        q[f"conn{c}"] = f"connection == {c}"
    q["sideL"] = "side == -1"
    q["sideR"] = "side == 1"
    for c in range(1, 5):
        for k in range(1, 5):
            q[f"crwd{c}_conn{k}"] = f"crowding == {c} and connection == {k}"
    q["all"] = None
    return q


def run_subject(cfg: Cfg, sub: str) -> dict:
    out = cfg.subj_dir("evoked", sub)
    res = dict(subject=sub)
    for lock in LOCKS:
        f = cfg.deriv_root / "epochs" / f"sub-{sub}" / \
            f"sub-{sub}_task-vcp_lock-{lock}-epo.fif"
        if not f.exists():
            res[f"{lock}_missing"] = True
            continue
        ep = mne.read_epochs(f, preload=True, verbose="ERROR")
        evokeds = []
        for name, qq in condition_queries().items():
            try:
                sel = ep if qq is None else ep[qq]
            except Exception:
                continue
            if len(sel) < 5:
                continue
            ev = sel.average()
            ev.comment = name
            evokeds.append(ev)
            res[f"{lock}_{name}_n"] = len(sel)
        mne.write_evokeds(out / f"sub-{sub}_lock-{lock}-ave.fif", evokeds,
                          overwrite=True, verbose="ERROR")
    return res


def grand_average(cfg: Cfg, subs):
    out = cfg.deriv_root / "evoked" / "group"
    out.mkdir(parents=True, exist_ok=True)
    for lock in LOCKS:
        by_cond = {}
        for sub in subs:
            f = cfg.deriv_root / "evoked" / f"sub-{sub}" / \
                f"sub-{sub}_lock-{lock}-ave.fif"
            if not f.exists():
                continue
            for ev in mne.read_evokeds(f, verbose="ERROR"):
                by_cond.setdefault(ev.comment, []).append(ev)
        gas = []
        for name, evs in by_cond.items():
            if len(evs) < 3:
                continue
            ga = mne.grand_average(evs)
            ga.comment = name
            gas.append(ga)
        if gas:
            mne.write_evokeds(out / f"group_lock-{lock}-ave.fif", gas,
                              overwrite=True, verbose="ERROR")
            _summary_figs(out, lock, gas, n=len(subs))
    print(f"Grand averages written to {out}")


def _summary_figs(out: Path, lock: str, gas, n: int):
    """GFP by crowding and by connection."""
    for factor, keys in [("crowding", [f"crwd{i}" for i in range(1, 5)]),
                         ("connection", [f"conn{i}" for i in range(1, 5)])]:
        fig, ax = plt.subplots(figsize=(7, 4))
        for k in keys:
            ev = next((g for g in gas if g.comment == k), None)
            if ev is None:
                continue
            gfp = np.sqrt((ev.data ** 2).mean(axis=0)) * 1e15
            ax.plot(ev.times * 1000, gfp, label=k)
        ax.set(xlabel="Time (ms)", ylabel="RMS field (fT)",
               title=f"{lock}-locked GFP by {factor} (grand avg)")
        ax.axvline(0, color="k", lw=0.5)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / f"group_lock-{lock}_gfp_by_{factor}.png", dpi=150)
        plt.close(fig)


def main(cfg_path=None, subjects=None):
    import pandas as pd
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man)
    rows = []
    done = []
    for sub in subs:
        try:
            rows.append(run_subject(cfg, sub))
            done.append(sub)
        except Exception as e:  # noqa: BLE001
            print(f"sub-{sub}: ERROR {e}")
            rows.append(dict(subject=sub, error=str(e)))
    pd.DataFrame(rows).to_csv(cfg.deriv_root / "evoked" /
                              "evoked_summary.csv", index=False)
    # grand averages always span the full configured cohort (subjects whose
    # evoked files exist), independent of any --subjects restriction
    grand_average(cfg, subject_list(cfg, man))


if __name__ == "__main__":
    main()
