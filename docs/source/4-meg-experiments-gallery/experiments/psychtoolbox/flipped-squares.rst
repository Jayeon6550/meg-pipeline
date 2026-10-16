.. _meg-flipped-squares:

--------------------------------------------------------------------------
Experiment example (Psychtoolbox): Flipped squares, photosensitivity-safe
--------------------------------------------------------------------------

.. contents::
   :local:
   :depth: 2

Description
===========

A passive visual experiment for the KIT MEG system, designed for a participant
with **epilepsy**. A low-contrast checkerboard square is shown in two
polarity-flipped versions on a mean-luminance grey background while the
participant fixates a static red dot. There is no task and no response box.

- ``pattern_a``: top-left check light.
- ``pattern_b``: the same checkerboard with light and dark swapped.

Both patterns contain exactly the same luminances in equal areas, so they
differ only in the spatial arrangement of light and dark. The experiment yields
a clean visual onset/offset response with minimal photic stimulation, and the
A/B contrast isolates polarity-specific (local contrast-reversal) responses.

Code:
:github-file:`experiments/psychtoolbox/flipped_squares <experiments/psychtoolbox/flipped_squares/main.m>`
(start with ``main.m``; see `Files`_).

.. figure:: figures-flipped-squares/stimuli.png
   :width: 80%
   :alt: Pattern A and pattern B checkerboards on a grey background with a red fixation dot

   The two stimuli with default settings: 4 x 4 checks, Michelson contrast
   0.40, 10 deg (2.5 deg checks), on grey 128. The red fixation dot is
   visible throughout the run.

Presentation sequence
=====================

After the operator presses SPACE, a run-start trigger (KIT 228) marks the
beginning of a 2 s grey baseline. Each trial then shows one pattern for the
stimulus duration, followed by a grey interstimulus interval (ISI). The
fixation dot never changes. Every event that analysis needs has its own
hardware trigger:

- **pattern onset** (KIT 224 for A, 225 for B);
- **pattern offset** (KIT 226, both patterns);
- **run start** (KIT 228) and **run end** (KIT 229, completed runs only).

A completed run therefore contains ``2 x nTrials + 2`` pulses, each with
exactly one row in ``events.tsv``.

.. figure:: figures-flipped-squares/trial-timeline.png
   :width: 100%
   :alt: Timeline of baseline, three trials and the corresponding trigger pulses

   Default timing: 0.5 s pattern, 1.5 s grey ISI, so one onset every 2 s.
   Each trigger is a single 120 Hz frame. The offset pulse sits on the first
   offset-ramp frame (0.35 s with the default 0.15 s ramp); ``run_end`` follows
   the final ISI.

Pattern onset and offset use a raised-cosine **contrast ramp** (default
0.15 s, i.e. 18 frames at 120 Hz, so the pattern fades in and out gently;
with the default 0.5 s stimulus it is at full contrast for 0.2 s). The ramp scales only the check contrast
around the background, so the mean luminance stays constant during the ramp
as well. Triggers mark the first frame on which the contrast changes:

- the **onset** trigger is on the first onset-ramp frame;
- the **offset** trigger is on the first offset-ramp frame (the first frame
  below full contrast), or on the first grey frame when the ramp is 0.

Each trigger is cleared on the next frame (with no ramp, an extra grey frame
is flipped to clear the offset trigger). Stimulus duration is measured from
the first pattern frame to the first grey frame (ramps included).

.. figure:: figures-flipped-squares/onset-offset-frames.png
   :width: 100%
   :alt: Frame-by-frame contrast at pattern onset and offset with the trigger frame highlighted

   Frame-level view of one trial, drawn with a 0.05 s ramp for legibility
   (the default is now 0.15 s). Full contrast is reached one ramp length
   after the onset trigger; the offset trigger is one ramp length before the
   planned offset and the pattern is fully gone at 500 ms. Set the ramp to 0 for abrupt
   transitions (onset trigger on the first full-contrast frame, offset trigger
   on the first grey frame).

Onsets are scheduled on a fixed grid relative to the run-start frame
(``2 s + k x (stimulus + ISI)``), so timing errors never accumulate across a
run.

Photosensitivity safety
=======================

