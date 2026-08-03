==================================
Photodiode timing pipeline (MNE)
==================================

.. contents::
   :local:
   :depth: 2

Purpose
-------

Measure, on the KIT system, the delay between the MEG trigger and the moment a
visual stimulus is actually displayed on the stimulus-computer monitor and on the
PROPixx projector in the MSR. The projector is the ground truth for *when the
participant sees the stimulus*, so its lag is the correction to apply to MEG
events before epoching.

The experiment that produced the data is described on the `Photodiode experiment
page <https://neurowaves-lab-documentation.readthedocs.io/en/latest/4-meg-experiments-gallery/experiments/psychtoolbox/photodiode.html>`_.
A step-by-step, plotted walk-through is in the rendered `MNE photodiode pipeline
notebook <https://neurowaves-lab-documentation.readthedocs.io/en/latest/6-meg-pipeline-gallery/notebooks/mne/mne_kit_photodiode_pipeline.html>`_.

Results
-------

Rising-edge lags, low-sensitivity photodiode channel, 1000 trials each.

.. list-table::
   :header-rows: 1
   :widths: 46 18 18 18

   * - Lag (rising edge)
     - Value
     - SD
     - n
   * - trigger 224 → stimulus monitor
     - **+2.05 ms**
     - 0.21
     - 1000
   * - trigger 224 → projector
     - **+8.36 ms**
     - 0.48
     - 1000
   * - stimulus monitor → projector
     - **+6.31 ms**
     - —
     - 1000

Both onsets are stable across the session and essentially jitter-free (the
sub-millisecond SDs are 1 kHz sampling quantisation), so a **constant** correction
of **+8.36 ms** locks MEG events to stimulus visibility.

Method, in brief
----------------

The photodiode box has a LOW- and a HIGH-sensitivity channel wired to fixed MEG
channels; the two photodiode heads are **swapped** between the screens across the
two recordings, so the clean LOW-sensitivity channel measures both screens. The
HIGH-sensitivity channel resolves sub-frame flicker (the DLP pulse train, the LCD
backlight structure) and is reported only for comparison. Analysis is
**rise-only**. See the notebook for the full narrative and figures.

Channel map
^^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :widths: 16 22 31 31

   * - MEG ch
     - Sensitivity
     - ``sub-photodiode_01``
     - ``sub-photodiode_02``
   * - 224 (``MISC 001``)
     - — (trigger)
     - trigger
     - trigger
   * - 232 (``MISC 009``)
     - HIGH
     - stimulus monitor
     - projector
   * - 233 (``MISC 010``)
     - LOW
     - projector
     - stimulus monitor

Files
-----

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - File
     - Purpose
   * - ``extract_channels.py``
     - stream both ``.con`` files, cache channels 224/232/233 to ``aux_0*.npz``
   * - ``photodiode_lib.py``
     - rise-only edge detection (incl. DLP pulse-train envelope), pairing, stats
   * - ``analyse_photodiode.py``
     - compute all lags, write ``results/`` summary, JSON, per-trial CSV, figures
   * - ``apply_correction.py``
     - shift MEG trigger events to projector time for epoching
   * - ``results/``
     - ``results_summary.txt``, ``results.json``, ``per_trial_lags.csv`` and figures

How to run
----------

.. code-block:: bash

   set MEG_DATA=C:\Users\<user>\Box\MEG\Data       # folder holding photo-diode\*.con
   python extract_channels.py                      # once, caches aux_0*.npz
   python analyse_photodiode.py --from-npz          # writes results/ and figures

Applying the correction in your own pipeline:

.. code-block:: python

   import mne
   from apply_correction import correct_events, PROJECTOR_MS   # 8.36 ms

   raw = mne.io.read_raw_kit("sub-XX_task.con", preload=True)
   events = mne.find_events(raw, stim_channel="MISC 001")       # trigger 224
   events = correct_events(events, raw.info["sfreq"], PROJECTOR_MS)
   epochs = mne.Epochs(raw, events, tmin=-0.2, tmax=0.8, baseline=(None, 0))

Earlier exploratory scripts
---------------------------

The PicoScope and first-MEG exploration (AC/DC coupling, clipping checks) that
preceded this definitive measurement is kept here for reference:
``analyse_setting1_picoscope.py``, ``analyse_setting2_meg.py``,
``check_acquisition.py``, ``photodiode_common.py``,
``apply_photodiode_correction.py``. The canonical result is the
swapped-sensitivity analysis above.
