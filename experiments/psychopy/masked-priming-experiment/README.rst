Masked Priming English (PsychoPy, KIT MEG)
==========================================

Masked priming lexical decision task for the KIT MEG system, written as a
plain PsychoPy script (no Builder). Two projects share the code and differ
only by their entry in ``mp_config.PROJECTS``: stimulus lists, prime duration,
keyboard keys and default break schedule. A project is referred to by its
short name (``spp``, ``plp``) everywhere: ``--project``, the lists folder, the
list files and the output folder. Documentation page:
``docs/source/4-meg-experiments-gallery/experiments/psychopy/masked-priming-english.rst``.

.. list-table::
   :header-rows: 1
   :widths: 22 39 39

   * -
     - Prime Lexicality Project (``plp``)
     - Stem Priming Project (``spp``)
   * - Led by
     - Crystal Jemy
     - Roberto Petrosino
   * - Lists
     - every ``projects/plp/plp_list*.csv``
     - every ``projects/spp/spp_list*.csv``
   * - Trials per list
     - 80
     - 512
   * - Conditions
     - identity, decomposition_w, decomposition_pw, control
     - identity, transparent, opaque, orthographic, ortho_syll, ortho_nsyll,
       semantic, ww_fillers, nw_fillers; primetype related / unrelated
   * - Practice
     - ``plp_practice.csv`` (12 trials)
     - ``spp_practice.csv`` (10 trials)
   * - Prime duration
     - 50 ms (6 frames at 120 Hz)
     - 33.3 ms (4 frames at 120 Hz)
   * - Breaks (default)
     - every 20 trials
     - every 64 trials
   * - Keyboard keys
     - J = word, F = non-word
     - J = word, F = non-word

The practice files are placeholders derived from the 2025 practice lists
(keys converted to the current J/F scheme); replace them with the real ones
when available. The 2025 lists (``LIST01a..04e``, ``winter-priming_*``) are
kept in ``legacy/lists-2025/`` and are not used.

Trial timeline
--------------

::

   ITI blank 0.9-1.5 s | ###### 500 ms | prime | TARGET until response, max 2.5 s | ...
                                        ^ pulse 224                ^ pulse 225, photodiode patch white
                                                                              ^ pulse 226 on the first flip after the press

Durations are rounded to whole frames of the refresh rate measured at
start-up (the PROPixx runs at 120 Hz; production warns when it measures
something else). Every frame count actually used is printed and saved in the
``beh.json`` / snapshot files. The target stays on screen until the response
or 2.5 s; a trial without response is logged with ``response = n/a``.

Trigger protocol
----------------

Three single-line pulses per trial, as agreed on the docs page (26 October
2026 version): the condition of a trial is **not** coded in the pulses, it is
merged offline from ``beh.tsv`` / ``events.tsv`` by trial index. Pulses are one
frame long, sent through the DataPixx digital output (``DPxSetDoutValue``
registered with ``win.callOnFlip``, so the register changes right after the
vertical blank). Pixel mode is available too (``trigger_method='pixel'`` in
a mode). Practice trials send no pulses. Lines are set in
``mp_config.EVENT_LINES``:

========== ===== ========== ==============================================
Event      Line  MNE        When
========== ===== ========== ==============================================
prime      224   MISC 001   first frame of the prime
target     225   MISC 002   first frame of the TARGET (photodiode patch on)
response   226   MISC 003   first flip after a word / non-word button press
========== ===== ========== ==============================================

Two pulses are never on adjacent frames; a response pulse that would collide
with another pulse is moved to the next free frame and the delay is logged
(``delay_frames`` in ``events.tsv``; 0 for prime and target onsets).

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
see ``experiments/psychopy/general/install_pypixxlib.cmd``)::

   cd experiments/psychopy/masked-priming-experiment
   python main.py                 # launcher
   python main.py --validate      # check the configuration and every list (no window)
   python validate_lists.py       # check one list, look at its summary and approve it

The launcher has two dialogs: **step 1** action (run / test buttons / test
triggers / screen info), project and mode; **step 2** participant, session, run,
list (the list files found in that project's folder; the entry says when a list
is not validated), prime duration, break schedule, number of trials, screen
index and seed. Without dialogs::

   python main.py --no-gui --project plp --list 1 --participant 07
   python main.py --no-gui --project spp --list 2 --participant 03 --mode keyboard --break-every 64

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

Adding or removing a list
-------------------------

