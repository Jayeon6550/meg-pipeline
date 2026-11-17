.. _design_experiment:

-----------------
Experiment design
-----------------

Purpose
-------

This section helps you turn the concept of your MEG experiment into runnable code.
Here, "experiment" means the stimulus presentation: usually visual and auditory stimuli, or other perception-type stimuli.
The experiment defines the timing of the stimuli, tracks the responses of the participants and controls the different settings related
to the content being presented to the participant.
This section also lists the requirements that must be met to run your experiment in the NYUAD MEG Lab.
Roughly speaking, the experiment should be designed such that:

- when the participant performs the experiment, the stimulus triggers a specific response in the brain
- you have good reason to believe that the MEG/EEG measurements will clearly *highlight* this response

The design of an experiment should therefore come after extensive research about the phenomenon you would like to characterize; those details are not covered on this page.


Three tools are primarily used for designing experiments in the NYUAD MEG Lab:

- Psychtoolbox: a MATLAB-based library (all NYUAD-affiliated students and employees have access to MATLAB)
- Presentation: a powerful license-based software (a license is available at the NYUAD MEG Lab)
- PsychoPy: an open-source Python library offering both GUI-based and code-based design


Defining the hardware needs for your experiment
------------------------------------------------

Depending on your study, you might need different hardware. The following use cases can be identified:

- Show visual stimuli to the participant for a certain amount of time
- Allow the participant to send their input via buttons
- Get eye-tracking information from the eye tracker
- Play audio to the participant
- Record the participant's voice

Hardware involved in experiment
-------------------------------

- Propixx
- Datapixx
- Eyetracker

The Datapixx can send triggers using `Pixel mode <https://docs.vpixx.com/vocal/sending-triggers-with-pixel-mode>`_.

The eye tracker sends three different signals to the MEG/EEG channels:

- The X-coordinate of the eye as a function of time
- The Y-coordinate of the eye as a function of time
- The area of the pupil as a function of time


Define your events and trigger protocol
---------------------------------------

The KIT system has 8 channels (channels 224 to 231 in KIT indexing) that can be used for coding trigger events.
Depending on the number of different event types that your experiment requires, you can use one of two trigger-coding modes:

- TriggerMode ``single_channel``: each event code is associated with a single channel. Whenever the event happens, a pulse is sent on that channel, typically lasting for a single frame (8.3 ms on a 120 Hz monitor).
- TriggerMode ``binary_coded``: each event code is interpreted as a byte over the 8 channels, which allows up to 255 event types to be represented (the zero code cannot be used to code an event).

The mode, and what each line or code means, is declared once when the experiment opens its run (see :ref:`saving_experiment_files`); it ends up in ``events.json``, where the pipeline reads it.



.. _saving_experiment_files:

Saving the files of your experiment
-----------------------------------

Every experiment run on the stimulus computer saves the same files, with the same names, in the same folders.
This is what lets the :doc:`KIT general pipeline <../6-meg-pipeline-gallery/1-meg-pipeline-overview>` check a recording against what the experiment says it sent
(trigger counts, trigger order, timing between triggers) without any experiment-specific code,
and it follows the lab's :ref:`BIDS naming convention <data_naming>`, so the output can be copied into the dataset as it is.

You do not write these files by hand. Two helpers write them, one per language, with the same result:

- Python and PsychoPy: :github-file:`experiments/psychopy/general/nw_save.py`
- MATLAB and Psychtoolbox: :github-file:`experiments/psychtoolbox/general/nw_save.m`

An experiment declares which devices it uses and logs what happens; the helper names the files, fills the fixed columns,
writes the descriptions, saves after every trial and checks the result when the run ends.
Only the files of the devices you declare are written.

``nw_save`` writes files and nothing else. It does not send triggers, set the Pixel Mode pixel, read the button boxes, record the eye tracker or the microphone:
your experiment does all of that, then tells ``nw_save`` what happened.

This section explains, in order: how to get ``nw_save`` into your experiment, what your code must do for it to work, what is written and where,
how to call it from Python and from MATLAB, and how to check the result.


Getting ``nw_save`` into your experiment
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Copy the helper into the folder of your experiment, next to your main script, and keep it there:

