# Attention task: replication of Worden et al. (2000)

Spatial cueing task of Worden MS, Foxe JJ, Wang N, Simpson GV (2000),
*Anticipatory biasing of visuospatial attention indexed by retinotopically
specific alpha-band electroencephalography increases over occipital cortex*,
J Neurosci 20(6):RC63, for the KIT MEG. Launcher, triggers, EyeLink and BIDS
output follow `attention_task_improved`.

```matlab
cd experiments/psychtoolbox/attention_task_worden
main              % opens the launcher
main('validate')  % headless self-test, no Psychtoolbox or devices needed
```

## The task

Black screen, a white fixation dot, and two dark grey squares (location
markers, 1.2 deg) 3.5 deg left and right of fixation. In different blocks the
squares are 3.5 deg above or below the horizontal meridian.

Each trial:

1. **Cue, 35 ms.** A 1 deg red/green disc with an arrow replaces the fixation
   dot. The arrow points left or right with equal probability (red arrow on
   green, or green on red, at random).
2. **Delay, 1000 ms.** Fixation dot and squares only.
3. **Stimulus** at the left or right square with equal probability,
   whatever the cue. Orientation blocks: a T in one of four orientations for
   85 ms. Motion blocks: a dot for 30 ms, 15 ms blank, a second dot for 30 ms
   (apparent motion up, down, left or right).
4. **1.5 to 3 s** (uniform) before the next cue.

One of the four stimuli is the target of the block. The participant presses a
right-hand button only when the target appears at the cued square, and
ignores everything at the other square.

A block has 16 trials: every stimulus x cue side x stimulus side once, in
random order; then each trial has a 0.1 probability of being replaced by a
target at the cued side. A run has 8 blocks by default: each task
(orientation, motion) x field (upper, lower) twice, in random order, about
1 minute per block.

## What the participant is told

Three instruction screens at the start of every run (what happens in a
trial; when to press and when not to; what to expect), then a screen before
every block that names the shapes, says where the squares are, and shows the
target and the three non-targets as drawings. Any response-box button
continues. After the instructions the screen says "Please wait for the
experimenter" until the operator presses SPACE (start the KIT acquisition
first). The texts are in `worden_instructions.m`.

## Launcher

Subject, session, run (next free run suggested), a preset, and settings that
can be changed by hand: DataPixx on/off, eye tracker off/on/dummy, full
screen, sync tests, visible trigger patch, practice run, number of blocks,
screen. The status line says whether the run is **PRODUCTION** (saved in
`data/`) or a **TEST** (saved in `data_rehearsal/`).

| Preset | DataPixx | EyeLink | Display | Blocks |
|---|---|---|---|---|
| MEG production, with EyeLink | on | on | full screen | 8 |
| MEG production, without EyeLink | on | off | full screen | 8 |
| Practice in the MEG | on | off | full screen | 2, feedback after each block |
| Trigger test | on | off | full screen, 50 px trigger patch | 2 |
| EyeLink test | off (keyboard J) | on | full screen | 2 |
| Full rehearsal | off (keyboard J) | off | full screen | 8 |
| Debug on any computer, EyeLink dummy | off | dummy | window | 2 |
| Debug on any computer, no devices | off | off | window | 2 |

Production needs DataPixx on, full screen, sync tests on, the 1-pixel
trigger, no practice feedback, a number of blocks that is a multiple of 4,
and a display at 120 Hz.

Keys: the participant's response box continues the instruction screens and
the RIGHT box is the response (keyboard J without DataPixx). Operator: SPACE
also continues, ESC or Q stops at once and saves, ESC closes the final
screen.

### Red/green isoluminance

The paper matched the red and the green of the cue for each participant by
flicker photometry. *Flicker calibration...* in the launcher does that: a
2 deg disc alternates red and green at 15 Hz, the participant makes the
green brighter (right box) or darker (left box) until the flicker is
weakest, the operator presses SPACE. The value is stored in
`calibration/sub-<label>_ses-<label>_flickerphotometry.json` and used by
every later run of that participant and session. Without a calibration the
cue uses a nominal green (76 of 255). **Do not run the flicker calibration
with a participant who has or may have photosensitive epilepsy.**

## Triggers (DataPixx pixel mode, one KIT channel per event)

| Event | KIT | MNE | Pixel RGB | EyeLink xDAT |
|---|---|---|---|---|
| cue_left | 224 | MISC 001 | [4 0 0] | 1 |
| cue_right | 225 | MISC 002 | [16 0 0] | 2 |
| stimulus_left | 226 | MISC 003 | [64 0 0] | 3 |
| stimulus_right | 227 | MISC 004 | [0 1 0] | 4 |
| block_start | 228 | MISC 005 | [0 4 0] | 5 |
| block_end | 229 | MISC 006 | [0 16 0] | 6 |
| response | 230 | MISC 007 | [0 64 0] | 7 |

