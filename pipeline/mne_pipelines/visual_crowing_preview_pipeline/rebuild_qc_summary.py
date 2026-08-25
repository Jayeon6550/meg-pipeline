#!/usr/bin/env python
"""Rebuild epochs/preproc_qc_summary.csv from per-subject QC jsons
(parallel workers overwrite each other's summary; the jsons are authoritative)."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg

cfg = Cfg()
rows = []
for j in sorted((cfg.deriv_root / "epochs").glob("sub-*/*_preproc_qc.json")):
    rows.append(json.loads(j.read_text()))
df = pd.DataFrame(rows)
out = cfg.deriv_root / "epochs" / "preproc_qc_summary.csv"
df.to_csv(out, index=False)
print(f"{len(df)} subjects -> {out}")
if len(df):
    print(df[["subject", "n_preview_epochs", "n_target_epochs"]].to_string())
