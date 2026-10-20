====================================================================
KIT general pipeline: source analysis, statistics and multivariate
====================================================================

Author: Hadi Zaatiti <hadi.zaatiti@nyu.edu>

This page covers the stages after the epochs and evoked responses of stage 9:
the automatic template coregistration, the forward and inverse models
(stages 13, 14 and 15), the group averages
(stage 16), the cluster permutation tests (stage 17) and the representational
similarity and decoding analyses (stage 18). Like every other stage they read
one YAML config (``-c``) and write under ``<bids_root>/derivatives/<stage>/``
with a timestamped copy of the config in ``configs/``, one merged summary
table, a JSON record per output, PNG figures, and a refresh of the Quarto
report (individual and group sections). Everything is computed with
MNE-Python; the statistics with ``mne.stats``; the RSA with ``mne-rsa``; the
classifiers with scikit-learn inside MNE's decoding module. Nothing is
hand-coded that a library provides.

.. contents::
   :local:
   :depth: 2

Overview
--------

.. list-table::
   :header-rows: 1
   :widths: 4 30 33 33

   * - #
     - Script
     - Reads
     - Writes (under ``<bids_root>/derivatives/``)
   * - 13
     - ``13-kit_auto_coreg.py``
     - stage-2 ``.fif`` (digitisation), fsaverage
     - ``13-kit_auto_coreg/sub-*/sub-*_trans.fif`` + ``.json``, scaled
       template ``subjects/sub-*``, ``figures/*_desc-autocoregqa.png``,
       ``auto_coreg_summary.csv``
   * - 14
     - ``14-kit_forward_model.py``
     - stage-12 or 13 transform, the anatomy it refers to, stage-9 ``*_ave.fif``
       (sensor info of every recording)
     - ``14-kit_forward_model/sub-*/sub-*_<spacing>_src.fif``, ``sub-*_bem-sol.fif``,
       ``*_desc-forward_fwd.fif`` + ``.json``, ``figures/*_desc-forwardqa.png``,
       ``forward_summary.csv``
   * - 15
     - ``15-kit_inverse_solution.py``
     - stage-9 ``*_epo.fif`` (noise covariance) and ``*_ave.fif``, stage-14 forward
     - ``15-kit_inverse_solution/sub-*/*_desc-noise_cov.fif``, ``*_inv.fif``,
       ``*_cond-<name>_desc-<method>_space-fsaverage-{lh,rh}.stc``,
       ``*_labels.tsv``, ``*_inverse.json``, ``figures/*.png``, ``inverse_summary.csv``
   * - 16
     - ``16-kit_group_source.py``
     - stage-15 estimates and ROI time courses
     - ``16-kit_group_source/subjects_manifest.json``, ``group/cond-*``,
       ``group/contrast-*`` (STCs, label TSVs), ``group/figures/*.png``,
       ``group_source_summary.csv``
   * - 17
     - ``17-kit_cluster_stats.py``
     - stage-9 evoked (sensor level), stage-15/16 estimates (source level)
     - ``17-kit_cluster_stats/group/<level>/contrast-*/clusters.json``,
       ``tobs.npz``, ``clusters_desc-summary_*.stc``, ``figures/*.png``,
       ``cluster_stats_summary.csv``
   * - 18
     - ``18-kit_rsa_decoding.py``
     - stage-15/16 estimates or stage-9 evoked (RSA), stage-9 epochs (decoding)
     - ``18-kit_rsa_decoding/sub-*/*_desc-rdm.npz``, ``*_desc-rsa.tsv``,
       ``*_contrast-*_desc-decoding.tsv``, ``group/*``, ``figures/*.png``,
       ``rsa_decoding_summary.csv``

Run them in order after stage 9::

   python 13-kit_auto_coreg.py      -c pipeline_config_files/kidlang_config.yml
   python 14-kit_forward_model.py     -c pipeline_config_files/kidlang_config.yml
   python 15-kit_inverse_solution.py -c pipeline_config_files/kidlang_config.yml
   python 16-kit_group_source.py     -c pipeline_config_files/kidlang_config.yml
   python 17-kit_cluster_stats.py    -c pipeline_config_files/kidlang_config.yml
   python 18-kit_rsa_decoding.py     -c pipeline_config_files/kidlang_config.yml

Stage 13 is optional when every subject has a reviewed stage-12 transform.
Stages 14 and 15 run per recording and reuse their outputs while the inputs and
settings are unchanged (``--overwrite`` recomputes); stages 16 to 18 are group
stages and always recompute from what stages 9 and 15 currently list. The
launch entries ``(Kidlang) ...`` in ``.vscode/launch.json`` run each stage in
the standalone MNE environment.

Conditions: ``events.conditions``
---------------------------------

Stages 15 to 18 and the report name the conditions through
``events.conditions``, a mapping from the event code (as written in the
stage-8 ``.eve`` files) to a name and factor levels::

   events:
     conditions:
       "18": {name: dialogue_phrase, task: dialogue, condition: phrase}
       "34": {name: dialogue_object, task: dialogue, condition: object}
       "66": {name: dialogue_baseline, task: dialogue, condition: baseline}
       ...

Every key other than ``name`` is a factor. Factors give **selectors** that
expand to every condition with that level, usable wherever a list of
conditions is expected (``{condition: phrase}`` selects the four phrase
conditions of KidLang), and they define the **model RDMs** of the RSA. A code
that is not listed keeps the name ``code-<code>`` and has no factors; stage 9
is unaffected by the catalogue (it keeps writing one evoked per code).

Stage 13: automatic template coregistration
--------------------------------------------

``13-kit_auto_coreg.py`` gives a head-to-MRI transform to every subject
without opening a GUI. It exists for the subjects stage 12 cannot serve yet:
participants without an MRI (children, typically), reconstructions whose
stage 11 verdict is pending, or simply a first run of the source stages
before the coregistration session. The transform is marked *automatic* in
every downstream table, and a complete stage-12 transform replaces it
(``source.coregistration: stage8_then_auto``).

The fit is MNE's :class:`mne.coreg.Coregistration` on the fsaverage template:

1. ``fit_fiducials``: the digitised nasion, LPA and RPA are matched to the
   template fiducials (``bem/fsaverage-fiducials.fif``).
2. ``fit_icp`` for ``icp_iterations``: iterative closest point on the digitised
   head shape (the KIT laser scan, about 4000 points), with
   ``scale_mode`` ``none``, ``uniform`` or ``3-axis`` scaling of the template.
   The lab's manual practice for children was 3-axis scaling, which is the
   default.
3. Points farther than ``omit_distance_mm`` from the scalp after that fit are
   omitted (``omit_head_shape_points``) and the ICP repeated.
4. With scaling, :func:`mne.scale_mri` writes the scaled template as
   ``sub-<label>`` next to fsaverage (``coregistration.automatic.subjects_dir``,
   default ``derivatives/13-kit_auto_coreg/subjects``; fsaverage is fetched
   there with :func:`mne.datasets.fetch_fsaverage` when missing). The scaled
   copy keeps fsaverage's vertex numbering, so the morph of stage 15 back to
   fsaverage is exact. A scaled copy takes roughly 200 MB; keep the folder
   outside a synced drive if that matters (``subjects_dir``).

Quality numbers (``auto_coreg_summary.csv``, the JSON sidecar, the report):
the three scale factors, the distance from every digitised point to the
scalp (``mne.dig_mri_distances``: median, 95th percentile, maximum, points
over 5 mm), the fiducial errors, and the number of points omitted. A median
around 2 to 3 mm is what MNE quotes for a good fit. A large 95th percentile or
a scale far from 1 is the signal to coregister that subject in stage 12.

Stage 14: forward model
-----------------------

``14-kit_forward_model.py`` builds, per subject, the source space and the BEM,
and, per recording, the forward solution. The recording matters because the
KIT marker coils give each recording its own device-to-head transform
(``info['dev_head_t']``), so two splits of one session get two forwards.

- Transform: ``source.coregistration`` picks the stage-12 transform when its
  row in ``coreg_summary.csv`` is ``complete`` and the file is readable,
  otherwise the stage 13 transform (``stage8_then_auto``); ``stage8`` and
  ``auto`` restrict the choice. The anatomy is the ``mri_subject`` that
  transform refers to, in its SUBJECTS_DIR.
- :func:`mne.setup_source_space` (``source.forward.spacing``, default
  ``ico4`` = 2562 sources per hemisphere, ``add_dist='patch'``), saved as
  ``sub-<label>_<spacing>_src.fif``.
- :func:`mne.make_bem_model` + :func:`mne.make_bem_solution` on the inner
  skull surface (``bem/inner_skull.surf``; one layer, ``conductivity``
  ``[0.3]``), saved as ``sub-<label>_bem-sol.fif``. fsaverage and its scaled
  copies ship that surface; an individual FreeSurfer reconstruction needs the
  watershed surfaces (``mne watershed_bem`` in the FreeSurfer environment),
  otherwise the stage reports ``missing_anatomy`` with that instruction.
- :func:`mne.make_forward_solution` with ``meg=True, eeg=False``,
  ``mindist`` and ``ignore_ref=True``. ``ignore_ref`` is mandatory for KIT:
  the reference magnetometers are not compensation channels.

The per-recording JSON records the identities of the evoked file, transform,
source space and BEM it used, the counts, and the median of MNE's sensitivity
map; the figure shows sources, sensors and head-shape points in head
coordinates. ``forward_summary.csv`` keeps one row per recording.

Stage 15: noise covariance, inverse operator, source estimates
--------------------------------------------------------------

``15-kit_inverse_solution.py`` works per recording:

1. **Noise covariance**: :func:`mne.compute_covariance` on the baseline window
   of every stage-9 epoch file of the recording, all conditions pooled
   (``source.inverse.noise_cov.window`` pins one window instead of each
   condition's baseline). The estimators in ``method`` (``shrunk``,
   ``diagonal_fixed``, ``empirical``) are all fitted and the one with the best
   cross-validated log-likelihood is kept; the record lists them. The rank is
   estimated from the data (``rank: null``); the ICA of stage 6 lowers it.
2. **Inverse operator**: :func:`mne.minimum_norm.make_inverse_operator` with
   ``loose`` (0.2), ``depth`` (0.8) and ``fixed`` (false), the lab's settings.
3. **Source estimates**: :func:`mne.minimum_norm.apply_inverse` on each
   condition's evoked response, ``lambda2 = 1 / snr**2`` (``snr`` 3),
   ``method`` dSPM (or MNE, sLORETA, eLORETA), ``pick_ori``. The evoked is
   first resampled to ``resample_hz`` (100 Hz) so the estimates stay small
   (an ico-4 estimate is 5124 vertices x samples, float32).
4. **Morph**: :func:`mne.compute_source_morph` to ``morph.subject_to``
   (fsaverage) at ``morph.spacing`` (ico 4), applied to every estimate, saved
   as ``<recording>_cond-<name>_desc-<method>_space-fsaverage-{lh,rh}.stc``.
5. **ROI time courses**: :func:`mne.extract_label_time_course` on the
   fsaverage parcellation ``labels.parc`` (``aparc``), ``labels.names`` (all
   by default), ``labels.mode`` (``mean_flip``), one TSV per condition.

Figures per recording: the covariance matrix and its eigenvalue spectrum,
each condition's estimate at its peak (lateral and medial views of both
hemispheres, rendered with MNE's matplotlib backend, so no 3-D stack is
needed), and the ROI time courses. ``inverse_summary.csv`` has one row per
recording and condition (``nave``, covariance method and rank, peak).

Stage 16: group averages and contrasts
--------------------------------------

``16-kit_group_source.py`` reads ``inverse_summary.csv`` and writes
``subjects_manifest.json``: per subject and condition the recordings that
carry it, their ``nave`` and STC files. A subject with a condition in two
recordings contributes the nave-weighted average, so every subject counts
once. Then, for every condition with at least ``min_subjects`` subjects, the
grand average (``group/cond-<name>_...stc``), its peak in ``peak_window``, and
the ROI time courses (mean and SEM over subjects, ``group/cond-<name>_desc-labels_mean.tsv``
and ``_sem.tsv``). ``source.group.contrasts`` are ``{name, a, b}`` entries;
per subject the mean of the ``a`` conditions minus the mean of the ``b``
conditions, then the mean over subjects (``group/contrast-<name>_...stc``),
with the same ROI treatment. The figures (brain views at the peak, ROI grids)
are the group section of the report.

Individual level next to the group level: ``group/subjects_desc-peaks.tsv``
lists every subject's own peak (time, hemisphere, value) for each condition
and contrast, and for each contrast
``group/figures/contrast-<name>_desc-labels_subjects.png`` draws every
subject's ROI time course (thin lines) under the group mean (black) in the
six labels where the group effect is largest, with ``peak_window`` shaded.
The report shows both after the group figures, so a group peak can be read
against the subjects that produced it; the complete per-recording estimates
remain stage 15's.

Stage 17: spatio-temporal cluster permutation tests
---------------------------------------------------

``17-kit_cluster_stats.py`` tests every contrast with
:func:`mne.stats.spatio_temporal_cluster_1samp_test` at the levels in
``stats.cluster.levels``:

- **sensor**: per subject the conditions' evoked responses are combined over
  recordings (nave weights) with bad channels interpolated
  (``sensor.interpolate_bads``), so all subjects share the 207 gradiometers;
  the adjacency is :func:`mne.channels.find_ch_adjacency` (the KIT-208
  neighbour template, restricted to the 207 channels).
- **source**: the stage-16 subject estimates on fsaverage; the adjacency is
  :func:`mne.spatial_src_adjacency` of the ico-4 source space, with the
  aparc ``unknown`` vertices (medial wall) excluded (``exclude_medial_wall``);
  ``hemi`` restricts the test to one hemisphere.

Per contrast the array is subjects x times x locations of ``a - b``
(resampled to ``resample_hz``, cropped to ``tmin``/``tmax`` or the common
window). The cluster-forming threshold is the t value of ``p_threshold`` with
n_subjects - 1 degrees of freedom; ``n_permutations`` sign flips; ``tail`` 0
is two-sided; clusters with corrected p below ``cluster_alpha`` are reported
as significant. Outputs per (level, contrast): ``clusters.json`` (every
cluster: p, time extent, locations, peak t and where, the peak vertex named
by its aparc label), ``tobs.npz`` (the t map), for the source level the
:func:`mne.stats.summarize_clusters_stc` estimate of the significant
clusters, and three figures: the cluster map (sensor: t topography at the
cluster's peak with the cluster channels marked; source: signed duration of
membership per vertex, red where ``a > b`` and blue where ``a < b``, or the t
map when no cluster is significant), the time course of ``a``, ``b`` and
their difference averaged over the largest cluster's locations (group mean
and SEM), and the individual view of that cluster
(``figures/cluster_subjects.png``): every subject's own ``a - b`` on the
cluster's locations (thin lines, group mean in black) and each subject's mean
difference inside the cluster (dots beside the group mean and SEM). The same
numbers are in ``cluster_subjects.tsv`` and in ``clusters.json``
(``subject_effects``). ``cluster_stats_summary.csv`` has one row per (level,
contrast); its ``n_subjects_same_sign`` column (``5/6``) counts the subjects
whose difference has the sign of the group effect, the quickest check that a
significant cluster is not carried by one participant.

Permutation p-values cannot be smaller than ``1 / n_permutations``; 1024 is a
screening value, use 5000 or more for a publication figure.

Stage 18: RDMs, RSA and decoding
--------------------------------

``18-kit_rsa_decoding.py`` has two parts, each with per-subject and group
outputs.

**RSA** (``rsa``, with `mne-rsa <https://github.com/wmvanvliet/mne-rsa>`_,
installed in the MNE environment). Per subject the condition patterns form an
array conditions x locations x times (``rsa.space``: the stage-16 subject
estimates on fsaverage, or the evoked fields). ``mne_rsa.searchlight`` with a
temporal radius of ``temporal_radius_s`` and ``mne_rsa.rdm_array`` give the
neural RDM at every time point (``metric``, ``correlation`` by default); each
factor of ``events.conditions`` in ``rsa.models`` (all by default) gives a
model RDM (0 for a shared level, 1 otherwise); ``mne_rsa.rsa_array`` gives
the ``rsa_metric`` correlation between the neural and the model RDM at every
time point: ``spearman``, or ``partial-spearman`` (each model's Spearman
correlation with the other models partialled out). Use ``partial-spearman``
when the factors are crossed, as in KidLang (every task has a phrase and an
object condition): the task and condition model RDMs are then correlated with
each other, and a plain Spearman value for one factor partly reflects the
other, to the point of turning negative when the other factor dominates the
patterns. With a single model the stage falls back to ``spearman``. Per
subject: ``sub-*_desc-rdm.npz`` (the RDM time series), ``sub-*_desc-rsa.tsv``,
figures of the RDM in ``rdm_windows`` and of the RSA time courses. Group:
``group/rsa_group.tsv`` (mean and SEM), ``group/rdm_group.npz``, the spans
where the RSA value exceeds zero across subjects
(:func:`mne.stats.permutation_cluster_1samp_test`, one-sided, ``rsa.cluster``,
one test per model), the model RDMs, the group RDM, and an MDS embedding of
the group RDM (scikit-learn ``MDS`` on the precomputed dissimilarities). The
group RSA figure has one panel per model, with every subject's curve under
the group mean and that model's significant spans shaded.

**Decoding** (``decoding``, MNE's :class:`mne.decoding.SlidingEstimator`).
For each two-class contrast (``decoding.contrasts``, default the group
contrasts) the stage-9 single trials of the ``a`` and ``b`` conditions are
collected over the subject's recordings (bad channels interpolated,
resampled, cropped to ``window``), a pipeline of ``StandardScaler`` and
``LogisticRegression`` (or a linear SVM, ``classifier``) is trained at every
time point and scored by ``cv``-fold stratified cross-validation with
``scoring`` (ROC AUC: 0.5 chance). ``generalization: true`` adds the
:class:`mne.decoding.GeneralizingEstimator` matrix. Group: mean and SEM
drawn over every subject's curve, the spans above chance (cluster test,
one-sided), figures. A subject whose two
classes come from different recordings is flagged ``cross_recording`` in the
summary: the head position differs between recordings and a sensor-level
classifier can pick it up, so within-recording contrasts are the ones to
trust at the sensor level.

``rsa_decoding_summary.csv`` has one row per analysis, model or contrast and
subject, plus ``group`` rows.

KidLang settings
----------------

``kidlang_config.yml`` carries the catalogue of the 12 trigger IDs (4 tasks x
phrase/object/baseline), the epoch windows of the KidLang guide (-0.7 to 2 s
with the fixation baseline for dialogue, listening and reading; -0.1 to 5 s for
production), ``decim: 4`` so the stage-9 epoch files stay small, the lab's
inverse settings (ico-4, single-layer BEM, ``loose 0.2``, ``depth 0.8``,
``snr 3``, dSPM, morph to fsaverage), 16 language-network and sensory ROIs
(``source.inverse.labels.names``: bilateral superior and middle temporal,
pars opercularis and triangularis, supramarginal, fusiform, lateral
occipital, precentral) and contrasts for phrase vs object (all tasks and per
task), tones 1 vs 2 and phrase vs baseline (undefined for the recordings
converted so far: the baseline trigger IDs 65/66/68/72 of the guide are not
in the data, split 1 holds the 8 phrase/object IDs and split 2 the two-tone
recording with codes 1 and 2). The RSA and decoding windows are
``[-0.2, 1.5]`` so the production epochs are compared on the same range as
the others. First run (6 ICA-reviewed subjects, 2026-10-12): template scale
factors 0.89 to 1.10, head-shape medians 2.4 to 3.2 mm; the RSA *task* model
is significant from about 50 ms to 1.3 s (the tasks differ in modality), the
tone contrast decodes above chance at 140 to 180 ms, and single clusters reach
p = 0.03 for tones (sensor), dialogue phrase vs object (sensor) and listening
phrase vs object (source) with 1024 permutations.

Troubleshooting
---------------

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Symptom
     - What to do
   * - Stage 14 reports ``missing_coregistration``
     - No complete stage-12 row and no stage 13 transform for that subject.
       Run ``13-kit_auto_coreg.py`` (or stage 12) first.
   * - Stage 14 reports ``missing_anatomy`` naming ``bem/inner_skull.surf``
     - The subject uses an individual reconstruction without BEM surfaces.
       Run ``mne watershed_bem -s sub-<label> -d <subjects_dir>`` in the
       FreeSurfer environment (WSL on Windows), then rerun stage 14.
   * - Stage 15 ``no stage-9 epochs with a baseline window``
     - The stage-9 windows have no baseline (``baseline: null``) and
       ``source.inverse.noise_cov.window`` is null. Set a window.
   * - Stage 16 ``too_few_subjects``
     - Fewer subjects than ``source.group.min_subjects`` have that condition
       in stage 15; lower the threshold for a pilot or process more subjects.
   * - Stage 17 ``different sampling rates``
     - Stage 15 ran with different ``resample_hz`` values across subjects.
       Rerun stage 15 with ``--overwrite`` on one setting.
   * - Stage 18 ``mne-rsa is not installed``
     - ``python -m pip install mne-rsa`` in the MNE environment.
   * - A figure is missing in the report
     - The stage's JSON record names the error (``*_error`` keys); the stage
       continues without the figure so the numbers are still produced.
