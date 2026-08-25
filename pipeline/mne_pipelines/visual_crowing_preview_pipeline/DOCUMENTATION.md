# VCP MEG Pipeline — Technical Documentation

Visual Crowding Preview study (Arabic reading, KIT MEG, NYU Abu Dhabi).
This document is the engineering reference; `README.md` is the quickstart;
`AUDIT_REPORT.md` records every data irregularity and how it is handled.

- Code: `pipeline/mne_pipelines/visual_crowing_preview_pipeline/`
- Data (read-only input): `C:/Users/hz3752/Box/MEG/Data/visual_crowding_preview`
- Outputs: `C:/Users/hz3752/vcp-derivatives` (override with env `VCP_DERIV`
  or `project.derivatives_root` in `config.yaml`)
- Interpreter: `C:/ProgramData/mne-python/1.9.0_0/python.exe` (MNE 1.9 full
  stack). MATLAB R2025b is needed once (behavioral table export).

---

## 1. Design facts the code relies on

**Task:** gaze-contingent single-saccade preview paradigm. Fixation
(1.0–1.5 s, gaze-verified) → Arabic word preview at ±600 px (10 dva per the
experiment code) with crowding level 1–4 crossed with connectedness 1–4
(20 items → 320 trials) → green cue after +0.5 s → saccade → display swap
during the saccade to the clean (crwd0) target → 500 ms → probe (same word
on 50% of trials) → yes/no button (8=yes, 9=no). Side (L/R) balanced.

**Trigger channels** (ProPixx PixelMode, single-channel mode):

| KIT | MNE name | Meaning | Expected count |
|---|---|---|---|
| 224 | MISC 001 | experiment start | 1 |
| 225 | MISC 002 | fixation confirmed | 320 |
| 226–229 | MISC 003–006 | preview onset, crowding 1–4 | 80 each |
| 230 | MISC 007 | target onset (post-saccadic) | 320 |
| 231 | MISC 008 | probe onset | 320 |

Connectedness, side, and behavior are **not** in the triggers; they are
recovered by aligning the MEG crowding sequence with the Psychtoolbox
trigger log and the MATLAB trial table (LCS alignment; ≥98% agreement
required, else the merge is rejected and flagged in QC).

## 2. Stage reference (inputs → outputs)

All stages: `python run_pipeline.py --stage <name> [--subjects 009 024 ...]`
Subject selection defaults to config `subjects.include/exclude`
(sub-001 excluded as pilot). Every stage is idempotent and safe to re-run;
`preproc` and `inverse` skip subjects whose outputs already exist.

### audit (`vcp/s00_audit.py`)
Scans the Box dataset, resolves every input file per subject with all known
naming quirks, applies `manifest_overrides` from config, selects each
subject's T1 (see §5), and writes
`manifest/manifest.csv` + `manifest_summary.json`. **Everything downstream
reads files only through the manifest** — fix a wrong resolution by adding
a `manifest_overrides` entry and re-running `--stage audit`, never by
renaming data.

### behav-convert (`matlab/convert_mat_tables.m`, via MATLAB -batch)
MATLAB `table` objects inside `Sub-XXX-vcp.mat` are opaque to scipy, so
this one-time stage exports `behav/sub-XXX_expTable.csv` (320 rows: side,
questionType, crowding, connection, imageIndex, timing columns, response,
correctness) and `behav/demographics.csv` (from `EXP.DEMO`).

### convert-qc (`vcp/s01_convert.py`)
Optional QC: loads each denoised `.con` with digitization (validated `.mrk`
pairs; laser stylus/surface converted to MNE elp/hsp), writes an info/dig
summary json and a PSD figure per subject. The loader
(`load_raw_with_dig`) is also the shared entry point used by preproc and
source stages; it silently drops corrupt mrk files and falls back to a
dig-free load when digitization is unusable.

### events (`vcp/s02_events.py`)
Robust pulse detection (median+12·MAD, hysteresis, ≥3 ms width — the lab's
detector) on MISC 001–008 in a single file pass → trial parsing
(fixation→preview→target→probe) → three-way merge with trigger log and
expTable → `events/sub-XXX_events.npy` (MNE events; preview coded 1–4 by
crowding, target 10, question 20, fixation 30), `_metadata.tsv` (one row
per preview with all trial variables incl. saccade latency, preview
duration, RT), `_qc.json`.
**Trigger recovery mode** (config `manifest_overrides.<sub>.trigger_recovery`)
for sessions with corrupted/merged trigger wiring (003, 015, 023, 028):
the Psychtoolbox log clock is regressed onto the pooled pulse times
(offset-histogram initialization, iterative refit with shrinking gates);
events are taken from matched pulses when available (<12 ms) and otherwise
synthesized at the regressed log time; counts of synthesized events and fit
residuals (typ. <5 ms) are in the QC json.