- PsychoPy: copy ``experiments/psychopy/general/nw_save.py`` and use ``import nw_save``
- Psychtoolbox: copy ``experiments/psychtoolbox/general/nw_save.m`` and call ``nw_save(...)``

Each experiment keeps its own copy, committed with its code. The copies in the ``general`` folders are the current version of the lab and may change;
an experiment that already runs keeps the copy it was written and tested with, so an update of the standard never changes what a running study saves.

- Do not edit your copy. If something is missing, ask for it to be added to the lab version.
- To move an experiment to a newer version, replace its copy, do a test run and check the output (see `Checking the output`_) before the next participant.
- Every run records which copy wrote it: the snapshot holds ``NWSaveVersion`` and ``NWSaveFile``, and the first lines of the console log show them.
  If the copy that runs is not in the experiment folder, the run starts with a note saying so.
- The demo next to each helper (``nw_save_demo.py``, ``nw_save_demo.m``) is a complete script that runs without hardware; use it as a starting point.

The current version of the standard is 1.0.


What your experiment code must do
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``nw_save`` can only save correctly what it is told correctly. These are the requirements on your code.

Software

- Python: no package besides the standard library. Tested with Python 3.10 and 3.13.
- MATLAB: R2016b or later (``jsonencode``). Tested with R2025b.
- ``nw_save`` is in the folder of the experiment, and that folder comes first: run the main script from its own folder.
  In MATLAB, if ``experiments/psychtoolbox/general`` is also on the path for other functions, the copy in the current folder is the one that runs.

One run

- Open the run once per launch of the experiment, after the launcher has collected the participant, session and options, and before the window and the hardware are opened.
  Everything that can be wrong with the names stops the script at that point.
- One run is one launch of the experiment and one ``.con`` recording. Start a new run (launch again) for every new recording.
- Close the run on every way out of the script: normal end (``completed``), ESC or quit key (``aborted``) and error (``crashed``).
  In Python the ``with`` block does it; in MATLAB put the experiment in ``try ... catch`` as in the example below.
  A run that is not closed keeps its tables up to the last trial, but its status stays ``running`` and no self-check is printed.

Names

- Participant, session and task labels contain letters and digits only. The task label is the one used for the ``.con`` recording.
- The names of triggers and columns contain letters, digits and ``_`` and start with a letter (``cue_side``). In MATLAB they must be valid field names.
- Use ``data/`` (official) for participants and ``data_test/`` for everything else, and do not write files of your own into these folders.

Triggers

- Declare every trigger when the run is opened: its name, its KIT line (``single_channel``) or its code (``binary_coded``), and its modality when a photodiode is used.
  One line or one code per name; a pulse with an undeclared name is an error.
- Call ``trigger`` once for every pulse your code puts on the trigger lines, in the order they are sent, and for nothing else.
  Stage 1 of the pipeline counts the rows against the pulses of the recording; one forgotten call or one extra call makes the check fail.
- Call it also when the triggers are switched off (a test without the DataPixx), with ``sent`` false, so that a test run produces the same table.
- Give the time of the flip that carries the pulse (``stim_time``), not the time at which the drawing was prepared.
  For a pulse that follows an event (a button press), give the time of the pulse and put the delay since the event in ``trigger_delay``.
- Call it after the flip, never between the drawing and the flip.

Times

- All the times you give (pulses, presses, dial readings, recordings) are in seconds and come from one clock: the one that returns the flip times
  (``Screen('Flip')`` and ``GetSecs`` in Psychtoolbox, ``win.flip()`` in PsychoPy). Say which clock it is in ``clock`` when you open the run.
- A time read from another clock, such as a DataPixx time stamp of a button press, must be converted to that clock before it is given.

Trials and columns

- Call ``trial`` once per trial, in the inter-trial interval, with a ``trial_index`` that is unique in the run (1, 2, 3...). The same number goes on the pulses of that trial.
- Give the same columns on every call, from the first trial on, and use ``n/a``-able values (``None`` in Python, ``[]`` or ``NaN`` in MATLAB) for what does not apply.
- Describe every column of your own once (``describe``), so that its meaning is in the ``.json``.

Devices

- List in ``devices`` every device the experiment uses, and only those.
- EyeLink: open the EDF on the host PC under the name the helper gives, and receive it at the path the helper gives before the run is closed.
- Microphone: save each sound at the path the helper returns, before the run is closed.
- Photodiode: say where the patch is and on which frames it is white.

