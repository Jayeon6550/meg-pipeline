#!/usr/bin/env python
"""Stage manifest T1s to a local folder for the WSL FreeSurfer queue and
write recon_list.tsv with WSL paths (dig-cohort subjects first)."""
import shutil
from pathlib import Path

import pandas as pd

BATCH = Path(r"C:\Users\hz3752\vcp-derivatives\fs_batch")
T1DIR = BATCH / "t1"
T1DIR.mkdir(parents=True, exist_ok=True)

man = pd.read_csv(r"C:\Users\hz3752\vcp-derivatives\manifest\manifest.csv",
                  dtype={"subject": str})
man["subject"] = man.subject.str.zfill(3)
man = man.set_index("subject")

prio = ["003", "004", "006", "007", "009", "010", "011", "013", "015",
        "016", "018", "019",                      # laser + T1 -> usable now
        "022", "026", "028", "029", "031", "032", "033", "001", "005"]

lines = []
for s in prio:
    if s not in man.index:
        continue
    t1 = man.loc[s, "t1"]
    if not isinstance(t1, str) or not t1:
        continue
    src = Path(t1)
    dst = T1DIR / f"sub-{s}_T1w.nii.gz"
    if not dst.exists():
        shutil.copy2(src, dst)
    wsl = ("/mnt/c/Users/hz3752/vcp-derivatives/fs_batch/t1/"
           f"sub-{s}_T1w.nii.gz")
    lines.append(f"sub-{s}\t{wsl}")

(BATCH / "recon_list.tsv").write_text("\n".join(lines) + "\n",
                                      encoding="utf-8", newline="\n")
print(f"{len(lines)} T1s staged -> {T1DIR}")
