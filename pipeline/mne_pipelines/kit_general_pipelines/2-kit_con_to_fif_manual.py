"""Convert KIT recordings to FIF with manual sensor/head coregistration.

The script mirrors the BIDS discovery and CON/MRK pairing policy used by
``2-kit_con_to_fif.py``. For each recording it opens the unmodified MNE
KIT-to-FIFF GUI with the CON, marker, edited ELP, and HSP files already loaded.
The GUI's existing ``Save FIFF...`` dialog starts at the pipeline's intended
output path. The user performs the save in the GUI; this script never creates
the FIF automatically.

Manual processing is deliberately serial: one GUI is closed before the next
recording is opened. Each FIF is saved only when the operator uses Save FIFF.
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

import mne
from mne.transforms import apply_trans
from mne_bids import find_matching_paths, get_entity_vals
import numpy as np
import pandas as pd
import yaml

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (
    render_pipeline_report,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    get_kit2fiff_coreg_mode,
    pair_selected_mrks_per_con,
)


DESC_TAG = "rawkit"


def _safe_int(value, default=0):
    try:
        return default if value is None else int(str(value))
    except Exception:
        return default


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
    def select_one(acquisition):
        matches = find_matching_paths(
            bids_root,
            datatypes=C.DATATYPE,
            subjects=subject,
            acquisitions=acquisition,
            extensions=tuple(C.HEADSHAPE_EXTENSIONS),
        ) or []
        scoped = [
            match for match in matches
            if match.entities.get("session") == session
        ]
        if not scoped and session is not None:
            # A file from another session is never a valid fallback.
            scoped = [
                match for match in matches
                if match.entities.get("session") is None
            ]
        if len(scoped) > 1:
            names = ", ".join(str(match.fpath) for match in scoped)
            raise ValueError(
                f"Ambiguous {acquisition} digitizer files for sub-{subject}, "
                f"ses-{session}: {names}"
            )
        return Path(scoped[0].fpath) if scoped else None

    return (
        select_one(C.ACQ_LABEL_DIGITIZER_HEAD),
        select_one(C.ACQ_LABEL_DIGITIZER_POINTS),
    )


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
    # GUI file pickers may return forward slashes on Windows. Use that valid
    # representation for preloaded paths so the display stays consistent.
    model.sqd_file = con_file.resolve().as_posix()
    model.markers.mrk1.file = mrk_files[0].resolve().as_posix()
    if len(mrk_files) > 1:
        model.markers.mrk2.file = mrk_files[1].resolve().as_posix()
    model.fid_file = fid_file.resolve().as_posix()
    model.hsp_file = hsp_file.resolve().as_posix()
    for index, source in enumerate((model.markers.mrk1, model.markers.mrk2)):
        if index >= len(mrk_files):
            break
        points = np.asarray(source.points)
        if points.shape != (5, 3) or not np.isfinite(points).all() or not np.any(points):
            raise RuntimeError(
                f"GUI did not load marker points from {mrk_files[index]}"
            )
        print(
            f"[manual] Preloaded marker {index + 1}: "
            f"{mrk_files[index].resolve().as_posix()} (5 points)",
            flush=True,
        )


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
    frame = Kit2FiffFrame(model=model)
    # This panel listens for marker-point changes. Instantiate it before
    # setting marker files so its 3D point objects receive the initial load.
    _ = frame.marker_panel
    _populate_gui_model(model, con_file, mrk_files, fid_file, hsp_file)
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
    selection: BidsSelection,
    kit_cfg: Mapping,
    overwrite: bool,
) -> list[dict]:
    """Process one subject serially, opening one GUI per CON recording."""
    prefix = f"[{subject}]"
    rows = []
    print("\n" + "=" * 70)
    print(f"{prefix} Subject: {subject}")
    print("=" * 70)

    all_raw_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=subject,
        extensions=tuple(C.MEG_EXTENSIONS),
    ) or []
    if not any(selection.matches(path) for path in all_raw_matches):
        print(f"{prefix} No MEG files matching bids_selection.")
        return rows

    mrk_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=subject,
        extensions=tuple(C.HEAD_POSITION_INDICATOR_EXTENSIONS),
    ) or []
    cons, per_con_mrks, warnings = pair_selected_mrks_per_con(
        all_raw_matches, mrk_matches, selection
    )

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

        try:
            hsp_path, points_path = _resolve_hsp_elp_for_scope(
                bids_root, subject, session
            )
            digitizer_error = "missing_hsp_or_elp"
        except ValueError as exc:
            hsp_path, points_path = None, None
            digitizer_error = f"ambiguous_hsp_or_elp: {exc}"
        base_row["hsp_path"] = str(hsp_path) if hsp_path else ""
        if not hsp_path or not points_path:
            base_row["error"] = digitizer_error
            if digitizer_error.startswith("ambiguous_"):
                base_row["status"] = "error"
            rows.append(base_row)
            print(f"{prefix} {digitizer_error} for {con_file.name}; skipping.")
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
            try:
                if not out_path.is_file() or out_path.stat().st_size == 0:
                    raise ValueError("file is missing or empty")
                existing_raw = mne.io.read_raw_fif(
                    str(out_path), preload=False, verbose=False
                )
                existing_raw.close()
            except Exception as exc:
                base_row.update(
                    status="error",
                    error=f"existing_output_unreadable: {type(exc).__name__}: {exc}; use --overwrite",
                )
                rows.append(base_row)
                print(f"{prefix} Existing FIF is unreadable: {out_path} ({exc})")
                continue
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
            current_output = None
            if out_path.exists():
                stat = out_path.stat()
                current_output = (stat.st_size, stat.st_mtime_ns)

            if current_output is not None and current_output != previous_output:
                try:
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
                except Exception as exc:
                    coreg_fields = dict(
                        coreg_decision="MANUAL",
                        coreg_info=f"Manual GUI fit; metrics unavailable: {exc}",
                    )
                    base_row["warning"] = " | ".join(part for part in (
                        pairing_warning,
                        f"manual_fit_metrics_unavailable: {type(exc).__name__}: {exc}",
                    ) if part)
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
        if base_row["warning"]:
            log_lines.append(f"  WARN: {base_row['warning']}")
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
        root = Path(root_value).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    root = root.resolve()
    bids_root = root / project["name"]
    print(f"Resolved BIDS root: {bids_root}")

    subject_cfg = config.get("subjects", {}) or {}
    include = subject_cfg.get("include") or []
    exclude = set(subject_cfg.get("exclude") or [])
    all_subjects = get_entity_vals(str(bids_root), entity_key="subject")
    subjects = sorted(
        subject for subject in (include or all_subjects) if subject not in exclude
    )

    selection = BidsSelection.from_config(config)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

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
            selection,
            kit_cfg,
            args.overwrite,
        )
        for subject in subjects
    ]
    rows = [row for subject_rows in results for row in subject_rows]
    summary_csv = derivative_root / "kit2fiff_summary.csv"
    if rows:
        summary_df = pd.DataFrame(rows)
    else:
        summary_df = pd.DataFrame(columns=[
            "timestamp", "subject", "session", "run", "split", "con_path",
            "mrk_paths", "hsp_path", "elp_points_edited", "fif_out", "status",
            "error", "warning", "coreg_decision", "coreg_dropped",
            "coreg_all_rms_mm", "coreg_chosen_rms_mm", "coreg_improvement_mm",
            "coreg_improvement_rel", "coreg_plot", "coreg_plot_all", "coreg_info",
        ])
    summary_df["mne_version"] = mne.__version__
    summary_df.to_csv(summary_csv, index=False)
    print(f"Wrote summary table: {summary_csv} ({len(summary_df)} rows)")

    render_pipeline_report(config, config_path, script_name)
    print("Done.")


if __name__ == "__main__":
    main()
