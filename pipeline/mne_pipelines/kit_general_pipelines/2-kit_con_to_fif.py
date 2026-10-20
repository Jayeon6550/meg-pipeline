# kit2fiff_from_config.py
# Convert KIT .con to .fif using a YAML config (generic across datasets).
# Output root: <BIDS_ROOT>/derivatives/<script_name>/   (e.g. derivatives/2-kit_con_to_fif/)
#
# Per-CON MRK pairing policy (utilities.pair_mrks_per_con):
#   1. scans.tsv first. When sub-XX[/ses-YY]/sub-XX[_ses-YY]_scans.tsv has the
#      columns marker_before and marker_after, every CON of that session takes
#      the marker files it lists (one or two). A CON absent from the table, or
#      listing a file that does not exist, is an error row (no conversion):
#      the table is the declaration of record and is never completed by guessing.
#      This is how a marker measurement shared by several recordings (mrk,
#      task A, task B, mrk) is expressed. --write-scans-draft writes a draft
#      table per subject/session under the derivatives from the chain rule and
#      the CON header times, to review and copy next to the data.
#   2. Otherwise the chain:
#      - CONs sorted by (run, split, acq); numeric, missing -> 0.
#      - MRKs sorted by acquisition number (acq-XX).
#      - With n_con CON files and n_mrk MRK files:
#          * Ideal case (n_mrk == n_con + 1): CON[i] uses [mrk[i], mrk[i+1]].
#            No warning is emitted.
#          * Otherwise: best-effort pairing, with a warning recorded per CON in
#            the summary CSV:
#              - if (i < n_mrk - 1):   CON[i] <- [mrk[i], mrk[i+1]]
#              - elif n_mrk >= 1:      CON[i] <- [mrk[n_mrk - 1]]   (only the last MRK)
#              - else:                 no MRK -> CON skipped, status='skipped'
#            Examples (warning emitted):
#              n_con=2, n_mrk=2  -> CON[0] <- [mrk[0], mrk[1]], CON[1] <- [mrk[1]]
#              n_con=N, n_mrk=1  -> every CON uses [mrk[0]]
#   The mrk_pairing column of the summary names the source and the counts.
#
# Parallelism:
#   - Subject-level parallelism via joblib (loky backend). Controlled by
#     `kit2fiff.n_jobs` in the YAML config:
#         n_jobs: 1   -> serial (default; current behavior)
#         n_jobs: -1  -> all logical CPUs
#         n_jobs: -2  -> all logical CPUs minus 1
#         n_jobs: N   -> exactly N workers
#     When n_jobs != 1, OMP/MKL/OpenBLAS thread counts are capped at 1 to
#     avoid CPU oversubscription (one BLAS thread per worker).
#   - The summary CSV and the Quarto report are written once in the parent
#     process after all subjects have completed.
#
# Dataset contracts & robustness:
#   - HSP/ELP do NOT have task in name -> never filter by task/run; use per-session
#     if present else subject-level.
#   - Apply the same HSP/ELP to all .con in that subject/session.
#   - MRK filenames: sub-*_ses-*_task-rest_acq-*_space-ALS_markers.mrk
#     -> do not filter by task/run.
#   - Handles missing run/split (treated as 0) and short MRK lists with warnings.
#
# Logging:
#   - Root CSV: <BIDS_ROOT>/derivatives/<script_name>/kit2fiff_summary.csv
#   - Per-subject log (append): <BIDS_ROOT>/derivatives/<script_name>/sub-<ID>/kit2fiff_log.txt
#   - Each row includes: timestamp, subject/session/run/split, .con, MRK(s), HSP,
#     ELP(edited), .fif out, status, error, warning, coreg_info.

import argparse
import os
import runpy
from pathlib import Path
from datetime import datetime
import yaml
import pandas as pd
import mne
from mne_bids import find_matching_paths, get_entity_vals

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    merge_summary_rows,
    KIT2FIFF_SUMMARY_KEY,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    get_kit2fiff_coreg_mode,
    pair_mrks_per_con,
    read_scans_marker_pairs,
    write_scans_drafts_for_subject,
)
from pipeline.mne_pipelines.kit_general_pipelines.coreg_optimization import (
    optimize_coregistration,
    plot_coregistration,
)
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import (
    render_pipeline_report,
)

