.. _systems_dashboard:

----------
Dashboards
----------

The dashboards on this page monitor two different things:

- the **operational status** of the MEG systems (QD Helium recovery, MEG-KIT,
  MEG-OPM and the Vpixx devices), maintained by the lab team;
- the **data quality** of the empty-room recordings, computed automatically
  from the raw data.

The data quality dashboards refresh automatically every day at 09:00 UAE time
(05:00 UTC), and the website itself rebuilds at 10:00 UAE time, so new results
appear at most one hour after they are computed. The system status tables are
updated by the team as incidents happen, typically weekly.

System status dashboards
========================

**How to read these tables:** each row is one subsystem. A green pill with a
check mark means the subsystem was operational that week; a red pill with a
cross means it was not (an incident, a fault or scheduled downtime). The
summary line counts the active subsystems, and the week selector on the right
lets you look back at previous weeks to locate when an incident started.

QD Helium Recovery Dashboard
----------------------------

.. raw:: html

    <iframe src="../_static/1-systems-dashboard/plotly_dashboard_qd_helium_system_status.html" style="border:none; width:100%; height:360px; overflow:hidden;" scrolling="no" onload="try{this.style.height=(this.contentDocument.body.scrollHeight+8)+'px';}catch(e){}"></iframe>

MEG-KIT system status dashboard
-------------------------------

.. raw:: html

    <iframe src="../_static/1-systems-dashboard/plotly_dashboard_kit_system_status.html" style="border:none; width:100%; height:360px; overflow:hidden;" scrolling="no" onload="try{this.style.height=(this.contentDocument.body.scrollHeight+8)+'px';}catch(e){}"></iframe>

MEG-OPM system status dashboard
-------------------------------

.. raw:: html

    <iframe src="../_static/1-systems-dashboard/plotly_dashboard_opm_system_status.html" style="border:none; width:100%; height:360px; overflow:hidden;" scrolling="no" onload="try{this.style.height=(this.contentDocument.body.scrollHeight+8)+'px';}catch(e){}"></iframe>

Vpixx devices system status dashboard
-------------------------------------

.. raw:: html

    <iframe src="../_static/1-systems-dashboard/plotly_dashboard_vpixx_system_status.html" style="border:none; width:100%; height:360px; overflow:hidden;" scrolling="no" onload="try{this.style.height=(this.contentDocument.body.scrollHeight+8)+'px';}catch(e){}"></iframe>


Data Quality Dashboards
=======================

An MEG signal is a measurement of a very small magnetic field, in the order of
100 fT, where femtotesla :math:`1fT = 10^{-15} T` and picotesla
:math:`1pT = 10^{-12} T`. EEG scalp signals are about 50 to 100
:math:`\mu\text{V}`. Because the signals of interest are this small, the noise
level of the empty magnetically shielded room is the baseline that decides how
well brain activity can be measured. These dashboards track that baseline over
time.

.. note::

   The empty-room recordings are processed automatically every day at 09:00 UAE
   time by the ``Empty-room Data Quality Dashboard`` GitHub Action; the website
   rebuilds one hour later. If a plot looks stale, check that workflow's last
   run in the repository's Actions tab.

Data Quality metrics
--------------------

The metrics, defined in the table below, serve as the basis to assess the
quality of empty-room data acquired from either the MEG-KIT or MEG-OPM system.
The SNR (Signal to Noise Ratio) of an experiment can be qualitatively
evaluated from these metrics: poor values can point to a new unidentified
recurrent noise source, a defect in the equipment, or a one-off event. Poor
noise conditions translate into experiments needing more trials, or heavier
artifact removal during analysis.

.. csv-table:: Noise Metrics Table
   :file: ../data/data-quality-dashboards/noise_metrics.csv
   :header-rows: 1

KIT Data Quality Dashboard
--------------------------

This dashboard monitors the quality of the data generated from the KIT-MEG
system. Empty room data is recorded from the KIT system regularly. The dataset
on NYU Box is BIDS valid, so each recording lives under
``sub-emptyroom/ses-YYYYMMDD/meg/`` and is identified by the BIDS ``acq-kit``
entity. For every recording the metrics described above are computed per
sensor and summarised across sensors.

