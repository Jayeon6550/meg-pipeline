# Cued left/right button press

A low-contrast arrow at fixation cues which hand to press with:
**left box = left hand, right box = right hand** (any button). Lateralized
motor fields, cue responses, accuracy and RT. Suitable for participants with
epilepsy (small low-contrast cue, mean-grey screen). Full documentation:
`docs/source/4-meg-experiments-gallery/experiments/psychtoolbox/button-press-lr.rst`.

```matlab
cd experiments/psychtoolbox/button_press_lr
main              % launcher: run length shown live; "Preview cues"
main('validate')  % headless self-test
```

## Responses and triggers

Production reads the RESPONSEPixx boxes from the DataPixx **DIN log** (hardware
timestamps; lab mapping: DIN bits 0-4 right box, 5-9 left box). DataPixx
markers latched at every trigger frame put RTs and press-to-trigger delays on
the same hardware clock (early-latched markers are detected and corrected).
Rehearsal/debug presets use the keyboard: **F = left, J = right**.

| Event | KIT | MNE | RGB |
|---|---|---|---|
| cue_left | 224 | MISC 001 | [4 0 0] |
| cue_right | 225 | MISC 002 | [16 0 0] |
| press_left | 226 | MISC 003 | [64 0 0] |
| press_right | 227 | MISC 004 | [0 1 0] |
| run_start | 228 | MISC 005 | [0 4 0] |
| run_end (completed runs) | 229 | MISC 006 | [0 16 0] |

Every press gets a one-frame trigger on the first free frame (never adjacent to
another trigger frame, normally 1-2 frames after the press); the exact delay is
logged as `trigger_delay`, so filled press onsets are the button presses.

## Defaults and limits

| Parameter | Default | Hard limit |
|---|---|---|
| Cues (half per hand) | 80 | even, <= 600, run <= 15 min |
| Cue duration | 0.5 s | 0.2-2.0 s |
| Response window | 1.5 s | >= 0.5 s, >= cue, ends >= 0.5 s before next cue |
| SOA (uniform jitter, exact length) | 3-4 s | 1.5-10 s |
| Arrow size / contrast | 3 deg / 0.4 | 0.4-6 deg / 0.1-0.6 |

Default run: 2 s + 80 x 3.5 s = **4 min 42 s**.

## Console and aborts

The console prints `Trial k/N done, M left, about T to go` after each
trial. ESC/Q saves everything so far: `events.tsv` has one row per trigger
actually sent, so a partial run can still be filled and analysed.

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

`meg/*_events.tsv/.json` (one row per pulse, sorted; columns include `hand`,
`response_type` first/extra/outside, `correct`, `response_time`, `button`,
`trigger_delay`), `beh/*_beh.tsv/.json` (one row per cue with the response and
a summary), `sourcedata/*_desc-presses_beh.tsv` (every press), snapshot and
console log. Fill onsets after MNE-BIDS conversion:

```bash
python experiments/psychtoolbox/button_press_lr/fill_events_onsets.py \
    --events <events.tsv> --raw <recording.con/.fif> --out <BIDS meg/ events.tsv>
```
