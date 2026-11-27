Experiment example: Kidlang
---------------------------

Author: Sherine Bou Dergham

Description
^^^^^^^^^^^

This experiment is implemented using the `Presentation` framework.

The study analyses brain signals in two states:

- a context is given
- no context is given

In each state there are two conditions.
The stimuli are auditory and visual.

In the context task (also called the dialogue task):

- a visual stimulus shows two objects in different colors
- in the phrase condition, the computer says both words, the color and the name of one object (e.g., "Red House"), and the participant says both words for the other object ("Green Cup")
- in the adjective/object condition (also called noun-only), the computer says "mmmm" and one word, e.g. "mmmm, Red" (the computer hides either the name of the object or the adjective), and the participant should then say "Green"
- a third condition serves as a baseline, in which the computer simply says "mmmm"

In the task without context (the listening task):

- the computer names an object, and the participant has to select the named object among the visual stimuli
- there are two conditions:

  - the computer says object + adjective, and the participant has to select the object (the visual stimuli to pick from are colored objects)
  - the computer says "mmmm glass", and the participant has to select the object (the visual stimuli to pick from are colorless objects)

The variables of interest are "dialogue" and "listening".

Time window of analysis: each trial, for both dialogue and listening, spans -0.7 to 2 seconds.

.. TODO: document which event defines time 0 of the analysis window.

Trigger codes
^^^^^^^^^^^^^

In the Presentation code, the trigger IDs are:

- Dialogue:

  - Phrase: 18
  - Object: 34

- Listening:

  - Phrase: 20
  - Object: 36

Only the channels ``MISC 001`` to ``MISC 008`` are used to code the triggers.

The pulses must be mapped to these event IDs. In the MNE kit2fiff GUI, the following settings are needed to detect the codes correctly:
Peak (0 to 5 V) and value coding Little-endian.
When you press *Find events*, the GUI computes the ``STI 014`` channel according to the parameters you set (trough, peak, little-endian, etc.).
In the pipeline, the same parameters are set in
:github-file:`pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml`.

The next step is to make sure that the produced ``.fif`` file has a correctly constructed ``STI 014`` channel containing the IDs above.

Acquired data
^^^^^^^^^^^^^

Data was acquired from 21 participants:

- 20 participants have a count of 1000 pulses over all their ``.con`` files, from all the trigger channels (224 to 231)
- 1 participant (Y0392) has a count of 946 pulses; apparently the recording was stopped during the "reading" task, but the data should be good for the dialogue and listening tasks

Twelve trigger IDs should be found (3 conditions for each of the four tasks), but this study only uses 4 of them.
The acquired data has 50 events per run, so there should be 600 trigger codes per data acquisition session
(possibly spread over several files, if the participant took many breaks or completed the tasks over several days):

- 20 participants were verified to have 600 trigger codes
- 1 participant (Y0392) has fewer than 600 trigger codes (but should have what is needed for the tasks that will be analysed)

The stimuli comprise 6 objects and 6 colors.

Planned analysis steps: ICA, a 50 Hz notch filter with its harmonics and most probably a band-pass filter, then computing the epochs for the events.


Stimulus Code access
^^^^^^^^^^^^^^^^^^^^

Available upon request.
There are 6 different ``.exp`` files, which use the same four ``.sce`` files (one each for dialogue, listening, reading and production). The ``.sce`` files are saved on Google Drive.
The ``.exp`` files are rotated across participants: the first participant uses the first ``.exp``, the second participant uses the second ``.exp``, and so on.
The order of the four tasks changes for each participant.


Data access
^^^^^^^^^^^

Acquired datasets are stored safely on NYU Box under ``kidlang``.

.. only:: internal

   `MEG Data Directory <https://nyu.box.com/v/meg-datafiles>`_


Local data on the MEG workstation is under ``D:\MEG_Data\kidlang``.

Analysis results
^^^^^^^^^^^^^^^^

Not documented yet.
