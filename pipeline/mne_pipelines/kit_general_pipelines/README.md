# NeuroWaves KIT general pipeline

Generic, YAML-driven pipeline for processing **MEG data** acquired on the **KIT system** at NYUAD. Each numbered script in this folder is one stage; together they take raw `.con` recordings through CALM noise reduction in MEG160, KIT→FIF conversion, filtering, event extraction, epoching, and manual MRI coregistration. Report rendering is controlled by the YAML `reports` block.

The pipeline is **dataset-agnostic** — point a YAML config at any BIDS-organized KIT MEG dataset and the same scripts work. The KidLang study is one example configured under `pipeline_config_files/kidlang_config.yml`.

---

## I just want to run it — where do I start?

→ **[`SETUP.md`](SETUP.md)**: Conda installation walkthrough for Windows, macOS, and Linux, with troubleshooting.

[`environment.yml`](environment.yml) is the dependency recipe for this folder.
It creates the `neurowaves` environment, including the KIT GUI, MRI/3-D plotting
support, and Quarto. The separate FreeSurfer/WSL setup is described in §4
of `SETUP.md`.

## The pipeline console

`pipeline_console.py` is a window that shows where every recording of a
dataset stands and launches the stages:

```bash
python pipeline/mne_pipelines/kit_general_pipelines/pipeline_console.py -c pipeline_config_files/kidlang_config.yml
```

(launch entry "(Kidlang) Pipeline console (GUI)"). It orchestrates the scripts
and never re-implements them: the **Recordings**, **Subjects** and **Group**
tabs are read from the summary CSVs the stages write (green = done, yellow = a
person must review, orange = check the warning, red = error, grey = nothing yet;
double-click a cell for the rows behind it), the **Run a stage** panel runs the
stage's script as a separate process with the chosen options and streams its
output into the **Log** tab (the exact command is shown and can be copied), and
the **Markers** tab previews the marker pairing of a subject and writes the
`scans.tsv` draft. A stage that opens windows (2, 7, 8, 14, 15) runs in
its own process, so a GUI crash never takes the console down. The toolbar opens
the config, the derivatives folder and the rendered report. The config path
and the interpreter are remembered between sessions.

---

## The pipeline stages

