# console_state.py
# State of a KIT pipeline dataset as the pipeline console shows it: which
# recordings exist, what every stage did with them, what is still pending.
#
# Nothing here computes anything the stages compute. The state is read from
# what the stages already write (the merged summary CSVs, the files they
# name, the stage folders) so the console cannot disagree with the scripts.
# No Qt in this module: it is importable and testable on its own.

from __future__ import annotations

import csv
import glob
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import yaml

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]  # pipeline/mne_pipelines/kit_general_pipelines -> repo

# Cell states, in the order they rank when several rows describe one recording
DONE = "done"
PENDING = "review_pending"
WARNING = "warning"
ERROR = "error"
MISSING = "missing"
NOT_APPLICABLE = "n/a"


@dataclass
class Flag:
    """A command-line switch a stage accepts."""
    name: str
    help: str
    default: bool = False


@dataclass
class StageSpec:
    key: str                    # short label used in column headers
    title: str
    script: str                 # file name in the stage folder (or a path for the report)
    level: str                  # "recording" | "subject" | "group" | "report"
    folder: str | None          # derivatives/<folder>
    summary: str | None         # summary CSV name inside the folder
    description: str
    flags: list = field(default_factory=list)
    gui: bool = False           # opens windows a person must handle
    order: int = 0

    @property
    def path(self) -> Path:
        return HERE / self.script


