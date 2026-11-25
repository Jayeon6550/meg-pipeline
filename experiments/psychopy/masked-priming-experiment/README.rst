Masked Priming English (PsychoPy, KIT MEG)
==========================================

Masked priming lexical decision task for the KIT MEG system, written as a
plain PsychoPy script (no Builder). Two projects share the code and differ
only by their entry in ``mp_config.PROJECTS``: stimulus lists, prime duration,
keyboard keys and default break schedule. A project is referred to by its
short name (``spp``, ``plp``) everywhere: ``--project``, the lists folder, the
list files and the output folder. Documentation page:
``masked-priming-english.rst`` in this folder (published in the
experiments gallery of the docs).

.. list-table::
   :header-rows: 1
   :widths: 22 39 39

   * -
     - Prime Lexicality Project (``plp``)
     - Stem Priming Project (``spp``)
   * - Led by
     - Crystal Jemy
     - Roberto Petrosino
   * - Lists
     - every ``projects/plp/plp_list*.csv``
     - every ``projects/spp/spp_list*.csv``
   * - Trials per list
     - 80
     - 512
   * - Conditions
     - identity, decomposition_w, decomposition_pw, control
     - identity, transparent, opaque, orthographic, ortho_syll, ortho_nsyll,
       semantic, ww_fillers, nw_fillers; primetype related / unrelated
   * - Practice
     - ``plp_practice.csv`` (12 trials)
     - ``spp_practice.csv`` (10 trials)
   * - Prime duration
     - 50 ms (6 frames at 120 Hz)
     - 33.3 ms (4 frames at 120 Hz)
   * - Breaks (default)
     - every 20 trials
     - every 20 trials
   * - Keyboard keys
     - J = word, F = non-word
     - J = word, F = non-word

The practice files are placeholders derived from the 2025 practice lists
(keys converted to the current J/F scheme); replace them with the real ones
when available. The 2025 lists (``LIST01a..04e``, ``winter-priming_*``) are
kept in ``legacy/lists-2025/`` and are not used.

Trial timeline
--------------

::

   ITI blank 0.9-1.5 s | ##### 500 ms  | prime | TARGET until response, max 2.5 s | ...
                                        ^ pulse 224                ^ pulse 225
                                                                              ^ pulse 226 on the first flip after the press

Durations are rounded to whole frames of the refresh rate measured at
start-up (the PROPixx runs at 120 Hz; a full-screen run warns when it measures
something else). Every frame count actually used is printed and saved in the
``beh.json`` / snapshot files. The target stays on screen until the response
or 2.5 s; a trial without response is logged with ``response = n/a``.

Mask, prime and target are drawn in Courier New (``DISPLAY['stim_font']``), a
monospaced font, so every letter is as wide as one character of the mask.
The mask is ten hashes (``DISPLAY['mask_text']``); another mask can be typed
for a run in the launcher (Advanced settings) or given with ``--mask``. The
text is yellow on a black background (``DISPLAY['text_color']``,
``DISPLAY['background']``), chosen for the dark MSR.
Do not set the font to ``Courier``: on Windows that name is an old bitmap font
that PsychoPy cannot draw, and the words then come out in Arial shapes with
overlapping letters and cut-off tails.

Trigger protocol
----------------

Three single-line pulses per trial, as agreed on the docs page (26 October
2026 version): the condition of a trial is **not** coded in the pulses, it is
merged offline from ``beh.tsv`` / ``events.tsv`` by trial index. One line per
event is the ``single_channel`` trigger mode of the lab's KIT general
pipeline, and every ``events.json`` says so (see `After each acquisition`_).
Pulses are one frame long, sent through the DataPixx digital output (``DPxSetDoutValue``
registered with ``win.callOnFlip``, so the register changes right after the
vertical blank). Pixel mode is available too (``TRIGGER_METHOD = 'pixel'`` in
``mp_config.py``). Practice trials send no pulses. Lines are set in
``mp_config.EVENT_LINES``:

========== ===== ========== ==============================================
Event      Line  MNE        When
========== ===== ========== ==============================================
prime      224   MISC 001   first frame of the prime
target     225   MISC 002   first frame of the TARGET
response   226   MISC 003   first flip after a word / non-word button press
========== ===== ========== ==============================================

