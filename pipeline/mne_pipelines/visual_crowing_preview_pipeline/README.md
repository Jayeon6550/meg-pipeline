# Visual Crowding Preview — MNE-Python pipeline

MEG analysis pipeline for the Arabic Visual Crowding Preview study
(PI: D. Melcher; NYU Abu Dhabi NeuroWaves/PAC Lab). KIT 208-channel MEG +
EyeLink, gaze-contingent preview paradigm, 4 crowding × 4 connectedness
levels, 320 trials/subject, sub-002…sub-033 (sub-001 = pilot, excluded).

Companion documents in this folder:
* `AUDIT_REPORT.md` — data & experiment-code audit (code-change history
  between participants, MRI availability, per-subject inventory).
* `literature_review_vcp.md` — annotated bibliography for the manuscript.
* `manuscript/` — the paper draft and final figures.

## Quick start

```powershell
cd C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\visual_crowing_preview_pipeline
$py = "C:\ProgramData\mne-python\1.9.0_0\python.exe"   # full MNE 1.9 stack

& $py run_pipeline.py --stage audit          # -> derivatives/manifest
& $py run_pipeline.py --stage behav-convert  # MATLAB: EXP.data -> CSVs
& $py run_pipeline.py --stage events         # triggers + log + expTable merge
& $py run_pipeline.py --stage preproc        # filter+ICA+epochs (heavy)
& $py run_pipeline.py --stage evoked
& $py run_pipeline.py --stage sensor-stats
& $py run_pipeline.py --stage source-setup   # fsaverage template coreg
& $py run_pipeline.py --stage inverse
& $py run_pipeline.py --stage source-stats
& $py run_pipeline.py --stage behavior
& $py run_pipeline.py --stage report
```

Any stage accepts `--subjects 009 024 ...` (zero-padded). `--stage all`
runs everything after `behav-convert`.

## Configuration

Everything lives in `config.yaml`: paths (`bids_root` on Box,
`derivatives_root` local by default to spare Box sync — override with the
`VCP_DERIV` environment variable), subject in/exclusions, trigger map,
filter/ICA/epoch/stat parameters, and per-subject `manifest_overrides`.

## Design & trigger scheme (current cohort)

| KIT ch | MNE name | Event |
|---|---|---|
| 224 | MISC 001 | experiment start |
| 225 | MISC 002 | fixation confirmed |
| 226–229 | MISC 003–006 | preview onset, crowding level 1–4 |
| 230 | MISC 007 | target onset (post-saccadic clean word) |
| 231 | MISC 008 | probe onset |

Connectedness (con1–4) is **not** in the MEG triggers; stage 02 recovers it
by aligning the MEG preview sequence with the Psychtoolbox trigger log and
the expTable (LCS alignment on the crowding sequence; agreement is verified
and reported in each subject's `events/sub-XXX/sub-XXX_qc.json`).

## Stages

| Stage | Module | Output (under `derivatives_root`) |
|---|---|---|
| audit | `vcp/s00_audit.py` | `manifest/manifest.csv`, summary json |
| behav-convert | `matlab/convert_mat_tables.m` | `behav/sub-XXX_expTable.csv`, `demographics.csv` |
| convert-qc | `vcp/s01_convert.py` | info/dig QC + PSD per subject |
| events | `vcp/s02_events.py` | `events/sub-XXX_events.npy`, `_metadata.tsv`, `_qc.json` |
| preproc | `vcp/s03_preprocess.py` | `epochs/sub-XXX_..._lock-{preview,target}-epo.fif`, `ica/` |
| evoked | `vcp/s05_evoked.py` | per-condition `-ave.fif` + group grand averages |
| sensor-stats | `vcp/s06_sensor_stats.py` | `stats_sensor/cluster_table.tsv`, masks, figs |
| source-setup | `vcp/s07_source_setup.py` | `source/sub-XXX-{trans,src,bem-sol,fwd}.fif` |
| inverse | `vcp/s08_inverse.py` | dSPM STCs (fsaverage), ROI time courses |
| source-stats | `vcp/s09_source_stats.py` | `stats_source/roi_stats.tsv`, whole-brain clusters |
| behavior | `vcp/s10_behavior.py` | `behavior/*.tsv`, mixed-model summaries, figs |
| report | `vcp/s11_report.py` | per-subject + group HTML reports |

## Analysis logic (summary)

* **Preprocessing**: CALM-denoised `.con` → 0.1–40 Hz band-pass → robust
  bad-channel detection + interpolation → ICA (picard, 30 comps; ECG via
  CTPS; ocular via two most-anterior MEG sensors as EOG proxies) →
  epochs decimated to 250 Hz.
* **Epochs**: preview-locked (−0.3…0.8 s, baseline −0.2…0 s) and
  target-locked (−0.3…0.6 s, **per-trial pre-preview baseline** to avoid
  saccade-contaminated baselines). Adaptive peak-to-peak rejection
  (median + 6·MAD).
* **Sensor stats**: per-subject linear slopes across crowding (and
  connectedness) levels → spatio-temporal cluster one-sample tests;
  interaction via difference-of-differences; hemifield paired contrast.
* **Source**: fsaverage template coregistered rigidly to each subject's
  laser headshape (individual FreeSurfer recons used automatically when
  present in `fs_subjects/sub-XXX`), ico-4 src, single-layer BEM, dSPM,
  morph to fsaverage, aparc ROI time courses; group cluster tests + ROI
  rmANOVAs.
* **Behavior**: accuracy, log-linear d′, RTs, saccade latency and preview
  duration from the merged metadata; 4×4 rmANOVAs + linear mixed models.

## Data caveats baked into the pipeline

* sub-016: response buttons swapped → recoded (config `response_swapped`).
* sub-020: no `.mat`/log → crowding-only analyses.
* sub-017/018 share one laser scan; sub-020…033 have no laser scan yet →
  sensor-level only until scans are retrieved.
* sub-001: pilot (pre-refactor task version), excluded.

See `AUDIT_REPORT.md` for the complete story.
