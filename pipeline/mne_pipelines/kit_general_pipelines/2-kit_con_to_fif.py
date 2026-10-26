"""Convert KIT recordings to FIF with manual sensor/head coregistration.

The script discovers the BIDS recordings, pairs each CON with its marker (.mrk)
files (scans.tsv first, otherwise the chain of acquisition times) and, for each
recording, opens the unmodified MNE KIT-to-FIFF GUI with the CON, marker,
edited ELP, and HSP files already loaded and the ``kit2fiff`` stim settings of
the YAML applied to its model (the settings that build the ``STI 014`` channel:
they are also written to the marker-selection sidecar and the summary).
The GUI's existing ``Save FIFF...`` dialog starts at the pipeline's intended
output path, every ``Browse`` dialog opens in the folder of the file currently
loaded in that field, and the marker ``Save as`` dialogs start in the
recording's derivatives folder. The user performs the save in the GUI; this
script never creates the FIF automatically.

Manual processing is deliberately serial: one GUI is closed before the next
recording is opened. Each FIF is saved only when the operator uses Save FIFF.
"""

from __future__ import annotations

import argparse
from ast import literal_eval
from contextlib import contextmanager
from datetime import datetime
from inspect import signature
import json
import math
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

from pipeline.mne_pipelines.kit_general_pipelines.coreg_rms_overview import (
    write_coreg_rms_overview,
)
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (
    render_pipeline_report,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    replace_file,
    config_copy_dir,
    merge_summary_rows,
    file_identity,
    same_identity,
    content_digest,
    SUCCESS_STATUSES,
    KIT2FIFF_SUMMARY_KEY,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    pair_mrks_per_con,
    read_scans_marker_pairs,
    write_scans_drafts_for_subject,
    parse_bids_entities_from_name,
)


DESC_TAG = "rawkit"
MANUAL_SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "run", "split", "con_path",
    "mrk_paths", "mrk_pairing", "hsp_path", "elp_points_edited", "fif_out", "status",
    "error", "warning", "source_marker_1_file", "source_marker_1_checked",
    "source_marker_1_unchecked", "source_marker_2_file",
    "source_marker_2_checked", "source_marker_2_unchecked",
    "marker_combination_method", "selection_captured_at", "stim_settings",
    "coreg_decision", "coreg_used", "coreg_dropped",
    "coreg_all_rms_mm", "coreg_chosen_rms_mm", "coreg_improvement_mm",
    "coreg_improvement_rel", "coreg_plot", "coreg_plot_all", "coreg_info",
    "prepost_marker_displacement_mm", "prepost_marker_coils",
    "prepost_marker_displacement_reason", "recording_duration_s",
    "mne_version",
]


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


def _apply_stim_settings(model, settings: Mapping) -> dict:
    """Set the stim settings on a (Qt) KIT GUI model and return what the model now holds.

    mne-kit-gui 2.x reads ``MNE_KIT2FIFF_*`` through ``mne.get_config()``, which
    ignores environment variables whose keys are not already in the user's
    ``mne-python.json``; on a fresh machine the YAML values were therefore lost
    and the GUI built ``STI 014`` with its defaults (slope ``-``: inverted
    codes, events at the pulse offsets). Setting the model attributes is what
    the GUI's own controls do, so the observers recompute the stim channel.
    """
    applied = {}
    for name in ("stim_chs", "stim_coding", "stim_slope", "stim_threshold"):
        try:
            setattr(model, name, settings[name])
            applied[name] = getattr(model, name)
        except Exception as exc:  # noqa: BLE001  (an older/newer GUI without the attribute)
            print(f"[manual] could not set {name} on the GUI model: {type(exc).__name__}: {exc}")
    return applied


def _stim_settings_text(model) -> str:
    """The stim settings a GUI model holds, as one summary cell."""
    parts = []
    for name, label in (("stim_chs", "chs"), ("stim_coding", "coding"), ("stim_slope", "slope"),
                        ("stim_threshold", "threshold")):
        value = getattr(model, name, None)
        if value is not None:
            parts.append(f"{label}={value}")
    return "; ".join(parts)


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


