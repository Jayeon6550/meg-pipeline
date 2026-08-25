#!/usr/bin/env python
"""Adjudicate whether Sub-017-vcp.mat (file dated 2025-10-23, the day of
sub-016's session) belongs to sub-016 or sub-017.

Logic: the expTable trial order is a fresh random shuffle each session, so
its crowding sequence acts as a session fingerprint. Compare the .mat's
crowding sequence against the MEG preview-trigger sequences of sub-016 and
sub-017 (from stage-02 metadata). Also check both subjects' trigger logs.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg
from vcp.utils import align_sequences, parse_trigger_log

cfg = Cfg()

beh17 = pd.read_csv(cfg.deriv_root / "behav" / "sub-017_expTable.csv")
seq_mat = beh17["crowding"].astype(int).tolist()

print(f"Sub-017-vcp.mat: {len(seq_mat)} trials")
for sub in ("016", "017"):
    f = cfg.deriv_root / "events" / f"sub-{sub}" / f"sub-{sub}_metadata.tsv"
    if not f.exists():
        print(f"sub-{sub}: events metadata not yet available")
        continue
    md = pd.read_csv(f, sep="\t")
    seq_meg = md["crowding"].astype(int).tolist()
    pairs = align_sequences(seq_meg, seq_mat)
    frac = len(pairs) / max(len(seq_meg), len(seq_mat))
    exact = np.mean([a == b for a, b in zip(seq_meg, seq_mat)]) \
        if len(seq_meg) == len(seq_mat) else np.nan
    print(f"sub-{sub} MEG vs .mat: n_meg={len(seq_meg)} "
          f"LCS={len(pairs)} ({frac:.1%}) exact_pos_match={exact:.1%}"
          if not np.isnan(exact) else
          f"sub-{sub} MEG vs .mat: n_meg={len(seq_meg)} "
          f"LCS={len(pairs)} ({frac:.1%})")

# random-chance reference: two independent length-320 sequences over 4 codes
rng = np.random.default_rng(1)
chance = [len(align_sequences(list(rng.integers(1, 5, 320)),
                              list(rng.integers(1, 5, 320)))) / 320
          for _ in range(20)]
print(f"chance LCS for unrelated sequences: "
      f"{np.mean(chance):.1%} +/- {np.std(chance):.1%}")