Two pulses are never on adjacent frames; a response pulse that would collide
with another pulse is moved to the next free frame and the delay is logged
(``delay_frames`` in ``events.tsv``; 0 for prime and target onsets).

The photodiode patch (``DISPLAY['photodiode_patch']``, top-right corner,
100 px, the same square as the MSWM study) follows the triggers exactly: it is white on the frames a pulse is high
(one frame at the prime onset, one at the target onset, one with the response
pulse) and black on every other frame. A photodiode on it gives the time each
of those frames really appeared on the projector, to compare with the pulse
on the same frame. Practice trials send no pulses and have no flash. With the
triggers switched off the patch still flashes on the frames the pulses would
have been on, so the visuals can be checked on any computer.

Responses
---------

ResponsePixx, right box: **RED = word, YELLOW = non-word**
(``mp_config.BUTTONS``). Buttons are read from the DataPixx digital inputs
(lab mapping: DIN bits 0-4 right box red, yellow, green, blue, white; bits
5-9 left box), polled every 0.5 ms between flips; only presses that start
after the target onset count and a button already held at target onset is
ignored. Reaction times are relative to the target onset flip. "Press any
button" screens accept any button of either box; screens for the
experimenter wait for SPACE on the stimulus-PC keyboard. ESC stops the run
at any time and saves what was recorded.

Eye tracking
------------

With the eye tracker option on (it is on by default) the EyeLink records the
run. The code is ``mp_eyetracker.py``, built from the lab's tested starter
script (``experiments/psychopy/eyetracker_demo_scripts/meg_stimulus_computer_tested``)
with the same settings, in ``mp_config.EYETRACKER``: Host PC ``100.1.1.1``,
right eye only, 9-point calibration over the central 50% of the screen,
saccade thresholds 35 deg/s and 9500 deg/s^2.

What happens during a run:

1. Before anything is written or shown the script connects to the Host PC and
   opens the data file there. If the Host PC does not answer, a dialog offers
   to try again, to run without the eye tracker, or to stop.
2. After the hold screen a screen announces the set-up. SPACE opens the
   EyeLink set-up on the participant display. Keys on the stimulus-PC
   keyboard: ENTER shows / hides the camera image, C calibrates, V validates,
   O (or ESC) leaves the set-up when the calibration is good. This list of
   keys stays on screen until ENTER shows the camera image.
3. The tracker records every stretch of trials (the practice, and the main
   trials between two breaks). It is stopped while a waiting screen is shown.
4. On the instructions, "press any button" and break screens the experimenter
   can press **C** to open the set-up again and recalibrate. The screen comes
   back afterwards.
5. When the task is over, and also after ESC or an error, the recording is
   closed, copied from the Host PC and checked. The console says where it is.

ESC inside the set-up screen only leaves the set-up. For 2 s after it closes
ESC is ignored, so that one ESC too many does not stop the experiment.

If the tracker stops recording during the task the console warns, one new
start is tried, and the experiment goes on. The ``eye_recording`` column of
``beh.tsv`` says for each trial whether the tracker was recording when the
trial started.

The EyeLink set-up and calibration use the background of the task (black),
so the eye is calibrated at the light level of the trials.

Messages in the EDF, time-stamped by the tracker. The onset messages are sent
on the flip, right after the MEG trigger of that flip:

- ``TRIALID <n>``: start of a trial (its blank interval); ``n`` counts the
  practice and the main trials
- ``MASK_ONSET``, ``PRIME_ONSET``, ``TARGET_ONSET``: first frame of each
- ``RESPONSE_WORD`` / ``RESPONSE_NONWORD``: when the press is read
- ``TARGET_OFFSET``: the target is removed
- ``!V TRIAL_VAR <name> <value>``: phase, trial_index, list, condition, prime,
  target, correct_response, response, correct, rt_ms
- ``TRIAL_RESULT 0``: end of the trial
- ``BLOCK_START <label>`` / ``BLOCK_END``: recording started / about to stop
- ``MASKED_PRIMING <run name>`` at the start of the file

Running
-------