def _default_marker_save_path(out_path: Path, requested: str) -> Path:
    """Default target for the GUI's marker ``Save as`` dialogs.

    Source markers keep their original basename (as ``.txt``, the only format
    the GUI writes). The derived "New Marker" has no file of its own; name it
    after the recording so it sits next to the FIF it belongs to.
    """
    out_dir = out_path.parent
    name = Path(requested).name if requested else ""
    if name and Path(name).suffix.lower() in {".mrk", ".sqd", ".txt", ".pickled"}:
        return out_dir / Path(name).with_suffix(".txt").name
    stem = out_path.name
    for suffix in ("_desc-rawkit_raw.fif", "_raw.fif", ".fif"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return out_dir / f"{stem}_desc-combined_markers.txt"


@contextmanager
def _pipeline_file_dialogs(out_path: Path, raw_dir: Path):
    """Point every GUI file dialog at the pipeline's folders.

    This does not alter the GUI layout, controls, or save implementation. While
    the window is open it only changes the starting location of the native
    dialogs:

    * ``Save FIFF...``: the pipeline output path (``out_path``).
    * Marker ``Save as`` (sources and New Marker): the recording's folder under
      ``derivatives/2-kit_con_to_fif/``.
    * Every ``Browse`` button: the folder of the file currently loaded in that
      field, or the recording's BIDS ``meg`` folder when the field is empty.
    """
    from mne_kit_gui import _kit2fiff_gui as gui_module

    destination = str(out_path.resolve())
    out_dir = out_path.resolve().parent
    raw_dir = Path(raw_dir).resolve()

    if hasattr(gui_module, "QFileDialog"):
        # Qt implementation (mne-kit-gui 2.x). The marker panel lives in a
        # sibling module with its own module-level QFileDialog reference.
        try:
            from mne_kit_gui import _marker_gui as marker_module
        except ImportError:  # pragma: no cover - older layouts
            marker_module = None
        patched_modules = [
            module for module in (gui_module, marker_module)
            if module is not None and hasattr(module, "QFileDialog")
        ]
        original_dialog = gui_module.QFileDialog

        def _save_target(caption, requested):
            caption = str(caption or "")
            if caption == "Save FIFF":
                return destination
            if caption == "Save Markers":
                return str(_default_marker_save_path(out_path, requested or ""))
            if requested and Path(str(requested)).is_absolute():
                return str(requested)
            return str(out_dir / Path(str(requested)).name) if requested else str(out_dir)

        class _PipelineQFileDialog(original_dialog):
            @staticmethod
            def getSaveFileName(*args, **kwargs):
                positional = list(args)
                out_dir.mkdir(parents=True, exist_ok=True)
                caption = positional[1] if len(positional) >= 2 else kwargs.get("caption")
                if len(positional) >= 3:
                    positional[2] = _save_target(caption, positional[2])
                else:
                    kwargs["dir"] = _save_target(caption, kwargs.get("dir"))
                return original_dialog.getSaveFileName(*positional, **kwargs)

            @staticmethod
            def getOpenFileName(*args, **kwargs):
                positional = list(args)
                if len(positional) >= 3:
                    if not positional[2]:
                        positional[2] = str(raw_dir)
                elif not kwargs.get("dir"):
                    kwargs["dir"] = str(raw_dir)
                return original_dialog.getOpenFileName(*positional, **kwargs)

        frame_cls = getattr(gui_module, "Kit2FiffFrame", None)
        original_browse = getattr(frame_cls, "_browse_file", None)

        def _browse_from_current(self, edit, wildcard, callback):
            # All five Browse buttons (markers, data, HSP, fiducials) route
            # through this method; the line edit mirrors the loaded file.
            current = ""
            try:
                current = str(edit.text()).strip()
            except Exception:  # pragma: no cover - defensive against widget types
                current = ""
            start = raw_dir
            if current:
                parent = Path(current).expanduser().parent
                if parent.is_dir():
                    start = parent
            path, _ = gui_module.QFileDialog.getOpenFileName(
                self, "Select File", str(start), wildcard
            )
            if path:
                edit.setText(path)
                callback(path)

        for module in patched_modules:
            module.QFileDialog = _PipelineQFileDialog
        if original_browse is not None:
            frame_cls._browse_file = _browse_from_current
        try:
            yield
        finally:
            for module in patched_modules:
                module.QFileDialog = original_dialog
            if original_browse is not None:
                frame_cls._browse_file = original_browse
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
    pairing_warning: str,
):
    """Show the preloaded GUI and return settings used for a completed save."""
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
    print("Browse buttons open in the folder of the loaded file; marker 'Save as'")
    print(f"dialogs start in {out_path.parent}")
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
        applied = _apply_stim_settings(model, settings)
        _populate_gui_model(model, con_file, mrk_files, fid_file, hsp_file)
        print(f"[manual] GUI input fields loaded; stim settings {applied or settings}.", flush=True)
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("mne-kit-gui did not initialize a Qt application")
        with _pipeline_file_dialogs(out_path, con_file.parent), _capture_gui_saves(
            model, out_path, mrk_files, pairing_warning
        ) as saved:
            frame.raise_()
            frame.activateWindow()
            _qt_app_exec(app)
        return saved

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
    with _pipeline_file_dialogs(out_path, con_file.parent), _capture_gui_saves(
        model, out_path, mrk_files, pairing_warning
    ) as saved:
        # The GUI's close handler keeps the window open until its Save FIFF
        # queue finishes; keep save capture active until that handler returns.
        frame.configure_traits()
    return saved


