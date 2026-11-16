.. gallery-section: psychtoolbox

.. _meg-arabic-language-localizer:

-----------------------------------------------------------------------
Experiment example (Psychtoolbox): Arabic language functional localizer
-----------------------------------------------------------------------

.. contents::
   :local:
   :depth: 2

Description
===========

This passive visual localizer presents four stimulus classes for identifying
language- and category-responsive cortex in the KIT MEG system:

- Arabic words;
- pronounceable Arabic nonwords;
- faces;
- houses.

There are 20 unique stimuli in each class (80 total).  Every stimulus appears
once in each of two separately randomized passes, subject to cross-pass
constraints, giving **160 presentations**.  The participant simply looks at
the centre of the screen; there are no targets, decisions, or response-box
events.

This is the MEG adaptation of ``arabic_localizer_minimal`` from the SEEG
experiment collection.  It preserves the stimuli, passive task, timing, and
constrained randomization while replacing the Arduino marker with
condition-specific DataPixx pixel-mode triggers.

Presentation sequence
^^^^^^^^^^^^^^^^^^^^^

.. important::

   The source SEEG task requested a 60 Hz display.  This MEG adaptation
   deliberately targets the MEG PROPixx projector's **120 Hz** refresh rate.
   Each 1 s stimulus and blank is nominally 120 refreshes, the 2 s baseline is
   nominally 240 refreshes, and a one-refresh trigger pulse is nominally
   8.33 ms.  Production aborts unless Psychtoolbox measures 120 +/- 0.5 Hz.

After the operator presses SPACE, a run-start pulse begins a 2 s black baseline.
Each trial then displays its 255x255 px source image in a centred 500x500 px
destination rectangle for 1 s, followed by a black screen for 1 s.  There is
no fixation mark and no break between the two passes.  The stimulus/blank
sequence therefore lasts **320 s (5 min 20 s)**, plus the 2 s pre-run baseline.

At stimulus onset, the condition's RGB value is written into the 1x1 top-left
trigger rectangle and the texture is drawn before the **same**
``Screen('Flip')``.  On the next 120 Hz refresh, the same texture is redrawn
with a black trigger pixel.  The stimulus remains continuous for 1 s while the
trigger pulse is scheduled for one refresh (nominally 8.33 ms).  The script
checks the two flip timestamps; the electrical pulse width must still be
verified on the acquisition system.

.. figure:: figures-arabic-localizer/trial-timeline.png
   :width: 100%
   :alt: Timeline for the Arabic language localizer

   Operator start, the pre-run baseline, and one stimulus/blank cycle.

.. figure:: figures-arabic-localizer/screen-trigger-map.png
   :width: 100%
   :alt: Schematic screen layout and trigger map for the Arabic language localizer

   Conceptual screen layout and condition trigger map.  The orange trigger
   square is magnified and recoloured for explanation; it is exactly 1x1 px
   in production and its real RGB value depends on the event.
   The figure is reproducible from the
   :github-file:`MATLAB diagram generator <experiments/psychtoolbox/arabic_localizer/figures-arabic-localizer/make_stimulus_diagram.m>`.

Conditions and randomization
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :widths: 26 18 56

   * - Condition
     - Unique items
     - Composition
   * - Arabic word
     - 20
     - Five items in each ``Artificial/Natural x length 4/5`` cell
   * - Arabic nonword
     - 20
     - Ten length-4 and ten length-5 items
   * - Face
     - 20
     - Pre-rendered face images
   * - House
     - 20
     - Pre-rendered house images

Each pass is randomized separately.  The scheduler applies constraints both
within and across the passes so that:

- every selected item occurs exactly once per pass;
- no condition occurs more than three times consecutively, including across
  the pass boundary; and
- the last item of pass 1 cannot immediately repeat as the first item of pass
  2.

The realized sequence and MATLAB RNG states from before and after schedule
generation are saved.  A headless self-test generates and checks 100 schedules
to protect these invariants.

MEG setup
=========

Trigger protocol
^^^^^^^^^^^^^^^^

