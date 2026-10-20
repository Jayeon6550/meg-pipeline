"""Rename a dataset's derivative folders from the stage names used before the
2026-10-20 renumbering to the current ones (plain numbers, manual con-to-fif only).

    python rename_legacy_derivatives.py -c <config.yml>            # dry run: prints the plan
    python rename_legacy_derivatives.py -c <config.yml> --apply    # renames the folders

Folders that already exist under the new name are left alone and reported.
"""
import argparse, os, sys
from pathlib import Path
import yaml

LEGACY = {
    "kit2fiff": "2-kit_con_to_fif",
    "2-kit_con_to_fif_manual": "2-kit_con_to_fif",
    "2-a-kit_fif_plot_headshape_sensor_alignment": "3-kit_fif_plot_headshape_sensor_alignment",
    "2-b-kit_head_movement": "4-kit_head_movement",
    "3-a-kit_detect_bad_channels": "5-kit_detect_bad_channels",
    "3-b-kit_ica": "6-kit_ica",
    "4-kit_apply_filters": "7-kit_apply_filters",
    "5-kit_compute_events_single_channel": "8-kit_compute_events_single_channel",
    "5-kit_compute_events_multi_channel": "8-kit_compute_events_multi_channel",
    "5-a-kit_compute_events_STI014": "8-kit_compute_events_STI014",
    "6-kit_evoked_response_single_channel": "9-kit_evoked_response_single_channel",
    "7-freesurfer_reconstruction": "10-freesurfer_reconstruction",
    "7-a-freesurfer_qc": "11-freesurfer_qc",
    "8-kit_mri_coreg": "12-kit_mri_coreg",
    "8-a-kit_auto_coreg": "13-kit_auto_coreg",
    "9-kit_forward_model": "14-kit_forward_model",
    "10-kit_inverse_solution": "15-kit_inverse_solution",
    "11-kit_group_source": "16-kit_group_source",
    "12-kit_cluster_stats": "17-kit_cluster_stats",
    "13-kit_rsa_decoding": "18-kit_rsa_decoding",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--config", "-c", required=True, help="Dataset YAML config")
    parser.add_argument("--apply", action="store_true", help="Rename (default: dry run)")
    args = parser.parse_args()
    cfg = yaml.safe_load(open(args.config, encoding="utf-8")) or {}
    proj = cfg.get("project", {}) or {}
    root = proj.get("root_override") or os.environ.get(proj.get("root_env", "MEG_DATA"))
    if not root:
        sys.exit("dataset root not found: set project.root_override or the root_env variable")
    deriv = Path(root).expanduser() / proj["name"] / "derivatives"
    print(f"derivatives: {deriv}")
    for old, new in LEGACY.items():
        src, dst = deriv / old, deriv / new
        if not src.is_dir():
            continue
        if dst.exists():
            print(f"  keep   {old}  ({new} already exists; merge by hand if needed)")
            continue
        print(f"  {'rename' if args.apply else 'would rename'} {old} -> {new}")
        if args.apply:
            src.rename(dst)
    if not args.apply:
        print("dry run; add --apply to rename")


if __name__ == "__main__":
    main()
