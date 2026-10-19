"""
Run the complete audio-visual-motor source-localization pipeline.

Usage
-----
    python run_all.py                # run every stage
    python run_all.py 04 05          # run only stages 04 and 05
    python run_all.py --from 03      # run stage 03 onwards
    python run_all.py --list

Each stage is executed in its own subprocess so that a failure is contained and
the traceback lands in logs/<stage>.log alongside the console output.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import avm_config as cfg  # noqa: E402

STAGES = [
    ("01", "s01_extract_events.py", "Trigger extraction and validation"),
    ("02", "s02_preprocess.py", "Preprocessing, epoching, evoked, covariance"),
    ("03", "s03_coregistration.py", "Coregistration, BEM, forward solution"),
    ("04", "s04_source.py", "dSPM / eLORETA / LCMV source reconstruction"),
    ("05", "s05_statistics.py", "Cluster permutation statistics"),
    ("06", "s06_figures_2d.py", "Figures 1-4, 6, 8"),
    ("07", "s07_figures_3d.py", "Figures 5, 7 (cortical surfaces)"),
    ("08", "s08_manuscript.py", "Assemble the manuscript"),
    ("09", "s09_verify.py", "Independent verification of every headline number"),
]

CODE = Path(__file__).resolve().parent


def run(stage, script, desc):
    cfg.banner(f"Stage {stage}: {desc}")
    log = cfg.LOG_DIR / f"s{stage}.log"
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as fh:
        proc = subprocess.run([sys.executable, "-u", str(CODE / script)],
                              stdout=fh, stderr=subprocess.STDOUT)
    dt = time.time() - t0
    status = "OK" if proc.returncode == 0 else f"FAILED ({proc.returncode})"
    print(f"  {status} in {dt / 60:.1f} min -> {log}")
    if proc.returncode != 0:
        print(log.read_text(encoding="utf-8", errors="ignore")[-3000:])
    return proc.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stages", nargs="*", help="stage numbers to run")
    ap.add_argument("--from", dest="start", help="run from this stage onwards")
    ap.add_argument("--list", action="store_true", help="list stages and exit")
    args = ap.parse_args()

    if args.list:
        for s, script, desc in STAGES:
            print(f"  {s}  {script:26s} {desc}")
        return 0

    todo = STAGES
    if args.stages:
        todo = [s for s in STAGES if s[0] in args.stages]
    elif args.start:
        idx = [i for i, s in enumerate(STAGES) if s[0] == args.start]
        todo = STAGES[idx[0]:] if idx else STAGES

    t0 = time.time()
    for stage, script, desc in todo:
        if run(stage, script, desc) != 0:
            print(f"\nAborted at stage {stage}.")
            return 1
    print(f"\nPipeline finished in {(time.time() - t0) / 60:.1f} min.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