### preproc (`vcp/s03_preprocess.py`)
Per subject, one in-memory pass over the denoised `.con`:
robust bad-channel detection (median±8·MAD of channel SD; interpolated) →
0.1–40 Hz FIR band-pass → ICA (picard, 30 comps, fitted on 1–40 Hz/200 Hz
copy; ECG comps via CTPS; ocular comps via the two most anterior MEG
sensors as EOG proxies) → two epoch sets at 250 Hz with metadata:
* `lock-preview`: −0.3…0.8 s, baseline −0.2…0 s
* `lock-target`: −0.3…0.6 s, **per-trial pre-preview baseline** (the
  immediate pre-target interval contains the saccade)
Adaptive peak-to-peak rejection (median+6·MAD per subject). Outputs under
`epochs/sub-XXX/`, `ica/sub-XXX/`, QC json (bads, ICA components, retained
counts). Note: parallel workers overwrite the shared
`preproc_qc_summary.csv`; regenerate it any time with
`python rebuild_qc_summary.py` (per-subject jsons are authoritative).

### evoked (`vcp/s05_evoked.py`)
Per-condition evokeds (crwd1–4, conn1–4, sideL/R, 16 cells, all) for both
locks; group grand averages + GFP summary figures under `evoked/group/`.

### sensor-stats (`vcp/s06_sensor_stats.py`)
Group inference on subject-level maps: linear slope across crowding levels
(and connectedness), interaction (difference-of-differences over extreme
cells), hemifield contrast → spatio-temporal cluster permutation
(1000 perms, cluster-forming p<.05, KIT adjacency auto-subset to available
channels). Windows: 0–0.6 s (preview), 0–0.5 s (target). Outputs:
`stats_sensor/cluster_table.tsv`, cluster masks (npy), T-maps, figures.

### source-setup (`vcp/s07_source_setup.py`)
fsaverage is fetched into `fs_subjects/` (retrying helper:
`fetch_fsaverage.py`). Per subject with digitization: rigid coregistration
(fiducial fit → ICP on laser head points, 8 mm outlier pruning → ICP;
`uniform` scale mode available in config), forward model with the shipped
fsaverage ico-5 src + 5120 BEM (`ignore_ref=True` for KIT), QC json with
median dig–scalp distance (cohort: 2.4–3.8 mm). **If
`fs_subjects/sub-XXX/surf` exists (individual recon-all output), it is used
instead of the template automatically.** Fallback to fiducials-only
coregistration when ICP degenerates; sub-005 remains sensor-only (see
audit).

### inverse (`vcp/s08_inverse.py`)
Baseline noise covariance (shrunk, −0.2…0 s preview-locked) → dSPM
(loose 0.2, depth 0.8, SNR 3) per condition evoked → morph to fsaverage
(grade 4) → STCs + aparc ROI time courses
(`source/sub-XXX_roi_timecourses.tsv`).

### source-stats (`vcp/s09_source_stats.py`)
ROI rmANOVAs + linear-trend tests in the sensor-defined windows;
whole-brain spatio-temporal cluster test on per-subject crowding-slope
STCs. Outputs under `stats_source/`.

### behavior (`vcp/s10_behavior.py`)
Accuracy, log-linear d′, correct-RT medians, saccade latency, preview
duration per crowding×connectedness cell; 4×4 rmANOVAs; trial-level mixed
models; figures. Outputs under `behavior/`.

### report (`vcp/s11_report.py`)
Per-subject HTML QC reports + a group report collecting all summary
figures (`reports/`).

### Convenience scripts
* `finish_pipeline.ps1` — serial run of everything after preprocessing.
* `batch_preproc.ps1` — 3-worker parallel preprocessing (63 GB RAM box).
* `make_paper_figures.py` — publication figures into `manuscript/figures/`.
* `build_manuscript.py` — the ONLY manuscript build path:
  `manuscript_template.md` (build input with `{{PLACEHOLDER}}` slots) →
  `manuscript/manuscript.md` (the single current manuscript file). Numeric
  values are read from pipeline outputs at build time, so every number in
  the paper is traceable to a derivatives file; editorial prose lives in
  the script's PROSE table. Rerun after any pipeline rerun; git history on
  `manuscript/manuscript.md` covers rollbacks. The PDF is rebuilt from
  `manuscript/manuscript.md`.
* `check_016_017.py` — the sequence-fingerprint adjudication used for the
  mislabeled sub-016/017 behavioral files.
* `status.ps1` — one-line progress readout.
* `run_freesurfer_recons.sh` — WSL/Linux recon-all over all manifest T1s.

