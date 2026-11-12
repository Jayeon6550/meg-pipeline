.. _maskedpriming:

Experiment example (PsychoPy): Masked Priming English
-----------------------------------------------------

Authors: Crystal Jemy, Roberto Petrosino (projects), Hadi Zaatiti (MEG implementation)

Description
^^^^^^^^^^^

A typical masked priming experiment consists of four main parts:

A. Introduction screen: explanation of the task (lexical decision)
B. Practice: a short practice to ensure that the participant is familiar with the task (usually 10-20 trials)
C. Experiment: the actual experiment
D. Break screen: a break from the experiment every *n* trials

In parts B and C, a typical trial of a masked priming lexical decision experiment consists of the following:

- a series of six hash symbols ``######`` (the `mask`): 500 ms (not coded in the stimulus files but directly in the script, since it changes neither across conditions nor across projects)
- a `prime` stimulus (a lower-case word): its duration is fixed within an experiment, but may change from one experiment to another, and can be set at the beginning of each run
- a `TARGET` stimulus (an all-caps word): 2500 ms (or until the participant's response). The participant is asked to decide as fast as possible whether the `TARGET` is a word or not, by pressing one of two buttons on the response box; the original script used a keyboard, with the ``j`` and ``f`` keys for the word and non-word decisions, respectively

Two different projects implement the masked priming paradigm:

- Stem Priming Project (SPP), led by Roberto Petrosino: the prime duration is set to 33 ms.
- Prime Lexicality Project (PLP), led by Crystal Jemy: the prime duration is set to 50 ms.

The loop of ``######``-prime-TARGET triplets is fed from a CSV file containing all the pairs to be presented in a single recording (the prime and target words, as well as other variables such as the condition(s) and the correct response). Typically, an experiment has at least two different stimulus lists (there may be more), and each participant is assigned one at the beginning of the recording, to guarantee proper counterbalancing across participants. The list is chosen at the beginning of each run of the experiment.

Participants are given the chance to take 4 to 8 breaks during the experiment. The number of breaks depends on the total number of trials, so the experimenter can set it at the beginning of each run.

Trigger setup
^^^^^^^^^^^^^

The online trigger events use 3 different pulse channels: one for the `prime` words, one for the `TARGET` words, and one for the response. Additional information (e.g., the properties of the stimuli and the conditions) is added offline, by merging the results files (``beh.tsv`` / ``events.tsv``) by trial index. Trigger codes are sent in coordination with the photodiode to guarantee timing precision and accuracy.

As implemented (``mp_config.EVENT_LINES``):

.. list-table::
   :header-rows: 1
   :widths: 18 12 14 56

   * - Event
     - KIT channel
     - MNE channel
     - When
   * - ``prime``
     - 224
     - ``MISC 001``
     - First frame of the prime
   * - ``target``
     - 225
     - ``MISC 002``
     - First frame of the TARGET; the photodiode patch (top-right corner) is white while the target is on screen
   * - ``response``
     - 226
     - ``MISC 003``
     - First flip after a word / non-word button press (the delay to the press is logged)

Pulses are one frame long (8.3 ms at 120 Hz), sent through the DataPixx digital output right after the vertical blank; two pulses are never on adjacent frames. Practice trials send no pulses.

Projects
^^^^^^^^

Each project is referred to by its short name (``plp``, ``spp``) in the code, the list files and the folder names.

*Prime Lexicality Project (PLP).* Lists ``projects/plp/plp_list*.csv`` (80 trials each), conditions identity, decomposition_w, decomposition_pw and control; prime 50 ms.

*Stem Priming Project (SPP).* Lists ``projects/spp/spp_list*.csv`` (512 trials each), conditions identity, transparent, opaque, orthographic, ortho_syll, ortho_nsyll, semantic, ww_fillers and nw_fillers crossed with prime type (related / unrelated); prime 33 ms.

Both use the right ResponsePixx box: GREEN = word, RED = non-word.

Eyetracking
^^^^^^^^^^^

The same events (prime, TARGET and response) will also need to be set up with the eye tracker.

Additional technical issues (in order of importance)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

1. **Response hardware selection.** The lab provides both multi-button and two-button response boxes. The implementation uses the multi-button ResponsePixx (right box, two colours) and reads it through the DataPixx digital inputs.
2. **Experimental breaks.** Participants are given periodic rest breaks during testing; the number of trials between breaks is set in the launcher for each run (defaults: every 20 trials for PLP, every 64 for SPP).
3. **Data collection interface.** A lightweight startup dialog: the experimenter picks the project and the run mode, then enters the participant ID and selects the stimulus list, the prime duration and the break schedule. Test modes exist for the visuals, the triggers, the response box and a keyboard-only rehearsal.
4. **Automated script generator (GUI/tool).** Longer-term, it would be helpful to develop a standalone utility that lets students enter custom experimental parameters (e.g., prime duration, break frequency, stimulus file naming) and automatically generates a pre-configured masked priming script. The current script already takes these as settings of ``mp_config.PROJECTS``.

Code Access
^^^^^^^^^^^

:github-file:`Masked priming experiment (start with main.py) <experiments/psychopy/masked-priming-experiment/main.py>`

:github-file:`Project README: modes, trigger protocol, output files, sanity check <experiments/psychopy/masked-priming-experiment/README.rst>`

:github-file:`Project directory <experiments/psychopy/masked-priming-experiment/>`
