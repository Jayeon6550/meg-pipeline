.. _project-epilepsy:

================
Epilepsy project
================

.. contents::
   :local:
   :depth: 2

Overview
========

MEG protocol for participants with epilepsy on the KIT system. One session
records four short task runs that map motor, auditory, high-level visual and
early visual responses, followed by a 60 min sleep recording.

All four tasks are existing lab experiments; this page gives the order, the
settings to use for this project and the session checklist. Details of each
task (stimuli, triggers, saved files) are on its experiment page.

.. list-table:: Session protocol
   :header-rows: 1
   :widths: 6 22 32 20 20

   * - #
     - Block
     - Experiment page
     - Default length
     - Recording
   * - 1
     - Motor: cued left/right button presses
     - :doc:`Cued left/right button press </4-meg-experiments-gallery/experiments/psychtoolbox/button-press-lr>`
     - 4 min 42 s
     - Run 1, task ``buttonlr``
   * - 2
     - Auditory: two tones
     - :doc:`Auditory two tones </4-meg-experiments-gallery/experiments/psychtoolbox/auditory-two-tones>`
     - 2 min 50 s
     - Run 1, task ``twotones``
   * - 3
     - Visual categories: houses vs faces
     - :doc:`Houses vs faces localizer </4-meg-experiments-gallery/experiments/psychtoolbox/houses-vs-faces>`
     - 2 min 42 s
     - Run 1, task ``housesvsfaces``
   * - 4
     - Early visual: checkerboard pattern reversal
     - :doc:`Flipped squares </4-meg-experiments-gallery/experiments/psychtoolbox/flipped-squares>`
     - 2 min 07 s
     - Run 1, task ``flippedsquares``
   * - 5
     - Sleep
     - No stimulus (see `Sleep recording`_)
     - 60 min
     - Separate recording

The four task runs take about **12 min 20 s** of recording in total, plus the
pauses between runs (each run is started separately). With the 60 min sleep
recording, plan for well over 1 h 15 min in the shielded room, plus
participant preparation.

.. note::

   Record each block as its **own MEG file**. The tasks reuse the same KIT
   trigger channels (224-229) for different events, so a trigger value only
   has a meaning together with the ``events.tsv`` of that run.

Photosensitivity
================

Every visual stimulus in this protocol is used with its photosensitivity-safe
settings: constant mean luminance, low contrast, small central stimuli, gentle
fades and at most 2 luminance changes per second. Text screens fade in and
out, the screen fades to black before the window closes, and the Psychtoolbox
start-up screens are disabled.

.. important::

   - In **Flipped squares**, keep **"Participant has (or may have)
     photosensitive epilepsy"** ticked (the default). The checkerboard is
     then a small central square (10 deg, about 5 % of the screen).
     **Never tick "Full-screen checkerboard" in this project.**
   - Keep the default contrast and rates in every task; the launchers refuse
     values outside their safety limits.
   - Set the stimulus PC desktop background on the projector screen to
     **black**, so opening or closing an experiment window is never a bright
     step.
   - Obtain the responsible clinician's approval of the stimuli (use each
     launcher's *Preview* button) before the first participant, and keep a
     clinician or trained staff member available during the session.
   - ESC or Q stops any task immediately; the stimulus is removed and the
     partial data are saved.

Before the session
==================

#. Follow the :doc:`operational protocol </2-meg-kit-system/5-operational-protocol>`
   and the :doc:`session checklist </2-meg-kit-system/5-operational-protocol-meg-session-checklist>`.
#. On the stimulus PC, pull the latest code and run the self-test of each task
   once (no Psychtoolbox or DataPixx needed):

   .. code-block:: matlab

      cd experiments/psychtoolbox/button_press_lr;    main('validate')
      cd ../auditory_two_tones;                       main('validate')
      cd ../houses_vs_faces;                          main('validate')
      cd ../flipped_squares;                          main('validate')

#. Check that KIT trigger channels **224 to 229** all respond, with
   :github-file:`test_all_meg_channels_triggers.m <experiments/psychtoolbox/general/test_all_meg_channels_triggers.m>`.
#. Confirm the PROPixx runs at **120 Hz** (production presets refuse any other
   refresh rate) and that the projector desktop background is black.
#. Check that both RESPONSEPixx button boxes respond (left box = left hand,
   right box = right hand).
#. Set the sound level: in the two-tones launcher, use *Play test tones* with
   the participant in position and confirm the level is comfortable. Keep the
   Windows volume fixed for the whole session.
#. Do a short *Debug* run of any task that changed since the last session.

Running the session
===================

Start each task from its folder with ``main``. In every launcher:

- enter the same **Subject** and **Session** labels for all four tasks; the
  **Run** number is filled in automatically (run 1 for a new session);