Latest recordings
~~~~~~~~~~~~~~~~~

**How to read this table:** one row per recording, most recent first.
The table shows the latest recordings; expand the dropdown below it for the
complete history.

- **Status** compares the recording against the provisional thresholds: it is
  green (within thresholds) when the median sensor RMS is at or below 1000 fT
  **and** the median noise floor is at or below 30 fT per sqrt(Hz); it is red
  (above thresholds) otherwise. A red row means the room was noisier than the
  acceptance level at that time, so check the topography and spectrum below to
  find out why.
- **RMS Median (fT)** is the median over sensors of each sensor's root mean
  square amplitude in the analysis window: the overall noise magnitude.
- **Noise Floor Median (fT/sqrtHz)** is the median over sensors of the power
  spectral density in the 5 to 7 Hz band: the broadband floor, away from mains
  and drift.
- **Line Noise Median (fT)** is the median amplitude at 50 Hz, the UAE mains
  frequency: how much electrical interference leaks into the room.
- **Run** distinguishes multiple recordings made in the same session.
- **Details** is a free text field the team can fill to explain a result (for
  example, construction work that day).

.. csv-table:: Most recent KIT recordings
   :file: ../data/data-quality-dashboards/kit-empty-room-metrics-recent.csv
   :header-rows: 1

.. dropdown:: Full recording history (most recent first)

    .. csv-table:: KIT empty-room metrics per recording
       :file: ../data/data-quality-dashboards/kit-empty-room-metrics-display.csv
       :header-rows: 1

Sensor noise topography
~~~~~~~~~~~~~~~~~~~~~~~

**How to read these maps:** each disc shows the per sensor RMS noise of one
recording, projected onto the KIT sensor layout viewed from above (nose at the
top). A localised bright spot points to a noisy or faulty individual sensor; a
whole map shifting to brighter colours points to a noisy session.

.. warning::

   Each map has its **own colour scale**. Always read the colourbar maximum
   before comparing two maps: a map that looks uniformly dark but whose scale
   tops at 30000 fT is far noisier than a bright-looking map whose scale tops
   at 1500 fT.

.. image:: ../_static/2-data-quality-dashboards/kit_topomap_recent.png
   :width: 100%
   :alt: KIT per sensor RMS noise topography for recent sessions

The map below is the interactive version of the same recent recordings. Pick a
recording in the dropdown, then hover any sensor dot to read the sensor name
(for example ``MEG 041``) together with its RMS, noise floor and 50 Hz line
noise. Use it to identify exactly which sensor causes a hotspot seen in the
static maps above.

.. raw:: html

    <iframe src="../_static/2-data-quality-dashboards/kit_topomap_interactive.html" width="100%" height="620px" frameborder="0"></iframe>

Noise per sensor across sessions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**How to read this heatmap:** rows are sensors, columns are sessions, colour is
RMS noise. A bright **horizontal** band identifies a sensor that is
consistently noisy across sessions (a sensor problem: it should be flagged to
the MEG team). A bright **vertical** band identifies a single noisy session
(an environment problem that day). Hover any cell for the exact sensor,
session and value.

.. raw:: html

    <iframe src="../_static/2-data-quality-dashboards/kit_sensor_heatmap.html" width="100%" height="820px" frameborder="0"></iframe>

Amplitude spectrum
~~~~~~~~~~~~~~~~~~

**How to read the spectrum:** the median amplitude across sensors of the most
recent recording, per frequency. Expect a smooth floor with a rise at low
frequencies (slow drifts, breathing of the building) and a sharp peak at 50 Hz
with harmonics at 100 and 150 Hz (mains interference). New peaks at other
frequencies usually identify a specific device switched on near the MSR;
noting the frequency is the fastest way to track down the culprit.

.. dropdown:: KIT amplitude spectrum (most recent session)

    .. raw:: html

        <iframe src="../_static/2-data-quality-dashboards/kit_fft_plot.html" width="100%" height="600px" frameborder="0"></iframe>

Metrics over time
~~~~~~~~~~~~~~~~~

**How to read the time series:** each point is one recording, so these plots
show the trend of the room's noise across months. A single outlier usually has
a one-off explanation (check the Details column of the table above); a
sustained upward drift is the signal to investigate the room, the electronics
or the helium system before experiments degrade.