While the run is open

- Do not open the tables in Excel on the stimulus computer during a run.
- MATLAB: ``nw_save`` uses the ``diary`` for the console log; do not call ``diary`` yourself. A ``clear all`` during the run does not lose it (the function is locked in memory until the run is closed).
  After a run interrupted with Ctrl-C, call ``nw_save('Finish', 'aborted')`` in the Command Window.
- Python: what is printed goes to the console log; start PsychoPy's own log file with ``run.path("psychopy_log")`` if you want it too.

The rules of the :ref:`Pixel Mode <design_experiment>` section below (introduction page, Pixel Mode switched off before it) apply as before.


Where the files go
^^^^^^^^^^^^^^^^^^

The output is written inside the folder of the experiment, in ``data/`` for official runs and in ``data_test/`` for test runs.
Both folders are ignored by Git: participant data never enters the repository.

.. code-block:: text

   <experiment folder>/
       data/                      official runs
       data_test/                 test runs (same content)
           <dataset>/             name of the dataset folder of the project on NYU Box
               dataset_description.json
               README
               sub-<ID>/ses-<SS>/
                   meg/<base>_events.tsv                 one row per trigger pulse
                   meg/<base>_events.json                trigger mode, trigger lines, photodiode, column descriptions
                   beh/<base>_beh.tsv                    one row per trial
                   beh/<base>_beh.json
               sourcedata/sub-<ID>/ses-<SS>/
                   beh/<base>_desc-console_log.txt       everything printed during the run
                   beh/<base>_desc-snapshot_beh.json     settings, devices, versions, status of the run
                   beh/<base>_desc-presses_beh.tsv       + .json   (responsepixx, keyboard)
                   beh/<base>_desc-dial_beh.tsv          + .json   (dial)
                   beh/<base>_desc-voice_beh.tsv         + .json   (microphone)
                   eyetrack/<base>_eyetrack.edf          + .json   (eyelink)
                   audio/<base>_desc-voice<NNN>_audio.wav          (microphone)

   <base> = sub-<ID>_ses-<SS>_task-<task>_run-<RR>

After the session, copy the content of ``data/<dataset>/`` into the dataset folder of the project on NYU Box and put each KIT recording
next to its events files, with the same name: ``sub-<ID>/ses-<SS>/meg/<base>_meg.con``.
The pipeline pairs a recording with the ``events.tsv`` and ``events.json`` that have the same name.


File names
^^^^^^^^^^

.. list-table::
   :widths: 18 82
   :header-rows: 1

   * - Part
     - Rule
   * - ``sub-<ID>``
     - Participant ID of the study, the same as the one typed on the KIT acquisition computer. Letters and digits only.
   * - ``ses-<SS>``
     - Session. Always written, ``01`` for a study with a single session.
   * - ``task-<task>``
     - Task label of the experiment, letters and digits only (``attentionworden``, not ``attention-worden``). The KIT recording uses the same label.
   * - ``run-<RR>``
     - Two digits. One run is one launch of the experiment and one ``.con`` recording. The helper takes the next free number by itself, so a run that was stopped and started again never overwrites the first attempt.

A label that contains anything else (a space, ``-``, ``_``) stops the experiment at launch with a message, before the participant is in the MSR.


Which files, by device
^^^^^^^^^^^^^^^^^^^^^^

The display (PROPixx), the console log and the snapshot need no declaration.
Triggers are declared with the trigger mode; every other device is declared by name in ``devices``.

