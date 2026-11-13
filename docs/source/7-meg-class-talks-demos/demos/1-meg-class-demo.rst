Cognitive Neuroscience class MEG demonstration
==============================================

Each demonstration is in its own collapsible section, the most recent first.

.. dropdown:: Tuesday 17 November 2026 (upcoming): resting state and attention task
    :open:

    Place and time: Tuesday the 17th of November 2026, from 9:55 to 11:10 am (class calendar location: C2-E052).

    **Agenda 75min total**

    .. dropdown:: Lab tour and general equipment presentation `10min`

        - MEG overview
        - Explain the dewar, SQUIDs sensors, liquid Helium system
        - Explain the MSR (Magnetically Shielded Room)
        - Show the computers layout and the different capabilities of the lab (eyetracker, vpixx triggers, response box, audio stimulus)
        - Present what experiments we will run on this day and the outline of the demonstration

    .. dropdown:: Prepare the participant for an MEG experiment `15min`

        - Perform the laser scan of the participant's head shape
        - Place the participant in the MSR and explain the head coils placed on the participant's head
        - Perform the marker measurement (needed for source localization; it was missing in the 2024 attention recording)
        - Calibrate the eyetracker
        - Perform the auditory check for safety

    .. dropdown:: SQUID sensors demonstration `5min`

        - Show sensitivity to noise, rapid eyeblinks, teeth pressure, phone in airplane mode on and off
        - Show reference magnetometers and explain denoising for external noise

    .. dropdown:: Experiment 1: Resting state `5min`

        - Code and description: :ref:`Resting State<resting_state_exp>`
        - Two short blocks: eyes open, then eyes closed
        - Students watch the alpha rhythm appear over the occipital sensors when the eyes close

    .. dropdown:: Experiment 2: Attention task `22min`

        - Description: :ref:`Attention Task<attention_exp>`
        - Code (improved version with launcher, eyetracker option and BIDS output): :github-file:`attention_task_improved <experiments/psychtoolbox/attention_task_improved/>`
        - Paper the task is modelled on: Worden MS, Foxe JJ, Wang N, Simpson GV (2000). Anticipatory biasing of visuospatial attention
          indexed by retinotopically specific alpha-band electroencephalography increases over occipital cortex.
          *J Neurosci* 20(6):RC63. `doi:10.1523/JNEUROSCI.20-06-j0002.2000 <https://doi.org/10.1523/JNEUROSCI.20-06-j0002.2000>`_
          (`free full text on PubMed Central <https://pmc.ncbi.nlm.nih.gov/articles/PMC6772495/>`_)

          .. only:: internal

             :download:`Download the paper (PDF) <../../4-meg-experiments-gallery/experiments/psychtoolbox/figures-attention/Worden2000_JNeurosci_RC63.pdf>`

        - Launch ``main`` and choose the preset *MEG production, with EyeLink* (or *without EyeLink*); one run, both blocks
        - Block 1 `10min`: an arrow tells the participant to attend to the left side; a faint dot appears every 1.3 s on the left or on the right
        - Block 2 `10min`: same with attention to the right side
        - The participant keeps the eyes on the central cross for the whole block; there is no button press
        - While the run is recording, present the paper: alpha (8-14 Hz) is expected to be higher over the occipital cortex on the same side as the attended location, and lower on the opposite side

    .. dropdown:: Show and discuss analysis results `15min`

        - Experiment 1: :doc:`Resting state analysis notebook (MNE) </6-meg-pipeline-gallery/notebooks/mne/mne_kit_resting_state_pipeline>`

          - Show higher alpha power (8-12 Hz) with eyes closed than with eyes open
          - Show that this difference is better seen in the occipital region

        - Experiment 2: :doc:`Attention task analysis notebook (MNE) </6-meg-pipeline-gallery/notebooks/mne/mne_kit_attention_task>`

          - Show the lateralisation index of pre-target alpha for attend left versus attend right, with and without the CALM noise reduction
          - The 2024 recording of one participant did not show the effect of the paper; discuss why (attention cued once per block, no task at the attended location, one participant)
          - The trial-by-trial replication of the paper's task is described in :ref:`Attention task, Worden et al. (2000) replication<attention_worden_exp>`

        - Open discussion and questions from students

.. dropdown:: Wednesday 9 October 2024 (previous demonstration)

    Place and time: MEG lab in A2-008, on 9 October 2024, from 12:15 pm to 2:00 pm

    **Agenda (105 min in total)**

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
