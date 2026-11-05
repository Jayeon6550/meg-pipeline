Masked Priming English (PsychoPy, KIT MEG)
==========================================

Masked priming lexical decision task for the KIT MEG system, written as a
plain PsychoPy script (no Builder). Two projects share the code and differ
only by their entry in ``mp_config.USERS``: stimulus lists, prime duration,
condition-to-trigger mapping, keyboard keys and break schedule.

======================= ============================== ==============================
                        Crystal Jemy (``crystal``)     Roberto Petrosino (``roberto``)
======================= ============================== ==============================
Lists                   ``users/crystal/LIST01a..04e`` ``users/roberto/winter-priming_list1a..4b``
Trials per list         160                            200
Practice                ``Practice.csv`` (12)          ``winter-priming_warm-up.csv`` (10)
Prime duration          50 ms (6 frames at 120 Hz)     33.3 ms (4 frames at 120 Hz)
Breaks                  every 20 trials                every 40 trials
Keyboard keys           F = word, J = non-word         J = word, F = non-word
Condition column        ``RELATIONSHIP``               ``condition`` (+ ``primetype``)
======================= ============================== ==============================

Trial timeline
--------------

::

   ITI blank 0.9-1.5 s | ###### 500 ms | prime | TARGET until response, max 2.5 s | ...
                                                 ^ trigger pulse(s), photodiode patch on
                                                                   ^ response pulse on the first flip after the press

Durations are rounded to whole frames of the refresh rate measured at
start-up (the PROPixx runs at 120 Hz; production warns when it measures
something else). Every frame count actually used is printed and saved in the
``beh.json`` / snapshot files. The target stays on screen until the response
or 2.5 s; a trial without response is logged with ``response = n/a``.

Trigger protocol
----------------

Single-channel pulses on the KIT lines 224-231 (MNE ``MISC 001``-``MISC 008``),
one frame long, sent through the DataPixx digital output (``DPxSetDoutValue``
registered with ``win.callOnFlip`` so the register changes right after the
vertical blank). Pixel mode is available too (``trigger_method='pixel'`` in a
mode). Practice trials send no triggers.

Crystal (one line per ``RELATIONSHIP`` value, pulsed at target onset):

===== ========== ====================
Line  MNE        Condition
===== ========== ====================
224   MISC 001   UNREL
225   MISC 002   ND_W
226   MISC 003   D_W
227   MISC 004   ND_PW
228   MISC 005   D_PW
229   MISC 006   PSEUDOW (non-word)
231   MISC 008   response (any button press, after target onset)
===== ========== ====================

Roberto (condition line, plus line 224 on the same frame when
``primetype = related``):

===== ========== ====================
Line  MNE        Condition
===== ========== ====================
224   MISC 001   relatedness flag (``primetype = related``)
225   MISC 002   word-identity
226   MISC 003   word-transparent (morphological)
227   MISC 004   word-opaque
228   MISC 005   word-pseudopaque (orthographic)
229   MISC 006   word-semantic
230   MISC 007   pseudo-* (all non-word targets)
231   MISC 008   response (any button press, after target onset)
===== ========== ====================

Two pulses are never on adjacent frames; a response pulse that would collide
with another pulse is moved to the next free frame and the delay is logged
(``delay_frames`` in ``events.tsv``, 0 in practice).

A white photodiode patch (``DISPLAY['photodiode_patch']``, top-right corner,
60 px) is drawn on every frame the target is on screen, so a photodiode on it
gives the true onset of the target on the projector.

Responses
---------

ResponsePixx, right box: **GREEN = word, RED = non-word**
(``mp_config.BUTTONS``). Buttons are read from the DataPixx digital inputs
(lab mapping: DIN bits 0-4 right box red, yellow, green, blue, white; bits
5-9 left box), polled every 0.5 ms between flips; only presses that start
after the target onset count and a button already held at target onset is
ignored. Reaction times are relative to the target onset flip. "Press any
button" screens accept any button of either box; screens for the
experimenter wait for SPACE on the stimulus-PC keyboard. ESC stops the run
at any time and saves what was recorded.