.. list-table::
   :widths: 20 16 34 30
   :header-rows: 1

   * - Device
     - Declared as
     - What is written
     - What your code logs
   * - DataPixx triggers (KIT 224 to 231)
     - trigger mode ``single_channel`` or ``binary_coded``
     - ``meg/<base>_events.tsv`` and ``.json``
     - one call per pulse, with the time of the flip that carries it
   * - No triggers (rest)
     - trigger mode ``none``
     - no events files; the pipeline then reports the recording as having no triggers to check
     - nothing
   * - ResponsePixx button boxes
     - ``responsepixx``
     - ``desc-presses_beh.tsv``: every press, including those that are not the response of a trial
     - one call per press
   * - Keyboard (tests outside the MSR)
     - ``keyboard``
     - same table, ``device`` column says ``keyboard``
     - one call per press
   * - Photodiode (KIT 232)
     - ``photodiode``
     - ``Photodiode`` block of ``events.json``; each trigger line gets ``Modality`` and ``PhotodiodePatch``
     - the modality of every trigger (required with this device) and a description of the patch
   * - EyeLink eye tracker
     - ``eyelink``
     - ``eyetrack/<base>_eyetrack.json`` (sampling rate, eye, calibration, KIT 233 to 239 mapping) and the place for ``<base>_eyetrack.edf``
     - the calibration result; your code receives the EDF from the host PC and saves it at the path the helper gives
   * - Sound played to the participant
     - ``audio``
     - ``Audio`` block of ``events.json``; ``stim_file`` column in ``events.tsv``
     - the sound file of each auditory pulse
   * - Microphone
     - ``microphone``
     - ``desc-voice_beh.tsv`` and one ``.wav`` per recording in ``audio/``
     - one call per recording; your code saves the sound at the path the helper returns
   * - Dial
     - ``dial``
     - ``desc-dial_beh.tsv``: the readings
     - one call per reading

A device that is not in the list above can still be saved the same way: declare a table of your own (``add_table`` in Python, ``'AddTable'`` in MATLAB)
and it is written as ``sourcedata/.../beh/<base>_desc-<name>_beh.tsv`` with its ``.json``.
To add a device to the standard itself, add one entry to ``DEVICES`` in ``nw_save.py`` and to ``localDevices`` in ``nw_save.m``.


The events table: ``events.tsv``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

One row per trigger pulse, in the order the pulses are sent. The table starts with these columns, in this order; the columns of your experiment follow.

.. list-table::
   :widths: 16 84
   :header-rows: 1

   * - Column
     - Content
   * - ``onset``
     - ``n/a``. The pipeline fills it from the trigger channels of the recording (stage 8). Do not fill it from the experiment.
   * - ``duration``
     - Duration of the event in seconds (time on screen, length of the sound); ``n/a`` when not measured.
   * - ``trial_type``
     - Name of the event (``cue``, ``target``, ``response``). Used to average the trials of the same type.
   * - ``value``
     - Event code. ``single_channel``: the KIT trigger line, 224 to 231. ``binary_coded``: the code on the eight lines, 1 to 255 (KIT 224 is bit 0; the code 0 cannot be used). ``n/a`` when no pulse was sent.
   * - ``channel``
     - KIT line that carried the pulse; in ``binary_coded`` mode the lines that were high, joined by ``+`` (``224+226``). ``n/a`` when no pulse was sent.
   * - ``trigger_delay``
     - Seconds from the event to its pulse. 0 when the pulse leaves on the frame that shows the event. For a button press, the time from the press to the pulse. The pipeline subtracts it: ``onset = time of the pulse - trigger_delay``.
   * - ``stim_time``
     - Time of the pulse on the clock of the stimulus computer, in seconds: the time returned by the flip that carries the pulse.
   * - ``trial_index``
     - Trial the pulse belongs to, the same number as in ``beh.tsv`` (1 is the first trial); ``n/a`` outside trials.
   * - ``sent``
     - 1 if the pulse was sent to the KIT system, 0 if not (a test run with the triggers off).

Three rules follow from how the pipeline reads the table:

- Log every pulse, and nothing that is not a pulse. Stage 1 compares the number of rows with the number of pulses in the recording, line by line.
- Keep the rows in the order the pulses were sent; ``stim_time`` never goes back.
- An event that sends no pulse (a practice trial, a fixation cross without trigger) belongs in ``beh.tsv``, not here.

The file is tab-separated (``.tsv``). The pipeline still reads the ``.csv`` tables of older experiments, but new experiments write ``.tsv``.
In ``binary_coded`` mode the code is in ``value``; earlier versions of this page called the column ``binary_code``, which the pipeline does not read.


The events sidecar: ``events.json``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The pipeline needs the table and its ``.json`` together. A recording whose ``events.json`` has no ``TriggerMode`` is skipped.