.. dropdown:: KIT median sensor RMS over time

    .. raw:: html

        <iframe src="../_static/2-data-quality-dashboards/kit_rms_plot.html" width="100%" height="600px" frameborder="0"></iframe>

.. dropdown:: KIT median noise floor over time

    .. raw:: html

        <iframe src="../_static/2-data-quality-dashboards/kit_noisefloor_plot.html" width="100%" height="600px" frameborder="0"></iframe>

.. dropdown:: KIT line noise (50 Hz) over time

    .. raw:: html

        <iframe src="../_static/2-data-quality-dashboards/kit_linenoise_plot.html" width="100%" height="600px" frameborder="0"></iframe>

.. dropdown:: KIT average, variance and maximum over time (legacy metrics)

    These three raw statistics of the signal are kept for continuity with the
    original dashboards; the RMS, noise floor and line noise metrics above are
    the ones used for the acceptance thresholds.

    .. raw:: html

        <iframe src="../_static/2-data-quality-dashboards/kit_average_plot.html" width="100%" height="500px" frameborder="0"></iframe>
        <iframe src="../_static/2-data-quality-dashboards/kit_variance_plot.html" width="100%" height="500px" frameborder="0"></iframe>
        <iframe src="../_static/2-data-quality-dashboards/kit_max_plot.html" width="100%" height="500px" frameborder="0"></iframe>


Perspectives on Data Quality dashboards
---------------------------------------

Implemented:

- Per sensor metrics with sensor topography maps and a sensor by session heatmap, so faulty sensors and channel based issues are now visible.
- Incremental tracking: a recording already present in the metrics CSV is skipped, so files are not redownloaded or recomputed unless a force flag is set.
- The metrics CSV is updated per recording as each file is processed, not only at the end.
- The analysis window is cropped to bound memory use.
- Generation runs in a dedicated GitHub Action that commits the artifacts, rather than during the docs build.

Still open:

- Check the lab manual to refine the metrics and thresholds (the current thresholds are provisional starting points).
- Whiten the data to compute a noise covariance and a whitened noise figure.
- Trigger the dashboard refresh on dataset changes (a file added on Box) rather than only on a daily schedule.
- Populate the OPM data quality dashboard (a single OPM empty-room recording exists on Box so far).
- The OPM interactive topomap appears automatically once the next OPM recording is processed (it needs the stored sensor positions file; KIT already works today through its builtin layout).


Dashboard Generation Developer Guide
====================================

*Overview*

The empty-room data quality dashboards are generated from the BIDS empty-room
dataset hosted on NYU Box. The scripts live under
``docs/source/scripts/dashboard-generating-scripts`` and are run by the
``Empty-room Data Quality Dashboard`` GitHub Action
(``.github/workflows/empty-room-dashboard.yml``) every day at 05:00 UTC. The
Action downloads any recording not yet present in the metrics CSV, computes
the metrics, regenerates the figures and commits the resulting CSV, HTML and
PNG files back to ``main`` (the commit carries ``[skip ci]``; the daily docs
deploy at 06:00 UTC publishes the refreshed files to the website). The docs
build itself never talks to Box, so a Box or network problem can never break
the website build.

The stack being used comprises:

- data source: NYU Box (BIDS empty-room dataset)
- compute: MNE, NumPy, SciPy, pandas
- figures: Plotly (interactive HTML) and Matplotlib (sensor-topography PNG)
- automation: GitHub Actions
- rendering: Sphinx, deployed to Cloudflare Pages (public and internal sites)

The scripts are:

- ``config.py``
    - all paths, Box folder identifiers, the per system definitions (acq entity, file extension,
      thresholds, output CSV paths) and the analysis parameters (window, PSD settings, line frequency).
    - paths are anchored to the file location, so the scripts run the same from the repository root,
      from ``docs/source`` or from the Action.