STAGES: list[StageSpec] = [
    StageSpec("0", "CALM noise reduction (MEG160)", "0-kit_meg160_calm_noise_reduction.py", "recording",
              "0-kit_meg160_calm_noise_reduction", "calm_summary.csv",
              "Opens every raw .con in MEG160, runs Edit > Noise Reduction (CALM, the pre-filled values or "
              "calm.parameters) and saves it next to the original as ..._proc-CALMnoisereduction_..._meg.con. "
              "MEG160 windows open and close by themselves; do not use MEG160 meanwhile (Windows only).",
              [Flag("--overwrite", "Redo recordings whose CALM file exists"),
               Flag("--dry-run", "List what would be processed"),
               Flag("--no-verify", "Skip the MNE check of each output"),
               Flag("--check-existing", "Check existing CALM files too (without redoing them)"),
               Flag("--install-meg160-home", r"Create C:\Meg160 from the bundled copy when missing")],
              gui=True, order=0),
    StageSpec("2", "KIT to FIF (coregistration)", "2-kit_con_to_fif.py", "recording", "2-kit_con_to_fif",
              "kit2fiff_summary.csv",
              "Converts every .con to FIF in the KIT-to-FIFF GUI: one window per recording, preloaded with the "
              "paired markers, head shape and points; the operator checks the alignment and saves.",
              [Flag("--overwrite", "Reopen the GUI and replace existing FIFs"),
               Flag("--write-scans-draft", "Write a draft scans.tsv (marker pairs) per subject under the derivatives")],
              gui=True, order=20),
    StageSpec("3", "Events (STI 014)", "3-kit_compute_events_STI014.py", "recording",
              "3-kit_compute_events_STI014", "events_summary.csv",
              "mne.find_events on the stage-2 FIF; .eve files and a detail table.",
              [Flag("--overwrite", "Recompute existing event files")], order=30),
    StageSpec("5", "Head shape and sensor alignment plots", "5-kit_fif_plot_headshape_sensor_alignment.py",
              "recording", "5-kit_fif_plot_headshape_sensor_alignment", "alignment_summary.csv",
              "Quality-control figures of the conversion: digitised head shape against the sensor array.",
              [Flag("--show", "Show the figures interactively")], order=50),
    StageSpec("6", "Head movement between markers", "6-kit_head_movement.py", "recording",
              "6-kit_head_movement", "head_movement_summary.csv",
              "HPI coil displacement between the markers bounding each recording, and the head position over "
              "the session relative to the first marker; one figure per session.",
              [Flag("--no-plots", "Tables only, no figures")], order=60),
    StageSpec("7", "Bad channels (human-first)", "7-kit_detect_bad_channels.py", "recording",
              "7-kit_detect_bad_channels", "bad_channels_summary.csv",
              "Inspection in the MNE browser, automatic candidates, confirmation. Nothing is marked bad without a person.",
              [Flag("--no-gui", "Candidates only, no browser (reviews stay pending)"),
               Flag("--review-all", "Open the browser again for recordings already reviewed"),
               Flag("--reset-review", "Forget previous decisions before reviewing"),
               Flag("--overwrite", "Recompute the automatic candidates"),
               Flag("--no-plots", "Skip the audit figures")],
              gui=True, order=70),
    StageSpec("8", "ICA (fit + human review)", "8-kit_ica.py", "recording", "8-kit_ica", "ica_summary.csv",
              "COGNESTIC ICA on a 1-40 Hz copy, ECG-like candidates proposed, components reviewed in the browser.",
              [Flag("--no-gui", "Fit only (reviews stay pending)"),
               Flag("--review-all", "Review again recordings already reviewed"),
               Flag("--reset-review", "Forget previous decisions before reviewing"),
               Flag("--overwrite", "Refit the ICA"),
               Flag("--no-plots", "Skip the figures"),
               Flag("--save-cleaned", "Also save the cleaned raw")],
              gui=True, order=80),
    StageSpec("9", "Filters (bads + ICA applied)", "9-kit_apply_filters.py", "recording", "9-kit_apply_filters",
              "filter_summary.csv",
              "Applies the reviewed bad channels and ICA, then notch and band-pass. A changed review marks the output unverified.",
              [Flag("--overwrite", "Rewrite existing filtered files")], order=90),
    StageSpec("10", "Epochs and evoked", "10-kit_evoked_response_single_channel.py", "recording",
              "10-kit_evoked_response_single_channel", "epochs_evoked_summary.csv",
              "Epochs per event code from the filtered FIF and the events, one evoked per code.",
              [Flag("--overwrite", "Rewrite existing epoch and evoked files")], order=100),
    StageSpec("11", "Time-frequency", "11-kit_time_frequency.py", "group", "11-kit_time_frequency",
              "time_frequency_summary.csv",
              "Morlet power and inter-trial coherence of the stage-10 epochs, per recording and condition.",
              [Flag("--overwrite", "Recompute existing conditions"), Flag("--no-plots", "Skip the figures")],
              order=110),
    StageSpec("12", "Sleep / rest spectra", "12-kit_sleep_spectra.py", "group", "12-kit_sleep_spectra",
              "spectra_summary.csv",
              "Power spectra and band powers over time of the long recordings (spectra.tasks).",
              [Flag("--overwrite", "Recompute existing recordings"), Flag("--no-plots", "Skip the figures")],
              order=120),
    StageSpec("13", "FreeSurfer reconstruction", "13-freesurfer_reconstruction.py", "subject",
              "13-freesurfer_reconstruction", "freesurfer_summary.csv",
              "recon-all per subject (WSL or Linux); long, usually run outside the console.",
              [Flag("--force", "Rerun completed reconstructions"), Flag("--dry-run", "Print the commands only")],
              order=130),
    StageSpec("14", "FreeSurfer QC (human verdict)", "14-freesurfer_qc.py", "subject", "14-freesurfer_qc",
              "freesurfer_qc_summary.csv",
              "Reconstruction quality metrics and a verdict per subject, given by a person.",
              [Flag("--no-gui", "Metrics only"), Flag("--review-all", "Review again"),
               Flag("--reset-review", "Forget the verdicts"), Flag("--overwrite", "Recompute the metrics"),
               Flag("--no-plots", "Skip the figures")],
              gui=True, order=140),
    StageSpec("15", "MRI coregistration (GUI)", "15-kit_mri_coreg.py", "subject", "15-kit_mri_coreg", "coreg_summary.csv",
              "mne coreg per subject, on the verified reconstruction or fsaverage; a person saves the transform.",
              [Flag("--redo", "Open the GUI again for coregistered subjects"), Flag("--qa-only", "Only the QA figures"),
               Flag("--no-plots", "Skip the figures")],
              gui=True, order=150),
    StageSpec("16", "Automatic template coregistration", "16-kit_auto_coreg.py", "subject", "16-kit_auto_coreg",
              "auto_coreg_summary.csv",
              "Fiducials + ICP + scaled fsaverage without a reviewer, for subjects stage 15 has not coregistered.",
              [Flag("--redo", "Refit subjects already fitted"), Flag("--no-plots", "Skip the figures")], order=160),
    StageSpec("17", "Forward model", "17-kit_forward_model.py", "recording", "17-kit_forward_model", "forward_summary.csv",
              "Source space, BEM and one forward solution per recording.",
              [Flag("--overwrite", "Recompute existing forwards"), Flag("--no-plots", "Skip the figures")], order=170),
    StageSpec("18", "Inverse solution", "18-kit_inverse_solution.py", "recording", "18-kit_inverse_solution",
              "inverse_summary.csv",
              "Noise covariance, inverse operator, one source estimate per condition, morphed to fsaverage.",
              [Flag("--overwrite", "Recompute existing estimates"), Flag("--no-plots", "Skip the figures")], order=180),
    StageSpec("19", "Source band power", "19-kit_source_band_power.py", "group", "19-kit_source_band_power",
              "source_band_power_summary.csv",
              "Band-limited power in source space per condition (trial by trial, then averaged), contrasts, "
              "trial-wise lateralisation of two regions, and their movies.",
              [Flag("--overwrite", "Recompute existing recordings and re-render the movies"),
               Flag("--no-plots", "Skip the figures"), Flag("--no-movies", "Maps and tables only")],
              order=190),
    StageSpec("20", "Dipole fits", "20-kit_dipole_fit.py", "group", "20-kit_dipole_fit",
              "dipole_fit_summary.csv",
              "Equivalent current dipoles of the evoked components of dipoles.fits (one or one per hemisphere).",
              [Flag("--no-plots", "Skip the figures")], order=200),
    StageSpec("21", "Group source averages", "21-kit_group_source.py", "group", "21-kit_group_source",
              "group_source_summary.csv",
              "Grand averages, contrasts and ROI time courses over subjects, with the per-subject values.",
              [Flag("--no-plots", "Skip the figures")], order=210),
    StageSpec("22", "Cluster permutation tests", "22-kit_cluster_stats.py", "group", "22-kit_cluster_stats",
              "cluster_stats_summary.csv",
              "Spatio-temporal cluster tests of the contrasts at the sensor and source level.",
              [Flag("--no-plots", "Skip the figures")], order=220),
    StageSpec("23", "RSA and decoding", "23-kit_rsa_decoding.py", "group", "23-kit_rsa_decoding",
              "rsa_decoding_summary.csv",
              "RDMs, RSA against the factor models, time-resolved decoding; per subject and group.",
              [Flag("--no-plots", "Skip the figures"), Flag("--skip-rsa", "Decoding only"),
               Flag("--skip-decoding", "RSA only")],
              order=230),
    StageSpec("24", "Source movies", "24-kit_source_movie.py", "group", "24-kit_source_movie",
              "source_movie_summary.csv",
              "Movies of the source estimates over time: per subject and condition, and the group averages and contrasts.",
              [Flag("--overwrite", "Re-render movies whose files exist")], order=240),
    StageSpec("report", "Refresh the Quarto report", "report_generation/refresh.py", "report", "pipeline_report", None,
              "Renders derivatives/pipeline_report/_output/report.html from everything above.",
              [], order=300),
]
STAGE_BY_KEY = {stage.key: stage for stage in STAGES}
RECORDING_STAGES = [s for s in STAGES if s.level == "recording"]
SUBJECT_STAGES = [s for s in STAGES if s.level == "subject"]
GROUP_STAGES = [s for s in STAGES if s.level == "group"]