The experiment uses ``single_channel`` trigger coding.  RGB values below are
the lab's direct 0--255 DataPixx pixel-mode values.

.. list-table::
   :header-rows: 1
   :widths: 27 18 22 33

   * - Event
     - KIT channel
     - Trigger-pixel RGB
     - When it occurs
   * - Arabic word
     - 224
     - ``[4 0 0]``
     - First refresh of the stimulus
   * - Arabic nonword
     - 225
     - ``[16 0 0]``
     - First refresh of the stimulus
   * - Face
     - 226
     - ``[64 0 0]``
     - First refresh of the stimulus
   * - House
     - 227
     - ``[0 1 0]``
     - First refresh of the stimulus
   * - Run start
     - 228
     - ``[0 4 0]``
     - First refresh of the 2 s pre-run baseline
   * - Trigger off
     - -
     - ``[0 0 0]``
     - Every non-triggered flip

The mapping is defined once in
:github-file:`meg_trigger_map.m <experiments/psychtoolbox/arabic_localizer/meg_trigger_map.m>`.
Channels 224--228 are the confirmed mapping for this protocol.  If facility
wiring or acquisition configuration changes later, update that function and
this table together, then repeat the channel test before collecting data.

Channels 224--227 encode the condition, not the stimulus identifier or
presentation number.  For a completed production run, first confirm during
preprocessing that the recording contains exactly 160 ordered condition
pulses and one run-start pulse on channel 228.  Resolve any dropped or extra
pulse before assigning stimulus identities by sequentially aligning the
trigger stream to the saved schedule.  For an aborted run, use the recovery
trial table's ``presented`` rows as the expected partial sequence.

The trigger marks the start of video scan-out rather than the instant the
projected image reaches the participant.  For the measured KIT/PROPixx delay
and the current correction, see :doc:`Display and trigger timing
</2-meg-kit-system/8-display-and-trigger-timing>`.

Display and DataPixx safety
^^^^^^^^^^^^^^^^^^^^^^^^^^^

Production mode follows the lab's pixel-mode rules:

#. DataPixx is opened, set to DLP sequence program 0, and left with pixel mode
   **disabled** while the operator instruction page is visible.
#. The top-left trigger rectangle is drawn black before pixel mode is enabled.
#. Pixel mode is enabled only after the operator starts the run.
#. A black trigger rectangle is drawn before every flip that is not meant to
   emit an event.
#. The final frame is black; pixel mode is disabled before end text is drawn.
#. Success, abort, and crash paths all reset priority and keyboard state, clear
   the trigger, disable pixel mode, close DataPixx, restore the cursor, and
   close Psychtoolbox.

Start and end are smooth, as in the other MEG experiments:

- no Psychtoolbox splash screen (``VisualDebugLevel`` 1), and the mouse
  cursor is hidden on the stimulus screen and parked in its centre;
- the instruction and end texts are soft grey (200) and fade in and out over
  1 s (``cfg.textFadeSeconds``) instead of appearing abruptly;
- after SPACE the text fades out, the fixation cross appears, and 30
  trigger-free frames (0.25 s, ``cfg.warmupFrames``) precede the run-start
  pulse, so a bad first-flip timestamp on the stimulus PC never lands on a
  trigger frame;
- the window closes on a black frame; set the projector's desktop background
  to black so closing MATLAB's window causes no luminance step.
- every image **fades in and out** with a 0.25 s raised-cosine luminance
  ramp (30 frames at 120 Hz; "Fade in / fade out" in the launcher) instead of switching on and
  off in one frame, and the fixation cross cross-fades the other way. The
  trigger is on the first (faint) ramp frame; the 1 s stimulus runs from that
  frame to the first fully blank frame, ramps included, so the run length is
  unchanged. Per-trial ``full_contrast_onset`` and ``offset_ramp_onset``
  (``beh.tsv``) and the realized ramp (``displayInfo.ramp_frames``,
  ``ramp_alphas``) are logged. When epoching, remember the image reaches full
  contrast one fade length (0.25 s by default) after the trigger. ``visual`` preview mode does not
  ramp.

