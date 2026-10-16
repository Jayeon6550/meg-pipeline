# Flipped squares (photosensitivity-safe pattern reversal)

Passive visual MEG experiment for the KIT system. A low-contrast checkerboard
on a mean-luminance grey background fades in, reverses polarity continuously
(pattern A <-> B, abrupt, 2 reversals per second) for the whole block, and
fades out, while the participant fixates a red dot. No response is needed.

**Participant profile (launcher, "Participant" box):**

- *Participant has (or may have) photosensitive epilepsy* is ticked by default:
  every photosensitivity limit applies and the pattern is a small central
  square (<= 12 deg).
- Unticking it asks the operator to confirm the participant does **not** have
  epilepsy. Only then can *Full-screen checkerboard* be ticked: the board
  fills the whole screen, centred on the fixation dot, with the check size set
  directly (default 2.5 deg). Contrast, reversal-rate and minimum check-size
  limits still apply. A scripted run with `fullScreen = 1` and
  `epilepsySafe = 1` is refused.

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
the safety limits. *Preview stimuli* shows both polarities before the run.

| Preset | DataPixx | Display | Output folder |
|---|---|---|---|
| Production | ON (triggers) | full screen, 120 Hz required | `data/` |
| Full rehearsal | OFF | full screen | `data_rehearsal/` |
| Debug | OFF | windowed, 50 px visible trigger patch | `data_rehearsal/` |

Scripted (safety limits still enforced):

```matlab
spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
spec.params = struct('nReversals', 20);
main(spec)

% participant without epilepsy, full-screen board
spec.params = struct('epilepsySafe', 0, 'fullScreen', 1, 'checkSizeDeg', 2.5);
main(spec)
```

Operator keys: SPACE starts; ESC or Q stops at once (pattern replaced by
grey, partial data saved).
The console prints `Reversal k/N, about T to go` every 20 reversals.

## Design (defaults)

| Parameter | Default | Hard limit |
|---|---|---|
| Reversals (half to A, half to B) | 240 | even, 2 to 1200; run <= 15 min |
| Reversals per second | 2.0 (one every 0.5 s) | 0.5 to 2.0, whole number of 120 Hz frames |
| Contrast (Michelson) | 0.40 | 0.05 to 0.60 |
| Square size | 10.0 deg | <= 12 deg |
| Checks per side | 4 (2 light-dark pairs) | even, 2 to 8; each check >= 1 deg |
| Epilepsy-safe profile (`epilepsySafe`) | 1 | 0 only after operator confirmation |
| Full screen (`fullScreen`) | 0 | 1 only when `epilepsySafe` = 0 |
| Check size, full screen | 2.5 deg | 1 to 20 deg |
| Fade in / fade out (raised cosine) | 1.0 s | 0 or 1 frame to 3 s |

Block: 2 s grey, 1 s fade in (A), reversal every 0.5 s (B, A, B, ...),
0.5 s after the last reversal 1 s fade out, 2 s grey.
Default run: 2 + 1 + 241 x 0.5 + 1 + 2 s = **2 min 07 s**.
Reversals are abrupt (one frame), as in the clinical pattern-reversal VEP;
each reversal changes every check's luminance once, so <= 2 changes/s (< 3/s).

## Triggers (single-channel DataPixx pixel mode)

| Event | KIT channel | MNE channel | Top-left pixel RGB | Frame |
|---|---|---|---|---|
| reversal_to_a | 224 | MISC 001 | [4 0 0] | first frame of pattern A after a reversal |
| reversal_to_b | 225 | MISC 002 | [16 0 0] | first frame of pattern B after a reversal |
| pattern_fade_out | 226 | MISC 003 | [64 0 0] | first frame of the fade-out |
| pattern_fade_in | 227 | MISC 004 | [0 1 0] | first frame of the fade-in |
| run_start | 228 | MISC 005 | [0 4 0] | first frame of the 2 s grey baseline |
| run_end | 229 | MISC 006 | [0 16 0] | end of the final 2 s grey (completed runs only) |
| off | none | | [0 0 0] | every other frame |

Each pulse lasts one 120 Hz frame (8.33 ms) and is checked from the flip
timestamps. A completed run has `nReversals + 4` pulses (244 by default),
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

`events.tsv` has one row per trigger pulse in time order (run start, fade in,
one row per reversal, fade out, run end; `pattern` = polarity on screen). As in the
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
   stimuli*) and of the safety limits in `flipped_squares_config.m`. The
   pattern is now on screen for the whole block (continuous reversal), so
   include the exposure time in that review.
2. Set the stimulus computer's desktop background on the projector screen to
   **black**, so opening/closing the experiment window is never a bright step.
   The window fades grey to black over 2 s before it closes.
3. Run `main('validate')`, then a *Debug* or *Full rehearsal* run.
4. Check channels 224 to 229 with `general/test_all_meg_channels_triggers.m`.
5. Start KIT acquisition before pressing SPACE.
