"""Convert KIT recordings to FIF with manual sensor/head coregistration.

The script mirrors the BIDS discovery and CON/MRK pairing policy used by
``2-kit_con_to_fif.py``. For each recording it opens the unmodified MNE
KIT-to-FIFF GUI with the CON, marker, edited ELP, and HSP files already loaded.
The GUI's existing ``Save FIFF...`` dialog starts at the pipeline's intended
output path. The user performs the save in the GUI; this script never creates
the FIF automatically.

Manual processing is deliberately serial: one GUI is completed and saved
before the next recording is opened.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
from inspect import signature
import os
from pathlib import Path
from typing import Mapping, Sequence

import matplotlib

# The KIT GUI uses Traits/Mayavi with Qt, not Matplotlib's Qt event loop.
# Keeping Matplotlib non-interactive prevents IDE debuggers from installing an
# incompatible Qt input hook (notably debugpy with PySide6).
matplotlib.use("Agg")

from mne.transforms import apply_trans
from mne_bids import find_matching_paths, get_entity_vals
import numpy as np
import pandas as pd
import yaml

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (
    render_pipeline_report,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    get_kit2fiff_coreg_mode,
)


DESC_TAG = "rawkit"


def _safe_int(value, default=0):
    try:
        return default if value is None else int(str(value))
    except Exception:
        return default


def _none_if_empty(value):
    return None if value in (None, "", [], {}) else value


def _sort_by_entity(matches, entity_key):
    return sorted(
        matches,
        key=lambda match: _safe_int(match.entities.get(entity_key), 0),
    )


def _sort_cons_by_run_split(con_matches):
    return sorted(
        con_matches,
        key=lambda match: (
            _safe_int(match.entities.get("run"), 0),
            _safe_int(match.entities.get("split"), 0),
        ),
    )


def _pair_mrks_per_con(con_matches, mrk_matches):
    """Apply the same before/after MRK pairing policy as the automatic step."""
    cons_sorted = _sort_cons_by_run_split(con_matches)
    mrks_sorted = _sort_by_entity(mrk_matches, "acquisition")
    mrk_paths = [Path(match.fpath) for match in mrks_sorted]
    n_con = len(cons_sorted)
    n_mrk = len(mrk_paths)
    ideal = n_mrk == n_con + 1

    per_con_mrks = []
    per_con_warnings = []
    for index in range(n_con):
        if index < n_mrk - 1:
            per_con_mrks.append([mrk_paths[index], mrk_paths[index + 1]])
        elif n_mrk:
            per_con_mrks.append([mrk_paths[-1]])
        else:
            per_con_mrks.append([])

        if ideal:
            warning = ""
        elif n_mrk == 0:
            warning = "no_mrk: subject has zero marker files"
        elif n_mrk == 1 and n_con > 1:
            warning = (
                f"single_mrk_for_{n_con}_cons: only one MRK available; "
                "the same MRK is used for every CON file"
            )
        elif n_mrk < n_con + 1:
            if index < n_mrk - 1:
                warning = (
                    f"non_ideal_mrk_count: n_mrk={n_mrk}, n_con={n_con} "
                    f"(ideal would be n_mrk={n_con + 1})"
                )
            else:
                warning = (
                    "non_ideal_mrk_count_trailing_con: only "
                    f"mrk[{n_mrk - 1}] used for this CON (no paired 'after' "
                    f"MRK available); n_mrk={n_mrk}, n_con={n_con}"
                )
        else:
            warning = (
                f"non_ideal_mrk_count: n_mrk={n_mrk} > n_con+1={n_con + 1}; "
                f"only the first {n_con + 1} MRKs are used"
            )
        per_con_warnings.append(warning)

    return cons_sorted, per_con_mrks, per_con_warnings


def _write_edited_points(points_path: Path, out_dir: Path) -> Path:
    """Remove the three extra KIT columns that the GUI cannot read."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{points_path.stem}_edited.txt"
    points = pd.read_csv(
        points_path,
        sep=r"\s+",
        skiprows=3,
        header=None,
        engine="python",
    )
    if points.shape[1] >= 6:
        points = points.drop(points.columns[[3, 4, 5]], axis=1)
    points.to_csv(out_path, sep=" ", index=False, header=False)
    return out_path


