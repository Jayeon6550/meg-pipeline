#!/usr/bin/env python
"""VCP pipeline orchestrator.

Usage (Windows PowerShell, from this folder):
  & "C:/ProgramData/mne-python/1.9.0_0/python.exe" run_pipeline.py --stage audit
  & "...python.exe" run_pipeline.py --stage events --subjects 009 024
  & "...python.exe" run_pipeline.py --stage all

Stages: audit, behav-convert (MATLAB), convert-qc, events, preproc, evoked,
        sensor-stats, source-setup, inverse, source-stats, behavior, report,
        all (= everything in order except behav-convert)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vcp.config import Cfg  # noqa: E402


def behav_convert(cfg: Cfg):
    matlab = cfg.d.get("execution", {}).get("matlab", "matlab")
    mdir = Path(__file__).resolve().parent / "matlab"
    out_dir = cfg.deriv_root / "behav"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = (f"cd('{mdir.as_posix()}'); "
           f"convert_mat_tables('{cfg.manifest_csv.as_posix()}',"
           f"'{out_dir.as_posix()}'); exit")
    print("Running MATLAB conversion (this opens no window)...")
    r = subprocess.run([matlab, "-batch", cmd], capture_output=True,
                       text=True, timeout=3600)
    print(r.stdout[-4000:])
    if r.returncode != 0:
        print(r.stderr[-2000:])
        raise SystemExit("MATLAB conversion failed")


STAGES = ["audit", "behav-convert", "convert-qc", "events", "preproc",
          "evoked", "sensor-stats", "source-setup", "inverse",
          "source-stats", "behavior", "report"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", required=True,
                    choices=STAGES + ["all"])
    ap.add_argument("--subjects", nargs="*", default=None,
                    help="zero-padded ids, e.g. 009 024 (default: config)")
    ap.add_argument("--config", default=None)
    args = ap.parse_args()

    cfg = Cfg(args.config)
    subs = [s.zfill(3) for s in args.subjects] if args.subjects else None

    def run(stage):
        print(f"\n{'='*60}\nSTAGE: {stage}\n{'='*60}")
        if stage == "audit":
            from vcp import s00_audit
            s00_audit.main(args.config)
        elif stage == "behav-convert":
            behav_convert(cfg)
        elif stage == "convert-qc":
            from vcp import s01_convert
            s01_convert.main(args.config, subs)
        elif stage == "events":
            from vcp import s02_events
            s02_events.main(args.config, subs)
        elif stage == "preproc":
            from vcp import s03_preprocess
            s03_preprocess.main(args.config, subs)
        elif stage == "evoked":
            from vcp import s05_evoked
            s05_evoked.main(args.config, subs)
        elif stage == "sensor-stats":
            from vcp import s06_sensor_stats
            s06_sensor_stats.main(args.config, subs)
        elif stage == "source-setup":
            from vcp import s07_source_setup
            s07_source_setup.main(args.config, subs)
        elif stage == "inverse":
            from vcp import s08_inverse
            s08_inverse.main(args.config, subs)
        elif stage == "source-stats":
            from vcp import s09_source_stats
            s09_source_stats.main(args.config, subs)
        elif stage == "behavior":
            from vcp import s10_behavior
            s10_behavior.main(args.config, subs)
        elif stage == "report":
            from vcp import s11_report
            s11_report.main(args.config, subs)

    if args.stage == "all":
        for st in ["audit", "events", "preproc", "evoked", "sensor-stats",
                   "source-setup", "inverse", "source-stats", "behavior",
                   "report"]:
            run(st)
    else:
        run(args.stage)


if __name__ == "__main__":
    main()
