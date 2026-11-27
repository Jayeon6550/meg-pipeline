"""
report_generation.freshness
===========================

Shared bookkeeping that tells every report producer (the numbered pipeline
stages through ``runner.render_pipeline_report`` and the template watcher in
``refresh.py``) whether the published report already reflects the current
inputs.

The *fingerprint* hashes every file that ``report.qmd`` displays: the template
files, the dataset YAML, the stage summary CSVs and configuration snapshots,
saved figures and their sidecars, and the provenance recorded by stages 5, 7,
8, 12, 15, 18, 20 and 22 (their records and sidecars). A successful render records the fingerprint it rendered in
``<workspace>/state/report_refresh.json`` (the *stamp*). A producer that acquires the
render lock and finds the stamp equal to the current fingerprint has nothing to
do; a producer that finishes a render and finds the fingerprint changed renders
again so the published report never misses outputs written while it ran.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

REPORT_DIR = Path(__file__).resolve().parent
QMD_PATH = REPORT_DIR / "report.qmd"
QUARTO_YML_PATH = REPORT_DIR / "_quarto.yml"
# results.py writes every "Reproduce in Python" block and the overview tables
RESULTS_MODULE_PATH = REPORT_DIR.parent / "results.py"

STAMP_NAME = "report_refresh.json"
STATE_DIR = "state"      # <workspace>/state/: render lock and freshness stamp
LOG_DIR = "logs"         # <workspace>/logs/: render logs
STAGING_DIR = "staging"  # <workspace>/staging/: transient render and previous-output folders

# Inputs actually displayed by report.qmd. Keep legacy derivative names here so
# refreshing an older dataset also notices its saved summaries and figures.
REPORT_STAGE_DIRS = (
    "1-kit_count_sanity_check_single_channel",
    "1-kit_count_sanity_check_multi_channel",
    "sanity_check",
    "2-kit_con_to_fif",
    "2-kit_con_to_fif_manual",  # name before the 2026-10-20 renumbering
    "kit2fiff",
    "5-kit_fif_plot_headshape_sensor_alignment",
    "sensor_digitization_coregistration",
    "6-kit_head_movement",
    "7-kit_detect_bad_channels",
    "8-kit_ica",
    "9-kit_apply_filters",
    "filtered_data",
    "3-kit_compute_events_STI014",
    "3-kit_compute_events_multi_channel",
    "3-kit_compute_events_single_channel",
    "triggers_to_events",
    "10-kit_evoked_response_single_channel",
    "epochs_evoked",
    "13-freesurfer_reconstruction",
    "8-freesurfer_reconstruction_script",  # before the 2026-10 renumbering
    "14-freesurfer_qc",
    "15-kit_mri_coreg",
    "7-kit_mri_coreg",  # before the 2026-10 renumbering
    "16-kit_auto_coreg",
    "17-kit_forward_model",
    "18-kit_inverse_solution",
    "21-kit_group_source",
    "22-kit_cluster_stats",
    "23-kit_rsa_decoding",
    "24-kit_source_movie",
    "20-kit_dipole_fit",
    "12-kit_sleep_spectra",
    "4-kit_photodiode_timing",
    "11-kit_time_frequency",
    # names before the 2026-11-25 renumbering (stages in order of execution)
    "8-kit_compute_events_STI014",
    "8-kit_compute_events_multi_channel",
    "8-kit_compute_events_single_channel",
    "23-kit_photodiode_timing",
    "3-kit_fif_plot_headshape_sensor_alignment",
    "4-kit_head_movement",
    "5-kit_detect_bad_channels",
    "6-kit_ica",
    "7-kit_apply_filters",
    "9-kit_evoked_response_single_channel",
    "22-kit_time_frequency",
    "21-kit_sleep_spectra",
    "10-freesurfer_reconstruction",
    "11-freesurfer_qc",
    "12-kit_mri_coreg",
    "13-kit_auto_coreg",
    "14-kit_forward_model",
    "15-kit_inverse_solution",
    "24-kit_source_band_power",
    "16-kit_group_source",
    "17-kit_cluster_stats",
    "18-kit_rsa_decoding",
    "19-kit_source_movie",
    # names before the 2026-10-20 renumbering (stages 2-a .. 13)
    "10-kit_inverse_solution",
    "11-kit_group_source",
    "12-kit_cluster_stats",
    "13-kit_rsa_decoding",
    "2-a-kit_fif_plot_headshape_sensor_alignment",
    "2-b-kit_head_movement",
    "3-a-kit_detect_bad_channels",
    "3-b-kit_ica",
    "4-kit_apply_filters",
    "5-a-kit_compute_events_STI014",
    "5-kit_compute_events_multi_channel",
    "5-kit_compute_events_single_channel",
    "6-kit_evoked_response_single_channel",
    "7-a-freesurfer_qc",
    "7-freesurfer_reconstruction",
    "8-a-kit_auto_coreg",
    "8-kit_mri_coreg",
    "9-kit_forward_model",
)
REPORT_SUMMARIES = frozenset({
    "sanity_check_overview.csv", "kit2fiff_summary.csv",
    "alignment_summary.csv", "filter_summary.csv", "events_summary.csv",
    "head_movement_summary.csv", "head_movement_markers.csv",
    "auto_events_index.csv", "epochs_evoked_summary.csv",
    "coreg_summary.csv", "freesurfer_summary.csv",
    "coreg_rms_overview.csv", "coreg_rms_group_stats.csv",
    "bad_channels_summary.csv", "freesurfer_qc_summary.csv",
    "ica_summary.csv",
    "freesurfer_qc_metrics.tsv",
    "auto_coreg_summary.csv", "forward_summary.csv", "inverse_summary.csv",
    "group_source_summary.csv", "cluster_stats_summary.csv", "rsa_decoding_summary.csv",
    "source_movie_summary.csv", "dipole_fit_summary.csv", "spectra_summary.csv",
    "photodiode_summary.csv", "photodiode_dataset_summary.csv",
    "timing_check_overview.csv",
    "time_frequency_summary.csv",
})
REPORT_FIGURE_SUFFIXES = frozenset({".png", ".svg", ".pdf", ".gif", ".mp4", ".jpg", ".jpeg"})
REPORT_LARGE_SUFFIXES = REPORT_FIGURE_SUFFIXES | {".fif", ".mgz", ".nii", ".gz"}
_FIGURE_STAGE_DIRS = frozenset({
    "2-kit_con_to_fif", "2-kit_con_to_fif_manual", "kit2fiff",
    "5-kit_fif_plot_headshape_sensor_alignment",
    "7-kit_detect_bad_channels",
    "8-kit_ica",
    "sensor_digitization_coregistration",
    "6-kit_head_movement",
    "3-kit_compute_events_single_channel", "triggers_to_events",
    "14-freesurfer_qc", "15-kit_mri_coreg",
    "16-kit_auto_coreg", "17-kit_forward_model", "18-kit_inverse_solution",
    "21-kit_group_source", "22-kit_cluster_stats", "23-kit_rsa_decoding",
    "4-kit_photodiode_timing",
    "24-kit_source_movie", "20-kit_dipole_fit", "12-kit_sleep_spectra", "11-kit_time_frequency",
    # names before the 2026-11-25 renumbering
    "8-kit_compute_events_single_channel",
    "23-kit_photodiode_timing",
    "3-kit_fif_plot_headshape_sensor_alignment",
    "4-kit_head_movement",
    "5-kit_detect_bad_channels",
    "6-kit_ica",
    "22-kit_time_frequency",
    "21-kit_sleep_spectra",
    "11-freesurfer_qc",
    "12-kit_mri_coreg",
    "13-kit_auto_coreg",
    "14-kit_forward_model",
    "15-kit_inverse_solution",
    "16-kit_group_source",
    "17-kit_cluster_stats",
    "18-kit_rsa_decoding",
    "19-kit_source_movie",
    # names before the 2026-10-20 renumbering
    "10-kit_inverse_solution",
    "11-kit_group_source",
    "12-kit_cluster_stats",
    "13-kit_rsa_decoding",
    "2-a-kit_fif_plot_headshape_sensor_alignment",
    "2-b-kit_head_movement",
    "3-a-kit_detect_bad_channels",
    "3-b-kit_ica",
    "4-kit_apply_filters",
    "5-a-kit_compute_events_STI014",
    "5-kit_compute_events_multi_channel",
    "5-kit_compute_events_single_channel",
    "6-kit_evoked_response_single_channel",
    "7-a-freesurfer_qc",
    "8-a-kit_auto_coreg",
    "8-kit_mri_coreg",
    "9-kit_forward_model",
    "2-kit_con_to_fif_manual",
})


def local_data_path(value: str) -> Path:
    """Translate shared Windows/WSL paths before checking artifact freshness."""
    normalized = value.replace("\\", "/")
    wsl = re.fullmatch(r"/mnt/([A-Za-z])/(.+)", normalized)
    windows = re.fullmatch(r"([A-Za-z]):/(.+)", normalized)
    if os.name == "nt" and wsl:
        return Path(f"{wsl.group(1).upper()}:/{wsl.group(2)}")
    if os.name != "nt" and windows:
        root = Path(f"/mnt/{windows.group(1).lower()}")
        if root.is_dir():
            return root / windows.group(2)
    return Path(value)


def report_inputs(bids_root: Path, config_path: Path) -> list[Path]:
    """Files whose content or presence changes the visible report."""
    paths = [QMD_PATH, QUARTO_YML_PATH, RESULTS_MODULE_PATH, Path(config_path)]
    derivatives = Path(bids_root) / "derivatives"
    for stage_name in REPORT_STAGE_DIRS:
        stage_dir = derivatives / stage_name
        if not stage_dir.is_dir():
            continue
        paths.extend(stage_dir.glob("config_*.yml"))  # copies written before 2026-10-07
        paths.extend((stage_dir / "configs").glob("config_*.yml"))
        paths.extend(
            stage_dir / summary_name for summary_name in REPORT_SUMMARIES
            if (stage_dir / summary_name).is_file()
        )
        # Figures can be nested under each subject. Their sidecars record the
        # MNE version and, for stage 5, the source FIF provenance.
        if stage_name in _FIGURE_STAGE_DIRS:
            paths.extend(
                path for path in stage_dir.rglob("*")
                if path.is_file() and ".pending." not in path.name and (
                    path.suffix.lower() in REPORT_FIGURE_SUFFIXES
                    or path.name.lower().endswith(".png.json")
                )
            )
        if stage_name == "18-kit_inverse_solution":
            paths.extend(stage_dir.rglob("*_inverse.json"))  # the report lists their figures
        if stage_name == "22-kit_cluster_stats":
            paths.extend(stage_dir.rglob("clusters.json"))  # cluster tables shown in the report
        if stage_name == "20-kit_dipole_fit":
            paths.extend(stage_dir.rglob("*_desc-dipole.json"))  # captions and explained variance
        if stage_name == "12-kit_sleep_spectra":
            paths.extend(stage_dir.rglob("*_desc-spectra.json"))
        if stage_name == "11-kit_time_frequency":
            paths.extend(stage_dir.rglob("*_desc-timefrequency.json"))
        if stage_name in ("10-kit_evoked_response_single_channel", "epochs_evoked"):
            paths.extend(stage_dir.rglob("*_desc-evk_raw_ave.json"))   # peaks and figure paths shown in the report
        if stage_name == "7-kit_detect_bad_channels":
            # The report shows the review outcome and the flagged-channel
            # metrics of every recording; a review can change without any
            # figure changing (--no-plots), so hash the records themselves.
            paths.extend(stage_dir.rglob("*_desc-badchannels.json"))
            paths.extend(stage_dir.rglob("*_desc-badchannels_metrics.tsv"))
        if stage_name == "8-kit_ica":
            paths.extend(stage_dir.rglob("*_desc-ica.json"))
            paths.extend(stage_dir.rglob("*_desc-ica_scores.tsv"))
        if stage_name in ("5-kit_fif_plot_headshape_sensor_alignment",
                          "2-a-kit_fif_plot_headshape_sensor_alignment"):
            audit = stage_dir / "alignment_summary.csv"
            if audit.is_file():
                with audit.open("r", encoding="utf-8-sig", newline="") as handle:
                    for row in csv.DictReader(handle):
                        source = row.get("input_fif")
                        if source:
                            paths.append(local_data_path(source))
        if stage_name == "14-freesurfer_qc":
            # Verdicts and flags live in the per-subject records.
            paths.extend(stage_dir.rglob("*_desc-reconqc.json"))
        if stage_name in ("15-kit_mri_coreg", "7-kit_mri_coreg"):
            audit = stage_dir / "coreg_summary.csv"
            if audit.is_file():
                with audit.open("r", encoding="utf-8-sig", newline="") as handle:
                    for row in csv.DictReader(handle):
                        transform = row.get("trans_fif")
                        if transform:
                            paths.append(local_data_path(transform))
                        snapshot = row.get("config_snapshot")
                        if snapshot:
                            snapshot_path = local_data_path(snapshot)
                            if not snapshot_path.is_file():  # moved into configs/ on 2026-10-07
                                moved = snapshot_path.parent / "configs" / snapshot_path.name
                                if moved.is_file():
                                    snapshot_path = moved
                            paths.append(snapshot_path)
                        provenance = row.get("trans_provenance")
                        if not provenance:
                            continue
                        sidecar = local_data_path(provenance)
                        paths.append(sidecar)
                        try:
                            saved = json.loads(sidecar.read_text(encoding="utf-8"))
                            inputs = saved.get("inputs", {})
                            identities = [
                                saved.get("transform"), inputs.get("inst_fif"),
                                inputs.get("mri_image"), inputs.get("head_surface"),
                                inputs.get("recon_done"),
                                *(inputs.get("source_t1w") or []),
                            ]
                            paths.extend(
                                local_data_path(item["path"])
                                for item in identities
                                if isinstance(item, Mapping) and item.get("path")
                            )
                        except (OSError, ValueError, TypeError, AttributeError):
                            pass
    return sorted(set(paths))


def fingerprint(bids_root: Path, config_path: Path) -> str:
    """Hash templates and report data, including figure inventory changes."""
    digest = hashlib.sha256()
    for path in report_inputs(bids_root, config_path):
        digest.update(str(path).encode("utf-8"))
        digest.update(b"\0")
        try:
            stat = path.stat()
            if path.suffix.lower() in REPORT_LARGE_SUFFIXES:
                # Large plots are immutable render inputs in normal use. Size
                # and nanosecond mtime detect replacement without rereading
                # every image on each two-second watch poll.
                digest.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode("ascii"))
            else:
                with path.open("rb") as handle:
                    while chunk := handle.read(1024 * 1024):
                        digest.update(chunk)
        except FileNotFoundError:
            digest.update(b"<missing>")
        digest.update(b"\0")
    return digest.hexdigest()


def has_expected_outputs(workspace: Path, formats: Iterable[str]) -> bool:
    return all(
        (Path(workspace) / "_output" / f"report.{fmt}").is_file()
        for fmt in formats
    )


def stamp_path(workspace: Path) -> Path:
    return Path(workspace) / STATE_DIR / STAMP_NAME


def read_stamp(workspace: Path) -> Mapping | None:
    try:
        stamp = json.loads(stamp_path(workspace).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return stamp if isinstance(stamp, Mapping) else None


def is_fresh(
    workspace: Path, config_path: Path, formats: Iterable[str], current: str,
) -> bool:
    """True when the published outputs were rendered from ``current``.

    The stamp records the formats that were *requested* (``formats``) and the
    ones that were actually *rendered* (``rendered``). The report is fresh when the inputs and the requested
    formats are unchanged and every rendered output is still there: a format
    that failed is retried when the inputs next change, not after every
    stage.
    """
    formats = sorted(formats)
    stamp = read_stamp(workspace)
    if stamp is None:
        return False
    stamped_formats = stamp.get("formats")
    if not isinstance(stamped_formats, list):
        return False
    rendered = stamp.get("rendered")
    if not isinstance(rendered, list) or not rendered:
        rendered = stamped_formats
    if not has_expected_outputs(workspace, rendered):
        return False
    return (
        stamp.get("fingerprint") == current
        and stamp.get("config_path") == str(config_path)
        and sorted(stamped_formats) == formats
    )


def write_stamp(
    workspace: Path, config_path: Path, formats: Iterable[str], current: str,
    *, rendered_by: str | None = None, rendered: Iterable[str] | None = None,
) -> None:
    """Record that the published report reflects ``current`` (atomic replace).

    ``formats`` are the requested formats, ``rendered`` the ones that exist
    in ``_output`` (defaults to the requested ones that are present).
    """
    formats = sorted(formats)
    if rendered is None:
        rendered = [fmt for fmt in formats if (Path(workspace) / "_output" / f"report.{fmt}").is_file()]
    rendered = sorted(rendered)
    stamp = {
        "fingerprint": current,
        "config_path": str(config_path),
        "formats": formats,
        "rendered": rendered,
        "missing": [fmt for fmt in formats if fmt not in rendered],
        "rendered_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if rendered_by:
        stamp["rendered_by"] = rendered_by
    workspace = Path(workspace)
    target = stamp_path(workspace)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f"{STAMP_NAME}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")
        # retried replace: a short Box/antivirus lock on the stamp must not make
        # every later stage render the report again
        last: OSError | None = None
        for attempt in range(6):
            try:
                os.replace(temporary, target)
                last = None
                break
            except PermissionError as exc:
                last = exc
                time.sleep(0.5 * (attempt + 1))
        if last is not None:
            raise last
    finally:
        temporary.unlink(missing_ok=True)
