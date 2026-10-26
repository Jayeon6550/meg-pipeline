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

The loop of #####-prime-TARGET triplets will be fed from a csv containing all word pairs to be presented in a single recording. Typically, an experiment will have at least two different stimulus lists (but there may be more), and each participant is assigned one at the beginning of the recording. This is to guarantee proper counter-balancing across participants. 

Trigger event codes
^^^^^^^^^^^^^^^^^^

As discussed, online trigger event codes will consist of 3 different impulse channels: one for `prime` words, one for `TARGET` words, and one for the response. Additional information (e.g., properties of the stimuli, conditions, etc) will be added offline via merge from the results files. Trigger codes will need to be sent in coordination with the _photodiode_ to guarantee time precision and accuracy.  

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


