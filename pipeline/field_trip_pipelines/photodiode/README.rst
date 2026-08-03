========================================
Photodiode timing pipeline (FieldTrip)
========================================

.. contents::
   :local:
   :depth: 2

Purpose
-------

MATLAB / FieldTrip version of the photodiode trigger-to-display lag analysis. It
reproduces the MNE pipeline numbers from the raw ``.con`` files, as an independent
reader and codebase. Analysis is **rise-only**.

A plotted walk-through is in the rendered `FieldTrip photodiode pipeline notebook
<https://neurowaves-lab-documentation.readthedocs.io/en/latest/6-meg-pipeline-gallery/notebooks/fieldtrip/fieldtrip_kit_photodiode_pipeline.html>`_.

Results
-------

.. list-table::
   :header-rows: 1
   :widths: 46 18 18

   * - Lag (rising edge)
     - Value
     - SD
   * - trigger 224 → stimulus monitor
     - **+2.05 ms**
     - 0.21
   * - trigger 224 → projector
     - **+8.36 ms**
     - 0.48
   * - stimulus monitor → projector
     - **+6.31 ms**
     - —

Identical to the MNE pipeline to the last digit.

Reading the channels
--------------------

FieldTrip is 1-indexed, so KIT channel *k* is ``chanindx = k+1`` (trigger
224 → 225, HIGH-sens 232 → 233, LOW-sens 233 → 234). The script does **not** rely
on this: it identifies the trigger (~2.6 V) and the two photodiodes (~5 V) **by
signal content**, so the offset cannot cause a mix-up.

Files
-----

.. list-table::
   :header-rows: 1
   :widths: 34 66

   * - File
     - Purpose
   * - ``photodiode_analysis.m``
     - read both ``.con`` via FieldTrip, rise-only detection, lags, figure, results
   * - ``results/``
     - ``results_matlab.txt``, ``results_matlab.mat``, ``fig_matlab_onsets.png``

How to run
----------

.. code-block:: matlab

   % FieldTrip on the path; both .con files in the current folder
   photodiode_analysis          % writes results/ and fig_matlab_onsets.png
