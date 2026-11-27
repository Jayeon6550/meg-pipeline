# Attention task, improved version

Sustained visuospatial attention task for the KIT MEG, after Worden et al.
(2000). This is `experiments/psychtoolbox/attention/meg_attention_task.m`
with the same stimulus and the same participant task, and with the triggers,
the timing, the saved files and the start-up fixed.

## What the participant sees (unchanged)

Grey screen, white fixation cross. Each block: 1.5 s fixation, an arrow cue
for 0.5 s (attend left, then attend right in the second block), 1 s fixation,
then a faint disc (black, 6 % opacity, 30 px) for 0.1 s every 1.3 s, at
random on the left or right, 231 times on each side (10 minutes). No
response. Same welcome, end-of-block and end texts.

## Quick start

```matlab
cd experiments/psychtoolbox/attention_task_improved
main              % opens the launcher
main('validate')  % headless self-test, no Psychtoolbox or devices needed
```

In the launcher enter subject and session (the run number is suggested),
pick a preset, and change any setting if needed. The status line says
whether the run is **PRODUCTION** (saved in `data/`) or a **TEST** (saved in
`data_rehearsal/`). Start stays disabled while something is invalid.

| Preset | DataPixx | EyeLink | Display | Length |
|---|---|---|---|---|
| MEG production, with EyeLink | on | on | full screen | full |
| MEG production, without EyeLink | on | off | full screen | full |
| Trigger test | on | off | full screen, 50 px visible trigger patch | 20 targets per block |
| EyeLink test | off | on | full screen | 20 targets per block |
| Full rehearsal | off | off | full screen | full |
| Debug on any computer, EyeLink dummy | off | dummy | window, sync tests skipped | 20 targets per block |
| Debug on any computer, no devices | off | off | window, sync tests skipped | 20 targets per block |

Every setting can also be set by hand: DataPixx on/off, eye tracker
off/on/dummy, full screen, skip sync tests, visible trigger patch, short run
(targets per block), which blocks to run (both, attend-left only,
attend-right only) and which screen. A run is production only with DataPixx
on, full screen, sync tests on, the 1-pixel trigger and the full length; the
eye tracker and the block choice do not change that.

Scripted run:

```matlab
spec = struct('subject', '01', 'session', '01');
spec.opts = struct('useDataPixx', false, 'fullScreen', false, ...
    'skipSyncTests', true, 'nTargetsPerBlock', 20, 'eyeTracker', 'dummy');
main(spec)
```

Operator keys: SPACE starts the run and continues after a block. ESC or Q
stops at once and saves what was shown. ESC closes the final screen.

One launch = one run = one KIT recording. If you record each block in its
own `.con` file, launch each block as its own run (Blocks setting).

## Triggers (DataPixx pixel mode, one KIT channel per event)

| Event | KIT | MNE | Pixel RGB | EyeLink xDAT |
|---|---|---|---|---|
| attend left, target right | 224 | MISC 001 | [4 0 0] | 1 |
| attend left, target left | 225 | MISC 002 | [16 0 0] | 2 |
| attend right, target right | 226 | MISC 003 | [64 0 0] | 3 |
| attend right, target left | 227 | MISC 004 | [0 1 0] | 4 |
| cue, attend left (new) | 228 | MISC 005 | [0 4 0] | 5 |
| cue, attend right (new) | 229 | MISC 006 | [0 16 0] | 6 |
| block end (new) | 230 | MISC 007 | [0 64 0] | 7 |

Each pulse is on the first frame of the event and lasts one frame. A full
run has 231 pulses on each of 224 to 227, one on 228, one on 229 and two on
230.

## Eye tracker (same steps as MSWM/MEG_metacog.m)

