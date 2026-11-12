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



Saving your event file
----------------------

Your experiment should save a tabular event file (.csv or .tsv) with the following columns:

- ``onset``: the onset time of the event in seconds (do not fill this column from your experiment code; it is filled later, when pre-processing your data)
- ``duration``: the duration of the event in seconds (if relevant for the research question; otherwise leave it blank)
- ``trial_type``: a string describing the type of trial (it does not need to be very detailed, for example: cat, dog, afraid, fruit, emotion). This information is used to average trials of the same type together.

Additionally:

- if you are using TriggerMode ``single_channel``, add a ``channel`` column: the channels on which a trigger is sent, in chronological order
- if you are using TriggerMode ``binary_coded``, add a ``binary_code`` column: the binary code associated with each event, in chronological order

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
- Save the MATLAB console output of your experiment; a sample script that does this can be found in :github-file:`experiments/psychtoolbox/general/save_matlab_output.m`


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
