# 17-kit_forward_model.py
# Stage 17: the forward model of every epoched recording: source space, BEM
# and forward solution (``mne.make_forward_solution``).
#
# Inputs
#   - the head -> MRI transform of the subject: the reviewed stage-15 transform
#     when its coregistration is complete, otherwise the automatic stage 16
#     transform (``source.coregistration``: manual_then_auto | manual | auto);
#   - the anatomy that transform refers to (``mri_subject`` in the subject's
#     SUBJECTS_DIR: the FreeSurfer reconstruction, fsaverage, or the scaled
#     fsaverage copy stage 16 wrote);
#   - the stage-10 evoked file of each recording: its ``info`` carries the
#     sensor positions, the device -> head transform of that recording (the
#     marker coils are measured per recording, so each split gets its own
#     forward) and the bad channels.
#
# What MNE computes
#   1. ``mne.setup_source_space(spacing)``: candidate dipole positions on the
#      white-matter surface, one per hemisphere (ico4 = 2562 per hemisphere),
#      with patch information (``add_dist='patch'``) for the inverse's depth
#      weighting and cortical-orientation constraints.
#   2. ``mne.make_bem_model`` + ``mne.make_bem_solution``: a one-layer
#      boundary-element model on the inner-skull surface (``bem/inner_skull.surf``;
#      a single layer is sufficient for MEG), conductivity ``conductivity``.
#   3. ``mne.make_forward_solution(info, trans, src, bem, meg=True, eeg=False,
#      mindist, ignore_ref=True)``: the lead field (channels x sources x 3).
#      ``ignore_ref=True`` is required for KIT: the reference magnetometers are
#      not compensation channels and must not enter the forward model.
#
# Outputs, under derivatives/17-kit_forward_model/sub-<label>/:
#   sub-<label>_<spacing>_src.fif, sub-<label>_bem-sol.fif   (per subject, reused)
#   <recording>_desc-forward_fwd.fif + .json   (per recording: provenance, counts, sensitivity)
#   figures/<recording>_desc-forwardqa.png     (sources, sensors, head shape; sensitivity map)
#   forward_summary.csv                        (one row per recording, merged across runs)

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import mne