.. important::

   This protocol is intended for a participant with epilepsy. **Obtain the
   responsible clinician's approval of the stimulus (use *Preview stimuli*) and
   of the safety limits before the session**, and record that approval with the
   study protocol. The limits are a conservative reading of published
   guidance; they are not a clinical guarantee.

Published guidance on visually induced seizures (Epilepsy Foundation expert
consensus, Harding et al. 2005; updated review, Fisher et al. 2022,
*Epilepsia*; ITU-R BT.1702 and UK broadcast guidance) identifies the main risk
factors as luminance changes at 3 or more per second, oscillating patterns with
5 or more light-dark stripe pairs, flashing areas above roughly 10 to 25 % of
the visual field, high luminance, and saturated red flashes. The experiment
stays far from each of them:

.. list-table::
   :header-rows: 1
   :widths: 22 24 54

   * - Property
     - Default / hard limit
     - How it is kept safe
   * - Mean luminance
     - constant
     - Light and dark checks are symmetric around the grey background and an
       even number of checks gives equal areas. Pattern A, pattern B and the
       grey screen therefore have the **same mean luminance**: there is no
       full-field flash at onset, offset or reversal.
   * - Contrast (Michelson)
     - 0.40 / 0.05 to 0.60
     - Never black/white. Pixel values 77 / 128 / 179 at the default.
   * - Onset rate
     - 0.5/s / at most 1/s
     - At most 2 luminance transitions per second (below 3/s).
   * - Pattern
     - 4 x 4 / at most 8 x 8; each check at least 1 deg
     - At most 4 light-dark pairs per side (below 5); at most 0.5 cycles/deg.
   * - Size
     - 10 deg (about 5 % of the screen) / at most 12 deg (about 7 %)
     - Central field, well below the 10-25 % area at which risk rises.
   * - Onset/offset ramp
     - 0.15 s / 0 or 1 frame to 0.25 s
     - Softens every transition.
   * - Fixation dot
     - static red, 0.2 deg
     - Never changes, so it is not a red flash.
   * - Run length
     - at most 15 min
     - Split longer sessions into runs with breaks.
   * - Window open/close
     - 2 s fade to black
     - Psychtoolbox splash/test screens are disabled (``VisualDebugLevel 1``);
       the screen fades grey to black before closing, after the end screen and
       after an abort. Set the projector desktop background to black.

The limits are defined once in ``cfg.safety`` in
:github-file:`flipped_squares_config.m <experiments/psychtoolbox/flipped_squares/flipped_squares_config.m>`.
They are **not editable from the launcher**. ``flipped_squares_check_params.m``
enforces them in the launcher (Start stays disabled) and again at the start of
every run, so scripted calls cannot bypass them. Non-numeric, non-double,
fractional or out-of-range values are refused, and so is a ramp shorter than
one frame. The *Preview stimuli* button only renders stimuli that pass the
limits.

ESC or Q stops the run at once: the pattern is replaced by grey on the next
frame, the trigger pixel is cleared, and the screen fades to black.

Conditions and randomization
============================

The two patterns are shown equally often (the number of trials must be even).
Each run is randomized separately with these constraints:

- exactly ``nTrials / 2`` presentations of each pattern;
- no pattern more than three times in a row.

The sequence is drawn position by position with probability proportional to
the remaining count of each pattern, which stays efficient for long runs. The
MATLAB RNG state before and after schedule generation is saved with the run.

MEG setup
=========

Trigger protocol
^^^^^^^^^^^^^^^^

Single-channel DataPixx pixel mode, with the same RGB codes as
:github-file:`trigger_template.m <experiments/psychtoolbox/general/trigger_template.m>`
and the Arabic language localizer. The mapping is defined once in
:github-file:`flipped_squares_trigger_map.m <experiments/psychtoolbox/flipped_squares/flipped_squares_trigger_map.m>`.

