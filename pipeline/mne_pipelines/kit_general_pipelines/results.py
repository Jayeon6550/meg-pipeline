# results.py
# Open any output of the KIT general pipeline from Python, and the code behind
# every figure and table of the report.
#
# The report shows, under each figure and table, a "Reproduce in Python" block
# built by this module: the files the figure came from and a snippet that loads
# them with the ``Results`` class and draws the same thing with MNE-Python and
# matplotlib, ready to be restyled and saved as a vector file for a paper.
#
# Quick start (any Python with MNE and the repository on ``PYTHONPATH``)::
#
#     import os
#     from pathlib import Path
#     from pipeline.mne_pipelines.kit_general_pipelines.results import Results
#     res = Results(bids_root=Path(os.environ["MEG_DATA"]) / "epilepsy-project")
#     # or Results("<the YAML the pipeline ran with>"), resolved as the stages do
#     res.stages()                          # stages with outputs, as a table
#     res.table(18)                         # a stage's summary table (pandas)
#     rec = res.recording("0989", task="flippedsquares", run="01")
#     evoked = rec.evoked("224")            # mne.Evoked of one event code
#     stc = rec.stc("flippedsquares_reversal_to_a")   # dSPM estimate on fsaverage
#     sub = res.subject("0989")
#     dip, record = sub.dipole("visual_reversal_bilateral", "left")
#
# Everything is located through the stage summary tables (the CSV each stage
# writes), never by guessing file names, so the module follows any dataset and
# any renaming of the derivative folders that the stages themselves understand.
# The summaries hold the absolute paths of the machine that ran the stage;
# ``Results.local`` re-anchors them on the dataset as found here, so the same
# code runs on every machine. The snippets never contain a user-specific path:
# the dataset is reached through ``$MEG_DATA`` (``project.root_env``).
# Nothing here writes to the dataset.

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

# Stage number -> (derivative folder, summary table), in order of execution. The names a folder had
# before are listed after the current one (first the name before the 2026-11-25 renumbering, then the
# names before 2026-10) and used when only they exist. A number was reused by another stage (stage 8
# was the events, now the ICA), a whole folder name never, so an old folder cannot be read as another stage.
STAGES: dict[int, tuple[tuple[str, ...], str]] = {
    1: (("1-kit_count_sanity_check_single_channel", "sanity_check"), "sanity_check_overview.csv"),
    2: (("2-kit_con_to_fif", "2-kit_con_to_fif_manual", "kit2fiff"), "kit2fiff_summary.csv"),
    3: (("3-kit_compute_events_single_channel", "8-kit_compute_events_single_channel",
         "5-kit_compute_events_single_channel", "triggers_to_events"), "auto_events_index.csv"),
    4: (("4-kit_photodiode_timing", "23-kit_photodiode_timing"), "photodiode_summary.csv"),
    5: (("5-kit_fif_plot_headshape_sensor_alignment", "3-kit_fif_plot_headshape_sensor_alignment",
         "2-a-kit_fif_plot_headshape_sensor_alignment", "sensor_digitization_coregistration"), "alignment_summary.csv"),
    6: (("6-kit_head_movement", "4-kit_head_movement", "2-b-kit_head_movement"), "head_movement_summary.csv"),
    7: (("7-kit_detect_bad_channels", "5-kit_detect_bad_channels", "3-a-kit_detect_bad_channels"),
         "bad_channels_summary.csv"),
    8: (("8-kit_ica", "6-kit_ica", "3-b-kit_ica"), "ica_summary.csv"),
    9: (("9-kit_apply_filters", "7-kit_apply_filters", "4-kit_apply_filters", "filtered_data"), "filter_summary.csv"),
    10: (("10-kit_evoked_response_single_channel", "9-kit_evoked_response_single_channel",
          "6-kit_evoked_response_single_channel", "epochs_evoked"), "epochs_evoked_summary.csv"),
    11: (("11-kit_time_frequency", "22-kit_time_frequency"), "time_frequency_summary.csv"),
    12: (("12-kit_sleep_spectra", "21-kit_sleep_spectra"), "spectra_summary.csv"),
    13: (("13-freesurfer_reconstruction", "10-freesurfer_reconstruction",
          "7-freesurfer_reconstruction"), "freesurfer_summary.csv"),
    14: (("14-freesurfer_qc", "11-freesurfer_qc", "7-a-freesurfer_qc"), "freesurfer_qc_summary.csv"),
    15: (("15-kit_mri_coreg", "12-kit_mri_coreg", "8-kit_mri_coreg"), "coreg_summary.csv"),
    16: (("16-kit_auto_coreg", "13-kit_auto_coreg", "8-a-kit_auto_coreg"), "auto_coreg_summary.csv"),
    17: (("17-kit_forward_model", "14-kit_forward_model", "9-kit_forward_model"), "forward_summary.csv"),
    18: (("18-kit_inverse_solution", "15-kit_inverse_solution", "10-kit_inverse_solution"), "inverse_summary.csv"),
    20: (("20-kit_dipole_fit",), "dipole_fit_summary.csv"),
    21: (("21-kit_group_source", "16-kit_group_source", "11-kit_group_source"), "group_source_summary.csv"),
    22: (("22-kit_cluster_stats", "17-kit_cluster_stats", "12-kit_cluster_stats"), "cluster_stats_summary.csv"),
    23: (("23-kit_rsa_decoding", "18-kit_rsa_decoding", "13-kit_rsa_decoding"), "rsa_decoding_summary.csv"),
    24: (("24-kit_source_movie", "19-kit_source_movie"), "source_movie_summary.csv"),
}
STAGE_TITLES = {
    1: "trigger sanity check", 2: "KIT to FIF conversion", 3: "events", 4: "photodiode timing",
    5: "sensor alignment", 6: "head movement", 7: "bad channels", 8: "ICA", 9: "filtering", 10: "epochs and evoked",
    11: "time-frequency", 12: "spectra", 13: "FreeSurfer", 14: "FreeSurfer QC", 15: "MRI coregistration (manual)",
    16: "MRI coregistration (automatic)", 17: "forward model", 18: "inverse solution", 20: "dipole fits",
    21: "group source", 22: "cluster statistics", 23: "RSA and decoding", 24: "source frames",
}
_ENTITY_NAMES = {"sub": "subject", "ses": "session", "task": "task", "run": "run", "acq": "acq", "split": "split",
                 "proc": "proc", "cond": "condition", "fit": "fit", "hemi": "hemi", "contrast": "contrast",
                 "space": "space", "desc": "desc", "ev": "code"}
# An entity starts at the beginning of the name or after "_"; its value runs to the next
# entity (pipeline condition, fit and contrast names contain underscores, so a value is
# not cut at "_" unless a known key follows).
_ENTITY_START = re.compile(r"(?:^|_)(" + "|".join(_ENTITY_NAMES) + r")-")
_SUFFIXES = (".fif.json", ".nii.gz", ".fif", ".png", ".jpg", ".jpeg", ".svg", ".pdf", ".tsv", ".csv", ".json",
             ".eve", ".dip", ".npz", ".h5", ".stc", ".html", ".gif", ".mp4", ".txt", ".yml", ".log",
             ".con", ".sqd", ".mrk", ".elp", ".hsp", ".nii")
# BIDS labels of these entities are alphanumeric, so their value ends at the first "_"
# ("run-01_meg.con" -> run 01); the pipeline's own entities (cond, fit, contrast, desc)
# may contain underscores and run to the next entity.
_BIDS_LABEL_KEYS = {"sub", "ses", "task", "run", "acq", "split", "proc", "space", "hemi"}
_RECORDING_KEYS = ("subject", "session", "task", "run", "split", "proc")
_FAILED_STATUS = (r"^(error|fail|missing|blocked|no_|invalid|ambiguous|too_few|undefined|unavailable|not_saved|"
                  r"skipped_wrong|skipped_missing|recon_incomplete|incomplete|pending)")


def _norm(value) -> str:
    value = "" if value is None else str(value).strip()
    return "" if value.lower() in ("nan", "none", "n/a") else value


def _same(a, b) -> bool:
    """Entity equality: run '01' equals run 1 (stage 2 stores the number, the file names the zero-padded label)."""
    a, b = _norm(a), _norm(b)
    if a.isdigit() and b.isdigit():
        return int(a) == int(b)
    return a == b


# Columns holding a path from which the recording's entities can be read when a
# stage table has no entity columns (stages 1, 5, 3) or incomplete ones (stage 2).
_PATH_COLUMNS = ("fif_out", "out_fif", "in_fif", "input_fif", "raw_in", "file", "con_path", "input", "stc",
                 "dip_file", "psd_tsv", "evoked_out", "epochs_out", "ica_fif", "record_json")


def _entity_view(frame: pd.DataFrame) -> pd.DataFrame:
    """A copy of a stage table with subject/session/task/run/split/proc columns filled from its file names."""
    view = frame.copy()
    path_cols = [c for c in _PATH_COLUMNS if c in view.columns]
    if not path_cols:
        return view
    derived = []
    for _, row in view.iterrows():
        ent = {}
        for col in path_cols:
            value = _norm(row.get(col))
            if value:
                ent = entities_of(value)
                if ent.get("subject"):
                    break
        derived.append(ent)
    for key in _RECORDING_KEYS:
        values = [d.get(key, "") for d in derived]
        if key not in view.columns:
            view[key] = values
        else:
            current = view[key].map(_norm)
            fill = [v if (not c or (key == "run" and c == "0")) else c for c, v in zip(current, values)]
            view[key] = fill
    return view


def entities_of(path: str | Path) -> dict[str, str]:
    """BIDS-style entities of a derivative file name (``sub-X_task-T_run-R_cond-C_desc-D``).

    The extension is removed first; a hemisphere suffix of a source estimate (``-lh``/``-rh``)
    is kept in the value of the last entity (``space='fsaverage-lh'``). When an entity appears
    twice (stage 24 frames: ``desc-dSPM..._desc-peakframe``) the last one wins.
    """
    name = Path(path).name
    for suffix in _SUFFIXES:
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
            break
    # stage 10 names its per-code files "_ev<code>" (no dash): read it as the entity ev-<code>
    name = re.sub(r"_ev(\d+)(?=_|$)", r"_ev-\1", name)
    starts = list(_ENTITY_START.finditer(name))
    out: dict[str, str] = {}
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(name)
        value = name[match.end():end]
        if match.group(1) == "ev":
            value = re.match(r"\d*", value).group(0)   # "_ev224_epo": the code only
        elif match.group(1) in _BIDS_LABEL_KEYS:
            value = value.split("_", 1)[0]
        if value:
            out[_ENTITY_NAMES[match.group(1)]] = value
    return out


def _newest_config_snapshot(bids_root: Path) -> dict:
    """The YAML the pipeline last ran with on this dataset: the newest ``configs/config_*.yml``
    any stage saved under ``derivatives`` (empty when there is none)."""
    import yaml
    snapshots = list((bids_root / "derivatives").glob("*/configs/config_*.yml"))
    for path in sorted(snapshots, key=lambda p: p.name, reverse=True):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                cfg = yaml.safe_load(handle) or {}
            if isinstance(cfg, dict) and cfg:
                return cfg
        except (OSError, ValueError):
            continue
    return {}