def _manual_fit_metrics(model, transform=None):
    """Return selected/dropped coils and RMS for the GUI's final transform."""
    used = sorted(int(index) for index in model.use_mrk)
    dropped = sorted(set(range(5)) - set(used))
    if not used:
        return used, dropped, None

    marker_points = np.asarray(model.mrk, dtype=float)[used]
    elp_points = np.asarray(model.elp, dtype=float)[used]
    if transform is None:
        transform = model.dev_head_trans
    transformed = apply_trans(np.asarray(transform), marker_points)
    distances = np.linalg.norm(transformed - elp_points, axis=1)
    rms_mm = float(np.sqrt(np.mean(distances**2)) * 1000.0)
    return used, dropped, rms_mm


def _prepost_marker_displacement(markers, expected_files, pairing_warning):
    """Measure the before/after shift of shared HPI coils in device space."""
    result = {
        "prepost_marker_displacement_mm": "",
        "prepost_marker_coils": "",
        "prepost_marker_displacement_reason": "",
    }

    def unavailable(reason):
        result["prepost_marker_displacement_reason"] = reason
        return result

    before, after = markers.mrk1, markers.mrk2
    active_sources = [
        source for source in (before, after) if source.enabled and source.file
    ]
    if len(active_sources) == 1:
        # One marker measurement bounds the recording: the displacement is not
        # measurable (it is not zero). Kept out of every mean and plotted hollow.
        return unavailable("single_marker_source_no_displacement")
    if pairing_warning:
        return unavailable("nonideal_con_mrk_pairing")
    if len(expected_files) != 2:
        return unavailable("two_distinct_prepost_markers_required")
    if not (before.enabled and after.enabled and before.file and after.file):
        return unavailable("both_marker_sources_must_be_enabled")
    actual_paths = (Path(before.file).resolve(), Path(after.file).resolve())
    expected_paths = tuple(Path(path).resolve() for path in expected_files)
    if actual_paths[0] == actual_paths[1]:
        return unavailable("two_distinct_prepost_markers_required")
    if actual_paths != expected_paths:
        return unavailable("gui_marker_sources_differ_from_paired_files")
    common = sorted(set(before.use) & set(after.use) & set(range(5)))
    if len(common) < 3:
        return unavailable("fewer_than_three_shared_checked_coils")
    before_points = np.asarray(before.points, dtype=float)
    after_points = np.asarray(after.points, dtype=float)
    if (
        before_points.shape != (5, 3)
        or after_points.shape != (5, 3)
        or not np.isfinite(before_points).all()
        or not np.isfinite(after_points).all()
    ):
        return unavailable("invalid_marker_coordinates")
    for points in (before_points, after_points):
        selected = points[common]
        if np.linalg.matrix_rank(selected - selected.mean(axis=0)) < 2:
            return unavailable("shared_coils_are_collinear")
    displacement = after_points[common] - before_points[common]
    result["prepost_marker_displacement_mm"] = round(
        float(np.sqrt(np.mean(np.sum(displacement**2, axis=1))) * 1000.0),
        3,
    )
    result["prepost_marker_coils"] = str(common)
    return result


def _manual_selection_snapshot(model, raw, expected_files, pairing_warning):
    """Record both source-marker choices and the final fit used by a RawKIT."""
    markers = model.markers
    duration_s = raw.n_times / float(raw.info["sfreq"])
    if not math.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("recording duration must be positive and finite")
    result = {
        "selection_captured_at": _timestamp(),
        "recording_duration_s": duration_s,
        "stim_settings": _stim_settings_text(model),
    }
    for source_number, source in enumerate((markers.mrk1, markers.mrk2), start=1):
        prefix = f"source_marker_{source_number}"
        marker_file = str(source.file or "")
        used = sorted(int(index) for index in source.use) if marker_file else []
        result[f"{prefix}_file"] = marker_file
        result[f"{prefix}_checked"] = str(used) if marker_file else ""
        result[f"{prefix}_unchecked"] = (
            str(sorted(set(range(5)) - set(used))) if marker_file else ""
        )

    if markers.mrk1.enabled and markers.mrk2.enabled:
        result["marker_combination_method"] = str(markers.mrk3.method)
    elif markers.mrk1.enabled:
        result["marker_combination_method"] = "Source 1 only"
    elif markers.mrk2.enabled:
        result["marker_combination_method"] = "Source 2 only"
    else:
        result["marker_combination_method"] = "No marker source"
    try:
        result.update(_prepost_marker_displacement(
            markers, expected_files, pairing_warning
        ))
    except (OSError, TypeError, ValueError, np.linalg.LinAlgError) as exc:
        result.update(
            prepost_marker_displacement_mm="",
            prepost_marker_coils="",
            prepost_marker_displacement_reason=(
                f"displacement_calculation_failed_{type(exc).__name__}"
            ),
        )
    used = sorted(int(index) for index in model.use_mrk)
    dropped = sorted(set(range(5)) - set(used))
    result.update(
        coreg_decision="MANUAL",
        coreg_used=str(used),
        coreg_dropped=str(dropped),
    )
    try:
        saved_transform = raw.info.get("dev_head_t")
        transform = saved_transform["trans"] if saved_transform is not None else None
        _, _, rms_mm = _manual_fit_metrics(model, transform)
        rms_text = "unavailable" if rms_mm is None else f"{rms_mm:.3f} mm"
        result["coreg_chosen_rms_mm"] = (
            "" if rms_mm is None else round(rms_mm, 3)
        )
        result["coreg_info"] = (
            f"Manual GUI fit; final used coils={used}; final dropped={dropped}; "
            f"RMS={rms_text}"
        )
    except Exception as exc:
        result["coreg_info"] = (
            f"Manual GUI fit; final used coils={used}; final dropped={dropped}; "
            f"RMS unavailable ({type(exc).__name__}: {exc})"
        )
    return result