.. list-table::
   :widths: 24 76
   :header-rows: 1

   * - Field
     - Content
   * - ``TriggerMode``
     - ``single_channel`` or ``binary_coded``. Decides which sanity check and which event computation run on the recording.
   * - ``TriggerChannels``
     - ``single_channel`` mode. One entry per trigger line, ``KIT224`` to ``KIT231``: ``TrialType`` (the name of the event), ``MNEChannel``, ``Modality`` (``visual``, ``auditory``, ``response`` or ``other``), ``PhotodiodePatch``, ``Description``.
   * - ``TriggerCodes``
     - ``binary_coded`` mode. One entry per code: ``TrialType``, ``Modality``, ``Lines``, ``Description``.
   * - ``ExpectedTriggerCounts``
     - Number of pulses sent per line or per code in this run. Compare it with what you see in MEG160 after a test.
   * - ``Photodiode``
     - ``Used`` (true or false; always present), and when used ``Channel`` (``KIT232``), ``MNEChannel`` and ``Patch``. The photodiode stage of the pipeline (stage 23) runs when ``Used`` is true and moves the events whose ``Modality`` is ``visual`` to the photodiode onset.
   * - ``TimingConstraints``
     - Optional. The intervals between trigger events that stage 1 checks in the recording, for example "the target comes 500 ms after the cue".
   * - ``StimulusPresentation``, ``StimulusClock``, ``OnsetRule``
     - Software and version, which clock ``stim_time`` comes from, and how ``onset`` is obtained.
   * - one entry per column
     - ``Description``, and ``Units`` or ``Levels`` where they apply. The fixed columns are described by the helper; you describe your own columns.

.. code-block:: json

   {
     "TaskName": "mystudy",
     "RunStatus": "completed",
     "TriggerMode": "single_channel",
     "TriggerChannels": {
       "KIT224": {"TrialType": "cue", "MNEChannel": "MISC 001", "Modality": "visual", "PhotodiodePatch": true, "Description": "arrow cue on screen"},
       "KIT225": {"TrialType": "target", "MNEChannel": "MISC 002", "Modality": "visual", "PhotodiodePatch": true, "Description": "grating"},
       "KIT226": {"TrialType": "response", "MNEChannel": "MISC 003", "Modality": "response", "PhotodiodePatch": true, "Description": "button press"}
     },
     "ExpectedTriggerCounts": {"KIT224": 120, "KIT225": 120, "KIT226": 113},
     "Photodiode": {"Used": true, "Channel": "KIT232", "MNEChannel": "MISC 009", "Patch": "white square, top right corner, on the frames a trigger line is high"},
     "TimingConstraints": [
       {"Name": "cue to target", "From": "cue", "To": "target", "GroupBy": "trial_index", "ExpectedMs": 500.0, "ToleranceMs": 4.2},
       {"Name": "response window", "From": "target", "To": "response", "GroupBy": "trial_index", "MaxMs": 1500, "Required": false},
       {"Name": "recording against the stimulus log", "From": "*", "To": "*", "ExpectedFromColumn": "stim_time", "ColumnUnit": "s", "ToleranceMs": 4.2, "OnlyBelowMs": 10000}
     ]
   }

The last constraint is worth declaring in every experiment: it asks that every interval between two consecutive pulses in the recording
equals the interval the stimulus computer logged in ``stim_time``, which catches dropped frames and missing pulses anywhere in the run.
Both helpers build it for you (``stimulus_log_constraint`` in Python, ``'StimulusLogConstraint'`` in MATLAB). The fields of a constraint are described in
:github-file:`pipeline/mne_pipelines/kit_general_pipelines/trigger_timing.py`.


The behavioural table: ``beh.tsv``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

One row per trial, including the trials that send no trigger.

.. list-table::
   :widths: 18 14 68
   :header-rows: 1

   * - Column
     - Status
     - Content
   * - ``trial_index``
     - required
     - Trial number within the run, 1 for the first trial. The same number as in ``events.tsv``.
   * - ``block``
     - recommended
     - Block number within the run.
   * - ``condition``
     - recommended
     - Experimental condition of the trial.
   * - ``response``
     - recommended
     - Response given; ``n/a`` when there was none.
   * - ``response_time``
     - recommended
     - Seconds from the event the participant responds to, to the response.
   * - ``correct``
     - recommended
     - 1 correct, 0 wrong, ``n/a`` when not applicable.