def _resolve_bids_root(config: str | Path | None, bids_root: str | Path | None) -> tuple[Path, Path | None, dict]:
    cfg: dict = {}
    config_path = Path(config).expanduser().resolve() if config else None
    if config_path is not None and config_path.is_file():
        import yaml
        with open(config_path, "r", encoding="utf-8") as handle:
            cfg = yaml.safe_load(handle) or {}
    if bids_root is not None:
        root = Path(os.path.expandvars(str(bids_root))).expanduser().resolve()
        if not cfg:
            cfg = _newest_config_snapshot(root)
        return root, config_path, cfg
    if config_path is None:
        raise ValueError("give a config path (the YAML the pipeline ran with) or bids_root")
    if not cfg:
        raise FileNotFoundError(f"config file not found: {config_path}")
    proj = cfg.get("project", {}) or {}
    root_override = proj.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
    else:
        env_name = proj.get("root_env", "MEG_DATA")
        env_val = os.getenv(env_name)
        if not env_val:
            raise EnvironmentError(f"{env_name} is not set and project.root_override is not in the config")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = config_path.parent / root
    return root.resolve() / str(proj["name"]), config_path, cfg


class Results:
    """The outputs of one dataset's pipeline run.

    ``Results(config)`` resolves the dataset like the stages do (``project.root_override``
    or ``$MEG_DATA`` plus ``project.name``); ``Results(bids_root=...)`` points at a
    dataset directly.
    """

    def __init__(self, config: str | Path | None = None, *, bids_root: str | Path | None = None):
        self.bids_root, self.config_path, self.config = _resolve_bids_root(config, bids_root)
        self.derivatives = self.bids_root / "derivatives"
        self._tables: dict[int, pd.DataFrame] = {}

    def __repr__(self) -> str:
        return f"Results({str(self.bids_root)!r})"

    def local(self, value) -> Path:
        """A file path recorded by a stage, as a path on this machine.

        The summaries hold the absolute paths of the machine that ran the stage
        (``C:\\Users\\<name>\\Box\\...``). When such a path does not exist here,
        its part from ``derivatives`` on (or after the dataset folder name) is
        re-anchored on this dataset, so the same code runs on any machine and
        any ``$MEG_DATA``. ``${MEG_DATA}``-style variables are expanded.
        """
        text = os.path.expandvars(_norm(value))
        if not text:
            raise FileNotFoundError("empty path in the summary")
        path = Path(text).expanduser()
        if path.exists():
            return path
        parts = [p for p in re.split(r"[\\/]+", text) if p]
        for anchor in ("derivatives",):
            if anchor in parts:
                i = len(parts) - 1 - parts[::-1].index(anchor)
                candidate = self.bids_root.joinpath(*parts[i:])
                if candidate.exists():
                    return candidate
        name = self.bids_root.name
        if name in parts:
            i = len(parts) - 1 - parts[::-1].index(name)
            candidate = self.bids_root.joinpath(*parts[i + 1:])
            if candidate.exists():
                return candidate
        return path

    # ---- stages and tables -------------------------------------------------
    def stage_dir(self, stage: int | str) -> Path:
        """The derivative folder of a stage (number or folder name)."""
        if isinstance(stage, str) and not stage.isdigit():
            return self.derivatives / stage
        folders, _ = STAGES[int(stage)]
        for name in folders:
            if (self.derivatives / name).is_dir():
                return self.derivatives / name
        return self.derivatives / folders[0]

    def summary_path(self, stage: int | str) -> Path:
        if isinstance(stage, str) and not stage.isdigit():
            number = next((n for n, (folders, _) in STAGES.items() if stage in folders), None)
            if number is None:
                raise KeyError(f"unknown stage folder {stage!r}")
            stage = number
        return self.stage_dir(stage) / STAGES[int(stage)][1]

    def table(self, stage: int | str) -> pd.DataFrame:
        """The summary table a stage wrote (one row per recording / condition / fit), as text columns."""
        number = int(stage) if (isinstance(stage, int) or str(stage).isdigit()) else next(
            n for n, (folders, _) in STAGES.items() if stage in folders)
        if number not in self._tables:
            path = self.summary_path(number)
            if not path.is_file():
                raise FileNotFoundError(f"stage {number} has no summary table yet ({path})")
            frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
            frame.attrs["source_csv"] = str(path)
            self._tables[number] = frame
        return self._tables[number]

    def stages(self) -> pd.DataFrame:
        """Which stages have outputs: number, name, folder, rows of the summary, last run."""
        rows = []
        for number, (folders, csv_name) in STAGES.items():
            path = self.summary_path(number)
            if not path.is_file():
                continue
            frame = self.table(number)
            last = max((_norm(v) for v in frame.get("timestamp", pd.Series([], dtype=str))), default="")
            rows.append({"stage": number, "analysis": STAGE_TITLES.get(number, ""), "folder": self.stage_dir(number).name,
                         "rows": len(frame), "last_run": last})
        return pd.DataFrame(rows, columns=["stage", "analysis", "folder", "rows", "last_run"])

    def rows(self, stage: int | str, **entities) -> pd.DataFrame:
        """Rows of a stage table matching BIDS entities (subject='0989', task='sleep', run='01', ...).

        Entity columns missing from a stage table are read from its file names, so every stage
        can be filtered the same way.
        """
        frame = _entity_view(self.table(stage))
        mask = pd.Series(True, index=frame.index)
        for key, value in entities.items():
            if value is None or key not in frame.columns:
                continue
            mask &= frame[key].map(lambda v, value=value: _same(v, value))
        return frame[mask]

    def config_snapshot(self, stage: int | str) -> dict:
        """The YAML the stage last ran with (its newest ``configs/config_*.yml``)."""
        import yaml
        folder = self.stage_dir(stage)
        candidates = sorted((folder / "configs").glob("config_*.yml")) + sorted(folder.glob("config_*.yml"))
        if not candidates:
            return {}
        with open(candidates[-1], "r", encoding="utf-8") as handle:
            return yaml.safe_load(handle) or {}

    # ---- recordings and subjects ------------------------------------------
    def recordings(self, stage: int = 10, include_failed: bool = False, **entities) -> list["Recording"]:
        """Recordings a stage processed (default: those with evoked responses), filtered by entities.

        Rows whose status is a failure or a skip for a missing input (no events,
        missing epochs, ...) are left out unless ``include_failed`` is set.
        """
        seen, out = set(), []
        frame = self.rows(stage, **entities)
        if not include_failed and "status" in frame.columns:
            frame = frame[~frame["status"].map(_norm).str.lower().str.match(_FAILED_STATUS)]
        for _, row in frame.iterrows():
            ent = {k: _norm(row.get(k)) for k in _RECORDING_KEYS if _norm(row.get(k))}
            if "subject" not in ent or "task" not in ent:
                continue
            key = tuple(sorted(ent.items()))
            if key in seen:
                continue
            seen.add(key)
            out.append(Recording(self, ent))
        return out

    def recording(self, subject: str, task: str, run: str | None = None, session: str | None = None,
                  **more) -> "Recording":
        """One recording by its entities; run and session may be left out when unambiguous."""
        wanted = {"subject": _strip(subject, "sub-"), "task": task}
        if run is not None:
            wanted["run"] = _strip(run, "run-")
        if session is not None:
            wanted["session"] = _strip(session, "ses-")
        wanted.update({k: str(v) for k, v in more.items()})
        matches = []
        for stage in (10, 9, 2, 12, 7, 8, 3):
            try:
                found = self.recordings(stage, **wanted)
            except FileNotFoundError:
                continue
            for rec in found:
                if rec.entities not in [m.entities for m in matches]:
                    matches.append(rec)
            if matches:
                break
        if not matches:
            return Recording(self, wanted)
        if len(matches) > 1:
            names = ", ".join(m.stem for m in matches)
            raise ValueError(f"{len(matches)} recordings match {wanted}; give run/session: {names}")
        return matches[0]

    def subjects(self) -> list[str]:
        labels = set()
        for number in STAGES:
            try:
                frame = self.table(number)
            except FileNotFoundError:
                continue
            if "subject" in frame.columns:
                labels |= {_norm(v) for v in frame["subject"] if _norm(v) and _norm(v) != "group"}
        return sorted(labels)

    def subject(self, label: str) -> "Subject":
        return Subject(self, _strip(label, "sub-"))

    def conditions(self) -> pd.DataFrame:
        """Condition names and event codes known to the source stages (from stage 18)."""
        frame = self.rows(18)
        cols = [c for c in ("task", "condition", "code") if c in frame.columns]
        return frame[cols].drop_duplicates().reset_index(drop=True)

    # ---- group level --------------------------------------------------------
    @property
    def template_subjects_dir(self) -> Path:
        """SUBJECTS_DIR holding fsaverage, looked up as the source stages do (``source_common.template_subjects_dir``)."""
        if getattr(self, "_template_dir", None) is None:
            from . import source_common
            self._template_dir = source_common.template_subjects_dir(self.config, self.bids_root)
        return self._template_dir

    def _condition_catalog(self):
        """The condition names of the stages (``events.conditions``), built once."""
        if getattr(self, "_catalog", None) is None:
            from . import source_common
            self._catalog = source_common.ConditionCatalog(self.config, self.bids_root)
        return self._catalog

    def group_stc(self, name: str, kind: str = "condition"):
        """Grand average (kind='condition') or contrast (kind='contrast') of stage 21, on fsaverage."""
        import mne
        row = self._one(self.rows(21, kind=kind, name=name), f"group {kind} {name!r}")
        return mne.read_source_estimate(str(self._stc_base(row["stc"])), subject="fsaverage")

    def _stc_base(self, value) -> Path:
        """An STC recorded without its -lh.stc / -rh.stc suffix, re-anchored like ``local``."""
        base = _norm(value)
        lh = self.local(base + "-lh.stc")
        return Path(str(lh)[: -len("-lh.stc")]) if str(lh).endswith("-lh.stc") else Path(base)

    def group_labels(self, name: str, kind: str = "condition") -> pd.DataFrame:
        row = self._one(self.rows(21, kind=kind, name=name), f"group {kind} {name!r}")
        return pd.read_csv(self.local(row["labels_mean_tsv"]), sep="\t")

    def cluster_test(self, contrast: str, level: str = "source") -> dict:
        """Stage 22 outputs of one test: the row, tobs.npz arrays and clusters.json."""
        row = self._one(self.rows(22, level=level, contrast=contrast), f"cluster test {level} {contrast!r}")
        out_dir = self.stage_dir(22) / "group" / level / f"contrast-{contrast}"
        result = {"row": row.to_dict(), "dir": out_dir}
        if (out_dir / "tobs.npz").is_file():
            result.update(dict(np.load(out_dir / "tobs.npz", allow_pickle=True)))
        if (out_dir / "clusters.json").is_file():
            result["clusters"] = json.loads((out_dir / "clusters.json").read_text(encoding="utf-8"))
        return result

    def rsa(self, subject: str | None = None) -> dict:
        """Stage 23 RSA outputs: the RDMs (npz) and the RSA time courses (tsv), group or one subject."""
        if subject is None:
            group = self.stage_dir(23) / "group"
            return {"rdm": dict(np.load(group / "rdm_group.npz", allow_pickle=True)) if (group / "rdm_group.npz").is_file() else {},
                    "rsa": pd.read_csv(group / "rsa_group.tsv", sep="\t") if (group / "rsa_group.tsv").is_file() else None}
        sub_dir = self.stage_dir(23) / f"sub-{_strip(subject, 'sub-')}"
        rdm = sub_dir / f"sub-{_strip(subject, 'sub-')}_desc-rdm.npz"
        rsa = sub_dir / f"sub-{_strip(subject, 'sub-')}_desc-rsa.tsv"
        return {"rdm": dict(np.load(rdm, allow_pickle=True)) if rdm.is_file() else {},
                "rsa": pd.read_csv(rsa, sep="\t") if rsa.is_file() else None}

    def decoding(self, contrast: str, subject: str | None = None):
        """Stage 23 decoding scores over time (tsv) and, per subject, the temporal generalisation matrix."""
        if subject is None:
            path = self.stage_dir(23) / "group" / f"decoding_{contrast}.tsv"
            return pd.read_csv(path, sep="\t") if path.is_file() else None
        sub_dir = self.stage_dir(23) / f"sub-{_strip(subject, 'sub-')}"
        tsv = sub_dir / f"sub-{_strip(subject, 'sub-')}_contrast-{contrast}_desc-decoding.tsv"
        npz = sub_dir / f"sub-{_strip(subject, 'sub-')}_contrast-{contrast}_desc-generalization.npz"
        return {"scores": pd.read_csv(tsv, sep="\t") if tsv.is_file() else None,
                "generalization": dict(np.load(npz, allow_pickle=True)) if npz.is_file() else {}}

    # ---- helpers ------------------------------------------------------------
    @staticmethod
    def _one(frame: pd.DataFrame, what: str) -> pd.Series:
        """The last row that did not fail (statuses are stage specific: a failure starts with
        error/fail/missing/blocked/no_/invalid/ambiguous/too_few/undefined/unavailable/skipped_wrong)."""
        if "status" in frame.columns:
            good = ~frame["status"].map(_norm).str.lower().str.match(_FAILED_STATUS)
            if good.any():
                frame = frame[good]
            else:
                raise FileNotFoundError(f"no completed row for {what} (statuses: {sorted(set(frame['status']))})")
        if frame.empty:
            raise FileNotFoundError(f"no row for {what}")
        return frame.iloc[-1]