def _resolve_hsp_elp_for_scope(bids_root: str, subject: str, session):
    """Resolve session-specific HSP/ELP files, then fall back to subject level."""
    head_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=subject,
        sessions=[session] if session else None,
        acquisitions=C.ACQ_LABEL_DIGITIZER_HEAD,
        extensions=tuple(C.HEADSHAPE_EXTENSIONS),
    )
    points_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=subject,
        sessions=[session] if session else None,
        acquisitions=C.ACQ_LABEL_DIGITIZER_POINTS,
        extensions=tuple(C.HEADSHAPE_EXTENSIONS),
    )
    if not head_matches:
        head_matches = find_matching_paths(
            bids_root,
            datatypes=C.DATATYPE,
            subjects=subject,
            acquisitions=C.ACQ_LABEL_DIGITIZER_HEAD,
            extensions=tuple(C.HEADSHAPE_EXTENSIONS),
        )
    if not points_matches:
        points_matches = find_matching_paths(
            bids_root,
            datatypes=C.DATATYPE,
            subjects=subject,
            acquisitions=C.ACQ_LABEL_DIGITIZER_POINTS,
            extensions=tuple(C.HEADSHAPE_EXTENSIONS),
        )
    if not head_matches or not points_matches:
        return None, None
    return Path(head_matches[0].fpath), Path(points_matches[0].fpath)


def _timestamp():
    return datetime.now().isoformat(timespec="seconds")


