"""Rename a dataset's derivative folders from the stage names of earlier versions of the
pipeline to the current ones, and rewrite the old folder names inside the text records
the stages left behind. Two renumberings are covered, in one pass:

- 2026-10-20: plain numbers instead of 2-a, 3-b ..., manual con-to-fif only;
- 2026-11-25: the stages numbered in order of execution (events 8 -> 3, photodiode 23 -> 4,
  alignment 3 -> 5, head movement 4 -> 6, bad channels 5 -> 7, ICA 6 -> 8, filters 7 -> 9,
  epochs 9 -> 10, time-frequency 22 -> 11, spectra 21 -> 12, FreeSurfer 10, 11 -> 13, 14,
  coregistration 12, 13 -> 15, 16, forward 14 -> 17, inverse 15 -> 18, source band power
  24 -> 19, group 16 -> 21, clusters 17 -> 22, RSA and decoding 18 -> 23, movies 19 -> 24).

    python rename_legacy_derivatives.py -c <config.yml>            # dry run: prints the plan
    python rename_legacy_derivatives.py -c <config.yml> --apply    # renames and rewrites

Run it once per dataset before running a stage of the current pipeline on it: the stages
read the folders of the earlier stages by their current names (only the report and
``results.py`` also look under the earlier names).

Why the rewrite: the summary tables (``*_summary.csv``), the provenance sidecars
(``*.json``), the logs and the config snapshots store absolute paths of the
inputs and outputs of each recording. The filter stage compares the stored path of its
input with the current one before reusing a filtered FIF, the epochs stage opens the
``raw_in`` / ``eve_in`` paths of its summary, and the source stages read
``trans_fif`` and the forward paths from the summaries. After a plain folder
rename those paths point at folders that no longer exist and every stage
would report its outputs as missing or unverified. The rewrite replaces each
old folder name, as a whole path component, by the new one in every text
file under ``derivatives/`` (``.csv .tsv .json .txt .yml .yaml .md .log``,
smaller than 64 MB), except the FreeSurfer ``subjects/`` trees (FreeSurfer's
own files, never read by path by the pipeline), ``archive/`` and the
``pipeline_report`` folder (re-rendered from the tables, see
``report_generation.refresh``).

Folders that already exist under the new name are left alone and reported.
"""
import argparse, os, re, sys
from pathlib import Path
import yaml

# Stage folders renumbered on 2026-11-25 (stages in order of execution): name before -> current name
RENUMBERED_2026_11 = {
    "8-kit_compute_events_STI014": "3-kit_compute_events_STI014",
    "8-kit_compute_events_multi_channel": "3-kit_compute_events_multi_channel",
    "8-kit_compute_events_single_channel": "3-kit_compute_events_single_channel",
    "23-kit_photodiode_timing": "4-kit_photodiode_timing",
    "3-kit_fif_plot_headshape_sensor_alignment": "5-kit_fif_plot_headshape_sensor_alignment",
    "4-kit_head_movement": "6-kit_head_movement",
    "5-kit_detect_bad_channels": "7-kit_detect_bad_channels",
    "6-kit_ica": "8-kit_ica",
    "7-kit_apply_filters": "9-kit_apply_filters",
    "9-kit_evoked_response_single_channel": "10-kit_evoked_response_single_channel",
    "22-kit_time_frequency": "11-kit_time_frequency",
    "21-kit_sleep_spectra": "12-kit_sleep_spectra",
    "10-freesurfer_reconstruction": "13-freesurfer_reconstruction",
    "11-freesurfer_qc": "14-freesurfer_qc",
    "12-kit_mri_coreg": "15-kit_mri_coreg",
    "13-kit_auto_coreg": "16-kit_auto_coreg",
    "14-kit_forward_model": "17-kit_forward_model",
    "15-kit_inverse_solution": "18-kit_inverse_solution",
    "24-kit_source_band_power": "19-kit_source_band_power",
    "16-kit_group_source": "21-kit_group_source",
    "17-kit_cluster_stats": "22-kit_cluster_stats",
    "18-kit_rsa_decoding": "23-kit_rsa_decoding",
    "19-kit_source_movie": "24-kit_source_movie",
}

# Names before the 2026-10-20 renumbering -> current name
BEFORE_2026_10 = {
    "kit2fiff": "2-kit_con_to_fif",
    "2-kit_con_to_fif_manual": "2-kit_con_to_fif",
    "2-a-kit_fif_plot_headshape_sensor_alignment": "5-kit_fif_plot_headshape_sensor_alignment",
    "2-b-kit_head_movement": "6-kit_head_movement",
    "3-a-kit_detect_bad_channels": "7-kit_detect_bad_channels",
    "3-b-kit_ica": "8-kit_ica",
    "4-kit_apply_filters": "9-kit_apply_filters",
    "5-kit_compute_events_single_channel": "3-kit_compute_events_single_channel",
    "5-kit_compute_events_multi_channel": "3-kit_compute_events_multi_channel",
    "5-a-kit_compute_events_STI014": "3-kit_compute_events_STI014",
    "6-kit_evoked_response_single_channel": "10-kit_evoked_response_single_channel",
    "7-freesurfer_reconstruction": "13-freesurfer_reconstruction",
    "7-a-freesurfer_qc": "14-freesurfer_qc",
    "8-kit_mri_coreg": "15-kit_mri_coreg",
    "8-a-kit_auto_coreg": "16-kit_auto_coreg",
    "9-kit_forward_model": "17-kit_forward_model",
    "10-kit_inverse_solution": "18-kit_inverse_solution",
    "11-kit_group_source": "21-kit_group_source",
    "12-kit_cluster_stats": "22-kit_cluster_stats",
    "13-kit_rsa_decoding": "23-kit_rsa_decoding",
}