EyeLink defaults with black background and white targets, `EyelinkInit`,
`screen_pixel_coords`, `DISPLAY_COORDS`, HV9 calibration on the central 50 %
of the screen, the same file and link filters, `EyelinkDoTrackerSetup`, EDF
opened under an 8-character name (`A` + subject + session + run). `xDAT 110`
and `StartRecording` when SPACE is pressed, one `xDAT <code>` message on the
onset frame of every event (table above), a `record_status_message` per
trial, `xDAT 111`, `StopRecording`, `CloseFile` and `ReceiveFile` at the end
(also after ESC or a crash). Calibration runs before DataPixx pixel mode is
switched on, so it cannot raise trigger lines. To calibrate on the task grey
instead of black set `cfg.eyelink.calibrationBackground = 'task'` in
`attention_config.m`.

## What was fixed

- **Stray triggers at start-up.** The old script enabled pixel mode while
  the bare grey window was on screen; grey at the trigger pixel raises
  several lines at once (the pulse on KIT 225 and 226 before the first block
  of the 2024 recording). Pixel mode is now enabled only once a black
  trigger pixel is on screen, the cursor is hidden, and pixel mode is
  disabled before the window closes.
- **Visible trigger patch.** `TRIGGER_TEST = 1` was left on: a 100 x 100 px
  square at the top left that flashed red or green with every target. The
  trigger is now 1 pixel unless the test option is ticked.
- **Timing.** Onsets were timed with `WaitSecs`, so targets stayed on
  longer than 0.1 s and came every 1.317 s (measured in the 2024 recording). Every flip is now scheduled on a
  frame: 12 frames (0.100 s) and 156 frames (1.300 s) at 120 Hz. Sync tests
  are on in production and a production run requires 120 Hz.
- **Block structure in the recording.** Cue onset and block end now have
  their own trigger channels.
- **Saving.** Nothing was saved before the final ESC, the output folder had
  to exist, and only the target order was kept. Files are now written at
  start-up, after each block, at the end, and after ESC/Q or a crash.
- **Abort.** ESC or Q stops the run cleanly at any time.
- **Start-up.** Launcher instead of `input()` prompts and edited constants;
  `PsychDebugWindowConfiguration` removed.

## Output (BIDS)

```
data/
  dataset_description.json, README, task-attention_meg.json
  sub-01/ses-01/meg/sub-01_ses-01_task-attention_run-01_events.tsv/.json
  sub-01/ses-01/beh/sub-01_ses-01_task-attention_run-01_beh.tsv/.json
  stimuli/task-attention/arrowLeft.png, arrowRight.png
  sourcedata/sub-01/ses-01/beh/..._desc-snapshot_beh.mat, ..._desc-matlabconsole_log.txt
  sourcedata/sub-01/ses-01/eyetrack/..._eyetrack.edf
```

`events.tsv` has one row per trigger pulse in time order, with
`trial_type`, `value` = `channel` = KIT channel, `block`, `attended_side`,
`target_side`, `trial_index`, `onset_from_run_start` (stimulus clock),
`eyelink_xdat` and `hardware_emitted`. `onset` and `sample` are `n/a`, as in
the other lab tasks, and are filled from the recording:

```bash
python experiments/psychtoolbox/attention_task_improved/fill_events_onsets.py \
    --events <stim-PC events.tsv> --raw <recording .con> --out <BIDS meg/ events.tsv>
```

`events.json` describes every column and holds `TriggerMode`,
`TriggerChannels`, `ExpectedTriggerCounts`, the task description and
instructions, the options used, the measured refresh rate and the run
status. `beh.tsv` lists every planned event with planned and measured onset,
duration, trigger pulse length and missed flips. `task-attention_meg.json`
holds the task-level fields to merge into the `*_meg.json` of the recording.

## Before a session

1. `main('validate')`.
2. A *Debug* run on your own computer, then a *Trigger test* on the stimulus
   computer while watching channels 224 to 230 on the KIT.
3. An *EyeLink test* if the eye tracker will be used.
4. Start the KIT acquisition before pressing SPACE.