def _strip(value, prefix: str) -> str:
    value = str(value)
    return value[len(prefix):] if value.startswith(prefix) else value


@dataclass
class Recording:
    """One MEG recording (subject, session, task, run ...) and its outputs across the stages."""
    results: Results
    entities: dict[str, str]

    @property
    def subject(self) -> str:
        return self.entities["subject"]

    @property
    def stem(self) -> str:
        parts = [f"sub-{self.entities['subject']}"]
        for key, tag in (("session", "ses"), ("task", "task"), ("run", "run"), ("split", "split"), ("proc", "proc")):
            if self.entities.get(key):
                parts.append(f"{tag}-{self.entities[key]}")
        return "_".join(parts)

    def __repr__(self) -> str:
        return f"Recording({self.stem})"

    def rows(self, stage: int | str, **more) -> pd.DataFrame:
        wanted = {k: v for k, v in self.entities.items() if k in _RECORDING_KEYS}
        wanted.update(more)
        return self.results.rows(stage, **wanted)

    def row(self, stage: int | str, **more) -> pd.Series:
        return Results._one(self.rows(stage, **more), f"{self.stem} in stage {stage}")

    # files ------------------------------------------------------------------
    def path(self, stage: int | str, column: str, **more) -> Path:
        """A file the stage summary names for this recording (column of its table)."""
        value = _norm(self.row(stage, **more).get(column))
        if not value:
            raise FileNotFoundError(f"{self.stem}: stage {stage} has no {column}")
        return self.results.local(value)

    @property
    def converted_fif(self) -> Path:
        return self.path(2, "fif_out")

    @property
    def filtered_fif(self) -> Path:
        return self.path(9, "out_fif")

    @property
    def events_eve(self) -> Path:
        return self.path(3, "events_eve")

    @property
    def evoked_fif(self) -> Path:
        return self.path(10, "evoked_out")

    # loaders ----------------------------------------------------------------
    def raw(self, kind: str = "filtered", preload: bool = False):
        """mne.io.Raw: kind='filtered' (stage 9, bad channels marked, ICA applied, filtered) or 'converted' (stage 2)."""
        import mne
        path = self.filtered_fif if kind == "filtered" else self.converted_fif
        return mne.io.read_raw_fif(str(path), preload=preload, verbose=False)

    def events(self) -> tuple[np.ndarray, dict[str, int]]:
        """Stage-3 events (sample, 0, code) and the condition names of the codes as event_id.

        Names follow the stages (``events.conditions`` of the config through
        ``source_common.ConditionCatalog``, then the names stage 18 wrote); a
        code without a name keeps its number.
        """
        import mne
        events = mne.read_events(str(self.events_eve))
        present = {int(c) for c in np.unique(events[:, 2])} if len(events) else set()
        names = {}
        try:
            catalog = self.results._condition_catalog()
            for code in sorted(present):
                name = catalog.name(str(code), {"entities": dict(self.entities)})
                if name and not name.startswith("code-") and not name.endswith(f"code-{code}"):
                    names[name] = code
        except Exception:  # noqa: BLE001  (no catalogue: fall back to stage 18)
            pass
        try:
            for _, row in self.rows(18).iterrows():
                code, name = _norm(row.get("code")), _norm(row.get("condition"))
                if code.isdigit() and name and int(code) not in names.values():
                    names[name] = int(code)
        except FileNotFoundError:
            pass
        names = {name: code for name, code in names.items() if code in present}
        named = set(names.values())
        names.update({str(c): c for c in sorted(present - named)})   # codes without a condition name: their number
        return events, names

    def events_table(self) -> pd.DataFrame:
        """The per-event detail table of stage 3 (sample, onset, channel, pulse width ...)."""
        return pd.read_csv(self.path(3, "detail_tsv"), sep="\t")

    def epochs(self, code: str, preload: bool = True):
        """mne.Epochs of one event code (stage 10)."""
        import mne
        return mne.read_epochs(str(self.path(10, "epochs_out", ev_code=str(code))), preload=preload, verbose=False)

    def evokeds(self) -> dict[str, Any]:
        """All evoked responses of the recording, keyed by event code (stage 10)."""
        import mne
        out = {}
        for evoked in mne.read_evokeds(str(self.evoked_fif), verbose=False):
            comment = str(evoked.comment or "")
            out[comment[5:] if comment.startswith("code-") else comment] = evoked
        return out

    def evoked(self, code: str):
        """mne.Evoked of one event code or condition name (stage 10)."""
        evokeds = self.evokeds()
        key = str(code)
        if key not in evokeds:
            _, names = self.events()
            if key in names:
                key = str(names[key])
        if key not in evokeds:
            raise KeyError(f"{self.stem}: no evoked for {code!r}; available: {sorted(evokeds)}")
        return evokeds[key]

    def condition_code(self, condition: str) -> str:
        """Event code of a condition name (stage 18 naming), or the code itself."""
        if str(condition).isdigit():
            return str(condition)
        rows = self.rows(18, condition=condition)
        if rows.empty:
            raise KeyError(f"{self.stem}: unknown condition {condition!r}")
        return _norm(rows.iloc[0]["code"])

    def bad_channels(self) -> dict:
        """Stage-7 record: final list, candidates, review, metrics table path."""
        record = json.loads(self.path(7, "record_json").read_text(encoding="utf-8"))
        return record

    def bad_channel_metrics(self) -> pd.DataFrame:
        return pd.read_csv(self.path(7, "metrics_tsv"), sep="\t")

    def ica(self):
        """(mne.preprocessing.ICA, record dict) of stage 8; record['exclude'] are the removed components."""
        from mne.preprocessing import read_ica
        ica = read_ica(str(self.path(8, "ica_fif")), verbose=False)
        record = json.loads(self.path(8, "record_json").read_text(encoding="utf-8"))
        ica.exclude = [int(i) for i in record.get("exclude", [])]
        return ica, record

    def ica_scores(self) -> pd.DataFrame:
        return pd.read_csv(self.path(8, "scores_tsv"), sep="\t")

    def noise_cov(self):
        import mne
        return mne.read_cov(str(self._inverse_dir() / f"{self.stem}_desc-noise_cov.fif"), verbose=False)

    def forward(self):
        import mne
        return mne.read_forward_solution(str(self.path(17, "fwd_fif")), verbose=False)

    def inverse(self):
        from mne.minimum_norm import read_inverse_operator
        method = _norm(self.row(18).get("method")) or "dSPM"
        return read_inverse_operator(str(self._inverse_dir() / f"{self.stem}_desc-{method}_inv.fif"), verbose=False)

    def _inverse_dir(self) -> Path:
        return self.results._stc_base(self.row(18)["stc"]).parent

    def stc(self, condition: str):
        """mne.SourceEstimate (stage 18, on fsaverage) of a condition name or event code."""
        import mne
        rows = self.rows(18, condition=condition) if not str(condition).isdigit() else self.rows(18, code=str(condition))
        row = Results._one(rows, f"{self.stem} estimate of {condition!r}")
        return mne.read_source_estimate(str(self.results._stc_base(row["stc"])), subject="fsaverage")

    def labels(self, condition: str) -> pd.DataFrame:
        """ROI time courses of a condition (stage 18, aparc labels)."""
        rows = self.rows(18, condition=condition)
        row = Results._one(rows, f"{self.stem} labels of {condition!r}")
        return pd.read_csv(self.results.local(row["labels_tsv"]), sep="\t")

    def coreg(self) -> dict:
        return self.results.subject(self.subject).coreg()

    # spectra (stage 12) ------------------------------------------------------
    def psd(self) -> pd.DataFrame:
        """Mean spectrum over sensors (stage 12): frequency and power columns."""
        return pd.read_csv(self.path(12, "psd_tsv"), sep="\t")

    def psd_sensors(self) -> dict:
        base = self.path(12, "psd_tsv")
        return dict(np.load(base.with_name(base.name.replace("_desc-psd.tsv", "_desc-psd_sensors.npz")), allow_pickle=True))

    def band_powers(self) -> pd.DataFrame:
        """Band powers over time (stage 12): one row per window."""
        return pd.read_csv(self.path(12, "timecourse_tsv"), sep="\t")

    def band_powers_sensors(self) -> pd.DataFrame:
        base = self.path(12, "psd_tsv")
        return pd.read_csv(base.with_name(base.name.replace("_desc-psd.tsv", "_desc-bandpower_sensors.tsv")), sep="\t")

    def spectrogram(self) -> dict:
        """Spectrum of every analysis window (stage 12): time_s, freqs, power (window x frequency)."""
        base = self.path(12, "psd_tsv")
        data = dict(np.load(base.with_name(base.name.replace("_desc-psd.tsv", "_desc-spectrogram.npz")), allow_pickle=True))
        return data

    # time-frequency (stage 11) --------------------------------------------
    def tfr(self, condition: str, kind: str = "power"):
        """Stage-11 time-frequency result of a condition as an ``AverageTFR``: kind='power'
        (not baseline-corrected: apply ``tfr.apply_baseline((tmin, 0), mode='logratio')``) or 'itc'.
        MNE's HDF5 file is read when it exists (h5io), else the npz + info FIF the stage always writes."""
        import mne
        from mne.time_frequency import AverageTFRArray
        rows = self.rows(11, condition=condition) if not str(condition).isdigit() else self.rows(11, code=str(condition))
        row = Results._one(rows, f"{self.stem} TFR of {condition!r}")
        h5 = self.results.local(row.get(f"{kind}_h5")) if _norm(row.get(f"{kind}_h5")) else None
        if h5 is not None and h5.is_file():
            try:
                out = mne.time_frequency.read_tfrs(h5)
                return out[0] if isinstance(out, list) else out
            except Exception:  # noqa: BLE001  (no h5io in this environment)
                pass
        data = np.load(self.results.local(row[f"{kind}_npz"]), allow_pickle=True)
        info = mne.io.read_info(self.results.local(row["info_fif"]), verbose=False)
        return AverageTFRArray(info, data["data"].astype(float), data["times"], data["freqs"],
                               nave=int(data["nave"]) or None, comment=str(data["comment"]), method="morlet")

    def tfr_bands(self, condition: str) -> pd.DataFrame:
        """Band power over time (stage 11): time + one column per band (baseline-corrected, mean over sensors)."""
        rows = self.rows(11, condition=condition) if not str(condition).isdigit() else self.rows(11, code=str(condition))
        row = Results._one(rows, f"{self.stem} band power of {condition!r}")
        return pd.read_csv(self.results.local(row["bandpower_tsv"]), sep="\t")