| # | Script | Reads | Writes (under `<bids_root>/derivatives/`) |
|---|---|---|---|
| 0 | `0-kit_meg160_calm_noise_reduction.py` (MEG160, Windows; its windows open by themselves) | raw `.con` (no `proc`) | the noise-reduced recording **in the dataset**, next to the original: `sub-*/[ses-*/]meg/*_proc-CALMnoisereduction_*meg.con`; under `0-kit_meg160_calm_noise_reduction/`: `calm_summary.csv`, `sub-*/*_calm.json` (provenance), `*_calmweights.txt` |
| 1 | `1-kit_count_sanity_check_single_channel.py` | raw `.con`, `events.csv` | `1-kit_count_sanity_check_single_channel/sanity_check_overview.csv` |
| 2 | `2-kit_con_to_fif.py` (KIT-to-FIFF GUI, one window per recording) | `.con`, `.mrk`, ELP, HSP, optional `scans.tsv` marker pairs | `2-kit_con_to_fif/sub-*/*_desc-rawkit_raw.fif` (+ `_marker_selection.json`), `kit2fiff_summary.csv`, `coreg_rms_*.csv/png` |
| 3 | `3-kit_compute_events_single_channel.py`, `3-kit_compute_events_multi_channel.py`, or `3-kit_compute_events_STI014.py` | raw `.con` + events JSON (single/multi channel) or step-2 `.fif` (STI 014) | Branch-specific `.eve` files, detail tables, and optional plots |
| 4 | `4-kit_photodiode_timing.py` (run after stage 3, for datasets whose `events.json` declares a photodiode) | raw `.con` (photodiode channel) + stage-3 `*_events_detail.tsv` (single-channel or multi-channel, after `TriggerMode`) + `events.json` (`Photodiode`, and `Modality` / `PhotodiodePatch` per line in `TriggerChannels` or per code in `TriggerCodes`) | `4-kit_photodiode_timing/sub-*/*_desc-<desc>_events.eve` (visual events moved to the photodiode onset), `*_events_detail.tsv` (delay of every pulse), `*_desc-photodiodetiming.json`, `figures/*_desc-photodiodelag.png`, `photodiode_summary.csv`, `photodiode_dataset_summary.csv` (mean, SD, median, MAD, IQR of the delay over the dataset) |
| 5 | `5-kit_fif_plot_headshape_sensor_alignment.py` (QC of the conversion) | step-2 `.fif` with digitizer and device-to-head transform | `5-kit_fif_plot_headshape_sensor_alignment/sub-*/*.png`, `alignment_summary.csv` |
| 6 | `6-kit_head_movement.py` (head movement between marker measurements) | stage-2 summary (marker pairs), `.mrk` files, `scans.tsv` or `.con` headers for the times | `6-kit_head_movement/sub-*/*_desc-headmovement.png`, `head_movement_summary.csv`, `head_movement_markers.csv` |
| 7 | `7-kit_detect_bad_channels.py` (GUI: inspect, automatic candidates, confirm) | step-2 `.fif` | `7-kit_detect_bad_channels/sub-*/*_desc-badchannels.json` (human decision), `*_desc-badchannels_metrics.tsv`, `figures/*.png`, `bad_channels_summary.csv` |
| 8 | `8-kit_ica.py` (GUI: COGNESTIC ICA, proposals reviewed in MNE's source browser) | step-2 `.fif` + stage 7 record | `8-kit_ica/sub-*/*_desc-ica_ica.fif` (solution incl. exclusions), `*_desc-ica.json`, `*_desc-ica_scores.tsv`, `figures/*.png`, `ica_summary.csv` |
| 9 | `9-kit_apply_filters.py` | step-2 `.fif` + stage 7 and 8 records | `9-kit_apply_filters/sub-*/*_desc-filtered_raw.fif` with `info['bads']` set and the reviewed ICA applied (+ `.json` provenance) |
| 10 | `10-kit_evoked_response_single_channel.py` | stage-9 `.fif` (bad channels, ICA and filters already applied) + `.eve` | `10-kit_evoked_response_single_channel/sub-*/*_ev<code>_epo.fif`, `*_ave.fif` + `*_ave.json` (input, bad channels, ICA, kept/dropped epochs per condition, peaks), `figures/*_ev<code>_desc-{evokedjoint,epochsimage,droplog}.png`, `epochs_evoked_summary.csv` |
| 11 | `11-kit_time_frequency.py` | stage-10 `*_epo.fif` | `11-kit_time_frequency/sub-*/*_cond-*_desc-{power,itc}_tfr.npz` (+ `.h5` with h5io), `*_desc-bandpower.tsv`, `*_desc-timefrequency.json`, `figures/*` (power, ITC, band time courses, band topomaps), `time_frequency_summary.csv` |
| 12 | `12-kit_sleep_spectra.py` | stage-9 filtered FIF (or stage-2 FIF) of `spectra.tasks`, `scans.tsv` for the session clock | `12-kit_sleep_spectra/sub-*/[ses-*/]*_desc-psd.tsv`, `*_desc-bandpower_*.tsv`, `*_desc-spectra.json`, `figures/*` (spectrum, band topomaps, spectrogram, band time course, session), `spectra_summary.csv` |
| 13 | `13-freesurfer_reconstruction.py` (Linux/WSL) | `sub-*/anat/*_T1w.nii[.gz]`, when present | `13-freesurfer_reconstruction/subjects/sub-*` (recon-all + `surf/lh.seghead` scalp from `mkheadsurf`), `freesurfer_summary.csv`; records template fallback when T1w is absent |
| 14 | `14-freesurfer_qc.py` (GUI: figures, metrics, flags, verdict) | stage-13 reconstructions | `bem/sub-*-head-{dense,medium,sparse}.fif` in the subject folder; `14-freesurfer_qc/sub-*/sub-*_desc-reconqc.json` (human verdict), `figures/*.png`, `freesurfer_qc_summary.csv`, `freesurfer_qc_metrics.tsv` |
| 15 | `15-kit_mri_coreg.py` (GUI) | step-2 `.fif` + stage-14-approved reconstruction or `fsaverage` | `15-kit_mri_coreg/sub-*/sub-*-trans.fif` + provenance/QA `.json`, `figures/*_desc-coregqa.png`, `coreg_summary.csv` |
| 16 | `16-kit_auto_coreg.py` (no GUI) | step-2 `.fif` digitisation + `fsaverage` | automatic template coregistration for subjects without a complete stage-15 transform: `16-kit_auto_coreg/sub-*/sub-*_trans.fif` + `.json`, scaled template `subjects/sub-*`, `figures/*_desc-autocoregqa.png`, `auto_coreg_summary.csv` |
| 17 | `17-kit_forward_model.py` | stage-15 (or 16) transform + its anatomy, stage-10 `*_ave.fif` (sensor info per recording) | `17-kit_forward_model/sub-*/sub-*_<spacing>_src.fif`, `sub-*_bem-sol.fif`, `*_desc-forward_fwd.fif` + `.json`, `figures/*_desc-forwardqa.png`, `forward_summary.csv` |
| 18 | `18-kit_inverse_solution.py` | stage-10 `*_epo.fif` (noise covariance from the baselines) + `*_ave.fif`, stage-17 forward | `18-kit_inverse_solution/sub-*/*_desc-noise_cov.fif`, `*_inv.fif`, per condition `*_cond-<name>_desc-dSPM_space-fsaverage-{lh,rh}.stc` + ROI `*_labels.tsv`, `*_inverse.json`, `figures/*.png`, `inverse_summary.csv` |
| 19 | `19-kit_source_band_power.py` (run after stage 18) | stage-10 `*_epo.fif` + the stage-18 inverse operators | `19-kit_source_band_power/sub-*/*_cond-*_band-*_desc-<method>power_space-fsaverage-{lh,rh}.stc` per recording, per subject `*_desc-<method>powerchange_*` (percent change from baseline) and `*_contrast-*_desc-<method>powermodulation_*` (100 (a - b) / (a + b)) with their movies, `*_desc-regions.tsv`, `*_desc-lateralisation.json` (trial-wise lateralisation index of two regions, a against b), `source_band_power_summary.csv` |
| 20 | `20-kit_dipole_fit.py` | stage-10 evoked, stage-18 covariance (or stage-10 epochs), stage-15/16 transform, stage-17 BEM | `20-kit_dipole_fit/sub-*/*_desc-dipole.dip`, `*_desc-dipole_timecourse.tsv`, `*_desc-dipole.json`, `figures/*` (GOF, topomaps, dipole field vs residual, location), `dipole_fit_summary.csv` |
| 21 | `21-kit_group_source.py` | stage-18 estimates | `21-kit_group_source/subjects_manifest.json`, `group/cond-*` and `group/contrast-*` STCs + ROI TSVs, `group/subjects_desc-peaks.tsv`, `group/figures/*.png`, `group_source_summary.csv` |
| 22 | `22-kit_cluster_stats.py` | stage-10 evoked (sensor level), stage-18/21 estimates (source level) | `22-kit_cluster_stats/group/<level>/contrast-*/clusters.json`, `tobs.npz`, `clusters_desc-summary_*.stc`, `cluster_subjects.tsv`, `figures/*.png`, `cluster_stats_summary.csv` |
| 23 | `23-kit_rsa_decoding.py` | stage-18/21 estimates or stage-10 evoked (RSA), stage-10 `*_epo.fif` (decoding) | `23-kit_rsa_decoding/sub-*/*_desc-rdm.npz`, `*_desc-rsa.tsv`, `*_contrast-*_desc-decoding.tsv`, `group/*`, `figures/*.png`, `rsa_decoding_summary.csv` |
| 24 | `24-kit_source_movie.py` | stage-18 estimates (individual), stage-21 averages and contrasts (group) | `24-kit_source_movie/sub-*/*_movie.{gif,html,mp4}` + `*_desc-peakframe.png`, `group/cond-*` and `group/contrast-*` likewise, `source_movie_summary.csv` |

Run stages 1–10 against the **same YAML config** (stage 4 only for a dataset with a photodiode). The anatomy comes before the
coregistration: stage 13 reconstructs every T1w and builds the scalp surface,
stage 14 puts each reconstruction in front of a reviewer, and stage 15 opens
the MNE coregistration GUI only for subjects whose reconstruction got a `pass`
or `pass_with_note` verdict (or `use_fsaverage`). Stage 15 uses `fsaverage` when
there is no T1w and no verified individual reconstruction. This is the default
missing-anatomy policy. A present T1w with an incomplete reconstruction needs
stage 13 to finish.

The numbers follow the order of execution since 2026-11-25 (events 8 → 3,
photodiode 23 → 4, and the stages after them shifted; the table of
`rename_legacy_derivatives.py` lists every change). A dataset processed
before that keeps its old folder names until
`python rename_legacy_derivatives.py -c <config.yml> --apply` renames them and
rewrites the paths in the summary tables; the report and `results.py` read the
old names meanwhile, the stages themselves do not. The FreeSurfer folders written
before the 2026-10 renumbering (`8-freesurfer_reconstruction_script`,
`7-kit_mri_coreg`) are still read when the new folder does not exist.

Stage 9 records the input FIF, the filter settings, the stage 7 bad channels
and the stage 8 ICA exclusions it applied beside each filtered output
(`<fif>.json`). An existing FIF is reused only when that provenance still
matches; a new bad-channel or ICA review makes it `existing_output_unverified`
until stage 9 is rerun with `--overwrite`. Stage 10 epochs only the filtered
FIFs that `filter_summary.csv` lists as valid: an outdated one is reported as
`blocked_unverified_filter`, a missing one as `missing_filtered_input`, and it
never falls back to the unfiltered stage-2 file by itself (`epoching.input: raw`
asks for that explicitly: bad channels applied, no ICA, no filter). The applied
bad channels and ICA components are copied into the stage-10 summary and the
`*_ave.json` record of every recording, together with the number of events,
kept and dropped epochs per condition.

Every stage keeps one summary CSV with a row per recording (per event code for
stage 10). A run restricted to some subjects (`subjects.include`,
`bids_selection`) replaces only the rows of the recordings it processed and
keeps the others, so the cohort can be processed subject by subject; later
stages and the report only accept the outputs listed in these tables.

```bash
python <stage_script>.py -c pipeline_config_files/<your_dataset>_config_file.yml
```

Each Python stage writes a timestamped copy of the config it used into its own
output folder. The standalone FreeSurfer stage records its command-line options,
host, scheduler allocation, and the FreeSurfer version available to that run in
`run_metadata.txt`.

Marker files (`task-rest_acq-<k>_space-ALS_markers.mrk`, `k` = chronological
number in the session) are paired with the `.con` recordings per session: from
the session's BIDS `scans.tsv` when it has the columns `marker_before` and
`marker_after` (the way to say that one measurement bounds several recordings,
e.g. marker, task A, task B, marker), otherwise by the chronological chain
(`n` recordings ordered by run and split, `n + 1` markers, recording `i` gets
markers `i` and `i + 1`; other counts are paired best effort with a warning).
`python 2-kit_con_to_fif.py -c <config> --write-scans-draft` writes a draft
`scans.tsv` + `scans.json` per subject and session under the stage's
derivatives folder; review, then copy them next to the data. The summary's
`mrk_pairing` column records which rule served each recording.

Stage 2 (`2-kit_con_to_fif.py`) opens one preloaded, otherwise unmodified
KIT-to-FIFF GUI per recording; a person checks every coregistration (the
automatic conversion was removed on 2026-10-20). Adjust the
alignment, press the GUI's existing **Save FIFF...** button, and accept its
pre-filled pipeline output path. Every **Browse** button opens in the folder
of the file loaded in that field (the subject's BIDS `meg` folder when empty),
and the marker **Save as** buttons start in the recording's
`derivatives/2-kit_con_to_fif/sub-*/` folder with a `.txt` name derived
from the marker file or the recording. Wait for the GUI to report the completed save,
then close it. Closing the GUI without using **Save FIFF...** does not create a
file. Outputs go under `derivatives/2-kit_con_to_fif/`. Recordings are
processed one after the other. See
`pipeline_config_files/config_template.yml` for a complete example.

You can change the marker selection and save to the same FIF again before
closing the GUI. Each click builds a FIF from the current controls. The last
completed save supplies the transform, RMS, marker-selection sidecar, and
summary row. The GUI prevents closing while saves are queued. If a later
save fails without changing the previous valid FIF, that earlier save remains
the recorded result and the failure is noted as a warning.

For a new project, copy the template config, set `project.name` to its dataset
folder name, and set `project.root_env` or `project.root_override` to the parent
folder. Use the VS Code launch entry **KIT to FIF Manual Alignment (choose
config)** and enter that YAML path, or run the manual script with `-c`. Select
a Python interpreter with `mne-kit-gui` installed. The script creates
`coreg_rms_overview.csv`, `coreg_rms_recordings.csv`, a 300 dpi PNG, and an SVG in the project's
`derivatives/2-kit_con_to_fif/` folder on its first run, even before any
FIF is saved. It rebuilds them from that project's verified saved FIF records
after each GUI window closes and at the end of every run. This includes later
resume runs, so the overview grows as recordings are saved. The report shows
the same project-specific plot. Existing FIFs are skipped by default; use
`--overwrite` only when intentionally replacing one.

The overview plots one unlabeled point per subject. A blue point has numeric
values for both axes. Each axis is the arithmetic mean of that subject's
per-recording values, weighted by recording duration. Duration is the saved Raw
sample count divided by sampling frequency; existing saves can recover it from
the matching KIT or FIF header. The horizontal axis is the RMS residual of the
HPI marker-coil fit: the distance between the coils measured by the MEG
(device space, transformed with the fitted device-to-head transform) and their
digitised positions, over the coils kept in the fit. It is the quantity the
KIT GUI minimises; the laser head shape does not enter it (the head shape vs
scalp distances are stage 15's). The vertical axis is pre/post HPI coil
displacement, the root mean square of the 3D distances between corresponding
marker positions in millimetres using coil indices checked in both sources. A
recording bounded by one marker measurement has no measurable displacement and
is excluded from that average (records saved before 2026-10-23 stored 0 mm for
such recordings; they are excluded as well). An invalid two-marker pair or an
older save without a trustworthy displacement stays unknown and is excluded
from that average. If a subject has no known
displacement, its point appears at the baseline with a distinct marker to show
that the vertical value is unknown, not measured zero. The displacement is a
marker-based estimate of change between acquisitions, not a direct measure of
motion during the MEG recording. `coreg_rms_overview.csv` stores one row per
subject, and `coreg_rms_recordings.csv` retains the individual measurements,
durations, and marker status for review. `coreg_rms_group_stats.csv` holds the
cohort statistics (n, mean, SD, median, min, max) of both quantities at the
subject level (the plotted values) and at the recording level; the plot shows
the subject-level mean as dashed lines with a shaded ± 1 SD band and prints
the mean ± SD in a corner box, the console prints the same line after each
overview refresh, and the report shows the full table under "Cohort
statistics".

### CALM noise reduction in MEG160 (stage 0)

`0-kit_meg160_calm_noise_reduction.py` replaces the manual routine (open the
recording in MEG160, **Edit > Noise Reduction**, accept the pre-filled CALM
values, Execute, save under a new name). For every raw `.con` selected by
`subjects` and `bids_selection` it starts MEG160 (`offlineMeg160E.exe`, bundled
in [`meg160/`](meg160/README.md)) on the recording, opens the Noise Reduction
dialog, keeps the values MEG160 pre-fills (on the NYUAD KIT: CALM on the
environmental noise of the MEG channels, references 208, 209, 210, fixed range
over the whole recording) or sets the ones given in `calm.parameters`,
confirms the time estimate, and saves with **File > Save As** ("with Data
Part") as

```
sub-<id>[_ses-<id>]_task-<task>[_acq-<a>][_run-<r>]_proc-CALMnoisereduction[_split-<s>]_meg.con
```

next to the original, which is never changed. That is the file later stages
select with `bids_selection.processings: [CALMnoisereduction]`. MEG160 has no
batch command for the noise reduction (its macros and its automation interface
lack one, see `meg160/README.md`), so the stage operates MEG160's own windows
with Windows messages: MEG160 windows open and close by themselves while it
runs; the keyboard and mouse stay free, but do not use MEG160 at the same
time (both would share `C:\Meg160\TempFiles`; the stage refuses to start when
MEG160 is already open). A message box MEG160 shows outside this sequence (an
error) stops that recording with its text in the summary.

- **Selection.** The inputs are the files without a `proc` entity:
  `bids_selection.processings` and its exclude are ignored by this stage; all
  other selectors (`subjects`, `sessions`, `tasks`, `runs`, `splits`, ...,
  `exclude`) apply. `sub-emptyroom` is included so the empty-room recordings get
  the same noise reduction as the data; put it in `subjects.exclude` to leave it
  out.
- **Existing CALM files** are kept: `skipped_existing_output`, with
  `origin: outside_stage_0` when there is no provenance (made by hand earlier,
  settings unknown). `--overwrite` redoes them; the old file is moved to
  `derivatives/0-.../replaced/` and deleted only after the new one passed the
  check (restored otherwise). A raw file that changed after its CALM file was
  made is reported as `existing_output_unverified`.
- **Check.** Each output is read in MNE and compared with its input on the
  first and last 10 s: same channels, sampling rate and sample count, every
  head sensor changed, reference and trigger channels identical, the change of
  every head sensor a linear combination of the reference channels plus a
  constant with the same weights at the start and the end (the CALM model:
  at most 0.5 A/D counts RMS left on every sensor, `calm_residual_rms_counts`;
  real CALM files leave the 0.29 counts of integer rounding), and the median
  MEG RMS before and after.
- **16-bit overflow.** MEG160 stores 16-bit samples without saturating: where
  the noise-reduced value leaves the range it is stored 65536 counts off, i.e.
  sign-flipped (also when the CALM file is made by hand). The check counts
  these samples over the whole recording (`overflow_channels`,
  `overflow_samples`, per channel in the JSON) and warns; mark those channels
  bad in stage 7. `calm.on_overflow: fail` rejects such files instead. An output that fails (or an incomplete one after a
  MEG160 error) is moved to `derivatives/0-.../failed/` so no later stage picks
  it up. `--no-verify` or `calm.verify: false` skips the comparison.
- **Provenance.** Per recording `<output>_calm.json` (input and output size and
  time, the values in the dialog when Execute was pressed and the ones MEG160
  had pre-filled, the MEG160 executable and `C:\Meg160\AppInfo\DenoiseConfig.txt`
  SHA-256, timings, check results) and `<output>_calmweights.txt` (MEG160's CALM
  weights per channel). A recording whose settings differ from the first one of
  the run gets a warning.
- **Flags.** `--dry-run` lists what would be processed; `--overwrite`;
  `--no-verify`; `--check-existing` runs the check on existing CALM files too
  (a file that is not noise-reduced becomes `existing_output_not_calm`; the
  `script-testing-dataset` CALM file of `sub-test1_task-400events` is a
  byte-identical copy of the raw file); `--install-meg160-home` creates `C:\Meg160` (MEG160's settings
  folder) from the bundled copy on a computer that has none.

Timing on the lab laptop: a 14-minute recording (436 MB) takes about 30 s.

### Bad channel detection (stage 7)

`7-kit_detect_bad_channels.py` establishes the bad-channel list of each
stage-2 recording for the rest of the pipeline. **No channel is labelled bad
by an algorithm**: the stage runs three passes per recording, in this order.

1. **Manual inspection (GUI).** MNE's raw-data browser (`raw.plot`, Qt
   backend via `mne-qt-browser`, which must be installed: the matplotlib
   fallback is far too slow; run without the debugger, Ctrl+F5) opens on the
   207 KIT head gradiometers
   (MNE type `mag`; the 16 reference magnetometers and MEG 092 are `ref_meg`
   and never analysed). To open in seconds instead of preloading a 40-minute
   recording, the browser shows a compact *review copy*: the first
   `bad_channels.review.cut_duration_s` (20 s) of each automatic segment
   (8 cuts, 2:40 in total, at the positions the checks analyse), band-passed
   once with `bad_channels.bandpass` and resampled to
   `bad_channels.review.resample_hz` (150 Hz), joined end to end, shown
   `review.n_channels` (40) channels and `review.window_s` (10 s) per page.
   The stage forces the browser's antialiasing to `review.antialiasing`
   (off: mne-qt-browser restores it from QSettings, and with Qt 6 software
   rendering antialiased traces cost seconds per redraw) and passes
   `review.use_opengl` (GPU drawing, fast even with antialiasing). Each cut
   starts with an annotation giving its position in the recording and MNE
   marks the joins (`BAD boundary`); `review.whole_recording: true` shows the
   full recording instead. Only human-provided marks are pre-set:
   `info['bads']` of the FIF and the YAML `bad_channels.manual[subject]`
   list. Click a channel name to mark it bad (grey) or unmark it; close the
   window to continue. The reviewer sees no automatic result yet, so this
   pass is unbiased.
2. **Automatic checks.** On evenly spaced segments (`bad_channels.segments`,
   default 8 x 60 s) the stage computes, per channel (in an interactive run
   this happens in a separate process while the reviewer inspects, with BLAS
   threads capped so the browser stays responsive; about 40 s per KidLang
   recording with the default checks):

   | Check | MNE function / metric | Flags a channel when |
   |---|---|---|
   | flat, peak | `mne.preprocessing.annotate_amplitude` on unfiltered data (consecutive-sample peak-to-peak) | below `flat.threshold_t` or above `peak.threshold_t` for more than `bad_percent` of a segment, in at least `min_segment_fraction` of the segments |
   | variance | robust z-score (median/MAD across channels) of log10 standard deviation, 1 to 40 Hz, resampled | abs(z) >= `variance.z_threshold` |
   | psd | robust z-score of mean log power in `psd.fmin`-`psd.fmax` (Welch) | abs(z) >= `psd.z_threshold` |
   | line_noise | mains power relative to neighbouring bands (dB), robust z-score | z >= `line_noise.z_threshold` and ratio >= `line_noise.min_db` |
   | lof | `mne.preprocessing.find_bad_channels_lof` (Local Outlier Factor, MNE >= 1.7) | median outlier factor >= `lof.threshold` |
   | maxwell | `mne.preprocessing.find_bad_channels_maxwell` with `ignore_ref=True` (opt-in via `maxwell.enabled: true`; experimental on KIT, no fine calibration, ~40 s per segment) | flagged noisy in at least `min_segment_fraction` of the segments; its flat list feeds the flat check |

   A channel becomes a **candidate** when it is flat, or when at least
   `bad_channels.decision.min_detectors` (default 2) of the other checks
   agree; channels in `bad_channels.ignore_detected[subject]` are never
   proposed. Candidates are proposals, nothing more. A rerun with unchanged
   input and detection settings reuses the saved metrics and re-applies the
   current decision rule and ignore list to them; candidates that appear
   this way after a review are put to the reviewer in pass 3 (headless runs
   only report them as unseen).
3. **Human confirmation (GUI).** When there are candidates the reviewer did not
   already mark, the stage opens the saved PSD, metric and trace figures and an
   interactive PSD (click a trace to print its name), prints each candidate's
   metrics, and reopens the browser with the reviewer's marks plus the
   candidates pre-set. Keeping a candidate marked confirms it; clicking its
   name rejects it. The channels still marked when the browser closes, plus
   the YAML `manual` list, are the decision.

Per recording the stage writes `<entities>_desc-badchannels.json` (final
list, candidates, per-detector lists, inspection / confirmed / rejected with
timestamps, `review_status`, settings, input identity, estimated rank),
`<entities>_desc-badchannels_metrics.tsv` (every metric for every channel)
and four figures (PSD, metric scatter, sensor map, bad channels against their
nearest neighbours). `bad_channels_summary.csv` has one row per recording
with `inspection_bads`, `candidates`, `confirmed`, `rejected`,
`review_status` and `final_bads`; it is rewritten after every recording
(rows of other recordings are kept, so the stage can be run subject by
subject or interrupted) and the report is refreshed in the background after
each reviewed recording, so the report follows the reviews.

Flags: `--no-gui` computes the candidates only and labels nothing
(`review_status: pending`; the figures and tables are still written, so a
batch run on a server can precompute the evidence and the GUI run afterwards
only confirms); `--review-all` redoes both passes for reviewed recordings,
starting from the previous decision; `--reset-review` discards reviews;
`--overwrite` recomputes metrics (reviews are kept); `--no-plots` skips
figures. Rerunning with unchanged input and detection settings reuses the
saved metrics. `bad_channels.review.scaling_t` sets the browser trace
scaling, `review.cut_duration_s` / `review.resample_hz` / `review.whole_recording`
what the browser shows. VS Code entries: **(Kidlang) Bad channels: inspect + confirm
(GUI)**, **candidates only (no GUI)**, **redo all reviews (GUI)**.

Stage 9 reads the record through `utilities.final_bad_channels_for_recording`,
writes the list into `info['bads']` of the filtered FIF, stores it in the
provenance sidecar and the `bad_channels` column of `filter_summary.csv`, and
reports an existing filtered FIF as `existing_output_unverified` when the list
changed (rerun stage 9 with `--overwrite`). For a recording whose candidates
are still `pending`, stage 9 applies only the human-provided channels and
warns. ICA and epoching inherit the bad channels from the FIF. The report
explains every pass, every check and its parameters with the values used in
the run, then shows the summary table and, per recording, the candidates'
metrics, the review outcome and the figures in a collapsed block.

### ICA artefact decomposition (stage 8)

`8-kit_ica.py` follows the COGNESTIC recipe
(`08_EEG_MEG/A_1_Artifact_Correction.ipynb`, after the MNE ICA tutorial):
the 207 gradiometers minus the stage 7 bad channels are copied and
band-pass filtered between `ica.fit.l_freq` and `ica.fit.h_freq` (1 to
40 Hz; COGNESTIC only high-passes because its sample data was already 0-40
Hz, whereas broadband KIT data would need ~90 components and a fit of tens
of minutes), `ICA(n_components=0.9,
method="fastica", max_iter="auto", random_state=97)` is fitted with
`decim`, `find_bads_ecg` (synthetic ECG from the MEG average, correlation,
z-score threshold `auto`) and, when channels are configured,
`find_bads_eog` (and optionally `find_bads_muscle`) propose components,
and the solution is applied to the **unfiltered** data. **No component is
removed without a human**: the review opens the component topographies
(click one for its properties), the match scores, the properties of the
proposed components, the sources of the heartbeat-locked average and a
before/after overlay, then MNE's source browser (`plot_sources`, on
`ica.review.n_cuts` cuts of the high-passed data) with the proposals
pre-marked; clicking a component name toggles it, closing the window
decides. The solution is saved with `ica.save` including `exclude`
(`<entities>_desc-ica_ica.fif`), next to `<entities>_desc-ica.json`
(proposals, scores, review, settings, input identity),
`<entities>_desc-ica_scores.tsv` and the figures; `ica_summary.csv` is
rewritten after every recording and the report refreshed in the background.
While one recording is reviewed the next one is fitted in a background
process. Flags: `--no-gui` (fit and propose only, `review_status: pending`),
`--review-all`, `--reset-review`, `--overwrite` (refit), `--no-plots`,
`--save-cleaned` (also write `<entities>_desc-icaclean_raw.fif`, large).
VS Code entries: **(Kidlang) ICA: fit + review (GUI)**, **fit only (no
GUI)**, **redo all reviews (GUI)**.

Stage 9 reads the record through `utilities.final_ica_for_recording` and
applies the reviewed exclusions (`ica.apply`) after marking the bad channels
and before filtering, so no second copy of the raw data is needed; the
exclusions go into the provenance sidecar and the `ica_excluded` /
`ica_source` columns of `filter_summary.csv`, and a filtered FIF whose
exclusions changed is reported as `existing_output_unverified`. For a
pending recording only the `manual_exclude` components are removed and
stage 9 warns.

### FreeSurfer reconstruction on WSL or Linux/HPC (stage 13)

Stage 13 is a Python job. On this Windows setup, the VS Code launch entry forwards
the run into Ubuntu-22.04 on WSL, where FreeSurfer is installed. The Python
runner also works directly on Linux/HPC. It uses one T1 image from the subject's
`anat/` folder or a `ses-*/anat/` folder when present:

```bash
python3 13-freesurfer_reconstruction.py \
  -c pipeline_config_files/kidlang_config.yml
```

The BIDS root and subject selection come from the YAML `project` and `subjects`
blocks. The launch entry does not pass subject IDs. An empty `subjects.include`
processes all BIDS subjects; `subjects.exclude` is always applied. Stage-specific
settings are also in the YAML:

```yaml
freesurfer:
  enabled: true
  missing_anat: fsaverage   # or error; template is used only if no T1w exists
  subjects_dir: null       # default: derivatives/13-freesurfer_reconstruction/subjects
  freesurfer_home: null    # use environment or auto-discover a Linux install
  license_file: null       # use FS_LICENSE when null
  jobs: null               # auto-plan from available CPU/RAM; number overrides
  threads_per_subject: null # auto-plan from available CPUs; 1 disables OpenMP
  force: false
  dry_run: false
  auto_cw256: true         # retry FOV > 256 with -cw256 (11 checks the crop)
  scalp_surface: true      # mkheadsurf -> surf/lh.seghead after recon-all
  scalp_threshold: 20      # mkheadsurf -thresh1/-thresh2 (MNE's default)
```

For the VS Code Windows/WSL launch entry, set `MEG_DATA` in the environment
before opening VS Code to the directory that contains the dataset folder (for
example, the parent of `kidlang`). The launch uses the currently selected
Python interpreter. It defaults to the `Ubuntu-22.04` WSL distro; set
`FREESURFER_WSL_DISTRO` before opening VS Code if FreeSurfer is installed in a
different distro. On Linux/HPC, launch the Python script directly.

When both values are `null`, the runner detects the CPU and memory available to
the current process at launch, including Linux affinity/cgroup and Slurm
allocation limits where present. The plan is recalculated on every computer
and run; no CPU count or RAM total is tied to the development machine. It leaves
one CPU and at least 10% (or 2 GiB) of RAM available. The memory budget allows
8 GiB for the first subject and 4 GiB for each additional concurrent subject, following
[FreeSurfer's system requirements](https://surfer.nmr.mgh.harvard.edu/fswiki/SystemRequirements).
It keeps one CPU free, then spreads the remaining CPUs across as many
memory-safe subject jobs as possible. A single selected subject can use most
available CPUs through `recon-all -openmp`; with multiple subjects the runner
combines subject jobs and OpenMP threads to keep CPU use high. Use `--jobs` /
`--threads` or the YAML values to override the plan. recon-all can use
substantial RAM.

The script resumes incomplete FreeSurfer subjects. It skips an existing subject
only when `scripts/recon-all.done` exists, `recon-all.error` does not, the final
recon-all log records a successful completion, and all required MRI, surface,
annotation, and statistics outputs are nonempty. Use `--force` to rerun a
verified subject without deleting it, or `--dry-run` to validate discovery and
resource settings. Select subjects through `subjects.include` / `subjects.exclude`
in the config. Every invocation writes a
per-run summary, metadata, and per-subject logs under
`derivatives/13-freesurfer_reconstruction/runs/`; the latest summary is
also copied to `derivatives/13-freesurfer_reconstruction/freesurfer_summary.csv`.
FreeSurfer reconstructions default to
`derivatives/13-freesurfer_reconstruction/subjects`; override this with
`--subjects-dir` or the config's `freesurfer.subjects_dir`. Each run also saves
the resolved config as `runs/<run-id>/config.yml`. During reconstruction, live
FreeSurfer output is printed with a subject prefix while the full output is
saved to that run's subject log; a quiet job reports a heartbeat every 30 seconds.
Each subject log and summary row records the run's FreeSurfer version and the
build stamps found in that subject's `recon-all.log`. The report displays both,
so previously completed or resumed subjects retain their actual reconstruction
version history even if the installed version later changes.
If FreeSurfer reports a field of view above 256, the kidlang config's
`freesurfer.auto_cw256: true` resumes that subject with `-cw256` (or retries
once when the error occurs during a fresh run). Before the retry, the script
preserves a cached oversized `mri/orig.mgz` under the subject's
`scripts/nw_cw256_backups/` directory so FreeSurfer recreates it with the crop.
The source T1 and `mri/orig/001.mgz` remain in place. [FreeSurfer crops](https://surfer.nmr.mgh.harvard.edu/fswiki/Edits#cw256) the conformed
image to a 256 field of view; stage 14 measures whether the scalp touches
the cropped volume's faces and shows the full-FOV coverage to the reviewer. This option is off unless enabled
in the config. A batch with any failed subjects writes its summary and exits with
code 1; the console lists the failed subjects and reasons.

After each verified reconstruction (including skipped, already complete ones)
the stage creates the scalp surface `surf/lh.seghead` with
`mkheadsurf -subjid <subject> -srcvol T1.mgz -thresh1 20 -thresh2 20`, the call
MNE's `make_scalp_surfaces` makes, when it is missing or older than
`mri/T1.mgz`. The MNE coregistration GUI fits the head shape to this surface.

### Reconstruction QC (stage 14)

`14-freesurfer_qc.py` runs on Windows in the MNE environment. Per subject it
checks completion and the scalp surface, writes MNE's
`bem/<subject>-head-{dense,medium,sparse}.fif` from `lh.seghead`
(`mne.bem.make_scalp_surfaces`, no FreeSurfer needed), computes metrics
(surface holes / Euler number, Talairach QA and FreeSurfer's buckner40 z,
volumes, thickness, area, grey/white contrast, white-matter SNR, scalp clipping
at the volume faces, scalp-to-pial distance, scalp mesh topology), flags
candidates (robust z within the cohort, `freesurfer_qc.outlier_z`, and absolute
rules), draws the evidence (coverage, white/pial/scalp contour mosaics, brain
mask, aseg, 3-D), and opens one review window per subject. The reviewer records
`pass`, `pass_with_note`, `fail_needs_edit` or `use_fsaverage` (a note is needed
for all but `pass`); buttons open an interactive 3-D view or freeview in WSL.
Flags never decide. A verdict is tied to `recon-all.done`, `T1.mgz`,
`lh.seghead` and the dense head surface and is asked again when they change.
`--no-gui` computes everything and leaves verdicts `pending`; `--review-all`
reopens reviewed subjects; `--reset-review` discards GUI verdicts;
`freesurfer_qc.override` records a verdict in the YAML.

### MEG-MRI coregistration (stage 15)

`15-kit_mri_coreg.py` opens the MNE coregistration GUI per subject with the
stage-14-approved reconstruction (`coregistration.require_mri_qc: true`). Set and
save the MRI fiducials (`bem/<subject>-fiducials.fif`), fit, and save the
transform to the printed path. A transform is reused without the GUI while its
provenance (instance FIF, `T1.mgz`, `recon-all.done`, head surface, 11 verdict)
matches; `--redo` reopens the GUI and `--qa-only` only recomputes the QA. After
each transform the stage computes the head-shape-to-scalp distances
(`mne.dig_mri_distances`), the digitised-vs-MRI fiducial distances and a 3-D QA
figure, and `coreg_summary.csv` keeps one row per subject across runs.

### Subjects without a T1w image

The default `freesurfer.missing_anat: fsaverage` uses the shared `fsaverage`
MRI template only for subjects with no subject-level or session-level T1w image
and no verified individual reconstruction. Set it to `error` to stop when
neither an individual reconstruction nor a T1w image is available.
Stage 13 records `template_fsaverage` for them and does not run `recon-all` or
pretend a subject-specific reconstruction exists. Stage 15 opens the manual MNE
coregistration GUI with `fsaverage` and the subject's MEG data. It uses a
Windows-readable template, fetching one under
`derivatives/15-kit_mri_coreg/subjects/fsaverage` if the FreeSurfer copy is
inaccessible to the GUI. Save a distinct `sub-<label>-trans.fif` for each MEG
subject; do not reuse a transform or overwrite the shared template fiducials.
Use the template directory printed by stage 15 together with that transform in
later source analysis. Inspect the head shape alignment in the GUI. An adult
template may fit a child's head poorly and may need scaling. A subject with a
present T1w and a failed FreeSurfer run is still treated as an incomplete
individual reconstruction.

### Source analysis, statistics and multivariate analyses (stages 11, 12 and 16 to 24)

The source stages read the same YAML and follow the same conventions (merged
summary tables, JSON provenance per output, report refresh). Their primary
parameters live in the `source`, `stats`, `rsa` and `decoding` blocks, and the
conditions are named once in `events.conditions` (event code → name and factor
levels such as `task` and `condition`; factor selectors like
`{condition: phrase}` expand to every condition with that level in contrasts
and condition lists).

- **13** gives every subject a head-to-MRI transform without a GUI
  (`mne.coreg.Coregistration`: fiducial fit, ICP on the laser head shape,
  3-axis scaling of `fsaverage`, outliers beyond `omit_distance_mm` dropped and
  refitted; `mne.scale_mri` writes the scaled template as `sub-<label>`). It is
  the fallback for subjects without an MRI or a stage 14 verdict; a complete stage-15
  transform always wins (`source.coregistration: manual_then_auto`).
- **9** builds the source space (`ico4`), the single-layer BEM and one forward
  per recording (`make_forward_solution(..., ignore_ref=True)`: the KIT
  reference magnetometers stay out of the model).
- **10** computes the noise covariance from the baselines of the stage-10 epochs
  (best of `shrunk`, `diagonal_fixed`, `empirical`), the inverse operator
  (`loose 0.2`, `depth 0.8`), one dSPM estimate per condition (`snr 3`),
  morphs it to `fsaverage` and extracts `aparc` ROI time courses.
- **11** averages per subject (nave-weighted over recordings) and over
  subjects: grand averages, contrasts (`source.group.contrasts`) and ROI time
  courses with SEM; next to them the individual values (every subject's peak
  per condition and contrast in `group/subjects_desc-peaks.tsv`, and per
  contrast the subjects' own ROI time courses under the group mean).
- **17** runs `spatio_temporal_cluster_1samp_test` on every contrast at the
  sensor level (KIT channel adjacency, bad channels interpolated) and the
  source level (fsaverage vertex adjacency, medial wall excluded), and shows
  what each subject contributed to the largest cluster (`cluster_subjects.tsv`,
  `figures/cluster_subjects.png`, `n_subjects_same_sign` in the summary).
- **18** computes condition RDMs and RSA against the factor model RDMs
  (`mne-rsa`; `rsa_metric: partial-spearman` for crossed factors), and
  time-resolved decoding of each contrast on the single trials
  (`mne.decoding.SlidingEstimator`, logistic regression, ROC AUC) with group
  cluster tests; group figures draw every subject's curve under the group
  mean; `cross_recording` flags sensor-level decoding between recordings.
- **19** renders every estimate (individual and group) as frames browsed
  with a slider in the report; **20** fits equivalent current dipoles to the
  evoked components of `dipoles.fits`; **21** describes the long recordings
  (sleep, rest) by their spectra and band powers over time; **22** decomposes
  the epochs into time and frequency (Morlet power, inter-trial coherence,
  band time courses and topomaps).

Every analysis stage reports both levels: the individual results (per
recording or per subject, folded in collapsible blocks) and the group results
(shown in full), with the individual values that enter each group figure
beside it. The documentation page
`docs/source/6-meg-pipeline-gallery/notebooks/mne/17-mne_pipeline_kit_source_analysis.rst`
describes each stage, its settings and the KidLang choices.

---

## The YAML config

One file controls every stage. The full schema and per-key documentation are in the config itself (see [`pipeline_config_files/config_template.yml`](pipeline_config_files/config_template.yml) and [`pipeline_config_files/kidlang_config.yml`](pipeline_config_files/kidlang_config.yml) for working examples). The top-level blocks are:

- `project` — dataset name and where it lives (`root_override` or `root_env`).
- `subjects` — `include` / `exclude` lists; empty `include` means "all subjects".
- `calm`: stage 0: MEG160 executable (`meg160_exe`, default the bundled copy), output `processing_label`, optional `parameters` overrides of the Noise Reduction dialog (`reference_channels`, `start_ms`, `end_ms`, `range`, `moving_width_ms`; `null` keeps MEG160's pre-filled value), `timeouts_s`, `verify`, `on_overflow`.
- `bids_selection` — optional include and exclude filters for BIDS filename entities in the MEG stages (every stage but the FreeSurfer stages 13 and 14).
- `kit2fiff` — KIT→FIF stim-channel decoding (`stim`, `slope`, `stimthresh`, `stim_code`). The coregistration is always done by a person in the KIT-to-FIFF GUI (the automatic conversion was removed on 2026-10-20). Marker pairing has no config key: a session's `scans.tsv` with `marker_before`/`marker_after` columns declares the pairs, otherwise the chronological chain applies (`--write-scans-draft` produces the table to review).
- `bad_channels` — stage 7 detectors, thresholds, segment plan, per-subject `manual` and `ignore_detected` lists, decision rule.
- `ica` — stage 8 fit (`l_freq`, `n_components`, `method`, `random_state`, `decim`), proposers (`ecg`, `eog`, `muscle`), per-subject `manual_exclude`, review browser settings.
- `filters` — notch + bandpass settings for stage 9.
- `events` — event-detection parameters for stage 3.
- `epoching` — global and per-event-type epoch windows for stage 10.
- `freesurfer` — stage-13 enable switch, paths, subject-level jobs, per-subject threads, resume/force behavior, dry-run mode, `-cw256` retry and the `mkheadsurf` scalp surface.
- `freesurfer_qc` — stage 14 flag thresholds, figures, freeview button and YAML verdict overrides.
- `coregistration` — stage 15: require a stage 14 verdict for individual MRIs; QA figures.
- `plots` — stim plot output settings.
- `reports` — switch for the auto-rendered HTML report (`enabled`, `scripts.<name>`, `formats`, `output_dir`, `fail_on_error`).

Relative `project.root_override` or `MEG_DATA` paths are resolved from the YAML
file's directory. An absolute parent path is easiest to share across launch
methods.

To select only MEG files without a `proc-...` filename entity, use:

```yaml
bids_selection:
  processings: [null]
```

An empty list (`[]`) selects every processing label, including files with no
`proc` entity. Use `processings: [CALMnoisereduction]` for that label alone, or
`processings: [null, CALMnoisereduction]` for both. These rules apply to MEG
recordings in the MEG stages, including their derivative FIF files. Stages 13
and 14 use the anatomical T1 image and subject selection, so it does not use the MEG
processing selector. A scalar `processings: null` is unfiltered; use `[null]`
to select the missing entity.

To keep all MEG recordings except CALM processed files and the `rest` task:

```yaml
bids_selection:
  exclude:
    processings: [CALMnoisereduction]
    tasks: [rest]
```

Top-level entries in `bids_selection` include matching values; the nested
`exclude` entries reject them. The supported keys in either place are
`subjects`, `sessions`, `tasks`, `acquisitions`, `runs`, `processings`,
`recordings`, `spaces`, `splits`, and `descriptions`. Values within one list
are alternatives. A file is rejected if it matches any excluded value in
any field, even when it also matches an include value. For example,
`exclude: {processings: [CALMnoisereduction]}` still includes files with no
`proc` entity, whereas `exclude: {processings: [null]}` rejects those files.
An empty or omitted exclusion list rejects nothing. The separate top-level
`subjects.include` / `subjects.exclude` controls the subject loop in all
stages, including anatomical stages 13 and 14; `bids_selection.subjects` applies only
to MEG files. Run and split labels match the filename exactly, so use quoted
values such as `"01"` for `run-01`.

---

## The auto-generated report

After every successful Python stage, the pipeline re-renders a Quarto report. By default it lives at:

```
<bids_root>/derivatives/pipeline_report/_output/report.html
```

(Quarto cache, render logs, and the working copies of `report.qmd` / `_quarto.yml` all live under the same `pipeline_report/` folder — nothing is written back into the source tree.)

The report includes a glossary, per-step explanations, the actual configuration that was used, summary tables, and visualizations (sensor-headshape alignment, head movement between markers, stim plots, etc.). It is **incremental** — each section appears only if its source data exists — so re-rendering after a new step simply adds that section.

Stage 13 also requests a report refresh after writing its summary. When Quarto
is unavailable on a compute node, the CSV audit remains available; refresh
the report later in an environment with Quarto. On Windows, the WSL worker
writes the reconstruction summary and the Windows controller renders the report.

See [`report_generation/README.md`](report_generation/README.md) for details on the runner and how to render the report manually.

### Reading the report

Every section from "Dataset Report" onwards folds under its heading (click a heading, or the Expand all / Collapse all buttons at the top; links and the table of contents open what they point to). The **Processing overview** section lists every stage that has outputs with the statuses of its rows and the time of its last run, linked to its section; status words in every table are coloured (green = usable output, amber = skipped or pending, red = failed or blocked).

With `reports.comments.enabled: true` the report also carries **shared comments** (Hypothesis): readers highlight any text and post notes with replies in a panel on the right edge; the notes are stored on hypothes.is and every copy of the file shows them. Set-up (private group, invite link) and caveats: `report_generation/README.md`, "Shared comments on the report".

### The results in Python (every figure and table of the report)

Every figure and table of the report carries a folded **Reproduce this figure in Python** / **Load this table in Python** block: the code that loads the same files through `results.py` and draws the same thing with MNE-Python and matplotlib, ending with a `savefig` to a vector file for a manuscript. Copy it with the button in its corner and change what you need. The module is also the way to open any output directly:

```python
import os
from pathlib import Path
from pipeline.mne_pipelines.kit_general_pipelines.results import Results
res = Results(bids_root=Path(os.environ["MEG_DATA"]) / "epilepsy-project")   # or Results("<config.yml>")
res.stages(); res.table(18); res.rows(18, subject="0989", task="flippedsquares")
rec = res.recording("0989", task="flippedsquares", run="01")
raw = rec.raw("filtered"); events, event_id = rec.events(); evoked = rec.evoked("224")
stc = rec.stc("flippedsquares_reversal_to_a"); ica, record = rec.ica(); power = rec.tfr("flippedsquares_reversal_to_a")
sub = res.subject("0989"); dip, record = sub.dipole("visual_reversal_bilateral", "left"); coreg = sub.coreg()
```

Everything is located through the stages' own summary tables, never by guessing file names; every loader returns the standard MNE object or a pandas frame. The code blocks never contain a user-specific path (the dataset is reached through `$MEG_DATA`), and the absolute paths stored in the summaries are re-anchored on the dataset as found on the current machine (`res.local`). The module never writes to the dataset. The documentation page "Working with the results in Python" lists every accessor.

---

## Roadmap

Things we'd like to add next (originally tracked in the previous version of this README):

- Averaging using groups from `trial_type`.
- Compute evoked from both filtered and unfiltered data.
- Incremental filtering.
- Allow event code from `trial_type` rather than channel number.
- "Smart plots" that can be downloaded as variables.
- Source space reconstruction: done (stages 16 to 18 and 21 to 24, incl. movies of the estimates); next are volume source spaces, beamformers (LCMV) and time-frequency analyses in source space.

The [GitHub repository](https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation) is private. Email `nyuad.meg@nyu.edu` to request access before opening a PR or issue.