@contextmanager
def _capture_gui_saves(
    model, expected_path: Path, expected_marker_files, pairing_warning
):
    """Keep the GUI settings associated with a successfully saved FIF.

    The GUI creates RawKIT when Save FIFF is clicked and writes it after the
    dialog closes, often on a worker thread. Reading the GUI model only after
    its window closes could record later checkbox changes instead.
    """
    original_get_raw = type(model).get_raw
    saved = {
        "fields": None,
        "errors": [],
        "sidecar_written": False,
        "file_identity": None,
    }
    expected_path = expected_path.resolve()

    def captured_get_raw(current_model, *args, **kwargs):
        raw = original_get_raw(current_model, *args, **kwargs)
        if current_model is not model:
            return raw
        try:
            fields = _manual_selection_snapshot(
                model, raw, expected_marker_files, pairing_warning
            )
            original_save = raw.save

            def captured_save(*save_args, **save_kwargs):
                destination = (
                    save_args[0] if save_args else save_kwargs.get("fname")
                )
                try:
                    expected_save = (
                        destination is not None
                        and Path(destination).resolve() == expected_path
                    )
                except (OSError, TypeError, ValueError):
                    expected_save = False
                try:
                    result = original_save(*save_args, **save_kwargs)
                except Exception as exc:
                    if expected_save:
                        saved["errors"].append(
                            f"gui_save_failed: {type(exc).__name__}: {exc}"
                        )
                    raise
                try:
                    if expected_save:
                        saved["fields"] = fields
                        saved["file_identity"] = file_identity(expected_path)
                        saved["sidecar_written"] = False
                        try:
                            _write_marker_selection_sidecar(expected_path, fields)
                            saved["sidecar_written"] = True
                        except OSError as exc:
                            saved["errors"].append(
                                f"marker_selection_sidecar_write_failed: {exc}"
                            )
                        displacement_text = (
                            f"{fields['prepost_marker_displacement_mm']} mm"
                            if fields["prepost_marker_displacement_mm"] != ""
                            else "unavailable "
                            f"({fields['prepost_marker_displacement_reason']})"
                        )
                        print(
                            "[manual] Saved marker choices: "
                            f"source 1 unchecked={fields['source_marker_1_unchecked']}, "
                            f"source 2 unchecked={fields['source_marker_2_unchecked']}, "
                            f"final fit excluded={fields['coreg_dropped']}; "
                            f"pre/post HPI displacement={displacement_text}",
                            flush=True,
                        )
                except Exception as exc:
                    saved["errors"].append(
                        f"marker_selection_save_capture_failed: {type(exc).__name__}: {exc}"
                    )
                return result

            raw.save = captured_save
        except Exception as exc:
            saved["errors"].append(
                f"marker_selection_capture_failed: {type(exc).__name__}: {exc}"
            )
        return raw

    type(model).get_raw = captured_get_raw
    try:
        yield saved
    finally:
        type(model).get_raw = original_get_raw


def _marker_selection_sidecar(out_path: Path) -> Path:
    return out_path.with_name(f"{out_path.stem}_marker_selection.json")


def _write_marker_selection_sidecar(out_path: Path, fields: Mapping):
    """Keep selection provenance when later runs skip this existing FIF."""
    stat = out_path.stat()
    sidecar = _marker_selection_sidecar(out_path)
    temporary = sidecar.with_name(f"{sidecar.name}.tmp")
    payload = {
        "fif_size_bytes": stat.st_size,
        "fif_mtime_ns": stat.st_mtime_ns,
        "fif_digest": content_digest(out_path, stat.st_size),
        "selection": dict(fields),
    }
    with open(temporary, "w", encoding="utf-8") as sidecar_file:
        json.dump(payload, sidecar_file, indent=2)
        sidecar_file.write("\n")
    replace_file(temporary, sidecar)


