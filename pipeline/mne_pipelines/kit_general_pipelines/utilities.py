import sys
import re
import csv
import json
import shutil

from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Mapping

import yaml
import mne
from mne_bids import find_matching_paths
import numpy as np

from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import (  # noqa: E402
    file_identity as _fs_file_identity,
    same_identity,
    identities_match,
    content_digest,
)


def _console_utf8_tolerant():
    """Never let a progress message kill a stage.

    When stdout is redirected to a file or the console code page is not UTF-8
    (cp1252 on most Windows installs), Python's text streams raise
    UnicodeEncodeError on the arrows and symbols the stages print. Keep the
    stream's encoding but replace what it cannot encode (``\\u2192`` style),
    so logs stay readable and the stage keeps running. Set PYTHONUTF8=1 (or
    PYTHONIOENCODING=utf-8) in the environment to get the symbols themselves.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None and hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
                stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


_console_utf8_tolerant()



@dataclass(frozen=True)
class _NYUADKitConstants:

    # Trigger channels
    trigger_channels_MNE: List[str] = field(default_factory=lambda: [
        'MISC 001', 'MISC 002', 'MISC 003', 'MISC 004',
        'MISC 005', 'MISC 006', 'MISC 007', 'MISC 008'
    ])
    trigger_channels_KIT: List[int] = field(default_factory=lambda: [224, 225, 226, 227, 228, 229, 230, 231])
    # Photodiode: KIT 232
    photodiode_channels_MNE: List[str] = field(default_factory=lambda: ['MISC 009'])
    photodiode_channels_KIT: List[int] = field(default_factory=lambda: [232])
    # Trigger lines followed by the photodiode channels (for display; the trigger lists above are unchanged)
    trigger_and_photodiode_channels_MNE: List[str] = field(default_factory=lambda: [
        'MISC 001', 'MISC 002', 'MISC 003', 'MISC 004',
        'MISC 005', 'MISC 006', 'MISC 007', 'MISC 008',
        'MISC 009'
    ])
    LINE_FREQUENCY = 50
    # Plotting defaults
    DEFAULT_MISC_CHANNELS_AMPLITUDE_SCALE: float = 1.5
    DEFAULT_TIME_SCALE: float = 100.0

    # BIDS / file-naming constants (static for your setup)
    DATATYPE: str = "meg"
    MEG_EXTENSIONS: List[str] = field(default_factory=lambda: [".con"])
    HEAD_POSITION_INDICATOR_EXTENSIONS: List[str] = field(default_factory=lambda: [".mrk"])
    NOISE_PROCESSING_LABEL: str = "CALMnoisereduction"
    IGNORE_PROCESSING_LABEL: str = "CALMnoisereduction"
    HEADSHAPE_EXTENSIONS: List[str] = field(default_factory=lambda: [".txt"])
    ACQ_LABEL_DIGITIZER_POINTS: str = "points"
    ACQ_LABEL_DIGITIZER_HEAD: str = "head"
    TRIGGER_MODE: List[str] = field(default_factory=lambda: [
        "Single-channel trigger mode",
        "Binary-coded trigger mode"
    ])
    EVENTS_EXTENSIONS: List[str] = field(default_factory=lambda: [".csv", ".tsv"])
    METADATA_EXTENSIONS: List[str] = field(default_factory=lambda: [".json"])

    # Derived mappings
    KIT_from_MNE: Dict[str, int] = field(init=False)
    MNE_from_KIT: Dict[int, str] = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "KIT_from_MNE",
                           dict(zip(self.trigger_channels_MNE, self.trigger_channels_KIT)))
        object.__setattr__(self, "MNE_from_KIT",
                           dict(zip(self.trigger_channels_KIT, self.trigger_channels_MNE)))

    # Optional: quick dict view
    def asdict(self) -> Dict:
        return asdict(self)

# Single, shared instance to import elsewhere
NYUAD_KIT_CONSTANTS = _NYUADKitConstants()


KIT2FIFF_DERIVATIVE_NAME = "2-kit_con_to_fif"
# Folder names of earlier versions of stage 2, read when the current one is absent.
KIT2FIFF_LEGACY_DERIVATIVE_NAMES = ("2-kit_con_to_fif_manual", "kit2fiff")


_SELECTION_ENTITY_TAGS = {
    "sub": "subject",
    "ses": "session",
    "task": "task",
    "acq": "acq",
    "ce": "ce",
    "trc": "trc",
    "run": "run",
    "proc": "proc",
    "rec": "rec",
    "space": "space",
    "split": "split",
    "desc": "description",
}
_SELECTION_ENTITY_RE = re.compile(
    r"(?:^|_)(sub|ses|task|acq|ce|trc|run|proc|rec|space|split|desc)-([^_.]+)"
)

_SELECTION_ENTITY_KEYS = {
    "subjects": ("subject", "sub"),
    "sessions": ("session", "ses"),
    "tasks": ("task",),
    "acquisitions": ("acquisition", "acq"),
    "runs": ("run",),
    "processings": ("processing", "proc"),
    "recordings": ("recording", "rec"),
    "spaces": ("space",),
    "splits": ("split",),
    "descriptions": ("description", "desc"),
}


def parse_bids_entities_from_name(path: str | Path) -> dict[str, str]:
    """Read selection entities from a BIDS-style derivative filename."""
    path = Path(path)
    entities = {
        _SELECTION_ENTITY_TAGS[match.group(1)]: match.group(2)
        for match in _SELECTION_ENTITY_RE.finditer(path.name)
    }
    for entity, prefix in (("subject", "sub-"), ("session", "ses-")):
        if entity not in entities:
            for part in reversed(path.parts[:-1]):
                if part.startswith(prefix):
                    entities[entity] = part[len(prefix):]
                    break
    return entities


def _selection_contains(values, value) -> bool:
    """Whether a selector list holds ``value``; ``runs: [1]`` matches the label ``01`` (same integer)."""
    if value in values:
        return True
    if value is None or not str(value).isdigit():
        return False
    return any(item is not None and str(item).isdigit() and int(item) == int(value) for item in values)


def _selection_values(value) -> tuple[str | None, ...] | None:
    if value is None or value == "":
        return None
    if isinstance(value, Mapping):
        raise ValueError("BIDS selector values must be a scalar or list, not a mapping")
    values = value if isinstance(value, (list, tuple, set)) else (value,)
    if not values:
        return None
    return tuple(None if item is None else str(item) for item in values)


@dataclass(frozen=True)
class BidsSelection:
    """The shared ``bids_selection`` rules for raw and derivative MEG files.

    A missing or empty selector means all values. A list containing YAML
    ``null`` matches files where that BIDS entity is absent. Exclusions win
    over inclusions and are applied after the MNE-BIDS file search.
    """

    subjects: tuple[str | None, ...] | None = None
    sessions: tuple[str | None, ...] | None = None
    tasks: tuple[str | None, ...] | None = None
    acquisitions: tuple[str | None, ...] | None = None
    runs: tuple[str | None, ...] | None = None
    processings: tuple[str | None, ...] | None = None
    recordings: tuple[str | None, ...] | None = None
    spaces: tuple[str | None, ...] | None = None
    splits: tuple[str | None, ...] | None = None
    descriptions: tuple[str | None, ...] | None = None
    exclude: Mapping[str, tuple[str | None, ...] | None] = field(default_factory=dict)

    @classmethod
    def from_config(cls, config: Mapping | None) -> "BidsSelection":
        values = (config or {}).get("bids_selection")
        if values is None:
            values = {}
        if not isinstance(values, Mapping):
            raise ValueError("bids_selection must be a YAML mapping")
        unknown_includes = set(values) - set(_SELECTION_ENTITY_KEYS) - {"exclude"}
        if unknown_includes:
            raise ValueError(
                "Unknown bids_selection criteria: "
                + ", ".join(sorted(str(key) for key in unknown_includes))
            )
        excluded = values.get("exclude")
        if excluded is None:
            excluded = {}
        if not isinstance(excluded, Mapping):
            raise ValueError("bids_selection.exclude must be a YAML mapping")
        unknown = set(excluded) - set(_SELECTION_ENTITY_KEYS)
        if unknown:
            raise ValueError(
                "Unknown bids_selection.exclude criteria: "
                + ", ".join(sorted(str(key) for key in unknown))
            )
        included = {
            key: _selection_values(values.get(key))
            for key in _SELECTION_ENTITY_KEYS
        }
        included["exclude"] = {
            key: _selection_values(excluded.get(key))
            for key in _SELECTION_ENTITY_KEYS
        }
        return cls(**included)

    def matches(
        self,
        candidate: Mapping | str | Path,
        *,
        keys: tuple[str, ...] | None = None,
    ) -> bool:
        """Match a MNE-BIDS path, entity mapping, or derivative filename."""
        if isinstance(candidate, Mapping):
            entities = candidate
        else:
            entities = getattr(candidate, "entities", None)
            if entities is None:
                entities = parse_bids_entities_from_name(candidate)

        for key in _SELECTION_ENTITY_KEYS if keys is None else keys:
            entity_keys = _SELECTION_ENTITY_KEYS[key]
            value = next(
                (entities[key] for key in entity_keys if entities.get(key) not in (None, "")),
                None,
            )
            value = None if value in (None, "") else str(value)
            included = getattr(self, key)
            excluded = self.exclude.get(key)
            if included is not None and not _selection_contains(included, value):
                return False
            if excluded is not None and _selection_contains(excluded, value):
                return False
        return True

    def find_matching_paths(self, root: str | Path, **kwargs):
        """Query positive values, then match missing entities and exclusions."""
        entity_filters = {}
        for key in _SELECTION_ENTITY_KEYS:
            values = self.mne_filter(key)
            if values is not None and key not in kwargs:
                entity_filters[key] = values
        matches = find_matching_paths(root, **kwargs, **entity_filters) or []
        return [path for path in matches if self.matches(path)]

    def mne_filter(self, key: str) -> tuple[str, ...] | None:
        """Return values MNE-BIDS can query, omitting missing-entity choices."""
        values = getattr(self, key)
        return None if values is None or None in values else values

    def filter_subjects(self, subjects):
        """Apply MEG subject inclusion and exclusion before a stage's loop."""
        return [
            subject for subject in subjects
            if self.matches({"subject": subject}, keys=("subjects",))
        ]