@dataclass
class Subject:
    results: Results
    label: str

    def __repr__(self) -> str:
        return f"Subject(sub-{self.label})"

    def coreg(self) -> dict:
        """The head-to-MRI transform the source stages use for this subject (``source.coregistration``
        policy: the reviewed stage-15 transform when complete, else the automatic stage-16 one):
        ``trans_fif``, ``mri_subject``, ``subjects_dir``, ``source`` ('manual'/'auto'), ``qa``."""
        from . import source_common
        coreg, message = source_common.coreg_for_subject(self.results.bids_root, self.results.config, self.label)
        if coreg is None:
            raise FileNotFoundError(f"sub-{self.label}: {message}")
        coreg = dict(coreg)
        coreg["trans_fif"] = self.results.local(coreg["trans_fif"])
        coreg["subjects_dir"] = self.results.local(coreg["subjects_dir"])
        return coreg

    def freesurfer_subjects_dir(self) -> Path:
        try:
            row = Results._one(self.results.rows(17, subject=self.label), "forward")
            if _norm(row.get("subjects_dir")):
                return self.results.local(row["subjects_dir"])
        except FileNotFoundError:
            pass
        cfg = self.results.config.get("freesurfer", {}) or {}
        if cfg.get("subjects_dir"):
            return Path(os.path.expandvars(str(cfg["subjects_dir"]))).expanduser()
        return self.results.stage_dir(13) / "subjects"

    def trans(self):
        import mne
        return mne.read_trans(str(self.coreg()["trans_fif"]))

    def recordings(self, **entities) -> list[Recording]:
        return self.results.recordings(subject=self.label, **entities)

    def dipole(self, fit: str, hemi: str = "all"):
        """(mne.Dipole over the fit window, the fit's JSON record) of stage 20."""
        import mne
        row = Results._one(self.results.rows(20, subject=self.label, fit=fit, hemi=hemi), f"dipole {fit} {hemi}")
        dip_file = self.results.local(row["dip_file"])
        dip = mne.read_dipole(str(dip_file), verbose=False)
        record_path = dip_file.parent / f"sub-{self.label}_fit-{fit}_desc-dipole.json"
        record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.is_file() else {}
        return dip, record

    def dipole_timecourse(self, fit: str, hemi: str = "all") -> pd.DataFrame:
        row = Results._one(self.results.rows(20, subject=self.label, fit=fit, hemi=hemi), f"dipole {fit} {hemi}")
        return pd.read_csv(self.results.local(row["timecourse_tsv"]), sep="\t")

    def dipole_evoked(self, fit: str):
        """The pooled evoked response a dipole fit was made from (its task's codes, nave weights)."""
        import mne
        _, record = self.dipole(fit, hemi=_norm(self.results.rows(20, subject=self.label, fit=fit).iloc[0]["hemi"]))
        spec = record.get("fit") or {}
        codes = [str(c) for c in (spec.get("codes") or [])]
        evokeds = []
        for rec in self.recordings(task=spec.get("task")):
            by_code = rec.evokeds()
            evokeds += [by_code[c] for c in (codes or sorted(by_code)) if c in by_code]
        if not evokeds:
            raise FileNotFoundError(f"sub-{self.label}: no evoked responses for fit {fit!r}")
        from . import source_common
        evoked = source_common.combine_evokeds_nave(evokeds)   # nave-weighted, bad channels interpolated as in stage 20
        evoked.pick(mne.pick_types(evoked.info, meg=True, ref_meg=False, exclude="bads"))
        return evoked

    def head_movement(self) -> pd.DataFrame:
        return self.results.rows(6, subject=self.label)

    def recon_qc(self) -> dict:
        path = self.results.stage_dir(14) / f"sub-{self.label}" / f"sub-{self.label}_desc-reconqc.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


# ---------------------------------------------------------------------------
# Snippets: the code behind a report figure or table
# ---------------------------------------------------------------------------
@dataclass
class Snippet:
    title: str
    code: str
    files: list[str] = field(default_factory=list)
    note: str = ""


def _stage_of(path: Path, derivatives: Path) -> tuple[int | None, str]:
    try:
        rel = path.resolve().relative_to(derivatives.resolve())
    except ValueError:
        return None, ""
    folder = rel.parts[0] if rel.parts else ""
    for number, (folders, _) in STAGES.items():
        if folder in folders:
            return number, folder
    return None, folder


def _rec_call(ent: Mapping[str, str]) -> str:
    args = [repr(ent.get("subject", "")), f"task={ent.get('task', '')!r}"]
    if ent.get("run"):
        args.append(f"run={ent['run']!r}")
    if ent.get("session"):
        args.append(f"session={ent['session']!r}")
    for key in ("acq", "split", "proc"):
        if ent.get(key):
            args.append(f"{key}={ent[key]!r}")
    return f"rec = res.recording({', '.join(args)})"


def _path_literal(path) -> str:
    """A Python literal for a path: a raw string (Windows backslashes stay single) unless it
    holds a quote or ends with a backslash, then an ordinary repr."""
    text = str(path)
    if "'" in text or '"' in text or text.endswith("\\") or "\n" in text:
        return repr(text)
    return "r'" + text + "'"


def _dataset_expression(config: Mapping | None, config_path: Path | None, bids_root: Path) -> tuple[str, str, str]:
    """(imports, argument, comment) that open the dataset on any machine, without a user-specific path.

    1. The dataset under the data-root variable (``project.root_env``, ``MEG_DATA`` by
       default): ``Path(os.environ['MEG_DATA']) / '<project>'``.
    2. Otherwise a ``project.root_override`` written with variables (``$HOME/...``) as written.
    3. Otherwise the config, by its path inside the repository (run from the repository root).
    4. Otherwise the literal path (a dataset outside every variable).
    """
    proj = (config or {}).get("project", {}) or {}
    env_name = str(proj.get("root_env") or "MEG_DATA")
    env_value = os.getenv(env_name)
    root = Path(bids_root)
    if env_value:
        try:
            rel = root.resolve().relative_to(Path(env_value).expanduser().resolve())
            tail = "".join(f" / {part!r}" for part in rel.parts)
            return ("import os\nfrom pathlib import Path\n", f"bids_root=Path(os.environ[{env_name!r}]){tail}",
                    f"   # the dataset under ${env_name}")
        except ValueError:
            pass
    override = str(proj.get("root_override") or "")
    if override and "$" in override and proj.get("name"):
        return ("import os\nfrom pathlib import Path\n",
                f"bids_root=Path(os.path.expandvars({override!r})) / {str(proj['name'])!r}", "")
    if config_path is not None:
        repo_root = Path(__file__).resolve().parents[3]
        try:
            rel = Path(config_path).resolve().relative_to(repo_root)
            return "", repr(rel.as_posix()), "   # the YAML the pipeline ran with; run from the repository root"
        except ValueError:
            pass
    return "", f"bids_root={_path_literal(bids_root)}", ""


def _preamble(config_path: Path | None, bids_root: Path, config: Mapping | None = None) -> str:
    imports, target, comment = _dataset_expression(config, config_path, bids_root)
    return (imports +
            "import matplotlib.pyplot as plt\n"
            "from pipeline.mne_pipelines.kit_general_pipelines.results import Results\n"
            f"res = Results({target}){comment}\n")


_SAVE = ('fig.savefig("figure.pdf", bbox_inches="tight")   # vector file for the manuscript; .svg and .png work too\n')


def snippet_for_file(path: str | Path, results: Results) -> Snippet | None:
    """The code that reproduces a figure (or loads a data file) of the pipeline, from its path."""
    path = Path(path)
    number, folder = _stage_of(path, results.derivatives)
    if number is None:
        return None
    ent = entities_of(path)
    desc = ent.get("desc", "")
    name = path.name
    pre = _preamble(results.config_path, results.bids_root, results.config)
    rec = _rec_call(ent)
    sub = ent.get("subject", "")
    maker = _SNIPPETS.get(number)
    if maker is None:
        return None
    try:
        return maker(path, ent, desc, name, pre, rec, sub, results)
    except Exception:  # noqa: BLE001  (a snippet is a convenience: never break the report)
        if os.environ.get("KIT_RESULTS_DEBUG"):
            raise
        return None


def _sn(title, code, files=(), note=""):
    return Snippet(title=title, code=code, files=[str(f) for f in files], note=note)


def _stage2(path, ent, desc, name, pre, rec, sub, res):
    if name.startswith("coreg_rms_overview"):
        code = (pre + "import pandas as pd\n"
                "subjects = pd.read_csv(res.stage_dir(2) / 'coreg_rms_overview.csv')      # per subject: weighted_rms_mm, weighted_displacement_mm ...\n"
                "recordings = pd.read_csv(res.stage_dir(2) / 'coreg_rms_recordings.csv')  # per recording: rms_mm, prepost_marker_displacement_mm, duration\n"
                "fig, ax = plt.subplots(figsize=(5, 4))\n"
                "ax.scatter(subjects['weighted_rms_mm'], subjects['weighted_displacement_mm'].fillna(0))\n"
                "for _, row in subjects.iterrows():\n"
                "    ax.annotate(str(row['subject']), (row['weighted_rms_mm'], row['weighted_displacement_mm'] if pd.notna(row['weighted_displacement_mm']) else 0), fontsize=7)\n"
                "ax.set_xlabel('marker fit residual RMS (mm, duration weighted)'); ax.set_ylabel('coil displacement before/after (mm)')\n" + _SAVE)
        return _sn("Device-to-head coregistration overview (stage 2)", code,
                   [res.stage_dir(2) / "coreg_rms_overview.csv", res.stage_dir(2) / "coreg_rms_recordings.csv"])
    code = (pre + "import mne\n" + rec + "\n"
            "raw = rec.raw('converted')               # stage-2 FIF; raw.info['dev_head_t'] is the device-to-head transform of the marker fit\n"
            "row = rec.row(2)                         # its summary row: coreg_used / coreg_dropped coils, coreg_chosen_rms_mm, mrk_paths\n"
            "print(row['coreg_info'])\n"
            "fig = mne.viz.plot_alignment(raw.info, meg=['helmet', 'sensors'], dig=True, coord_frame='head', surfaces=[])\n")
    return _sn("KIT marker (HPI) fit (stage 2)", code, [res.summary_path(2)])