Add any column your analysis needs (stimulus, list, side, planned and measured durations) and describe it in the ``.json``.


Device tables
^^^^^^^^^^^^^

All times are on the same clock as ``stim_time``.

.. list-table::
   :widths: 14 86
   :header-rows: 1

   * - Table
     - Columns
   * - ``presses``
     - ``press_index``, ``stim_time`` (time of the press), ``trial_index``, ``device`` (``responsepixx`` or ``keyboard``), ``button`` (for example ``right box/red``), ``response_time``
   * - ``dial``
     - ``sample_index``, ``stim_time``, ``trial_index``, ``value``
   * - ``voice``
     - ``recording_index``, ``filename``, ``stim_time`` (start of the recording), ``trial_index``, ``duration``, ``sampling_frequency``

The EyeLink recording stays in its native EDF format under ``sourcedata``; its ``.json`` holds ``SamplingFrequency``, ``RecordedEye``, ``CalibrationType``,
the calibration result you pass, the name the file had on the host PC (at most 8 characters, the helper builds it) and the mapping of the analog outputs to KIT 233 to 239.


Console log and snapshot
^^^^^^^^^^^^^^^^^^^^^^^^

- ``<base>_desc-console_log.txt`` holds everything the experiment printed, including error messages. It is started when the run is opened, so a run that stops at the first trial still leaves it.
- ``<base>_desc-snapshot_beh.json`` holds what is needed to know later how the run was made: status (``initialized``, ``running``, ``completed``, ``aborted`` or ``crashed``), start and end time, devices and their settings, trigger map, counts, software versions, computer, script, Git commit of the repository, the error when the run crashed, and anything you add (display settings, the choices made in the launcher).
- PsychoPy's own log, when you use it, goes next to them as ``<base>_desc-psychopy_log.txt`` (``run.path("psychopy_log")``).


Saving from Python (PsychoPy)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   import os
   import psychopy
   import nw_save                              # the copy in the folder of this experiment

   run = nw_save.start_run(
       experiment_dir=os.path.dirname(os.path.abspath(__file__)),
       dataset="my-study", task="mystudy",
       subject="0955", session="01",          # run=None: next free run number
       official=True,                          # False: data_test/
       trigger_mode="single_channel",
       triggers={"cue":      {"line": 224, "modality": "visual"},
                 "target":   {"line": 225, "modality": "visual"},
                 "response": {"line": 226, "modality": "response"}},
       devices=["responsepixx", "photodiode"],  # only what this experiment uses
       clock="PsychoPy win.flip() timestamps",
       software={"name": "PsychoPy", "version": psychopy.__version__},
       timing_constraints=[
           {"Name": "cue to target", "From": "cue", "To": "target", "GroupBy": "trial_index",
            "ExpectedMs": 500.0, "ToleranceMs": 4.2},
           nw_save.stimulus_log_constraint(tolerance_ms=4.2)])

   with run:                                   # an error inside is saved as a crashed run
       for k, trial in enumerate(trials, start=1):
           t_cue = win.flip()                  # the frame that carries the cue pulse
           run.trigger("cue", stim_time=t_cue, trial_index=k, cue_side=trial["side"])
           ...
           t_pulse = win.flip()                # the frame that carries the response pulse
           run.press(stim_time=t_press, button="right box/red", trial_index=k, response_time=rt)
           run.trigger("response", stim_time=t_pulse, trial_index=k, trigger_delay=t_pulse - t_press)
           run.trial(trial_index=k, block=1, condition=trial["condition"],
                     response="left", response_time=rt, correct=True)      # saves the run
   # leaving the block saves the run as completed and prints the self-check

``binary_coded`` mode is the same with codes instead of lines: ``triggers={"cue": {"code": 1, "modality": "visual"}, ...}``.
A complete script that runs on any computer, without hardware, is :github-file:`experiments/psychopy/general/nw_save_demo.py`.


Saving from MATLAB (Psychtoolbox)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``nw_save`` is called like ``Screen`` or ``Datapixx``: a command, then its arguments. It keeps the run that is open, so there is nothing to pass around.