Cue and stimulus pulses are on the first frame of the cue or stimulus and
last one frame. A response pulse is sent on the first free frame after the
press; the delay is logged as `trigger_delay`. Response times come from the
DataPixx button log (hardware timestamps), not from the pulse. Visual
field, task, target, stimulus identity and outcome are not coded in the
trigger: they are in the `events.tsv` row that `fill_events_onsets.py`
aligns with each pulse.

A run of 8 blocks has 128 cue pulses (224 + 225), 128 stimulus pulses
(226 + 227), 8 on 228, 8 on 229, and one on 230 per press.

## Eye tracker

Same steps as `MSWM/MEG_metacog.m` (see `attention_task_improved`), with a
black calibration background, which is also the background of this task.
One `xDAT <code>` message per event. The paper rejected trials with eye
movements from the EOG; use the EDF for that.

## Output (BIDS)

```
data/
  dataset_description.json, README, task-attentionworden_meg.json
  sub-01/ses-01/meg/sub-01_ses-01_task-attentionworden_run-01_events.tsv/.json
  sub-01/ses-01/beh/sub-01_ses-01_task-attentionworden_run-01_beh.tsv/.json
  sourcedata/sub-01/ses-01/beh/..._desc-presses_beh.tsv
  sourcedata/sub-01/ses-01/beh/..._desc-snapshot_beh.mat, ..._desc-matlabconsole_log.txt
  sourcedata/sub-01/ses-01/eyetrack/..._eyetrack.edf
```

`events.tsv`: one row per trigger pulse in time order, with `block`,
`trial`, `task`, `visual_field`, `target_identity`, `cue_side`,
`cue_arrow_color`, `stimulus_side`, `stimulus_identity`, `location_cued`,
`is_target`, `outcome` (hit, miss, false_alarm, correct_rejection),
`response_time`, `trigger_delay`. `onset` and `sample` are `n/a` and are
filled from the recording:

```bash
python experiments/psychtoolbox/attention_task_worden/fill_events_onsets.py \
    --events <stim-PC events.tsv> --raw <recording .con> --out <BIDS meg/ events.tsv>
```

`beh.tsv`: one row per trial with the response and the measured cue
duration, cue-stimulus interval, stimulus duration and trigger pulses. The
sidecars hold the performance summary; accuracy is (hits - false alarms) /
(hits + misses) as in the paper, which reports about 80 %.

Files are written at start-up, after each block, at the end, and after
ESC/Q or a crash.

## Where this differs from the paper

- **Frame rounding at 120 Hz.** Cue 33.3 ms (paper 35), T 83.3 ms (85), dots
  33.3 / 16.7 / 33.3 ms (30 / 15 / 30). The delay is exactly 1000 ms.
- **Cue to stimulus.** The Methods give a 35 ms cue followed by a 1000 ms
  delay; Figure 3 puts the stimulus "1000 msec after cue". This code follows
  the Methods (stimulus 1033 ms after cue onset). Change `d.delay` in
  `worden_config.m` to 0.965 for the other reading.
- **Not specified in the paper, chosen here:** fixation dot 0.15 deg; marker
  grey 64 of 255; white T and dots; T line width 0.15 deg; dot step 0.5 deg;
  number of blocks per session; how the target of a block is chosen (here
  balanced over the four stimuli); the response window (here until the next
  cue); the wording of the instructions.
- **Eye movements:** EyeLink instead of EOG.
- **MEG instead of 128-channel EEG.**
- The visual angles assume the lab geometry in `worden_config.m` (65 cm wide
  image at 60 cm). Measure it and edit the two values if it has changed.

## Analysis the task is built for

Cue-locked epochs on KIT 224 / 225, split by `visual_field`. Band-pass
8 to 14 Hz, rectify, average (temporal spectral evolution). Compare cue left
with cue right over the 250 ms before the stimulus (750 to 1000 ms after the
cue): alpha should be higher over occipital sensors ipsilateral to the cued
side.

## Before a session

1. `main('validate')`.
2. A *Debug* run on your own computer, then a *Trigger test* on the stimulus
   computer while watching channels 224 to 230 on the KIT.
3. With the participant: *Flicker calibration*, then *Practice in the MEG*
   until the task is understood, then production runs.
4. Start the KIT acquisition before pressing SPACE on the "Please wait for
   the experimenter" screen. One launch = one run = one KIT recording.

## Automatic test

`opts.autopilot = true` (scripted runs only) needs no key presses and
simulates the responses; it is always saved as a test:

```matlab
spec = struct('subject', 'AUTOTEST', 'session', '01');
spec.opts = struct('useDataPixx', false, 'fullScreen', false, 'skipSyncTests', true, ...
    'bigTriggerPatch', true, 'nBlocks', 2, 'autopilot', true);
main(spec)
```

With the environment variable `WORDEN_SNAPSHOT_DIR` set to a folder, an
autopilot run also saves screenshots of the instruction screens and of the
first cues and stimuli of each block.