def _append_subject_log(path: Path, lines: Sequence[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as log_file:
        for line in lines:
            log_file.write(line.rstrip() + "\n")


def _stim_gui_settings(kit_cfg: Mapping) -> dict:
    """Translate existing read_raw_kit options to KIT GUI model settings."""
    stim = kit_cfg.get("stim", ">")
    stim_code = str(kit_cfg.get("stim_code", "binary")).strip().lower()

    if stim_code == "channel":
        coding = "channel"
    elif isinstance(stim, str) and stim.strip() in ("<", ">"):
        coding = stim.strip()
    else:
        coding = str(kit_cfg.get("stim_coding", ">"))
        if coding not in ("<", ">"):
            coding = ">"

    if stim is None or (isinstance(stim, str) and stim.strip() in ("", "<", ">")):
        channels = ""
    elif isinstance(stim, (list, tuple)):
        channels = ",".join(str(channel) for channel in stim)
    else:
        channels = str(stim)

    try:
        threshold = float(kit_cfg.get("stimthresh", 1.0))
    except (TypeError, ValueError):
        threshold = 1.0

    slope = str(kit_cfg.get("slope", "-"))
    if slope not in ("-", "+"):
        slope = "-"

    return {
        "stim_chs": channels,
        "stim_coding": coding,
        "stim_slope": slope,
        "stim_threshold": threshold,
    }


def _populate_gui_model(
    model,
    con_file: Path,
    mrk_files: Sequence[Path],
    fid_file: Path,
    hsp_file: Path,
):
    """Load all source paths into an old or new mne-kit-gui model."""
    model.sqd_file = str(con_file.resolve())
    model.markers.mrk1.file = str(mrk_files[0].resolve())
    if len(mrk_files) > 1:
        model.markers.mrk2.file = str(mrk_files[1].resolve())
    model.fid_file = str(fid_file.resolve())
    model.hsp_file = str(hsp_file.resolve())


@contextmanager
def _prefilled_save_dialog(out_path: Path):
    """Give the original GUI save dialog the pipeline output as its default.

    This does not alter the GUI layout, controls, or save implementation. It
    only replaces the initial filename supplied to the GUI's native save-file
    dialog while the window is open.
    """
    from mne_kit_gui import _kit2fiff_gui as gui_module

    destination = str(out_path.resolve())
    if hasattr(gui_module, "QFileDialog"):
        original_dialog = gui_module.QFileDialog

        class _PrefilledQFileDialog(original_dialog):
            @staticmethod
            def getSaveFileName(*args, **kwargs):
                positional = list(args)
                if len(positional) >= 3:
                    positional[2] = destination
                else:
                    kwargs["dir"] = destination
                return original_dialog.getSaveFileName(*positional, **kwargs)

        gui_module.QFileDialog = _PrefilledQFileDialog
        try:
            yield
        finally:
            gui_module.QFileDialog = original_dialog
        return

    # Compatibility with the Traits/Pyface implementation in
    # mne-kit-gui 1.x. Only the FIFF save dialog is affected; marker-file
    # dialogs retain their own defaults.
    if hasattr(gui_module, "FileDialog"):
        original_dialog = gui_module.FileDialog

        def _prefilled_file_dialog(*args, **kwargs):
            wildcard = str(kwargs.get("wildcard", "")).lower()
            if kwargs.get("action") == "save as" and "fiff" in wildcard:
                kwargs["default_path"] = destination
            return original_dialog(*args, **kwargs)

        gui_module.FileDialog = _prefilled_file_dialog
        try:
            yield
        finally:
            gui_module.FileDialog = original_dialog
        return

    yield


@contextmanager
def _temporary_gui_config(settings: Mapping):
    """Expose GUI settings while the newer Qt frame constructs its model."""
    mapping = {
        "stim_chs": "MNE_KIT2FIFF_STIM_CHANNELS",
        "stim_coding": "MNE_KIT2FIFF_STIM_CHANNEL_CODING",
        "stim_slope": "MNE_KIT2FIFF_STIM_CHANNEL_SLOPE",
        "stim_threshold": "MNE_KIT2FIFF_STIM_CHANNEL_THRESHOLD",
    }
    previous = {env_key: os.environ.get(env_key) for env_key in mapping.values()}
    try:
        for setting, env_key in mapping.items():
            os.environ[env_key] = str(settings[setting])
        yield
    finally:
        for env_key, old_value in previous.items():
            if old_value is None:
                os.environ.pop(env_key, None)
            else:
                os.environ[env_key] = old_value


def _run_manual_gui(
    con_file: Path,
    mrk_files: Sequence[Path],
    fid_file: Path,
    hsp_file: Path,
    out_path: Path,
    kit_cfg: Mapping,
):
    """Show the original preloaded GUI and block until the user closes it."""
    try:
        from mne_kit_gui import kit2fiff
    except ImportError as exc:
        raise ImportError(
            "Manual mode requires mne-kit-gui and a Qt binding. Install the "
            "pipeline dependencies or run `pip install mne-kit-gui PySide6`."
        ) from exc

    settings = _stim_gui_settings(kit_cfg)
    print("\n" + "-" * 70)
    print("Manual KIT coregistration GUI")
    print(f"Input : {con_file}")
    print(f"Output: {out_path}")
    print("Adjust marker/coregistration settings in the GUI.")
    print("Press the GUI's 'Save FIFF...' button to write the output.")
    print("Its save dialog is pre-filled with the output path shown above.")
    print("After the GUI reports that the file is saved, close the window.")
    print("Closing without pressing 'Save FIFF...' does not create a FIF.")
    print("-" * 70)

    if "block" in signature(kit2fiff).parameters:
        # Qt implementation (mne-kit-gui 2.x). Use its public launcher, then
        # populate the model before entering the blocking event loop.
        from mne.viz.backends._utils import _qt_app_exec
        from qtpy.QtWidgets import QApplication

        with _temporary_gui_config(settings):
            frame = kit2fiff(block=False)
        model = frame.model
        _populate_gui_model(model, con_file, mrk_files, fid_file, hsp_file)
        print("[manual] GUI input fields loaded.", flush=True)
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("mne-kit-gui did not initialize a Qt application")
        with _prefilled_save_dialog(out_path):
            frame.raise_()
            frame.activateWindow()
            _qt_app_exec(app)
        return model

    # Released Traits/Mayavi implementation (including mne-kit-gui 1.3.0).
    from mne_kit_gui._backend import _check_backend

    _check_backend()
    from mne_kit_gui._kit2fiff_gui import Kit2FiffFrame, Kit2FiffModel

    model = Kit2FiffModel(show_gui=True, **settings)
    _populate_gui_model(model, con_file, mrk_files, fid_file, hsp_file)
    frame = Kit2FiffFrame(model=model)
    with _prefilled_save_dialog(out_path):
        frame.configure_traits()
    return model


def _manual_fit_metrics(model):
    """Return selected/dropped coils and RMS for the GUI's final transform."""
    used = sorted(int(index) for index in model.use_mrk)
    dropped = sorted(set(range(5)) - set(used))
    if not used:
        return used, dropped, None

    marker_points = np.asarray(model.mrk, dtype=float)[used]
    elp_points = np.asarray(model.elp, dtype=float)[used]
    transformed = apply_trans(np.asarray(model.dev_head_trans), marker_points)
    distances = np.linalg.norm(transformed - elp_points, axis=1)
    rms_mm = float(np.sqrt(np.mean(distances**2)) * 1000.0)
    return used, dropped, rms_mm


def _empty_coreg_fields():
    return {
        "coreg_decision": "",
        "coreg_dropped": "",
        "coreg_all_rms_mm": "",
        "coreg_chosen_rms_mm": "",
        "coreg_improvement_mm": "",
        "coreg_improvement_rel": "",
        "coreg_plot": "",
        "coreg_plot_all": "",
        "coreg_info": "",
    }


def _process_subject(
    subject: str,
    bids_root: str,
    derivative_root: Path,
    sessions,
    tasks,
    runs,
    splits,
    processings,
    kit_cfg: Mapping,
    overwrite: bool,
) -> list[dict]:
    """Process one subject serially, opening one GUI per CON recording."""
    prefix = f"[{subject}]"
    rows = []
    print("\n" + "=" * 70)
    print(f"{prefix} Subject: {subject}")
    print("=" * 70)

    raw_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=subject,
        sessions=sessions,
        tasks=tasks,
        runs=runs,
        splits=splits,
        processings=tuple(processings) if processings else None,
        extensions=tuple(C.MEG_EXTENSIONS),
    )
    if not raw_matches:
        print(f"{prefix} No MEG files found.")
        return rows

    mrk_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=subject,
        sessions=sessions,
        extensions=tuple(C.HEAD_POSITION_INDICATOR_EXTENSIONS),
    )
    cons, per_con_mrks, warnings = _pair_mrks_per_con(raw_matches, mrk_matches)

    subject_root = derivative_root / f"sub-{subject}"
    subject_root.mkdir(parents=True, exist_ok=True)
    subject_log = subject_root / "kit2fiff_log.txt"
    edited_points_cache = {}

    for raw_match, mrk_files, pairing_warning in zip(cons, per_con_mrks, warnings):
        entities = raw_match.entities
        con_file = Path(raw_match.fpath)
        session = entities.get("session")
        run_root = subject_root / f"ses-{session}" if session else subject_root
        run_root.mkdir(parents=True, exist_ok=True)
        out_path = run_root / build_fif_output_name_from_entities(entities, DESC_TAG)

        base_row = {
            "timestamp": _timestamp(),
            "subject": subject,
            "session": session or "",
            "run": _safe_int(entities.get("run"), 0),
            "split": _safe_int(entities.get("split"), 0),
            "con_path": str(con_file),
            "mrk_paths": ";".join(str(path) for path in mrk_files),
            "hsp_path": "",
            "elp_points_edited": "",
            "fif_out": "",
            "status": "skipped",
            "error": "",
            "warning": pairing_warning,
            **_empty_coreg_fields(),
        }

        if not mrk_files:
            base_row["error"] = "no_mrk"
            rows.append(base_row)
            print(f"{prefix} No MRK available for {con_file.name}; skipping.")
            continue

        hsp_path, points_path = _resolve_hsp_elp_for_scope(
            bids_root, subject, session
        )
        base_row["hsp_path"] = str(hsp_path) if hsp_path else ""
        if not hsp_path or not points_path:
            base_row["error"] = "missing_hsp_or_elp"
            rows.append(base_row)
            print(f"{prefix} Missing headshape/points for {con_file.name}; skipping.")
            continue

        cache_key = (session, str(points_path))
        try:
            edited_points_path = edited_points_cache.get(cache_key)
            if edited_points_path is None:
                edited_points_path = _write_edited_points(points_path, run_root)
                edited_points_cache[cache_key] = edited_points_path
            base_row["elp_points_edited"] = str(edited_points_path)
        except Exception as exc:
            base_row.update(status="error", error=f"edit_points_failed: {exc}")
            rows.append(base_row)
            print(f"{prefix} Failed to create edited points: {exc}")
            continue

        if out_path.exists() and not overwrite:
            base_row.update(
                status="skipped",
                error="output_exists_use_overwrite",
                fif_out=str(out_path),
            )
            rows.append(base_row)
            print(f"{prefix} Output already exists; skipping: {out_path}")
            continue

        previous_output = None
        if out_path.exists():
            stat = out_path.stat()
            previous_output = (stat.st_size, stat.st_mtime_ns)

        try:
            model = _run_manual_gui(
                con_file,
                mrk_files,
                edited_points_path,
                hsp_path,
                out_path,
                kit_cfg,
            )
            used, dropped, rms_mm = _manual_fit_metrics(model)
            rms_text = "unavailable" if rms_mm is None else f"{rms_mm:.3f} mm"
            coreg_fields = dict(
                coreg_decision="MANUAL",
                coreg_dropped=str(dropped),
                coreg_chosen_rms_mm=(
                    "" if rms_mm is None else round(rms_mm, 3)
                ),
                coreg_info=(
                    f"Manual GUI fit; used coils={used}; dropped={dropped}; "
                    f"RMS={rms_text}"
                ),
            )
            current_output = None
            if out_path.exists():
                stat = out_path.stat()
                current_output = (stat.st_size, stat.st_mtime_ns)

            if current_output is not None and current_output != previous_output:
                base_row.update(
                    status="success",
                    error="",
                    fif_out=str(out_path),
                    **coreg_fields,
                )
                print(f"{prefix} GUI saved manually coregistered FIF: {out_path}")
            else:
                base_row.update(
                    status="not_saved",
                    error="gui_closed_without_saving_expected_fif",
                    **coreg_fields,
                )
                print(
                    f"{prefix} GUI closed without saving the expected FIF: "
                    f"{out_path}"
                )
        except Exception as exc:
            base_row.update(status="error", error=str(exc))
            print(f"{prefix} Manual conversion failed for {con_file.name}: {exc}")

        rows.append(base_row)
        log_lines = [
            f"[{base_row['timestamp']}] subject={subject} "
            f"session={base_row['session']} run={base_row['run']} "
            f"split={base_row['split']}",
            f"  CON : {base_row['con_path']}",
            f"  MRK : {base_row['mrk_paths']}",
            f"  HSP : {base_row['hsp_path']}",
            f"  ELP*: {base_row['elp_points_edited']}  (*edited points)",
            f"  OUT : {base_row['fif_out']}",
            f"  STATUS: {base_row['status']}"
            f"{'  ERR: ' + base_row['error'] if base_row['error'] else ''}",
        ]
        if pairing_warning:
            log_lines.append(f"  WARN: {pairing_warning}")
        if base_row["coreg_info"]:
            log_lines.append(f"  COREG: {base_row['coreg_info']}")
        log_lines.append("")
        _append_subject_log(subject_log, log_lines)

    return rows


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Create FIFF files from KIT data using the manually adjusted "
            "MNE KIT-to-FIFF GUI."
        )
    )
    parser.add_argument(
        "--config",
        "-c",
        default="pipeline_config_files/config_template.yml",
        help="YAML config whose kit2fiff.coreg.mode is 'manual'",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Open the GUI again and replace existing manual FIF outputs.",
    )
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file) or {}
    print(f"Loaded config from: {config_path.resolve()}")

    mode = get_kit2fiff_coreg_mode(config)
    if mode != "manual":
        raise ValueError(
            "This script requires kit2fiff.coreg.mode: manual. Use "
            "2-kit_con_to_fif.py for automatic mode."
        )

    project = config.get("project", {}) or {}
    if project.get("root_override"):
        root = Path(project["root_override"]).expanduser()
    else:
        root_env = project.get("root_env", "MEG_DATA")
        root_value = os.getenv(root_env)
        if not root_value:
            raise EnvironmentError(
                f"{root_env} is not set and project.root_override is not provided"
            )
        root = Path(root_value)
    bids_root = root / project["name"]
    print(f"Resolved BIDS root: {bids_root}")

    subject_cfg = config.get("subjects", {}) or {}
    include = subject_cfg.get("include") or []
    exclude = set(subject_cfg.get("exclude") or [])
    all_subjects = get_entity_vals(str(bids_root), entity_key="subject")
    subjects = sorted(
        subject for subject in (include or all_subjects) if subject not in exclude
    )
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    selection = config.get("bids_selection", {}) or {}
    sessions = _none_if_empty(selection.get("sessions"))
    tasks = _none_if_empty(selection.get("tasks"))
    runs = _none_if_empty(selection.get("runs"))
    splits = _none_if_empty(selection.get("splits"))
    processings = _none_if_empty(selection.get("processings"))

    kit_cfg = config.get("kit2fiff", {}) or {}
    if _safe_int(kit_cfg.get("n_jobs", 1), 1) != 1:
        print("[manual] kit2fiff.n_jobs is ignored; GUI processing is serial.")

    script_name = Path(__file__).stem
    derivative_root = bids_root / "derivatives" / script_name
    derivative_root.mkdir(parents=True, exist_ok=True)
    config_copy = derivative_root / (
        f"config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yml"
    )
    with open(config_copy, "w", encoding="utf-8") as config_file:
        yaml.dump(config, config_file, default_flow_style=False)
    print(f"Saved copy of config to: {config_copy}")

    results = [
        _process_subject(
            subject,
            str(bids_root),
            derivative_root,
            sessions,
            tasks,
            runs,
            splits,
            processings,
            kit_cfg,
            args.overwrite,
        )
        for subject in subjects
    ]
    rows = [row for subject_rows in results for row in subject_rows]
    summary_csv = derivative_root / "kit2fiff_summary.csv"
    if rows:
        pd.DataFrame(rows).to_csv(summary_csv, index=False)
        print(f"Wrote summary table: {summary_csv}")
    else:
        print("No recordings were processed; summary not created.")

    render_pipeline_report(config, config_path, script_name)
    print("Done.")


if __name__ == "__main__":
    main()
