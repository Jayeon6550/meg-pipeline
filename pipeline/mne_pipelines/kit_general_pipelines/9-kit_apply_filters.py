# 9-kit_apply_filters.py
# Load the stage-2 FIF, apply the reviewed ICA, a line-notch (C.LINE_FREQUENCY and harmonics) and a band-pass,
# save to <BIDS_ROOT>/derivatives/9-kit_apply_filters with desc-filtered.
#
# Bad channels: when stage 7 (7-kit_detect_bad_channels.py) has audited the
# recording, its final bad-channel list is written into info['bads'] of the
# filtered FIF and recorded in the provenance sidecar and the summary, so
# epoching and the report inherit one list. Without a stage 7 record the
# FIF keeps whatever info['bads'] the stage-2 file carried.
# ICA: when stage 8 (8-kit_ica.py) has a reviewed solution, the excluded
# components are removed from the unfiltered data before the notch and
# band-pass (COGNESTIC: fit on filtered, apply to original), and the
# exclusions are recorded in the same sidecar and summary. Stage 10 only
# epochs FIFs listed as success/skipped in filter_summary.csv.

import argparse
import json
import os
from pathlib import Path
from datetime import datetime
import yaml
import pandas as pd
import numpy as np
import mne
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report

from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    config_copy_dir,
    BidsSelection,
    NYUAD_KIT_CONSTANTS as C,
    build_fif_output_name_from_entities,
    current_summary_output_paths,
    file_identity as _file_identity,
    same_identity,
    final_bad_channels_for_recording,
    final_ica_for_recording,
    read_ica_record,
    merge_summary_rows,
    parse_bids_entities_from_name,
    resolve_kit2fiff_derivative_root,
    RECORDING_KEY_COLUMNS,
)

DESC_TAG = "filtered"  # BIDS labels cannot contain underscores.

# -------------------------------
# Helpers
# -------------------------------
def _ts():
    return datetime.now().isoformat(timespec="seconds")

def _append_subject_log(sub_log_path: Path, lines: list[str]):
    sub_log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sub_log_path, "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln.rstrip() + "\n")

def _safe_float(x, default=None):
    try:
        return float(x)
    except Exception:
        return default