# ---------------------------------------------------------------------------
# Config and dataset
# ---------------------------------------------------------------------------
def load_config(config_path: str | Path) -> dict:
    with open(config_path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def resolve_bids_root(cfg: Mapping, config_path: str | Path) -> Path:
    """The dataset folder, as the stages resolve it (root_override, else the env var, plus project.name)."""
    project = cfg.get("project") or {}
    override = project.get("root_override")
    if override:
        parent = Path(os.path.expandvars(str(override))).expanduser()
    else:
        env_name = project.get("root_env", "MEG_DATA")
        value = os.environ.get(env_name)
        if not value:
            raise RuntimeError(f"project.root_override is empty and the environment variable {env_name} is not set")
        parent = Path(value).expanduser()
    if not parent.is_absolute():  # as the stages: relative to the config's folder
        parent = Path(config_path).resolve().parent / parent
    return parent / str(project.get("name", ""))


def stage_output_folder(cfg: Mapping, stage: StageSpec) -> str:
    """Derivative folder of a stage."""
    return stage.folder or ""


EVENTS_VARIANTS = {
    # events.source -> (title, script, folder, summary)
    "single_channel": ("Events (single channel)", "3-kit_compute_events_single_channel.py",
                       "3-kit_compute_events_single_channel", "auto_events_index.csv"),
    "multi_channel": ("Events (multi channel)", "3-kit_compute_events_multi_channel.py",
                      "3-kit_compute_events_multi_channel", "auto_events_index.csv"),
    "sti014": ("Events (STI 014)", "3-kit_compute_events_STI014.py",
               "3-kit_compute_events_STI014", "events_summary.csv"),
}


def configure_events_stage(cfg: Mapping, deriv_root: Path | None = None) -> StageSpec:
    """Point stage 3 at the events script the config selects (``events.source``:
    single_channel, multi_channel or STI014); the console shows one stage 3.
    With ``source: null`` (stage 10 searches every branch) the first branch
    that has a summary under ``deriv_root`` is shown, else STI 014."""
    source = str(((cfg or {}).get("events") or {}).get("source") or "").strip().lower()
    source = {"sti": "sti014", "sti_014": "sti014", "single": "single_channel", "multi": "multi_channel"}.get(source, source)
    if source not in EVENTS_VARIANTS:
        source = "sti014"
        if deriv_root is not None:
            for name in ("single_channel", "multi_channel", "sti014"):
                _t, _s, folder_name, summary_name = EVENTS_VARIANTS[name]
                if (Path(deriv_root) / folder_name / summary_name).is_file():
                    source = name
                    break
    title, script, folder, summary = EVENTS_VARIANTS[source]
    stage = next(spec for spec in STAGES if spec.key == "3")
    stage.title, stage.script, stage.folder, stage.summary = title, script, folder, summary
    return stage


_ENTITY_RE = re.compile(r"(?:^|_)(sub|ses|task|acq|run|proc|split)-([^_.]+)")


def entities_from_name(name: str) -> dict:
    found = {key: value for key, value in _ENTITY_RE.findall(Path(str(name)).name)}
    return {
        "subject": found.get("sub", ""), "session": found.get("ses", ""), "task": found.get("task", ""),
        "run": _norm_index(found.get("run", "")), "split": _norm_index(found.get("split", "")),
        "proc": found.get("proc", ""),
    }


def _norm_index(value) -> str:
    """run/split as the stages store them: '' for missing or 0, no leading zeros."""
    text = "" if value is None else str(value).strip()
    if text in ("", "0", "nan", "None"):
        return ""
    return str(int(text)) if text.isdigit() else text


RecordingKey = tuple  # (subject, session, task, run, split, proc)


def recording_key(entities: Mapping) -> RecordingKey:
    return (str(entities.get("subject") or ""), str(entities.get("session") or ""), str(entities.get("task") or ""),
            _norm_index(entities.get("run")), _norm_index(entities.get("split")), str(entities.get("proc") or ""))


def recording_label(key: RecordingKey) -> str:
    sub, ses, task, run, split, proc = key
    parts = [f"sub-{sub}"]
    if ses:
        parts.append(f"ses-{ses}")
    if task:
        parts.append(f"task-{task}")
    if run:
        parts.append(f"run-{run}")
    if split:
        parts.append(f"split-{split}")
    if proc:
        parts.append(f"proc-{proc}")
    return "_".join(parts)


@dataclass
class Recording:
    key: RecordingKey
    con_path: Path


def discover_recordings(bids_root: Path, cfg: Mapping) -> list[Recording]:
    """Every .con under sub-*/[ses-*/]meg, filtered by subjects.include/exclude and bids_selection."""
    subjects_cfg = cfg.get("subjects") or {}
    include = {str(s) for s in (subjects_cfg.get("include") or [])}
    exclude = {str(s) for s in (subjects_cfg.get("exclude") or [])}
    selection = cfg.get("bids_selection") or {}
    recordings = []
    pattern_a = str(bids_root / "sub-*" / "meg" / "*.con")
    pattern_b = str(bids_root / "sub-*" / "ses-*" / "meg" / "*.con")
    for path in sorted(glob.glob(pattern_a) + glob.glob(pattern_b)):
        ent = entities_from_name(path)
        sub = ent["subject"]
        if not sub or sub == "emptyroom":
            continue
        if include and sub not in include:
            continue
        if sub in exclude:
            continue
        if not _selection_allows(selection, ent):
            continue
        recordings.append(Recording(recording_key(ent), Path(path)))
    recordings.sort(key=lambda r: (r.key[0], r.key[1], _sort_index(r.key[3]), _sort_index(r.key[4]), r.key[2], r.key[5]))
    return recordings


def _sort_index(value: str) -> int:
    return int(value) if value.isdigit() else 0


def _selection_allows(selection: Mapping, ent: Mapping) -> bool:
    names = {"sessions": "session", "tasks": "task", "runs": "run", "splits": "split", "processings": "proc"}
    for sel_key, ent_key in names.items():
        wanted = selection.get(sel_key)
        value = ent.get(ent_key) or None
        if wanted:
            allowed = {None if v is None else str(v) for v in wanted}
            if value not in allowed and (value is None or _norm_index(value) not in allowed):
                return False
    excluded = selection.get("exclude") or {}
    for sel_key, ent_key in names.items():
        wanted = excluded.get(sel_key)
        value = ent.get(ent_key) or None
        if wanted and value in {None if v is None else str(v) for v in wanted}:
            return False
    return True


# ---------------------------------------------------------------------------
# Summary tables
# ---------------------------------------------------------------------------
def read_summary(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def row_key(row: Mapping) -> RecordingKey:
    """Recording key of a summary row: from its entity columns, else from the file it names."""
    if row.get("task"):
        return recording_key({"subject": row.get("subject"), "session": row.get("session"), "task": row.get("task"),
                              "run": row.get("run"), "split": row.get("split"), "proc": row.get("proc")})
    for column in ("con_path", "input_file", "in_fif", "raw_in", "file", "input_fif", "fif_out"):
        if row.get(column):
            ent = entities_from_name(row[column])
            if not ent["subject"]:
                ent["subject"] = str(row.get("subject") or "")
            return recording_key(ent)
    return recording_key({"subject": row.get("subject"), "session": row.get("session"), "run": row.get("run"),
                          "split": row.get("split")})


@dataclass
class Cell:
    state: str = MISSING
    label: str = ""
    detail: str = ""
    rows: list = field(default_factory=list)


def _exists(path_text: str) -> bool:
    return bool(path_text) and Path(path_text).is_file()


def _text(row: Mapping, column: str) -> str:
    return str(row.get(column) or "").strip()


def _fmt(value: str, digits: int = 1) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return value or "?"


def cell_for_stage(stage: StageSpec, rows: list[dict]) -> Cell:
    """Reduce the summary rows of one recording (or subject) for one stage to a cell."""
    if not rows:
        return Cell(MISSING, "", "no row in the summary")
    key = stage.key
    statuses = [_text(r, "status").lower() for r in rows]
    errors = [_text(r, "error") for r in rows if _text(r, "error")]
    warnings = [_text(r, "warning") for r in rows if _text(r, "warning")]
    messages = [_text(r, "message") for r in rows if _text(r, "message")]
    last = rows[-1]

    if key == "0":
        status = statuses[-1]
        output = _text(last, "output_con")
        if status == "error":
            return Cell(ERROR, "error", "; ".join(errors)[:300], rows)
        if status == "existing_output_unverified":
            return Cell(WARNING, "input changed", _text(last, "warning")[:300], rows)
        if status == "existing_output_not_calm":
            return Cell(WARNING, "not noise-reduced", _text(last, "warning")[:300], rows)
        if status in ("success", "skipped_existing_output") and _exists(output):
            label = "CALM" if _text(last, "origin") == "stage_0" else "CALM (by hand)"
            reduction = _text(last, "rms_reduction_pct")
            if reduction:
                label += f" -{_fmt(reduction)}%"
            if warnings:
                return Cell(WARNING, label, "; ".join(warnings)[:300], rows)
            return Cell(DONE, label, _text(last, "parameters"), rows)
        return Cell(MISSING, "no CALM file", output or status, rows)
    if key == "2":
        fif = next((_text(r, "fif_out") for r in reversed(rows) if _text(r, "fif_out")), "")
        if any(s == "error" for s in statuses) or (errors and not fif):
            return Cell(ERROR, "error", "; ".join(errors)[:300], rows)
        if fif and _exists(fif):
            rms = _text(last, "coreg_chosen_rms_mm")
            label = f"RMS {float(rms):.1f} mm" if rms else "FIF"
            if warnings:
                return Cell(WARNING, label, "; ".join(warnings)[:300], rows)
            return Cell(DONE, label, _text(last, "mrk_pairing") or "converted", rows)
        return Cell(MISSING, "no FIF", "; ".join(errors + warnings)[:300] or "FIF not found", rows)
    if key == "5":
        if any(s in ("success", "ok", "created", "up_to_date") for s in statuses):
            return Cell(DONE, "plots", "", rows)
        return Cell(ERROR if errors else WARNING, statuses[-1], "; ".join(errors)[:300], rows)
    if key == "6":
        if statuses[-1] == "error" or (errors and statuses[-1] != "single_marker"):
            return Cell(ERROR, "error", "; ".join(errors)[:300], rows)
        if statuses[-1] == "single_marker":
            return Cell(DONE, "1 marker", "one marker only: displacement not measurable", rows)
        moved = _text(last, "displacement_rms_mm")
        label = f"moved {_fmt(moved)} mm" if moved else "no value"
        if warnings:
            return Cell(WARNING, label, "; ".join(warnings)[:300], rows)
        return Cell(DONE, label, f"rotation {_fmt(_text(last, 'rotation_deg'))} deg", rows)
    if key in ("7", "8"):
        review = _text(last, "review_status").lower()
        if any(s in ("error", "failed") for s in statuses):
            return Cell(ERROR, "error", "; ".join(errors)[:300], rows)
        n = _text(last, "n_final_bads") if key == "7" else _text(last, "n_excluded")
        what = "bad" if key == "7" else "excluded"
        if review == "reviewed":
            return Cell(DONE, f"{n or 0} {what}", _text(last, "final_bads" if key == "7" else "excluded") or "none", rows)
        if review:
            return Cell(PENDING, "pending review", f"candidates: {_text(last, 'candidates') or 'none'}", rows)
        return Cell(WARNING, statuses[-1] or "?", "", rows)
    if key == "9":
        status = statuses[-1]
        out = _text(last, "out_fif")
        if "existing_output_unverified" in _text(last, "error"):
            return Cell(WARNING, "unverified", _text(last, "error")[:300] or "rerun with --overwrite", rows)
        if status in ("ok", "success", "skipped") and _exists(out):
            return Cell(DONE, "filtered", f"bads {_text(last, 'bad_channels') or 'none'}; ICA {_text(last, 'ica_excluded') or 'none'}", rows)
        if "unverified" in status or "blocked" in status or "pending" in status or "stale" in status:
            return Cell(WARNING, status, "; ".join(errors + messages)[:300] or "rerun with --overwrite", rows)
        if status in ("error", "failed"):
            return Cell(ERROR, status, "; ".join(errors)[:300], rows)
        return Cell(MISSING if not out else WARNING, status, "; ".join(errors)[:300], rows)
    if key == "3":
        status = statuses[-1]
        n_events = _text(last, "n_events") or _text(last, "events_found")
        if status in ("success", "ok", "created", "skipped_existing_output"):
            return Cell(DONE, f"{n_events} events", _text(last, "message")[:300], rows)
        if status.startswith("skipped") or status in ("no_events", "no_meg_files", "no_triggers_detected",
                                                      "incomplete_existing_output", "created_review_required"):
            # No events.json or wrong trigger mode: expected for sleep and rest runs.
            return Cell(WARNING, status.replace("skipped_", ""), "; ".join(errors + messages)[:300], rows)
        return Cell(ERROR, status, "; ".join(errors + messages)[:300], rows)
    if key == "10":
        created = [r for r in rows if _text(r, "status").lower() in ("created", "success", "ok", "skipped_existing_output")]
        failed = [r for r in rows if _text(r, "status").lower().startswith(("error", "failed", "no_usable", "ambiguous"))]
        blocked = [r for r in rows if "blocked" in _text(r, "status").lower() or "missing" in _text(r, "status").lower()]
        if failed:
            return Cell(ERROR, f"{len(failed)} failed", "; ".join(_text(r, "message") for r in failed)[:300], rows)
        if blocked:
            return Cell(WARNING, _text(blocked[0], "status"), "; ".join(_text(r, "message") for r in blocked)[:300], rows)
        if created:
            n_epochs = sum(int(float(_text(r, "n_epochs") or 0)) for r in created)
            return Cell(DONE, f"{len(created)} codes, {n_epochs} epochs", "", rows)
        return Cell(WARNING, statuses[-1], "", rows)
    if key == "17":
        if statuses[-1] in ("created", "success", "ok", "skipped_existing_output", "skipped"):
            return Cell(DONE, f"{_text(last, 'coreg_source') or 'fwd'}", f"sources {_text(last, 'n_sources')}", rows)
        return Cell(ERROR if statuses[-1] in ("error", "failed") else WARNING, statuses[-1], "; ".join(messages)[:300], rows)
    if key == "18":
        created = [r for r in rows if _text(r, "status").lower() in ("created", "success", "ok", "skipped_existing_output", "skipped")]
        failed = [r for r in rows if _text(r, "status").lower() in ("error", "failed")]
        if failed:
            return Cell(ERROR, f"{len(failed)} failed", "; ".join(_text(r, "message") for r in failed)[:300], rows)
        if created:
            return Cell(DONE, f"{len(created)} conditions", _text(last, "method"), rows)
        return Cell(WARNING, statuses[-1], "; ".join(messages)[:300], rows)
    if key == "13":
        if statuses[-1] == "template_fsaverage":
            return Cell(DONE, "fsaverage", "no T1: the template is used", rows)
        if statuses[-1] in ("complete", "skipped_complete", "success", "ok"):
            return Cell(DONE, "recon-all", _text(last, "freesurfer_version"), rows)
        if statuses[-1] in ("error", "failed"):
            return Cell(ERROR, statuses[-1], _text(last, "message")[:300], rows)
        return Cell(WARNING, statuses[-1] or "?", _text(last, "message")[:300], rows)
    if key == "14":
        review = _text(last, "review_status").lower()
        verdict = _text(last, "verdict")
        status = statuses[-1]
        if status in ("error", "failed"):
            return Cell(ERROR, status, (errors + [_text(last, "status_message")])[0][:300], rows)
        if verdict.lower() == "use_fsaverage":
            return Cell(DONE, "fsaverage", _text(last, "status_message")[:300] or "template anatomy", rows)
        if review == "reviewed" and verdict:
            accepted = verdict.lower() in ("pass", "pass_with_note", "accept", "ok", "good")
            visual = _text(last, "visual_check")
            detail = "; ".join(part for part in (_text(last, "verdict_note"), f"visual {visual}" if visual else "") if part)
            return Cell(DONE if accepted else WARNING, verdict, detail[:300], rows)
        if review == "not_applicable":
            return Cell(WARNING, status or "not applicable", _text(last, "status_message")[:300], rows)
        return Cell(PENDING, "pending verdict", f"{_text(last, 'n_flags') or 0} flags: {_text(last, 'flags')}"[:300], rows)
    if key == "15":
        status = statuses[-1]
        if status in ("complete", "success", "ok"):
            return Cell(DONE, "trans saved", f"median {_fmt(_text(last, 'dist_median_mm'))} mm", rows)
        if status in ("error", "failed"):
            return Cell(ERROR, status, _text(last, "message")[:300], rows)
        return Cell(PENDING, status or "incomplete", _text(last, "message")[:300], rows)
    if key == "16":
        status = statuses[-1]
        if status in ("complete", "success", "ok", "skipped", "skipped_existing_output"):
            return Cell(DONE, f"scale {_fmt(_text(last, 'scale_x'), 2)}", f"median {_fmt(_text(last, 'dist_median_mm'))} mm", rows)
        return Cell(ERROR if status in ("error", "failed") else WARNING, status, _text(last, "message")[:300], rows)
    # group stages and anything else: created vs the rest
    if all(s in ("created", "success", "ok", "skipped_existing_output") for s in statuses):
        return Cell(DONE, f"{len(rows)} rows", "", rows)
    bad = [s for s in statuses if s in ("error", "failed")]
    if bad:
        return Cell(ERROR, f"{len(bad)} failed", "; ".join(messages)[:300], rows)
    return Cell(WARNING, f"{len(rows)} rows", "; ".join(sorted(set(statuses)))[:300], rows)


# ---------------------------------------------------------------------------
# The board
# ---------------------------------------------------------------------------
@dataclass
class Board:
    config_path: Path
    cfg: dict
    bids_root: Path
    deriv_root: Path
    recordings: list
    subjects: list
    recording_cells: dict       # (stage key, recording key) -> Cell
    subject_cells: dict         # (stage key, subject) -> Cell
    group_rows: dict            # stage key -> rows
    summary_paths: dict         # stage key -> Path
    report_html: Path
    problems: list = field(default_factory=list)


def build_board(config_path: str | Path) -> Board:
    config_path = Path(config_path).resolve()
    cfg = load_config(config_path)
    bids_root = resolve_bids_root(cfg, config_path)
    deriv_root = bids_root / "derivatives"
    problems = []
    if not bids_root.is_dir():
        problems.append(f"dataset folder not found: {bids_root}")
    recordings = discover_recordings(bids_root, cfg) if bids_root.is_dir() else []
    subjects = sorted({r.key[0] for r in recordings})
    recording_cells, subject_cells, group_rows, summary_paths = {}, {}, {}, {}
    configure_events_stage(cfg, deriv_root)
    for stage in STAGES:
        if stage.summary is None:
            continue
        summary = deriv_root / stage_output_folder(cfg, stage) / stage.summary
        summary_paths[stage.key] = summary
        rows = read_summary(summary)
        if stage.level == "recording":
            by_key: dict = {}
            loose: dict = {}  # rows whose proc column is empty (stage 18 names the proc in the file only)
            for row in rows:
                key = row_key(row)
                by_key.setdefault(key, []).append(row)
                if not key[5]:
                    loose.setdefault(key[:5], []).append(row)
            for rec in recordings:
                if stage.key == "0":
                    # Stage 0 rows describe the raw recording; the same cell is shown on its
                    # CALM file (configs often select only proc-CALMnoisereduction recordings).
                    label = str(((cfg.get("calm") or {}).get("processing_label")) or "CALMnoisereduction")
                    if rec.key[5] in ("", label):
                        recording_cells[(stage.key, rec.key)] = cell_for_stage(stage, by_key.get(rec.key[:5] + ("",), []))
                    else:
                        recording_cells[(stage.key, rec.key)] = Cell(NOT_APPLICABLE, "", "other processing: no stage 0")
                    continue
                found = by_key.get(rec.key) or (loose.get(rec.key[:5], []) if rec.key[5] else [])
                recording_cells[(stage.key, rec.key)] = cell_for_stage(stage, found)
        elif stage.level == "subject":
            by_sub: dict = {}
            for row in rows:
                by_sub.setdefault(_subject_label(row.get("subject")), []).append(row)
            for sub in subjects:
                subject_cells[(stage.key, sub)] = cell_for_stage(stage, by_sub.get(sub, []))
        else:
            group_rows[stage.key] = rows
    explicit = ((cfg.get("reports") or {}).get("output_dir"))
    workspace = Path(os.path.expandvars(str(explicit))).expanduser() if explicit else deriv_root / "pipeline_report"
    if explicit and not workspace.is_absolute():
        workspace = bids_root / workspace
    report_html = workspace / "_output" / "report.html"
    return Board(config_path, cfg, bids_root, deriv_root, recordings, subjects, recording_cells, subject_cells,
                 group_rows, summary_paths, report_html, problems)


def _subject_label(value) -> str:
    text = str(value or "").strip()
    return text[4:] if text.startswith("sub-") else text


def board_counts(board: Board, stage: StageSpec) -> dict:
    cells = ([board.recording_cells[(stage.key, r.key)] for r in board.recordings] if stage.level == "recording"
             else [board.subject_cells[(stage.key, s)] for s in board.subjects] if stage.level == "subject" else [])
    counts = {state: 0 for state in (DONE, PENDING, WARNING, ERROR, MISSING)}
    for cell in cells:
        counts[cell.state] = counts.get(cell.state, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def stage_command(stage: StageSpec, config_path: str | Path, flags: list[str], extra: str = "",
                  interpreter: str | None = None) -> list[str]:
    """The command line the console runs for a stage (always the script, never an import)."""
    python = interpreter or sys.executable
    if stage.level == "report":
        command = [python, str(HERE / "report_generation" / "refresh.py"), "--config", str(config_path)]
    else:
        command = [python, str(stage.path), "-c", str(config_path)] + list(flags)
    if extra.strip():
        command += extra.split()
    return command


def stage_environment() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUNBUFFERED"] = "1"
    return env


def open_path(path: str | Path) -> None:
    """Open a file or folder with the system's default application."""
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
