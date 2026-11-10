.. _maskedpriming:

Experiment example (PsychoPy): Masked Priming English
-----------------------------------------------------

Authors: Crystal Jemy, Roberto Petrosino (projects), Hadi Zaatiti (MEG implementation)

Description
^^^^^^^^^^^

A typical masked priming experiment consists of four main parts:

A. Introduction screen: explanation of the task (lexical decision)
B. Practice: short practice so to ensure the participant familiarizes with the task (usually 10-20 trials)
C. Experiment: actual experiment
D. Break screen: break from the experiment every n number of trials




With respect to (2) and (3), a typical trial of a masked priming lexical decision experiment consists of the following:

- a series of six hashtag symbols ###### (`mask`): 500 ms (not coded in the stimulus files but directly in the script, since it does not change across conditions neither across project)
- a `prime` stimulus (a lower-case word): a fixed value per experiment: This may change from experiment to experiment, and can be set at the beginning of each run.
- a `TARGET` stimulus (an all-caps word): 2500 ms (or until participant's response). The participant is asked to decide whether the `TARGET` is a word or not as fast as possible by pressing two buttons on the response box; in the original script, a keyboard was used, so the `j` and `f` keys were used for word and non-word decision, respectively.

Two different projects implement the masked priming paradigm:

- Stem Priming Project (SPP): Led by Roberto Petrosino: the prime duration is set to 33 ms.
- Prime Lexicality Project (PLP): Led by Crystal Jemy: the prime duration is set to 50 ms.


The loop of #####-prime-TARGET triplets will be fed from a csv file containing all pairs to be presented in a single recording (prime and target words, as well as other variables such as condition(s), correct response, etc.). Typically, an experiment will have at least two different stimulus lists (but there may be more), and each participant is assigned one at the beginning of the recording. This is to guarantee proper counter-balancing across participants. The choice of the wordlist is settable at the beginning of each run of the experiment.

Participants are given the chance to take 4-8 breaks during the experiment. The number of breaks depends on the total number of trials, so the experimenter can set it at the beginning of each run.

Trigger setup
^^^^^^^^^^^^^

Online trigger event codes consist of 3 different impulse channels: one for `prime` words, one for `TARGET` words, and one for the response. Additional information (e.g., properties of the stimuli, conditions, etc) is added offline via merge from the results files (``beh.tsv`` / ``events.tsv``, by trial index). Trigger codes are sent in coordination with the photodiode to guarantee time precision and accuracy.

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

*Project 1: Crystal's study.* Lists ``crystal_masked-priming_list1..4.csv`` (80 trials each), conditions identity, decomposition_w, decomposition_pw and control; prime 50 ms.

*Project 2: Roberto's study.* Lists ``stem-priming-experiment_list1..2.csv`` (512 trials each), conditions identity, transparent, opaque, orthographic, ortho_syll, ortho_nsyll, semantic, ww_fillers and nw_fillers crossed with prime type (related / unrelated); prime 33 ms.

Both use the right ResponsePixx box: GREEN = word, RED = non-word.

Eyetracking
^^^^^^^^^^^

The same events (prime, TARGET, and response) will also need to be set up with the eyetracker.

Additional technical issues (in order of importance)
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

1. Response Hardware Selection. The lab provides both multi-button and two-button response boxes. The implementation uses the multi-button ResponsePixx (right box, two colours) and reads it through the DataPixx digital inputs.
2. Experimental Breaks. Participants are given periodic rest breaks during testing; the number of trials between breaks is set in the launcher for each run (defaults: every 20 trials for Crystal, every 64 for Roberto).
3. Data Collection Interface. A lightweight startup dialog: the experimenter picks the user (project) and the run mode, then enters the participant ID and selects the stimulus list, the prime duration and the break schedule. Test modes exist for the visuals, the triggers, the response box and a keyboard-only rehearsal.
4. Automated Script Generator (GUI/Tool). Longer-term, it would be helpful to develop a standalone utility script that allows students to input custom experimental parameters (e.g., prime duration, break frequency, stimulus file naming) and automatically generate a pre-configured masked priming script. The current script already takes these as settings of ``mp_config.USERS``.

Code Access
^^^^^^^^^^^

:github-file:`Masked priming experiment (start with main.py) <experiments/psychopy/masked-priming-experiment/main.py>`

:github-file:`Project README: modes, trigger protocol, output files, sanity check <experiments/psychopy/masked-priming-experiment/README.rst>`

:github-file:`Project directory <experiments/psychopy/masked-priming-experiment/>`