from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report
from pipeline.mne_pipelines.kit_general_pipelines.freesurfer_common import finalize_watershed_bem
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (
    STAGE_FORWARD,
    coreg_for_subject,
    head_to_mri,
    load_config,
    now_iso,
    read_json,
    resolve_bids_root,
    save_figure,
    select_subjects,
    snapshot_config,
    stage6_recordings,
    stage6_subjects,
    stage_root,
    truthy,
    use_agg,
    write_json,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (
    RECORDING_KEY_COLUMNS,
    file_identity,
    identities_match,
    merge_summary_rows,
)

SUMMARY_COLUMNS = [
    "timestamp", "subject", "session", "task", "run", "split", "proc", "status", "action", "coreg_source",
    "mri_subject", "subjects_dir", "trans_fif", "src_fif", "bem_fif", "fwd_fif", "spacing", "n_sources", "n_channels",
    "bad_channels", "sensitivity_median", "sensitivity_min", "qa_figure", "message", "mne_version",
]


def _settings(cfg) -> dict:
    fwd_cfg = ((cfg.get("source") or {}).get("forward") or {})
    conductivity = fwd_cfg.get("conductivity", [0.3])
    conductivity = [float(c) for c in (conductivity if isinstance(conductivity, (list, tuple)) else [conductivity])]
    return {
        "spacing": str(fwd_cfg.get("spacing", "ico4")),
        "bem_ico": int(fwd_cfg.get("bem_ico", 4)),
        "conductivity": conductivity,
        "mindist_mm": float(fwd_cfg.get("mindist_mm", 5.0)),
        "n_jobs": int(fwd_cfg.get("n_jobs", 1) or 1),
        "save_plots": truthy(fwd_cfg.get("save_plots", True), True),
    }


def _anatomy_status(subjects_dir: Path, mri_subject: str) -> tuple[bool, str]:
    needed = ["surf/lh.white", "surf/rh.white", "surf/lh.sphere.reg", "surf/rh.sphere.reg", "bem/inner_skull.surf"]
    if (subjects_dir / mri_subject / "bem" / "watershed").is_dir():
        # stage 13 ran mri_watershed in the FreeSurfer environment; MNE's last
        # step of make_watershed_bem (T1 header, bem/<name>.surf) is done here
        try:
            written = finalize_watershed_bem(subjects_dir, mri_subject)
            if written:
                print(f"  {mri_subject}: BEM surfaces finalized from bem/watershed ({', '.join(written)})")
        except Exception as exc:  # noqa: BLE001
            return False, f"{mri_subject}: could not finalize the watershed BEM surfaces: {type(exc).__name__}: {exc}"
    missing = [name for name in needed if not (subjects_dir / mri_subject / name).is_file()]
    if not missing:
        return True, ""
    hint = ""
    if "bem/inner_skull.surf" in missing:
        hint = (" (an individual reconstruction needs the watershed BEM surfaces: rerun "
                "13-freesurfer_reconstruction.py, which runs mri_watershed for complete reconstructions)")
    return False, f"{mri_subject} lacks {', '.join(missing)}{hint}"


def _source_space(subjects_dir, mri_subject, out_path, settings, redo) -> tuple[object, dict, str]:
    """``sub-<label>_<spacing>_src.fif``, reused while the white surfaces and spacing match."""
    inputs = {"lh_white": file_identity(subjects_dir / mri_subject / "surf" / "lh.white"),
              "rh_white": file_identity(subjects_dir / mri_subject / "surf" / "rh.white"),
              "spacing": settings["spacing"]}
    sidecar = out_path.with_suffix(".json")
    saved = read_json(sidecar) or {}
    if not redo and out_path.is_file() and identities_match(saved.get("inputs"), inputs):
        return mne.read_source_spaces(str(out_path), verbose=False), saved, "reused"
    src = mne.setup_source_space(mri_subject, spacing=settings["spacing"], add_dist="patch",
                                 subjects_dir=str(subjects_dir), n_jobs=settings["n_jobs"], verbose=False)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mne.write_source_spaces(str(out_path), src, overwrite=True, verbose=False)
    record = {"inputs": inputs, "n_sources": [int(s["nuse"]) for s in src], "timestamp": now_iso()}
    write_json(sidecar, record)
    return src, record, "created"


def _bem(subjects_dir, mri_subject, out_path, settings, redo) -> tuple[object, dict, str]:
    """``sub-<label>_bem-sol.fif``, reused while the inner-skull surface, ico and conductivity match."""
    inputs = {"inner_skull": file_identity(subjects_dir / mri_subject / "bem" / "inner_skull.surf"),
              "ico": settings["bem_ico"], "conductivity": settings["conductivity"]}
    sidecar = out_path.with_suffix(".json")
    saved = read_json(sidecar) or {}
    if not redo and out_path.is_file() and identities_match(saved.get("inputs"), inputs):
        return mne.read_bem_solution(str(out_path), verbose=False), saved, "reused"
    model = mne.make_bem_model(mri_subject, ico=settings["bem_ico"], conductivity=settings["conductivity"],
                               subjects_dir=str(subjects_dir), verbose=False)
    bem = mne.make_bem_solution(model, verbose=False)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mne.write_bem_solution(str(out_path), bem, overwrite=True, verbose=False)
    record = {"inputs": inputs, "n_layers": len(model), "timestamp": now_iso()}
    write_json(sidecar, record)
    return bem, record, "created"


def _qa_figure(fwd, info, trans, sens, path, title):
    """Sources (grey), sensors (blue) and head-shape points (orange) in head coordinates; sensitivity.

    ``mne.make_forward_solution`` returns its source space already in head
    coordinates (``fwd["src"][i]["coord_frame"] == FIFFV_COORD_HEAD``), so the
    positions are used as they are; applying the MRI-to-head transform again
    drew the sources centimetres away from the sensors.
    """
    from mne.io.constants import FIFF
    from mne.transforms import apply_trans, invert_transform
    plt = use_agg()
    mri_to_head = invert_transform(head_to_mri(trans))
    sources = np.concatenate([
        (apply_trans(mri_to_head, s["rr"][s["vertno"]]) if int(s["coord_frame"]) == FIFF.FIFFV_COORD_MRI
         else s["rr"][s["vertno"]]) for s in fwd["src"]]) * 1000.0
    picks = mne.pick_types(info, meg=True, ref_meg=False, exclude=[])
    sensors = apply_trans(info["dev_head_t"], np.array([info["chs"][p]["loc"][:3] for p in picks])) * 1000.0
    dig = np.array([d["r"] for d in (info["dig"] or []) if int(d["kind"]) == 4]) * 1000.0
    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    for ax, (name, i, j) in zip(axes[:3], (("left (y-z)", 1, 2), ("front (x-z)", 0, 2), ("top (x-y)", 0, 1))):
        ax.scatter(sources[:, i], sources[:, j], s=2, c="#9e9e9e", lw=0, label="sources")
        if len(dig):
            ax.scatter(dig[:, i], dig[:, j], s=2, c="#ff9800", lw=0, label="head shape")
        ax.scatter(sensors[:, i], sensors[:, j], s=6, c="#3f51b5", lw=0, label="sensors")
        ax.set_aspect("equal"); ax.set_title(name, fontsize=9); ax.set_xticks([]); ax.set_yticks([])
    axes[0].legend(fontsize=7, frameon=False, markerscale=3)
    axes[3].hist(sens.data[:, 0], bins=40, color="#607d8b")
    axes[3].set_title("sensitivity map (fixed orientation)", fontsize=9)
    axes[3].set_xlabel("normalised sensitivity"); axes[3].set_ylabel("sources")
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return save_figure(fig, path)


def main():
    parser = argparse.ArgumentParser(description="Stage 17: source space, BEM and forward solution per recording.")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--overwrite", action="store_true", help="Recompute forwards whose inputs are unchanged.")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = _settings(cfg)
    bids_root = resolve_bids_root(cfg, config_path)
    out_root = stage_root(bids_root, STAGE_FORWARD)
    snapshot_config(cfg, out_root, config_path)
    save_plots = settings["save_plots"] and not args.no_plots
    subjects = select_subjects(cfg, stage6_subjects(bids_root))
    print(f"Subjects with stage-10 outputs to process ({len(subjects)}): {subjects}")
    print(f"Source space {settings['spacing']}, BEM ico {settings['bem_ico']} conductivity {settings['conductivity']}, "
          f"mindist {settings['mindist_mm']} mm")

    rows = []
    for subject in subjects:
        print(f"\nsub-{subject}")
        recordings = stage6_recordings(bids_root, cfg, subject)
        if not recordings:
            print("  no stage-10 recordings selected; skipping")
            continue
        coreg, coreg_message = coreg_for_subject(bids_root, cfg, subject)
        base = {"timestamp": now_iso(), "subject": subject, "mne_version": mne.__version__,
                "spacing": settings["spacing"], "status": "incomplete", "action": ""}
        if coreg is None:
            for rec in recordings:
                rows.append({**base, **_entity_columns(rec["entities"]), "status": "missing_coregistration",
                             "message": coreg_message})
            print(f"  {coreg_message}")
            continue
        base.update(coreg_source=coreg["source"], mri_subject=coreg["mri_subject"], trans_fif=str(coreg["trans_fif"]),
                    subjects_dir=str(coreg["subjects_dir"]))
        print(f"  transform: {coreg_message} ({coreg['trans_fif'].name}); anatomy {coreg['mri_subject']} in {coreg['subjects_dir']}")
        subjects_dir, mri_subject = Path(coreg["subjects_dir"]), coreg["mri_subject"]
        ok, problem = _anatomy_status(subjects_dir, mri_subject)
        if not ok:
            for rec in recordings:
                rows.append({**base, **_entity_columns(rec["entities"]), "status": "missing_anatomy", "message": problem})
            print(f"  {problem}")
            continue

        sub_dir = out_root / f"sub-{subject}"
        src_path = sub_dir / f"sub-{subject}_{settings['spacing']}_src.fif"
        bem_path = sub_dir / f"sub-{subject}_bem-sol.fif"
        try:
            src, src_record, src_action = _source_space(subjects_dir, mri_subject, src_path, settings, args.overwrite)
            print(f"  source space {src_action}: {sum(int(s['nuse']) for s in src)} sources ({src_path.name})")
            bem, bem_record, bem_action = _bem(subjects_dir, mri_subject, bem_path, settings, args.overwrite)
            print(f"  BEM {bem_action}: {bem_path.name}")
        except Exception as exc:
            message = f"source space / BEM failed: {type(exc).__name__}: {exc}"
            for rec in recordings:
                rows.append({**base, **_entity_columns(rec["entities"]), "status": "failed", "message": message})
            print(f"  {message}")
            continue
        base.update(src_fif=str(src_path), bem_fif=str(bem_path))
        trans = mne.read_trans(str(coreg["trans_fif"]), verbose=False)

        for rec in recordings:
            row = {**base, **_entity_columns(rec["entities"]), "timestamp": now_iso()}
            rows.append(row)
            fwd_path = sub_dir / f"{rec['stem']}_desc-forward_fwd.fif"
            sidecar_path = fwd_path.with_suffix(".json")
            figure_path = sub_dir / "figures" / f"{rec['stem']}_desc-forwardqa.png"
            row["fwd_fif"] = str(fwd_path)
            try:
                info = mne.io.read_info(str(rec["evoked_fif"]), verbose=False)
                inputs = {
                    "evoked_fif": file_identity(rec["evoked_fif"]), "trans": file_identity(coreg["trans_fif"]),
                    "src": src_record.get("inputs"), "bem": bem_record.get("inputs"),
                    "mindist_mm": settings["mindist_mm"], "bads": sorted(info["bads"]),
                }
                saved = read_json(sidecar_path) or {}
                if (not args.overwrite and fwd_path.is_file() and identities_match(saved.get("inputs"), inputs)
                        and (not save_plots or Path(saved.get("qa_figure", "")).is_file())):
                    row.update(status="skipped_existing_output", action="reused", message="forward up to date")
                    row.update({k: saved.get(k) for k in ("n_sources", "n_channels", "sensitivity_median",
                                                           "sensitivity_min", "qa_figure") if k in saved})
                    row["bad_channels"] = ";".join(sorted(info["bads"]))
                    print(f"  {rec['stem']}: forward up to date")
                    continue
                fwd = mne.make_forward_solution(info, trans, src, bem, meg=True, eeg=False,
                                                mindist=settings["mindist_mm"], ignore_ref=True,
                                                n_jobs=settings["n_jobs"], verbose=False)
                fwd_path.parent.mkdir(parents=True, exist_ok=True)
                mne.write_forward_solution(str(fwd_path), fwd, overwrite=True, verbose=False)
                sens = mne.sensitivity_map(fwd, ch_type="mag", mode="fixed", verbose=False)
                record = {
                    "stage": STAGE_FORWARD, "timestamp": now_iso(), "subject": subject,
                    "entities": {k: v for k, v in rec["entities"].items() if v not in (None, "")},
                    "inputs": inputs, "coreg_source": coreg["source"], "coreg_stage": coreg["stage"],
                    "coreg_reviewed": coreg["reviewed"], "mri_subject": mri_subject, "subjects_dir": str(subjects_dir),
                    "settings": settings, "n_sources": int(fwd["nsource"]), "n_channels": int(fwd["nchan"]),
                    "n_sources_per_hemisphere": [int(s["nuse"]) for s in fwd["src"]],
                    "sensitivity_median": float(np.median(sens.data)), "sensitivity_min": float(np.min(sens.data)),
                    "dev_head_t": info["dev_head_t"]["trans"].tolist(), "mne_version": mne.__version__,
                }
                if save_plots:
                    try:
                        record["qa_figure"] = str(_qa_figure(
                            fwd, info, trans, sens, figure_path,
                            f"{rec['stem']}: {fwd['nsource']} sources, {fwd['nchan']} channels, "
                            f"{coreg['source']} transform on {mri_subject}"))
                    except Exception as exc:
                        record["qa_figure_error"] = f"{type(exc).__name__}: {exc}"
                        print(f"    QA figure skipped ({record['qa_figure_error']})")
                write_json(sidecar_path, record)
                row.update(status="created", action="computed", n_sources=record["n_sources"],
                           n_channels=record["n_channels"], bad_channels=";".join(sorted(info["bads"])),
                           sensitivity_median=round(record["sensitivity_median"], 4),
                           sensitivity_min=round(record["sensitivity_min"], 4),
                           qa_figure=record.get("qa_figure", ""), message="")
                print(f"  {rec['stem']}: forward {fwd['nchan']} channels x {fwd['nsource']} sources "
                      f"(bads {', '.join(info['bads']) or 'none'}); sensitivity median {record['sensitivity_median']:.3f}")
            except Exception as exc:
                row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
                print(f"  {rec['stem']}: FAILED {row['message']}")

    summary = out_root / "forward_summary.csv"
    merged = merge_summary_rows(summary, rows, RECORDING_KEY_COLUMNS, SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


def _entity_columns(entities) -> dict:
    return {"session": entities.get("session") or "", "task": entities.get("task") or "",
            "run": entities.get("run") or "", "split": entities.get("split") or "",
            "proc": entities.get("processing") or entities.get("proc") or ""}


if __name__ == "__main__":
    main()
