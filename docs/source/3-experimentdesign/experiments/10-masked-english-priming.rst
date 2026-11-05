Experiment 10: Masked Priming English
-------------------------------------

Authors: Crystal Jemy, Roberto Petrosino (projects), Hadi Zaatiti (MEG implementation)

A masked priming lexical decision task for the KIT MEG system, implemented
as one PsychoPy script shared by two projects. Each trial shows:

- a forward mask ``######`` for 500 ms
- a prime word for a very brief duration (Crystal: 50 ms, Roberto: 33 ms)
- a TARGET word in capitals that stays until the participant answers (at most 2.5 s)

The participant decides whether the TARGET is an English word (ResponsePixx
right box: GREEN = word, RED = non-word). Trigger pulses go out on the first
frame of the TARGET, one KIT line per condition (plus a relatedness line for
Roberto's lists), and one pulse on line 231 per button press. A photodiode
patch in the top-right corner is white while the target is on screen.

The launcher asks for the user (project), the mode and then the list;
``production`` is the real run and the other modes test the visuals, the
triggers, the response box or a keyboard-only rehearsal.

Acquired datasets are stored safely in NYU Box under `masked-priming-english`.

`MEG Data Directory <https://nyu.box.com/v/meg-datafiles>`_

The code is available under ``experiments/psychopy/masked-priming-experiment/``
(start with ``main.py``). The project README below documents the trigger
tables, the modes, the output files and the post-acquisition sanity check.

.. include:: ../../../../experiments/psychopy/masked-priming-experiment/README.rst