Running
-------

From the PsychoPy environment of the stimulus PC (``pypixxlib`` installed,
see ``experiments/psychopy/README.md``)::

   cd experiments/psychopy/masked-priming-experiment
   python main.py                 # launcher
   python main.py --validate      # check the configuration and every list (no window)

The launcher has two dialogs: **step 1** action (run / test buttons / test
triggers / screen info), user and mode; **step 2** participant, session, run,
list (the lists of that user), prime duration, number of trials, screen
index and seed. Without dialogs::

   python main.py --no-gui --user crystal --list 01a --participant 07
   python main.py --no-gui --user roberto --list 2b --participant 03 --mode keyboard

Modes (``mp_config.MODES``):

================== ========== ======== ============ =============================================
Mode               Screen     Triggers Responses    Use
================== ========== ======== ============ =============================================
production         full       on       ResponsePixx the real run (default)
responsepixx_test  full       off      ResponsePixx check the button box with 20 trials
trigger_test       full       on       auto         check the pulses in MEG160, 24 trials, unattended
keyboard           full       off      keyboard     full rehearsal without the DataPixx
visual_debug       windowed   off      keyboard     check the screens, patches enlarged, 10 trials
================== ========== ======== ============ =============================================

Test modes write to ``data_test/`` instead of ``data/``. Both folders are
git-ignored.

Before a real session
---------------------

- ``python main.py --validate`` passes.
- The Vpixx boxes are on; ``python main.py --test-buttons`` shows GREEN and
  RED of the right box as ``word`` / ``nonword``.
- MEG160 open: ``python main.py --test-triggers`` pulses 224..231 in turn.
- ``python main.py --screen-info`` reports the projector screen at 120 Hz;
  set ``DISPLAY['screen']`` accordingly.
- The participant is told GREEN = word, RED = non-word (the screens say so).

Output
------

BIDS-like layout under ``data/<user>/`` (mirrors the lab's Psychtoolbox tasks)::

   sub-<ID>/ses-<SS>/beh/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_beh.tsv (+ .json)
   sub-<ID>/ses-<SS>/meg/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_events.tsv (+ .json)
   sourcedata/sub-<ID>/ses-<SS>/beh/<base>_desc-snapshot_beh.json   configuration + summary
                                     <base>_desc-console_log.txt      everything printed
                                     <base>_desc-psychopy_log.txt     PsychoPy log

``beh.tsv`` has one row per trial (prime, target, condition, correct answer,
response, RT, trigger lines, onset times of mask/prime/target, frames used,
dropped frames). ``events.tsv`` has one row per trigger pulse sent, with
``onset = n/a``: it is filled from the trigger channels of the recording
during preprocessing (lab convention). The run number increments
automatically for the same participant and session.

After each acquisition
----------------------

::

   python sanity_check_masked_priming.py --con <recording.con> --events <..._events.tsv>

checks pulse counts per channel, the order of the pulses and the recorded
response delays against the logged reaction times, and writes a log next to
the .con file.

Files
-----

- ``main.py`` entry point, launcher, ``--validate`` self-test, hardware tests
- ``mp_config.py`` users, modes, timing, display, buttons, screen texts
- ``mp_experiment.py`` the frame loop
- ``mp_hardware.py`` DataPixx triggers (digital out / pixel mode), ResponsePixx, keyboard, auto-responder
- ``mp_data.py`` list loading and output writers
- ``sanity_check_masked_priming.py`` post-acquisition check
- ``users/<user>/`` stimulus lists
- ``legacy/`` the 2025 Builder implementation and its sanity check (kept for reference, not used)

Note on the lists: ``users/roberto/winter-priming_list3b.csv`` had its first
column spelled ``priime``; it was renamed to ``prime`` so the list loads.