Production uses the highest-numbered display in full-screen mode, leaves
Psychtoolbox synchronization tests enabled, measures the flip interval, and
requires **120 +/- 0.5 Hz**.  A stimulus, blank, or trigger pulse outside its
configured timing tolerance is logged (``*_timing_ok`` columns) and printed
as a warning; timing never stops a run.  No screen resolution is
changed by the script.  Before collection, confirm that the highest-numbered
display is actually the PROPixx output and record the 500 px square's physical
size and resulting visual angle.  The protocol's nominal eye-to-screen viewing
distance is **approximately 60 cm**; record the actual session geometry if it
differs materially.

Running the experiment
======================

Operator launcher
^^^^^^^^^^^^^^^^^

Open
:github-file:`main.m <experiments/psychtoolbox/arabic_localizer/main.m>`
in the MATLAB Editor and click **Run**.  The setup window has the same layout
as the other MEG experiments (flipped squares, two tones, button press); it
does not initialize DataPixx or Psychtoolbox merely to show this window.

- **Subject, Session, Run**: BIDS labels (letters and digits only; a
  ``sub-``/``ses-`` prefix is accepted and removed).  The subject field starts
  blank.  The run number is set to the next free run for that subject and
  session; typing a run marks it as manual, and a run whose files already
  exist cannot be started.
- **Preset**: production is selected by default (table below).
- **Run parameters**: number of passes (each pass shows every image once),
  image duration, blank duration and fade in/out.  The allowed range is shown
  next to each field.
- **Planned run**: the run length, recomputed whenever a value changes, the
  number of images per condition with its KIT channel, the fade length in
  frames and how long each image is at full contrast.
- **Checks**: what is wrong with the current values.  Start stays disabled
  until every value is valid.  A production start asks for confirmation that
  the KIT recording is running.
- **Preview stimuli** shows the first image of each condition; **Restore
  defaults** resets the run parameters.  Cancel, the window close button and
  Escape leave without creating any file.

.. list-table:: Run parameters
   :header-rows: 1
   :widths: 35 20 45

   * - Parameter
     - Default
     - Allowed
   * - Passes
     - 2 (160 images)
     - 1-4
   * - Image duration
     - 1.0 s
     - 0.3-3.0 s, fades included
   * - Blank + fixation cross
     - 1.0 s
     - 0.3-5.0 s; image + blank >= 1 s
   * - Fade in / fade out
     - 0.25 s
     - 0, or 1 frame to 0.4 s; both fades must fit in the image duration

A run longer than 15 min is refused; use fewer passes and record two runs.

.. list-table:: Launcher presets
   :header-rows: 1
   :widths: 20 15 30 35

   * - Preset
     - DataPixx
     - Display and operator input
     - Intended use
   * - Production (default)
     - On
     - Full-screen Psychtoolbox; PsychHID keyboard
     - MEG collection at required 120 Hz; saves to ``data/``
   * - Full rehearsal
     - Off
     - Full-screen Psychtoolbox; PsychHID keyboard
     - Complete rehearsal without hardware triggers; ``data_rehearsal/``
   * - Debug
     - Off
     - Windowed Psychtoolbox; PsychHID keyboard
     - 16-image display/timing rehearsal; ``data_rehearsal/``
   * - Visual preview
     - Off
     - Standard MATLAB figure; no PsychHID
     - 16-image content check without Psychtoolbox MEX files;
       ``data_rehearsal/``

These are coupled, validated presets rather than independent hardware
checkboxes.  In particular, the launcher cannot combine live DataPixx output
with the enlarged debug trigger patch or the non-Psychtoolbox visual backend.

Scripted launch and validation
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A spec struct bypasses the launcher; the parameter limits are still checked.
Short forms with only a subject use session 01 and the next free run:

.. code-block:: matlab

   cd('C:\path\to\neurowaves-lab-documentation\experiments\psychtoolbox\arabic_localizer')

   spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
   spec.params = struct('nPasses', 1);   % optional overrides
   main(spec)                            % run = next free run

   main('P01')                   % production: DataPixx + 120 Hz
   main('TEST', 'nohardware')    % full rehearsal without DataPixx
   main('TEST', 'debug')         % windowed 16-image rehearsal
   main('TEST', 'visual')        % local figure; no DataPixx or PTB MEX
   main([], 'debug')             % launcher with the debug preset selected
   main('validate')              % headless asset/schedule/limits self-test

Use ``visual`` on a local computer when the aim is only to inspect the images,
layout, sequence, and enlarged trigger patch.  It opens a short standard
MATLAB-figure preview with 16 presentations and starts automatically after
1.5 s.  This path calls neither DataPixx/VPixx nor any Psychtoolbox
``Screen`` or PsychHID function, so it also works when those native MEX files
cannot load.  Close the preview window to stop early and save an abort
snapshot.

The visual preview retains the 1 s image, 1 s black interval, and 2 s pre-run
baseline, but it is **not synchronized to vertical blanking** and performs no
120 Hz or flip-timing validation.  To make the trigger location inspectable,
it enlarges the production 1x1 pixel to 50x50 pixels and targets a 0.25 s
patch rather than the production one-refresh 8.33 ms.  Ordinary figure-rendering
overhead can extend that visible interval.  The patch uses the real,
deliberately low-intensity RGB code and may look nearly black on an ordinary
monitor; the window title also shows its condition, channel, and RGB value.
MATLAB/operating-system display scaling can make 500 figure pixels physically
different from 500 PROPixx pixels.  Treat this mode only as a content and
sequence check, never as a timing or MEG rehearsal.

``debug`` is the interactive version of the same short preview: SPACE starts
it and ESC/Q abort it, so a working PsychHID installation is required.
``nohardware`` runs the complete full-screen rehearsal without DataPixx but
also uses the PsychHID operator keyboard.  Unlike ``visual``, both modes use
Psychtoolbox ``Screen``; ``debug`` enlarges the trigger rectangle to 50x50 px,
while ``nohardware`` otherwise retains production display settings.  Never use
preview or no-hardware output as MEG data.

Windows Psychtoolbox dependencies
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Before a Psychtoolbox-backed preset initializes ``Screen`` or PsychHID, the
experiment calls ``PsychStartup`` explicitly.  This exposes the installed
64-bit MSVC GStreamer runtime and Psychtoolbox's bundled 64-bit
``libusb-1.0.dll`` to the current MATLAB process even when the user's global
MATLAB ``startup.m`` omitted the normal Psychtoolbox startup hook.  It does not
install missing dependencies: Windows still requires a complete 64-bit MSVC
GStreamer 1.22 or newer installation.  ``visual`` does not call
``PsychStartup`` or load any Psychtoolbox MEX file.

Before a production session:

#. Wake the PROPixx and confirm the production display is running at 120 Hz.
#. Run
   :github-file:`test_all_meg_channels_triggers.m <experiments/psychtoolbox/general/test_all_meg_channels_triggers.m>`
   and verify channels 224--228 at acquisition when the setup or wiring has
   changed.
#. Run ``main([], 'validate')`` after changing stimuli, the manifest, trigger
   mapping, or scheduler.
#. Start KIT acquisition before leaving the operator instruction page.
#. Confirm the participant is ready, then press SPACE on the stimulus computer.

In the interactive modes, SPACE is an **operator keyboard** action and ESC/Q
aborts while saving recoverable partial data; ``visual`` mode has no keyboard
handling and auto-starts.  Participant response boxes are never initialized or
polled because this is intentionally a passive task.

The console prints a progress line after each trial (``Trial 17/160 done, 143
left, about 4 min 46 s to go``). ESC/Q is acted on between trials. A stopped
run is saved as ``*_desc-abort_*`` (snapshot, beh TSV, events TSV/JSON) and,
because triggers were sent, also as the run's main ``meg/`` and ``beh/`` files; its
events JSON states ``RunStatus`` (``aborted``), ``PresentationsShown`` and
``EventRows``, and ``events.tsv`` has exactly one row per trigger actually sent
(run start plus every image shown, including one interrupted mid-fade, whose
duration is n/a), so onsets can be filled from the MEG recording and the shown
trials analysed.