SCANS_MARKER_COLUMNS = ("marker_before", "marker_after")
_RECORDING_KEY_ENTITIES = (
    "subject", "session", "task", "acquisition", "run", "recording", "space", "split",
)


def _numeric_entity(value) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


def _recording_key(entities: Mapping) -> tuple:
    """The physical recording: every entity but ``proc`` (variants share the markers), as text."""
    return tuple(None if entities.get(name) is None else str(entities.get(name)) for name in _RECORDING_KEY_ENTITIES)


def _recording_key_from_name(path: str | Path) -> tuple:
    parsed = parse_bids_entities_from_name(path)
    entities = {
        "subject": parsed.get("subject"), "session": parsed.get("session"), "task": parsed.get("task"),
        "acquisition": parsed.get("acq"), "run": parsed.get("run"), "recording": parsed.get("rec"),
        "space": parsed.get("space"), "split": parsed.get("split"),
    }
    return _recording_key(entities)


def _con_order_key(key: tuple) -> tuple:
    """CON order inside a session: run, split, acq (numeric), then the entities as text."""
    return (
        _numeric_entity(key[4]), _numeric_entity(key[7]), _numeric_entity(key[3]),
        tuple(str(value) for value in key[2:]),
    )


def scans_tsv_path(bids_root: str | Path, subject: str, session: str | None) -> Path:
    """``sub-XX/[ses-YY/]sub-XX[_ses-YY]_scans.tsv`` (BIDS per-session acquisition table)."""
    root = Path(bids_root) / f"sub-{subject}"
    if session:
        return root / f"ses-{session}" / f"sub-{subject}_ses-{session}_scans.tsv"
    return root / f"sub-{subject}_scans.tsv"


