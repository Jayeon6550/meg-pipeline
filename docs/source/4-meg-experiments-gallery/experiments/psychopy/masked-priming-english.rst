.. _maskedpriming:

Experiment example (PsychoPy): Masked Priming English
-----------------------------------------------------

Authors: Crystal Jemy, Roberto Petrosino

Description
^^^^^^^^^^^

A typical trial of a masked priming lexical decision experiment consists of the following: 

- a series of ###### (`mask`): 500 ms
- a `prime` stimulus (in our case, a word): variable duration (in the original script, 33 ms). Crystal's project: 50 ms. Roberto's project: 33 ms. 
- a `TARGET` stimulus (in our case, an all-caps word): 2500 ms (or until participant's response). The participant is asked to decide whether the `TARGET` is a word or not as fast as possible by pressing two buttons; in the original script, a keyboard was used, so the `j` and `f` keys were used for word and non-word decision, respectively. 

The loop of #####-prime-TARGET triplets will be fed from a csv file containing all pairs to be presented in a single recording. Typically, an experiment will have at least two different stimulus lists (but there may be more), and each participant is assigned one at the beginning of the recording. This is to guarantee proper counter-balancing across participants. 

Trigger event codes
^^^^^^^^^^^^^^^^^^

We plan to use a subset of the 8 digital trigger lines (BNC / parallel port channels) set to individual single-line pulses. All trigger pulses will be sent exclusively upon `TARGET` word onset and synchronized with the photodiode signal to ensure sub-millisecond precision.

*Project 1: Crystal’s Study* ~ Latin Square design with 5 experimental conditions.

Trigger Lines (4 lines): Each condition triggers a dedicated single line pulse upon TARGET onset:

- Line 1: Identity
- Line 2: Morphological
- Line 3: Orthographic
- Line 4: Unrelated
- Lne 5: Non-word

*Project 2: Roberto’s Study * ~ 2 × 6 design crossing prime-target relatedness (Related vs. Unrelated) with condition type (Identity, Morphological, Opaque, Orthographic, Semantic, Non-word).

Trigger Lines (7 lines total):

- Line 1 (Relatedness Flag): Pulsed only for Related trial pairs.
- Lines 2–7 (Condition Flags): Dedicated single-line pulse for each target condition:
- Line 2: Identity
- Line 3: Morphological
- Line 4: Opaque
- Line 5: Orthographic
- Line 6: Semantic
- Line 7: Non-word

Trial-level metadata (e.g., keypresses, RTs, item IDs, stimulus characteristics) will be recorded in the presentation log files and merged post-hoc during MEG preprocessing using trial indices.

Eyetracking
^^^^^^^^^^^

The same events (prime, TARGET, and response) will also need to be set up with the eyetracker.

Additional issues to be addressed eventually:
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

- Response button box. the lab provide multi-button and two-button boxes. Which should we use?
- Breaks. Participants will be given a specific number of breaks, which will vary depending on the total number of trials of each experiment. 
- GUI. The GUI is ideal for faster and effortless use of the script, but may come with downsides (less stability, bugs). A good alternative is a GUI-like shell in which the experimenter can easily (i) add the participant ID and (ii) word list to present. 

Code Access
^^^^^^^^^^^

:github-file:`Masked priming launch experiment <experiments/psychopy/masked-priming-english/winter-priming_fmaskpriming_0ms.py>`

:github-file:`Attention task project directory <experiments/psychopy/masked-priming-english/>`


