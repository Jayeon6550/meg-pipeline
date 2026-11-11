Cognitive Neuroscience class MEG demonstration
==============================================

Place and time: MEG lab in A2-008, on 9 October 2024, from 12:15 pm to 2:00 pm

Agenda (105 min in total)
-------------------------

.. dropdown:: Lab tour and general equipment presentation `10min`

    - MEG overview
    - Explain the dewar, SQUIDs sensors, liquid Helium system
    - Explain the MSR (Magnetically Shielded Room)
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

.. dropdown:: Two demonstrations: Resting state and Attention (contra-lateral) `50min`

    - Experiment 1: :ref:`Resting state: code and description <resting_state_exp>` `25min`

      - Two blocks: a block of 10 min with eyes open and a second block of 10 min with eyes closed

    - Experiment 2: :ref:`Attention: code and description <attention_exp>` `25min`

      - The participant is asked to focus on a central point for some time
      - At some instant, a flash appears at a point in the far left of the visual field
      - The participant must press a button when they see the flash
      - The experiment is repeated for the right side

.. dropdown:: Show and discuss analysis results `15min`

    - Experiment 1: :doc:`Resting state: analysis notebook </6-meg-pipeline-gallery/notebooks/mne/mne_kit_resting_state_pipeline>`

      - Show higher alpha power (8-12 Hz) with eyes closed than with eyes open
      - Show that this difference is better seen in the occipital region

    - Experiment 2: :doc:`Attention: analysis notebook </6-meg-pipeline-gallery/notebooks/fieldtrip/fieldtrip_kit_attention_task>`