Protocol decisions before collection
====================================

.. warning::

   **Protocol decisions remain open.**  Resolve stimulus
   provenance/licensing, Arabic proficiency criteria, the 500 px stimulus's
   measured physical size/visual angle, and planned contrasts before
   participant collection.

This implementation deliberately preserves the minimal SEEG task rather than
adding an attention check or fixation mark.  Consequently, it provides no
behavioral measure of attention and no fixation-quality measure.  The face and
house PNG files also contain circular alpha masks, but the original SEEG code
ignored their alpha channel.  The confirmed MEG protocol preserves that SEEG
behavior: alpha is discarded and the stored RGB image is presented as an
opaque square on the black background.

Document the stimuli's provenance, citation, and licence together with the
participant inclusion criteria for Arabic literacy/proficiency.  Predefine the
intended contrasts as well: the word/nonword images differ substantially from
the face/house images in low-level visual properties, so a broad language
versus object contrast is not automatically specific to language.

Saved data
==========

Output is a BIDS tree with the same layout as the other MEG experiments.
Production writes to ``data/``; the rehearsal, debug and visual presets write
to ``data_rehearsal/``, so test runs never mix with participant data.  Both
folders are Git-ignored.  For subject P01, session 01, run 1:

.. code-block:: text

   data/
     dataset_description.json, README
     stimuli/arabic/, faces/, houses/          (copied on the first run)
     sub-P01/ses-01/meg/sub-P01_ses-01_task-arabiclocalizer_run-01_events.tsv
     sub-P01/ses-01/meg/sub-P01_ses-01_task-arabiclocalizer_run-01_events.json
     sub-P01/ses-01/beh/sub-P01_ses-01_task-arabiclocalizer_run-01_beh.tsv
     sourcedata/sub-P01/ses-01/beh/<base>_desc-snapshot_beh.mat
     sourcedata/sub-P01/ses-01/beh/<base>_desc-matlabconsole_log.txt
     sourcedata/sub-P01/ses-01/beh/<base>_desc-{initialized,autosave,abort,crash}_*

An initialized checkpoint is written before the hardware run, while the main
``meg/`` and ``beh/`` files are written after the stimulus sequence and timing
checks complete (or when an abort or crash stops a run that already sent its
run-start trigger).

``visual`` writes the same diagnostic file set and console transcript, but its
saved ``display_info.backend`` is ``matlab_figure_preview``, every
``hardware_emitted`` value is false, and its timing-valid flag is false.  These
files help audit the local content check; they are not MEG acquisition data.

Each run writes:

- ``*_beh.mat``: complete snapshot containing configuration, participant/run
  metadata, manifest validation, trigger map, RNG states, display and hardware
  information, and the trial schedule;
- ``*_beh.tsv``: one row per planned presentation with identity, condition,
  trigger mapping, planned and actual VBL times, flip diagnostics, durations,
  timing checks, and run status.  In ``visual`` mode the figure-clock onsets
  and durations are diagnostic, while Psychtoolbox-specific VBL/flip fields
  remain unavailable;
- ``*_events.tsv``: a trigger-alignment staging table using BIDS/MNE-BIDS
  column names.  Its first columns are
  ``onset``, ``duration``, ``trial_type``, ``value``, and ``sample``.  It also
  retains ``channel``, ``stim_file``, ``stimulus_id``,
  ``presentation_index``, ``planned_duration``, and ``hardware_emitted``.
  ``value`` equals the KIT channel and supplies the integer MNE event ID.  The
  numeric ``channel`` is a lab-specific KIT field used by the trigger sanity
  checker.  ``onset`` and ``sample`` are written as ``n/a`` because only
  preprocessing can align the recorded trigger stream to the raw MEG
  acquisition.  The file is not validator-ready raw BIDS because BIDS requires
  numeric ``onset`` values.  MNE-BIDS drops rows with a missing onset, so it
  produces no usable annotations until preprocessing fills those onsets.
  Stimulus ``duration`` records the measured display interval, or ``n/a`` if
  an abort or crash interrupted the interval before it could be measured;
  run-start ``duration`` is zero.  The custom ``planned_duration`` retains the
  configured 1 s target, while detailed VBL timing remains in
  ``*_beh.tsv``;
