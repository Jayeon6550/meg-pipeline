# EyeLink gaze demo for PsychoPy (MEG stimulus computer)

A single-script starter for anyone new to eye tracking with PsychoPy in the lab.
It is built from SR Research's official Coder examples in
`../official_sr_research_scripts/Coder/` (mainly `picture.py` and `GC_window.py`)
but cut down to the parts you need to get going.

## What it does

1. **Camera setup and calibration** – the standard EyeLink setup screen, drawn in the PsychoPy window.
2. **Live gaze** – a blue dot follows the eye, with an orange line showing the path it took
   (a 1.5 s fading trail, or the full path since you last cleared it). Nine small circles are
   reference points: look at each and check the dot lands on it.
3. **Accuracy check** – nine dots appear one at a time; for each one the script measures where
   the eye actually was and shows the error in degrees (green < 0.5°, yellow < 1°, red otherwise).
   Recalibrate and repeat until it looks good.

## Running it

0. Dependencies: either PsychoPy Standalone with the EyeLink plugin
   (Tools > Plugins / packages manager), or a conda environment from `environment.yml`
   in this folder (`conda env create -f environment.yml`).
1. Turn on the EyeLink Host PC and make sure it is showing the EyeLink software.
2. Open `eyelink_gaze_demo.py` in PsychoPy Coder and press Run
   (PsychoPy needs the **psychopy-eyelink** plugin, which provides `pylink`).
3. In the dialog: enter an EDF name (max 8 characters), leave *Dummy mode* unticked, and pick the
   **participant screen** from the list (each entry shows index, resolution and position).
   The default is screen 1, as in the lab's other PsychoPy scripts. If the window opens on the
   experimenter monitor, press ESC and pick the other screen. Change `SCREEN_INDEX` at the top
   of the script once you know which one it is.

No tracker available? Tick **Dummy mode**: the mouse plays the eye, so you can try the whole
script on any computer. If the tracker cannot be reached the script also offers dummy mode.

## Keys

| Where | Key | Action |
|---|---|---|
| Setup screen | ENTER | show / hide camera image |
| | C / V | calibrate / validate |
| | ESC or O | leave setup |
| Live gaze | P | switch trail ↔ full path |
| | C | clear the path |
| | R | recalibrate |
| | SPACE | go to accuracy check |
| Accuracy summary | R | recalibrate and repeat |
| | SPACE | finish |
| Anywhere | ESC | stop (data is still saved) |

## Output

Everything goes to `results/<EDFNAME>_<YYYY_MM_DD_HH_MM>/` next to the script:

- `<id>.EDF` – the full-rate EyeLink recording copied from the Host PC
  (open in Data Viewer, or convert with `edf2asc` and load in MNE with
  `mne.io.read_raw_eyelink("file.asc")`).
- `<id>_gaze_samples.csv` – gaze during the live-gaze step, one row per screen frame
  (a convenient, lower-rate copy; use the EDF for analysis).
- `<id>_accuracy_check.csv` – target positions, measured gaze and error per target.

The EDF contains messages you can use as event markers: `LIVE_GAZE_START/END`,
`TARGET_ON <n> <x> <y>`, `TARGET_OFF <n>`, `ACCURACY_RESULT mean <m> max <m> deg`, etc.

`results/` is git-ignored so participant data does not end up in the repository.

## Settings to check before using it in the MEG

At the top of the script:

- Calibration matches the lab's MATLAB MGS task (`mgs_meg_main...m`): HV9 points confined to
  the central 50% of the screen (`CALIBRATION_AREA = (0.5, 0.5)`), right eye only
  (`TRACKED_EYE = "RIGHT"`), saccade thresholds 35 / 9500, mid-grey target on a dark-grey
  background. The live-gaze circles and accuracy-check dots sit on the same 3x3 grid.
- `SCREEN_WIDTH_CM = 65` and `VIEW_DISTANCE_CM = 56.5` are the MEG-room measurements from that
  task; they are only used to convert pixels to degrees in the accuracy check.
- `TRACKER_IP` – default `100.1.1.1`. This computer's tracker network port should be
  `100.1.1.2`, subnet `255.255.255.0`.

## Troubleshooting

- **`Could not connect to the EyeLink Host PC`** – Host PC off, not in the EyeLink software, or
  wrong IP on the network adapter.
- **`ImportError: EyeLinkCoreGraphicsPsychoPy`** – install the psychopy-eyelink plugin
  (Tools → Plugins/packages manager), or copy that file from the SR Research examples next to the script.
- **Dot shows "no gaze"** – the eye is not tracked: go back to setup (R), press ENTER to see the
  camera image, and adjust focus / pupil threshold.
- **No EDF in `results/`** – the transfer happens on exit; if PsychoPy was killed instead of
  quitting with ESC the file stays on the Host PC and can be copied off it later.

## Using it in your own experiment

The `EyeLinkSession` class in the script holds all the tracker code
(`connect`, `attach_window`, `calibrate`, `start_recording`, `get_gaze`, `message`, `close`).
Copy it into your experiment, send a `message()` at each stimulus onset alongside your MEG
trigger, and call `close()` at the end to fetch the EDF.