def read_scans_marker_pairs(bids_root: str | Path, subject: str, session: str | None) -> dict | None:
    """
    Marker pairs declared per recording in the BIDS ``scans.tsv`` of a subject
    or session, through two additional columns, ``marker_before`` and
    ``marker_after`` (relative paths as in ``filename``, ``meg/...``, or bare
    file names; empty or ``n/a`` = no marker on that side).

    Returns ``None`` when there is no ``scans.tsv`` or it has no marker column
    (the chain rule then applies), else ``{"path": Path, "pairs": {recording
    key: [Path, ...]}, "errors": {recording key: str}}``. A listed marker file
    that does not exist is an error for that recording, never a silent fallback.
    """
    path = scans_tsv_path(bids_root, subject, session)
    if not path.is_file():
        return None
    import csv
    with open(path, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        columns = [c.strip() for c in (reader.fieldnames or [])]
        if not all(column in columns for column in SCANS_MARKER_COLUMNS):
            return None
        rows = list(reader)
    folder = path.parent
    pairs: dict[tuple, list] = {}
    errors: dict[tuple, str] = {}

    def resolve(cell: str) -> Path | None:
        cell = (cell or "").strip()
        if cell in ("", "n/a", "N/A", "nan"):
            return None
        candidate = folder / cell
        if candidate.is_file():
            return candidate
        by_name = folder / "meg" / Path(cell).name
        return by_name if by_name.is_file() else candidate  # a missing file is reported by the caller

    for row in rows:
        filename = (row.get("filename") or "").strip()
        if not filename or not filename.lower().endswith((".con", ".sqd")):
            continue
        key = _recording_key_from_name(filename)
        if key[0] is None:
            key = (subject,) + key[1:]
        if key[1] is None and session:
            key = (key[0], session) + key[2:]
        paired, missing = [], []
        for column in SCANS_MARKER_COLUMNS:
            marker = resolve(row.get(column, ""))
            if marker is None:
                continue
            if not marker.is_file():
                missing.append(str(row.get(column, "")).strip())
            elif marker not in paired:
                paired.append(marker)
        if missing:
            errors[key] = f"scans_tsv_marker_missing: {', '.join(missing)} (listed in {path.name})"
        elif not paired:
            errors[key] = f"scans_tsv_no_marker: both marker columns are empty for {filename} in {path.name}"
        elif key in pairs and [str(m) for m in pairs[key]] != [str(m) for m in paired]:
            errors[key] = (f"scans_tsv_conflict: {filename} and another row of the same recording "
                           f"(a proc variant) list different marker files in {path.name}")
            pairs.pop(key, None)
        else:
            pairs[key] = paired
    return {"path": path, "pairs": pairs, "errors": errors}


def _chain_pairs(n_con: int, marker_paths: list) -> list[tuple[list, str]]:
    """
    The before/after chain: with ``n_mrk == n_con + 1`` CON ``i`` gets
    ``[mrk[i], mrk[i + 1]]`` and no warning; otherwise best effort with a
    warning per CON.
    """
    n_mrk = len(marker_paths)
    ideal = n_mrk == n_con + 1
    pairs = []
    for index in range(n_con):
        if index < n_mrk - 1:
            paired = marker_paths[index:index + 2]
        elif n_mrk:
            paired = [marker_paths[-1]]
        else:
            paired = []
        if ideal:
            warning = ""
        elif n_mrk == 0:
            warning = "no_mrk: subject has zero marker files"
        elif n_mrk == 1 and n_con > 1:
            warning = (
                f"single_mrk_for_{n_con}_cons: only one MRK available; "
                "the same MRK is used for every CON file"
            )
        elif n_mrk < n_con + 1 and index >= n_mrk - 1:
            warning = (
                f"non_ideal_mrk_count_trailing_con: only mrk[{n_mrk - 1}] "
                f"used for this CON (no paired 'after' MRK available); "
                f"n_mrk={n_mrk}, n_con={n_con}"
            )
        elif n_mrk < n_con + 1:
            warning = (
                f"non_ideal_mrk_count: n_mrk={n_mrk}, n_con={n_con} "
                f"(ideal would be n_mrk={n_con + 1})"
            )
        else:
            warning = (
                f"non_ideal_mrk_count: n_mrk={n_mrk} > n_con+1={n_con + 1}; "
                f"only the first {n_con + 1} MRKs are used"
            )
        pairs.append((paired, warning))
    return pairs


def pair_mrks_per_con(con_matches, mrk_matches, selection: BidsSelection,
                      scans_pairs: Mapping[str | None, dict | None] | None = None) -> list[dict]:
    """
    Pair marker (``.mrk``) files with the physical CON recordings of a subject.

    One record per selected CON, in processing order: ``{"con", "mrks",
    "warning", "error", "pairing"}``. Processing variants (``proc-*``) of one
    recording share its markers. Each session is paired on its own, on every
    CON on disk (not only the selected ones), so excluding a recording cannot
    shift the pairs of the others.

    Two sources, the explicit one first:

    1. ``scans.tsv`` (``scans_pairs``: ``{session: read_scans_marker_pairs(...)}``).
       When the session's ``scans.tsv`` has the ``marker_before`` /
       ``marker_after`` columns, every CON of the session takes the markers
       it lists (one or two files). A CON absent from the table, or listing a
       file that does not exist, gets an ``error`` and no markers: the table
       is the declaration of record and is never completed by guessing.
    2. The chain (no table, or no marker columns): CONs ordered by run, split
       and acq, MRKs by their ``acq`` number, ``CON[i] <- [mrk[i], mrk[i + 1]]``
       (one marker measurement before each recording plus a final one after
       the last, ``n_mrk == n_con + 1``); any other count is best effort with
       a ``warning`` (``no_mrk``, ``single_mrk_for_N_cons``, ``non_ideal_mrk_count*``).

    ``pairing`` names the source and the counts, for the summary CSV.
    """
    groups: dict[tuple, list] = {}
    for con in con_matches:
        key = _recording_key(con.entities)
        groups.setdefault(key, []).append(con)

    selected_sessions = {
        key[1]
        for key, variants in groups.items()
        if any(selection.matches(con) for con in variants)
    }
    all_sessions = {key[1] for key in groups}
    records = []
    for session in sorted(selected_sessions, key=lambda value: (value is not None, str(value))):
        session_keys = sorted((key for key in groups if key[1] == session), key=_con_order_key)
        table = (scans_pairs or {}).get(session)
        if table is not None:
            # ---- explicit declaration
            info_by_key = {}
            for key in session_keys:
                if key in table["pairs"]:
                    paired = table["pairs"][key]
                    info_by_key[key] = {"mrks": list(paired), "warning": "", "error": "",
                                        "pairing": f"scans.tsv ({len(paired)} MRK)"}
                elif key in table["errors"]:
                    info_by_key[key] = {"mrks": [], "warning": "", "error": table["errors"][key],
                                        "pairing": "scans.tsv (error)"}
                else:
                    info_by_key[key] = {
                        "mrks": [], "warning": "", "pairing": "scans.tsv (not listed)",
                        "error": f"scans_tsv_missing_row: this recording is not listed in {table['path'].name}, "
                                 "which declares the marker pairs of the session",
                    }
        else:
            # ---- the chain
            markers = [marker for marker in mrk_matches if marker.entities.get("session") == session]
            if session is not None and not markers and len(all_sessions) == 1:
                # A single session may use subject-level marker files.
                markers = [marker for marker in mrk_matches if marker.entities.get("session") is None]
            markers = sorted(
                markers,
                key=lambda marker: (_numeric_entity(marker.entities.get("acquisition")), str(marker.fpath)),
            )
            marker_paths = [Path(marker.fpath) for marker in markers]
            label = f"chain ({len(session_keys)} CON, {len(marker_paths)} MRK)"
            info_by_key = {
                key: {"mrks": paired, "warning": warning, "error": "", "pairing": label}
                for key, (paired, warning) in zip(session_keys, _chain_pairs(len(session_keys), marker_paths))
            }

        for key in session_keys:
            info = info_by_key[key]
            for con in sorted(groups[key], key=lambda path: str(path.fpath)):
                if selection.matches(con):
                    records.append({"con": con, **info})
    return records


def pair_selected_mrks_per_con(con_matches, mrk_matches, selection: BidsSelection, scans_pairs=None):
    """``pair_mrks_per_con`` as the three parallel lists (cons, marker paths, warnings or errors)."""
    records = pair_mrks_per_con(con_matches, mrk_matches, selection, scans_pairs)
    return (
        [record["con"] for record in records],
        [record["mrks"] for record in records],
        [record["error"] or record["warning"] for record in records],
    )


def write_scans_draft(out_path: str | Path, rows: list[Mapping], *, subject_root: Path) -> Path:
    """
    A draft ``scans.tsv`` (``filename``, ``acq_time``, ``marker_before``,
    ``marker_after``) for one subject or session, from the chain pairing and
    the recordings' header times, written under the derivatives (never into
    the raw dataset); the user reviews it and copies it next to the data.
    ``rows``: ``{"con": Path, "acq_time": str, "mrks": [Path, ...]}``.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def rel(path: Path | None) -> str:
        if path is None:
            return "n/a"
        try:
            return Path(path).resolve().relative_to(Path(subject_root).resolve()).as_posix()
        except ValueError:
            return Path(path).name

    lines = ["filename\tacq_time\tmarker_before\tmarker_after"]
    for row in sorted(rows, key=lambda r: (str(r.get("acq_time") or ""), str(r["con"]))):
        mrks = list(row.get("mrks") or [])
        before = mrks[0] if mrks else None
        after = mrks[1] if len(mrks) > 1 else None
        lines.append(f"{rel(row['con'])}\t{row.get('acq_time') or 'n/a'}\t{rel(before)}\t{rel(after)}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sidecar = out_path.with_suffix(".json")
    sidecar.write_text(json.dumps({
        "acq_time": {"Description": "Start of the recording from the KIT file header, in UTC (ISO 8601 with a trailing Z, as mne-bids writes it); stages 6 and 12 read naive values as UTC too."},
        "marker_before": {"Description": "HPI marker coil measurement (.mrk) taken before this recording; path relative to the subject or session folder; n/a when none."},
        "marker_after": {"Description": "HPI marker coil measurement (.mrk) taken after this recording; the same file may serve as marker_after of one recording and marker_before of the next; n/a when none."},
    }, indent=2) + "\n", encoding="utf-8")
    return out_path


class _EveryRecording:
    """Selection that matches every recording (used for the scans.tsv drafts)."""

    def matches(self, candidate, **kwargs) -> bool:
        return True


def con_acquisition_time(con_path: str | Path) -> str:
    """Start of a KIT recording from its header, UTC with a trailing ``Z`` (ISO 8601), or ``n/a``.

    MNE reads the KIT header stamp as a UTC epoch (``info['meas_date']`` is
    timezone-aware UTC); the draft keeps that clock and says so, so stage 6
    (markers, header times) and stage 12 (session clock) read every time on UTC.
    """
    try:
        import warnings
        from datetime import timezone
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            raw = mne.io.read_raw_kit(str(con_path), preload=False, verbose=False)
        meas_date = raw.info.get("meas_date")
        if meas_date is None:
            return "n/a"
        return meas_date.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    except Exception:
        return "n/a"


def write_scans_drafts_for_subject(deriv_root: str | Path, subject: str, bids_root: str | Path,
                                   con_matches, mrk_matches, scans_pairs=None) -> list[Path]:
    """
    One draft ``scans.tsv`` (+ ``.json``) per session of the subject under
    ``derivatives/<stage>/sub-XX/[ses-YY/]``, listing every CON of the session
    with its header time and the marker pair the pairing in force assigns to
    it (the declared table where one exists, else the chain). Nothing is
    written into the raw dataset.
    """
    records = pair_mrks_per_con(con_matches, mrk_matches, _EveryRecording(), scans_pairs)
    by_session: dict = {}
    for record in records:
        by_session.setdefault(record["con"].entities.get("session"), []).append(record)
    written = []
    for session, session_records in by_session.items():
        subject_root = Path(bids_root) / f"sub-{subject}" / (f"ses-{session}" if session else "")
        out_dir = Path(deriv_root) / f"sub-{subject}" / (f"ses-{session}" if session else "")
        name = f"sub-{subject}" + (f"_ses-{session}" if session else "") + "_scans.tsv"
        rows = [{"con": Path(r["con"].fpath), "acq_time": con_acquisition_time(r["con"].fpath), "mrks": r["mrks"]}
                for r in session_records]
        written.append(write_scans_draft(out_dir / name, rows, subject_root=subject_root))
    return written


def get_kit2fiff_derivative_name(config: Mapping | None = None) -> str:
    """Return the stage-2 derivative directory name (the manual GUI conversion is the only stage 2)."""
    return KIT2FIFF_DERIVATIVE_NAME


def resolve_kit2fiff_derivative_root(
    bids_root: str | Path,
    config: Mapping | None = None,
) -> Path:
    """Resolve the stage-2 derivative root.

    ``derivatives/2-kit_con_to_fif`` when it exists; otherwise the folder of an
    earlier version of stage 2 (``2-kit_con_to_fif_manual`` before the 2026-10
    renumbering, ``kit2fiff`` before that) when one exists, else the current name.
    """
    root = Path(bids_root) / "derivatives"
    selected = root / KIT2FIFF_DERIVATIVE_NAME
    if selected.exists():
        return selected
    for legacy in KIT2FIFF_LEGACY_DERIVATIVE_NAMES:
        if (root / legacy).exists():
            return root / legacy
    return selected


def current_summary_output_paths(
    derivative_root: str | Path,
    summary_name: str,
    output_column: str,
    valid_statuses: tuple[str, ...] = ("success", "skipped"),
) -> set[Path] | None:
    """Return current audited outputs, or None for a legacy tree without a summary.

    A present but malformed/empty summary authorizes no files. This prevents
    older derivatives left on disk from being selected after a failed or empty
    rerun of the producing stage.
    """
    summary_path = Path(derivative_root) / summary_name
    if not summary_path.is_file():
        return None
    try:
        with summary_path.open("r", newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not {"status", output_column} <= set(reader.fieldnames):
                raise ValueError(f"Summary lacks status or {output_column} column")
            return {
                Path(row[output_column]).resolve()
                for row in reader
                if row.get("status") in valid_statuses
                and (row.get(output_column) or "").strip()
            }
    except (OSError, csv.Error, ValueError) as exc:
        print(f"WARNING: Cannot trust current derivative summary {summary_path}: {exc}")
        return set()


def build_fif_output_name_from_entities(entities: dict, desc: str) -> str:
    """
    Serialize ALL present BIDS entities in a stable order to a filename stem,
    then append desc-<desc> and the '_meg_raw.fif' suffix.
    Example result:
      sub-01_ses-1_task-rest_run-02_split-01_proc-CALM_desc-rawkit_meg_raw.fif
    """
    parts = []
    for key in _BIDS_ENTITY_ORDER:
        val = entities.get(key)
        if val in (None, ""):
            # BIDSPath uses long keys; filename parsers use their BIDS tags.
            val = entities.get(_ENTITY_ALIASES.get(key, ""))
        if val is None or val == "":
            continue
        tag = _ENTITY_TAG[key]
        parts.append(f"{tag}-{val}")
    # Always add desc last
    parts.append(f"desc-{desc}")
    return "_".join(parts) + "_raw.fif"


# Ordered, canonical-ish BIDS entity keys we want to preserve in the filename stem
# (Includes split, processing, recording, space, etc.)
_BIDS_ENTITY_ORDER = [
    "subject",       # sub
    "session",       # ses
    "task",          # task
    "acquisition",   # acq
    "ceagent",       # ce (contrast agent) – harmless to include if ever present
    "tracer",        # trc – harmless
    "run",           # run
    "split",         # split  ← IMPORTANT
    "recording",     # rec
    "space",         # space
    "processing",    # proc
]

# Map entity key -> tag used in the filename
_ENTITY_TAG = {
    "subject": "sub",
    "session": "ses",
    "task": "task",
    "acquisition": "acq",
    "ceagent": "ce",
    "tracer": "trc",
    "run": "run",
    "split": "split",
    "recording": "rec",
    "space": "space",
    "processing": "proc",
}

_ENTITY_ALIASES = {
    "acquisition": "acq",
    "recording": "rec",
    "processing": "proc",
}



def bids_name_from_entities(entities: dict, suffix: str, ext: str = "") -> str:
    parts = []
    for key in _BIDS_ENTITY_ORDER:
        value = entities.get(key)
        if value in (None, ""):
            value = entities.get(_ENTITY_ALIASES.get(key, ""))
        if value not in (None, ""):
            parts.append(f"{_ENTITY_TAG[key]}-{value}")
    description = entities.get("description") or entities.get("desc")
    if description not in (None, ""):
        parts.append(f"desc-{description}")
    if suffix:
        parts.append(suffix)
    name = "_".join(parts)
    return name + ext

def write_run_log(log_path: Path, text: str):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(text, encoding="utf-8")

def _glyph(ok: bool) -> str:
    """Windows-safe status glyph."""
    enc = (sys.stdout.encoding or "").lower()
    if "utf" in enc:
        return "✅" if ok else "❌"
    return "OK" if ok else "FAIL"

# -------------------------------
# Pairing helpers
# -------------------------------

def _entities_exact_match(candidate, scope):
    """
    Return True iff the candidate's entities match the scope *exactly*:
      - If scope[k] is None -> candidate must NOT have that entity.
      - If scope[k] has a value -> candidate must have the same value.
    """
    ents = (getattr(candidate, "entities", None) or {})
    for k in ("subject", "session", "task", "acquisition", "run"):
        want = scope.get(k)
        have = ents.get(k)
        if want is None:
            if have is not None:
                return False
        else:
            if have != want:
                return False
    return True


def _first_matching_path_exact(
    *, bids_root, subjects, sessions, tasks, acquisitions, runs, extensions, datatypes
):
    """
    Find the first file whose entities match the query *exactly*.
    If a scope key is None, the candidate must *not* have that entity.
    """
    cands = find_matching_paths(
        bids_root,
        datatypes=datatypes,
        subjects=subjects,
        sessions=sessions,
        tasks=tasks,
        acquisitions=acquisitions,
        runs=runs,
        extensions=extensions,
        suffixes="events",
    )
    if not cands:
        return None

    scope = dict(subject=subjects, session=sessions, task=tasks,
                 acquisition=acquisitions, run=runs)

    for cand in cands:
        if _entities_exact_match(cand, scope):
            return cand.fpath
    return None

def _root_events_name(task, ext: str) -> str:
    """Name of a dataset-level events file: task-<label>_events<ext>, or events<ext> without a task."""
    return (f"task-{task}_" if task else "") + f"events{ext}"


def resolve_events_pair_with_joint_fallback(raw_match, bids_root):
    """
    Return (events_table_path, events_json_path, scope_dict) for a recording.

    Levels, from the most specific to the least, always keeping subject/session fixed until dataset root:
      1) exact: subject[/session][task][run][acq]
      2) subject[/session][task]         (drop run,acq)
      3) subject[/session]               (drop task,run,acq)
      4) dataset root, one task          (<root>/task-<label>_events.*)
      5) dataset root                    (no subject/session/task/run/acq)

    Rules:
      - Never borrow files from another subject/session/task/run.
      - First choice: the most specific level that holds BOTH the table (.tsv/.csv)
        and the JSON sidecar. ``scope_dict`` is that level.
      - Otherwise (BIDS inheritance): the most specific table, with the JSON of the
        closest less specific level, so one dataset-level events.json can serve the
        tables written for every run. ``scope_dict`` is the level of the table.
      - Dataset-root files must have NO entities (apply to all data).
    """
    e = raw_match.entities or {}
    subj = e.get("subject")
    sess = e.get("session")
    task = e.get("task")
    run  = e.get("run")
    acq  = e.get("acquisition")

    # Build candidate scopes (most specific → least)
    scopes = [
        dict(subject=subj, session=sess, task=task, run=run, acquisition=acq),
        dict(subject=subj, session=sess, task=task, run=None, acquisition=None),
        dict(subject=subj, session=sess, task=None, run=None, acquisition=None),
        dict(subject=None, session=None, task=task, run=None, acquisition=None),  # <root>/task-<label>_events.*
        dict(subject=None, session=None, task=None, run=None, acquisition=None),  # dataset root
    ]

    def _root_file(scope, ext):
        # Dataset-level files carry no subject, and MNE-BIDS does not list them: look
        # for <root>/task-<label>_events.<ext> and <root>/events.<ext> by name.
        if scope["subject"] is not None:
            return None
        cand = Path(bids_root) / _root_events_name(scope["task"], ext)
        return str(cand) if cand.exists() else None

    def _datatype(scope):
        # root-level sidecars (with or without a task label) sit outside the meg/ folders
        return None if scope["subject"] is None else NYUAD_KIT_CONSTANTS.DATATYPE

    def _table_at(scope):
        # Query one extension at a time because MNE-BIDS sorts a
        # multi-extension result lexically; that would otherwise make legacy
        # CSV win over the standard BIDS TSV whenever both are present.
        for ext in NYUAD_KIT_CONSTANTS.EVENTS_EXTENSIONS:
            tbl = _first_matching_path_exact(
                bids_root=bids_root,
                subjects=scope["subject"],
                sessions=scope["session"],
                tasks=scope["task"],
                acquisitions=scope["acquisition"],
                runs=scope["run"],
                extensions=(ext,),
                datatypes=_datatype(scope),
            )
            if tbl:
                return tbl
        for ext in NYUAD_KIT_CONSTANTS.EVENTS_EXTENSIONS:
            tbl = _root_file(scope, ext)
            if tbl:
                return tbl
        return None

    def _json_at(scope):
        js = _first_matching_path_exact(
            bids_root=bids_root,
            subjects=scope["subject"],
            sessions=scope["session"],
            tasks=scope["task"],
            acquisitions=scope["acquisition"],
            runs=scope["run"],
            extensions=tuple(NYUAD_KIT_CONSTANTS.METADATA_EXTENSIONS),
            datatypes=_datatype(scope),
        )
        return js or _root_file(scope, ".json")

    # 1) table and JSON at the same level
    tables = []
    for scope in scopes:
        tbl = _table_at(scope)
        tables.append(tbl)
        if not tbl:
            continue
        js = _json_at(scope)
        if js:
            return tbl, js, scope

    # 2) the most specific table, with the JSON inherited from a less specific level
    for index, (scope, tbl) in enumerate(zip(scopes, tables)):
        if not tbl:
            continue
        for wider in scopes[index + 1:]:
            js = _json_at(wider)
            if js:
                return tbl, js, scope
        break

    # No table with a JSON that applies to it
    return None, None, None

def resolve_events_json_with_fallback(raw_match, bids_root):
    """
    Return (events_json_path, scope_dict) where a JSON sidecar exists and its
    entity scope matches the fallback order below.

    Fallback order (most specific → least), always keeping subject/session fixed until dataset root:
      1) exact: subject[/session][task][run][acq]
      2) subject[/session][task]         (drop run,acq)
      3) subject[/session]               (drop task,run,acq)
      4) dataset root, one task          (<root>/task-<label>_events.json)
      5) dataset root                    (no subject/session/task/run/acq)

    Rules:
      - Never borrow files from another subject/session/task/run.
      - Accept a level only if the JSON exists at that same level.
      - Dataset-root files must have NO entities (apply to all data).
    """
    e = getattr(raw_match, "entities", None) or {}
    subj = e.get("subject")
    sess = e.get("session")
    task = e.get("task")
    run  = e.get("run")
    acq  = e.get("acquisition")

    # Build candidate scopes (most specific → least)
    scopes = [
        dict(subject=subj, session=sess, task=task, run=run, acquisition=acq),
        dict(subject=subj, session=sess, task=task, run=None, acquisition=None),
        dict(subject=subj, session=sess, task=None, run=None, acquisition=None),
        dict(subject=None, session=None, task=task, run=None, acquisition=None),  # <root>/task-<label>_events.json
        dict(subject=None, session=None, task=None, run=None, acquisition=None),  # dataset root
    ]

    for scope in scopes:
        # root-level sidecars (with or without a task label) sit outside the meg/ folders
        dtype = None if scope["subject"] is None else NYUAD_KIT_CONSTANTS.DATATYPE

        # Look for JSON at this exact scope
        js = _first_matching_path_exact(
            bids_root=bids_root,
            subjects=scope["subject"],
            sessions=scope["session"],
            tasks=scope["task"],
            acquisitions=scope["acquisition"],
            runs=scope["run"],
            extensions=tuple(NYUAD_KIT_CONSTANTS.METADATA_EXTENSIONS),
            datatypes=dtype,
        )

        # Dataset-level files carry no subject, and MNE-BIDS does not list them:
        # "<bids_root>/task-<label>_events.json", then "<bids_root>/events.json"
        if not js and scope["subject"] is None:
            cand = Path(bids_root) / _root_events_name(scope["task"], ".json")
            if cand.exists():
                js = str(cand)

        if js:
            return js, scope

    # No JSON found at any scope
    return None, None


# -------------------------------
# Pulse detector (robust thresholds + metrics)
# -------------------------------
def detect_pulses_on_channel(
    raw, ch_name,
    absolute_floor=0.3,
    mad_mult=12.0,
    hysteresis_frac=0.8,
    min_width_ms=3.0,
    min_distance_ms=6.0,
    baseline_s=None,
    baseline_q=0.7,      # use only lower tail (<= quantile) for baseline
    min_baseline_n=256,  # minimum samples required in baseline pool
    return_rejected=False,
):
    """
    Detect positive peaks or negative troughs on a single MNE Raw channel
    using baseline-centered robust thresholding, hysteresis, and debouncing.

    Returns:
      pulses_idx (np.ndarray): accepted indices relative to raw's first sample.
        Add raw.first_samp when writing an MNE events array.
      thr_hi (float): high threshold.
      thr_lo (float): low threshold (hysteresis).
      pulse_metrics (list[dict]): one dict per pulse with:
         - start (int): start sample
         - end (int): end sample (first sample below thr_lo)
         - width_samp (int)
         - width_ms (float)
         - amp_max (float): max absolute deviation from baseline
         - amp_mean (float): mean absolute deviation from baseline
      rejected (list[dict], only with ``return_rejected=True``): threshold
        crossings shorter than ``min_width_ms`` (start, width_samp, width_ms,
        amp_max), so a caller can report a pulse that was recorded but cut
        short instead of only counting it as missing.
    """
    sfreq = raw.info['sfreq']
    min_width_samp = max(1, int(round((min_width_ms / 1000.0) * sfreq)))
    min_distance_samp = max(1, int(round((min_distance_ms / 1000.0) * sfreq)))

    pick = mne.pick_channels(raw.ch_names, [ch_name])
    if len(pick) == 0:
        raise ValueError(f"Channel '{ch_name}' not found in raw.")
    # Omitting annotated spans compresses the array and shifts every later
    # event sample. NaN keeps the original sample positions while excluding
    # bad spans from detection and threshold estimation.
    x = raw.get_data(picks=pick, reject_by_annotation='NaN')[0]

    # Threshold estimation segment
    if baseline_s is not None:
        start_s, stop_s = baseline_s
        start = max(0, int(round(start_s * sfreq)))
        stop  = min(len(x), int(round(stop_s * sfreq)))
        xb = x[start:stop] if stop > start else x
    else:
        xb = x

    # Lower-tail robust baseline
    finite_baseline = xb[np.isfinite(xb)]
    if finite_baseline.size == 0:
        finite_baseline = x[np.isfinite(x)]
    if finite_baseline.size == 0:
        raise RuntimeError("No unannotated data for trigger threshold estimation.")
    baseline_level = float(np.median(finite_baseline))
    # KIT trigger pulses may rise from zero or dip from a high idle voltage.
    # Thresholding the deviation detects either polarity without counting
    # the return to the idle level as another onset.
    signal = np.abs(x - baseline_level)
    ax = np.abs(finite_baseline - baseline_level)
    baseline_q = float(baseline_q)
    baseline_q = 0.99 if baseline_q > 0.99 else (0.01 if baseline_q < 0.01 else baseline_q)
    qv = np.quantile(ax, baseline_q)
    pool = ax[ax <= qv]
    if pool.size < min_baseline_n:
        qv2 = np.quantile(ax, 0.9)
        pool = ax[ax <= qv2]
        if pool.size < min_baseline_n:
            pool = ax  # last resort

    med = np.median(pool)
    mad = np.median(np.abs(pool - med)) + 1e-12

    thr_hi = max(absolute_floor, med + mad_mult * mad)
    thr_lo = hysteresis_frac * thr_hi

    # Hysteretic detection + per-pulse metrics
    pulses = []
    metrics = []
    rejected = []
    i = 0
    n = x.size
    last_accept = -10**9

    while i < n:
        # a NaN (annotated) sample before the crossing counts as "below": a pulse that
        # starts right after an annotated segment is still a rising edge
        if (i == 0 or not (signal[i - 1] >= thr_hi)) and signal[i] >= thr_hi:
            start_i = i
            while i < n and signal[i] >= thr_lo:
                i += 1
            end_i = i  # first sample below thr_lo
            width = end_i - start_i
            if width >= min_width_samp and (start_i - last_accept) >= min_distance_samp:
                pulses.append(start_i)
                last_accept = start_i

                seg = signal[start_i:end_i] if end_i > start_i else np.empty(0, dtype=float)
                amp_max = float(np.max(seg)) if seg.size else 0.0
                amp_mean = float(np.mean(seg)) if seg.size else 0.0
                width_ms = (width / sfreq) * 1000.0

                metrics.append({
                    "start": int(start_i),
                    "end": int(end_i),
                    "width_samp": int(width),
                    "width_ms": float(width_ms),
                    "amp_max": amp_max,
                    "amp_mean": amp_mean,
                })
            elif width < min_width_samp:
                seg = signal[start_i:end_i] if end_i > start_i else signal[start_i:start_i + 1]
                rejected.append({
                    "start": int(start_i),
                    "width_samp": int(width),
                    "width_ms": float(width / sfreq * 1000.0),
                    "amp_max": float(np.max(seg)) if seg.size else 0.0,
                })
        else:
            i += 1

    if return_rejected:
        return np.asarray(pulses, dtype=int), float(thr_hi), float(thr_lo), metrics, rejected
    return np.asarray(pulses, dtype=int), float(thr_hi), float(thr_lo), metrics


# -------------------------------
# Bad-channel records (stage 7) shared by later stages
# -------------------------------
BAD_CHANNELS_STAGE = "7-kit_detect_bad_channels"
BAD_CHANNELS_DESC = "badchannels"  # BIDS desc label of the per-recording record


def file_identity(path: str | Path, *, digest: bool = True) -> dict:
    """Path, size, mtime and content digest used by the stages to verify a file (raises when it is missing).

    Compare with ``same_identity`` / ``identities_match`` rather than ``==``: the
    modification time is only a fast path (sync clients rewrite it), the digest
    decides. See ``freesurfer_common.file_identity``.
    """
    path = Path(path)
    identity = _fs_file_identity(path, digest=digest)
    if identity is None:
        raise OSError(f"not a file: {path}")
    return identity


def bad_channel_record_path(bids_root: str | Path, entities: Mapping) -> Path:
    """Where stage 7 stores the bad-channel decision for one recording."""
    stage_root = Path(bids_root) / "derivatives" / BAD_CHANNELS_STAGE
    subject = entities.get("subject") or entities.get("sub")
    out_dir = stage_root / f"sub-{subject}"
    session = entities.get("session") or entities.get("ses")
    if session:
        out_dir = out_dir / f"ses-{session}"
    name = build_fif_output_name_from_entities(dict(entities), BAD_CHANNELS_DESC)
    return out_dir / (name[: -len("_raw.fif")] + ".json")


def read_bad_channel_record(record_path: str | Path) -> dict | None:
    """Load a stage 7 record, or None when it is absent or unreadable."""
    try:
        with open(record_path, "r", encoding="utf-8") as handle:
            record = json.load(handle)
        if not isinstance(record, dict) or "final_bads" not in record:
            return None
        return record
    except (OSError, ValueError):
        return None


def final_bad_channels_for_recording(
    bids_root: str | Path, entities: Mapping, source_fif: str | Path | None = None,
) -> tuple[list[str], str, Path]:
    """
    Bad channels decided by stage 7 for one recording.

    Returns ``(bad_channels, status, record_path)`` where status is one of
    ``"ok"`` (reviewed record found and, when ``source_fif`` is given, written
    from the same file), ``"pending_review"`` (stage 7 computed candidates
    but no human has confirmed them yet; the list holds only human-provided
    channels), ``"stale_input"`` (record exists but was computed from a
    different version of the source FIF; the list is still returned so the
    caller can decide), or ``"no_record"`` (stage 7 has not run for this
    recording; an empty list is returned).
    """
    record_path = bad_channel_record_path(bids_root, entities)
    record = read_bad_channel_record(record_path)
    if record is None:
        return [], "no_record", record_path
    bads = sorted({str(name) for name in record.get("final_bads", [])})
    status = "ok"
    if record.get("review_status", "reviewed") != "reviewed":
        status = "pending_review"
    if source_fif is not None:
        try:
            current = file_identity(source_fif, digest=False)
            if not same_identity(record.get("input") or {}, current):
                status = "stale_input"
        except OSError:
            status = "stale_input"
    return bads, status, record_path


# ---------------------------------------------------------------------------
# Stage 8 (ICA) record, read by stage 9
# ---------------------------------------------------------------------------
ICA_STAGE = "8-kit_ica"
ICA_DESC = "ica"  # BIDS desc label of the per-recording record and solution


def ica_record_path(bids_root: str | Path, entities: Mapping) -> Path:
    """Where stage 8 stores the ICA decision for one recording."""
    stage_root = Path(bids_root) / "derivatives" / ICA_STAGE
    subject = entities.get("subject") or entities.get("sub")
    out_dir = stage_root / f"sub-{subject}"
    session = entities.get("session") or entities.get("ses")
    if session:
        out_dir = out_dir / f"ses-{session}"
    name = build_fif_output_name_from_entities(dict(entities), ICA_DESC)
    return out_dir / (name[: -len("_raw.fif")] + ".json")


def read_ica_record(record_path: str | Path) -> dict | None:
    """Load a stage 8 record, or None when it is absent or unreadable."""
    try:
        with open(record_path, "r", encoding="utf-8") as handle:
            record = json.load(handle)
        if not isinstance(record, dict) or "exclude" not in record or "ica_fif" not in record:
            return None
        return record
    except (OSError, ValueError):
        return None


def final_ica_for_recording(
    bids_root: str | Path, entities: Mapping, source_fif: str | Path | None = None,
) -> tuple[Path | None, list[int], str, Path]:
    """
    ICA decision of stage 8 for one recording.

    Returns ``(ica_fif, exclude, status, record_path)`` where ``ica_fif`` is
    the saved solution (``mne.preprocessing.read_ica``), ``exclude`` the
    component indices to remove and ``status`` one of ``"ok"`` (reviewed
    record, computed from the same FIF), ``"pending_review"`` (fitted and
    proposed, but no human confirmed the proposals; ``exclude`` then holds
    only the YAML ``manual_exclude`` components), ``"stale_input"`` (record
    made from a different version of the source FIF; returned anyway so the
    caller can decide), ``"missing_solution"`` (record without its
    ``_ica.fif``) or ``"no_record"``.
    """
    record_path = ica_record_path(bids_root, entities)
    record = read_ica_record(record_path)
    if record is None:
        return None, [], "no_record", record_path
    ica_fif = Path(str(record.get("ica_fif", "")))
    if not ica_fif.is_absolute():
        ica_fif = record_path.parent / ica_fif
    exclude = sorted({int(index) for index in record.get("exclude", [])})
    if not ica_fif.is_file():
        return None, exclude, "missing_solution", record_path
    status = "ok"
    if record.get("review_status", "reviewed") != "reviewed":
        status = "pending_review"
    if source_fif is not None:
        try:
            current = file_identity(source_fif, digest=False)
            if not same_identity(record.get("input") or {}, current):
                status = "stale_input"
        except OSError:
            status = "stale_input"
    return ica_fif, exclude, status, record_path


# ---------------------------------------------------------------------------
# Per-run copies of the YAML configuration (every stage)
# ---------------------------------------------------------------------------
CONFIG_COPY_DIR = "configs"  # <stage derivatives root>/configs/config_<timestamp>.yml


def config_copy_dir(stage_root: str | Path) -> Path:
    """
    The folder that holds a stage's timestamped config copies (created).
    Copies that runs before 2026-10-07 left in the stage root are moved in.
    """
    root = Path(stage_root)
    path = root / CONFIG_COPY_DIR
    path.mkdir(parents=True, exist_ok=True)
    try:
        for legacy in root.glob("config_*.yml"):
            if legacy.is_file() and not (path / legacy.name).exists():
                legacy.replace(path / legacy.name)
    except OSError:
        pass
    return path


def save_config_copy(cfg, stage_root: str | Path, *, source_path: str | Path | None = None,
                     timestamp: str | None = None) -> Path:
    """
    Record the configuration a run used as ``<stage_root>/configs/config_<timestamp>.yml``.
    ``cfg`` is dumped as YAML; with ``source_path`` the file is copied verbatim instead.
    """
    stamp = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    target = config_copy_dir(stage_root) / f"config_{stamp}.yml"
    if source_path is not None:
        shutil.copy2(source_path, target)
    else:
        with open(target, "w", encoding="utf-8") as handle:
            yaml.dump(cfg, handle, default_flow_style=False)
    return target


def latest_config_copy(stage_root: str | Path) -> Path | None:
    """Newest config copy of a stage: ``configs/`` first, then the stage root (runs before 2026-10-07)."""
    root = Path(stage_root)
    for folder in (root / CONFIG_COPY_DIR, root):
        if folder.is_dir():
            copies = sorted(folder.glob("config_*.yml"))
            if copies:
                return copies[-1]
    return None


# ---------------------------------------------------------------------------
# Summary tables kept per recording (every stage)
# ---------------------------------------------------------------------------
# Later stages and the report only trust what a stage's summary CSV lists, so a
# stage run on one subject (subjects.include, bids_selection) must not forget
# the recordings it processed earlier. Stages 7 and 8 always worked this
# way; since 2026-10-11 the other stages merge their rows the same way.
PLACEHOLDER_STATUSES = ("skipped", "skipped_existing_output")
# Statuses that describe a usable output. A placeholder row ("an existing output
# was reused") replaces an existing row with any other status: the output is
# there and current, so a failure, a block or a "missing input" recorded by an
# earlier run (a transient Box lock, an input that has since appeared) no longer
# describes it. The success statuses of every stage are listed here.
SUCCESS_STATUSES = frozenset({
    "success", "created", "complete", "completed", "ok", "pass", "reviewed", "computed", "up_to_date",
    "created_review_required", "pending_review", "single_marker", "no_events", "not_required",
})


def load_summary_rows(summary_csv: str | Path, *, strict: bool = False) -> list[dict]:
    """Rows of an existing summary CSV as strings (empty cells as ``""``), or ``[]``.

    ``strict`` (used before rewriting a summary): a file that exists but
    cannot be read (locked by a sync client, half written) is retried and
    then raises, instead of being treated as empty, which would make the
    rewrite drop every earlier row."""
    import time
    summary_csv = Path(summary_csv)
    if not summary_csv.is_file():
        return []
    import pandas as pd
    attempts = 6 if strict else 1
    last = None
    for attempt in range(attempts):
        try:
            frame = pd.read_csv(summary_csv, dtype=str, keep_default_na=False)
            return frame.to_dict("records")
        except pd.errors.EmptyDataError:
            return []
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt + 1 < attempts:
                time.sleep(0.5 * (attempt + 1))
    if strict:
        raise RuntimeError(f"existing summary {summary_csv} cannot be read ({last}); it is left untouched "
                           "so its earlier rows are not lost. Close the program holding it and rerun.") from last
    print(f"Existing summary {summary_csv} unreadable ({last}); ignored.")
    return []


def _summary_sort_key(row: Mapping, key_columns) -> tuple:
    out = []
    for column in key_columns:
        value = str(row.get(column, "") or "")
        out.append((0, int(value)) if value.isdigit() else (1, value))
    return tuple(out)


def merge_summary_rows(
    summary_csv: str | Path,
    rows: list[dict],
    key_columns,
    columns=None,
    *,
    placeholder_statuses=PLACEHOLDER_STATUSES,
) -> list[dict]:
    """
    Write ``summary_csv`` with the rows of the recordings processed now replacing
    the existing rows of the same recordings, and every other row kept.

    ``key_columns`` identify a recording (for example subject, session, task,
    run, split, proc). All existing rows sharing a key with a new row are
    replaced, so a stage that writes several rows per recording (stage 10: one
    per event code) replaces them as a group. A new row whose ``status`` is a
    placeholder (``skipped``: an existing output was left alone) only fills in
    when the summary has nothing for that recording yet, so the row that
    describes how the output was actually made survives reruns. Returns the
    merged rows; the file is written atomically.
    """
    import pandas as pd
    summary_csv = Path(summary_csv)
    key_columns = list(key_columns)
    existing = load_summary_rows(summary_csv, strict=True)

    def key(row):
        return tuple(str(row.get(column, "") or "") for column in key_columns)

    # A placeholder (an existing output reused) fills in where the summary has
    # nothing for the recording, or only rows that do not describe a usable
    # output (failed, blocked, missing input, ...): the output is there and
    # current, so what an earlier run recorded no longer describes it. A row
    # with a success status (or a placeholder: it says how the output was made)
    # survives.
    good_keys = {key(row) for row in existing
                 if str(row.get("status", "")).strip().lower() in SUCCESS_STATUSES
                 or str(row.get("status", "")) in placeholder_statuses}
    real_rows = [row for row in rows if str(row.get("status", "")) not in placeholder_statuses]
    placeholders = [
        row for row in rows
        if str(row.get("status", "")) in placeholder_statuses and key(row) not in good_keys
    ]
    existing = [row for row in existing if key(row) not in {key(r) for r in placeholders}]
    replaced = {key(row) for row in real_rows}
    merged = [row for row in existing if key(row) not in replaced] + [dict(row) for row in real_rows]
    placeholder_keys = {key(row) for row in merged}
    merged += [dict(row) for row in placeholders if key(row) not in placeholder_keys]
    merged.sort(key=lambda row: _summary_sort_key(row, key_columns))

    if columns is None:
        columns = []
        for row in existing + rows:
            for column in row:
                if column not in columns:
                    columns.append(column)
    # Every cell is written as text: integers stay integers (pandas would turn a
    # column with a missing value into floats, "2" -> "2.0") and floats are
    # printed with 10 significant digits (-0.19999999999999996 -> -0.2).
    merged = [{column: summary_cell_text(row.get(column, "")) for column in columns} for row in merged]
    frame = pd.DataFrame(merged, columns=list(columns), dtype=str).fillna("")
    summary_csv.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = summary_csv.with_name(summary_csv.name + ".tmp")
    frame.to_csv(tmp_path, index=False)
    replace_file(tmp_path, summary_csv)
    return merged


def replace_file(source, destination, attempts: int = 6, delay: float = 0.5):
    """``os.replace`` with retries: Box Drive, OneDrive and antivirus scanners
    hold a just-written file or its destination open for a moment, and the
    atomic rename then raises PermissionError on Windows. Retry with a short
    back-off, then fall back to copying over the destination and removing the
    temporary file (no longer atomic, but the result is complete). Returns the
    destination path."""
    import os, shutil, time
    source, destination = Path(source), Path(destination)
    last = None
    for attempt in range(attempts):
        try:
            os.replace(source, destination)
            return destination
        except PermissionError as exc:
            last = exc
            time.sleep(delay * (attempt + 1))
    try:
        shutil.copyfile(source, destination)
    except OSError as exc:
        raise PermissionError(
            f"could not replace {destination} (locked by another program, e.g. Box Drive or "
            f"antivirus); close it and rerun. First error: {last}; copy error: {exc}"
        ) from exc
    try:
        source.unlink(missing_ok=True)
    except OSError as exc:  # the content is in place; only the temporary file is left behind
        print(f"warning: {destination} written, but its temporary copy {source} could not be removed ({exc})")
    return destination


def summary_cell_text(value) -> str:
    """One summary-CSV cell as text (see ``merge_summary_rows``)."""
    import math
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        digits = 7 if isinstance(value, np.float32) else 10  # a float32 carries 7 significant digits
        value = float(value)
        if math.isnan(value):
            return ""
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.{digits}g}"
    if isinstance(value, (list, tuple, set)):
        return ";".join(summary_cell_text(v) for v in value)
    text = str(value)
    return "" if text.lower() == "nan" else text


RECORDING_KEY_COLUMNS = ("subject", "session", "task", "run", "split", "proc")
KIT2FIFF_SUMMARY_KEY = ("subject", "session", "run", "split", "con_path")  # stage-2 rows have no task/proc


# ---------------------------------------------------------------------------
# What stage 9 did to a filtered FIF (read by stage 10 and the report)
# ---------------------------------------------------------------------------
def filter_provenance_for_output(filtered_fif: str | Path) -> dict | None:
    """
    The provenance sidecar stage 9 writes next to each filtered FIF
    (``<fif>.json``): input identity, filter settings, the bad channels and
    the ICA components it applied. ``None`` when there is no readable sidecar
    (filtered files made before 2026-10-06).
    """
    sidecar = Path(str(filtered_fif) + ".json")
    if not sidecar.is_file():
        return None
    try:
        record = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None