Lists are not registered anywhere: the launcher offers every file of the
project's folder that fits the project's ``list_file`` pattern
(``projects/plp/plp_list5.csv`` is list ``5`` of ``plp``). The part
of the name that replaces ``{list}`` may contain letters, digits, ``_`` and
``-``; other files (``..._list1 - Copy.csv``) are ignored.

1. Copy the CSV into ``projects/<project>/`` with the right name and the same
   column headers as the other lists of that project (to remove a list, remove
   the file).
2. Run ``python validate_lists.py``, pick the project and the list, read the
   summary (number of trials, word / non-word split, trials per condition) and
   approve it. The approval is written to ``projects/<project>/validation.json``
   with a fingerprint of the list; commit that file together with the list.
   ``python validate_lists.py --status`` prints every list and its status.

What ``main.py`` does with this before a run:

- A problem that would break the run stops it, in every mode: column missing,
  correct answer not understood or empty, empty prime or target, no trial (in
  the chosen list or in the practice file). Lists that are not being run are
  not looked at, so an unfinished CSV in the folder does not block anything.
- A list that was never approved, or that was edited after its approval,
  gives a warning: a dialog to confirm in production mode, a console line in
  the test modes and with ``--no-gui``. Editing a list (or changing the
  ``columns`` / ``keys`` of the project) always means validating it again; line
  endings and the order of the columns do not count as a change.

The snapshot of every run stores the fingerprint and the validation status of
the list that was shown (``list_info``).

Before a real session
---------------------

- ``python main.py --validate`` passes.
- The list to run is validated (``python validate_lists.py --status``).
- The Vpixx boxes are on; ``python main.py --test-buttons`` shows GREEN and
  RED of the right box as ``word`` / ``nonword``.
- MEG160 open: ``python main.py --test-triggers`` pulses 224..231 in turn.
- ``python main.py --screen-info`` reports the projector screen at 120 Hz;
  set ``DISPLAY['screen']`` accordingly.
- The participant is told GREEN = word, RED = non-word (the screens say so).

Output
------

BIDS-like layout under ``data/<project>/`` (mirrors the lab's Psychtoolbox tasks)::

   sub-<ID>/ses-<SS>/beh/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_beh.tsv (+ .json)
   sub-<ID>/ses-<SS>/meg/sub-<ID>_ses-<SS>_task-maskedpriming_run-<RR>_events.tsv (+ .json)
   sourcedata/sub-<ID>/ses-<SS>/beh/<base>_desc-snapshot_beh.json   configuration + summary
                                     <base>_desc-console_log.txt      everything printed
                                     <base>_desc-psychopy_log.txt     PsychoPy log

``beh.tsv`` has one row per trial (prime, target, condition and the other
list columns, correct answer, response, RT, onset times of mask/prime/target,
frames used, dropped frames). ``events.tsv`` has one row per trigger pulse
sent (prime, target, response_word / response_nonword) with the trial index,
condition, prime and target of that trial, and ``onset = n/a``: it is filled
from the trigger channels of the recording during preprocessing (lab
convention). The run number increments automatically for the same
participant and session.

After each acquisition
----------------------

::

   python sanity_check_masked_priming.py --con <recording.con> --events <..._events.tsv>

checks pulse counts per channel, the order of the pulses, the prime-to-target
intervals and the recorded response delays against the logged reaction
times, and writes a log next to the .con file.

Files
-----

- ``main.py`` entry point, launcher, ``--validate`` self-test, hardware tests
- ``mp_config.py`` projects, event lines, modes, timing, display, buttons, screen texts
- ``mp_experiment.py`` the frame loop
- ``mp_hardware.py`` DataPixx triggers (digital out / pixel mode), ResponsePixx, keyboard, auto-responder
- ``mp_data.py`` list detection, checks and loading, approval records, output writers
- ``validate_lists.py`` check a list, show its summary, store the approval
- ``sanity_check_masked_priming.py`` post-acquisition check
- ``projects/<project>/`` stimulus lists and ``validation.json`` (their approvals)
- ``legacy/`` the 2025 Builder implementation, its sanity check and lists, and the 2017
  keyboard script (``winter-priming``); kept for reference, not used

Notes on the lists
------------------

- ``plp_list*.csv``: the 20 ``decomposition_pw`` trials have
  ``LEXICALITY = PW`` and ``COR_ANS = F`` although their targets are words
  (``pilly -> PILL``); the lists contain no other non-word targets. The
  experiment uses ``COR_ANS`` as given; check with the project lead before scoring.
- ``spp_list*.csv``: 512 trials, roughly 30 min with the
  default breaks every 64 trials (7 breaks).