From a Python environment that has PsychoPy, ``pypixxlib`` (see
``experiments/psychopy/general/install_pypixxlib.cmd``) and, for the eye
tracker, PsychoPy's EyeLink plugin (``pylink`` and
``EyeLinkCoreGraphicsPsychoPy``). ``python main.py --validate`` prints which
of them it finds::

   cd experiments/psychopy/masked-priming-experiment
   python main.py                 # launcher
   python main.py --validate      # check the configuration and every list (no window)
   python validate_lists.py       # check one list, look at its summary and approve it

The launcher:

- **Step 1**: the project and one checkbox per option. The boxes open as for
  the official run with a participant (``mp_config.RUN_OPTIONS``):

  ======================== ======= ====================================
  Checkbox                 Opens   Changing it
  ======================== ======= ====================================
  Eye tracker (EyeLink)    ticked  unticked = no eye tracking
  ResponsePixx button box  ticked  unticked = keyboard (J word, F non-word)
  MEG triggers (DataPixx)  ticked  unticked = no pulses
  Debug mode               empty   ticked = a window, not full screen
  ======================== ======= ====================================

  The "Action" menu at the bottom also gives the trigger test (see
  `Trigger test`_) and the hardware checks (buttons, triggers, screens).
- **Step 2**: participant, session and list (the list files found in that
  project's folder; the entry says when a list is not validated). The first
  line says whether this is an official or a test run and where it is saved.
- **Advanced settings**: folded away at the bottom of step 2. Click the line
  to show them in the same window: run number, prime duration, mask, break
  schedule, number of trials and of practice trials, screen index, seed.
  Left alone, they keep their defaults.

A run is **official** with the ResponsePixx, the MEG triggers and full
screen: it is saved under ``data/``. Any other combination is a **test** and
is saved under ``data_test/``. Both folders are git-ignored. The eye tracker
does not change that.

The eye tracker and the DataPixx are reached before anything is written or
shown. If one of them does not answer, a dialog offers to try again, to run
without it, or to stop.

Without dialogs, each flag switches one option away from the official run::

   python main.py --no-gui --project plp --list 1 --participant 07
   python main.py --no-gui --project spp --list 2 --participant 03 --no-eyetracker
   python main.py --no-gui --project plp --list 1 --participant test --keyboard --no-triggers --no-eyetracker --debug

====================== ====================================================
Flag                   Effect
====================== ====================================================
``--no-eyetracker``    no eye tracking
``--keyboard``         keyboard responses instead of the ResponsePixx
``--no-triggers``      no MEG triggers
``--debug``            a window instead of full screen
``--auto-respond``     the script answers for the participant
``--trigger-test``     the trigger test: see `Trigger test`_
``--eyetracker-dummy`` pylink's dummy tracker: rehearse without an EyeLink
====================== ====================================================

With the launcher the same flags preset the checkboxes (``python main.py
--debug``). The run presets of version 1.1 (``--mode``) are gone: ``keyboard``
is now ``--keyboard --no-triggers``, ``visual_debug`` adds ``--debug``,
``trigger_test`` is ``--trigger-test`` and ``responsepixx_test`` is
``--no-triggers --n-trials 20``.

Trigger test
------------

The whole run by itself, with nobody in the MSR: the same screens, the
practice, every trial of the list, the breaks and the same pulses as an
official run (224 prime, 225 target, 226 response). The script answers for
the participant and passes the waiting screens, so nothing has to be pressed.
A recording of it can go through the trigger count of the KIT general
pipeline.

1. Start the MEG recording.
2. ``python main.py``, Action **Trigger test with the MEG recording**, OK. Step
   2 opens filled in (participant ``trigplp`` / ``trigspp``, first list, whole
   list, the project's breaks): OK again. A countdown of 10 s takes the place
   of the hold screen, then the run goes through by itself, the screen says
   the test is finished and the window closes. About 5 minutes for a ``plp``
   list (80 trials), about 25 minutes for an ``spp`` list (512 trials).
3. Stop the MEG recording.
4. The console prints the folder of the run and the name to give the
   recording, next to the events files of the run::

      data_test/<project>/sub-trig<project>/ses-01/meg/sub-trig<project>_ses-01_task-maskedpriming_run-<RR>_meg.con

5. On the analysis computer, copy ``data_test/<project>/sub-trig<project>/``
   (with the recording in it) to ``<MEG_DATA>/maskedpriming_triggertest/`` and
   run, from the pipeline folder::

      python 1-kit_count_sanity_check_single_channel.py -c pipeline_config_files/maskedpriming_triggertest_config.yml

   ``pass`` in ``derivatives/1-kit_count_sanity_check_single_channel/sanity_check_overview.csv``
   means the recording has the pulses of ``events.tsv``, line by line and in
   the same order.

What differs from an official run:

- The answers are simulated: 0.4 to 0.9 s after the target, and about one
  trial in seven is left unanswered, as happens with a participant (line 226
  then has fewer pulses than lines 224 and 225). The ResponsePixx is still
  read as usual, so a real press would count too.
- Every waiting screen (instructions, "press any button", breaks) passes by
  itself after 3 s, and a 10 s countdown replaces the hold screen. SPACE ends
  the countdown at once, ESC stops the test.
- No eye tracker: a calibration needs an eye. The checkboxes of step 1 do not
  apply; only *Debug mode* is kept (a window instead of full screen).
- The run is saved under ``data_test/``.

These settings are in ``mp_config.TRIGGER_TEST``. For a shorter test, type a
number of trials in step 2 (Advanced settings) or use ``--n-trials``.

Without dialogs::

   python main.py --no-gui --trigger-test --project plp                 # first list, whole run
   python main.py --no-gui --trigger-test --project spp --list 2
   python main.py --no-gui --trigger-test --project spp --n-trials 60   # a shorter test
   python main.py --trigger-test          # launcher with the trigger test preselected

This is not ``--test-triggers`` (Action "Check the triggers on all KIT
lines"), which pulses the eight lines in turn to look at them in MEG160 and
writes no events file.

Adding or removing a list
-------------------------

Lists are not registered anywhere: the launcher offers every file of the
project's folder that fits the project's ``list_file`` pattern
(``projects/plp/plp_list5.csv`` is list ``5`` of ``plp``). The part
of the name that replaces ``{list}`` may contain letters, digits, ``_`` and
``-``; other files (``..._list1 - Copy.csv``) are ignored.

1. Copy the CSV into ``projects/<project>/`` with the right name and the same
   column headers as the other lists of that project (to remove a list, remove
   the file).
2. Run ``python validate_lists.py``, pick the project and the list, read the
   summary (number of trials, word / non-word split, trials per condition) and
   approve it. The approval is written to ``projects/<project>/validation.json``
   with a fingerprint of the list; commit that file together with the list.
   ``python validate_lists.py --status`` prints every list and its status.

What ``main.py`` does with this before a run:

- A problem that would break the run stops it, in every mode: column missing,
  correct answer not understood or empty, empty prime or target, no trial (in
  the chosen list or in the practice file). Lists that are not being run are
  not looked at, so an unfinished CSV in the folder does not block anything.
- A list that was never approved, or that was edited after its approval,
  gives a warning: a dialog to confirm for an official run, a console line
  for a test run and with ``--no-gui``. Editing a list (or changing the
  ``columns`` / ``keys`` of the project) always means validating it again; line
  endings and the order of the columns do not count as a change.

The snapshot of every run stores the fingerprint and the validation status of
the list that was shown (``list_info``).

Before a real session
---------------------

- ``python main.py --validate`` passes and finds the libraries (``pypixxlib``,
  ``pylink``, ``EyeLinkCoreGraphicsPsychoPy``).
- The list to run is validated (``python validate_lists.py --status``).
- The EyeLink Host PC is on and showing the EyeLink software.
- The Vpixx boxes are on; ``python main.py --test-buttons`` shows RED and
  YELLOW of the right box as ``word`` / ``nonword``.
- MEG160 open: ``python main.py --test-triggers`` pulses 224..231 in turn.
  Do this before the recording of the run starts, not during it.
- After a change of the set-up (cables, DataPixx, KIT trigger lines, a new
  version of this code): a `Trigger test`_, recorded and counted.
- ``python main.py --screen-info`` reports the projector screen at 120 Hz;
  set ``DISPLAY['screen']`` accordingly.
- The participant is told RED = word, YELLOW = non-word (the screens say so).
- The MSR lights are off for the whole task, including the eye tracker
  calibration.

Output
------

BIDS-like layout under ``data/<project>/`` (mirrors the lab's Psychtoolbox tasks)::

   sub-<ID>/ses-<SS>/beh/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_beh.tsv (+ .json)
   sub-<ID>/ses-<SS>/meg/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_events.tsv (+ .json)
   sourcedata/sub-<ID>/ses-<SS>/beh/<base>_desc-snapshot_beh.json   configuration + summary
                                     <base>_desc-console_log.txt      everything printed
                                     <base>_desc-psychopy_log.txt     PsychoPy log
                                     <base>_desc-code_beh.zip         the code (.py) and the two lists of the run
   sourcedata/sub-<ID>/ses-<SS>/eyetrack/<base>_eyetrack.edf        EyeLink recording (eye tracker on)

``beh.tsv`` has one row per trial (prime, target, condition and the other
list columns, correct answer, response, RT, onset times of mask/prime/target,
frames used, dropped frames). The run number increments automatically for the
same participant and session.

``events.tsv`` has one row per trigger pulse, in the order the pulses were
sent, in the form the KIT general pipeline reads:

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - Column
     - Content
   * - ``onset``
     - ``n/a``: filled from the trigger channels of the recording during
       preprocessing (lab convention)
   * - ``duration``
     - how long the event lasted, in seconds (BIDS): the prime until the frame
       that replaced it, the target until the frame that removed it (the
       response, or the time-out), from the flip times of the trial; ``0`` for
       a button press; ``n/a`` for a trial that was not finished
   * - ``trigger_duration``
     - how long the trigger pulse was held, in seconds (one frame); the same
       value is declared as ``TriggerDuration`` in ``events.json``, and the
       pipeline compares both with the pulses of the recording
   * - ``trial_type``
     - ``prime``, ``target``, ``response_word`` or ``response_nonword``
   * - ``channel``
     - KIT line of the pulse (224, 225, 226). ``n/a`` when no pulse went out
       (triggers off): the pipeline does not count such rows
   * - ``value``
     - the code the pipeline gives the event: the KIT line
   * - ``trigger_delay``
     - seconds from the event to its pulse. 0 for prime and target; for a
       response, from the button press to the flip that carries the pulse
       (0 to about 11 ms). The pipeline subtracts it, so its response events
       are the presses
   * - ``trial_index``, ``condition``, ``prime``, ``target``
     - the trial of the pulse, as in ``beh.tsv``
   * - ``stim_time``
     - PsychoPy clock time of the flip that carried the pulse
   * - ``delay_frames``
     - frames a pulse had to wait for a free frame (normally 0)
   * - ``response``, ``response_time``
     - the answer and its reaction time (response rows)
   * - ``sent``
     - 1 = the pulse was written to the DataPixx
   * - ``dout``
     - DataPixx value of the pulse
   * - other list columns
     - the remaining columns of the stimulus list, after the fixed ones
       (``primetype`` for ``spp``, ``LEXICALITY`` for ``plp``)

``events.json`` describes the columns and carries what the pipeline needs to
accept the table: ``"TriggerMode": "single_channel"`` and ``TriggerChannels``
(``KIT224`` = prime, ``KIT225`` = target, ``KIT226`` = response, taken from
``mp_config.EVENT_LINES``). Practice trials send no pulses and have no rows.

The EDF is copied from the Host PC when the run ends: first under a temporary
name, then, once the copy is there and not empty, under its final name. An
existing file is never overwritten. On the Host PC the recording keeps the
name it was made under: the first letter of the project, the participant, the
session and the run (``P0010101.EDF`` for plp, sub-001, ses-01, run-01, as the
lab's Psychtoolbox experiments name theirs), or the start time of the run
(``MMDDHHMM.EDF``) when those labels do not fit in 8 characters. The name is
written in the console log and in the snapshot, so a recording whose copy failed can
be fetched from there. The snapshot (``eyetracker``) says whether the copy
succeeded, its size, the tracker, the eye, and every visit of the set-up
screen with the calibration message of the tracker. When the task is complete
the trial data and the EDF are saved before the end screen waits for the
experimenter.

After each acquisition
----------------------

The recording is checked and processed with the lab's KIT general pipeline
(``pipeline/mne_pipelines/kit_general_pipelines``); this folder has no check
of its own.

1. Record one ``.con`` per run of the experiment: start the MEG recording
   before *Run the experiment* and stop it after the end screen. Pulses that
   are in the recording but not in ``events.tsv`` (a ``--test-triggers`` during
   the recording, two runs in one recording) make the check fail.
2. Build the dataset: copy ``data/<project>/`` as it is to the analysis
   storage (``<MEG_DATA>/<project>/``) and save each recording next to the
   events files of its run, under the same name::

      sub-<ID>/ses-<SS>/meg/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_meg.con
      sub-<ID>/ses-<SS>/meg/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_events.tsv
      sub-<ID>/ses-<SS>/meg/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_events.json

3. Run the sanity check, from the pipeline folder, with the config of the
   project (``maskedpriming_plp_config.yml`` or ``maskedpriming_spp_config.yml``)::

      python 1-kit_count_sanity_check_single_channel.py -c pipeline_config_files/maskedpriming_plp_config.yml

   It compares, per trigger line, the number of pulses in the recording with
   the rows of ``events.tsv``, and the order of the pulses with the order of
   the rows. The result is in
   ``<MEG_DATA>/<project>/derivatives/1-kit_count_sanity_check_single_channel/``
   (``sanity_check_overview.csv`` and one log per recording) and in the
   pipeline report.
4. The same config is the starting point for the other stages: conversion,
   bad channels, ICA, 1 to 40 Hz filter, events (stage 8, which moves each
   response event back to the button press with ``trigger_delay``) and epochs
   around prime, target and response (stage 9).
5. The photodiode: after stage 8, ``23-kit_photodiode_timing.py`` (same
   config, block ``photodiode``) measures in every recording the delay between
   the trigger pulses and the light of the screen, from the photodiode channel
   (KIT 232, ``MISC 009``) and the patch that flashes with every pulse. It
   reports the mean delay and its spread for the dataset, and writes event
   files in which the prime and target events (the visual ones) are moved by
   the median delay of their recording (``correction: recording_median`` in
   the project configs: on the high-sensitivity output 232 the onset of a
   single flash is only known to a few ms); the response events are not moved. What it needs is
   in every ``events.json`` of the experiment: ``Photodiode`` (used or not,
   and the channel: ``mp_config.PHOTODIODE``) and, per trigger line,
   ``Modality`` (``mp_config.EVENT_MODALITY``) and ``PhotodiodePatch``. A
   recording without a photodiode signal is reported as
   ``no_photodiode_signal`` and left uncorrected.

The pipeline names an event by its trigger line, so its averages are over all
trials of a line (every prime, every target, every response). The condition
of each pulse is in ``events.tsv``, row by row.

Files
-----

- ``main.py`` entry point, launcher (checkboxes), ``--validate`` self-test, hardware tests
- ``mp_config.py`` projects, event lines, run options, eye tracker settings, timing,
  display, buttons, screen texts
- ``mp_experiment.py`` the frame loop
- ``mp_eyetracker.py`` EyeLink: connection, set-up screen, recording, messages, EDF copy
- ``mp_hardware.py`` DataPixx triggers (digital out / pixel mode), ResponsePixx, keyboard, auto-responder
- ``mp_data.py`` list detection, checks and loading, approval records, output writers
- ``validate_lists.py`` check a list, show its summary, store the approval
- ``projects/<project>/`` stimulus lists and ``validation.json`` (their approvals)

Reading the code: every file starts with a description and a list of what it
contains, in reading order. To follow a run, start at ``Experiment.run`` in
``mp_experiment.py`` (the run from top to bottom, one line per step), then
``run_trial`` (one trial, as six stretches of frames) and ``flip`` (what
happens on every frame). Settings are only in ``mp_config.py``.
- ``legacy/`` the 2025 Builder implementation, its sanity check and lists, and the 2017
  keyboard script (``winter-priming``); kept for reference, not used

Notes on the lists
------------------

- ``plp_list*.csv``: the 20 ``decomposition_pw`` trials have
  ``LEXICALITY = PW`` and ``COR_ANS = F`` although their targets are words
  (``pilly -> PILL``); the lists contain no other non-word targets. The
  experiment uses ``COR_ANS`` as given; check with the project lead before scoring.
- ``spp_list*.csv``: 512 trials, roughly 30 min with the
  default break every 20 trials (25 breaks).
