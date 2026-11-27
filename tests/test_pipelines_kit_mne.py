# tests/test_pipelines_kit_mne.py
import os
import sys
from pathlib import Path
import runpy
import subprocess
import pandas as pd
import yaml
from unittest.mock import patch
import mne

from pipeline.box_storage.box_utilities import ensure_dataset_present


def test_sanity_check_pipeline():
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "pipeline" / "mne_pipelines" / "kit_general_pipelines" / "1-kit_count_sanity_check_single_channel.py"
    config_path = repo_root / "pipeline" / "mne_pipelines" / "kit_general_pipelines" / "pipeline_config_files" / "config_template.yml"

    # Load config to get project + MEG_DATA location
    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f) or {}
    proj = cfg.get("project", {}) or {}
    project_name = proj.get("name")
    assert project_name, "project.name missing in config_template.yml"
    root_env = proj.get("root_env", "MEG_DATA")

    meg_data_root_str = os.getenv(root_env)
    assert meg_data_root_str, f"{root_env} environment variable not set"
    meg_data_root = Path(meg_data_root_str)

    # Ensure dataset exists locally or fetch from Box
    bids_root = ensure_dataset_present(project_name, meg_data_root)

    # Set up environment with PYTHONPATH to find pipeline module
    env = os.environ.copy()
    env['PYTHONPATH'] = str(repo_root)
    
    # Run the sanity script
    result = subprocess.run(
        [sys.executable, str(script_path), "--config", str(config_path)],
        capture_output=True, text=True, check=False, env=env,
    )
    # Do not assert specific stdout; print for debugging only
    print("\n====== STDOUT ======\n", result.stdout)
    print("\n====== STDERR ======\n", result.stderr)
    assert result.returncode == 0, f"Script failed with exit code {result.returncode}"

    # Summary CSV presence
    # Updated to match script name folder
    summary_csv = bids_root / "derivatives" / "1-kit_count_sanity_check_single_channel" / "sanity_check_overview.csv"
    assert summary_csv.exists(), f"Summary CSV not found at {summary_csv}"

    # Validate summary contents
    summary = pd.read_csv(summary_csv, dtype=str, keep_default_na=False)
    assert not summary.empty, "Summary CSV is empty"

    # The script keeps one row per recording, and one row with status "error" for what it
    # could not check: a subject without recordings (sub-test2) or a recording it cannot
    # read. The recordings that were checked are the rows with status pass or fail.
    df = summary[summary["status"].isin(["pass", "fail"])].copy()
    assert not df.empty, "No recording was checked"
    for column in ("csv_events", "detected_events"):
        df[column] = pd.to_numeric(df[column])
    for column in ("pass", "counts_match", "row_order_match"):
        df[column] = df[column].str.lower() == "true"

    # Subjects checked (no recording of test2)
    subjects = set(df["subject"].unique())
    assert subjects == {"test1", "test3"}, f"Unexpected subjects among the checked recordings: {subjects}"
    assert not summary["file"].str.contains("sub-test2").any(), "Found entries for sub-test2 despite no MEG files"
    test2 = summary[summary["subject"] == "test2"]
    assert len(test2) == 1 and test2["status"].iloc[0] == "error", "sub-test2 (no MEG files) should be reported once, as an error"
    others = summary[~summary["status"].isin(["pass", "fail"])]
    assert set(others["status"]) <= {"error", "skipped", "no_events"}, f"Unexpected statuses: {set(others['status'])}"

    # All runs passed with full matches
    assert df["pass"].all(), "Some sanity checks failed unexpectedly"
    assert df["counts_match"].all(), "Unexpected count mismatch"
    assert df["row_order_match"].all(), "Unexpected order mismatch"

    # Each run should have 400 events
    assert (df["csv_events"] == 400).all(), "csv_events not equal to 400 for all runs"
    assert (df["detected_events"] == 400).all(), "detected_events not equal to 400 for all runs"

    # Ensure both tasks present for both subjects (falsepositive and 400events)
    for sub in ("test1", "test3"):
        files = df.loc[df["subject"] == sub, "file"]
        assert (files.str.contains("task-400events").any() and
                files.str.contains("task-falsepositive").any()), f"Missing expected tasks for sub-{sub}"

    print("\n✅ Sanity check pipeline test passed with expected multi-subject behavior!")


def test_kit2fiff_script_help():
    """Stage 2 opens the KIT-to-FIFF GUI for every recording, so it is not run here.
    This checks that the script imports and exposes its options."""
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "pipeline" / "mne_pipelines" / "kit_general_pipelines" / "2-kit_con_to_fif.py"
    assert script_path.exists(), f"KIT2FIFF script not found at {script_path}"
    env = os.environ.copy()
    env['PYTHONPATH'] = str(repo_root)
    result = subprocess.run([sys.executable, str(script_path), "--help"], capture_output=True, text=True, check=False, env=env)
    assert result.returncode == 0, result.stderr
    assert "--write-scans-draft" in result.stdout and "--overwrite" in result.stdout