.. code-block:: matlab

   here = fileparts(mfilename('fullpath'));         % nw_save.m is in this folder
   cd(here);

   nw_save('Start', 'experimentDir', here, 'dataset', 'my-study', 'task', 'mystudy', ...
       'subject', '0955', 'session', '01', ...          % 'run', []: next free run number
       'official', true, ...                            % false: data_test/
       'triggerMode', 'single_channel', ...
       'triggers', struct( ...
           'cue',      struct('line', 224, 'modality', 'visual'), ...
           'target',   struct('line', 225, 'modality', 'visual'), ...
           'response', struct('line', 226, 'modality', 'response')), ...
       'devices', {'responsepixx', 'photodiode'}, ...   % only what this experiment uses
       'clock', 'Psychtoolbox Screen(''Flip'') VBL time', ...
       'timingConstraints', { ...
           struct('Name', 'cue to target', 'From', 'cue', 'To', 'target', 'GroupBy', 'trial_index', ...
                  'ExpectedMs', 500, 'ToleranceMs', 4.2), ...
           nw_save('StimulusLogConstraint', 4.2)});

   try
       for k = 1:nTrials
           vblCue = Screen('Flip', win);            % the frame that carries the cue pulse
           nw_save('Trigger', 'cue', vblCue, 'trial_index', k, 'cue_side', side);
           ...
           vblPulse = Screen('Flip', win);          % the frame that carries the response pulse
           nw_save('Press', tPress, 'right box/red', 'trial_index', k, 'response_time', rt);
           nw_save('Trigger', 'response', vblPulse, 'trial_index', k, 'trigger_delay', vblPulse - tPress);
           nw_save('Trial', 'trial_index', k, 'block', 1, 'condition', condition, ...
               'response', 'left', 'response_time', rt, 'correct', true);     % saves the run
       end
       nw_save('Finish', 'completed');
   catch err
       nw_save('Finish', 'crashed', err);           % the run and the error are saved
       sca;
       rethrow(err);
   end

``help nw_save`` lists every command. A complete script that runs on any computer, without hardware, is :github-file:`experiments/psychtoolbox/general/nw_save_demo.m`.
The MATLAB console output is saved by ``nw_save`` itself (it starts a ``diary`` in the console log), so no separate logging code is needed.


Other devices, in both languages
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. list-table::
   :widths: 20 40 40
   :header-rows: 1

   * - Device
     - Python
     - MATLAB
   * - EyeLink
     - | ``run.eyelink_host_name()``: name to open the EDF under on the host PC
       | ``run.set_device("eyelink", SamplingFrequency=1000, RecordedEye="right", ...)``
       | ``run.path("edf")``: where to receive the file
     - | ``nw_save('EyeLinkHostName')``
       | ``nw_save('SetDevice', 'eyelink', 'SamplingFrequency', 1000, ...)``
       | ``nw_save('Path', 'edf')``
   * - Audio
     - ``run.trigger("tone", t, trial_index=k, stim_file="tones/1000Hz.wav")``
     - ``nw_save('Trigger', 'tone', t, 'trial_index', k, 'stim_file', 'tones/1000Hz.wav')``
   * - Microphone
     - ``path = run.voice(stim_time=t, trial_index=k, duration=2.0)``, then save the sound at ``path``
     - ``path = nw_save('Voice', t, 'trial_index', k, 'duration', 2)``
   * - Dial
     - ``run.dial(stim_time=t, value=angle, trial_index=k)``
     - ``nw_save('Dial', t, angle, 'trial_index', k)``
   * - Photodiode
     - ``run.set_device("photodiode", Patch="white square, top right, ...")``
     - ``nw_save('SetDevice', 'photodiode', 'Patch', '...')``
   * - Anything else
     - ``run.info["Display"] = {...}``, ``run.describe(column, text)``, ``run.add_table(name, columns)``
     - ``nw_save('Info', 'Display', struct(...))``, ``nw_save('Describe', column, text)``, ``nw_save('AddTable', name, columns)``


What the helpers take care of
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

- **Nothing is lost when a run stops early.** The tables are saved after every trial, and the console log from the first line. A run that ends with an error is saved as ``crashed`` with the error in its snapshot; a run that is restarted takes the next run number.
- **Saving does not disturb the timing.** Logging a pulse only stores it in memory; saving a trial adds lines to files that are kept open. Measured on a lab workstation with MATLAB R2025b: about 0.1 ms to log a pulse and about 1 ms to save a trial, independent of the length of the run (less in Python). Log a pulse after the flip that carries it, never between the drawing and the flip, and save the trial in the inter-trial interval.
- **Give the same columns from the first trial on.** A column that appears for the first time in the middle of a run makes the table be written again in full, which takes longer (about 140 ms after 700 trials in MATLAB).
- **A file that is open in another program** (Excel) cannot be replaced: the helper then saves beside it as ``<name>.unsaved-<time>`` and prints a warning, so the data is still on disk.