# Every earlier name -> current name. No earlier name is the current name of another stage (a number was
# reused, a whole folder name never), so one pass renames a dataset of any age.
LEGACY = {**BEFORE_2026_10, **RENUMBERED_2026_11}
assert not set(LEGACY) & set(LEGACY.values())

TEXT_SUFFIXES = {".csv", ".tsv", ".json", ".txt", ".yml", ".yaml", ".md", ".log"}
MAX_TEXT_BYTES = 64 * 1024 * 1024
SKIP_DIR_NAMES = {"subjects", "pipeline_report", "archive"}

def _pattern(mapping: dict) -> "re.Pattern":
    # One pass, longest names first, whole path component only: the name must
    # follow a path separator (or a quote / whitespace / start of the text) and
    # be followed by a separator, a quote, whitespace, a comma or the end, never
    # a ":" (a YAML key such as "kit2fiff:" or a reports.scripts entry is not a
    # path) and never a word character or a hyphen ("4-kit_apply_filters" never
    # matches inside "14-kit_apply_filters").
    names = "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True))
    return re.compile(r"(?:(?<=[/\\\"'\s])|^)(" + names + r")(?=[/\\\"'\s,;]|$)", re.M)


def rewrite_text(text: str, mapping: dict = LEGACY) -> tuple[str, int]:
    """Replace every old folder name (whole component) by its new name; returns (text, count)."""
    if not mapping:
        return text, 0
    count = 0

    def repl(match):
        nonlocal count
        count += 1
        return mapping[match.group(1)]

    return _pattern(mapping).sub(repl, text), count


def iter_text_files(deriv: Path):
    for folder, dirnames, filenames in os.walk(deriv):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIR_NAMES)
        for name in sorted(filenames):
            path = Path(folder) / name
            if path.suffix.lower() in TEXT_SUFFIXES:
                try:
                    if path.stat().st_size <= MAX_TEXT_BYTES:
                        yield path
                except OSError:
                    continue


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--config", "-c", required=True, help="Dataset YAML config")
    parser.add_argument("--apply", action="store_true", help="Rename and rewrite (default: dry run)")
    parser.add_argument("--no-rewrite", action="store_true", help="Rename the folders only")
    args = parser.parse_args()
    cfg = yaml.safe_load(open(args.config, encoding="utf-8")) or {}
    proj = cfg.get("project", {}) or {}
    root = proj.get("root_override") or os.environ.get(proj.get("root_env", "MEG_DATA"))
    if not root:
        sys.exit("dataset root not found: set project.root_override or the root_env variable")
    deriv = Path(root).expanduser() / proj["name"] / "derivatives"
    print(f"derivatives: {deriv}")
    verb = "rename" if args.apply else "would rename"
    failed = []
    for old, new in LEGACY.items():
        src, dst = deriv / old, deriv / new
        if not src.is_dir():
            continue
        if dst.exists():
            print(f"  keep   {old}  ({new} already exists; merge by hand if needed)")
            continue
        print(f"  {verb} {old} -> {new}")
        if args.apply:
            try:
                src.rename(dst)
            except OSError as exc:
                # A folder in use (recon-all running, a file open, Box still
                # syncing it) stays under its old name; its paths are left alone
                # below and the stages keep reading it through their legacy
                # fallbacks. Rerun later to finish.
                failed.append(old)
                print(f"  FAILED {old}: {exc}; left in place, rerun later")

    if args.no_rewrite:
        return
    # Rewrite only the names whose folder is (or will be) gone and whose new
    # folder exists, so no text ever points at a folder that is not there.
    mapping = {
        old: new for old, new in LEGACY.items()
        if old not in failed and not (deriv / old).is_dir() and (deriv / new).is_dir()
    } if args.apply else {
        old: new for old, new in LEGACY.items()
        if (deriv / old).is_dir() and not (deriv / new).exists() or (not (deriv / old).is_dir() and (deriv / new).is_dir())
    }
    files_changed, total = 0, 0
    for path in iter_text_files(deriv):
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        new_text, n = rewrite_text(text, mapping)
        if not n:
            continue
        files_changed += 1
        total += n
        print(f"  {'rewrite' if args.apply else 'would rewrite'} {path.relative_to(deriv)} ({n})")
        if args.apply:
            path.write_bytes(new_text.encode("utf-8"))  # bytes in, bytes out: line endings kept
    print(f"{'rewrote' if args.apply else 'would rewrite'} {total} occurrences in {files_changed} text files")
    if failed:
        print(f"not renamed (in use): {', '.join(failed)}; rerun with --apply when free")
    if not args.apply:
        print("dry run; add --apply to rename and rewrite")


if __name__ == "__main__":
    main()
