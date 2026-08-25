# Visual Crowding Preview — Data & Experiment-Code Audit

Prepared 2026-08-24 (H. Zaatiti request). Sources: git history of
`neurowaves-lab-documentation` (= meg-pipeline repo), Box dataset
`MEG/Data/visual_crowding_preview`, recruitment tracker CSV, trigger logs,
and the stage-00 manifest (`<derivatives>/manifest/manifest.csv`).

---

## 1. Did the experiment code change between participants?

**Short answer: the task itself (design, stimuli, timing, trigger scheme) was
identical for sub-002 through sub-033. The only in-cohort code changes were
eye-tracker calibration adjustments and cosmetic/debug edits. sub-001 is the
exception: it was run on 2025-05-12, the same day the final refactor landed,
with the pre-refactor code (verified from its trigger log), and should be
treated as a pilot.**

### Timeline (commits touching `experiments/psychtoolbox/visual_crowding_preview` vs sessions)

| Date | Commit | Change | Sessions affected |
|---|---|---|---|
| 2025-02-13 … 2025-04-24 | many (`modifications added`, `arabic stimuli generator`, `adding changes to exp. code`) | Major redesign: preview-validity (mirror-flip) factor removed, 4x4 crowding x connectedness design finalized, new stimulus set, logging refactor (`logEvent`), trigger scheme finalized | pre-cohort (old pilots: `sub-old001..003`, "sub-pilot" era) |
| 2025-05-08→12/15 | `abfc609e` → `945202a0`,`02c1895f` | **`fliplr` preview flip commented out; CP_table preview factor removed; log header `ConditionLabel`→`Crowding`; preview trigger now logs channel number** | boundary falls ON sub-001's session day |
| 2025-05-16 | `39798657` | Eye-tracker calibration set to manual 3-point horizontal (H3) | before sub-002 |
| 2025-05-20 | `6fe28400` | Calibration code restructure only (same 3 points) | day of sub-002 |
| 2025-05-21 | `e8af8ac2`,`911f82b9` | Calibration X-positions widened (¼,½,¾ → 12%,50%,88%); `trigger_test` 1→0 (trigger patch 1×1px → 100×100px debug size) | sub-003 (May 23) ran with the 100×100 debug patch |
| 2025-05-26 | `e76450e6` | `trigger_test` back to 1; subject-ID length check 4→5 chars | sub-004/005 same day and later |
| 2025-05-29 | `2d462f13` | Two `disp()` debug prints around `getButton` | sub-007/008 same day and later |
| 2025-08-12 | `c5ad95ea` | "update": `disp()` prints only | sub-012 (Sep 30) onward |
| — | no further commits | code frozen through end of data collection (sub-033, 2026-02-06) | — |

### What never changed within sub-002…sub-033

* Trigger channels & meanings: 224 start, 225 fixation-confirmed,
  226–229 preview onset coding crowding 1–4, 230 target onset, 231 probe
  onset. Verified identical in trigger logs of sub-002 (2025-05-20),
  sub-011 (2025-06-23), and later subjects.
* Trial structure and timing: fixation 1.0–1.5 s (uniform), preview at
  ±600 px, cue (green fixation) at fixation+0.5 s after preview, gaze-
  contingent swap to clean (crwd0) target during the saccade, target 500 ms,
  probe until response (yellow=yes/8, red=no/9), 1 s ITI.
* Stimuli: `stimuli_images/Img_{item}_con{1-4}_crwd{1,2,3,4}.jpg` previews,
  `clean_crwd*/..._crwd0.jpg` targets, `Probe_images` foils; 4 crowding ×
  4 connectedness × 20 items = 320 trials; side randomized 50/50;
  probe-match (questionType) randomized.

### sub-001 (2025-05-12) — why it is a pilot

Its trigger log header reads `...ConditionLabel...` (pre-refactor format) and
preview rows log raw RGB trigger values with malformed columns — i.e. the
session ran the **old code**, in which `expTable.preview==0` trials showed a
**mirror-flipped preview** (~50% of trials) and CP_table still carried the
preview factor. Its con file is also named `sub-pilot-001.con`.
**Decision (2026-08-24): excluded from primary analyses.** Its behavioral
`.mat` (`data-before-mar-14/sub-001/stimuli/...acq-1.mat`) would allow
recovery of the flipped/unflipped split if you ever want it as a supplementary
pilot analysis.

### Practical consequences for analysis

