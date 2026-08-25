"""Configuration loading and shared constants for the VCP pipeline."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

_THIS_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = _THIS_DIR.parent / "config.yaml"

# KIT <-> MNE channel naming at NYUAD (matches
# pipeline/mne_pipelines/kit_general_pipelines/utilities.py)
TRIG_MNE = ["MISC 001", "MISC 002", "MISC 003", "MISC 004",
            "MISC 005", "MISC 006", "MISC 007", "MISC 008"]
TRIG_KIT = [224, 225, 226, 227, 228, 229, 230, 231]
KIT_FROM_MNE = dict(zip(TRIG_MNE, TRIG_KIT))
MNE_FROM_KIT = dict(zip(TRIG_KIT, TRIG_MNE))

# semantic mapping (current task version, sub-002..sub-033)
CH_EXP_START = 224
CH_FIXATION = 225
CH_PREVIEW = {226: 1, 227: 2, 228: 3, 229: 4}   # channel -> crowding level
CH_TARGET = 230
CH_QUESTION = 231

EVENT_ID = {
    "fixation": 30,
    "preview/crwd1": 1,
    "preview/crwd2": 2,
    "preview/crwd3": 3,
    "preview/crwd4": 4,
    "target": 10,
    "question": 20,
}
PREVIEW_CODES = {1: "preview/crwd1", 2: "preview/crwd2",
                 3: "preview/crwd3", 4: "preview/crwd4"}


class Cfg:
    """Thin wrapper around the YAML config with resolved paths."""

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path else DEFAULT_CONFIG
        with open(self.path, "r", encoding="utf-8") as f:
            self.d = yaml.safe_load(f)

        proj = self.d["project"]
        self.bids_root = Path(proj["bids_root"])
        self.deriv_root = Path(os.environ.get("VCP_DERIV",
                                              proj["derivatives_root"]))
        self.pipeline_root = Path(proj["pipeline_root"])
        self.task = proj.get("task", "visualcrowdpreview")
        self.n_jobs = int(self.d.get("execution", {}).get("n_jobs", 1))

        self.deriv_root.mkdir(parents=True, exist_ok=True)

    # ---------- derivative paths ----------
    def p(self, *parts) -> Path:
        out = self.deriv_root.joinpath(*parts)
        out.parent.mkdir(parents=True, exist_ok=True)
        return out

    def subj_dir(self, stage: str, sub: str) -> Path:
        out = self.deriv_root / stage / f"sub-{sub}"
        out.mkdir(parents=True, exist_ok=True)
        return out

    @property
    def manifest_csv(self) -> Path:
        return self.deriv_root / "manifest" / "manifest.csv"

    # ---------- config sections ----------
    @property
    def subjects_cfg(self) -> dict:
        return self.d.get("subjects", {})

    @property
    def prep(self) -> dict:
        return self.d.get("preprocessing", {})

    @property
    def epochs_cfg(self) -> dict:
        return self.d.get("epochs", {})

    @property
    def source_cfg(self) -> dict:
        return self.d.get("source", {})

    @property
    def stats_cfg(self) -> dict:
        return self.d.get("stats", {})

    @property
    def overrides(self) -> dict:
        return self.d.get("manifest_overrides", {}) or {}

    @property
    def n_trials_expected(self) -> int:
        return int(self.d.get("triggers", {}).get("n_trials_expected", 320))


def load_manifest(cfg: Cfg):
    """Return the manifest as DataFrame indexed by zero-padded subject id."""
    import pandas as pd
    if not cfg.manifest_csv.exists():
        raise FileNotFoundError(
            f"Manifest not found at {cfg.manifest_csv}. Run stage 00 first.")
    man = pd.read_csv(cfg.manifest_csv, dtype={"subject": str})
    man["subject"] = man["subject"].str.zfill(3)
    return man.set_index("subject", drop=False)


def subject_list(cfg: Cfg, man=None, need: list[str] | None = None):
    """Subjects selected by config include/exclude, optionally requiring
    non-empty manifest columns listed in `need`."""
    if man is None:
        man = load_manifest(cfg)
    inc = [s.zfill(3) for s in (cfg.subjects_cfg.get("include") or [])]
    exc = {s.zfill(3) for s in (cfg.subjects_cfg.get("exclude") or [])}
    subs = list(man.index) if not inc else [s for s in man.index if s in inc]
    subs = [s for s in subs if s not in exc]
    if need:
        keep = []
        for s in subs:
            row = man.loc[s]
            if all(isinstance(row.get(c), str) and row.get(c) for c in need):
                keep.append(s)
        subs = keep
    return subs
