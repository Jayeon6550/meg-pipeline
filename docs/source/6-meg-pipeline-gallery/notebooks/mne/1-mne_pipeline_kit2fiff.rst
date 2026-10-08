---------------------------------
Stage 2: KIT ``.con`` to ``.fif``
---------------------------------

Author: Hadi Zaatiti <hadi.zaatiti@nyu.edu>

What & why
----------

Stage 2 of the KIT general pipeline converts NYUAD-KIT ``.con`` recordings into
MNE ``.fif`` files while **preserving every BIDS entity** in the output
filename, pairing the **head-position marker** (``.mrk``) files
deterministically, attaching the laser **head shape** and **digitizer points**,
and recording the provenance of each conversion under BIDS ``derivatives/``.

Two implementations share the same config and output schema:

- ``2-kit_con_to_fif.py``: **automatic** mode. Reads KIT data with MNE,
  optimises the marker-based coregistration in code and saves the FIF without
  user interaction. Supports subject-level parallelism (``kit2fiff.n_jobs``).
- ``2-kit_con_to_fif_manual.py``: **manual** mode. Opens the KIT-to-FIFF GUI
  (``mne-kit-gui`` 2.x) once per recording, preloaded with the resolved
  files, so you can inspect the alignment and press **Save FIFF...**.

Which one runs is selected in the YAML:

.. code-block:: yaml

   kit2fiff:
     coreg:
       mode: manual      # or automatic

``2-kit_con_to_fif.py`` dispatches to the manual script when the mode is
``manual``, so the same command works in both cases. Manual mode is serial and
ignores ``n_jobs``.

Run this stage after BIDS-structuring the dataset (see :ref:`data_naming`) and
before every other MEG stage; stages 2-a to 7 read the FIFs it produces.

What you need to provide
------------------------

A BIDS-organised KIT dataset under ``<MEG_DATA>/<project.name>/`` containing,
per subject (and optionally per session):

.. code-block:: text

   sub-<id>/[ses-<id>/]meg/
     sub-<id>[_ses-<id>]_task-<task>[_acq-...][_run-<n>][_split-<n>][_proc-<label>]_meg.con
     sub-<id>[_ses-<id>]_task-<task>_acq-<n>_space-ALS_markers.mrk      (two or more)
     sub-<id>[_ses-<id>]_acq-head_headshape.txt                          (laser head surface)
     sub-<id>[_ses-<id>]_acq-points_headshape.txt                        (laser stylus points)

Rules applied by the script:

- **MRK pairing**: CONs are ordered by (``run``, ``split``), MRKs by ``acq``.
  With *n* CONs and *n+1* MRKs, CON *i* uses MRK *i* (before) and MRK *i+1*
  (after). Any other count is paired best-effort and flagged with a warning in
  the summary (for example CON *i* uses only the last MRK). A CON with no MRK
  is skipped.
- **Head shape / points**: resolved per subject and session, never filtered by
  task or run. A session-level file wins; otherwise a subject-level file is
  used. Another session's digitisation is never borrowed. If several
  candidates match, the run fails with an "Ambiguous digitizer files" error.
- **Edited points**: the stylus points file is rewritten once per scope as
  ``*_edited.txt`` (last three columns dropped) and reused for every CON of that
  subject/session.

Configuration file
------------------

Every stage reads one YAML config given with ``-c`` / ``--config``. Without the
option the template ``pipeline_config_files/config_template.yml`` is used. The
keys used by stage 2:

.. code-block:: yaml

   project:
     name: "kidlang"
     root_env: "MEG_DATA"        # or root_override: "D:/MEG_Data"

   subjects:
     include: []                 # [] = all subjects
     exclude: []

   bids_selection:               # optional include filters (empty = all)
     sessions: []
     tasks: []
     runs: []
     splits: []
     processings: []             # [null] = no proc entity; [CALMnoisereduction] = CALM only
     exclude: {}                 # e.g. {processings: [CALMnoisereduction]}

   kit2fiff:
     stim: ">"                   # '>' little-endian, '<' big-endian, or explicit channel list
     slope: "+"                  # '+' peak (0 to 5 V), '-' trough (5 to 0 V)
     stimthresh: 1.0
     stim_code: "binary"         # or 'channel'
     n_jobs: 1                   # automatic mode only; -1 = all CPUs, -2 = all but one
     coreg:
       mode: manual              # automatic | manual
       min_improvement_abs_mm: 2.0
       min_improvement_rel: 0.5

