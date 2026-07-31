.. _photodiode_pipelines:

--------------------
Photodiode pipelines
--------------------

Tools for measuring, checking and correcting display and trigger latency on the
NYUAD KIT system, using photodiodes attached to the stimulus monitor and to the
projector screen inside the MSR.

The results these produced are written up in the lab documentation under
`SQUID-MEG > Display and trigger timing
<https://neurowaves-lab-documentation.readthedocs.io/en/latest/2-meg-kit-system/8-display-and-trigger-timing.html>`_
(source: ``docs/source/2-meg-kit-system/8-display-and-trigger-timing.rst``).
Read that first if you only want the numbers and what to do about them. This
page is about running the code.

The short version: **a trigger marks when PsychToolbox asked for a frame, not
when the participant saw it.** The gap is 4.4 ms for the stimulus monitor and
11.6 ms for the projector, and the projector's share of it is not stable.


Contents
--------

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - File
     - Purpose
   * - ``check_acquisition.py``
     - Pre-flight acceptance test. Run on a short test recording **before**
       committing to a full session. Catches clipping, threshold mismatch and
       wrong trial counts while they are still fixable.
   * - ``apply_photodiode_correction.py``
     - The one most people need. Moves MEG events from trigger time to real
       photon time, per trial if a photodiode was recorded, by a constant
       otherwise.
   * - ``analyse_setting1_picoscope.py``
     - Full characterisation of monitor versus projector from PicoScope ``.mat``
       exports. Handles AC and DC coupling, audits inter-file gaps, reports
       drift and glitch frames.
   * - ``analyse_setting2_meg.py``
     - Full characterisation of trigger versus display from a KIT ``.con`` file.
       Streams the file so the 1 GB recording never fully enters RAM.
   * - ``photodiode_common.py``
     - Shared edge detection, pairing, statistics and plotting. Both analysis
       scripts use identical definitions so their numbers are comparable.


Correcting your own data
------------------------

This is the part that matters for day-to-day analysis.

.. code-block:: python

   import mne
   from apply_photodiode_correction import correct_events, PROJECTOR_MS

   raw = mne.io.read_raw_kit('sub-01_task-xyz.con', preload=True)
   events = mne.find_events(raw, stim_channel='MISC 001')

   # Preferred: a photodiode was recorded alongside the data.
   # Corrects every trial individually, so drift and dropped frames cannot bias you.
   events, report = correct_events(events, raw, photodiode='MISC 010')

   # Fallback: no photodiode in this recording.
   # events, report = correct_events(events, raw, offset_ms=PROJECTOR_MS)

   epochs = mne.Epochs(raw, events, tmin=-0.2, tmax=0.8, baseline=(None, 0))

``correct_events`` prints a report and warns if the measured lag has a standard
deviation above 3 ms or drifts by more than 2 ms across the session. Both are
signs that something is wrong with the display or the photodiode channel, and
both were observed in the 27-07-2026 characterisation.

In measured mode, events with no matching photodiode transition are **dropped**
rather than left uncorrected, because mixing corrected and uncorrected events in
one ``Epochs`` object silently averages two different time bases.

.. warning::

   Both modes assume the photodiode channel is not clipped. If the plateau has
   collapsed onto a single ADC code then 50 percent of the observed range is not
   50 percent of the real signal, and the onsets are biased by several
   milliseconds. Run ``check_acquisition.py`` to confirm.


Before a recording session
--------------------------

.. code-block:: bash

   python check_acquisition.py test_run.con --expect-trials 20

A pass requires: nothing clipped, every square-wave channel reporting the same
pulse width as the command, and consistent edge counts. On the 27-07-2026 data
this correctly returns ``FAIL``, because the photodiode channels were clipped and
the projector channel reported 1013 ms for a 1000 ms command.


Reproducing the characterisation
--------------------------------

.. code-block:: bash

   # PicoScope, monitor versus projector
   python analyse_setting1_picoscope.py \
       --data-dir <path>/2_photodiodes_stimulus_computer/20260727-0002-dc_output \
       --tag setting1_dc

   # KIT .con, trigger versus display
   python analyse_setting2_meg.py \
       --con <path>/trigger_2_photodiodes/sub-photodiode_01.con \
       --tag setting2

Each writes a ``*_summary.txt``, a ``*_results.json``, a per-trial CSV and two
figures. The MEG script caches the extracted auxiliary channels to ``.npz`` on
first run, so reruns are fast.

Both scripts auto-detect the sampling rate, the coupling and whether the signal
is clipped, then choose an edge detector accordingly. For AC-coupled data they
switch to a derivative detector, because the exponential decay tail of an
AC-coupled step re-crosses any fixed amplitude threshold and inflates the event
count (1326 detected instead of 1000 on the first dataset).


Channel map, KIT system
-----------------------

The lab's channel numbers are raw 0-indexed KIT channels, which map directly to
MNE indices. Names below are what ``mne.io.read_raw_kit`` produces.

.. list-table::
   :header-rows: 1
   :widths: 18 18 64

   * - Lab number
     - MNE name
     - Signal
   * - 224
     - ``MISC 001``
     - PsychToolbox trigger via DataPixx pixel mode
   * - 232
     - ``MISC 009``
     - Photodiode on the stimulus monitor
   * - 233
     - ``MISC 010``
     - Photodiode on the projector screen inside the MSR

.. note::

   Channel 229 (``MISC 006``) also carries a full-amplitude pulse, fired once per
   run by the ``[0 16 0]`` write at the start-flash block of the experiment
   script. It is not a trial trigger. There is separately about 2 mV of real
   crosstalk on that channel, which is 0.08 percent of a logic level and can be
   ignored.


Requirements
------------

``numpy``, ``scipy``, ``matplotlib``, and ``mne`` for the ``.con`` reader. All
are in the repository ``environment.yml``.