.. list-table::
   :header-rows: 1
   :widths: 34 14 16 16 20

   * - Event
     - KIT channel
     - MNE channel
     - Pixel RGB
     - When
   * - ``pattern_a``
     - 224
     - ``MISC 001``
     - ``[4 0 0]``
     - First frame of the pattern
   * - ``pattern_b``
     - 225
     - ``MISC 002``
     - ``[16 0 0]``
     - First frame of the pattern
   * - ``pattern_offset``
     - 226
     - ``MISC 003``
     - ``[64 0 0]``
     - First frame below full contrast
   * - ``run_start``
     - 228
     - ``MISC 005``
     - ``[0 4 0]``
     - First frame of the baseline
   * - ``run_end``
     - 229
     - ``MISC 006``
     - ``[0 16 0]``
     - End of a completed run
   * - off
     - none
     - none
     - ``[0 0 0]``
     - Every other frame

A completed run contains ``nTrials`` onset pulses (224 + 225),
``nTrials`` offset pulses (226), one ``run_start`` and one ``run_end``: 242
pulses for the default 120 trials. An aborted run has no ``run_end``, and the
trial interrupted on screen has an onset but no offset pulse; ``events.tsv``
always lists exactly the pulses that were sent. Each pulse lasts one refresh
(8.33 ms at 120 Hz); the script checks every pulse width from the flip
timestamps; a pulse off by more than half a frame is logged and printed as a warning.

Channels 224, 225, 226, 228 and 229 must be wired and checked on the KIT
before the first session (``test_all_meg_channels_triggers.m`` pulses all of 224-231). The trigger marks the start of frame
scan-out, not the moment the participant sees the image: see
:doc:`Display and trigger timing </2-meg-kit-system/8-display-and-trigger-timing>`
for the measured projector lag (+8.36 ms). With the default ramp the pattern
reaches full contrast 150 ms after the trigger.

DataPixx and display safety
^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. warning::

   The background of this task is **grey (128)**, not black. In pixel mode a
   grey top-left pixel would raise trigger lines. The code therefore draws the
   trigger rectangle explicitly black on every frame that is not an intended
   trigger, including text screens and recovery frames.

#. DataPixx is opened, set to DLP sequence program 0, with pixel mode
   **disabled** while the instruction screen is visible.
#. Pixel mode is enabled only after the operator presses SPACE, while the
   trigger pixel on screen is black.
#. Pixel mode is disabled before the end screen is drawn.
#. On abort or crash, the stimulus is cleared to grey with a black trigger
   pixel and pixel mode is disabled **before** any file is written.
#. The mouse cursor is hidden on the stimulus screen and parked in its
   centre, so it can never cover the trigger pixel.
#. 30 trigger-free warm-up frames (0.25 s, ``cfg.warmupFrames``) follow
   SPACE before the run-start pulse. The first flips after the start screen
   can return a bad timestamp on the stimulus PC (PTB "beamposition
   timestamping computed an impossible stimulus onset"); the warm-up keeps
   that away from every trigger frame.
#. Production requires a measured refresh of 120 +/- 0.5 Hz. Every stimulus,
   ISI or trigger pulse outside one frame of its target is logged in the
   ``*_ok`` columns and printed as a warning. Timing never stops a run.
#. A pulse whose flip timestamps give less than half a frame (impossible for
   a 1-frame pulse) is a timestamp error, not a trigger error: it is counted
   in ``RunInfo.n_timestamp_anomalies`` in ``beh.json`` and never stops the
   run. The hardware pulse is still there for ``fill_events_onsets.py``.

Geometry
^^^^^^^^

Degrees are converted to pixels with the KIT projector geometry measured on
2026-09-06 (60 cm viewing distance, 65 x 37 cm projected image), using the
full screen width so windowed debug runs show the same sizes. The realized
square size in pixels and degrees is saved with every run. Update
``viewingDistanceCm`` / ``screenWidthCm`` in the config if the setup changes.
The PROPixx is specified with a linear gamma (``displayGamma = 1``); if a
photometer measurement shows otherwise, enter the measured exponent and the
pixel values are recomputed in luminance units.

Running the experiment
======================

Launcher
^^^^^^^^

.. code-block:: matlab

   cd experiments/psychtoolbox/flipped_squares
   main              % opens the launcher (production preset selected)

.. figure:: figures-flipped-squares/launcher.png
   :width: 75%
   :alt: Launcher window with subject, session, run, preset, run parameters and the planned run length

   The launcher. The planned **run length** is recomputed whenever a value
   changes (press Enter or Tab after typing), together with the number of A/B
   presentations, onset rate, check size and square size. The Checks box lists
   every reason the run cannot start.