DESC_TAG = "rawkit"  # desc-rawkit in output filenames


# -------------------------------
# Helpers
# -------------------------------
def _safe_int(x, default=0):
    try:
        if x is None:
            return default
        return int(str(x))
    except Exception:
        return default


def write_edited_points(points_path: Path, out_dir: Path) -> Path:
    """
    Reads a headshape 'points' file, drops last 3 columns, writes an edited copy.
    Assumes first 3 lines are header comments (KIT convention).
    Returns the path to the edited file.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / (points_path.stem + "_edited.txt")

    df = pd.read_csv(points_path, sep=r"\s+", skiprows=3, header=None, engine="python")
    if df.shape[1] >= 6:
        df = df.drop(df.columns[[3, 4, 5]], axis=1)
    df.to_csv(out_path, sep=" ", index=False, header=False)
    return out_path


def resolve_hsp_elp_for_scope(bids_root: str, sub: str, ses):
    """
    Return (hsp_path, points_path) for (subject, [optional session]).
    NEVER filter HSP/ELP by task/run.
      1) Try subject + this session (if ses provided),
      2) Else fallback to subject-level.
    """
    def select_one(acquisition):
        matches = find_matching_paths(
            bids_root,
            datatypes=C.DATATYPE,
            subjects=sub,
            acquisitions=acquisition,
            extensions=tuple(C.HEADSHAPE_EXTENSIONS),
        ) or []
        scoped = [
            match for match in matches
            if match.entities.get("session") == ses
        ]
        if not scoped and ses is not None:
            # Only a genuinely subject-level file is safe as a fallback. A
            # different session's digitization must never be borrowed.
            scoped = [
                match for match in matches
                if match.entities.get("session") is None
            ]
        if len(scoped) > 1:
            names = ", ".join(str(match.fpath) for match in scoped)
            raise ValueError(
                f"Ambiguous {acquisition} digitizer files for sub-{sub}, "
                f"ses-{ses}: {names}"
            )
        return Path(scoped[0].fpath) if scoped else None

    return (
        select_one(C.ACQ_LABEL_DIGITIZER_HEAD),
        select_one(C.ACQ_LABEL_DIGITIZER_POINTS),
    )


def _ts():
    return datetime.now().isoformat(timespec="seconds")


def _append_subject_log(sub_log_path: Path, lines):
    sub_log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sub_log_path, "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln.rstrip() + "\n")


def _coreg_plot_path(run_deriv: Path, entities: dict, desc: str = "coreg") -> Path:
    """
    Build a coregistration PNG path from BIDS entities and a desc tag.

    build_fif_output_name_from_entities always appends '_raw.fif'; we strip
    that so the plot is named '..._desc-<desc>.png' rather than
    '..._desc-<desc>_raw.fif.png'.

    The script saves two distinct PNGs when the optimizer dropped a coil:
      desc="coreg"     -> the chosen ('after drop') fit with the dropped coil
                         shown in red.
      desc="coregAll"  -> the all-coils ('before drop') fit with all 5 coils
                         shown in green (no drops applied).
    For KEEP-ALL decisions only the "coreg" plot is saved (they would be
    identical).
    """
    fif_name = build_fif_output_name_from_entities(entities, desc)
    if fif_name.endswith("_raw.fif"):
        fif_name = fif_name[: -len("_raw.fif")]
    return run_deriv / (fif_name + ".png")


# -------------------------------
# Per-subject worker (parallelizable)
# -------------------------------
def _process_subject(
    sub: str,
    bids_root: str,
    deriv_root_str: str,
    selection: BidsSelection,
    kit2fiff_kwargs: dict,
    coreg_kwargs: dict,
    write_scans_draft: bool = False,
) -> list:
    """
    Process one subject end-to-end.

    Safe to call from a joblib worker because it
      - re-runs BIDS searches inside the worker (no BIDSPath pickling),
      - writes only to that subject's own derivative folder and log file,
      - holds its own edited-points cache (one entry per session per subject),
      - never touches the root summary CSV (the parent collates results).

    Returns
    -------
    list of dict
        Summary rows for every CON belonging to this subject. Each row has the
        same shape as the existing kit2fiff_summary.csv schema.
    """
    deriv_root = Path(deriv_root_str)
    prefix = f"[{sub}]"
    sub_summary_rows = []

    print("\n" + "=" * 70)
    print(f"{prefix} Subject: {sub}")
    print("=" * 70)

    # Find all CONs so excluding an early recording cannot shift MRK pairing.
    all_raw_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=sub,
        extensions=tuple(C.MEG_EXTENSIONS),
    ) or []
    if not any(selection.matches(path) for path in all_raw_matches):
        print(f"{prefix} No MEG files matching bids_selection.")
        return sub_summary_rows

    # Marker task/acquisition labels may differ from their CON labels.
    mrk_matches = find_matching_paths(
        bids_root,
        datatypes=C.DATATYPE,
        subjects=sub,
        extensions=tuple(C.HEAD_POSITION_INDICATOR_EXTENSIONS),
    ) or []
    if not mrk_matches:
        print(f"{prefix} Missing MRK files; recording skipped rows for each CON.")

    # Per-CON MRK pairing: scans.tsv (marker_before / marker_after) first, else the chain
    sessions = {match.entities.get("session") for match in all_raw_matches}
    scans_pairs = {ses: read_scans_marker_pairs(bids_root, sub, ses) for ses in sessions}
    for ses, table in scans_pairs.items():
        if table is not None:
            print(f"{prefix}   MRK pairing from {table['path'].name}: {len(table['pairs'])} recordings, "
                  f"{len(table['errors'])} with errors")
    pairing_records = pair_mrks_per_con(all_raw_matches, mrk_matches, selection, scans_pairs)
    cons_sorted = [record["con"] for record in pairing_records]
    per_con_mrks = [record["mrks"] for record in pairing_records]
    per_con_warnings = [record["warning"] for record in pairing_records]
    per_con_errors = [record["error"] for record in pairing_records]
    per_con_pairing = [record["pairing"] for record in pairing_records]
    if any(per_con_errors):
        print(f"{prefix}   MRK pairing: scans.tsv errors for some recordings; they are recorded as error rows.")
    elif any(per_con_warnings):
        print(f"{prefix}   MRK pairing: non-ideal for some selected recordings; "
              "warnings will be recorded per CON in the summary CSV.")
    else:
        print(f"{prefix}   MRK pairing: ideal for {len(cons_sorted)} selected CON files.")
    if write_scans_draft:
        for draft in write_scans_drafts_for_subject(deriv_root, sub, bids_root, all_raw_matches, mrk_matches, scans_pairs):
            print(f"{prefix}   scans.tsv draft: {draft}")

    sub_deriv_root = deriv_root / f"sub-{sub}"
    sub_deriv_root.mkdir(parents=True, exist_ok=True)
    sub_log = sub_deriv_root / "kit2fiff_log.txt"

    # Per-subject ELP cache (one entry per (session, points_path) pair)
    edited_points_cache: dict = {}

    for raw_match, mrk_for_con, mrk_warning, mrk_error, mrk_pairing in zip(
        cons_sorted, per_con_mrks, per_con_warnings, per_con_errors, per_con_pairing
    ):
        entities = raw_match.entities
        con_file = Path(raw_match.fpath)
        ses = entities.get("session")

        # Session subdir (if present)
        run_deriv = sub_deriv_root
        if ses:
            run_deriv = run_deriv / f"ses-{ses}"
            run_deriv.mkdir(parents=True, exist_ok=True)

        # Default-empty coregistration audit fields for early-return rows
        # so the resulting CSV has a consistent schema across all statuses.
        _EMPTY_COREG = {
            "coreg_decision": "",
            "coreg_dropped": "",
            "coreg_all_rms_mm": "",
            "coreg_chosen_rms_mm": "",
            "coreg_improvement_mm": "",
            "coreg_improvement_rel": "",
            "coreg_plot": "",
            "coreg_plot_all": "",
        }

        # No MRK for this CON (scans.tsv error, or none to chain) -> log the row and move on.
        if not mrk_for_con:
            if mrk_error:
                print(f"{prefix}   {con_file.name}: {mrk_error}")
            else:
                print(f"{prefix}   No MRK available for {con_file.name}; skipping.")
            sub_summary_rows.append({
                "timestamp": _ts(),
                "subject": sub,
                "session": ses or "",
                "run": _safe_int(entities.get("run"), 0),
                "split": _safe_int(entities.get("split"), 0),
                "con_path": str(con_file),
                "mrk_paths": "",
                "mrk_pairing": mrk_pairing,
                "hsp_path": "",
                "elp_points_edited": "",
                "fif_out": "",
                "status": "error" if mrk_error else "skipped",
                "error": mrk_error or "no_mrk",
                "warning": mrk_warning,
                **_EMPTY_COREG,
                "coreg_info": "",
            })
            continue

        # HSP/ELP per (subject, session)
        try:
            hsp_path, points_path = resolve_hsp_elp_for_scope(bids_root, sub, ses)
            digitizer_error = "missing_hsp_or_elp"
        except ValueError as exc:
            hsp_path, points_path = None, None
            digitizer_error = f"ambiguous_hsp_or_elp: {exc}"
        if not hsp_path or not points_path:
            print(f"{prefix}   {digitizer_error} for {con_file}; skipping.")
            sub_summary_rows.append({
                "timestamp": _ts(),
                "subject": sub,
                "session": ses or "",
                "run": _safe_int(entities.get("run"), 0),
                "split": _safe_int(entities.get("split"), 0),
                "con_path": str(con_file),
                "mrk_paths": ";".join(str(p) for p in mrk_for_con),
                "mrk_pairing": mrk_pairing,
                "hsp_path": str(hsp_path) if hsp_path else "",
                "elp_points_edited": "",
                "fif_out": "",
                "status": "error" if digitizer_error.startswith("ambiguous_") else "skipped",
                "error": digitizer_error,
                "warning": mrk_warning,
                **_EMPTY_COREG,
                "coreg_info": "",
            })
            continue

        # Make or reuse edited points (drop last 3 columns)
        cache_key = (sub, ses if ses else None, str(points_path))
        if cache_key in edited_points_cache:
            edited_points_path = edited_points_cache[cache_key]
        else:
            try:
                edited_points_path = write_edited_points(points_path, run_deriv)
                edited_points_cache[cache_key] = edited_points_path
                print(f"{prefix}   Edited points saved: {edited_points_path}")
            except Exception as e:
                print(f"{prefix}   Failed to create edited points for {con_file}: {e}")
                sub_summary_rows.append({
                    "timestamp": _ts(),
                    "subject": sub,
                    "session": ses or "",
                    "run": _safe_int(entities.get("run"), 0),
                    "split": _safe_int(entities.get("split"), 0),
                    "con_path": str(con_file),
                    "mrk_paths": ";".join(str(p) for p in mrk_for_con),
                    "mrk_pairing": mrk_pairing,
                    "hsp_path": str(hsp_path),
                    "elp_points_edited": "",
                    "fif_out": "",
                    "status": "error",
                    "error": f"edit_points_failed: {e}",
                    "warning": mrk_warning,
                    **_EMPTY_COREG,
                    "coreg_info": "",
                })
                continue

        # Convert
        status = "success"
        err_msg = ""
        out_path = None
        params_log = ""
        best_trans = None
        # Structured coregistration audit fields (default = blank when the
        # optimizer didn't run or didn't reach the point of producing metrics).
        coreg_decision = ""
        coreg_dropped = ""
        coreg_all_rms_mm = ""
        coreg_chosen_rms_mm = ""
        coreg_improvement_mm = ""
        coreg_improvement_rel = ""
        coreg_plot = ""          # the "chosen" / after-drop view (always set on success)
        coreg_plot_all = ""      # the "all coils" / before-drop view (only when a drop happened)
        coreg_warning = ""
        optimization_complete = False
        try:
            print(f"\n{prefix}   --- Converting ---")
            print(f"{prefix}   CON: {con_file}")
            print(f"{prefix}   HSP: {hsp_path}")
            print(f"{prefix}   ELP: {edited_points_path}")
            print(f"{prefix}   MRK: {mrk_for_con} [{mrk_pairing}]")
            if mrk_warning:
                print(f"{prefix}   WARNING: {mrk_warning}")

            # --- Coregistration optimization ---
            print(f"{prefix}   Running coregistration optimization...")
            try:
                best_trans, dropped_coils, metrics, points_data = optimize_coregistration(
                    mrk_paths=[str(p) for p in mrk_for_con],
                    elp_path=str(edited_points_path),
                    hsp_path=str(hsp_path),
                    **coreg_kwargs,
                )
                # The chosen attempt is annotated with chosen=True and carries a
                # 'decision' string explaining the pick (kept-all vs drop-X).
                best_metric = next(m for m in metrics if m.get("chosen"))
                # The "all coils" attempt is always metrics[0] (added first).
                all_rms = metrics[0]["rms_error"]
                chosen_rms = best_metric["rms_error"]
                improvement_abs = all_rms - chosen_rms
                improvement_rel = (improvement_abs / all_rms) if all_rms > 0 else 0.0

                coreg_decision = "KEEP-ALL" if not dropped_coils else "DROP"
                coreg_dropped = str(list(dropped_coils)) if dropped_coils else "[]"
                coreg_all_rms_mm = round(all_rms * 1000.0, 3)
                coreg_chosen_rms_mm = round(chosen_rms * 1000.0, 3)
                coreg_improvement_mm = round(improvement_abs * 1000.0, 3)
                coreg_improvement_rel = round(improvement_rel, 4)

                label = "kept-all" if not dropped_coils else f"drop-{dropped_coils}"
                params_log = (
                    f"Opt: {label}, "
                    f"rms={chosen_rms * 1000:.2f}mm | "
                    f"{best_metric.get('decision', '')}"
                )
                print(f"{prefix}     {params_log}")
                optimization_complete = True

                # "Chosen" (after-drop) plot -- always saved.
                # Dropped coils appear in red; kept coils in green.
                plot_out_path = _coreg_plot_path(run_deriv, entities, desc="coreg")
                plot_coregistration(points_data, best_trans, str(plot_out_path), show=False)
                coreg_plot = str(plot_out_path)
                print(f"{prefix}     Saved coreg plot (chosen): {plot_out_path}")

                # "All coils" (before-drop) plot -- only when a coil was actually
                # dropped, so the user can visually compare the fit before vs.
                # after the policy intervened.
                # metrics[0] is always the 'all coils' attempt (appended first).
                if dropped_coils:
                    all_trans = metrics[0]["trans"]
                    points_all = dict(points_data)
                    points_all["bad_idx"] = []  # plot all 5 markers as green
                    plot_out_path_all = _coreg_plot_path(
                        run_deriv, entities, desc="coregAll"
                    )
                    plot_coregistration(
                        points_all,
                        all_trans,
                        str(plot_out_path_all),
                        show=False,
                    )
                    coreg_plot_all = str(plot_out_path_all)
                    print(
                        f"{prefix}     Saved coreg plot (all coils, "
                        f"before drop): {plot_out_path_all}"
                    )

            except Exception as e_opt:
                operation = "plotting" if optimization_complete else "optimization"
                print(f"{prefix}     Coreg {operation} failed: {e_opt}")
                import traceback
                traceback.print_exc()
                coreg_plot = ""
                coreg_plot_all = ""
                if optimization_complete:
                    # A visualization failure must not throw away the valid
                    # transform already selected by the optimizer.
                    coreg_warning = (
                        f"coreg_plot_failed: {type(e_opt).__name__}: {e_opt}"
                    )
                else:
                    best_trans = None
                    params_log = "Opt: Failed"
                    coreg_decision = "FAILED"
                    coreg_warning = (
                        f"coreg_optimization_failed_using_mne_default_fit: "
                        f"{type(e_opt).__name__}: {e_opt}"
                    )
                    # Fallback: read_raw_kit will compute its own trans below.

            raw = mne.io.read_raw_kit(
                input_fname=str(con_file),
                mrk=[str(p) for p in mrk_for_con],
                elp=str(edited_points_path),
                hsp=str(hsp_path),
                preload=False,
                verbose=False,
                **kit2fiff_kwargs,
            )

            if best_trans is not None:
                raw.info["dev_head_t"] = mne.transforms.Transform(
                    "meg", "head", best_trans
                )

            out_name = build_fif_output_name_from_entities(entities, DESC_TAG)
            out_path = run_deriv / out_name
            raw.save(str(out_path), overwrite=True)
            raw.close()
            print(f"{prefix}   Saved FIFF: {out_path}")
        except Exception as e:
            status = "error"
            err_msg = str(e)
            print(f"{prefix}   Error writing FIFF for {con_file}: {e}")

        row = {
            "timestamp": _ts(),
            "subject": sub,
            "session": ses or "",
            "run": _safe_int(entities.get("run"), 0),
            "split": _safe_int(entities.get("split"), 0),
            "con_path": str(con_file),
            "mrk_paths": ";".join(str(p) for p in mrk_for_con),
            "mrk_pairing": mrk_pairing,
            "hsp_path": str(hsp_path),
            "elp_points_edited": str(edited_points_path),
            "fif_out": str(out_path) if out_path else "",
            "status": status,
            "error": err_msg,
            "warning": " | ".join(part for part in (mrk_warning, coreg_warning) if part),
            # Structured coregistration audit fields (filterable in the CSV):
            "coreg_decision": coreg_decision,                  # "DROP" | "KEEP-ALL" | "FAILED" | ""
            "coreg_dropped": coreg_dropped,                    # e.g. "[2]" or "[]"
            "coreg_all_rms_mm": coreg_all_rms_mm,              # RMS using all coils
            "coreg_chosen_rms_mm": coreg_chosen_rms_mm,        # RMS of the chosen attempt
            "coreg_improvement_mm": coreg_improvement_mm,      # (all - chosen) in mm; 0 when kept-all
            "coreg_improvement_rel": coreg_improvement_rel,    # fractional improvement
            "coreg_plot": coreg_plot,                          # path to the saved 'chosen' coreg PNG (after-drop view)
            "coreg_plot_all": coreg_plot_all,                  # path to the 'all coils' PNG (before-drop view); empty when KEEP-ALL
            "coreg_info": params_log if status == "success" else "",  # human-readable decision
        }
        sub_summary_rows.append(row)

        log_lines = [
            f"[{row['timestamp']}] subject={row['subject']} session={row['session']} "
            f"run={row['run']} split={row['split']}",
            f"  CON : {row['con_path']}",
            f"  MRK : {row['mrk_paths']} [{row.get('mrk_pairing', '')}]",
            f"  HSP : {row['hsp_path']}",
            f"  ELP*: {row['elp_points_edited']}  (*edited points)",
            f"  OUT : {row['fif_out']}",
            f"  STATUS: {row['status']}"
            f"{'  ERR: ' + row['error'] if row['error'] else ''}",
        ]
        if row["warning"]:
            log_lines.append(f"  WARN: {row['warning']}")
        # Dedicated COREG line: makes "which coils were dropped" trivially greppable
        # in per-subject logs without parsing the free-form coreg_info string.
        if row["coreg_decision"]:
            if row["coreg_decision"] == "FAILED":
                log_lines.append(
                    "  COREG: optimization FAILED -- read_raw_kit's default "
                    "5-coil fit was used (no dropping evaluated)"
                )
            else:
                rel_pct = (
                    f"{row['coreg_improvement_rel'] * 100:.1f}%"
                    if isinstance(row["coreg_improvement_rel"], (int, float))
                    else "?"
                )
                log_lines.append(
                    f"  COREG: {row['coreg_decision']}  dropped={row['coreg_dropped']}  "
                    f"all_rms={row['coreg_all_rms_mm']}mm  "
                    f"chosen_rms={row['coreg_chosen_rms_mm']}mm  "
                    f"improvement={row['coreg_improvement_mm']}mm ({rel_pct})"
                )
        if row["coreg_plot"]:
            log_lines.append(f"  COREG_PLOT: {row['coreg_plot']}")
        if row["coreg_plot_all"]:
            log_lines.append(
                f"  COREG_PLOT_ALL: {row['coreg_plot_all']} "
                "(all 5 coils, before-drop view)"
            )
        log_lines.append("")
        _append_subject_log(sub_log, log_lines)

    return sub_summary_rows


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Create FIFF files from KIT data for a BIDS MEG dataset using a YAML config."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="pipeline_config_files/config_template.yml",
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help=(
            "In manual mode, reopen the GUI and replace existing outputs. "
            "Automatic mode already overwrites its outputs."
        ),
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

    with open(config_path, "r") as f:
        CFG = yaml.safe_load(f) or {}
    print(f"Loaded config from: {config_path.resolve()}")

    # Keep this established entry point usable for both workflows. A manual
    # config delegates to the GUI implementation while preserving argv, so
    # callers can continue invoking 2-kit_con_to_fif.py for stage 2.
    if get_kit2fiff_coreg_mode(CFG) == "manual":
        manual_script = Path(__file__).with_name("2-kit_con_to_fif_manual.py")
        print(
            "kit2fiff.coreg.mode=manual; dispatching stage 2 to "
            f"{manual_script.name}"
        )
        runpy.run_path(str(manual_script), run_name="__main__")
        return

    # Resolve dataset root
    proj_cfg = CFG.get("project", {}) or {}
    root_override = proj_cfg.get("root_override")
    if root_override:
        root = Path(root_override).expanduser()
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = config_path.resolve().parent / root
    root = root.resolve()

    project_name = proj_cfg["name"]
    bids_root = str(root / project_name)
    print(f"Resolved BIDS root: {bids_root}")

    # Subjects: empty include => ALL
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []
    exclude = set(sub_cfg.get("exclude") or [])

    all_subjects = get_entity_vals(bids_root, entity_key="subject")
    subjects = sorted(s for s in (include or all_subjects) if s not in exclude)

    # Optional BIDS selections
    selection = BidsSelection.from_config(CFG)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    # KIT-to-FIF stim parameters + parallelism knob
    kit2fiff_cfg = CFG.get("kit2fiff", {}) or {}
    kit2fiff_kwargs = {}
    for key in ("stim", "slope", "stimthresh", "stim_code"):
        if key in kit2fiff_cfg:
            kit2fiff_kwargs[key] = kit2fiff_cfg[key]
    if kit2fiff_kwargs:
        print(f"Stim parameters from config: {kit2fiff_kwargs}")
    else:
        print("No stim parameters specified in config; using MNE defaults")

    try:
        n_jobs = int(kit2fiff_cfg.get("n_jobs", 1))
    except (TypeError, ValueError):
        print(f"[parallel] invalid kit2fiff.n_jobs value "
              f"({kit2fiff_cfg.get('n_jobs')!r}); falling back to 1.")
        n_jobs = 1

    # Coregistration drop-policy thresholds (kit2fiff.coreg.*).
    # The optimizer only prefers a 'drop-one' fit over 'all coils' when BOTH:
    #   improvement_abs  >= min_improvement_abs_mm   (in mm)
    #   improvement_rel  >= min_improvement_rel      (fraction 0..1)
    # Defaults: 2 mm absolute, 50% relative -- conservative; keeps "all" when
    # the fit is already clean and only drops on clear outliers.
    coreg_cfg = (kit2fiff_cfg.get("coreg") or {})
    try:
        _abs_mm = float(coreg_cfg.get("min_improvement_abs_mm", 2.0))
    except (TypeError, ValueError):
        print(f"[coreg] invalid kit2fiff.coreg.min_improvement_abs_mm "
              f"({coreg_cfg.get('min_improvement_abs_mm')!r}); using 2.0 mm.")
        _abs_mm = 2.0
    try:
        _rel = float(coreg_cfg.get("min_improvement_rel", 0.5))
    except (TypeError, ValueError):
        print(f"[coreg] invalid kit2fiff.coreg.min_improvement_rel "
              f"({coreg_cfg.get('min_improvement_rel')!r}); using 0.5.")
        _rel = 0.5
    coreg_kwargs = {
        "min_improvement_abs": _abs_mm / 1000.0,  # convert mm -> m for the optimizer
        "min_improvement_rel": _rel,
    }
    print(
        f"[coreg] drop policy: min_improvement_abs={_abs_mm:.2f}mm, "
        f"min_improvement_rel={_rel*100:.1f}%"
    )

    # Output root mirrors this script's filename
    script_name = Path(__file__).stem
    DERIV_ROOT = Path(bids_root) / "derivatives" / script_name
    DERIV_ROOT.mkdir(parents=True, exist_ok=True)

    # Save a timestamped copy of the YAML config for provenance
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(DERIV_ROOT) / f"config_{timestamp_str}.yml"
    with open(config_save_path, "w") as f:
        yaml.dump(CFG, f, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    # --------- Parallel / serial dispatch ---------
    worker_args = (
        bids_root, str(DERIV_ROOT),
        selection,
        kit2fiff_kwargs, coreg_kwargs, bool(args.write_scans_draft),
    )

    if n_jobs == 1:
        print(f"[parallel] running serially (n_jobs=1).")
        results = [
            _process_subject(sub, *worker_args)
            for sub in subjects
        ]
    else:
        # Cap BLAS threading to avoid CPU oversubscription:
        # outer parallelism = n_jobs workers, each with a 1-thread BLAS.
        for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                   "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
                   "VECLIB_MAXIMUM_THREADS"):
            os.environ.setdefault(_v, "1")
        os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")

        try:
            from joblib import Parallel, delayed, cpu_count
        except ImportError as e:
            raise ImportError(
                "joblib is required for kit2fiff.n_jobs != 1; "
                "install it with `pip install joblib`. "
                f"(import error: {e})"
            )

        effective_jobs = cpu_count() if n_jobs in (-1,) else n_jobs
        print(f"[parallel] running with n_jobs={n_jobs} "
              f"(effective workers ~ {effective_jobs}; "
              f"machine has {cpu_count()} logical CPUs).")
        results = Parallel(n_jobs=n_jobs, backend="loky", verbose=10)(
            delayed(_process_subject)(sub, *worker_args)
            for sub in subjects
        )

    # Flatten per-subject row lists into the root summary
    summary_rows = [row for sub_rows in (results or []) for row in (sub_rows or [])]

    # Root summary CSV: the recordings converted now replace their previous
    # rows, the others keep theirs (every later stage only accepts FIFs listed
    # here, so a subject-by-subject run must not drop the rest of the cohort).
    summary_csv = DERIV_ROOT / "kit2fiff_summary.csv"
    for row in summary_rows:
        row["mne_version"] = mne.__version__
    default_columns = [
        "timestamp", "subject", "session", "run", "split", "con_path",
        "mrk_paths", "mrk_pairing", "hsp_path", "elp_points_edited", "fif_out", "status",
        "error", "warning", "coreg_decision", "coreg_dropped",
        "coreg_all_rms_mm", "coreg_chosen_rms_mm", "coreg_improvement_mm",
        "coreg_improvement_rel", "coreg_plot", "coreg_plot_all", "coreg_info",
        "mne_version",
    ]
    columns = None if (summary_rows or summary_csv.is_file()) else default_columns
    merged = merge_summary_rows(
        summary_csv, summary_rows, KIT2FIFF_SUMMARY_KEY, columns,
    )
    print(f"\nWrote summary table: {summary_csv} ({len(merged)} rows, {len(summary_rows)} from this run)")

    # Re-render the Quarto pipeline report if enabled in the config.
    # Single render in the parent after all subjects have finished.
    try:
        render_pipeline_report(CFG, config_path, script_name)
    except Exception as e:
        print(f"[reports] aborting due to render failure: {e}")
        raise

    print("Done.")


if __name__ == "__main__":
    main()