def _read_marker_selection_sidecar(out_path: Path):
    sidecar = _marker_selection_sidecar(out_path)
    if not sidecar.exists():
        return None, ""
    try:
        with open(sidecar, "r", encoding="utf-8") as sidecar_file:
            payload = json.load(sidecar_file)
        saved_identity = {"size": payload.get("fif_size_bytes"), "mtime_ns": payload.get("fif_mtime_ns"),
                          "digest": payload.get("fif_digest")}
        if not same_identity(saved_identity, file_identity(out_path, digest=False)):
            return None, "marker_selection_sidecar_does_not_match_fif"
        fields = payload["selection"]
        if not isinstance(fields, dict) or fields.get("coreg_decision") != "MANUAL":
            raise ValueError("invalid manual marker selection")
        allowed = _empty_coreg_fields()
        return {key: value for key, value in fields.items() if key in allowed}, ""
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return None, f"marker_selection_sidecar_unreadable: {exc}"


_DURATION_MATCH_KEYS = (
    "subject", "session", "task", "acq", "ce", "trc", "run", "split",
    "rec", "space", "proc",
)


def _existing_recording_duration_s(fif_path: Path, derivative_root: Path) -> float:
    """Recover old save duration, preferring the small source KIT header."""
    relative = fif_path.relative_to(derivative_root)
    source_folder = derivative_root.parent.parent.joinpath(
        *relative.parts[:-1], "meg"
    )
    fif_entities = parse_bids_entities_from_name(fif_path)
    matches = []
    for candidate in source_folder.glob("*.con"):
        candidate_entities = parse_bids_entities_from_name(candidate)
        if all(
            candidate_entities.get(key) == fif_entities.get(key)
            for key in _DURATION_MATCH_KEYS
        ):
            matches.append(candidate)
    raw = None
    if len(matches) == 1:
        try:
            raw = mne.io.read_raw_kit(
                str(matches[0]), preload=False, verbose=False
            )
        except Exception:
            # The saved FIF can still supply the duration if the original
            # KIT file is inaccessible or cannot be decoded on this machine.
            pass
    if raw is None:
        # Some older derivatives have no unambiguous source CON. The FIF
        # header is authoritative and includes its linked physical chunks.
        raw = mne.io.read_raw_fif(str(fif_path), preload=False, verbose=False)
    try:
        duration_s = raw.n_times / float(raw.info["sfreq"])
    finally:
        raw.close()
    if not math.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("invalid recording duration")
    return duration_s