- ``utilities.py``
    - authenticates to Box from a single JWT settings JSON (``BOX_CLIENT_SDK_CONFIG``);
    - resolves the empty-room dataset folder (see Authentication below), walks it recursively
      (``sub-emptyroom/ses-*/meg``) and classifies recordings by the BIDS ``acq`` entity
      (``acq-kit`` gives ``.con``, ``acq-opm`` gives ``.fif``); derivatives carrying a
      ``proc-`` entity are skipped so raw room noise is tracked consistently;
    - computes per sensor RMS, PSD noise floor and line-noise, plus the summary average, variance and
      maximum, and writes the per recording and per sensor CSVs;
    - renders the sensor-topography maps (the per recording PNGs, the recent-sessions grid and an
      interactive hover version with a session dropdown, built from the per channel CSV plus the
      stored sensor positions), the sensor by session heatmap, the amplitude spectrum and the
      metric time-series figures. Sensor positions are written to ``<system>-sensor-positions.csv``
      whenever a recording is processed, so the interactive map can also be rebuilt by runs that
      download nothing new; for KIT the builtin ``KIT-AD`` layout serves as fallback until that
      file exists.

- ``update_data_quality_dashboards.py``
    - the entry point. Run it with no arguments for a Box run, or with ``--local-dir`` to process a
      local BIDS tree for testing (no Box credentials needed). ``--systems kit,opm`` selects systems.

- ``generate_system_status_dashboards.py``
    - builds the system status cards (KIT, OPM, QD helium, Vpixx) from the status CSVs under
      ``docs/source/data/system-status-dashboards``. The output is small self-contained HTML
      with no Plotly dependency; edit the CSVs to record a new week.

*Authentication and configuration*

In CI the credentials come from repository Actions secrets:

- ``BOX_CLIENT_SDK_CONFIG``: the complete Box JWT app settings JSON, including the
  ``appAuth`` private key block (a JSON downloaded at keypair generation time; a
  later re-download from the Box console has an empty ``appAuth`` and will not work).
- ``BOX_EMPTYROOM_FOLDER_ID`` (recommended): the folder ID of the dataset root that
  contains ``sub-emptyroom``, taken from the folder's URL in the Box web app.
- ``BOX_MEG_DATA_PARENT_FOLDER_ID``: fallback starting point. When the direct ID is
  not set, the resolver walks ``Data/empty-room`` from this parent, then tries
  ``empty-room`` directly, then ``MEG/Data/empty-room``, and finally accepts the
  parent itself if it already contains the BIDS subject folders.
- ``DASHBOARD_PUSH_TOKEN``: an administrator personal access token used by the
  workflow to push the refreshed artifacts to the protected ``main`` branch.

For a manual run, place the same JWT JSON in ``box_config.json`` next to the
scripts (this file is git-ignored and must never be committed).

.. code-block:: python

   import json, os
   from boxsdk import Client, JWTAuth

   settings = json.loads(os.environ["BOX_CLIENT_SDK_CONFIG"])
   client = Client(JWTAuth.from_settings_dictionary(settings))

*Running locally*

.. code-block:: bash

   pip install "boxsdk[jwt]" mne plotly pandas numpy scipy matplotlib

   cd docs/source/scripts/dashboard-generating-scripts

   # Offline test against a local BIDS tree (no Box needed):
   python update_data_quality_dashboards.py --local-dir /path/to/empty-room --systems kit

   # Full Box run (requires BOX_CLIENT_SDK_CONFIG):
   python update_data_quality_dashboards.py --systems kit,opm

*Outputs*

- ``docs/source/data/data-quality-dashboards/<system>-empty-room-metrics.csv`` : one row per recording.
- ``docs/source/data/data-quality-dashboards/<system>-per-channel-metrics.csv`` : one row per sensor per recording.
- ``docs/source/data/data-quality-dashboards/<system>-empty-room-metrics-display.csv`` : trimmed table rendered on this page.
- ``docs/source/_static/2-data-quality-dashboards/<system>_*.html`` : interactive figures.
- ``docs/source/_static/2-data-quality-dashboards/<system>_topomap_recent.png`` : sensor-topography maps.

*Adding or changing a metric*

Add the computation in ``compute_metrics`` in ``utilities.py``, add the column to ``METRIC_COLUMNS`` (and
to ``DISPLAY_COLUMNS`` if it should appear in the table), document it in
``docs/source/data/data-quality-dashboards/noise_metrics.csv``, and add a figure builder if a plot is wanted.