def test_compute_events_single_channel_pipeline():
    """
    End-to-end test for building MNE events from single-channel triggers:
      - Ensures dataset is present (local or via Box).
      - Runs the script with the template YAML.
      - Verifies root index CSV exists and contains expected rows.
      - Verifies expected .eve/.tsv basenames per subject & task (proc/no-proc preserved).
      - Verifies n_events = 400 for every output and files are readable.
    """
    repo_root = Path(__file__).resolve().parents[1]

    # Script path: prefer kit_compute_events_single_channel.py; fallback to kit_make_events_from_triggers.py
    script_path = repo_root / "pipeline" / "mne_pipelines" / "kit_general_pipelines" / "3-kit_compute_events_single_channel.py"
    if not script_path.exists():
        script_path = repo_root / "pipeline" / "mne_pipelines" / "kit_general_pipelines" / "kit_make_events_from_triggers.py"
    assert script_path.exists(), f"Events script not found at {script_path}"

    config_path = repo_root / "pipeline" / "mne_pipelines" / "kit_general_pipelines" / "pipeline_config_files" / "config_template.yml"
    assert config_path.exists(), f"Config template not found at {config_path}"

    # Load config to locate BIDS
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    proj = cfg.get("project", {}) or {}
    project_name = proj.get("name")
    assert project_name, "project.name missing in config_template.yml"
    root_env = proj.get("root_env", "MEG_DATA")

    meg_data_root_str = os.getenv(root_env)
    assert meg_data_root_str, f"{root_env} environment variable not set"
    meg_data_root = Path(meg_data_root_str)

    # Ensure dataset present
    bids_root = ensure_dataset_present(project_name, meg_data_root)

    # Set up environment with PYTHONPATH to find pipeline module
    env = os.environ.copy()
    env['PYTHONPATH'] = str(repo_root)
    
    # Run the events script (default desc=autopulses)
    result = subprocess.run(
        [sys.executable, str(script_path), "--config", str(config_path)],
        capture_output=True, text=True, check=False, env=env,
    )
    print("\n====== STDOUT ======\n", result.stdout)
    print("\n====== STDERR ======\n", result.stderr)
    assert result.returncode == 0, f"Events script failed with exit code {result.returncode}"

    # Index CSV under derivatives/3-kit_compute_events_single_channel
    deriv_root = bids_root / "derivatives" / "3-kit_compute_events_single_channel"
    index_csv = deriv_root / "auto_events_index.csv"
    assert index_csv.exists(), f"Events index CSV not found at {index_csv}"

    # Read and validate
    df = pd.read_csv(index_csv)
    assert not df.empty, "Events index CSV is empty"
    assert {"subject", "file", "events_eve", "detail_tsv", "n_events"}.issubset(df.columns), \
        "Index CSV missing expected columns"

    # Expected subjects behavior from your sample run:
    # - test1: outputs exist (400events no-proc + 400events proc-CALM + falsepositive)
    # - test2: no MEG files -> no rows
    # - test3: outputs exist (400events + falsepositive)
    subs = set(df["subject"].dropna().astype(str))
    assert "test1" in subs, "Expected rows for sub-test1"
    assert "test3" in subs, "Expected rows for sub-test3"
    assert "test2" not in subs, "Unexpected rows for sub-test2 (should have no MEG files)"

    df1 = df[df["subject"] == "test1"].copy()
    df3 = df[df["subject"] == "test3"].copy()

    # Expected basenames
    expected_test1 = {
        "sub-test1_task-400events_desc-autopulses_events.eve",
        "sub-test1_task-400events_proc-CALMnoisereduction_desc-autopulses_events.eve",
        "sub-test1_task-falsepositive_desc-autopulses_events.eve",
    }
    expected_test3 = {
        "sub-test3_task-400events_desc-autopulses_events.eve",
        "sub-test3_task-falsepositive_desc-autopulses_events.eve",
    }

    got_test1 = {Path(p).name for p in df1["events_eve"].tolist()}
    got_test3 = {Path(p).name for p in df3["events_eve"].tolist()}

    missing1 = expected_test1 - got_test1
    missing3 = expected_test3 - got_test3
    assert not missing1, f"Missing expected test1 outputs: {missing1}"
    assert not missing3, f"Missing expected test3 outputs: {missing3}"

    # All outputs should have n_events == 400
    assert (df1["n_events"] == 400).all(), "test1: n_events not equal to 400 for all outputs"
    assert (df3["n_events"] == 400).all(), "test3: n_events not equal to 400 for all outputs"

    # Files exist and are readable; detail TSV has expected columns
    expected_detail_cols = {"sample", "onset_s", "channel_mne", "channel_kit", "event_id", "width_ms", "amp_max", "amp_mean"}

    for _, row in pd.concat([df1, df3]).iterrows():
        eve_path = Path(row["events_eve"])
        tsv_path = Path(row["detail_tsv"])
        assert eve_path.exists(), f"Missing .eve file: {eve_path}"
        assert tsv_path.exists(), f"Missing detail TSV: {tsv_path}"

        # Read .eve with MNE and confirm count
        events = mne.read_events(str(eve_path))
        assert events.shape[0] == int(row["n_events"]), f"Event count mismatch in {eve_path}"

        # Check TSV schema minimally
        tsv_df = pd.read_csv(tsv_path, sep="\t")
        assert expected_detail_cols.issubset(tsv_df.columns), f"Detail TSV missing columns: {tsv_path}"

    # Also ensure both tasks present per subject in index (sanity)
    for sub, tasks in [("test1", ("400events", "falsepositive")), ("test3", ("400events", "falsepositive"))]:
        files = df.loc[df["subject"] == sub, "file"].astype(str)
        assert all(any(f"task-{t}" in s for s in files) for t in tasks), f"Missing expected tasks for sub-{sub}"

    print("\n✅ Single-channel trigger → MNE events pipeline test passed (index, basenames, counts, files, schema).")