Checking the output
^^^^^^^^^^^^^^^^^^^

At the end of every run the helper prints a self-check: missing files, pulses that were not sent, columns without a description, a missing EDF or sound file.
The same check, and the check of names, columns and sidecars, can be run at any time on a whole folder, whichever language wrote it.
From the folder of the experiment (a MATLAB experiment uses ``nw_save.py`` from ``experiments/psychopy/general``):

.. code-block:: bash

   python nw_save.py check data/<dataset>

Before the first participant, do a full test run with the triggers on while MEG160 records (the sensors do not need to be locked, see below),
copy the ``.con`` next to the events files and run stage 1 of the pipeline
(:doc:`trigger count sanity check <../6-meg-pipeline-gallery/notebooks/mne/1-mne_pipeline_trigger_count_sanity_check>`):
it compares the recording with ``events.tsv`` pulse by pulse and checks the ``TimingConstraints``.

Experiments written before this standard (for example the attention and masked priming tasks) write this layout with their own code and are read by the pipeline as they are.
New experiments use ``nw_save``.

Files produced by the experiment design
---------------------------------------

- A Psychtoolbox experiment is a ``.m`` MATLAB script.
- A Presentation experiment is a ``.exp`` experiment file.
- A PsychoPy experiment is a ``.py`` script, or a ``.psyexp`` file when it is designed in the Builder.

If you are using the PsychoPy Builder:

* Open the file with the ``.psyexp`` extension
* Run the experiment directly from within the Builder


Pixel mode experiments
----------------------

All experiments that use the Vpixx pixel mode should follow these rules:

- Once the experiment script is launched, the experiment should land on an `Introduction page` that requires a button press from the project owner to continue (the participant should not be able to move past this page)
- Before landing on the `Introduction page`, your script should deactivate the Vpixx Pixel Mode; otherwise, false trigger events could appear in the data recording


"Psychtoolbox" based experiments
--------------------------------

- To flip a visual to the screen without sending a trigger, make sure that every ``Screen('Flip', win);`` is preceded by ``Screen('FillRect', win, black_rgb, trigRect);`` (i.e. the top left pixel of the screen is black, which means no trigger)
- Save the files of your experiment with ``nw_save`` (see :ref:`saving_experiment_files`); it also saves the MATLAB console output


"Presentation" based experiments
--------------------------------

Experiments coded in "Presentation" do not enable the Vpixx pixel mode by default.
If your experiment uses Pixel Mode (i.e., you are using the color of the top left pixel of the screen as a condition to send triggers), you must run the ``enablepixelmode.m`` script first.
The script is available in :github-file:`experiments/psychtoolbox/general/enablepixelmode.m`.


KIT experiment length
---------------------

A single KIT ``.con`` recording can last at most 4000 seconds (about 66 minutes).
An experiment that requires more than this should therefore be split into blocks, each ideally lasting no more than 55 minutes (to keep a safety margin).
When a recording reaches its maximum length, a new recording must be started (this is described in the :doc:`KIT operational protocol <5-operational-protocol>`).


KIT system testing triggers
---------------------------

If you are in the testing phase of your experiment and would like to test the triggers, you can do so without locking the sensors.
Simply open `MEG160`, go to `Acquire -> MEG Measurement`, then run your experiment from the stimulus computer and observe channels 224 to 231 to check for trigger signals.


Building the requirements of your experiment
--------------------------------------------

The number of participants and the number of trials determine how clean the averaged evoked response (ERP) data is.
The signal-to-noise ratio (SNR) of an average is proportional to the square root of the number of trials:

- averaging 10 trials gives about 3 times better SNR than a single trial
- averaging 100 trials gives 10 times better SNR than a single trial


Example Experiments MEG
-----------------------

.. nbgallery::
   :glob:

   ../4-meg-experiments-gallery/experiments/*/*