- **Subject / Session / Run**: BIDS labels (letters and digits only; a
  ``sub-`` or ``ses-`` prefix is accepted). The next free run number for the
  chosen subject, session and preset is suggested automatically; an existing
  run is never overwritten.
- **Run parameters**: number of trials, stimulus duration, ISI, contrast,
  square size, checks per side and ramp. The allowed range is shown next to
  each field.
- **Preview stimuli** shows both patterns at the projector geometry (the
  operator monitor's size and luminance differ from the PROPixx).
- **Start** is disabled while anything is invalid. A production start asks
  for confirmation that KIT recording is running.

.. list-table:: Presets
   :header-rows: 1
   :widths: 18 13 41 28

   * - Preset
     - DataPixx
     - Display and checks
     - Output folder
   * - Production
     - ON
     - Full screen, 120 Hz required, sync tests on, timing logged only
     - ``data/``
   * - Full rehearsal
     - OFF
     - Full screen, refresh not enforced
     - ``data_rehearsal/``
   * - Debug
     - OFF
     - Windowed, sync tests skipped, visible 50 x 50 px trigger patch
     - ``data_rehearsal/``

Operator keys: **SPACE** starts the run, **ESC** or **Q** stops it at any time
and saves the partial data. The participant never presses anything.

The console prints a progress line after each trial (``Trial 17/120 done, 103
left, about 3 min 26 s to go``). A run stopped early keeps the standard file
names with ``RunStatus`` ``aborted`` in ``beh.json``; ``events.tsv`` has
exactly one row per trigger actually sent, so its onsets can be filled from the
MEG recording and the completed trials analysed.

Run length
^^^^^^^^^^

``run length = 2 s baseline + nTrials x (stimulus + ISI)``

.. list-table::
   :header-rows: 1
   :widths: 20 20 20 40

   * - Trials
     - Stimulus + ISI
     - Run length
     - Note
   * - 120
     - 0.5 + 1.5 s
     - 4 min 02 s
     - Default
   * - 200
     - 0.5 + 1.5 s
     - 6 min 42 s
     -
   * - 300
     - 0.5 + 1.5 s
     - 10 min 02 s
     -
   * - 440
     - 0.5 + 1.5 s
     - 14 min 42 s
     - Close to the 15 min limit

Scripted launch
^^^^^^^^^^^^^^^

Passing a struct bypasses the launcher; the safety limits still apply.

.. code-block:: matlab

   spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
   spec.params = struct('nTrials', 10);   % optional overrides, plain doubles
   main(spec)                             % run = next free run number

   main('validate')                       % headless self-test (no PTB needed)

Psychtoolbox on Windows
^^^^^^^^^^^^^^^^^^^^^^^

As in the Arabic localizer, ``PsychStartup`` is called before ``Screen`` so
the GStreamer and libusb DLLs are found even when ``startup.m`` omits it.

Before the session
==================

#. Clinician approval of the stimulus and the safety limits.
#. Set the stimulus computer's desktop background on the projector screen to
   **black**.
#. Run ``main('validate')`` after any change to the code or configuration.
#. Run a *Debug* or *Full rehearsal* run on the stimulus computer.
#. Verify KIT channels 224, 225, 226, 228 and 229 with
   :github-file:`test_all_meg_channels_triggers.m <experiments/psychtoolbox/general/test_all_meg_channels_triggers.m>`
   if the setup or wiring changed, then record a short production test run
   and check its pulse counts (see `Preprocessing`_).
#. Start KIT acquisition, confirm the participant is fixating, press SPACE.

Saved data (BIDS)
=================

Output is written below the experiment folder in a BIDS tree (``data/`` for
production, ``data_rehearsal/`` for the other presets; both Git-ignored):

.. code-block:: text

   data/
     dataset_description.json
     README
     sub-P01/ses-01/meg/sub-P01_ses-01_task-flippedsquares_run-01_events.tsv
     sub-P01/ses-01/meg/sub-P01_ses-01_task-flippedsquares_run-01_events.json
     sub-P01/ses-01/beh/sub-P01_ses-01_task-flippedsquares_run-01_beh.tsv
     sub-P01/ses-01/beh/sub-P01_ses-01_task-flippedsquares_run-01_beh.json
     stimuli/task-flippedsquares/checks-4_contrast-398_px-156_gamma-100_pattern-a.png
     stimuli/task-flippedsquares/checks-4_contrast-398_px-156_gamma-100_pattern-b.png
     sourcedata/sub-P01/ses-01/beh/sub-P01_ses-01_task-flippedsquares_run-01_desc-snapshot_beh.mat
     sourcedata/sub-P01/ses-01/beh/sub-P01_ses-01_task-flippedsquares_run-01_desc-matlabconsole_log.txt

All files are written when the run is initialized, every 20 trials (only if
at least 0.4 s remain before the next onset), and at completion, abort or
crash. ``RunStatus`` in both JSON sidecars is ``initialized``, ``running``,
``completed``, ``aborted`` or ``crashed``.

``events.tsv`` (meg/)
^^^^^^^^^^^^^^^^^^^^^

**One row per trigger pulse**, in time order: ``run_start``, then for each
presentation an onset row (``pattern_a``/``pattern_b``) and an offset row
(``pattern_offset``), then ``run_end``. The onset and offset rows of a
presentation share ``presentation_index`` and ``pattern``.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Column
     - Content
   * - ``onset``
     - ``n/a`` from the stimulus computer; filled in preprocessing (seconds
       from the first sample of the MEG recording).
   * - ``duration``
     - Onset rows: measured on-screen duration (first ramp frame to first grey
       frame); ``n/a`` if the trial was interrupted. Other rows: 0.
   * - ``trial_type``
     - ``run_start``, ``pattern_a``, ``pattern_b``, ``pattern_offset``,
       ``run_end``.
   * - ``value``
     - Integer event id = KIT channel (224, 225, 226, 228, 229); unique per
       ``trial_type``.
   * - ``sample``
     - ``n/a``; filled in preprocessing.
   * - ``channel``
     - KIT trigger channel, read by the lab's single-channel sanity check.
   * - ``pattern``
     - ``a`` or ``b`` on onset and offset rows (which pattern ended), ``n/a``
       on run markers.
   * - ``stim_file``
     - Image path relative to the dataset ``stimuli/`` folder.
   * - ``onset_from_run_start``
     - Flip time of the frame carrying the pulse minus that of the run-start
       frame (stimulus-computer clock), used to verify the recorded triggers.
   * - ``presentation_index``
     - Position in the planned sequence (0 for ``run_start``).
   * - ``planned_duration``, ``ramp_duration``
     - Configured duration; realized ramp (whole frames).
   * - ``contrast``
     - Realized Michelson contrast after 8-bit rounding.
   * - ``hardware_emitted``
     - 1 if DataPixx pixel mode was active for this pulse (production), 0 in
       rehearsals.

``events.json`` documents every column and carries everything needed to
process the run without the MATLAB files:

.. list-table::
   :header-rows: 1
   :widths: 32 68

   * - Key
     - Content
   * - ``TriggerMode``
     - ``single_channel`` (required by the KIT pipelines).
   * - ``TriggerChannels``
     - For each KIT channel: MNE channel name, ``trial_type`` and pixel RGB.
   * - ``ExpectedTriggerCounts``
     - Number of pulses each channel must contain for this run.
   * - ``TriggerDefinitions``
     - Which frame each trigger marks (onset, offset, run start, run end).
   * - ``TriggerPulseFrames``, ``MeasuredRefreshRateHz``
     - Pulse length in frames and the measured display refresh.
   * - ``TriggerToProjectorLagSeconds``
     - 0.00836 s, the measured trigger-to-projector delay (logged, never
       applied to any time in the table).
   * - ``RunStatus``, ``RunComplete``
     - ``completed``/``aborted``/``crashed``...; ``true`` only when
       ``run_end`` was sent.
   * - ``TaskParameters``
     - The seven run parameters.
   * - ``StimulusPresentation``
     - Operating system, Psychtoolbox version and code version.

As in the Arabic localizer, ``onset`` and ``sample`` are written as ``n/a``
because only the recording knows them; the file becomes validator-ready once
they are filled (next section).

``beh.tsv`` (beh/)
^^^^^^^^^^^^^^^^^^

One row per **planned** presentation, including ones not reached in an aborted
run: pattern, trigger code, status, planned and measured onset (relative to
run start and as absolute Psychtoolbox VBL times), offset-trigger time, onset
and offset errors in ms, measured stimulus, ISI, onset-pulse and offset-pulse
durations, the four timing checks, and the number of flips and missed flips. ``beh.json`` describes each
column and stores the full parameter set, derived timing, safety limits,
realized stimulus values (pixel values, contrast, size in px and deg), display
information, hardware state and trigger map.

``sourcedata/``
^^^^^^^^^^^^^^^

The ``.mat`` snapshot contains everything above plus the RNG states; the
console log is a per-run MATLAB diary that is never appended to.

Preprocessing
=============

Filling ``onset`` and ``sample``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

:github-file:`fill_events_onsets.py <experiments/psychtoolbox/flipped_squares/fill_events_onsets.py>`
detects the pulses on ``MISC 001``-``MISC 008`` with the lab's
``detect_pulses_on_channel`` (the detector used by the single-channel sanity
check), checks that the recorded sequence of channels is **identical** to the
logged sequence, and writes the events table with ``onset`` and ``sample``
filled:

.. code-block:: bash

   python experiments/psychtoolbox/flipped_squares/fill_events_onsets.py \
       --events data/sub-P01/ses-01/meg/sub-P01_ses-01_task-flippedsquares_run-01_events.tsv \
       --raw    <path>/sub-P01_ses-01_task-flippedsquares_run-01_meg.con \
       --out    <BIDS root>/sub-P01/ses-01/meg/sub-P01_ses-01_task-flippedsquares_run-01_events.tsv

- Every row with ``hardware_emitted = 1`` is matched one-to-one, in order, to
  a recorded pulse on its channel (all five channels). If any pulse is missing
  or extra, nothing is written and the message names the first mismatch and
  the per-channel counts.
- ``ExpectedTriggerCounts`` in ``events.json`` gives the same counts for the
  lab's ``1-kit_count_sanity_check_single_channel.py``; a missing ``run_end``
  (``RunComplete: false``) means the run was not completed.
- The recorded intervals are compared with ``onset_from_run_start``; a
  difference above 2 ms is reported as a warning.
- Rows with ``hardware_emitted = 0`` (rehearsals) stay ``n/a``.
- MNE-BIDS ``write_raw_bids`` writes its own ``_events.tsv`` to the same path,
  so run this **after** conversion and write to the BIDS ``meg/`` folder.

Epoching
^^^^^^^^

``sample`` counts from the first sample of the file. MNE event arrays include
``first_samp``, and the projector lag should be added when millisecond timing
matters:

.. code-block:: python

   import mne
   import numpy as np
   import pandas as pd

   raw = mne.io.read_raw_kit(con_path, preload=True)
   ev = pd.read_csv(filled_events_tsv, sep="\t")
   ev = ev[ev.trial_type.isin(["pattern_a", "pattern_b"])]

   lag = round(0.00836 * raw.info["sfreq"])   # trigger -> projector
   events = np.c_[ev["sample"].astype(int) + raw.first_samp + lag,
                  np.zeros(len(ev), int), ev["value"].astype(int)]
   epochs = mne.Epochs(raw, events, event_id={"pattern_a": 224, "pattern_b": 225},
                       tmin=-0.2, tmax=0.8, baseline=(None, 0), preload=True)

For offset-locked epochs use the ``pattern_offset`` rows (value 226) and the
``pattern`` column to split A and B. Apply the same lag correction to every
trigger type.

With a non-zero ramp, contrast changes over ``ramp_duration`` seconds after
each trigger (rising after onset, falling after offset), which smears and
delays the earliest components slightly; keep the ramp constant within a
study.

Validation
==========

``main('validate')`` runs
:github-file:`self_test.m <experiments/psychtoolbox/flipped_squares/self_test.m>`
without Psychtoolbox. It checks:

- the trigger map (codes, unique channels, run start separate);
- that the presets and safety limits respect the guidance above, and that the
  default run length is 4 min 02 s;
- that 20 unsafe or invalid parameter sets are refused (excessive contrast,
  rate, size or check count, odd checks, odd or fractional trial counts,
  integer or logical types, sub-frame ramps, runs over 15 min);
- the images: exact polarity flip, identical mean luminance for A, B and the
  background, realized contrast, check count (also with gamma 2.2);
- 200 random schedules: balance, run-length constraint, fixed onset grid;
- BIDS labels, file names and the content of every output file for a
  completed and an aborted run: one row per pulse, time order, each offset
  directly after its own onset, ``run_end`` only when complete,
  ``ExpectedTriggerCounts`` equal to the table.

During development the run loop was also exercised end to end against a
simulated 120 Hz Psychtoolbox/DataPixx clock, with and without a ramp:

- all 22 pulses of a 10-trial run (run start, 10 onsets, 10 offsets, run end)
  lasted exactly one frame, carried the correct code and fell on the planned
  frame;
- the onset trigger was always on the first frame with contrast > 0, and the
  offset trigger on the first frame below full contrast;
- the pulse sequence matched ``events.tsv`` row for row, including an aborted
  run;
- a synthetic KIT recording built from those frames was filled by
  ``fill_events_onsets.py`` with every sample exact;
- no frame with pixel mode on lacked an explicit trigger pixel, the
  background never changed level, and aborts cleared the
  screen and disabled pixel mode before saving.

Confirm on the real rig with a recorded rehearsal before the first
participant.

Files
=====

.. list-table::
   :header-rows: 1
   :widths: 38 62

   * - File
     - Role
   * - ``main.m``
     - Launcher, run loop, drawing, DataPixx and cleanup.
   * - ``flipped_squares_config.m``
     - Presets, default parameters, **safety limits**, geometry.
   * - ``flipped_squares_check_params.m``
     - Parameter and safety validation, planned run length.
   * - ``flipped_squares_trigger_map.m``
     - Event names, KIT channels and RGB codes.
   * - ``flipped_squares_make_images.m``
     - Builds the two checkerboards in luminance units.
   * - ``flipped_squares_build_schedule.m``
     - Balanced, constrained random sequence and planned onsets.
   * - ``flipped_squares_build_events.m``
     - ``events.tsv`` table and ``events.json`` sidecar.
   * - ``flipped_squares_write_outputs.m``
     - Writes events, beh and snapshot for each save.
   * - ``flipped_squares_bids_*.m``, ``flipped_squares_next_run.m``
     - BIDS labels, paths, dataset files, next free run.
   * - ``flipped_squares_write_tsv.m``, ``flipped_squares_write_json.m``
     - TSV/JSON writers (``n/a`` for missing values).
   * - ``self_test.m``
     - Headless test suite.
   * - ``fill_events_onsets.py``
     - Fills ``onset``/``sample`` from the KIT recording.

The figures on this page are generated by
:github-file:`make_figures.py <docs/source/4-meg-experiments-gallery/experiments/psychtoolbox/figures-flipped-squares/make_figures.py>`
(the launcher image is a screenshot).

Open decisions before collection
================================

.. warning::

   - Clinician sign-off on stimulus, limits, run length and number of runs.
   - Photometer measurement of the grey, light and dark luminance on the
     PROPixx (cd/m\ :sup:`2`) and of the display gamma.
   - Planned contrasts (onset response; pattern A vs B) and the number of
     trials per condition needed.
   - The passive design has no behavioural attention check; consider eye
     tracking or a fixation check if attention must be documented.

References
==========

- Harding G, Wilkins AJ, Erba G, Barkley GL, Fisher RS (2005). Photic- and
  pattern-induced seizures: expert consensus of the Epilepsy Foundation of
  America Working Group. *Epilepsia* 46(9):1423-1425.
  https://doi.org/10.1111/j.1528-1167.2005.31305.x
- Fisher RS, Acharya JN, Baumer FM, et al. (2022). Visually sensitive seizures:
  an updated review by the Epilepsy Foundation. *Epilepsia* 63(4):739-768.
  https://doi.org/10.1111/epi.17175