- keep the **Production** preset;
- check the run length shown in the *Planned run* box, then press the Start
  button and confirm that the KIT recording is running;
- press **SPACE** to start once the participant is ready and fixating.

1. Motor: button presses
^^^^^^^^^^^^^^^^^^^^^^^^

:doc:`Cued left/right button press </4-meg-experiments-gallery/experiments/psychtoolbox/button-press-lr>`
(``experiments/psychtoolbox/button_press_lr``).

- A small arrow at fixation shows which hand to press with: **left box = left
  hand, right box = right hand** (any button on the box).
- Defaults: 80 cues (40 per hand), cue 0.5 s, response window 1.5 s, one cue
  every 3-4 s: **4 min 42 s**.
- Instruct the participant to keep both hands resting on the boxes, look at
  the centre and press quickly with the indicated hand.

2. Auditory: two tones
^^^^^^^^^^^^^^^^^^^^^^

:doc:`Auditory two tones </4-meg-experiments-gallery/experiments/psychtoolbox/auditory-two-tones>`
(``experiments/psychtoolbox/auditory_two_tones``).

- Passive listening to two short tones (500 Hz and 1000 Hz, 0.1 s, one every
  1.2-1.6 s) while the screen stays static.
- Defaults: 120 tones (60 of each): **2 min 50 s**.
- Instruct the participant to keep the eyes on the fixation point and simply
  listen; no response.

3. Visual categories: houses vs faces
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

:doc:`Houses vs faces localizer </4-meg-experiments-gallery/experiments/psychtoolbox/houses-vs-faces>`
(``experiments/psychtoolbox/houses_vs_faces``).

- Passive viewing of 20 faces and 20 houses, each shown for 1 s (with a
  0.25 s fade in and out), then 1 s of black with a fixation cross.
- Defaults: 2 passes, 80 images (40 faces, 40 houses): **2 min 42 s**.
- Instruct the participant to look at the centre of the screen; no response.

4. Early visual: checkerboard
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

:doc:`Flipped squares </4-meg-experiments-gallery/experiments/psychtoolbox/flipped-squares>`
(``experiments/psychtoolbox/flipped_squares``).

- In the **Participant** box, leave the epilepsy box **ticked** and the
  full-screen box unticked (see `Photosensitivity`_).
- After 2 s of grey, a small low-contrast checkerboard fades in over 1 s,
  reverses polarity twice per second, then fades out.
- Defaults: 240 reversals: **2 min 07 s**.
- Instruct the participant to keep the eyes on the red dot; no response.

Sleep recording
===============

Block 5: a 60 min recording without stimulation, started after the four
task runs.

#. Close all experiment windows; leave the projector screen black (or turn
   the projector off) so no light reaches the participant.
#. Dim the lights in the shielded room and make the participant comfortable
   for sleep. Tell them that they may fall asleep and that no task follows.
#. Start a **new KIT recording** and note the start time on the session
   sheet.
#. Monitor the participant on the camera and intercom throughout.
#. After 60 min, note the end time and stop the recording.

No triggers are sent during this block, so record the start and end times and
any events (movement, waking, talking, staff entering) on the session sheet
with clock times.

Data
====

Each task writes BIDS files on the stimulus PC, below its own folder
(``data/`` for production runs). For subject P01, session 01:

.. code-block:: text

   experiments/psychtoolbox/<task folder>/data/
     sub-P01/ses-01/meg/sub-P01_ses-01_task-<task>_run-01_events.tsv/.json
     sub-P01/ses-01/beh/sub-P01_ses-01_task-<task>_run-01_beh.tsv
     sourcedata/sub-P01/ses-01/beh/...   (snapshot, console log)

with ``<task>`` = ``buttonlr``, ``twotones``, ``housesvsfaces`` or
``flippedsquares``. The KIT recordings come from the acquisition PC.

- Use the same ``sub``, ``ses``, ``task`` and ``run`` labels for the converted
  KIT recording of each block, and copy each ``events.tsv``/``.json`` next to
  it in the BIDS ``meg/`` folder.
- The stimulus PC leaves ``onset`` and ``sample`` empty: fill them from the
  recorded triggers as described on each experiment page.
- Name the sleep recording ``task-sleep`` in the BIDS dataset.
- Store the data following the lab's
  :doc:`data storage conventions </5-meg-data-gallery/2-datastorage>`.

Per-session record
==================

Record on the session sheet:

- subject and session labels, date, staff present;
- clinician approval reference and who was on call;
- for each block: KIT file name, start and end clock times, run number,
  anything unusual (ESC pressed, participant moved, sound level changed);
- sound level setting used for the two-tones block;
- for the sleep block: start/end times and observed events.

.. warning::

   Still to complete for this project: principal investigator, ethics
   approval number, inclusion/exclusion criteria, the clinical contact and
   the procedure if a seizure occurs during the session.