* One pooled cohort sub-002…sub-033; no code-version covariate needed.
* sub-003's 100×100 px black trigger patch was visible top-left throughout
  its session (cosmetic; the pixel-mode trigger itself is the top-left pixel
  and worked normally). Not an exclusion criterion; noted for transparency.
* The legacy FieldTrip pipeline
  (`pipeline/field_trip_pipelines/visual_crowd_preview_pipeline`) encodes the
  **old** trigger scheme (fixation 226, preview 227, cue 228, saccade 229 in
  MATLAB 1-based indexing) and the old folder layout — do **not** reuse its
  trial definition for the current cohort. The new MNE pipeline uses the
  current mapping above.

---

## 2. MRI anatomicals

From the recruitment tracker, these participants have facility MRI IDs
(scan exists / can be fetched): sub-001 (802), sub-003 (689), sub-004 (507),
sub-005 (900), sub-006 (457), sub-007 (815), sub-009 (840), sub-010 (592),
sub-011 (505), sub-013 (842), sub-015 (902), sub-016 (576), sub-018 (800),
sub-019 (608), sub-022 (378), sub-026 (904), sub-028 (458), sub-029 (938),
sub-031 (812), sub-032 (928), sub-033 (518).
Tracker lists **no MRI** for: sub-002, 008, 012, 014, 017, 023, 027, 030.

**UPDATE 2026-08-24 (evening):** the anatomicals were added to the dataset
under `visual_crowding_preview/anat/rawdata/sub-<MRI-ID>/ses-*/anat/`
(BIDS, keyed by the 4-digit facility ID). Stage 00 now maps each cohort
subject to their MRI ID (`mri_id_map` in config) and selects one T1 per
subject: **21 subjects have T1s** (001, 003–007, 009–011, 013, 015, 016,
018, 019, 022, 026, 028, 029, 031–033).

*Selection rule:* **T1 acquired closest to the MEG session date** — active
since the facility date table `anat/rawdata/MRI_ID_VCP_Project_dates.txt`
was provided (2026-08-24, evening). The exported sidecars are themselves
date-stripped, so the date table (or a future re-export with
`AcquisitionDateTime`) is the date source. Chosen file, its acquisition
date, and the number of candidates are recorded per subject in
`manifest.csv` (`t1`, `t1_date`, `t1_n_candidates`). Examples where
closest≠latest: sub-006 → ses-03 (2025-07-03, MEG 2025-05-28), sub-001 →
ses-01 (2025-05-15, 3 days from MEG), sub-007 → ses-01 (4 days).

* sub-001 additionally has its original DICOM
  (`data-before-mar-14/sub-001/anat/`, staged to
  `visual_crowding_preview/sub-001/anat/`) and a full FreeSurfer recon at
  `data-before-mar-14/derivatives/freesurfer_output/sub-001`.

**To use individual anatomy in source analysis:** run `recon-all` on each
manifest `t1` (helper: `run_freesurfer_recons.sh`, WSL/Linux) and place
outputs under `<derivatives_root>/fs_subjects/sub-XXX`; stage 07 prefers an
individual recon over the fsaverage template automatically
(`--stage source-setup --subjects XXX` to redo just those subjects).

---

## 3. Per-subject data inventory (summary)

Machine-readable version: `<derivatives>/manifest/manifest.csv` +
`manifest_summary.json`. Highlights:

* **33 subjects** (sub-001…sub-033), all with raw + CALM-denoised `.con`
  and ≥1 `.mrk`. Sessions: 2025-05-12 → 2026-02-06 (gap Jun–Sep 2025).
* **Behavioral `.mat` (expTable, 320 trials each): 30 subjects.** Missing:
  sub-001 (old format, excluded), **sub-016**, **sub-020**.
* **Trigger logs: 32** (missing sub-020).
* **EyeLink EDF: 31** (missing sub-016, sub-020; sub-002 has a duplicate
  `Subj002 (1).edf`).
* **Laser headshape (surface+stylus): sub-001…sub-019 only**
  (`data-before-mar-14/sort elsewhere/laserscan/`; sub-017 & sub-018 share
  one scan file set `sub-017-018_*`). **Missing for sub-020…sub-033** —
  if these scans exist on the laser PC, please retrieve them; until then
  those subjects are sensor-level only (no coregistration).
