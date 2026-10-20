"""
Shared helpers of the source-analysis stages:

    13-kit_auto_coreg.py      automatic template coregistration (fsaverage)
    14-kit_forward_model.py     source space, BEM and forward solution
    15-kit_inverse_solution.py noise covariance, inverse operator, source estimates
    16-kit_group_source.py     group averages and contrasts in source space
    17-kit_cluster_stats.py    spatio-temporal cluster permutation tests
    18-kit_rsa_decoding.py     dissimilarity matrices, RSA and time-resolved decoding

Everything here is plumbing shared by those stages: dataset root and subject
resolution (the same rules as stages 1-12), the condition catalogue of
``events.conditions``, where the earlier stages left their outputs (stage 9
epochs/evoked, stage 12 and 13 transforms), coregistration QA, and a few
matplotlib helpers. The science (what MNE computes) lives in the stages.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Mapping
from uuid import uuid4

import numpy as np
import yaml

import mne

from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import (
    COREG_STAGE,
    default_subjects_dir,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    RECORDING_KEY_COLUMNS,
    file_identity,
    load_summary_rows,
    parse_bids_entities_from_name,
    save_config_copy,
)

# Stage folder names under <bids_root>/derivatives/
STAGE_EPOCHS = "9-kit_evoked_response_single_channel"
STAGE_AUTO_COREG = "13-kit_auto_coreg"
STAGE_FORWARD = "14-kit_forward_model"
STAGE_INVERSE = "15-kit_inverse_solution"
STAGE_GROUP = "16-kit_group_source"
STAGE_CLUSTER = "17-kit_cluster_stats"
STAGE_RSA = "18-kit_rsa_decoding"

FSAVERAGE = "fsaverage"

# One row per recording in the source stages: the same key as stages 7-9.
RECORDING_KEY = RECORDING_KEY_COLUMNS


# ---------------------------------------------------------------------------
# Config, dataset root, subjects
# ---------------------------------------------------------------------------
def load_config(config_arg: str | Path) -> tuple[dict, Path]:
    config_path = Path(config_arg).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle) or {}
    print(f"Loaded config from: {config_path.resolve()}")
    return cfg, config_path


def resolve_bids_root(cfg: Mapping, config_path: Path) -> Path:
    """``<project.root_override or $project.root_env>/<project.name>`` (as every stage)."""
    proj = cfg.get("project", {}) or {}
    root_override = proj.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = config_path.resolve().parent / root
    else:
        root_env = proj.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    bids_root = root.resolve() / proj["name"]
    print(f"Resolved BIDS root: {bids_root}")
    return bids_root


def select_subjects(cfg: Mapping, candidates) -> list[str]:
    """``subjects.include``/``exclude`` and ``bids_selection`` applied to discovered subject labels."""
    sub_cfg = cfg.get("subjects", {}) or {}
    include = [str(s) for s in (sub_cfg.get("include") or [])]
    exclude = {str(s) for s in (sub_cfg.get("exclude") or [])}
    labels = sorted({strip_sub(s) for s in (include or candidates)}, key=natural_key)
    labels = [s for s in labels if s not in exclude]
    return BidsSelection.from_config(cfg).filter_subjects(labels)


def strip_sub(label) -> str:
    label = str(label)
    return label[4:] if label.startswith("sub-") else label


def natural_key(value) -> list:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", str(value))]


def truthy(value, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() not in {"0", "false", "no", "off", ""}


def stage_root(bids_root: Path, stage: str, *, create: bool = True) -> Path:
    path = Path(bids_root) / "derivatives" / stage
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def snapshot_config(cfg: Mapping, stage_dir: Path, config_path: Path) -> Path:
    """``<stage>/configs/config_<timestamp>.yml`` (verbatim copy of the YAML used)."""
    target = save_config_copy(cfg, stage_dir, source_path=config_path)
    print(f"Saved copy of config to: {target}")
    return target


def subjects_dir_from_config(cfg: Mapping, bids_root: Path) -> Path:
    """FreeSurfer SUBJECTS_DIR of stages 10/11/8 (``freesurfer.subjects_dir`` or the stage-10 default)."""
    fs_cfg = cfg.get("freesurfer", {}) or {}
    value = fs_cfg.get("subjects_dir") or os.environ.get("FREESURFER_SUBJECTS_DIR")
    if value:
        path = Path(os.path.expandvars(os.path.expanduser(str(value))))
        if not path.is_absolute():
            path = Path(bids_root) / path
        return path.resolve()
    return default_subjects_dir(bids_root)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# JSON records
# ---------------------------------------------------------------------------
def _json_default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    return str(value)


def write_json(path: Path, payload: Mapping) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True, default=_json_default) + "\n",
                             encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def read_json(path: Path) -> dict | None:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


# ---------------------------------------------------------------------------
# Conditions: events.conditions maps an event code to a name and factor levels
# ---------------------------------------------------------------------------
class ConditionCatalog:
    """
    ``events.conditions`` in the YAML::

        events:
          conditions:
            "18": {name: dialogue_phrase, task: dialogue, condition: phrase}

    Every key other than ``name`` is a factor (used for RSA model RDMs and
    for contrasts written with factor levels). A code that is not listed is
    named ``code-<code>`` and has no factors.
    """

    def __init__(self, cfg: Mapping | None):
        events_cfg = (cfg or {}).get("events", {}) or {}
        raw = events_cfg.get("conditions") or {}
        if not isinstance(raw, Mapping):
            raise ValueError("events.conditions must be a mapping of event code -> {name, factors...}")
        self.entries: dict[str, dict] = {}
        for code, spec in raw.items():
            code = str(int(code)) if str(code).strip().isdigit() else str(code)
            if isinstance(spec, str):
                spec = {"name": spec}
            spec = dict(spec or {})
            name = str(spec.get("name") or f"code-{code}")
            factors = {str(k): str(v) for k, v in spec.items() if k != "name" and v not in (None, "")}
            self.entries[code] = {"name": name, "factors": factors}
        self._by_name = {entry["name"]: code for code, entry in self.entries.items()}
        if len(self._by_name) != len(self.entries):
            raise ValueError("events.conditions: condition names must be unique")

    def name(self, code) -> str:
        code = str(int(code)) if str(code).strip().isdigit() else str(code)
        entry = self.entries.get(code)
        return entry["name"] if entry else f"code-{code}"

    def code(self, name_or_code) -> str:
        value = str(name_or_code)
        if value in self._by_name:
            return self._by_name[value]
        if value.startswith("code-"):
            return value[5:]
        return str(int(value)) if value.strip().isdigit() else value

    def factors(self, name_or_code) -> dict:
        entry = self.entries.get(self.code(name_or_code))
        return dict(entry["factors"]) if entry else {}

    def factor_names(self) -> list[str]:
        names: list[str] = []
        for entry in self.entries.values():
            for key in entry["factors"]:
                if key not in names:
                    names.append(key)
        return names

    def names(self) -> list[str]:
        return [entry["name"] for entry in self.entries.values()]

    def expand(self, items) -> list[str]:
        """
        Condition names from a YAML list that may hold names, codes or factor
        selectors (``{task: dialogue}`` selects every condition of that task).
        """
        out: list[str] = []
        for item in items or []:
            if isinstance(item, Mapping):
                for code, entry in self.entries.items():
                    if all(entry["factors"].get(str(k)) == str(v) for k, v in item.items()):
                        if entry["name"] not in out:
                            out.append(entry["name"])
            else:
                name = self.name(self.code(item))
                if name not in out:
                    out.append(name)
        return out


# ---------------------------------------------------------------------------
# Stage 9 outputs (epochs, evoked, provenance)
# ---------------------------------------------------------------------------
def recording_key(entities: Mapping) -> tuple:
    return tuple(str(entities.get(column) or "") for column in RECORDING_KEY)


def recording_stem(entities: Mapping) -> str:
    """``sub-X_ses-Y_task-T_run-R_split-S_proc-P`` (present entities only, stable order)."""
    tags = (("subject", "sub"), ("session", "ses"), ("task", "task"), ("acquisition", "acq"),
            ("run", "run"), ("split", "split"), ("recording", "rec"), ("processing", "proc"))
    parts = []
    for key, tag in tags:
        value = entities.get(key)
        if value in (None, ""):
            value = entities.get(tag)
        if value not in (None, ""):
            parts.append(f"{tag}-{value}")
    return "_".join(parts)


def entities_from_row(row: Mapping) -> dict:
    return {
        "subject": row.get("subject", ""), "session": row.get("session", ""), "task": row.get("task", ""),
        "run": row.get("run", ""), "split": row.get("split", ""), "processing": row.get("proc", ""),
    }


def stage6_recordings(bids_root: Path, cfg: Mapping, subject: str) -> list[dict]:
    """
    The stage-9 outputs of one subject, one entry per recording::

        {"entities", "key", "stem", "evoked_fif", "record" (the JSON), "conditions":
            {code: {"n_epochs", "n_events", "epochs_fif", "tmin", "tmax", "baseline"}}}

    Only recordings whose rows in ``epochs_evoked_summary.csv`` are ``created``
    (or ``skipped_existing_output``) and whose evoked file and JSON record
    exist are returned, so a recording stage 9 blocked never reaches the
    source stages.
    """
    selection = BidsSelection.from_config(cfg)
    rows = load_summary_rows(stage_root(bids_root, STAGE_EPOCHS, create=False) / "epochs_evoked_summary.csv")
    by_key: dict[tuple, dict] = {}
    for row in rows:
        if strip_sub(row.get("subject", "")) != subject:
            continue
        if row.get("status") not in ("created", "skipped_existing_output"):
            continue
        evoked_fif = Path(row.get("evoked_out") or "")
        if not str(evoked_fif) or str(evoked_fif) == "." or not evoked_fif.is_file():
            continue
        ent = parse_bids_entities_from_name(evoked_fif)
        if not selection.matches(ent):
            continue
        key = recording_key(ent)
        entry = by_key.get(key)
        if entry is None:
            record = read_json(evoked_fif.with_suffix(".json")) or {}
            entry = {
                "entities": ent, "key": key, "stem": recording_stem(ent),
                "evoked_fif": evoked_fif, "record": record, "conditions": {},
            }
            for item in record.get("conditions") or []:
                entry["conditions"][str(item.get("code"))] = {
                    "n_epochs": int(item.get("n_epochs") or 0), "n_events": int(item.get("n_events") or 0),
                    "epochs_fif": Path(item.get("epochs_out") or ""), "tmin": item.get("tmin"),
                    "tmax": item.get("tmax"), "baseline": item.get("baseline"),
                }
            by_key[key] = entry
        code = str(row.get("ev_code") or "")
        if code and code not in entry["conditions"]:
            entry["conditions"][code] = {
                "n_epochs": int(row.get("n_epochs") or 0), "n_events": int(row.get("n_events") or 0),
                "epochs_fif": Path(row.get("epochs_out") or ""), "tmin": row.get("tmin"),
                "tmax": row.get("tmax"), "baseline": row.get("baseline"),
            }
    return [by_key[key] for key in sorted(by_key, key=lambda k: [natural_key(v) for v in k])]


def stage6_subjects(bids_root: Path) -> list[str]:
    rows = load_summary_rows(stage_root(bids_root, STAGE_EPOCHS, create=False) / "epochs_evoked_summary.csv")
    return sorted({strip_sub(row.get("subject", "")) for row in rows if row.get("status") == "created"},
                  key=natural_key)


def read_evokeds_by_code(evoked_fif: Path) -> dict[str, mne.Evoked]:
    """Stage 9 writes one Evoked per event code with comment ``code-<code>``."""
    out = {}
    for evoked in mne.read_evokeds(str(evoked_fif), verbose=False):
        comment = str(evoked.comment or "")
        code = comment[5:] if comment.startswith("code-") else comment
        out[code] = evoked
    return out


# ---------------------------------------------------------------------------
# Stage 15 outputs: one source estimate per recording and condition
# ---------------------------------------------------------------------------
def group_settings(cfg: Mapping) -> dict:
    group = ((cfg.get("source") or {}).get("group") or {})
    inverse = ((cfg.get("source") or {}).get("inverse") or {})
    return {
        "conditions": list(group.get("conditions") or []),
        "contrasts": list(group.get("contrasts") or []),
        "min_subjects": int(group.get("min_subjects", 3)),
        "peak_window": [float(v) for v in (group.get("peak_window") or [0.0, 1.0])],
        "save_plots": truthy(group.get("save_plots", True), True),
        "method": str(inverse.get("method", "dSPM")),
        "morph_to": str((inverse.get("morph") or {}).get("subject_to", FSAVERAGE)),
    }


def contrasts_from_config(cfg: Mapping, catalog: ConditionCatalog, available, items=None) -> list[dict]:
    """
    ``[{name, a: [condition names], b: [condition names]}]`` from
    ``source.group.contrasts`` (or ``items`` when a stage has its own list).
    ``a``/``b`` hold names, codes or factor selectors; conditions that no
    subject has are dropped from the lists.
    """
    items = list(items) if items else list(((cfg.get("source") or {}).get("group") or {}).get("contrasts") or [])
    available = set(available)
    out = []
    for item in items:
        if not isinstance(item, Mapping) or "a" not in item or "b" not in item:
            raise ValueError("each contrast needs name, a and b (lists of conditions)")
        a = [n for n in catalog.expand(item["a"] if isinstance(item["a"], list) else [item["a"]]) if n in available]
        b = [n for n in catalog.expand(item["b"] if isinstance(item["b"], list) else [item["b"]]) if n in available]
        name = str(item.get("name") or f"{'+'.join(a)}_vs_{'+'.join(b)}")
        out.append({"name": re.sub(r"[^A-Za-z0-9_+-]+", "", name), "a": a, "b": b})
    return out


def stage10_subject_conditions(bids_root: Path, cfg: Mapping) -> dict:
    """
    ``{subject: {condition: {"code", "recordings": [{"stem", "stc", "nave", "labels_tsv"}]}}}``
    from ``inverse_summary.csv`` (rows ``created``/``skipped_existing_output`` whose STC exists).
    """
    selection = BidsSelection.from_config(cfg)
    out: dict[str, dict] = {}
    for row in load_summary_rows(stage_root(bids_root, STAGE_INVERSE, create=False) / "inverse_summary.csv"):
        if row.get("status") not in ("created", "skipped_existing_output"):
            continue
        base = str(row.get("stc") or "")
        if not base or not Path(base + "-lh.stc").is_file():
            continue
        ent = entities_from_row(row)
        if not selection.matches(ent):
            continue
        subject = strip_sub(row.get("subject", ""))
        name = str(row.get("condition") or "")
        entry = out.setdefault(subject, {}).setdefault(name, {"code": str(row.get("code") or ""), "recordings": []})
        entry["recordings"].append({
            "stem": recording_stem(ent), "stc": base, "nave": int(float(row.get("nave") or 0) or 0),
            "labels_tsv": str(row.get("labels_tsv") or ""), "peak_time_s": row.get("peak_time_s"),
        })
    return {sub: out[sub] for sub in sorted(out, key=natural_key)}


def read_stc(base: str | Path, subject: str = FSAVERAGE) -> mne.SourceEstimate:
    return mne.read_source_estimate(str(base), subject=subject)


def _crop_common(stcs):
    tmin = max(float(s.tmin) for s in stcs)
    tmax = min(float(s.times[-1]) for s in stcs)
    out = [s.copy().crop(tmin, tmax, include_tmax=True) for s in stcs]
    n = min(s.data.shape[1] for s in out)
    for s in out:
        if s.data.shape[1] != n:
            s.crop(s.tmin, s.times[n - 1], include_tmax=True)
    return out


def subject_condition_stc(entry: Mapping) -> mne.SourceEstimate:
    """The subject's estimate of one condition: its recordings' STCs averaged with nave weights."""
    recordings = list(entry["recordings"])
    stcs = [read_stc(r["stc"]) for r in recordings]
    if len(stcs) == 1:
        return stcs[0]
    stcs = _crop_common(stcs)
    weights = np.array([max(float(r["nave"]), 1.0) for r in recordings])
    data = np.tensordot(weights / weights.sum(), np.stack([s.data for s in stcs]), axes=1)
    first = stcs[0]
    return mne.SourceEstimate(data, vertices=first.vertices, tmin=first.tmin, tstep=first.tstep, subject=first.subject)


def read_label_tsv(path: str | Path):
    """``(times, matrix labels x times, label names)`` of a stage-15/16 label time-course TSV."""
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
    data = np.loadtxt(str(path), delimiter="\t", skiprows=1, ndmin=2)
    return data[:, 0], data[:, 1:].T, header[1:]


def subject_label_courses(per_subject: Mapping, subjects, names):
    """
    Per subject, the ROI time courses (labels x times) averaged over the
    conditions ``names`` (nave-weighted over recordings). ``(courses, label_names, times)``;
    ``(None, None, None)`` when a TSV is missing or the labels differ.
    """
    names = [names] if isinstance(names, str) else list(names)
    courses, label_names, times = [], None, None
    for sub in subjects:
        per_condition = []
        for name in names:
            entry = per_subject[sub].get(name)
            if entry is None:
                return None, None, None
            stack, weights = [], []
            for rec in entry["recordings"]:
                tsv = rec.get("labels_tsv")
                if not tsv or not Path(tsv).is_file():
                    return None, None, None
                t, matrix, labels = read_label_tsv(tsv)
                if label_names is None:
                    label_names, times = labels, t
                elif labels != label_names:
                    return None, None, None
                stack.append(matrix)
                weights.append(max(float(rec.get("nave") or 0), 1.0))
            n = min(m.shape[1] for m in stack)
            w = np.array(weights) / np.sum(weights)
            per_condition.append(np.tensordot(w, np.stack([m[:, :n] for m in stack]), axes=1))
        n = min(m.shape[1] for m in per_condition)
        courses.append(np.mean([m[:, :n] for m in per_condition], axis=0))
    n = min(c.shape[1] for c in courses)
    return [c[:, :n] for c in courses], label_names, times[:n]


# ---------------------------------------------------------------------------
# Coregistration transforms: stage 12 (reviewed) and 13 (automatic)
# ---------------------------------------------------------------------------
def _trans_readable(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        mne.read_trans(str(path), verbose=False)
    except Exception:
        return False
    return True


def stage8_coreg(bids_root: Path, cfg: Mapping, subject: str) -> dict | None:
    """The stage-12 transform of a subject when its summary row is ``complete`` and readable."""
    rows = load_summary_rows(stage_root(bids_root, COREG_STAGE, create=False) / "coreg_summary.csv")
    for row in rows:
        if strip_sub(row.get("subject", "")) != subject:
            continue
        if row.get("status") != "complete":
            return None
        trans = Path(row.get("trans_fif") or "")
        if not _trans_readable(trans):
            return None
        sidecar = read_json(trans.with_suffix(".json")) or {}
        mri_subject = row.get("mri_subject") or ""
        mri_image = ((sidecar.get("inputs") or {}).get("mri_image") or {}).get("path")
        if mri_image:
            subjects_dir = Path(mri_image).parents[2]
        elif row.get("mri_source") == "fsaverage":
            subjects_dir = stage_root(bids_root, COREG_STAGE, create=False) / "subjects"
        else:
            subjects_dir = subjects_dir_from_config(cfg, bids_root)
        return {
            "source": "stage8", "stage": COREG_STAGE, "trans_fif": trans, "mri_subject": mri_subject,
            "subjects_dir": subjects_dir, "mri_source": row.get("mri_source") or "", "reviewed": True,
            "qa": sidecar.get("qa") or {k: row.get(k) for k in ("dist_median_mm", "dist_p95_mm", "n_headshape_points")},
            "message": row.get("message") or "",
        }
    return None


def auto_coreg(bids_root: Path, subject: str) -> dict | None:
    """The stage 13 transform of a subject when its row is ``complete`` and readable."""
    rows = load_summary_rows(stage_root(bids_root, STAGE_AUTO_COREG, create=False) / "auto_coreg_summary.csv")
    for row in rows:
        if strip_sub(row.get("subject", "")) != subject:
            continue
        if row.get("status") != "complete":
            return None
        trans = Path(row.get("trans_fif") or "")
        if not _trans_readable(trans):
            return None
        sidecar = read_json(trans.with_suffix(".json")) or {}
        return {
            "source": "auto", "stage": STAGE_AUTO_COREG, "trans_fif": trans,
            "mri_subject": row.get("mri_subject") or "", "subjects_dir": Path(row.get("subjects_dir") or ""),
            "mri_source": row.get("mri_source") or "fsaverage", "reviewed": False,
            "qa": sidecar.get("qa") or {}, "scale": sidecar.get("scale"), "message": row.get("message") or "",
        }
    return None


def coreg_for_subject(bids_root: Path, cfg: Mapping, subject: str) -> tuple[dict | None, str]:
    """
    The transform the source stages use for a subject, following
    ``source.coregistration``: ``stage8_then_auto`` (default; the reviewed stage-12
    transform when complete, otherwise stage 13), ``stage8`` or ``auto``.
    Returns ``(coreg, message)``; ``coreg`` is None when nothing usable exists.
    """
    policy = str(((cfg.get("source") or {}).get("coregistration") or "stage8_then_auto")).strip().lower()
    if policy not in {"stage8_then_auto", "stage8", "auto"}:
        raise ValueError("source.coregistration must be stage8_then_auto, stage8 or auto")
    if policy in {"stage8_then_auto", "stage8"}:
        coreg = stage8_coreg(bids_root, cfg, subject)
        if coreg:
            return coreg, "reviewed stage-12 transform"
        if policy == "stage8":
            return None, "no complete stage-12 transform (coregistration: stage8)"
    coreg = auto_coreg(bids_root, subject)
    if coreg:
        return coreg, "automatic stage 13 transform (not reviewed)"
    return None, ("no complete stage-12 transform and no stage 13 transform; run 12-kit_mri_coreg.py "
                  "or 13-kit_auto_coreg.py")


def head_to_mri(trans) -> mne.transforms.Transform:
    from mne.io.constants import FIFF
    from mne.transforms import invert_transform
    if trans["from"] == FIFF.FIFFV_COORD_MRI:
        return invert_transform(trans)
    return trans


def coreg_qa(info, trans, mri_subject: str, subjects_dir: Path) -> dict:
    """Head-shape-point to scalp distances in mm (``mne.dig_mri_distances``) and fiducial errors."""
    from mne.io.constants import FIFF
    from mne.transforms import apply_trans
    trans = head_to_mri(trans)
    distances = mne.dig_mri_distances(
        info, trans, mri_subject, subjects_dir=str(subjects_dir), dig_kinds="auto",
        exclude_frontal=False, on_defects="warn", verbose=False,
    ) * 1000.0
    qa = {
        "n_headshape_points": int(len(distances)),
        "dist_mean_mm": float(np.mean(distances)), "dist_median_mm": float(np.median(distances)),
        "dist_p95_mm": float(np.percentile(distances, 95)), "dist_max_mm": float(np.max(distances)),
        "n_points_over_5mm": int(np.sum(distances > 5.0)),
    }
    fid_file = Path(subjects_dir) / mri_subject / "bem" / f"{mri_subject}-fiducials.fif"
    names = {1: "lpa", 2: "nasion", 3: "rpa"}
    if fid_file.is_file():
        try:
            mri_fids, _ = mne.io.read_fiducials(str(fid_file))
            mri_points = {names.get(int(item["ident"])): np.asarray(item["r"]) for item in mri_fids}
            for item in info["dig"] or []:
                if int(item["kind"]) == FIFF.FIFFV_POINT_CARDINAL:
                    name = names.get(int(item["ident"]))
                    if name in mri_points:
                        in_mri = apply_trans(trans, np.asarray(item["r"]))
                        qa[f"{name}_err_mm"] = float(np.linalg.norm(in_mri - mri_points[name]) * 1000.0)
        except Exception as exc:
            qa["fiducial_error"] = f"{type(exc).__name__}: {exc}"
    return qa, distances


def template_subjects_dir(cfg: Mapping, bids_root: Path) -> Path:
    """
    A SUBJECTS_DIR that holds a complete fsaverage (morph target, parcellation
    labels, surfaces for the figures). Looked up in order: ``source.template_subjects_dir``,
    ``coregistration.automatic.subjects_dir``, stage 13's ``subjects`` folder,
    the FreeSurfer SUBJECTS_DIR of stages 10/12, stage 12's ``subjects`` folder.
    When none has it, MNE's fsaverage bundle is fetched into the first candidate.
    """
    candidates: list[Path] = []
    for value in (((cfg.get("source") or {}).get("template_subjects_dir")),
                  (((cfg.get("coregistration") or {}).get("automatic") or {}).get("subjects_dir"))):
        if value:
            path = Path(os.path.expandvars(os.path.expanduser(str(value))))
            candidates.append(path if path.is_absolute() else (Path(bids_root) / path).resolve())
    candidates.append(stage_root(bids_root, STAGE_AUTO_COREG, create=False) / "subjects")
    candidates.append(subjects_dir_from_config(cfg, bids_root))
    candidates.append(stage_root(bids_root, COREG_STAGE, create=False) / "subjects")
    for candidate in candidates:
        template = candidate / FSAVERAGE
        if ((template / "surf" / "lh.sphere.reg").is_file() and (template / "surf" / "lh.inflated").is_file()
                and (template / "label" / "lh.aparc.annot").is_file()):
            return candidate
    print(f"No complete fsaverage found; fetching MNE's fsaverage into {candidates[0]}")
    ensure_fsaverage(candidates[0])
    return candidates[0]


def morph_subjects_dir(mri_subject: str, subjects_dir: Path, template: str, template_dir: Path, scratch: Path) -> Path:
    """
    A SUBJECTS_DIR in which ``mne.compute_source_morph`` finds both the subject
    and the template. When the subject's own directory already holds the
    template (stage 13's folder, or a FreeSurfer directory with fsaverage),
    it is used as is. Otherwise the spherical registrations of both
    (``surf/{lh,rh}.sphere.reg``, plus the template's ``surf/{lh,rh}.sphere``
    for the ico vertex selection) are copied into ``scratch`` (a few MB), which
    keeps the FreeSurfer directory untouched.
    """
    subjects_dir = Path(subjects_dir)
    if (subjects_dir / template / "surf" / "lh.sphere.reg").is_file() and (subjects_dir / mri_subject / "surf" / "lh.sphere.reg").is_file():
        return subjects_dir
    import shutil
    scratch = Path(scratch)
    wanted = {mri_subject: (subjects_dir, ("lh.sphere.reg", "rh.sphere.reg", "lh.sphere", "rh.sphere")),
              template: (Path(template_dir), ("lh.sphere.reg", "rh.sphere.reg", "lh.sphere", "rh.sphere"))}
    for name, (source_root, files) in wanted.items():
        for file_name in files:
            source = source_root / name / "surf" / file_name
            target = scratch / name / "surf" / file_name
            if not source.is_file():
                continue
            if target.is_file() and target.stat().st_size == source.stat().st_size and target.stat().st_mtime_ns >= source.stat().st_mtime_ns:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return scratch


def ensure_fsaverage(subjects_dir: Path) -> Path:
    """
    ``<subjects_dir>/fsaverage`` with MNE's bundle (surfaces, BEM surfaces,
    fiducials, ico source spaces). ``mne.datasets.fetch_fsaverage`` verifies the
    files and downloads only what is missing.
    """
    subjects_dir = Path(subjects_dir)
    subjects_dir.mkdir(parents=True, exist_ok=True)
    path = mne.datasets.fetch_fsaverage(subjects_dir=str(subjects_dir), verbose=False)
    return Path(path)


# ---------------------------------------------------------------------------
# Combining recordings of one subject
# ---------------------------------------------------------------------------
def combine_evokeds_nave(evokeds: list[mne.Evoked], *, interpolate_bads: bool = True) -> mne.Evoked:
    """
    One Evoked per subject and condition: the recordings' averages combined
    weighted by their number of epochs (``mne.combine_evoked(weights='nave')``).
    Bad channels differ between recordings, so they are interpolated first
    (``Evoked.interpolate_bads``) when requested; otherwise the union is kept bad.
    """
    if len(evokeds) == 1 and not (interpolate_bads and evokeds[0].info["bads"]):
        return evokeds[0]
    prepared = []
    for evoked in evokeds:
        evoked = evoked.copy()
        if interpolate_bads and evoked.info["bads"]:
            evoked.interpolate_bads(reset_bads=True, verbose=False)
        prepared.append(evoked)
    if len(prepared) == 1:
        return prepared[0]
    if not interpolate_bads:
        union = sorted(set().union(*(set(e.info["bads"]) for e in prepared)))
        for evoked in prepared:
            evoked.info["bads"] = union
    return mne.combine_evoked(prepared, weights="nave")


def common_time_window(times_list: list[np.ndarray]) -> tuple[float, float]:
    """The time window every array covers (largest tmin, smallest tmax)."""
    tmin = max(float(t[0]) for t in times_list)
    tmax = min(float(t[-1]) for t in times_list)
    if tmax <= tmin:
        raise ValueError("the recordings/conditions share no common time window")
    return tmin, tmax


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def use_agg():
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    return plt


def save_figure(fig, path: Path, dpi: int = 110) -> Path:
    import matplotlib.pyplot as plt
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.stem + ".pending.png")
    fig.savefig(temporary, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    os.replace(temporary, path)
    return path


def figure_to_array(fig) -> np.ndarray:
    import matplotlib.pyplot as plt
    fig.canvas.draw()
    array = np.asarray(fig.canvas.buffer_rgba()).copy()
    plt.close(fig)
    return array


def stc_brain_views(stc, subject: str, subjects_dir: Path, *, initial_time: float, clim=None,
                    hemis=("lh", "rh"), views=("lat", "med"), title: str = "", colormap="hot",
                    time_label: str | None = None) -> "matplotlib.figure.Figure":
    """
    A grid of cortical surface views, one panel per hemisphere and view,
    rendered with MNE's matplotlib backend (``SourceEstimate.plot(backend='matplotlib')``
    on the ico-4 mesh of the inflated surface). No window, no GPU and no
    display are needed, which is what a stage running unattended on Windows
    requires: MNE's 3-D Brain needs an exposed Qt window and returns an empty
    buffer when rendered hidden (tried on 2026-10-12). The colour scale is the
    same in every panel (``clim='auto'``: percentiles of the whole estimate).
    """
    import warnings
    plt = use_agg()
    panels = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # the matplotlib backend is deprecated for MNE 1.15; the PC runs 1.13
        for hemi in hemis:
            for view in views:
                fig = stc.plot(
                    subject=subject, subjects_dir=str(subjects_dir), hemi=hemi, views=view, initial_time=initial_time,
                    backend="matplotlib", colormap=colormap, clim=clim if clim is not None else "auto",
                    time_viewer=False, time_label=time_label, colorbar=True, spacing="ico4", verbose=False,
                )
                panels.append((f"{hemi} {view}", figure_to_array(fig)))
    n_cols = len(views)
    n_rows = len(hemis)
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(4.2 * n_cols, 3.6 * n_rows), squeeze=False)
    for ax, (label, image) in zip(axes.ravel(), panels):
        ax.imshow(image)
        ax.set_title(label, fontsize=9)
        ax.axis("off")
    if title:
        fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return fig


def plot_time_courses(times: np.ndarray, series: Mapping[str, np.ndarray], *, title: str, ylabel: str,
                      sem: Mapping[str, np.ndarray] | None = None, spans=None, hline=None,
                      xlabel: str = "Time (s)", figsize=(8, 3.2)):
    """Lines (mean, with a shaded SEM when given) plus optional significant spans."""
    plt = use_agg()
    fig, ax = plt.subplots(figsize=figsize)
    for name, values in series.items():
        line, = ax.plot(times, values, label=name, lw=1.4)
        if sem and name in sem:
            ax.fill_between(times, values - sem[name], values + sem[name], color=line.get_color(), alpha=0.2, lw=0)
    for start, stop in spans or []:
        ax.axvspan(start, stop, color="#ffd54f", alpha=0.35, lw=0)
    if hline is not None:
        ax.axhline(hline, color="k", lw=0.6, ls="--")
    ax.axvline(0.0, color="k", lw=0.6)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=10)
    if len(series) > 1 or sem:
        ax.legend(fontsize=7, ncol=2, frameon=False)
    fig.tight_layout()
    return fig


def cluster_spans(mask: np.ndarray, times: np.ndarray) -> list[tuple[float, float]]:
    """Contiguous True runs of a 1-D mask as (start, stop) in seconds."""
    spans = []
    start = None
    for index, flag in enumerate(mask):
        if flag and start is None:
            start = index
        if not flag and start is not None:
            spans.append((float(times[start]), float(times[index - 1])))
            start = None
    if start is not None:
        spans.append((float(times[start]), float(times[-1])))
    return spans


def cluster_rng_kwargs(seed: int) -> dict:
    """``rng=`` for MNE >= 1.13's cluster tests, ``seed=`` for older releases (the old name is deprecated)."""
    import inspect
    from mne.stats import permutation_cluster_1samp_test
    return {"rng": seed} if "rng" in inspect.signature(permutation_cluster_1samp_test).parameters else {"seed": seed}


def t_threshold(p_value: float, n_subjects: int, tail: int) -> float:
    """Cluster-forming t threshold for a one-sample test with ``n_subjects - 1`` df."""
    from scipy import stats
    df = max(int(n_subjects) - 1, 1)
    if tail == 0:
        return float(stats.t.ppf(1.0 - float(p_value) / 2.0, df))
    return float(stats.t.ppf(1.0 - float(p_value), df))


def fsaverage_ico_vertices(subjects_dir: Path, grade: int = 4) -> list[np.ndarray]:
    return mne.grade_to_vertices(FSAVERAGE, grade, subjects_dir=str(subjects_dir), verbose=False)


__all__ = [name for name in dir() if not name.startswith("_")]
