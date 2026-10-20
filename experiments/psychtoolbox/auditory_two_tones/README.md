# Two-tone passive auditory localizer

Passive listening to a low and a high pure tone (default 500 / 1000 Hz, 0.1 s,
10 ms ramps, -2 dBFS) through the foam insert earphones while fixating a
static red dot. Suitable for participants with epilepsy (static screen, ramped
tones, capped level). Full documentation:
`docs/source/4-meg-experiments-gallery/experiments/psychtoolbox/auditory-two-tones.rst`.

```matlab
cd experiments/psychtoolbox/auditory_two_tones
main              % launcher: run length shown live; "Play test tones" for comfort
main('validate')  % headless self-test
```

## Audio and triggers

Sound: PsychPortAudio, stimulus PC default device, low-latency mode, 48 kHz
stereo (same route as the lab's other KIT auditory tasks). Each tone is
scheduled to start exactly on the video frame carrying its trigger (the
schedule is anchored to a real flip ~0.1 s earlier); PsychPortAudio's reported
start is logged and production stops if it differs from the trigger by > 2 ms.

| Event | KIT | MNE | RGB |
|---|---|---|---|
| tone_low onset | 224 | MISC 001 | [4 0 0] |
| tone_high onset | 225 | MISC 002 | [16 0 0] |
| tone_offset | 226 | MISC 003 | [64 0 0] |
| run_start | 228 | MISC 005 | [0 4 0] |
| run_end (completed runs) | 229 | MISC 006 | [0 16 0] |

`2 x nTrials + 2` one-frame pulses per completed run, one `events.tsv` row each.

## Defaults and limits

| Parameter | Default | Hard limit |
|---|---|---|
| Tones (half low, half high) | 120 | even, <= 1000, run <= 15 min |
| Frequencies | 500, 1000 Hz | 250-4000 Hz |
| Tone duration | 0.1 s | 0.05-1.0 s |
| Ramp | 0.01 s | >= 5 ms, <= 25 % of tone |
| Level | -2 dBFS (0.79, as the lab's other tone tasks) | -60 to -1 dBFS |
| SOA (uniform jitter, exact length) | 1.2-1.6 s | 0.8-5 s, silence >= 0.5 s |

Default run: 2 s + 120 x 1.4 s = **2 min 50 s**. dBFS is digital: calibrate the
chain once to a comfortable SPL and keep the Windows volume fixed. Measure the
sound-card-to-ear delay once and add it when epoching.

## Console and aborts

The console prints `Tone k/N done, M left, about T to go` after each
tone. ESC/Q saves everything so far: `events.tsv` has one row per trigger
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

`data/sub-*/ses-*/meg/*_events.tsv/.json` (one row per pulse; `onset`/`sample`
`n/a` until filled), `beh/*_beh.tsv/.json` (one row per tone with frame and
audio timing), `stimuli/task-twotones/*.wav` (exact sounds, hashed names),
`sourcedata/` (snapshot, console log). Fill onsets after MNE-BIDS conversion:

```bash
python experiments/psychtoolbox/auditory_two_tones/fill_events_onsets.py \
    --events <events.tsv> --raw <recording.con/.fif> --out <BIDS meg/ events.tsv>
```

`onset = pulse - trigger_delay` (trigger_delay = trigger frame - sound time).
