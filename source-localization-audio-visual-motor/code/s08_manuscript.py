"""
Stage 08 -- Assemble the manuscript.

Every quantitative statement in the text is interpolated from the result files
written by stages 01-05 through :mod:`avm_results`, so the manuscript cannot
drift out of step with the analysis. Re-running the pipeline and re-running this
script regenerates a manuscript whose numbers are guaranteed to match.

Outputs
-------
manuscript/manuscript.md
manuscript/figures/          copies of the figures, for the Word build
results/table_all_numbers.csv
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import avm_config as cfg  # noqa: E402
from avm_results import Results  # noqa: E402

MS = cfg.PROJECT_ROOT / "manuscript"
MSFIG = MS / "figures"
MS.mkdir(parents=True, exist_ok=True)
MSFIG.mkdir(parents=True, exist_ok=True)


def fmt(x, n=1):
    return f"{x:.{n}f}"


def md_table(df, cols=None, headers=None, floatfmt=2):
    """Render a DataFrame as a markdown pipe table.

    Cells are padded so that each column's dashes in the delimiter row are as
    wide as that column's widest cell. Pandoc derives the Word column widths
    from the delimiter row, so an unpadded table (``|---|---|``) gives every
    column the same nominal width and wide tables collapse to their first
    column when rendered.
    """
    d = df[cols] if cols else df
    headers = [str(h) for h in (headers or list(d.columns))]

    def fmt_cell(v):
        if isinstance(v, (bool, np.bool_)):
            return "yes" if v else "no"
        if isinstance(v, (int, np.integer)):
            return str(int(v))
        if isinstance(v, (float, np.floating)):
            return f"{v:.{floatfmt}f}" if abs(v) < 1e6 else str(v)
        return str(v)

    rows = [[fmt_cell(v) for v in row] for _, row in d.iterrows()]
    widths = [max(len(headers[i]), *(len(r[i]) for r in rows)) if rows
              else len(headers[i]) for i in range(len(headers))]

    out = ["| " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)) + " |",
           "| " + " | ".join("-" * w for w in widths) + " |"]
    for r in rows:
        out.append("| " + " | ".join(c.ljust(w) for c, w in zip(r, widths))
                   + " |")
    return "\n".join(out)


def copy_figures():
    n = 0
    for p in sorted(cfg.FIG_DIR.glob(f"*.{cfg.FIG_FORMAT}")):
        shutil.copy2(p, MSFIG / p.name)
        n += 1
    return n


def main():
    r = Results()
    cfg.banner("Assembling manuscript")
    print(r.summary())

    missing = [n for n in ("preproc_qc", "coreg_qc", "source_qc")
               if getattr(r, n) is None]
    if missing:
        raise SystemExit(f"Cannot build the manuscript, missing: {missing}")

    n_fig = copy_figures()
    print(f"  copied {n_fig} figures")

    from manuscript_text import build

    text = build(r, fmt=fmt, md_table=md_table)
    out = MS / "manuscript.md"
    out.write_text(text, encoding="utf-8")
    print(f"  wrote {out} ({len(text.split())} words)")

    # A single flat table of every number quoted, for auditing.
    rows = []
    for name in ("triggers", "preproc", "sensor_peaks", "source_peaks",
                 "agreement", "stats", "coreg"):
        df = getattr(r, name)
        if df is None:
            continue
        d = df.copy()
        d.insert(0, "source_table", name)
        rows.append(d)
    if rows:
        pd.concat(rows, ignore_index=True).to_csv(
            cfg.RESULTS_DIR / "table_all_numbers.csv", index=False)

    print("\nStage 08 complete.")


if __name__ == "__main__":
    main()
