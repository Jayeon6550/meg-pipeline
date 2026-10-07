===================================================
KIT general pipeline: environment setup and running
===================================================

Author: Hadi Zaatiti <hadi.zaatiti@nyu.edu>

This page is the entry point for the **NeuroWaves KIT general pipeline**, the
YAML-driven set of numbered scripts under
``pipeline/mne_pipelines/kit_general_pipelines/``. It explains how to create the
Python environment, how to point the pipeline at a BIDS dataset, how to run each
stage, and where the outputs land. The following pages describe individual
stages in more detail.

The pipeline is dataset-agnostic: one YAML config per dataset drives every
stage. The **KidLang** study is the worked example used throughout
(``pipeline_config_files/kidlang_config.yml``).

.. important::

   Everything in this section is derived from the scripts currently in the
   repository. If a command here disagrees with ``--help`` of a script, trust
   the script and open an issue.

What the pipeline does
----------------------

Each numbered script is one stage. Stages 1 to 6 operate on the MEG recordings,
stage 8 reconstructs the anatomy with FreeSurfer, and stage 7 performs the
manual MEG-MRI coregistration.

.. list-table::
   :header-rows: 1
   :widths: 4 36 30 30

   * - #
     - Script
     - Reads
     - Writes (under ``<bids_root>/derivatives/``)
   * - 1
     - ``1-kit_count_sanity_check_single_channel.py`` or
       ``1-kit_count_sanity_check_multi_channel.py``
     - raw ``.con`` + paired ``*_events.csv|.tsv`` and ``*_events.json``
     - ``1-kit_count_sanity_check_<mode>/sanity_check_overview.csv`` and
       per-run logs
   * - 2
     - ``2-kit_con_to_fif.py`` (automatic) or ``2-kit_con_to_fif_manual.py``
       (GUI)
     - ``.con``, ``.mrk``, laser head shape and digitizer points ``.txt``
     - ``2-kit_con_to_fif/`` or ``2-kit_con_to_fif_manual/`` with
       ``sub-*/*_desc-rawkit_raw.fif`` and ``kit2fiff_summary.csv``
   * - 3
     - ``3-kit_fif_plot_headshape_sensor_alignment.py``
     - stage-2 ``.fif``
     - ``3-kit_fif_plot_headshape_sensor_alignment/sub-*/*.png``,
       ``alignment_summary.csv``
   * - 3-a
     - ``3-a-kit_detect_bad_channels.py``
     - stage-2 ``.fif``
     - ``3-a-kit_detect_bad_channels/sub-*/*_desc-badchannels.json``,
       ``*_desc-badchannels_metrics.tsv``, ``figures/*.png``,
       ``bad_channels_summary.csv``
   * - 4
     - ``4-kit_apply_filters.py``
     - stage-2 ``.fif`` + stage 3-a record
     - ``4-kit_apply_filters/sub-*/*_desc-filtered_raw.fif`` with
       ``info['bads']`` set (+ ``.json`` provenance), ``filter_summary.csv``
   * - 5
     - ``5-kit_compute_events_single_channel.py``,
       ``5-kit_compute_events_multi_channel.py`` or
       ``5-a-kit_compute_events_STI014.py``
     - raw ``.con`` (single/multi channel) or stage-2 ``.fif`` (STI 014)
     - ``5-.../sub-*/*_desc-<desc>_events.eve`` + ``*_detail.tsv``,
       ``auto_events_index.csv`` or ``events_summary.csv``
   * - 6
     - ``6-kit_evoked_response_single_channel.py``
     - stage-4 ``.fif`` + stage-5 ``.eve``
     - ``6-kit_evoked_response_single_channel/sub-*/*_epo.fif``, ``*_ave.fif``,
       ``epochs_evoked_summary.csv``
   * - 7
     - ``7-kit_mri_coreg.py``
     - stage-2 ``.fif`` + stage-8 reconstruction or ``fsaverage``
     - manual GUI; ``7-kit_mri_coreg/sub-*/sub-*-trans.fif``,
       ``coreg_summary.csv``
   * - 8
     - ``8-freesurfer_reconstruction_script.py``
     - ``sub-*/anat/*_T1w.nii[.gz]`` (Linux/WSL/HPC)
     - ``8-freesurfer_reconstruction_script/subjects/sub-*``,
       ``freesurfer_summary.csv``, ``runs/<run-id>/``

Run stages 1 to 6 in order against the same YAML. Run stage 8 before stage 7
when subject MRIs exist; stage 7 falls back to the ``fsaverage`` template for
subjects without a T1w image. After every successful stage the pipeline
re-renders an incremental Quarto report under
``<bids_root>/derivatives/pipeline_report/_output/report.html``.

Prerequisites
-------------

- **Git** and access to the private repository
  (`neurowaves-lab-documentation <https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation>`_).
  Email ``nyuad.meg@nyu.edu`` to request access.
- **Conda**. If you do not have one, install
  `Miniforge <https://github.com/conda-forge/miniforge>`_ (conda-forge first,
  all platforms). Check with ``conda --version``.
- **A desktop session with working OpenGL** for the manual GUIs (stage 2
  manual mode, stage 7) and the 3-D plots of stage 3.
- **Disk space**: several GB for the environment plus space for the datasets,
  their ``derivatives/`` and FreeSurfer outputs.

Create the ``neurowaves`` environment
-------------------------------------

The dependency recipe is
``pipeline/mne_pipelines/kit_general_pipelines/environment.yml``. It is the
only environment file you need for the pipeline. (The ``environment.yml`` at
the repository root is the Windows export used to build this documentation
site and does not contain the MEG stack.)

From the repository root:

.. code-block:: bash

   conda env create -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml
   conda activate neurowaves

The recipe installs, from ``conda-forge`` only:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Layer
     - Packages
   * - Interpreter
     - Python 3.11 or 3.12 (KIT GUI 2.x needs 3.11+)
   * - MEG / BIDS
     - ``mne-base`` (imports as ``mne``), ``mne-bids``, ``mne-kit-gui`` 2.x,
       ``nibabel``, ``scikit-learn`` (optional speed-up for the coregistration
       GUI)
   * - Numerics
     - ``numpy``, ``scipy``, ``pandas``, ``joblib``, OpenBLAS
       (avoids an MKL crash on Windows while reading KIT sensor positions)
   * - GUIs and plots
     - ``pyside6``, ``qtpy``, ``mne-qt-browser``, ``matplotlib``, ``pyvista``,
       ``pyvistaqt``, ``vtk``
   * - Config and tables
     - ``pyyaml``, ``tabulate``
   * - Reports
     - Quarto CLI (bundles Pandoc), ``ipython``, ``ipykernel``,
       ``jupyter_client``, ``nbclient``, ``nbformat``

The environment also sets ``QT_API=pyside6`` on activation so MNE and the KIT
GUI pick the installed Qt binding.

To update an existing environment after the recipe changed:

.. code-block:: bash

   conda env update -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml --prune

``--prune`` removes packages that are no longer in the recipe, so keep this
environment dedicated to the pipeline. Before updating an environment that was
used for a published analysis, record it with
``conda env export -n neurowaves > neurowaves-resolved.yml``.

Verify the installation
^^^^^^^^^^^^^^^^^^^^^^^

With ``neurowaves`` activated, from the repository root:

.. code-block:: bash

   # (1) Python dependencies import
   python -c "import mne, mne_bids, mne_kit_gui, nibabel, pandas, pyvista, pyvistaqt, qtpy, yaml, joblib, tabulate, IPython, ipykernel, nbclient, nbformat; print('Python deps OK'); mne.sys_info()"

   # (2) Quarto is on PATH (1.4 or newer)
   quarto --version

   # (3) Report toolchain self-check (kernel, LaTeX)
   quarto check

Optional: PDF reports
^^^^^^^^^^^^^^^^^^^^^

HTML reports work out of the box. PDF rendering needs a LaTeX distribution.
Let Quarto install a small one, once per machine:

.. code-block:: bash

   quarto install tinytex

If you do not need PDFs, set ``reports.formats: ["html"]`` in the YAML (the
KidLang config already does this).

Optional: FreeSurfer for stage 8
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

FreeSurfer is not installed by Conda. Install it on the Linux host that will run
``recon-all`` (Linux workstation, HPC node, or **WSL Ubuntu-22.04** on Windows),
following `FreeSurfer on WSL <https://surfer.nmr.mgh.harvard.edu/fswiki/FS7_wsl_ubuntu>`_,
and provide its license (``FS_LICENSE`` or ``freesurfer.license_file`` in the
YAML).

On Windows, ``8-freesurfer_reconstruction_script.py`` is launched with the
Windows ``neurowaves`` interpreter and forwards the work into WSL, where
``python3`` and PyYAML must exist:

.. code-block:: bash

   # inside the WSL distribution
   sudo apt update && sudo apt install python3 python3-yaml
   python3 -c "import sys, yaml; print(sys.version)"

Set ``FREESURFER_WSL_DISTRO`` before starting VS Code if FreeSurfer lives in a
distribution other than ``Ubuntu-22.04``.

IDE setup
^^^^^^^^^

In VS Code select the ``neurowaves`` interpreter with **Python: Select
Interpreter**. The repository ships ``.vscode/launch.json`` entries for every
stage (including the KidLang-specific ones) and ``.vscode/tasks.json`` tasks
that refresh the Quarto report. All launch entries set
``PYTHONPATH=${workspaceFolder}`` so the ``pipeline`` package is importable.

Point the pipeline at your data
-------------------------------

Every stage takes one YAML config with ``-c`` / ``--config``. Copy
``pipeline_config_files/config_template.yml`` for a new dataset, or use the
prepared ``pipeline_config_files/kidlang_config.yml``.

The BIDS root is resolved as ``<parent>/<project.name>``, where ``<parent>`` is
either ``project.root_override`` or the environment variable named by
``project.root_env`` (default ``MEG_DATA``):

.. code-block:: yaml

   project:
     name: "kidlang"           # dataset folder name
     root_env: "MEG_DATA"      # parent folder of the dataset
     # root_override: "D:/MEG_Data"   # alternative: explicit parent path

   subjects:
     include: []               # [] = all subjects found in the BIDS root
     exclude: []

Set the variable in the shell that launches the stages (or in VS Code before
opening the workspace):

.. code-block:: bash

   # Linux / macOS
   export MEG_DATA=/path/to/datasets_parent

.. code-block:: powershell

   # Windows PowerShell
   $env:MEG_DATA = "D:\MEG_Data"

Relative ``root_override`` / ``MEG_DATA`` values are resolved from the YAML
file's directory, not from the shell's current directory.

.. warning:: Windows paths in YAML

   YAML double-quoted strings treat ``\`` as an escape, so
   ``root_override: "D:\MEG_Data"`` fails to parse. Use forward slashes
   (``"D:/MEG_Data"``), single quotes (``'D:\MEG_Data'``) or doubled
   backslashes (``"D:\\MEG_Data"``).

The main YAML blocks are:

- ``project`` and ``subjects``: dataset location and subject loop (all stages).
- ``bids_selection``: optional include filters on BIDS entities (``sessions``,
  ``tasks``, ``acquisitions``, ``runs``, ``processings``, ``recordings``,
  ``spaces``, ``splits``, ``descriptions``) plus a nested ``exclude`` block.
  ``processings: [null]`` selects files without a ``proc-`` entity,
  ``processings: [CALMnoisereduction]`` only the CALM-processed ones.
- ``kit2fiff``: stim decoding (``stim``, ``slope``, ``stimthresh``,
  ``stim_code``), ``coreg.mode: automatic | manual`` and ``n_jobs`` for the
  automatic mode.
- ``bad_channels``: stage 3-a detectors and thresholds (flat/peak,
  variance, PSD, line noise, LOF, Maxwell), the segment plan, per-subject
  ``manual`` and ``ignore_detected`` lists and the decision rule
  (``decision.min_detectors``) and what the browser shows during the review
  (``review.cut_duration_s``, ``review.resample_hz``, ``review.scaling_t``).
  Only the 207 KIT head gradiometers (MNE type ``mag``) are analysed; the
  reference magnetometers and MEG 092 (``ref_meg``) are excluded everywhere.
- ``filters``: notch and band-pass settings for stage 4 (defaults when absent:
  notch at the 50 Hz line harmonics, band-pass 1 to 40 Hz).
- ``events``: ``desc`` label written by stage 5 and read by stage 6,
  ``source`` branch for stage 6, ``find_events`` kwargs for the STI 014
  variant, ``multi_channel.max_onset_skew_ms`` for binary-coded triggers.
- ``epoching``: global ``tmin``/``tmax``/``baseline`` plus per-event
  ``windows`` for stage 6.
- ``freesurfer``: stage-8 switches, ``missing_anat: fsaverage | error``,
  resource planning (``jobs``, ``threads_per_subject``), ``auto_cw256``.
- ``plots``: stim-channel plots saved by stage 5.
- ``reports``: ``enabled``, per-script switches, ``formats``, ``quarto_env``,
  ``output_dir``.

The two config files in ``pipeline_config_files/`` are fully commented and are
the reference for every key.

Run the stages
--------------

Run the scripts as modules from the **repository root** so that the local
``pipeline`` package is importable (no ``pip install`` of the repository is
required):

.. code-block:: bash

   conda activate neurowaves
   MODULE=pipeline.mne_pipelines.kit_general_pipelines
   CONFIG=pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml

   python -m $MODULE.1-kit_count_sanity_check_single_channel -c $CONFIG
   python -m $MODULE.2-kit_con_to_fif -c $CONFIG
   python -m $MODULE.3-kit_fif_plot_headshape_sensor_alignment -c $CONFIG
   python -m $MODULE.3-a-kit_detect_bad_channels -c $CONFIG
   python -m $MODULE.4-kit_apply_filters -c $CONFIG
   python -m $MODULE.5-a-kit_compute_events_STI014 -c $CONFIG
   python -m $MODULE.6-kit_evoked_response_single_channel -c $CONFIG

   # Anatomy (Linux/WSL/HPC) and manual MEG-MRI coregistration
   python -m $MODULE.8-freesurfer_reconstruction_script -c $CONFIG
   python -m $MODULE.7-kit_mri_coreg -c $CONFIG

The variable assignments are Bash syntax; in PowerShell spell out the module
and config paths. Running a script by file path also works when
``PYTHONPATH`` contains the repository root (this is what the VS Code launch
entries do).

Common options:

- ``--overwrite`` (stages 2, 4, 5, 6): rebuild outputs that already exist.
  Without it, existing outputs are skipped and reported as such.
- ``--desc <label>`` (stage 5 variants): override ``events.desc``.
- ``--show`` (stage 3): open the interactive 3-D alignment plots instead of
  only saving PNGs.
- ``--no-gui`` (stage 3-a): compute the automatic candidates only and label
  nothing (``review_status: pending``); the default run opens the inspection
  and confirmation browsers for every recording not yet reviewed.
  ``--review-all`` redoes the review of reviewed recordings,
  ``--reset-review`` discards the saved reviews, ``--no-plots`` skips the
  audit figures. Rerunning stage 3-a with unchanged input and detection
  settings reuses the saved metrics. Details on the bad channel page.
- ``--dry-run``, ``--force``, ``--jobs``, ``--threads`` (stage 8).

Each Python stage writes a timestamped copy of the YAML it used
(``config_<timestamp>.yml``) into its own derivatives folder.

The KidLang configuration
^^^^^^^^^^^^^^^^^^^^^^^^^

``kidlang_config.yml`` differs from the template in a few deliberate ways:

- ``kit2fiff.slope: "+"`` (triggers are 0 to 5 V peaks) and
  ``kit2fiff.coreg.mode: manual``: stage 2 opens the KIT-to-FIFF GUI once per
  recording so the head-shape alignment can be checked by eye.
- Events come from the **STI 014** channel, so the stage-5 variant is
  ``5-a-kit_compute_events_STI014.py`` with ``events.desc: sti014``,
  ``events.source: sti014`` and ``events.find_events`` kwargs
  (``stim_channel: "STI 014"``, ``shortest_event: 1``, ``min_duration: 0.002``).
- ``freesurfer.auto_cw256: true`` retries subjects whose field of view exceeds
  256 with ``-cw256``; ``missing_anat: fsaverage`` lets stage 7 use the
  template for subjects without a T1w.
- ``reports.formats: ["html"]`` so no LaTeX is needed.
- There is no ``filters`` or ``epoching`` block, so stages 4 and 6 use their
  built-in defaults (notch at 50 Hz harmonics, band-pass 1 to 40 Hz, epochs
  from -0.2 s to 0.8 s with a baseline of -0.2 to 0 s). Add those blocks to
  the config to change them.

Where the outputs land
----------------------

The scripts write only under ``<bids_root>/derivatives/``; the source tree is
never modified.

.. code-block:: text

   <bids_root>/derivatives/
     1-kit_count_sanity_check_single_channel/
       sanity_check_overview.csv
       sub-*/sub-*_..._desc-sanitycheck_log.txt
     2-kit_con_to_fif/                      # or 2-kit_con_to_fif_manual/
       kit2fiff_summary.csv
       sub-*/[ses-*/]
         sub-*_..._desc-rawkit_raw.fif
         sub-*_..._desc-coreg.png           # automatic mode
         *_edited.txt                       # digitizer points without the last 3 columns
         kit2fiff_log.txt
     3-kit_fif_plot_headshape_sensor_alignment/
       alignment_summary.csv
       sub-*/...png (+ .json)
     3-a-kit_detect_bad_channels/
       bad_channels_summary.csv
       sub-*/sub-*_..._desc-badchannels.json          # final bad-channel list + settings
       sub-*/sub-*_..._desc-badchannels_metrics.tsv   # one row per channel
       sub-*/figures/*.png                            # PSD, metrics, sensor map, traces
     4-kit_apply_filters/
       filter_summary.csv                             # bad_channels column
       sub-*/sub-*_..._desc-filtered_raw.fif (+ .json provenance; info['bads'] from 3-a)
     5-a-kit_compute_events_STI014/         # or 5-kit_compute_events_<mode>/
       events_summary.csv                   # auto_events_index.csv for the analog variants
       sub-*/sub-*_..._desc-sti014_events.eve
       sub-*/sub-*_..._desc-sti014_events_detail.tsv
     6-kit_evoked_response_single_channel/
       epochs_evoked_summary.csv
       sub-*/sub-*_..._desc-epo_raw_ev<code>_epo.fif     # one epochs file per event code
       sub-*/sub-*_..._desc-evk_raw_ave.fif               # all evoked responses of the recording
     7-kit_mri_coreg/
       coreg_summary.csv
       sub-*/sub-*-trans.fif                # saved from the GUI
       subjects/fsaverage/                  # template copy when needed
     8-freesurfer_reconstruction_script/
       subjects/sub-*/                      # SUBJECTS_DIR
       freesurfer_summary.csv
       runs/<run-id>/{freesurfer_summary.csv, run_metadata.txt, config.yml, logs/}
     pipeline_report/
       _output/report.html [report.pdf]
       render_log_<timestamp>.txt

