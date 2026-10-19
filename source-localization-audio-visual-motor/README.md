# MEG source localization of the audio-visual-motor localizer

A complete, scripted MNE-Python source-reconstruction pipeline for the NYUAD
KIT 208-channel MEG system, developed on the `audio-visual-motor` dataset
(`sub-001`, `ses-01`, three runs). It takes raw `.con` files to
cluster-corrected cortical source estimates and a manuscript, with no manual
steps.

The pipeline extends the lab's `pipeline/mne_pipelines/kit_general_pipelines`
chain, whose README lists source-space definition, MRI coregistration and
source reconstruction as open items. Those are what this project implements.

## Quick start

```bash
conda activate neurowaves          # any environment with mne >= 1.10
python code/run_all.py             # everything, roughly 2-3 h
python code/run_all.py --list      # show the stages
python code/run_all.py --from 04   # resume partway through
```

The raw data location defaults to
`C:\Users\hz3752\Box\MEG\Data\audio-visual-motor` and can be overridden with
the `AVM_BIDS_ROOT` environment variable. Every path and parameter lives in
`code/avm_config.py`; nothing is hard-coded anywhere else.

## Stages

| Stage | Script | What it does |
|---|---|---|
| 01 | `s01_extract_events.py` | Hysteretic pulse detection on MISC 001/002/003, count validation against the design, projector-lag correction, `.eve` and `events.tsv` output |
| 02 | `s02_preprocess.py` | Marker audit, coil-correspondence verification, filtering, ICA, epoching, autoreject, evoked, covariances |
| 03 | `s03_coregistration.py` | Automated fsaverage warping to the digitized head shape, anisotropic scaling, ico-4 source space, single-layer BEM, forward solution |
| 04 | `s04_source.py` | dSPM, eLORETA and LCMV source estimates; peak extraction with MNI coordinates and anatomical labels; ROI time courses; single-trial estimates |
| 05 | `s05_statistics.py` | Spatio-temporal cluster permutation tests, activation and between-condition |
| 06 | `s06_figures_2d.py` | Figures 1-4, 6, 8 |
| 07 | `s07_figures_3d.py` | Figures 5 and 7 (cortical surface renderings) |
| 08 | `s08_manuscript.py` | Assembles the manuscript from the result tables |
| 09 | `s09_verify.py` | Independent verification: recomputes headline numbers from the saved products and checks localizations against prior expectation |
| 10 | `s10_sensitivity.py` | Sensitivity analyses for the two under-determined geometry choices |

## Layout

```
code/          pipeline stages and shared modules
derivatives/   intermediate and final data products (not version controlled)
  events/        detected triggers, QC
  digitization/  head-shape and marker QC
  preproc/       cleaned raw, epochs, evoked, covariances, ICA
  freesurfer/    fsaverage and the scaled surrogate subject
  coreg/         trans, source space, BEM, forward solution
  source/        source estimates, single-trial data, label time courses
  stats/         cluster test outputs
figures/       publication figures (PNG at 400 dpi and PDF)
results/       result tables as CSV
logs/          per-stage console logs
manuscript/    manuscript source and compiled Word document
```

## Things worth knowing about this dataset

**Trigger channels.** The task writes single-frame VPixx pixel-mode triggers to
KIT channels 224, 225 and 226 (`MISC 001-003` in MNE) for the visual, auditory
and motor conditions. Stage 01 recovers exactly 50 pulses per condition per
run, with a mean pulse width of about 8.1 ms, which is one frame at the 120 Hz
projector rate. The `events.tsv` files shipped with the BIDS dataset are
unfilled templates and are not used.

**The motor trigger is response-locked.** In `auditory_vs_visual.m` the trigger
on channel 226 is written after `getButton()` returns, so it marks the detected
button press rather than the cue. Motor responses are therefore analysed in a
window that starts before the trigger.

**Projector lag.** Photodiode measurements in the lab
(`pipeline/mne_pipelines/photodiode_pipelines/apply_correction.py`) put the
delay between trigger assertion and the participant seeing the flash at
8.36 ms. Stage 01 applies this to the visual condition only.

**Marker measurement acq-2 is unusable.** Its fourth and fifth coils were
localized 0.5 mm apart, while the digitizer puts them 74.8 mm apart. Stage 02
detects this automatically and averages acq-1 and acq-3 instead, which agree to
1.5 mm.

**Coil correspondence.** The `.mrk` rows correspond to the last five stylus
points in file order, that is `[LPA, RPA, CF, LF, RF]`. This differs from the
ordering commented in `pipeline/field_trip_pipelines/.../coregistration_KT.m`.
Stage 02 does not take this on trust: it evaluates all 120 permutations by
Procrustes fit and refuses to continue if the geometry disagrees with the
configured order.

**The head scan follows hair, not scalp.** The digitized cloud reaches 148 mm
above the fiducial plane, roughly 35 mm above the fsaverage scalp vertex. Left
free, three-axis scaling stretches the template vertically by a factor of 1.59
to reach it, which is anatomically impossible, and reports a *better* residual
than the correct fit while doing so. Scaling is therefore constrained to be
uniform, with a 5 mm scalp-to-hair allowance, and stage 03 aborts if the fitted
scale factors fall outside 0.8 to 1.25.

**The ocular reference must be antisymmetric.** No EOG was recorded. Building a
surrogate by averaging the magnetometers nearest the eyes does not work: the
field of a bilateral ocular source is antisymmetric about the midline, so the
average cancels it. The pipeline builds both the difference and the sum of the
left and right anterior-inferior sensors. The difference correlates with the
ocular component at r = 0.87 to 0.89; the average correlates with nothing, and
leaves an artefact larger than the visual response in the evoked data.

**No individual MRI.** The fsaverage template is warped to the participant's
3398-point laser head scan. Absolute localization accuracy is correspondingly
limited, and distributed inverse solutions displace deep generators toward
superficial cortex. Stage 04 therefore reports both the unconstrained peak and
the peak restricted to a priori regions; see the manuscript's limitations
section.

## Dependencies

`mne >= 1.10`, `numpy`, `scipy`, `pandas`, `matplotlib`, `scikit-learn`,
`nibabel`, `python-picard`, `autoreject`, `pyvista`, `pyvistaqt`, `python-docx`.
