"""Visual Crowding Preview (VCP) MEG analysis pipeline.

NYU Abu Dhabi NeuroWaves / PAC Lab. MNE-Python implementation.
Stages:
  s00_audit        dataset inventory -> manifest.csv, participants.tsv
  s01_convert      KIT .con (+mrk+laser) -> mne Raw with digitization
  s02_events       trigger pulses + trigger-log + expTable merge -> events/metadata
  s03_preprocess   filtering, bad channels, ICA (ECG + ocular proxy)
  s04_epochs       preview- and target-locked epochs with metadata
  s05_evoked       per-condition evokeds + grand averages
  s06_sensor_stats cluster-based permutation stats (sensor space)
  s07_source_setup fsaverage template, coregistration, BEM/src/fwd
  s08_inverse      noise covariance, dSPM, morphing, ROI time courses
  s09_source_stats group source statistics
  s10_behavior     accuracy/d'/RT/saccade metrics + mixed models
  s11_report       per-subject and group HTML reports, figure export
"""
__version__ = "0.1.0"