The ``stim`` / ``slope`` / ``stimthresh`` / ``stim_code`` values are passed to
``mne.io.read_raw_kit``; set ``slope`` according to the polarity of the
trigger pulses sent by the experiment-control software (``"+"`` for 0 to 5 V
peaks, ``"-"`` for 5 to 0 V troughs; the KidLang config uses ``"+"``). Check
the stim plots of stage 5 or the GUI's "Find Events" if unsure.

Automatic coregistration drop policy
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

In automatic mode the five HPI coil positions from the MRK files are fitted to
the digitised coil positions. The script also tries a fit with each single
coil dropped. The drop-one fit replaces the all-coils fit **only when both**
thresholds are exceeded: the RMS must improve by at least
``min_improvement_abs_mm`` millimetres **and** by at least
``min_improvement_rel`` as a fraction. This prevents discarding a good coil on
an already clean fit, since removing a point always lowers the RMS.

How to run
----------

From the repository root, with the ``neurowaves`` environment activated (see
the environment setup page):

.. code-block:: bash

   python -m pipeline.mne_pipelines.kit_general_pipelines.2-kit_con_to_fif \
       -c pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml

Options:

- ``--overwrite``: reconvert recordings whose FIF already exists. Existing
  outputs are otherwise skipped (automatic mode records them as skipped;
  manual mode does not reopen the GUI for them).

Manual mode in practice
^^^^^^^^^^^^^^^^^^^^^^^

1. One GUI window opens per recording, preloaded with the CON, the paired MRKs,
   the head shape and the edited points. The output path is pre-filled.
2. Rotate the head in the 3-D view, check that the markers sit where expected,
   adjust the marker selection if needed, then press **Save FIFF...** and
   accept the pre-filled path. You can change the selection and save to the
   same path again before closing; the last completed save is the recorded
   result.
3. Wait for the GUI to report the completed save, then close the window.
   Closing without saving creates no file.

