# Flipped squares (photosensitivity-safe pattern localizer)

Passive visual MEG experiment for the KIT system, written for a participant
with epilepsy. A low-contrast checkerboard square is shown in two
polarity-flipped versions (pattern A / pattern B) on a mean-luminance grey
background while the participant fixates a red dot. No response is needed.

Full documentation: `docs/source/4-meg-experiments-gallery/experiments/psychtoolbox/flipped-squares.rst`.

## Quick start

```matlab
cd experiments/psychtoolbox/flipped_squares
main              % opens the launcher (production preset selected)
main('validate')  % headless self-test, no Psychtoolbox needed
```

In the launcher, enter subject / session (run is suggested), choose the
preset, and edit the run parameters. **The planned run length is recomputed
and shown in large type every time a value changes** (press Enter or Tab
after typing). Start stays disabled while any value is invalid or outside
the safety limits. *Preview stimuli* shows both patterns before the run.

| Preset | DataPixx | Display | Output folder |
|---|---|---|---|
| Production | ON (triggers) | full screen, 120 Hz required | `data/` |
| Full rehearsal | OFF | full screen | `data_rehearsal/` |
| Debug | OFF | windowed, 50 px visible trigger patch | `data_rehearsal/` |

Scripted (safety limits still enforced):

```matlab
spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
spec.params = struct('nTrials', 10);
main(spec)
```

Operator keys: SPACE starts; ESC or Q stops at once (pattern replaced by
grey, partial data saved).
The console prints `Trial k/N done, M left, about T to go` after each trial.

## Design (defaults)

| Parameter | Default | Hard limit |
|---|---|---|
| Trials (half A, half B) | 120 | even, 2 to 600; run <= 15 min |
| Stimulus duration | 0.5 s | 0.2 to 2.0 s |
| ISI (grey + fixation) | 1.5 s | 0.5 to 10 s; stimulus + ISI >= 1.0 s |
| Contrast (Michelson) | 0.40 | 0.05 to 0.60 |
| Square size | 10.0 deg | <= 12 deg |
| Checks per side | 4 (2 light-dark pairs) | even, 2 to 8; each check >= 1 deg |
| On/off ramp (raised cosine) | 0.05 s | 0 or 1 frame to 0.25 s |

Default run: 2 s baseline + 120 x 2 s = **4 min 02 s**.

## Triggers (single-channel DataPixx pixel mode)

| Event | KIT channel | MNE channel | Top-left pixel RGB | Frame |
|---|---|---|---|---|
| pattern_a onset | 224 | MISC 001 | [4 0 0] | first frame of the pattern |
| pattern_b onset | 225 | MISC 002 | [16 0 0] | first frame of the pattern |
| pattern_offset (A or B) | 226 | MISC 003 | [64 0 0] | first frame below full contrast |
| run_start | 228 | MISC 005 | [0 4 0] | first frame of the 2 s grey baseline |
| run_end | 229 | MISC 006 | [0 16 0] | end of the final ISI (completed runs only) |
| off | none | | [0 0 0] | every other frame |

Each pulse lasts one 120 Hz frame (8.33 ms) and is checked from the flip
timestamps. A completed run has `2 x nTrials + 2` pulses (242 by default),
each with exactly one row in `events.tsv`. Because the background is grey,
the trigger pixel is drawn explicitly black on every other frame. Pixel mode
is enabled only after SPACE and disabled before the end screen.

## Timing checks

- 30 trigger-free warm-up frames (`cfg.warmupFrames`, 0.25 s) follow SPACE
  before the run-start pulse, so a bad first-flip timestamp on the stimulus PC
  (PTB "beamposition timestamping computed an impossible stimulus onset")
  never lands on a trigger frame.
- Every timing check outside tolerance is logged (`*_ok` columns) and printed
  as a warning. Timing never stops a run.
- A pulse measured shorter than half a frame is a timestamp error, not a
  trigger error: it is counted in `RunInfo.n_timestamp_anomalies`
  (beh.json) and never stops the run.

## Output (BIDS)

```
data/
  dataset_description.json, README
  sub-P01/ses-01/meg/sub-P01_ses-01_task-flippedsquares_run-01_events.tsv/.json
  sub-P01/ses-01/beh/sub-P01_ses-01_task-flippedsquares_run-01_beh.tsv/.json
  stimuli/task-flippedsquares/checks-4_contrast-398_px-156_gamma-100_pattern-a.png (and -b)
  sourcedata/sub-P01/ses-01/beh/..._desc-snapshot_beh.mat, ..._desc-matlabconsole_log.txt
```

`events.tsv` has one row per trigger pulse in time order (onset and offset
rows of a presentation share `presentation_index` and `pattern`). As in the
arabic_localizer, `onset`/`sample` are `n/a`, `value` = `channel` = KIT
channel, and `events.json` declares `"TriggerMode": "single_channel"`. The
sidecar also holds `TriggerChannels`, `ExpectedTriggerCounts`,
`TriggerDefinitions`, `MeasuredRefreshRateHz`, `TriggerToProjectorLagSeconds`
(0.00836 s, never applied), `RunStatus`, `RunComplete` and `TaskParameters`.

Fill `onset`/`sample` from the recording (after MNE-BIDS conversion, which
writes its own events file to the same path):

```bash
python experiments/psychtoolbox/flipped_squares/fill_events_onsets.py \
    --events <stim-PC events.tsv> --raw <recording .con/.fif> --out <BIDS meg/ events.tsv>
```

It matches every logged pulse one-to-one with the recorded pulses (lab
detector, MISC 001-008) and refuses to write anything on any mismatch.

## Before a session with the participant

1. Get the responsible clinician's approval of the stimulus (use *Preview
   stimuli*) and of the safety limits in `flipped_squares_config.m`.
2. Set the stimulus computer's desktop background on the projector screen to
   **black**, so opening/closing the experiment window is never a bright step.
   The window fades grey to black over 2 s before it closes.
3. Run `main('validate')`, then a *Debug* or *Full rehearsal* run.
4. Check channels 224, 225, 226, 228, 229 with `general/test_all_meg_channels_triggers.m`.
5. Start KIT acquisition before pressing SPACE.