def _refresh_coreg_rms_overview(derivative_root: Path):
    """Rebuild the cohort view from all verified per-FIF marker records."""
    records = []
    unverified = 0
    for fif_path in sorted(derivative_root.rglob("*.fif")):
        selection, _ = _read_marker_selection_sidecar(fif_path)
        if not selection:
            base_stem, separator, split_number = fif_path.stem.rpartition("-")
            if (
                separator and split_number.isdigit()
                and fif_path.with_name(f"{base_stem}.fif").is_file()
            ):
                # MNE may split one large Raw into base.fif, base-1.fif, ...
                # The sidecar belongs to the primary, not to every chunk.
                continue
            unverified += 1
            continue
        try:
            rms_mm = float(selection["coreg_chosen_rms_mm"])
            if not math.isfinite(rms_mm) or rms_mm < 0:
                raise ValueError("RMS must be finite and nonnegative")
            relative_parts = fif_path.relative_to(derivative_root).parts
            subject = next(
                part for part in relative_parts if part.startswith("sub-")
            )
        except (KeyError, TypeError, ValueError, StopIteration):
            unverified += 1
            continue
        try:
            duration_s = float(selection.get("recording_duration_s", ""))
            if not math.isfinite(duration_s) or duration_s <= 0:
                raise ValueError("invalid saved recording duration")
        except (TypeError, ValueError):
            try:
                duration_s = _existing_recording_duration_s(
                    fif_path, derivative_root
                )
                selection["recording_duration_s"] = duration_s
                try:
                    _write_marker_selection_sidecar(fif_path, selection)
                except OSError as exc:
                    print(
                        f"[manual] Could not cache duration for {fif_path}: {exc}",
                        flush=True,
                    )
            except (OSError, ValueError, RuntimeError) as exc:
                unverified += 1
                print(
                    f"[manual] Excluding {fif_path} from weighted overview: "
                    f"recording duration unavailable ({exc})",
                    flush=True,
                )
                continue
        try:
            used_coils = literal_eval(str(selection.get("coreg_used", "")))
            n_coils = (
                len(used_coils)
                if isinstance(used_coils, (list, tuple))
                and all(isinstance(index, int) for index in used_coils)
                else ""
            )
        except (SyntaxError, ValueError):
            n_coils = ""
        displacement_reason = selection.get(
            "prepost_marker_displacement_reason", ""
        )
        try:
            displacement_mm = float(
                selection["prepost_marker_displacement_mm"]
            )
            if not math.isfinite(displacement_mm) or displacement_mm < 0:
                raise ValueError("displacement must be finite and nonnegative")
        except (KeyError, TypeError, ValueError):
            combination_method = selection.get("marker_combination_method", "")
            one_source = combination_method in (
                "Source 1 only", "Source 2 only"
            ) or sum(
                bool(selection.get(f"source_marker_{index}_file"))
                for index in (1, 2)
            ) == 1
            if one_source and displacement_reason in (
                "", "single_marker_source_zero_by_convention",
                "single_marker_source_no_displacement",
                "both_marker_sources_must_be_enabled",
                "two_distinct_prepost_markers_required",
                "nonideal_con_mrk_pairing",
            ):
                # One marker measurement: no displacement can be measured
                # (records written before 2026-10-23 stored 0 mm "by convention";
                # that value is not used any more).
                displacement_mm = ""
                displacement_reason = "single_marker_source_no_displacement"
            else:
                displacement_mm = ""
                if not displacement_reason:
                    displacement_reason = "not_recorded_at_gui_save"
        records.append({
            "subject": subject,
            "recording_id": fif_path.stem,
            "fif_out": str(fif_path),
            "rms_mm": rms_mm,
            "recording_duration_s": duration_s,
            "n_final_fit_coils": n_coils,
            "coreg_dropped": selection.get("coreg_dropped", ""),
            "source_marker_1_unchecked": selection.get(
                "source_marker_1_unchecked", ""
            ),
            "source_marker_2_unchecked": selection.get(
                "source_marker_2_unchecked", ""
            ),
            "selection_captured_at": selection.get("selection_captured_at", ""),
            "prepost_marker_displacement_mm": displacement_mm,
            "prepost_marker_coils": selection.get("prepost_marker_coils", ""),
            "prepost_marker_displacement_reason": displacement_reason,
        })
    overview = write_coreg_rms_overview(records, derivative_root, unverified)
    print(
        "[manual] RMS overview: "
        f"{overview['recordings']} recordings across "
        f"{overview['participants']} participants; "
        f"{overview['unverified_fifs']} FIF without verified RMS. "
        f"Plot: {overview['png']}",
        flush=True,
    )
    print(
        f"[manual] Cohort statistics (mean +/- SD across subjects): "
        f"{overview['group_stats_text']}. Saved to {overview['group_stats_csv']}",
        flush=True,
    )
    return overview


def _empty_coreg_fields():
    return {
        "source_marker_1_file": "",
        "source_marker_1_checked": "",
        "source_marker_1_unchecked": "",
        "source_marker_2_file": "",
        "source_marker_2_checked": "",
        "source_marker_2_unchecked": "",
        "marker_combination_method": "",
        "selection_captured_at": "",
        "stim_settings": "",
        "coreg_decision": "",
        "coreg_used": "",
        "coreg_dropped": "",
        "coreg_all_rms_mm": "",
        "coreg_chosen_rms_mm": "",
        "coreg_improvement_mm": "",
        "coreg_improvement_rel": "",
        "coreg_plot": "",
        "coreg_plot_all": "",
        "coreg_info": "",
        "prepost_marker_displacement_mm": "",
        "prepost_marker_coils": "",
        "prepost_marker_displacement_reason": "",
        "recording_duration_s": "",
    }