* **mrk quirks:** sub-004's `250526-1.mrk` is empty/corrupt — the session's
  extra measurements (-2, -3) are used instead (config override). sub-006
  has 3 `.mrk` (first+last used); sub-025 has only 1; sub-032 has an extra
  `260206-OLD.mrk` (ignored).
* **sub-015 triggers — RECOVERED (2026-08-24):** on 2025-10-08 the trigger
  lines were merged/miswired: pulses appear on only four channels
  (224: 81, 225: 400, 227: 480, 228: 400 — sums of the logical lines),
  in both raw and denoised .con, so channel identity is lost. All pulse
  TIMES are intact, so the pipeline recovers events by regressing the
  Psychtoolbox log clock onto the pooled pulse times (offset-histogram
  initialization + iterative refinement): **320/320 previews and targets
  matched, median residual 0.26 ms**; crowding/connection taken from the
  log (cross-validated against the .mat). Enabled per-subject via
  `manifest_overrides.015.trigger_recovery` in config.
* **sub-005 coregistration:** the laser digitization is internally
  inconsistent (MEG sensors project inside the scalp even under a
  fiducials-only fit; probable stylus-point ordering error at acquisition).
  sub-005 is sensor-level only pending manual coregistration
  (`mne coreg`). sub-011's head surface is stored as
  `sub-011_laser-project.txt` (handled).
* **sub-016 — RESOLVED (2026-08-24):** its behavioral files were recorded
  under the wrong ID: `Sub-017-vcp.mat`, `Subj017.edf`, and
  `trigger_log_s017_20251023_124038.txt` are all dated 2025-10-23 —
  sub-016's session day (sub-017 ran 2025-10-30). Verified by an **exact
  320/320 positional match** between that .mat's crowding sequence and
  sub-016's MEG preview triggers (chance LCS ≈ 64%; see
  `check_016_017.py`). The manifest reassigns these files to sub-016
  (`manifest_overrides` in config). The experimenter's button-swap note
  (Red=Yes pressed as Yes=Red) is handled by recoding responses
  (`subjects.response_swapped`). sub-016 is fully usable.
* **sub-017:** consequently has NO behavioral files: its own 2025-10-30
  trigger log is an empty stub (header only) and no .mat/.edf from that
  session was found — its MEG session is complete and clean (perfect
  80/80/80/80 trigger counts) but enters **crowding-only** analyses,
  like sub-020. If the 10-30 session files still exist on the stimulus PC
  under another name/directory, they can be dropped in and the manifest
  overridden.
* **sub-020:** `.con`/`.mrk` only. Crowding conditions recoverable from MEG
  triggers; connectedness is NOT (no log, no .mat) → included in
  crowding analyses only.
* Tracker also lists several non-datasets (TROUBLESHOOTING/METAL/NO SHOW
  rows) that have no sub-ID and are not in the dataset.

## 4. Other discrepancies worth knowing

1. **Viewing distance:** code comments state 600 px = 10 dva (and
   `saccadeOffset=600`), which implies ≈0.85 m eye-to-screen with the
   ProPixx (0.472 m panel width, 1920 px). The BIDS `events.json` says
   `ScreenDistance: 1.8` — template leftover or projection-path distance?
   **Please confirm the effective viewing distance**; the manuscript
   currently reports 10° eccentricity per the code comments (0.85 m
   assumption) and flags this in Methods.
2. `task-visualcrowdpreview_meg.json` still contains bids-template values
   (275 channels, "Your Institute", RecordingDuration 1, etc.) — the KIT
   system has 208 MEG channels + 8 trigger channels in use; worth fixing
   before any data release.
3. `dataset_description.json`, `README.md`, root `events.tsv` are
   template placeholders.
4. The denoised con for sub-013/014/015/019…033 were (re)generated in
   batches on 2026-01-23 and 2026-03-14 (file mtimes) — consistent with the
   tracker's "File Denoised" backlog being cleared after collection.

## 5. Recommendations

* Retrieve laser scans for sub-020…033 and remaining T1s (21 tracker IDs).
* Recover sub-017 (session 2025-10-30) and sub-020 `.mat` + `.edf` from the
  stimulus PC if still present (working directory or MATLAB autosaves) —
  they currently cannot contribute connectedness/behavioral analyses.
  (sub-016's files were recovered by reassignment; see §3.)
* Fix the BIDS sidecars (see §4) before publication/data sharing.
* Keep `data-before-mar-14` untouched as provenance; the MNE pipeline reads
  only via the manifest, so reorganization later is safe.