Report
^^^^^^

The report (``report_generation/report.qmd``) is rendered with Quarto after
each stage when ``reports.enabled: true``. Quarto is found on ``PATH``, through
``reports.quarto_path``, or via ``conda run -n <reports.quarto_env>``. To
re-render without re-running any processing (for example after pulling a new
report template, or on a workstation after stage 8 ran on a compute node):

.. code-block:: bash

   python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh --config $CONFIG
   # keep watching the inputs and refresh on change
   python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh --watch

Only one render runs per report at a time. A stage that finds another render
in progress (for example the VS Code task **Watch Quarto reports**, which
starts with the workspace) waits at most ``reports.lock_wait_s`` seconds
(default 30), then continues without waiting: the running render re-checks
the inputs when it finishes and renders again if the stage added outputs. A
render that runs longer than ``reports.render_timeout_s`` seconds (default
600) is killed, the previous report is kept, and the next stage or the
watcher renders again. A stage whose outputs were already rendered by the
watcher reports ``report already up to date`` and skips.

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 35 30 35

   * - Symptom
     - Cause
     - Fix
   * - ``No module named 'pipeline'``
     - Script launched without the repository on the import path
     - Run with ``python -m pipeline.mne_pipelines.kit_general_pipelines.<script>``
       from the repository root, or set ``PYTHONPATH`` to it
   * - ``MEG_DATA is not set and project.root_override not provided``
     - Dataset parent folder unknown
     - Export ``MEG_DATA`` or set ``project.root_override``
   * - ``ScannerError: while scanning a double-quoted scalar``
     - Backslash in a double-quoted Windows path
     - Use forward slashes or single quotes
   * - Quarto cannot be found
     - Not on PATH and not in the configured Conda env
     - ``conda run -n neurowaves quarto --version``; set ``reports.quarto_env``
       or ``reports.quarto_path``
   * - ``tlmgr: command not found`` while rendering PDF
     - No LaTeX
     - ``quarto install tinytex`` or set ``reports.formats: ["html"]``
   * - GUI cannot initialise Qt / OpenGL
     - No desktop session or wrong interpreter
     - Select the ``neurowaves`` interpreter and run on a machine with a display
   * - Stage 8 cannot import ``yaml`` in WSL
     - PyYAML installed on Windows only
     - ``sudo apt install python3-yaml`` inside the WSL distribution
   * - Stage 4 reports ``existing_output_unverified``
     - Input, settings or output changed since the FIF was filtered
     - Rerun stage 4 with ``--overwrite``
   * - Report shows old data
     - Not refreshed after the inputs changed
     - Run the ``report_generation.refresh`` command above
   * - ``another render is in progress ... Not waiting.``
     - The watcher task or another stage holds the render lock
     - Nothing to do; that render includes this stage's outputs
   * - ``quarto render ... exceeded N s and was killed``
     - Quarto or its Jupyter kernel hung, often on a slow or syncing drive
     - Check the latest ``render_log_*.txt`` and run the refresh command

If a render fails, the Quarto stderr is in
``<bids_root>/derivatives/pipeline_report/render_log_<timestamp>.txt``. The
stages continue after a failed render unless ``reports.fail_on_error: true``.

Further reading in the repository
---------------------------------

- ``pipeline/mne_pipelines/kit_general_pipelines/README.md``: stage-by-stage
  behaviour, manual coregistration details, FreeSurfer resource planning.
- ``pipeline/mne_pipelines/kit_general_pipelines/SETUP.md``: the installation
  walkthrough this page summarises.
- ``pipeline/mne_pipelines/kit_general_pipelines/report_generation/README.md``:
  how the Quarto report is built and refreshed.