def _compute_harmonics(line_freq: float, sfreq: float) -> np.ndarray:
    if line_freq is None or line_freq <= 0:
        return np.array([])
    nyq = sfreq / 2.0
    # Ensure strictly below Nyquist (minus small epsilon to be safe against float errors/notch width)
    kmax = int((nyq - 1e-5) // line_freq)
    # Limit to at most 3 harmonics (fundamental + 2 harmonics, or just first 3 multiples)

    if kmax > 3:
        kmax = 3
    if kmax <= 0:
        return np.array([])
    return np.array([k * line_freq for k in range(1, kmax + 1)], dtype=float)


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Apply line-notch (C.LINE_FREQUENCY & harmonics) and band-pass to FIFFs created by kit2fiff."
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"),
        help="Path to YAML config (default: pipeline_config_files/config_template.yml)"
    )
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Overwrite existing filtered FIFF files."
    )
    args = parser.parse_args()

    cfg_path = Path(args.config).expanduser()
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with open(cfg_path, "r") as f:
        CFG = yaml.safe_load(f) or {}
    print(f"Loaded config from: {cfg_path.resolve()}")

    # Resolve dataset root
    proj_cfg = CFG.get("project", {}) or {}
    root_override = proj_cfg.get("root_override")
    if root_override:
        root = Path(os.path.expandvars(str(root_override))).expanduser()
        if not root.is_absolute():
            root = cfg_path.resolve().parent / root
    else:
        root_env = proj_cfg.get("root_env", "MEG_DATA")
        env_val = os.getenv(root_env)
        if not env_val:
            raise EnvironmentError(f"{root_env} is not set and project.root_override not provided.")
        root = Path(env_val).expanduser()
    if not root.is_absolute():
        root = cfg_path.resolve().parent / root
    root = root.resolve()

    project_name = proj_cfg["name"]
    bids_root = str(root / project_name)
    print(f"Resolved BIDS root: {bids_root}")

    # Subjects include/exclude
    sub_cfg = CFG.get("subjects", {}) or {}
    include = sub_cfg.get("include") or []   # [] -> ALL
    exclude = set(sub_cfg.get("exclude") or [])

    # Optional selection (sessions/tasks/runs/splits/processings)
    selection = BidsSelection.from_config(CFG)

    # Filtering parameters (with defaults)
    filt_cfg = CFG.get("filters", {}) or {}
    notch_cfg = filt_cfg.get("notch", {}) or {}
    bp_cfg    = filt_cfg.get("bandpass", {}) or {}

    notch_enabled = bool(notch_cfg.get("enabled", True))
    custom_notch_freqs = notch_cfg.get("freqs")  # optional list; otherwise compute harmonics from C.LINE_FREQUENCY
    # (optional) width/other kwargs can be added if you want:
    notch_kwargs = notch_cfg.get("kwargs", {}) or {}

    l_freq = _safe_float(bp_cfg.get("l_freq", 1.0), 1.0)
    h_freq = _safe_float(bp_cfg.get("h_freq", 40.0), 40.0)
    bp_kwargs = bp_cfg.get("kwargs", {}) or {}  # allow method='fir', phase, fir_window, etc.
    filter_settings = {
        "notch_enabled": notch_enabled,
        "notch_freqs": custom_notch_freqs,
        "notch_kwargs": notch_kwargs,
        "line_frequency": C.LINE_FREQUENCY,
        "bandpass_l_freq": l_freq,
        "bandpass_h_freq": h_freq,
        "bandpass_kwargs": bp_kwargs,
        "mne_version": mne.__version__,
    }

    # Inputs live in the automatic or manual step-2 tree selected by config.
    SRC_ROOT = resolve_kit2fiff_derivative_root(bids_root, CFG)
    if not SRC_ROOT.exists():
        raise FileNotFoundError(f"Source derivatives not found: {SRC_ROOT}")
    current_inputs = current_summary_output_paths(
        SRC_ROOT, "kit2fiff_summary.csv", "fif_out"
    )

    # Outputs go here
    script_name = Path(__file__).stem
    OUT_ROOT = Path(bids_root) / "derivatives" / script_name
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    # Save a copy of the config file with timestamp
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    config_save_path = config_copy_dir(OUT_ROOT) / f"config_{timestamp_str}.yml"
    with open(config_save_path, 'w') as f:
        yaml.dump(CFG, f, default_flow_style=False)
    print(f"Saved copy of config to: {config_save_path}")

    # Root summary
    summary_rows = []

    # List all candidate FIFFs per subject
    # Subject list = subdirs in kit2fiff unless include is specified
    subjects_all = sorted(p.name.replace("sub-", "") for p in SRC_ROOT.glob("sub-*") if p.is_dir())
    subjects = sorted(s for s in (include or subjects_all) if s not in exclude)
    subjects = selection.filter_subjects(subjects)
    print(f"Subjects to process ({len(subjects)}): {subjects}")

    for sub in subjects:
        print("\n" + "=" * 70)
        print(f"Subject: {sub}")
        print("=" * 70)

        sub_src = SRC_ROOT / f"sub-{sub}"
        if not sub_src.exists():
            print(f"No kit2fiff outputs for sub-{sub}; skipping.")
            continue

        # Find all .fif files recursively under this subject
        fif_files = sorted(
            path for path in sub_src.rglob("*.fif")
            if current_inputs is None or path.resolve() in current_inputs
        )
        if not fif_files:
            print(f"No FIFF files under {sub_src}; skipping.")
            continue

        # Per-subject log
        sub_out_root = OUT_ROOT / f"sub-{sub}"
        sub_log = sub_out_root / "filter_log.txt"

        for fif_path in fif_files:
            if fif_path.stem.rsplit("-", 1)[-1].isdigit():
                continue  # MNE loads split parts through the base FIF.
            ent = parse_bids_entities_from_name(fif_path)

            # Apply selectors from YAML if provided
            if not selection.matches(ent):
                continue

            # Determine output directory (mirror session structure if present)
            out_dir = sub_out_root
            if ent.get("session"):
                out_dir = out_dir / f"ses-{ent['session']}"
            out_dir.mkdir(parents=True, exist_ok=True)

            # Preserve recording entities and use a valid BIDS desc label.
            fname_out = build_fif_output_name_from_entities(ent, DESC_TAG)
            out_path = out_dir / fname_out
            provenance_path = out_path.with_suffix(out_path.suffix + ".json")

            # Bad channels decided by stage 7 for this recording (if any).
            stage_bads, bads_status, bads_record = final_bad_channels_for_recording(
                bids_root, ent, fif_path
            )
            if bads_status == "stale_input":
                print(
                    f"  WARNING: bad-channel record {bads_record} was computed from a "
                    "different version of this FIF; rerun 7-kit_detect_bad_channels. "
                    "Applying its list anyway."
                )
            elif bads_status == "pending_review":
                print(
                    "  WARNING: stage 7 has not been reviewed for this recording (review_status "
                    "'pending'); only human-provided bad channels are applied, automatic candidates "
                    "(if any) are not. Run 7-kit_detect_bad_channels with the GUI, then rerun "
                    "stage 9 with --overwrite."
                )
            elif bads_status == "no_record":
                print("  No stage 7 bad-channel record; keeping the FIF's own info['bads'].")

            # ICA decided by stage 8 for this recording (if any): applied to
            # the unfiltered data before filtering, as the COGNESTIC recipe does.
            ica_fif, ica_exclude, ica_status, ica_record = final_ica_for_recording(
                bids_root, ent, fif_path
            )
            if ica_status == "stale_input":
                print(
                    f"  WARNING: ICA record {ica_record} was computed from a different version "
                    "of this FIF; rerun 8-kit_ica. Applying its exclusions anyway."
                )
            elif ica_status == "pending_review":
                print(
                    "  WARNING: stage 8 has not been reviewed for this recording (review_status "
                    "'pending'); only the YAML manual_exclude components are removed, automatic "
                    "proposals (if any) are not. Run 8-kit_ica with the GUI, then rerun stage 9 "
                    "with --overwrite."
                )
            elif ica_status == "missing_solution":
                print(f"  WARNING: ICA record {ica_record} has no _ica.fif next to it; no ICA applied.")
            elif ica_status == "no_record":
                print("  No stage 8 ICA record; no ICA applied.")
            if ica_fif is not None and not ica_exclude:
                print("  ICA record found but nothing is excluded; no ICA applied.")
            apply_ica = ica_fif is not None and bool(ica_exclude)
            if apply_ica:
                # The ICA must be fitted on the channels stage 7 now keeps: a channel
                # marked bad after the fit stays mixed into the components.
                ica_bads = sorted(((read_ica_record(ica_record) or {}).get("bad_channels") or {}).get("names") or [])
                if ica_bads != sorted(stage_bads):
                    print(
                        f"  WARNING: the ICA was fitted with bad channels {ica_bads or 'none'}, but stage 7 "
                        f"now lists {sorted(stage_bads) or 'none'}. Rerun 8-kit_ica (it refits and asks for "
                        "a new review), then stage 9 with --overwrite. Applying the current ICA meanwhile."
                    )

            if out_path.exists() and not args.overwrite:
                existing_raw = None
                try:
                    if not out_path.is_file() or out_path.stat().st_size == 0:
                        raise ValueError("file is missing or empty")
                    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
                    if (
                        not same_identity(provenance.get("input"), _file_identity(fif_path, digest=False))
                        or not same_identity(provenance.get("output"), _file_identity(out_path, digest=False))
                        or provenance.get("settings") != filter_settings
                    ):
                        raise ValueError("filter provenance differs from current input or settings")
                    existing_raw = mne.io.read_raw_fif(
                        out_path, preload=False, verbose=False
                    )
                    expected_bads = sorted(set(existing_raw.info["bads"]) | set(stage_bads))
                    if sorted(existing_raw.info["bads"]) != expected_bads or (
                        bads_status != "no_record"
                        and provenance.get("bad_channels") != sorted(stage_bads)
                    ):
                        raise ValueError("bad-channel list changed since this FIF was filtered")
                    if sorted(provenance.get("ica_excluded", [])) != (sorted(ica_exclude) if apply_ica else []):
                        raise ValueError("ICA exclusions changed since this FIF was filtered")
                    existing_status, existing_error = "skipped", ""
                    print(f"  Exists → {out_path.name} (skip; use --overwrite to replace)")
                except Exception as exc:
                    existing_status = "error"
                    existing_error = f"existing_output_unverified: {type(exc).__name__}: {exc}; use --overwrite"
                    print(f"  Existing filtered FIF cannot be reused: {out_path} ({exc})")
                finally:
                    if existing_raw is not None:
                        existing_raw.close()
                summary_rows.append({
                    "timestamp": _ts(), "subject": ent.get("subject", sub),
                    "session": ent.get("session", ""), "task": ent.get("task", ""),
                    "run": ent.get("run", ""), "split": ent.get("split", ""),
                    "proc": ent.get("proc", ""), "in_fif": str(fif_path),
                    "out_fif": str(out_path), "notch_enabled": notch_enabled,
                    "line_freq": getattr(C, "LINE_FREQUENCY", None),
                    "bandpass_l_freq": l_freq, "bandpass_h_freq": h_freq,
                    "bad_channels": ";".join(sorted(stage_bads)),
                    "bad_channel_source": bads_status,
                    "ica_excluded": ";".join(str(i) for i in ica_exclude) if apply_ica else "",
                    "ica_source": ica_status,
                    "status": existing_status, "error": existing_error,
                })
                continue

            print(f"\n--- Filtering ---")
            print(f"IN : {fif_path}")
            print(f"OUT: {out_path}")

            status = "success"
            err_msg = ""
            raw = None
            applied_bads = sorted(stage_bads)
            operation = "reading input"
            try:
                raw = mne.io.read_raw_fif(fif_path, preload=True, verbose=False)
                operation = "marking bad channels"
                applied_bads = sorted(set(raw.info["bads"]) | set(stage_bads))
                unknown = sorted(set(stage_bads) - set(raw.ch_names))
                if unknown:
                    print(f"  WARNING: bad channels not present in this FIF are ignored: {unknown}")
                    applied_bads = [name for name in applied_bads if name in raw.ch_names]
                raw.info["bads"] = applied_bads
                if applied_bads:
                    print(f"  Bad channels marked in the output: {applied_bads}")
                if apply_ica:
                    operation = "applying ICA"
                    from mne.preprocessing import read_ica
                    ica = read_ica(ica_fif, verbose=False)
                    missing = sorted(set(ica.ch_names) - set(raw.ch_names))
                    if missing:
                        raise ValueError(f"ICA solution needs channels absent from this FIF: {missing[:5]}")
                    ica.exclude = list(ica_exclude)
                    ica.apply(raw, verbose=False)
                    print(f"  ICA applied: removed components {ica_exclude} ({len(ica.ch_names)} channels)")
                # Notch filter (line frequency + harmonics)
                if notch_enabled:
                    operation = "notch filtering"
                    if custom_notch_freqs:
                        freqs = np.array(custom_notch_freqs, dtype=float)
                    else:
                        freqs = _compute_harmonics(float(C.LINE_FREQUENCY), float(raw.info["sfreq"]))
                    if freqs.size:
                        raw.notch_filter(freqs=freqs, verbose=False, **notch_kwargs)
                # Band-pass filter
                operation = "band-pass filtering"
                raw.filter(l_freq=l_freq, h_freq=h_freq, verbose=False, **bp_kwargs)
                operation = "saving output"
                raw.save(out_path, overwrite=True)
                operation = "saving filter provenance"
                provenance_path.write_text(
                    json.dumps({
                        "input": _file_identity(fif_path),
                        "output": _file_identity(out_path),
                        "settings": filter_settings,
                        "bad_channels": sorted(stage_bads),
                        "bad_channels_in_output": list(applied_bads),
                        "bad_channel_source": bads_status,
                        "bad_channel_record": str(bads_record) if bads_status != "no_record" else "",
                        "ica_excluded": list(ica_exclude) if apply_ica else [],
                        "ica_source": ica_status,
                        "ica_record": str(ica_record) if ica_status != "no_record" else "",
                        "ica_fif": str(ica_fif) if apply_ica else "",
                    }, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
            except Exception as e:
                status = "error"
                err_msg = f"{operation}: {e}"
                print(f"Error {err_msg} for {fif_path}")
            finally:
                if raw is not None:
                    raw.close()
            if status == "success":
                print(f"Saved filtered FIFF: {out_path}")

            # Summary row
            summary_rows.append({
                "timestamp": _ts(),
                "subject": ent.get("subject", sub),
                "session": ent.get("session", ""),
                "task": ent.get("task", ""),
                "run": ent.get("run", ""),
                "split": ent.get("split", ""),
                "proc": ent.get("proc", ""),
                "in_fif": str(fif_path),
                "out_fif": str(out_path),
                "notch_enabled": notch_enabled,
                "line_freq": getattr(C, "LINE_FREQUENCY", None),
                "bandpass_l_freq": l_freq,
                "bandpass_h_freq": h_freq,
                "bad_channels": ";".join(applied_bads),
                "bad_channel_source": bads_status,
                "ica_excluded": ";".join(str(i) for i in ica_exclude) if apply_ica else "",
                "ica_source": ica_status,
                "status": status,
                "error": err_msg,
            })

            # Append subject log
            log_lines = [
                f"[{summary_rows[-1]['timestamp']}] sub={summary_rows[-1]['subject']} "
                f"ses={summary_rows[-1]['session']} run={summary_rows[-1]['run']} split={summary_rows[-1]['split']}",
                f"  IN  : {fif_path}",
                f"  OUT : {out_path}",
                f"  NOTCH: {'on' if notch_enabled else 'off'}  (line={getattr(C, 'LINE_FREQUENCY', None)} Hz)",
                f"  BP  : {l_freq}-{h_freq} Hz",
                f"  BADS: {', '.join(applied_bads) if applied_bads else 'none'} (source: {bads_status})",
                f"  ICA : {('removed ' + ', '.join(str(i) for i in ica_exclude)) if apply_ica else 'not applied'} (source: {ica_status})",
                f"  STATUS: {status}{'  ERR: ' + err_msg if err_msg else ''}",
                "",
            ]
            _append_subject_log(sub_log, log_lines)

    # Root summary: rows of the recordings processed now replace their previous
    # rows, every other recording keeps its row (stages 3 and 10 only use
    # filtered FIFs listed here, so a subject-by-subject run must not drop them).
    summary_csv = OUT_ROOT / "filter_summary.csv"
    for row in summary_rows:
        row["mne_version"] = mne.__version__
    merged = merge_summary_rows(summary_csv, summary_rows, RECORDING_KEY_COLUMNS, [
        "timestamp", "subject", "session", "task", "run", "split", "proc",
        "in_fif", "out_fif", "notch_enabled", "line_freq", "bandpass_l_freq",
        "bandpass_h_freq", "bad_channels", "bad_channel_source", "ica_excluded", "ica_source",
        "status", "error", "mne_version",
    ])
    print(f"\nWrote summary table: {summary_csv} ({len(merged)} rows, "
          f"{len(summary_rows)} from this run)")

    render_pipeline_report(CFG, cfg_path, Path(__file__).stem)
    print("Done.")


if __name__ == "__main__":
    main()