## 3. QC: what to look at, in order

1. `manifest/manifest_summary.json` — anything missing?
2. `events/events_qc_summary.csv` + per-subject `_qc.json` — pulse counts
   (should be 1/320/80×4/320/320), alignment matches (=320),
   `connection_agreement_log_vs_mat` (=1.0), recovery diagnostics.
3. `epochs/preproc_qc_summary.csv` (after `rebuild_qc_summary.py`) — bads,
   ICA exclusions, retained epochs (expect ≥300/320).
4. `source/source_setup_summary.csv` — coreg distances (≤4 mm median).
5. `reports/group_report.html` — everything visual in one place.

## 4. Adding / fixing a subject

1. Drop the files anywhere under the dataset (or fix names) and re-run
   `--stage audit`; check the manifest row.
2. If the heuristics picked wrong files: add a `manifest_overrides` entry
   (any manifest column can be overridden per subject) and re-run audit.
3. `--stage events --subjects XXX`, check `_qc.json`.
4. Delete `epochs/sub-XXX/*.fif` if events changed, then
   `--stage preproc --subjects XXX` and onward (or `finish_pipeline.ps1`).

## 5. Anatomy / T1 handling

Central store: `visual_crowding_preview/anat/rawdata/sub-<4-digit MRI
ID>/ses-*/anat/*_T1w.nii.gz`. `mri_id_map` in `config.yaml` maps cohort
subjects to facility IDs (from the recruitment tracker; 21 subjects
mapped). Selection intent is *closest to the MEG session date*; because the
current export strips acquisition dates from the sidecars (no
`AcquisitionDateTime`, no `scans.tsv`), the pipeline uses the **highest
(latest) session** as the closest available proxy and records the choice +
candidate count in the manifest.

**When the facility provides the scan dates** (requested 2026-08-24), drop
them in as `anat/rawdata/t1_session_dates.csv` with columns
`mri_id,ses,acq_date` (e.g. `378,ses-01,2024-11-02`) and re-run
`--stage audit` — the closest-date rule then applies automatically. A
re-export whose sidecars keep `AcquisitionDateTime` works too.

To move from template to individual source models: the FreeSurfer batch
lives in `C:\Users\hz3752\vcp-derivatives\fs_batch\` and runs inside WSL
Ubuntu-22.04 (FreeSurfer 7.4.1 at `/usr/local/freesurfer/7.4.1`, license
installed at `~/fs_license.txt` from `Documents\license.txt`):

* `stage_t1s.py` (pipeline folder) copies the manifest T1s to
  `fs_batch\t1\` and writes `recon_list.tsv` (dig-cohort subjects first).
* `fs_queue.sh` is the queue runner (5 concurrent recon-alls, openmp 4,
  ext4 SUBJECTS_DIR `~/vcp_fs_subjects` for speed, auto-rsync of each
  finished subject to `vcp-derivatives\fs_subjects`). It sets the
  FreeSurfer environment explicitly — `SetUpFreeSurfer.sh` hangs when
  sourced non-interactively under WSL.
* Launch/relaunch (idempotent — finished subjects are skipped):
  `Start-Process wsl -ArgumentList "-d","Ubuntu-22.04","--","bash","/mnt/c/Users/hz3752/vcp-derivatives/fs_batch/launch_all.sh" -WindowStyle Hidden`
* Watch: `fs_batch\queue_status.tsv` and `fs_batch\logs\sub-XXX.log`.
  The machine must stay awake; ~3–6 h per subject, ~15–25 h for all 21.

When recons land in `fs_subjects/`, re-run `--stage source-setup`,
`--stage inverse` (delete the affected subjects' ROI tsv/stc files first so
the skip-guard recomputes), then `--stage source-stats`. A one-time
scheduled task (`vcp-freesurfer-followup`, 2026-08-26 10:30) does exactly
this automatically once the 12 laser-scan subjects are done.

## 6. Known data irregularities (short list; details in AUDIT_REPORT.md)

* sub-001: pilot task version → excluded.
* sub-016: behavior recorded under ID 017 on 2025-10-23 → reassigned
  (verified 320/320 sequence match); responses recoded for button swap.
* sub-017/020: no behavioral files → crowding-only analyses.
* sub-003/015/023/028: trigger wiring faults → log-time-regression event
  recovery (see §2 events).
* sub-004: first mrk empty → overridden to -2/-3.
* sub-005: inconsistent digitization → sensor-only pending manual coreg.
* sub-017+018 share one laser scan; sub-020…033 have no laser scans yet →
  sensor-only until scans are retrieved.
* Viewing distance: code says 600 px = 10 dva (→ ~0.85 m); `events.json`
  says 1.8 m (template value?) — confirm before publication.