- ``*_events.json``: the accompanying data dictionary describing every
  standard and experiment-specific event column.  Its top-level
  ``"TriggerMode": "single_channel"`` declaration is required by the lab's
  KIT trigger-count and event-computation pipelines; and
- ``*_desc-matlabconsole_log.txt``: a MATLAB console transcript for every accepted run attempt, starting before schedule
  generation.  The file is pre-created to prevent accidental appending, and a
  cleanup guard closes and flushes the diary on success, operator abort, or
  crash.  Configuration/manifest validation and the subject prompt occur
  before a run is accepted, so failures or cancellation during that preflight
  stage do not create a run log.

BIDS does not define a separate ``offset`` event column: offset is represented
by ``onset + duration``.  Likewise, the middle column of an MNE three-column
event array is the preceding trigger-channel value, not a BIDS TSV column.
The relevant BIDS/MNE-BIDS names are therefore ``onset``, ``duration``,
``trial_type``, ``value``, and ``sample``.  This repository's converter targets
BIDS 1.8.0; see the `BIDS 1.8 task-events specification
<https://bids-specification.readthedocs.io/en/v1.8.0/04-modality-specific-files/05-task-events.html>`_
and `MNE-BIDS event-file behavior
<https://mne.tools/mne-bids/stable/generated/mne_bids.events_file_to_annotation_kwargs.html>`_.

File names already carry the BIDS ``sub``/``ses``/``task``/``run`` entities,
and a run number is never reused, so one attempt cannot overwrite another.
Preprocessing must align triggers, fill numeric acquisition-relative
``onset`` (and ``sample`` for explicit sample alignment), and copy the
``meg/`` events TSV and JSON next to the converted KIT recording with the
same entities.  The ``stim_file`` values resolve from the dataset-level
``stimuli/`` folder, which the run copies from the experiment folder.  The lab's scoped event resolver accepts both standard
``.tsv`` and legacy ``.csv`` tables.

The script writes ``*_desc-initialized_*`` before presentation.
Psychtoolbox-backed runs update a separate autosave every ten trials and at the
pass boundary; the short ``visual`` preview writes initialized and final files
without intermediate autosaves.  An operator abort writes
``*_desc-abort_*`` files; another error writes ``*_desc-crash_*`` files with
the full MATLAB error report.  In partial ``beh.tsv`` files, use ``presented``
and ``status`` to distinguish completed rows from the remainder of the planned
schedule.

Code access
===========

- :github-file:`Experiment directory <experiments/psychtoolbox/arabic_localizer/>`
- :github-file:`Main experiment <experiments/psychtoolbox/arabic_localizer/main.m>`
- :github-file:`Configuration <experiments/psychtoolbox/arabic_localizer/arabic_localizer_config.m>`
- :github-file:`Constrained scheduler <experiments/psychtoolbox/arabic_localizer/build_arabic_localizer_schedule.m>`
- :github-file:`BIDS-named event staging exporter <experiments/psychtoolbox/arabic_localizer/build_arabic_localizer_events.m>`
- :github-file:`Manifest validator <experiments/psychtoolbox/arabic_localizer/validate_arabic_localizer_manifest.m>`
- :github-file:`Headless self-test <experiments/psychtoolbox/arabic_localizer/self_test.m>`

Verification
============

The validator checks all 80 manifest rows, condition balance, word/nonword
subcells, unique identifiers and asset paths, file existence, 255x255 image
dimensions, and the white-on-black Arabic render.  This does not replace a
scanner-room dry run: verify the displayed size, all five trigger channels, and
the scheduled one-refresh pulse widths on the real MEG hardware before the
first participant.
