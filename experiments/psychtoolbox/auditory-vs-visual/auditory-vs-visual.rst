.. gallery-section: psychtoolbox

.. _auditory-vs-visual-vs-motor:

Experiment example: Auditory vs Visual vs Motor stimulus
--------------------------------------------------------

Author: Hadi Zaatiti <hadi.zaatiti@nyu.edu>

Description
^^^^^^^^^^^

In this experiment, implemented using the Psychtoolbox framework, a random sequence of three types of stimulus is presented:

- an auditory stimulus: a 200 Hz tone lasting 500 ms, which stimulates activity in the primary and secondary auditory cortex
- a visual stimulus: a full-field white flash appearing on the screen while the fixation cross is maintained, which stimulates the occipital visual cortex

  .. figure:: figures-auditory-vs-visual/visual_stimulus.png
     :alt: Visual Stimulus
     :width: 80%

     Visual stimulus: full field flash black to white

- a motor stimulus: a button press, which should stimulate the contralateral motor cortex

Each stimulus is separated from the next one by an Inter-Stimulus Interval (ISI) randomly picked between 2 and 2.5 seconds (in steps of 100 ms).


Stimulus Code access
^^^^^^^^^^^^^^^^^^^^

:github-file:`Auditory vs Visual vs Motor Experiment Code <experiments/psychtoolbox/auditory-vs-visual/>`

:github-file:`Auditory vs Visual vs Motor Processing Pipeline Code <pipeline/field_trip_pipelines/audio-visual-motor/>`

Data access
^^^^^^^^^^^

Acquired datasets are stored safely on NYU Box under ``audio-visual-motor``.

.. only:: internal

   `MEG Data Directory <https://nyu.box.com/v/meg-datafiles>`_

Analysis results
^^^^^^^^^^^^^^^^

:doc:`Auditory vs Visual vs Motor Pipeline Notebook </6-meg-pipeline-gallery/notebooks/fieldtrip/fieldtrip_kit_audio_visual_motor>`

