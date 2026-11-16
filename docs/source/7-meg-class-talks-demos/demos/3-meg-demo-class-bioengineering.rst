Bioengineering class MEG demonstration
======================================

Place and time: MEG lab in A2-008, on Tuesday 7 October 2025, from 3:30 pm to 5:00 pm

Agenda (85 min)
---------------

.. dropdown:: Lab tour and general equipment presentation `10min`

    - MEG overview
    - Present the KIT-SQUIDs system and OPM-MEG system
    - Present the liquid Helium system
    - Provide explanation on the MSR (Magnetically Shielded Room)
    - Show the computers layout and the different capabilities of the lab (eyetracker, vpixx triggers, response box, audio stimulus)
    - Present what experiments we will run on this day and the outline of the demonstration

.. dropdown:: Prepare the participant for an MEG experiment `20min`

    - Perform the laser scan of the participant's head shape
    - Place the participant in the MSR and explain the head coils placed on the participant's head
    - Perform the auditory check for safety

.. dropdown:: SQUID sensors demonstration `5min`

    - Show sensitivity to noise, rapid eyeblinks, teeth pressure, phone in airplane mode on and off
    - Show marker measurement and explain their importance for source localization
    - Show reference magnetometers and explain denoising for external noise

.. dropdown:: Two demonstrations: Resting state and Auditory vs Visual `20min`

    - Experiment 1: :ref:`Resting state: code and description <resting_state_exp>` `5min`

      - Two blocks: a block of 10 min with eyes open and a second block of 10 min with eyes closed

    - Experiment 2: :ref:`Auditory vs Visual vs Motor: code and description <auditory-vs-visual-vs-motor>` `15min`

      - A random sequence of 150 trials with three types of stimulus (conditions): auditory (200 Hz tone), visual (white flash) and motor (button press)

.. dropdown:: Show and discuss analysis results `30min`

    - Recap of the SQUID sensor operation, forward and inverse models, and source reconstruction algorithms
    - Experiment 1 analysis: :doc:`Resting state: analysis notebook </6-meg-pipeline-gallery/notebooks/fieldtrip/fieldtrip_kit_restingstate>`

      - Show higher alpha power (8-12 Hz) with eyes closed than with eyes open
      - Show that this difference is better seen in the occipital region

    - Experiment 2 analysis: :doc:`Auditory vs Visual vs Motor experiment: analysis notebook </6-meg-pipeline-gallery/notebooks/fieldtrip/fieldtrip_kit_audio_visual_motor>`

      - Show auditory trials activating the auditory cortex
      - Show visual trials activating the visual cortex
      - Show motor trials activating the motor cortex

    - Open discussion and questions from students `10min`