def _stage5(path, ent, desc, name, pre, rec, sub, res):
    code = (pre + "import mne\n" + rec + "\n"
            "raw = rec.raw('converted')               # stage-2 FIF: sensors, digitised head shape, dev_head_t\n"
            "fig = mne.viz.plot_alignment(raw.info, meg=['helmet', 'sensors'], dig=True, coord_frame='meg',\n"
            "                             surfaces=[], show_axes=True)   # interactive 3-D window\n"
            "mne.viz.set_3d_view(fig, azimuth=90, elevation=90)          # front; (180, 90) left, (90, 0) top\n"
            "fig.plotter.screenshot('alignment.png')\n")
    files = []
    try:
        files = [res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")}).converted_fif]
    except Exception:  # noqa: BLE001
        pass
    return _sn("Sensor and head-shape alignment (stage 5)", code, files)


def _stage6(path, ent, desc, name, pre, rec, sub, res):
    code = (pre + "import pandas as pd\n" + f"sub = res.subject({sub!r})\n"
            "table = sub.head_movement()      # one row per recording: displacement between its two marker measurements\n"
            "fig, ax = plt.subplots(figsize=(7, 3))\n"
            "values = pd.to_numeric(table['displacement_rms_mm'], errors='coerce')   # empty for a single marker set\n"
            "ax.bar(table['task'] + ' ' + table['run'], values)\n"
            "ax.set_ylabel('marker displacement RMS (mm)'); ax.tick_params(axis='x', rotation=45)\n" + _SAVE)
    return _sn("Head movement between marker measurements (stage 6)", code, [res.summary_path(6)])


def _stage7(path, ent, desc, name, pre, rec, sub, res):
    kind = desc.replace("badchannels_", "") if desc.startswith("badchannels_") else name.rsplit("_", 1)[-1].split(".")[0]
    head = pre + "import mne\n" + rec + "\n" "raw = rec.raw('converted', preload=True)\n" \
        "record = rec.bad_channels()                     # final list, candidates, review\n" \
        "metrics = rec.bad_channel_metrics()            # one row per sensor: std z, PSD z, line noise, LOF ...\n"
    if kind == "psd":
        code = head + ("spectrum = raw.compute_psd(picks='meg', fmin=0.5, fmax=100)   # picks='meg' leaves the reference magnetometers out\n"
                       "fig = spectrum.plot(picks='meg', average=False, dB=True, show=False)\n"
                       "for name in record['final_bads']:\n"
                       "    print('bad:', name)\n" + _SAVE)
    elif kind == "metrics":
        code = head + ("fig, axes = plt.subplots(1, 2, figsize=(9, 3.5))\n"
                       "axes[0].scatter(metrics['std_z'], metrics['lof_score'], s=10); axes[0].set_xlabel('variance z'); axes[0].set_ylabel('LOF')\n"
                       "axes[1].scatter(metrics['psd_z'], metrics['line_noise_db'], s=10); axes[1].set_xlabel('band-power z'); axes[1].set_ylabel('line noise (dB)')\n"
                       "for ax in axes:\n"
                       "    for _, row in metrics[metrics['final_bad'].astype(str).str.lower() == 'true'].iterrows():\n"
                       "        ax.annotate(row['ch_name'], (row['std_z'], row['lof_score']) if ax is axes[0] else (row['psd_z'], row['line_noise_db']))\n" + _SAVE)
    elif kind == "sensors":
        code = head + ("fig = raw.plot_sensors(kind='topomap', ch_type='mag', show_names=record['final_bads'], show=False)\n" + _SAVE)
    else:
        code = head + ("bads = record['final_bads']\n"
                       "fig = raw.plot(picks=bads + mne.pick_channels(raw.ch_names, [])[:0].tolist(), duration=10, n_channels=len(bads) + 3, show=False)\n")
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
        files = [r.path(7, "record_json"), r.path(7, "metrics_tsv")]
    except Exception:  # noqa: BLE001
        pass
    return _sn(f"Bad-channel evidence, {kind} (stage 7)", code, files)


def _stage8(path, ent, desc, name, pre, rec, sub, res):
    # figure names: <stem>_desc-ica_components-<n>, _scores-<ecg|eog|muscle>, _properties-ICA<nnn>, _overlay,
    # _overlay-final, _ecg_sources
    kind = desc[4:] if desc.startswith("ica_") else desc
    head = pre + "import mne\n" + rec + "\n" \
        "ica, record = rec.ica()                       # the solution and the reviewed exclusions (ica.exclude)\n" \
        "raw = rec.raw('converted', preload=True)\n" \
        "fit = record.get('fit_settings', {})\n" \
        "raw.pick('meg').filter(fit.get('l_freq', 1.0), fit.get('h_freq', 40.0))   # the copy the ICA was fitted on (reference magnetometers excluded)\n"
    if kind.startswith("components"):
        code = head + "figs = ica.plot_components(show=False)       # one figure per page of 20 components\n" \
                      "figs = figs if isinstance(figs, list) else [figs]\n" \
                      "figs[0].savefig('ica_components.pdf', bbox_inches='tight')\n"
    elif kind.startswith("scores-"):
        key = kind.split("-", 1)[1]
        code = head + (f"scores = rec.ica_scores()                   # per component: variance_ratio, ecg_score, eog_score, muscle_score ...\n"
                       f"fig = ica.plot_scores(scores['{key}_score'].to_numpy(), exclude=ica.exclude, show=False)\n" + _SAVE)
    elif kind.startswith("properties-ICA"):
        comp = int(kind[len("properties-ICA"):])
        code = head + (f"figs = ica.plot_properties(raw, picks=[{comp}], show=False)   # topography, spectrum, time course\n"
                       "figs[0].savefig('ica_properties.pdf', bbox_inches='tight')\n")
    elif kind.startswith("overlay"):
        code = head + "fig = ica.plot_overlay(raw, exclude=ica.exclude, picks='mag', show=False)   # before (red) vs after (black)\n" + _SAVE
    elif kind == "ecg_sources":
        code = head + ("from mne.preprocessing import create_ecg_epochs\n"
                       "ecg_evoked = create_ecg_epochs(raw, ch_name=None).average()   # the MEG-derived ECG (no ECG channel at NYUAD)\n"
                       "fig = ica.plot_sources(ecg_evoked, show=False)       # every component time-locked to the heartbeat\n" + _SAVE)
    else:
        code = head + "fig = ica.plot_sources(raw, show=False)      # component time courses (interactive browser)\n"
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
        files = [r.path(8, "ica_fif"), r.path(8, "record_json"), r.path(8, "scores_tsv")]
    except Exception:  # noqa: BLE001
        pass
    return _sn(f"ICA, {kind or 'figure'} (stage 8)", code, files)


def _stage3(path, ent, desc, name, pre, rec, sub, res):
    code = (pre + "import mne\n" + rec + "\n"
            "raw = rec.raw('converted')\n"
            "events, event_id = rec.events()            # stage-3 events (sample, 0, code) and the condition names\n"
            "fig = mne.viz.plot_events(events, sfreq=raw.info['sfreq'], first_samp=raw.first_samp, event_id=event_id, show=False)\n"
            "fig2 = raw.plot(picks='misc', duration=20, scalings={'misc': 2}, show=False)   # the trigger channels themselves\n" + _SAVE)
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
        files = [r.events_eve, r.path(3, "detail_tsv")]
    except Exception:  # noqa: BLE001
        pass
    return _sn("Trigger channels and events (stage 3)", code, files)


def _stage10(path, ent, desc, name, pre, rec, sub, res):
    code = ent.get("code", "")
    head = pre + "import mne\n" + rec + "\n"
    if desc == "evokedjoint":
        body = (f"evoked = rec.evoked({code!r})                 # one event code (or a condition name)\n"
                "fig = evoked.plot_joint(times='peaks', picks='mag', show=False,            # butterfly + topographies at the peaks\n"
                "                        ts_args=dict(gfp=True, spatial_colors=True), topomap_args=dict(time_unit='ms'))\n"
                "fig.savefig('evoked_joint.pdf', bbox_inches='tight')\n"
                "# butterfly with the GFP only: evoked.plot(picks='mag', gfp=True, spatial_colors=True, show=False)\n"
                "# topographies at chosen times: evoked.plot_topomap(times=[0.1, 0.2], ch_type='mag', show=False)\n")
    elif desc == "epochsimage":
        body = (f"epochs = rec.epochs({code!r})                 # the single epochs of the code\n"
                "fig = epochs.plot_image(picks='mag', combine='gfp', show=False)[0]   # one row per epoch, average below\n" + _SAVE)
    elif desc == "droplog":
        body = (f"epochs = rec.epochs({code!r})\n"
                "fig = epochs.plot_drop_log(show=False)       # which channel rejected how many epochs\n" + _SAVE)
    else:
        body = (f"evokeds = rec.evokeds()                      # every code of the recording, keyed by code\n"
                "fig = mne.viz.plot_compare_evokeds(evokeds, picks='mag', combine='gfp', show=False)[0]\n" + _SAVE)
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
        files = [r.evoked_fif]
    except Exception:  # noqa: BLE001
        pass
    return _sn("Evoked response (stage 10)", head + body, files)


def _stage14(path, ent, desc, name, pre, rec, sub, res):
    view = name.rsplit("_desc-reconqc_", 1)[-1].split(".")[0] if "_desc-reconqc_" in name else "view"
    code = (pre + "import mne\n" f"sub = res.subject({sub!r})\n"
            "subjects_dir = sub.freesurfer_subjects_dir()\n"
            f"fig = mne.viz.plot_bem(subject='sub-{sub}', subjects_dir=subjects_dir, brain_surfaces='white',\n"
            "                       orientation='coronal', slices=range(60, 200, 20), show=False)   # pial/white on the T1\n"
            "qc = sub.recon_qc()                       # the metrics, flags and verdict of stage 14\n" + _SAVE)
    return _sn(f"FreeSurfer reconstruction check, {view} (stage 14)", code,
               [res.stage_dir(14) / f"sub-{sub}" / f"sub-{sub}_desc-reconqc.json"])


def _stage15_16(path, ent, desc, name, pre, rec, sub, res):
    code = (pre + "import mne\n" f"sub = res.subject({sub!r})\n"
            "coreg = sub.coreg()                       # trans_fif, mri_subject, subjects_dir, source (manual/automatic)\n"
            "rec = sub.recordings()[0]\n"
            "info = rec.raw('converted').info\n"
            "fig = mne.viz.plot_alignment(info, trans=str(coreg['trans_fif']), subject=coreg['mri_subject'],\n"
            "                             subjects_dir=str(coreg['subjects_dir']), surfaces='head-dense', dig=True,\n"
            "                             meg=['helmet', 'sensors'], coord_frame='head')\n"
            "distances = mne.dig_mri_distances(info, str(coreg['trans_fif']), coreg['mri_subject'],\n"
            "                                  subjects_dir=str(coreg['subjects_dir'])) * 1000\n"
            "print(f'head shape to scalp: median {np.median(distances):.1f} mm')\n")
    code = code.replace("import mne\n", "import mne\nimport numpy as np\n", 1)
    stage = 15 if "autocoreg" not in desc else 16
    return _sn(f"MEG-MRI coregistration check (stage {stage})", code, [res.summary_path(stage)])


def _stage17(path, ent, desc, name, pre, rec, sub, res):
    code = (pre + "import mne\n" + rec + "\n"
            "fwd = rec.forward()                        # lead field (channels x sources x 3)\n"
            "coreg = rec.coreg()\n"
            "sens = mne.sensitivity_map(fwd, ch_type='mag', mode='fixed')\n"
            "brain = sens.plot(subject=coreg['mri_subject'], subjects_dir=str(coreg['subjects_dir']), hemi='both',\n"
            "                  clim=dict(kind='value', lims=[0, 0.5, 1]), time_viewer=False)\n"
            "info = rec.raw('converted').info            # sensors and digitised head points (the forward keeps no digitisation)\n"
            "fig = mne.viz.plot_alignment(info, trans=str(coreg['trans_fif']), subject=coreg['mri_subject'],\n"
            "                             subjects_dir=str(coreg['subjects_dir']), src=fwd['src'], bem=None,\n"
            "                             surfaces='inner_skull', dig=True, meg='sensors')\n")
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
        files = [r.path(17, "fwd_fif"), r.path(17, "src_fif"), r.path(17, "bem_fif")]
    except Exception:  # noqa: BLE001
        pass
    return _sn("Forward model (stage 17)", code, files)


def _stage18(path, ent, desc, name, pre, rec, sub, res):
    cond = ent.get("condition", "")
    head = pre + "import mne\n" + rec + "\n"
    if desc == "stc":
        peak = ""
        try:
            r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
            peak = _norm(r.rows(18, condition=cond).iloc[0].get("peak_time_s"))
        except Exception:  # noqa: BLE001
            pass
        t = f"initial_time={float(peak):.3f}" if peak else "initial_time=0.1"
        body = (f"stc = rec.stc({cond!r})                   # dSPM on fsaverage (stage 18)\n"
                "brain = stc.plot(subject='fsaverage', subjects_dir=str(res.template_subjects_dir), hemi='split',\n"
                f"                 views=['lat', 'med'], {t}, time_viewer=False, size=(900, 700))\n"
                "brain.save_image('source_estimate.png')\n"
                "# Off-screen (no window), the same view as the report:\n"
                "from pipeline.mne_pipelines.kit_general_pipelines.brain_render import BrainFrames\n"
                "with BrainFrames(stc, 'fsaverage', res.template_subjects_dir, colorbar_label='dSPM') as frames:\n"
                f"    image = frames.frame({float(peak) if peak else 0.1:.3f})     # RGB array\n"
                "plt.imsave('source_estimate_offscreen.png', image)\n")
        files = []
        try:
            base = res._stc_base(r.rows(18, condition=cond).iloc[0]["stc"])
            files = [Path(str(base) + "-lh.stc"), Path(str(base) + "-rh.stc")]
        except Exception:  # noqa: BLE001
            pass
        return _sn(f"Source estimate of {cond} (stage 18)", head + body, files)
    if desc in ("noisecov", "covspectrum"):
        body = ("cov = rec.noise_cov()                      # baseline covariance (stage 18)\n"
                "info = rec.evokeds()[next(iter(rec.evokeds()))].info\n"
                "fig_cov, fig_svd = cov.plot(info, show=False)\n"
                "fig_cov.savefig('noise_covariance.pdf', bbox_inches='tight')\n")
        return _sn("Noise covariance (stage 18)", head + body, [])
    if desc == "whitened":
        body = (f"evoked = rec.evoked({cond or '224'!r})\n"
                "cov = rec.noise_cov()\n"
                "fig = evoked.plot_white(cov, show=False)   # whitened evoked: baseline should be ~N(0,1), GFP ~1\n" + _SAVE)
        return _sn("Whitened evoked (stage 18)", head + body, [])
    if desc == "labels":
        body = ("conditions = [c for c in rec.rows(18)['condition'] if c]       # every condition of this recording\n"
                "fig, axes = plt.subplots(len(conditions), 1, figsize=(7, 2.5 * len(conditions)), sharex=True, squeeze=False)\n"
                "for ax, condition in zip(axes[:, 0], conditions):\n"
                "    courses = rec.labels(condition)             # ROI time courses (aparc labels): time + one column per label\n"
                "    for label in courses.columns[1:9]:\n"
                "        ax.plot(courses['time'], courses[label], label=label, lw=0.8)\n"
                "    ax.set_title(condition, fontsize=9); ax.set_ylabel('dSPM')\n"
                "axes[0, 0].legend(fontsize=6, ncol=4); axes[-1, 0].set_xlabel('time (s)')\n" + _SAVE)
        return _sn("ROI time courses (stage 18)", head + body, [])
    return None


def _stage21(path, ent, desc, name, pre, rec, sub, res):
    kind = "contrast" if name.startswith("contrast-") else "condition"
    gname = ent.get("contrast") or ent.get("condition") or name.split("_")[0].split("-", 1)[-1]
    head = pre + "import mne\n"
    if desc == "grandavg":
        body = (f"stc = res.group_stc({gname!r}, kind={kind!r})     # grand average / contrast on fsaverage (stage 21)\n"
                "brain = stc.plot(subject='fsaverage', subjects_dir=str(res.template_subjects_dir), hemi='split',\n"
                "                 views=['lat', 'med'], initial_time=0.1, time_viewer=False"
                + (", colormap='mne', clim='auto'" if kind == "contrast" else "") + ")\n"
                "brain.save_image('group.png')\n")
        return _sn(f"Group {kind} {gname} (stage 21)", head + body, [])
    if name.startswith(("conditions_", "contrasts_")):
        which = "condition" if name.startswith("conditions_") else "contrast"
        body = (f"table = res.rows(21, kind={which!r})\n"
                "names = [n for n in table['name'] if n]\n"
                "fig, axes = plt.subplots(len(names), 1, figsize=(7, 2.2 * len(names)), sharex=True, squeeze=False)\n"
                "for ax, gname in zip(axes[:, 0], names):\n"
                f"    courses = res.group_labels(gname, kind={which!r})   # time + one column per aparc label\n"
                "    for label in courses.columns[1:9]:\n"
                "        ax.plot(courses['time'], courses[label], label=label, lw=0.8)\n"
                "    ax.set_title(gname, fontsize=9)\n"
                "axes[0, 0].legend(fontsize=6, ncol=4); axes[-1, 0].set_xlabel('time (s)')\n" + _SAVE)
        return _sn(f"ROI time courses of every {which} (stage 21)", head + body, [])
    if desc.startswith("labels"):
        body = (f"courses = res.group_labels({gname!r}, kind={kind!r})   # mean ROI time courses across subjects (time + one column per label)\n"
                "fig, ax = plt.subplots(figsize=(7, 3.5))\n"
                "for label in courses.columns[1:9]:\n"
                "    ax.plot(courses['time'], courses[label], label=label)\n"
                "ax.set_xlabel('time (s)'); ax.legend(fontsize=7, ncol=2)\n"
                "# the between-subject SEM sits next to it: " + name.split("_desc-")[0] + "_desc-labels_sem.tsv\n" + _SAVE)
        return _sn(f"Group ROI time courses, {gname} (stage 21)", head + body, [])
    if desc == "peaks" or "peaks" in name:
        body = ("import pandas as pd\n"
                "peaks = pd.read_csv(res.stage_dir(21) / 'group' / 'subjects_desc-peaks.tsv', sep='\\t')\n"
                "fig, ax = plt.subplots(figsize=(6, 3)); ax.scatter(peaks['peak_time_s'] * 1000, peaks['peak_value'])\n"
                "ax.set_xlabel('peak time (ms)'); ax.set_ylabel('peak dSPM')\n" + _SAVE)
        return _sn("Per-subject peaks (stage 21)", head + body, [])
    return None


def _stage22(path, ent, desc, name, pre, rec, sub, res):
    parts = path.parts
    level = next((p for p in parts if p in ("sensor", "source")), "source")
    contrast = next((p.split("contrast-", 1)[1] for p in parts if p.startswith("contrast-")), "")
    code = (pre + "import numpy as np\n"
            f"test = res.cluster_test({contrast!r}, level={level!r})   # row, T_obs, times, locations, clusters\n"
            "T_obs, times = test['T_obs'], test['times']\n"
            "fig, ax = plt.subplots(figsize=(7, 3))\n"
            "ax.plot(times, np.abs(T_obs).max(axis=1)); ax.set_xlabel('time (s)'); ax.set_ylabel('max |t| over locations')\n"
            "for cluster in test.get('clusters', {}).get('clusters', []):\n"
            "    if cluster.get('p', 1) < 0.05:\n"
            "        ax.axvspan(cluster['tmin'], cluster['tmax'], color='gold', alpha=0.3)\n" + _SAVE)
    return _sn(f"Cluster test {contrast} ({level}) (stage 22)", code, [res.stage_dir(22) / "group" / level / f"contrast-{contrast}" / "clusters.json"])


def _stage23(path, ent, desc, name, pre, rec, sub, res):
    contrast = ent.get("contrast", "")
    subject_arg = f"{sub!r}" if sub else ""
    stem = name.rsplit(".", 1)[0]
    if not ent:  # group figures: rsa_group, rdm_group, rdm_group_mds, rdm_models, decoding_<c>, generalization_<c>
        if stem.startswith("decoding_"):
            contrast, desc = stem[len("decoding_"):], "decoding"
        elif stem.startswith("generalization_"):
            contrast = stem[len("generalization_"):]
            code = (pre + "import numpy as np\n"
                    f"# the group matrix is the mean of the subjects' matrices (res.decoding({contrast!r}, '<subject>')['generalization'])\n"
                    f"mats = [res.decoding({contrast!r}, s)['generalization'] for s in res.subjects()]\n"
                    "mats = [m for m in mats if m]\n"
                    "scores = np.mean([m['scores'] for m in mats], axis=0); times = mats[0]['times']\n"
                    "fig, ax = plt.subplots(figsize=(4.5, 4))\n"
                    "im = ax.imshow(scores, origin='lower', extent=[times[0], times[-1]] * 2, vmin=0.3, vmax=0.7, cmap='RdBu_r')\n"
                    "ax.set_xlabel('test time (s)'); ax.set_ylabel('train time (s)'); fig.colorbar(im, label='score')\n" + _SAVE)
            return _sn(f"Group temporal generalisation {contrast} (stage 23)", code, [])
        elif stem == "rsa_group":
            desc = "rsa"
        elif stem == "rdm_group":
            desc = "rdm"
        elif stem == "rdm_group_mds":
            code = (pre + "import numpy as np\n"
                    "from sklearn.manifold import MDS\n"
                    "rdm = res.rsa()['rdm']                    # group RDMs: rdms (times x pairs, condensed), conditions, window_<i> matrices\n"
                    "names = list(rdm['conditions'])\n"
                    "matrix = rdm['window_0']                  # the first RDM window of the config (rsa.rdm_windows)\n"
                    "xy = MDS(n_components=2, dissimilarity='precomputed', random_state=0).fit_transform(matrix)\n"
                    "fig, ax = plt.subplots(figsize=(4.5, 4)); ax.scatter(xy[:, 0], xy[:, 1])\n"
                    "for (x, y), label in zip(xy, names):\n"
                    "    ax.annotate(label, (x, y), fontsize=8)\n" + _SAVE)
            return _sn("Group RDM, multidimensional scaling (stage 23)", code, [])
        elif stem == "rdm_models":
            code = (pre + "import numpy as np\n"
                    "from scipy.spatial.distance import squareform\n"
                    "# Model RDMs come from the condition catalogue (events.conditions factors; rsa.models in the config):\n"
                    "# 0 = same level of the factor, 1 = different level.\n"
                    "from pipeline.mne_pipelines.kit_general_pipelines.source_common import ConditionCatalog\n"
                    "catalog = ConditionCatalog(res.config, res.bids_root)\n"
                    "names = list(res.rsa()['rdm']['conditions'])\n"
                    "factors = (res.config.get('rsa') or {}).get('models') or catalog.factor_names()\n"
                    "models = {}\n"
                    "for factor in factors:\n"
                    "    levels = np.array([catalog.factors(name).get(factor) for name in names])\n"
                    "    if None not in levels and len(set(levels)) > 1:\n"
                    "        models[factor] = (levels[:, None] != levels[None, :]).astype(float)\n"
                    "fig, axes = plt.subplots(1, max(1, len(models)), figsize=(3.2 * max(1, len(models)), 3), squeeze=False)\n"
                    "for ax, (factor, matrix) in zip(axes[0], models.items()):\n"
                    "    ax.imshow(matrix, cmap='Greys', vmin=0, vmax=1); ax.set_title(factor)\n"
                    "    ax.set_xticks(range(len(names)), names, rotation=90, fontsize=6); ax.set_yticks(range(len(names)), names, fontsize=6)\n" + _SAVE)
            return _sn("Model RDMs (stage 23)", code, [])
        else:
            return None
    if desc == "rdm":
        code = (pre + "import numpy as np\n"
                "from scipy.spatial.distance import squareform\n"
                f"rsa = res.rsa({subject_arg})                 # rdm: rdms (times x condition pairs, condensed), times, conditions\n"
                "rdms, times, names = rsa['rdm']['rdms'], rsa['rdm']['times'], list(rsa['rdm']['conditions'])\n"
                "window = (times >= 0.1) & (times <= 0.3)       # average the RDM over a time window (rsa.rdm_windows in the config)\n"
                "fig, ax = plt.subplots(figsize=(4, 3.5)); im = ax.imshow(squareform(rdms[window].mean(0)), cmap='viridis')\n"
                "ax.set_xticks(range(len(names)), names, rotation=90); ax.set_yticks(range(len(names)), names); fig.colorbar(im)\n" + _SAVE)
        return _sn("Representational dissimilarity matrix (stage 23)", code, [])
    if desc == "rsa":
        code = (pre + f"rsa = res.rsa({subject_arg})['rsa']         # columns: time, one per model RDM (group file: + <model>_sem)\n"
                "models = [c for c in rsa.columns[1:] if not c.endswith('_sem')]\n"
                "fig, ax = plt.subplots(figsize=(7, 3))\n"
                "for column in models:\n"
                "    ax.plot(rsa['time'], rsa[column], label=column)\n"
                "ax.axhline(0, color='k', lw=0.5); ax.set_xlabel('time (s)'); ax.legend()\n" + _SAVE)
        return _sn("RSA over time (stage 23)", code, [])
    if desc == "decoding":
        code = (pre + f"dec = res.decoding({contrast!r}{', ' + repr(sub) if sub else ''})\n"
                "scores = dec['scores'] if isinstance(dec, dict) else dec   # columns: time, <scoring> (group file: mean and sem)\n"
                "fig, ax = plt.subplots(figsize=(7, 3)); ax.plot(scores['time'], scores.iloc[:, 1])\n"
                "ax.axhline(0.5, color='k', lw=0.5); ax.set_xlabel('time (s)'); ax.set_ylabel('AUC')\n" + _SAVE)
        return _sn(f"Decoding {contrast} (stage 23)", code, [])
    if desc == "generalization":
        code = (pre + f"gen = res.decoding({contrast!r}, {sub!r})['generalization']   # scores: train time x test time\n"
                "fig, ax = plt.subplots(figsize=(4.5, 4))\n"
                "im = ax.imshow(gen['scores'], origin='lower', extent=[gen['times'][0], gen['times'][-1]] * 2, vmin=0.3, vmax=0.7, cmap='RdBu_r')\n"
                "ax.set_xlabel('test time (s)'); ax.set_ylabel('train time (s)'); fig.colorbar(im, label='AUC')\n" + _SAVE)
        return _sn(f"Temporal generalisation {contrast} (stage 23)", code, [])
    return None


def _stage24(path, ent, desc, name, pre, rec, sub, res):
    cond = ent.get("condition") or ent.get("contrast") or ""
    is_group = "group" in path.parts
    load = (f"stc = res.group_stc({cond!r}, kind={'contrast' if name.startswith('contrast-') else 'condition'!r})\n"
            if is_group else rec + f"\nstc = rec.stc({cond!r})\n")
    code = (pre + "import mne\n" + load +
            "from pipeline.mne_pipelines.kit_general_pipelines.brain_render import BrainFrames\n"
            "times = stc.times[::max(1, len(stc.times) // 50)]           # 51 frames as the report's slider\n"
            "with BrainFrames(stc, 'fsaverage', res.template_subjects_dir, colorbar_label='dSPM') as frames:\n"
            "    images = [frames.frame(t) for t in times]\n"
            "plt.imsave('frame_peak.png', images[int(np.argmax([np.abs(stc.data[:, np.argmin(np.abs(stc.times - t))]).max() for t in times]))])\n"
            "# MNE's own viewer (interactive): stc.plot(subject='fsaverage', subjects_dir=str(res.template_subjects_dir), hemi='split', views=['lat', 'med'])\n")
    code = code.replace("import mne\n", "import mne\nimport numpy as np\n", 1)
    return _sn(f"Source estimate frames, {cond} (stage 24)", code, [])


def _stage20(path, ent, desc, name, pre, rec, sub, res):
    fit = ent.get("fit", "")
    hemi = ent.get("hemi", "all")
    head = pre + "import mne\n" + f"sub = res.subject({sub!r})\n"
    if desc == "dipoleloc":
        body = (f"dip, record = sub.dipole({fit!r}, {hemi!r})     # the fit over the window; record holds the best instant\n"
                "coreg = sub.coreg()\n"
                "best = int(np.argmax(dip.gof))\n"
                "fig = dip[best].plot_locations(str(coreg['trans_fif']), coreg['mri_subject'], str(coreg['subjects_dir']),\n"
                "                               mode='orthoview', show=False)\n" + _SAVE)
    elif desc == "dipolegof":
        body = (f"hemis = list(res.rows(20, subject=sub.label, fit={fit!r})['hemi'])   # 'all', or one row per dipole\n"
                "fig, ax = plt.subplots(figsize=(6, 3))\n"
                "for hemi in hemis:\n"
                f"    course = sub.dipole_timecourse({fit!r}, hemi)   # time_s, gof_percent, amplitude, position\n"
                "    ax.plot(course['time_s'] * 1000, course['gof_percent'], label=hemi)\n"
                "ax.set_xlabel('time (ms)'); ax.set_ylabel('goodness of fit (%)'); ax.legend()\n" + _SAVE)
    elif desc == "topomaps":
        body = (f"evoked = sub.dipole_evoked({fit!r})          # the pooled evoked the fit used\n"
                "fig = evoked.plot_topomap(times=np.linspace(evoked.times[0], evoked.times[-1], 8), ch_type='mag', show=False)\n" + _SAVE)
    else:  # dipolefield
        body = (f"evoked = sub.dipole_evoked({fit!r})               # the pooled evoked the fit used\n"
                "coreg = sub.coreg()\n"
                "bem = res.stage_dir(17) / f'sub-{sub.label}' / f'sub-{sub.label}_bem-sol.fif'\n"
                f"hemis = list(res.rows(20, subject=sub.label, fit={fit!r})['hemi'])   # 'all', or one row per dipole\n"
                f"t = sub.dipole({fit!r}, hemis[0])[1]['explained_variance_percent']['time_s']   # the instant the stage drew\n"
                "measured = evoked.copy().crop(t, t)\n"
                "panels, total = [('measured', measured.data[:, 0])], 0\n"
                "for hemi in hemis:\n"
                f"    dip, record = sub.dipole({fit!r}, hemi)\n"
                "    i = int(np.argmin(np.abs(dip.times - t)))\n"
                "    fwd, stc = mne.make_forward_dipole(dip[i], str(bem), measured.info, str(coreg['trans_fif']))\n"
                "    field = (fwd['sol']['data'] @ stc.data)[:, 0]            # the dipole's field on the sensors\n"
                "    panels.append((f'dipole {hemi}', field)); total = total + field\n"
                "panels.append(('residual', measured.data[:, 0] - total))\n"
                "vmax = np.abs(measured.data).max() * 1e15                    # fT, one colour scale for every panel\n"
                "fig, axes = plt.subplots(1, len(panels), figsize=(3.2 * len(panels), 3.4))\n"
                "for ax, (label, values) in zip(axes, panels):\n"
                "    mne.viz.plot_topomap(values * 1e15, measured.info, axes=ax, vlim=(-vmax, vmax), cmap='RdBu_r',\n"
                "                         sensors=False, contours=6, show=False)\n"
                "    ax.set_title(label)\n"
                "# the stage also projects out the ICA components removed in stage 9 (not done here)\n" + _SAVE)
    head = head.replace("import mne\n", "import mne\nimport numpy as np\n", 1)
    files = []
    try:
        row = res.rows(20, subject=sub, fit=fit).iloc[0]
        files = [res.local(row["dip_file"]), res.local(row["dip_file"]).parent / f"sub-{sub}_fit-{fit}_desc-dipole.json"]
    except Exception:  # noqa: BLE001
        pass
    return _sn(f"Dipole fit {fit} (stage 20)", head + body, files)


def _stage12(path, ent, desc, name, pre, rec, sub, res):
    head = pre + "import numpy as np\n" + rec + "\n"
    if desc == "spectrum":
        body = ("psd = rec.psd()                           # mean spectrum over sensors: freq_hz, mean_power_ft2_per_hz\n"
                "fig, ax = plt.subplots(figsize=(6, 3.5)); ax.semilogy(psd['freq_hz'], psd['mean_power_ft2_per_hz'])\n"
                "ax.set_xlabel('frequency (Hz)'); ax.set_ylabel('power (fT$^2$/Hz)')\n"
                "# per sensor: sensors = rec.psd_sensors(); sensors['freqs'], sensors['psd'] (sensor x frequency), sensors['ch_names']\n" + _SAVE)
    elif desc == "bandtopo":
        body = ("import mne\n"
                "per_sensor = rec.band_powers_sensors()      # per sensor (column 'channel'): <band>_abs_ft2 and <band>_rel\n"
                "info = rec.raw('filtered').info\n"
                "band = 'alpha'\n"
                "values = per_sensor.set_index('channel')[f'{band}_rel']\n"
                "names = [c for c in info['ch_names'] if c in values.index]\n"
                "fig, ax = plt.subplots(figsize=(4, 4))\n"
                "mne.viz.plot_topomap(values.loc[names].to_numpy(), mne.pick_info(info, mne.pick_channels(info['ch_names'], names, ordered=True)), axes=ax, show=False)\n" + _SAVE)
    elif desc == "spectrogram":
        body = ("import numpy as np\n"
                "spec = rec.spectrogram()                   # windows: time_s, freqs, power (window x frequency), from the npz of stage 12\n"
                "fig, ax = plt.subplots(figsize=(7, 3))\n"
                "mesh = ax.pcolormesh(spec['time_s'] / 60, spec['freqs'], 10 * np.log10(spec['power']).T, shading='nearest', cmap='magma')\n"
                "ax.set_xlabel('time (min)'); ax.set_ylabel('frequency (Hz)'); fig.colorbar(mesh, label='power (dB)')\n" + _SAVE)
    elif desc == "session_bandtime":
        stem = name.rsplit("_bandtime", 1)[0]
        folder = f"'sub-{sub}' / 'ses-{ent['session']}'" if ent.get("session") else f"'sub-{sub}'"
        code = (pre + "import pandas as pd\n"
                f"table = pd.read_csv(res.stage_dir(12) / {folder} / {stem + '_bandtime.tsv'!r}, sep='\\t')\n"
                "# columns: minutes_from_first_run, <band>_rel ..., ratio (every run of the task on one clock)\n"
                "fig, ax = plt.subplots(figsize=(8, 3))\n"
                "for band in [c for c in table.columns if c.endswith('_rel')]:\n"
                "    ax.plot(table['minutes_from_first_run'], table[band], label=band.replace('_rel', ''))\n"
                "ax.set_xlabel('minutes from the first run'); ax.set_ylabel('relative band power'); ax.legend(ncol=3, fontsize=8)\n" + _SAVE)
        return _sn(f"Band power over the session, {ent.get('task', '')} (stage 12)", code, [])
    elif desc == "bandtime":
        body = ("course = rec.band_powers()                 # per window: time_s, <band>_abs_ft2, <band>_rel, peak_alpha_hz, ratio\n"
                "fig, ax = plt.subplots(figsize=(7, 3))\n"
                "for band in [c for c in course.columns if c.endswith('_rel')]:\n"
                "    ax.plot(course['time_s'] / 60, course[band], label=band.replace('_rel', ''))\n"
                "ax.set_xlabel('time (min)'); ax.set_ylabel('relative band power'); ax.legend(ncol=3, fontsize=8)\n" + _SAVE)
    else:
        return None
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session", "acq")})
        files = [r.path(12, "psd_tsv"), r.path(12, "timecourse_tsv")]
    except Exception:  # noqa: BLE001
        pass
    return _sn(f"Spectra, {desc} (stage 12)", head + body, files)


def _stage11(path, ent, desc, name, pre, rec, sub, res):
    cond = ent.get("condition", "")
    head = pre + "import mne\n" + rec + "\n"
    settings, baseline, mode = "", "(None, 0)", "logratio"
    try:
        row = Results._one(res.rows(11, condition=cond, **{k: v for k, v in ent.items()
                                                          if k in ("subject", "task", "run", "session")}), "stage 11")
        settings = (f"# stage 11 used baseline {row.get('baseline_mode')} over {row.get('baseline_window')}; "
                    f"{row.get('n_freqs')} frequencies {row.get('fmin')}-{row.get('fmax')} Hz; the first and last "
                    f"{row.get('edge_s')} s of the epoch are wavelet edge (edge_s in the table)\n")
        m = re.match(r"\s*(-?[\d.]+) to (-?[\d.]+) s", str(row.get("baseline_window", "")))
        if m:
            baseline = f"({m.group(1)}, {m.group(2)})"
        if _norm(row.get("baseline_mode")) and _norm(row.get("baseline_mode")) != "none":
            mode = _norm(row.get("baseline_mode"))
    except Exception:  # noqa: BLE001
        pass
    if desc == "itc":
        body = (f"itc = rec.tfr({cond!r}, kind='itc')              # inter-trial coherence (AverageTFR, 0..1)\n"
                "fig = itc.plot(picks='mag', combine='mean', show=False, vlim=(0, None))[0]   # mean over sensors\n"
                "fig.savefig('itc.pdf', bbox_inches='tight')\n"
                "# per sensor: itc.plot_topo(show=False); one band and window on the helmet:\n"
                "# itc.plot_topomap(fmin=8, fmax=13, tmin=0.1, tmax=0.3, ch_type='mag', show=False)\n")
    elif desc == "tfrbands":
        body = (f"bands = rec.tfr_bands({cond!r})                   # time + one column per band (mean over sensors, baseline-corrected)\n"
                "fig, ax = plt.subplots(figsize=(7, 3))\n"
                "for band in bands.columns[1:]:\n"
                "    ax.plot(bands['time'], bands[band], label=band)\n"
                "ax.axhline(0, color='k', lw=0.6); ax.axvline(0, color='k', lw=0.6, ls='--')\n"
                "ax.set_xlabel('time (s)'); ax.set_ylabel('log10(power / baseline)'); ax.legend()\n" + _SAVE)
    elif desc == "tfrtopo":
        body = (f"power = rec.tfr({cond!r})                          # power, not baseline-corrected\n"
                + settings +
                "fig = power.plot_topomap(fmin=8, fmax=13, tmin=0.1, tmax=0.3, ch_type='mag',\n"
                f"                         baseline={baseline}, mode={mode!r}, cmap='RdBu_r', show=False)   # one band and window\n" + _SAVE)
    else:
        body = (f"power = rec.tfr({cond!r})                          # AverageTFR: sensors x frequencies x times, not baseline-corrected\n"
                + settings +
                f"power.apply_baseline({baseline}, mode={mode!r})    # the window stage 11 used; percent / zscore / ratio also work\n"
                "fig = power.plot(picks='mag', combine='mean', show=False, cmap='RdBu_r')[0]   # mean over sensors\n"
                "fig.savefig('tfr.pdf', bbox_inches='tight')\n"
                "# every sensor: power.plot_topo(show=False); a region: power.plot(picks=['MEG 001', 'MEG 002'], combine='mean')\n")
    files = []
    try:
        r = res.recording(**{k: v for k, v in ent.items() if k in ("subject", "task", "run", "session")})
        row = r.rows(11, condition=cond).iloc[0]
        files = [res.local(row.get(c)) for c in ("power_npz", "power_h5", "bandpower_tsv") if _norm(row.get(c))]
    except Exception:  # noqa: BLE001
        pass
    return _sn(f"Time-frequency {desc} of {cond} (stage 11)", head + body, files)


_SNIPPETS = {
    2: _stage2, 3: _stage3, 5: _stage5, 6: _stage6, 7: _stage7, 8: _stage8, 10: _stage10, 11: _stage11,
    12: _stage12, 14: _stage14, 15: _stage15_16, 16: _stage15_16, 17: _stage17, 18: _stage18, 20: _stage20,
    21: _stage21, 22: _stage22, 23: _stage23, 24: _stage24,
}


def snippet_for_table(csv_path: str | Path, results: Results) -> Snippet | None:
    """The code that loads a summary table shown in the report."""
    path = Path(csv_path)
    number, folder = _stage_of(path, results.derivatives)
    pre = _preamble(results.config_path, results.bids_root, results.config)
    if number is not None and path.name == STAGES[number][1]:
        code = pre + f"table = res.table({number})          # {STAGES[number][1]} of stage {number}, text columns\n" \
                     "table.to_csv('table.csv', index=False)   # or table.to_latex() for the manuscript\n"
        return _sn(f"Summary table of stage {number}", code, [path])
    rel = ""
    try:
        rel = str(path.resolve().relative_to(results.bids_root.resolve())).replace("\\", "/")
    except ValueError:
        return None
    sep = "'\\t'" if path.suffix.lower() == ".tsv" else "','"
    code = pre + "import pandas as pd\n" f"table = pd.read_csv(res.bids_root / {rel!r}, sep={sep})\n"
    return _sn("Table", code, [path])


def browse_filtered_snippet(results: Results, recording: "Recording | None" = None) -> Snippet:
    """Code that opens a stage-9 filtered recording in MNE's interactive browser, with its events."""
    if recording is None:
        # an example with events: a recording stage 10 epoched (its failed rows are left out)
        candidates = []
        for stage in (10, 9):
            try:
                candidates = results.recordings(stage)
            except FileNotFoundError:
                candidates = []
            if candidates:
                break
        recording = candidates[0] if candidates else None
    rec_line = _rec_call(recording.entities) if recording is not None else "rec = res.recording('<subject>', task='<task>', run='<run>')"
    code = (_preamble(results.config_path, results.bids_root, results.config).replace(
                "import matplotlib.pyplot as plt\n", "import mne\n") +
            "\n"
            "for r in res.recordings(9):                 # every filtered recording of the table above\n"
            "    print(r.stem)\n"
            f"{rec_line}\n"
            "\n"
            "raw = rec.raw('filtered', preload=True)     # stage 9: bad channels marked, ICA applied, notch and band-pass\n"
            "try:\n"
            "    events, event_id = rec.events()         # stage-3 events, drawn as markers with their condition names\n"
            "except FileNotFoundError:\n"
            "    events, event_id = None, None           # a recording without events (sleep, rest)\n"
            "\n"
            "try:\n"
            "    mne.viz.set_browser_backend('qt')       # the interactive browser (mne-qt-browser)\n"
            "except Exception:\n"
            "    mne.viz.set_browser_backend('matplotlib')\n"
            "raw.plot(events=events, event_id=event_id, duration=20.0, n_channels=40,\n"
            "         scalings=dict(mag=2e-12), title=rec.stem, block=True)\n"
            "# arrows: scroll time and channels; +/-: amplitude; Home/End: window length; press ? for every key.\n"
            "# Bad channels are grey. Clicking a channel marks it bad in this session only: the\n"
            "# pipeline's bad channels come from the stage-7 review.\n"
            "\n"
            "# The same recording before stage 9, to compare:\n"
            "# rec.raw('converted', preload=True).plot(events=events, event_id=event_id, duration=20.0,\n"
            "#                                         scalings=dict(mag=2e-12), title=rec.stem + ' (stage 2)', block=True)\n"
            "# Its spectrum after filtering (notch and band-pass visible):\n"
            "# raw.compute_psd(fmax=min(raw.info['lowpass'] + 20, raw.info['sfreq'] / 2)).plot(picks='mag', exclude='bads')\n")
    files = []
    try:
        if recording is not None:
            files = [recording.filtered_fif, recording.events_eve]
    except Exception:  # noqa: BLE001
        pass
    return _sn("Browse the filtered data in MNE (stage 9)", code, files)


def quick_start(results: Results) -> str:
    """The first snippet of the report: how to open the results of this dataset."""
    return (_preamble(results.config_path, results.bids_root, results.config) +
            "res.stages()                          # which stages have outputs\n"
            "res.table(10)                          # any stage's summary table (pandas)\n"
            "res.subjects(); res.conditions()\n"
            "rec = res.recording('<subject>', task='<task>', run='01')\n"
            "raw = rec.raw('filtered')             # cleaned continuous data (bad channels marked, ICA applied, filtered)\n"
            "events, event_id = rec.events()\n"
            "epochs = rec.epochs('<code>'); evoked = rec.evoked('<code or condition>')\n"
            "stc = rec.stc('<condition>')           # dSPM on fsaverage; rec.noise_cov(), rec.forward(), rec.inverse()\n"
            "sub = res.subject('<subject>'); dip, record = sub.dipole('<fit>', 'left'); coreg = sub.coreg()\n")
