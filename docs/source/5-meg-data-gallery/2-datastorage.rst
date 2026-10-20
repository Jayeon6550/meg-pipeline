.. _data_naming:

-----------------------
Data Naming and Storing
-----------------------

.. contents::
   :local:
   :depth: 4


Data Naming and Storing: MEG
^^^^^^^^^^^^^^^^^^^^^^^^^^^^


Data host
"""""""""

The MEG data is securely stored on NYU BOX, access is given through invitations.
The *Data* folder is structured in the **BIDS** standardized format.
Please raise an issue on *github* repository if you think the structure does not conform to **BIDS**.

MEG data is stored on NYU Box (invitation only). If you are unable to access the datasets it means you do not have the permission. Kindly send an email to `nyuad.meg@nyu.edu`

.. only:: internal

   Sign in on NYU Box in the below link

   .. admonition:: Link to MEG data (Box Invitation Only)

       `https://nyu.box.com/v/meg-datafiles <https://nyu.box.com/v/meg-datafiles>`_

   Or directly from the below widget

   .. raw:: html

       <iframe src="https://nyu.app.box.com/embed/s/wefkhu5yn7tzzhw2gcr45zvnsqqnbyuf?sortColumn=name&expandSidebars=true" width="650" height="550" frameborder="0" allowfullscreen webkitallowfullscreen msallowfullscreen></iframe>



Data naming BIDS protocol
"""""""""""""""""""""""""

A typical MEG dataset from NYUAD contains the following files and folders in BIDS-specification `https://bids-specification.readthedocs.io/ <https://bids-specification.readthedocs.io/>`_ :

Your data should be stored in the BIDS format.
Find a template to be used under `bids-template`, the template contains all the information that you should have in each file.

In the following, [SUB_ID] should be replaced with the ID of the subject for naming purposes.
The different data files generated from a MEG experiment are the following.

.. note::
    If you have found a bug in the BIDS naming format please raise an issue on github
    or create a pull request with your proposed modifications.


Directory structuring
~~~~~~~~~~~~~~~~~~~~~

Your file structure should look like this:

- **root** level directory named after your project 'PROJECT_NAME'
- within the **root** directory, you should have:
    - `README.md`: general information on your project
    - `dataset_description.json`: a `JSON` object detailing authors, project name, grants and so on
    - `sub-[SUB_ID]`: a folder for each subject, within which there should be:
        - Optionally a `ses-[SES_ID]` where SES_ID is a numeric session ID, inside which you will find:
            - `meg` (must have one): will contain your MEG data and other meta-data
            - `sourcedata` (not necessary)
        - If the `ses-[SES_ID]` folder is not there, it means you do not have multiple sessions for the subject, in that case you will directly find `meg` and `sourcedata` within the `sub-[SUB_ID]` folder

Additionally, it can have:
    - `events.json` should have meta-data about the device used for presenting Stimulus
    - `events.tsv` should have information about the types of trials, onset and duration
    - `task-[PROJECT_NAME]_meg.json` should have information about the MEG system used, sampling frequency and so on

If the three above files are not found at the root of your dataset, it means that each subject or session might have a specific configuration, in that case make sure to have these files within the subject or session, while adding the sub/ses ID's to the name of the file.
The three above files can be found at the root of your dataset, while having the same files within each session/subject under the following condition:
- when some parameters are specified at the level of the dataset, while other are specific for the session/subject

.. note::
    General BIDS notes:
    - If a particular file applies to all runs, then it should not have the `run` descriptor in its name
    - If a particular file applies to all sessions, then it should not have the `ses` descriptor in its name

Filename Entities and Ordering
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The BIDS standard enforces a strict ordering of components (entities) in filenames.
The following table shows the order in which entities must appear if they are present.
Entities marked as **Mandatory** must always be included.

.. list-table::
   :widths: 25 20 55
   :header-rows: 1

   * - Entity
     - Status
     - Description
   * - ``sub-<label>``
     - **Mandatory**
     - Subject ID. Unique identifier for the subject.
   * - ``ses-<label>``
     - Optional
     - Session ID. Required if the subject has multiple sessions.
   * - ``task-<label>``
     - **Mandatory**
     - Task name (required for functional data).
   * - ``acq-<label>``
     - Optional
     - Acquisition parameter (e.g., ``acq-laserproject``).
   * - ``run-<index>``
     - Optional
     - Run index. Used if multiple runs of the same task are acquired.
   * - ``mod-<label>``
     - Optional
     - Modality.
   * - ``split-<index>``
     - Optional
     - Split index. Specific to .con split files.
   * - ``proc-<label>``
     - Optional
     - Processing label (e.g., ``proc-CALMnoisereduction``).
   * - ``space-<label>``
     - Optional
     - Coordinate space (e.g., ``space-ALS`` for marker files).
   * - **Suffix**
     - **Mandatory**
     - The modality or file type suffix (e.g., ``_meg``, ``_markers``, ``_headshape``).
   * - **Extension**
     - **Mandatory**
     - The file extension (e.g., ``.con``, ``.mrk``, ``.fif``, ``.json``).

.. warning::
    The order of these entities is fixed. For example, ``sub-001_task-rest_ses-01_meg.con`` is **INVALID** because ``ses`` must come before ``task``.
    The correct name is ``sub-001_ses-01_task-rest_meg.con``.
    

MEG-Laserscan files
~~~~~~~~~~~~~~~~~~~

#. A `.fsn` filename that should be named ``sub-\[SUB_ID\]_acq-laserproject_headshape.fsn`` : This file is obtained by saving the whole fastscan laser project (File Save)
    * The `.fsn` file is stored under `sourcedata`

#. Two .txt files holding the head surface scan and stylus points should be named:
    * ``sub-001_ses-01_acq-head_headshape.txt``  is the head scan of the participant
    * ``sub-001_ses-01_acq-points_headshape.txt`` is the stylus points location file of the participant
        - all should be stored under `meg`


MEG-KIT files
~~~~~~~~~~~~~

Depending on the experiment, many .con files can be produced by the KIT machine.

#. .con files are named:
    * ``sub-[SUB_ID]_ses-[SES_ID]_task-[TASK_NAME]_run-[RUN_ID]_split-[SPLIT_INDEX]_meg.con``
    * example: `sub-001_ses-01_task-audiovisualmotor_run-03_meg.con`
    * if you applied the `CALM` filtering or other kind of pre-processing to your con file then:
        * sub-[SUB_ID]_task-[TASK_NAME]_proc-CALMnoisereduction_meg.con or replace the `proc` value with the name of your filter
        * Example: ``sub-001_task-attention_proc-CALMnoisereduction_meg.con``
    * the `split` label indicates when, in a single session, the scan results in multiple acquisition files, use this label to indicate the order of the scan
    * all `.con` files should be stored under `meg`


#. .mrk files are named:
    * ``sub-[SUB_ID]_ses-[SES_ID]_task-rest_acq-[MARKER_ORDER_NUMBER]_space-ALS_markers.mrk`` where:
        * [MARKER_ORDER_NUMBER] is the chronological order in which the marker has been acquired at in that session
        * The `task` should be set to `rest` because there is no stimuli events involved (if not we get warning from the BIDS-Validator)
        * The `space` refers to the coordinate system type, for Yokogawa/KIT it is Anterior on X-axis, Left on Y-axis, Superior on Z-axis, therfore it is ALS
    * all `.mrk` files should be stored under `meg`

#. Declaring which recordings a marker measurement belongs to (``scans.tsv``):
    * By default the pipeline chains the markers chronologically: with *n* ``.con`` files (ordered by ``run`` and ``split``) and *n+1* ``.mrk`` files, recording *i* uses markers *i* (before) and *i+1* (after). This needs one marker measurement between every two consecutive recordings.
    * When a measurement bounds several recordings (markers taken, two tasks recorded back to back, markers taken again), declare the pairs in the BIDS acquisition table ``sub-[SUB_ID]_ses-[SES_ID]_scans.tsv`` stored in the session folder, with two additional columns:

      .. code-block:: text

         filename                                      acq_time             marker_before                                              marker_after
         meg/sub-001_ses-01_task-A_run-1_meg.con       2026-10-19T09:12:00  meg/sub-001_ses-01_task-rest_acq-1_space-ALS_markers.mrk  meg/sub-001_ses-01_task-rest_acq-2_space-ALS_markers.mrk
         meg/sub-001_ses-01_task-B_run-2_meg.con       2026-10-19T09:40:00  meg/sub-001_ses-01_task-rest_acq-1_space-ALS_markers.mrk  meg/sub-001_ses-01_task-rest_acq-2_space-ALS_markers.mrk
         meg/sub-001_ses-01_task-C_run-3_meg.con       2026-10-19T10:05:00  meg/sub-001_ses-01_task-rest_acq-2_space-ALS_markers.mrk  meg/sub-001_ses-01_task-rest_acq-3_space-ALS_markers.mrk

    * ``filename`` and ``acq_time`` are the standard BIDS columns (one row per ``.con`` file, including ``proc-`` variants, paths relative to the session folder); ``marker_before`` and ``marker_after`` are additional columns, described in a ``scans.json`` next to the table so that the BIDS validator accepts them. Use ``n/a`` when no measurement exists on that side.
    * When the table is present every recording of the session must be listed; the KIT-to-FIF stage refuses a recording that is missing from it or that lists a file that does not exist. ``2-kit_con_to_fif.py --write-scans-draft`` writes a draft table and its ``scans.json`` under ``derivatives/`` from the chain rule and the recording times; correct it, then copy both files into the session folder.
    * The ``task-rest`` label of the markers is kept because a measurement between two tasks belongs to both; BIDS itself (one or two marker files per raw file, ``acq-pre``/``acq-post``) has no way to share a measurement without duplicating the file.

.. note::
        - The `ses` is optional, but must be present if the same subject had multiple sessions
        - The `run` is optional, but must be present if in the same session, a subject had multiple MEG acquisitions leading to multiple `.con` files




MEG-OPM files
~~~~~~~~~~~~~

The OPM (FieldLine) system writes ``.fif`` files with its own native names (for example
``20240415_113034_sub-NA_file-emptyRoom-raw.fif``). These must be renamed to a BIDS-valid
form before storage: drop the ``-raw`` suffix and add a ``task`` label.

#. The .fif files are named:
   * ``sub-[SUB_ID]_ses-[SES_ID]_task-[TASK_NAME]_meg.fif``
   * example: ``sub-001_ses-01_task-restingstate_meg.fif``
   * all ``.fif`` files and their ``channels.tsv`` and ``meg.json`` sidecars are stored under `meg`


Empty-room (noise) recordings
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Empty-room recordings (noise recordings) are acquired with no participant in the
magnetically shielded room, to characterize system noise and to estimate noise
covariance. BIDS has a dedicated convention for them, which NYUAD follows.

Store every empty-room recording under a single reserved subject ``sub-emptyroom``,
with a session label equal to the **recording date** (``ses-YYYYMMDD``) and the task
``noise``:

.. code-block:: text

   sub-emptyroom/
       ses-<YYYYMMDD>/
           sub-emptyroom_ses-<YYYYMMDD>_scans.tsv
           meg/
               sub-emptyroom_ses-<YYYYMMDD>_task-noise_acq-<kit|opm>_run-<NN>_meg.<con|fif>
               sub-emptyroom_ses-<YYYYMMDD>_task-noise_acq-<kit|opm>_run-<NN>_channels.tsv
               sub-emptyroom_ses-<YYYYMMDD>_task-noise_acq-<kit|opm>_run-<NN>_meg.json

Conventions:

#. ``sub-emptyroom`` (used literally) is the only subject for noise data. Do not assign a numeric subject ID.
#. ``ses-<YYYYMMDD>`` is the date the empty room was recorded, for example ``ses-20240628``.
#. ``task-noise`` is always the task for empty-room data.
#. ``acq-kit`` marks the KIT/Yokogawa SQUID system and ``acq-opm`` marks the FieldLine OPM system. This is how both systems coexist in one dataset, because BIDS has no dedicated system entity.
#. ``run-<NN>`` numbers multiple recordings taken on the same day with the same system (``run-01``, ``run-02``, and so on).
#. ``proc-CALMnoisereduction`` is appended when an on-system noise-reduced copy of a run is stored next to the raw run.
#. Conditions that must not go in the file name (for example "helium heater on", "OPM present or removed", or the original file name) are recorded in the ``comments`` and ``original_filename`` columns of the session ``scans.tsv``, documented by a ``sub-emptyroom_scans.json`` data dictionary.

Examples:

.. code-block:: text

   sub-emptyroom_ses-20240628_task-noise_acq-kit_run-03_meg.con
   sub-emptyroom_ses-20240415_task-noise_acq-opm_run-01_meg.fif
   sub-emptyroom_ses-20241023_task-noise_acq-kit_run-01_proc-CALMnoisereduction_meg.con

.. note::
   Empty-room recordings contain no participant data, so no demographic fields are
   required beyond the reserved ``sub-emptyroom`` entry in ``participants.tsv``.

.. note::
   For the KIT system the ``channels.tsv`` typing depends on the recording date: from
   2018 onward the sensor mapped to ``MEG 092`` is recorded as a reference magnetometer
   (a known hardware fault), giving 207 ``MEGMAG`` plus 17 ``MEGREFMAG``; recordings before
   2018 have 208 ``MEGMAG`` plus 16 ``MEGREFMAG``.

.. note::
   This layout is the one produced for the NYUAD empty-room dataset on NYU Box. See the BIDS
   empty-room specification at
   `https://bids-specification.readthedocs.io/en/stable/modality-specific-files/magnetoencephalography.html <https://bids-specification.readthedocs.io/en/stable/modality-specific-files/magnetoencephalography.html>`_.


Data uploading
""""""""""""""

.. only:: internal

   Data will be uploaded to NYU BOX, to the following link

   .. admonition:: Link to MEG data (Box Invitation Only)

       `https://nyu.box.com/v/meg-datafiles <https://nyu.box.com/v/meg-datafiles>`_

Steps

#. Access the folder of NYU Box
#. Identify the project that the data belongs to, or request for a new project folder
#. Access the folder for that project or create a new folder if non-existent
#. Follow the BIDS structure format described above, within each project file,
#. Make sure that all files have been uploaded to the folder


Data Naming and Storing: MRI
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

MRI data is hosted on XNAT

.. admonition:: Link to MRI data (Access given after requesting and upon eligibility)

    `https://xnat.abudhabi.nyu.edu/#/login <https://xnat.abudhabi.nyu.edu/#/login>`_
    Contact the xnat administrator `admin.nyuad.xnat@nyu.edu`