All file dialogs of the GUI start where the pipeline expects them: each
**Browse** button opens in the folder of the file currently loaded in that
field (the subject's BIDS ``meg`` folder when the field is empty), and the
marker **Save as** buttons (source markers and New Marker) start in the
recording's folder under ``derivatives/2-kit_con_to_fif_manual/sub-<id>/``,
next to the FIF, with a ``.txt`` name derived from the marker or the
recording. Only ``Save FIFF...`` is recorded in the pipeline summary; marker
files saved this way are side outputs for your own inspection.

The VS Code launch entries **(Kidlang) CON TO FIF Manual Alignment** and **KIT
to FIF Manual Alignment (choose config)** run this script directly. The GUI
walkthrough with screenshots is on the "Kit2Fiff Tutorial" page.

After every GUI window the manual script rebuilds a cumulative coregistration
overview from the saved FIFs: ``coreg_rms_overview.csv`` (one row per
subject), ``coreg_rms_recordings.csv`` (one row per recording),
``coreg_rms_group_stats.csv`` (cohort mean, SD, median and range of both
quantities at subject and recording level) plus a PNG/SVG plot of final-fit
RMS against pre/post HPI coil displacement with the subject-level mean and
± 1 SD band drawn in. The console prints the mean ± SD after every refresh and
the report shows the plot and the statistics table.

What the script does
--------------------

1. Load the YAML and resolve the BIDS root (``<parent>/<project.name>``).
2. Discover subjects (``include`` empty = all; ``exclude`` removed) and apply
   ``bids_selection``.
3. Group CONs by run and split, order MRKs by ``acq``, pair them.
4. Resolve head shape and points per subject/session; write the edited points
   once per scope.
5. Read the KIT data with the configured stim settings, fit the
   coregistration (automatic) or open the GUI (manual), save the FIF.
6. Append one row per CON to ``kit2fiff_summary.csv`` and one block to the
   per-subject ``kit2fiff_log.txt``; save a timestamped copy of the config.
7. Request a refresh of the Quarto report (``reports.enabled``).

File naming
-----------

All present entities are serialised in a stable order, then ``desc-rawkit``
and the ``_raw.fif`` suffix:

.. code-block:: text

   sub-<id>[_ses-<id>][_task-<task>][_acq-<label>][_run-<n>][_split-<n>]
   [_rec-<label>][_space-<label>][_proc-<label>]_desc-rawkit_raw.fif

Examples:

- ``sub-test1_task-400events_desc-rawkit_raw.fif``
- ``sub-test1_task-400events_proc-CALMnoisereduction_desc-rawkit_raw.fif``
- ``sub-01_task-rest_run-02_split-01_desc-rawkit_raw.fif``

Processed (CALM) and unprocessed recordings, and split parts, therefore never
overwrite each other.

Outputs
-------

.. code-block:: text

   <bids_root>/derivatives/2-kit_con_to_fif/          # or 2-kit_con_to_fif_manual/
     kit2fiff_summary.csv
     configs/config_<timestamp>.yml
     coreg_rms_overview.csv, coreg_rms_recordings.csv,            # manual mode
     coreg_rms_group_stats.csv, coreg_rms_overview.png/.svg
     sub-<id>/
       kit2fiff_log.txt
       [ses-<id>/]
         sub-<id>..._desc-rawkit_raw.fif
         sub-<id>..._desc-coreg.png          # automatic: chosen fit
         sub-<id>..._desc-coregAll.png       # automatic: all-coils fit, only when a coil was dropped
         sub-<id>[_ses-<id>]_acq-points_headshape_edited.txt

``kit2fiff_summary.csv`` has one row per CON with: ``timestamp``, ``subject``,
``session``, ``run``, ``split``, ``con_path``, ``mrk_paths`` (semicolon
separated), ``hsp_path``, ``elp_points_edited``, ``fif_out``, ``status``
(``success`` | ``skipped`` | ``error``), ``error``, ``warning``, the
coregistration columns (``coreg_decision``, ``coreg_dropped``,
``coreg_all_rms_mm``, ``coreg_chosen_rms_mm``, ``coreg_improvement_mm``,
``coreg_improvement_rel``, ``coreg_plot``, ``coreg_plot_all``,
``coreg_info``) and ``mne_version``.

Later stages read this CSV to know which FIFs are the current, verified
outputs of stage 2; files that are not listed in it are ignored.

Edge cases & safeguards
-----------------------

- **Missing MRKs**: the CON is skipped with ``status=skipped``.
- **Short MRK list**: best-effort pairing with a ``warning`` in the summary.
- **Missing head shape or points**: the CON is skipped with a warning.
- **Ambiguous digitizer files** for one scope: error, nothing is written for
  that subject until the dataset is fixed.
- **Existing FIF**: skipped unless ``--overwrite``.

Troubleshooting
---------------

- **No FIFs / empty summary**: check that ``.con`` files are discoverable under
  the selected entities, that MRKs exist, and that ``MEG_DATA`` points to the
  parent of the dataset folder.
- **Wrong head shape used**: confirm the session-level files exist if you expect
  per-session digitisation; otherwise the subject-level file is used.
- **GUI does not open** (manual mode): run on a machine with a display and
  select the ``neurowaves`` interpreter, which contains ``mne-kit-gui`` 2.x
  and PySide6.
- **Automatic mode dropped a coil you trust**: raise
  ``coreg.min_improvement_abs_mm`` / ``min_improvement_rel`` or switch to
  manual mode for that dataset.

Testing
-------

``tests/test_pipelines_kit_mne.py`` runs the stage-1 sanity check on the
``script-testing-dataset`` fetched from Box. Use the same dataset with
``config_template.yml`` to try stage 2 on a small example before converting a
full study.