def _process_subject(
    subject: str,
    bids_root: str,
    derivative_root: Path,
    selection: BidsSelection,
    kit_cfg: Mapping,
    overwrite: bool,
    write_scans_draft: bool = False,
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
    # MRK pairing: scans.tsv (marker_before / marker_after) first, else the chain
    sessions = {match.entities.get("session") for match in all_raw_matches}
    scans_pairs = {ses: read_scans_marker_pairs(bids_root, subject, ses) for ses in sessions}
    for ses, table in scans_pairs.items():
        if table is not None:
            print(f"{prefix}   MRK pairing from {table['path'].name}: {len(table['pairs'])} recordings, "
                  f"{len(table['errors'])} with errors")
    pairing_records = pair_mrks_per_con(all_raw_matches, mrk_matches, selection, scans_pairs)
    cons = [record["con"] for record in pairing_records]
    per_con_mrks = [record["mrks"] for record in pairing_records]
    warnings = [record["warning"] for record in pairing_records]
    errors = [record["error"] for record in pairing_records]
    pairings = [record["pairing"] for record in pairing_records]
    if write_scans_draft:
        for draft in write_scans_drafts_for_subject(derivative_root, subject, bids_root, all_raw_matches,
                                                    mrk_matches, scans_pairs):
            print(f"{prefix}   scans.tsv draft: {draft}")

    subject_root = derivative_root / f"sub-{subject}"
    subject_root.mkdir(parents=True, exist_ok=True)
    subject_log = subject_root / "kit2fiff_log.txt"
    edited_points_cache = {}

    for raw_match, mrk_files, pairing_warning, pairing_error, mrk_pairing in zip(
        cons, per_con_mrks, warnings, errors, pairings
    ):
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
            "mrk_pairing": mrk_pairing,
            "hsp_path": "",
            "elp_points_edited": "",
            "fif_out": "",
            "status": "skipped",
            "error": "",
            "warning": pairing_warning,
            **_empty_coreg_fields(),
        }

        if not mrk_files:
            if pairing_error:
                base_row["status"] = "error"
                base_row["error"] = pairing_error
                print(f"{prefix} {con_file.name}: {pairing_error}")
            else:
                base_row["error"] = "no_mrk"
                print(f"{prefix} No MRK available for {con_file.name}; skipping.")
            rows.append(base_row)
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
            stored_selection, sidecar_warning = _read_marker_selection_sidecar(
                out_path
            )
            if stored_selection:
                base_row.update(stored_selection)
            elif not sidecar_warning:
                sidecar_warning = "marker_selection_not_recorded_for_existing_fif"
            if sidecar_warning:
                base_row["warning"] = " | ".join(
                    part for part in (pairing_warning, sidecar_warning) if part
                )
            rows.append(base_row)
            print(f"{prefix} Output already exists; skipping: {out_path}")
            continue

        previous_output = None
        if out_path.exists():
            stat = out_path.stat()
            previous_output = (stat.st_size, stat.st_mtime_ns)

        try:
            saved = _run_manual_gui(
                con_file,
                mrk_files,
                edited_points_path,
                hsp_path,
                out_path,
                kit_cfg,
                pairing_warning,
            )
            current_output = file_identity(out_path, digest=False) if out_path.exists() else None

            if (
                saved["fields"] is not None
                and same_identity(saved["file_identity"], current_output)
            ):
                base_row.update(
                    status="success",
                    error="",
                    fif_out=str(out_path),
                    **saved["fields"],
                )
                if saved["errors"]:
                    base_row["warning"] = " | ".join(
                        part for part in (
                            base_row["warning"], *saved["errors"]
                        ) if part
                    )
                if not saved["sidecar_written"]:
                    try:
                        _write_marker_selection_sidecar(out_path, saved["fields"])
                    except OSError as exc:
                        base_row["warning"] = " | ".join(
                            part for part in (
                                base_row["warning"],
                                f"marker_selection_sidecar_write_failed: {exc}",
                            ) if part
                        )
                try:
                    _refresh_coreg_rms_overview(derivative_root)
                except Exception as exc:
                    base_row["warning"] = " | ".join(
                        part for part in (
                            base_row["warning"],
                            f"coreg_rms_overview_failed: {type(exc).__name__}: {exc}",
                        ) if part
                    )
                    print(f"{prefix} RMS overview could not update: {exc}")
                print(f"{prefix} GUI saved manually coregistered FIF: {out_path}")
            elif saved["fields"] is not None:
                base_row.update(
                    status="error",
                    error="fif_missing_or_changed_after_last_confirmed_gui_save",
                    fif_out=str(out_path) if current_output is not None else "",
                )
                base_row["warning"] = " | ".join(
                    part for part in (pairing_warning, *saved["errors"]) if part
                )
                print(
                    f"{prefix} FIF no longer matches the last successful GUI "
                    f"save: {out_path}"
                )
            elif current_output is not None and current_output != previous_output:
                base_row.update(
                    status="error",
                    error="changed_fif_without_confirmed_gui_save",
                    fif_out=str(out_path),
                    coreg_decision="MANUAL",
                    coreg_info="Manual GUI fit; saved marker choices unavailable",
                )
                base_row["warning"] = " | ".join(
                    part for part in (
                        pairing_warning,
                        *saved["errors"],
                        "saved_marker_choices_unavailable",
                    ) if part
                )
                print(
                    f"{prefix} FIF changed without a confirmed GUI save: "
                    f"{out_path}"
                )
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
            f"  MRK : {base_row['mrk_paths']} [{base_row['mrk_pairing']}]",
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
        if base_row["selection_captured_at"]:
            for source_number in (1, 2):
                key = f"source_marker_{source_number}"
                if base_row[f"{key}_file"]:
                    log_lines.append(
                        f"  SOURCE MARKER {source_number}: "
                        f"file={base_row[f'{key}_file']} "
                        f"checked={base_row[f'{key}_checked']} "
                        f"unchecked={base_row[f'{key}_unchecked']}"
                    )
            log_lines.append(
                f"  COMBINATION: {base_row['marker_combination_method']}"
            )
            log_lines.append(
                f"  FINAL FIT: used={base_row['coreg_used']} "
                f"excluded={base_row['coreg_dropped']} "
                f"captured_at={base_row['selection_captured_at']}"
            )
            log_lines.append(
                "  PRE/POST HPI DISPLACEMENT: "
                f"{base_row['prepost_marker_displacement_mm']} mm "
                f"coils={base_row['prepost_marker_coils']} "
                f"unavailable_reason={base_row['prepost_marker_displacement_reason']}"
            )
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
        default=Path(__file__).resolve().parent
        / "pipeline_config_files" / "config_template.yml",
        help="YAML config of the dataset",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Open the GUI again and replace existing manual FIF outputs.",
    )
    parser.add_argument(
        "--write-scans-draft",
        action="store_true",
        help=(
            "Also write, per subject and session, a draft BIDS scans.tsv (filename, acq_time, "
            "marker_before, marker_after) under the stage's derivatives folder, from the marker "
            "pairing in force and the recordings' header times. Review it, then copy it next to "
            "the data as sub-XX[_ses-YY]_scans.tsv to declare the marker pairs explicitly."
        ),
    )
    args = parser.parse_args()

    config_path = Path(args.config).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file) or {}
    print(f"Loaded config from: {config_path.resolve()}")


    project = config.get("project", {}) or {}
    if project.get("root_override"):
        root = Path(project["root_override"]).expanduser()
    else:
        root_env = project.get("root_env") or "MEG_DATA"
        root_value = os.getenv(root_env)
        if not root_value:
            raise EnvironmentError(
                f"{root_env} is not set and project.root_override is not provided"
            )
        root = Path(root_value).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    root = root.resolve()
    project_name = project.get("name")
    if not isinstance(project_name, str) or not project_name.strip():
        raise ValueError("project.name must name the dataset folder")
    if Path(project_name).name != project_name or project_name in (".", ".."):
        raise ValueError("project.name must be one dataset folder name")
    bids_root = root / project_name
    if not bids_root.is_dir():
        raise FileNotFoundError(
            f"Dataset folder does not exist: {bids_root}. "
            "Check project.name and project.root_env or project.root_override."
        )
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

    script_name = Path(__file__).stem
    derivative_root = bids_root / "derivatives" / script_name
    derivative_root.mkdir(parents=True, exist_ok=True)
    config_copy = config_copy_dir(derivative_root) / (
        f"config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yml"
    )
    with open(config_copy, "w", encoding="utf-8") as config_file:
        yaml.dump(config, config_file, default_flow_style=False)
    print(f"Saved copy of config to: {config_copy}")

    summary_csv = derivative_root / "kit2fiff_summary.csv"
    if not summary_csv.exists():
        pd.DataFrame(columns=MANUAL_SUMMARY_COLUMNS).to_csv(
            summary_csv, index=False
        )

    try:
        _refresh_coreg_rms_overview(derivative_root)
    except Exception as exc:
        raise RuntimeError(
            f"Could not initialize the project's RMS overview in {derivative_root}"
        ) from exc

    results = [
        _process_subject(
            subject,
            str(bids_root),
            derivative_root,
            selection,
            kit_cfg,
            args.overwrite,
            bool(args.write_scans_draft),
        )
        for subject in subjects
    ]
    rows = [row for subject_rows in results for row in subject_rows]
    for row in rows:
        row["mne_version"] = mne.__version__
    # The recordings handled now replace their previous rows, the others keep
    # theirs (every later stage only accepts FIFs listed here).
    # "not_saved" (the GUI was closed without Save FIFF) and "skipped" (an
    # existing FIF reused) are placeholders: the row that describes how the
    # existing FIF was made survives them.
    merged = merge_summary_rows(summary_csv, rows, KIT2FIFF_SUMMARY_KEY, MANUAL_SUMMARY_COLUMNS,
                                placeholder_statuses=("skipped", "skipped_existing_output", "not_saved"))
    print(f"Wrote summary table: {summary_csv} ({len(merged)} rows, {len(rows)} from this run)")

    try:
        _refresh_coreg_rms_overview(derivative_root)
    except Exception as exc:
        raise RuntimeError(
            f"Could not update the project's RMS overview in {derivative_root}"
        ) from exc

    render_pipeline_report(config, config_path, script_name)
    print("Done.")


if __name__ == "__main__":
    main()
