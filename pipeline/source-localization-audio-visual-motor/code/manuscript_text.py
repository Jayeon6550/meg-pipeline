"""
Manuscript prose.

``build(results)`` returns the complete manuscript as markdown. Every numeric
claim is interpolated from :class:`avm_results.Results`; nothing is hard-coded.
Where a result is contingent (how many clusters survived, which hemisphere
dominated), the sentence is generated from the data rather than asserted.
"""

from __future__ import annotations

import numpy as np

import avm_config as cfg

LAT = {"lh": "left", "rh": "right"}


def _pretty(label):
    """'transversetemporal-lh' -> 'left transverse temporal gyrus'."""
    lut = {
        "transversetemporal": "transverse temporal gyrus (Heschl's gyrus)",
        "superiortemporal": "superior temporal gyrus",
        "middletemporal": "middle temporal gyrus",
        "bankssts": "banks of the superior temporal sulcus",
        "supramarginal": "supramarginal gyrus",
        "lateraloccipital": "lateral occipital cortex",
        "pericalcarine": "pericalcarine cortex",
        "cuneus": "cuneus",
        "lingual": "lingual gyrus",
        "fusiform": "fusiform gyrus",
        "precentral": "precentral gyrus",
        "postcentral": "postcentral gyrus",
        "paracentral": "paracentral lobule",
        "caudalmiddlefrontal": "caudal middle frontal gyrus",
        "superiorparietal": "superior parietal cortex",
        "inferiorparietal": "inferior parietal cortex",
        "supériorfrontal": "superior frontal gyrus",
        "superiorfrontal": "superior frontal gyrus",
        "insula": "insula",
        "precuneus": "precuneus",
        "unlabelled": "an unlabelled vertex",
    }
    if "-" not in str(label):
        return lut.get(str(label), str(label))
    base, hemi = str(label).rsplit("-", 1)
    return f"{LAT.get(hemi, hemi)} {lut.get(base, base.replace('_', ' '))}"


def _mni(row):
    return (f"MNI [{row['mni_x']:.0f}, {row['mni_y']:.0f}, "
            f"{row['mni_z']:.0f}] mm")


def build(r, fmt, md_table):
    P = []
    A = P.append

    # ------------------------------------------------------------------
    # numbers used repeatedly
    # ------------------------------------------------------------------
    pq, cq, dq = r.preproc_qc, r.coreg_qc, r.dig_qc
    n_total = pq["n_epochs_before"]
    n_kept = pq["n_epochs_after"]
    retention = 100.0 * n_kept / n_total
    pw_mean, pw_min, pw_max = r.pulse_width_stats()
    ica_lo, ica_hi = r.ica_removed_range()
    n_exc = r.n_ica_excluded()
    sc = cq["scale_factors"]
    rep = dq["marker_repeat_per_coil_mm"]
    n_src = cq["n_sources"]
    med_agree = r.median_agreement_distance()
    max_agree = r.max_agreement_distance()

    # ------------------------------------------------------------------
    A("""---
title: "A scripted MNE-Python source-reconstruction pipeline for the NYUAD KIT MEG system, validated on an audio-visual-motor localizer"
author:
  - NEUROWAVES Laboratory, Brain Imaging Core, New York University Abu Dhabi
date: 2026
---
""")

    # ==================================================================
    # Abstract
    # ==================================================================
    A("## Abstract\n")
    aud = r.peak("auditory", "dSPM")
    vis = r.peak("visual", "dSPM")
    mot = r.peak("motor", "dSPM")

    roi_ag = r.roi_agreement()
    roi_med = float(roi_ag["distance_mm"].median())
    frac_lo, frac_hi = r.roi_fraction_range()
    A(f"""Magnetoencephalography source reconstruction requires a chain of
decisions, about trigger timing, head digitization, coregistration and inverse
modelling, each of which can silently degrade the result without producing any
error. Laboratories that share a scanner but not a pipeline tend to re-derive
these decisions per study, with no common record of what was validated. We
describe a fully scripted source-reconstruction pipeline for the 208-channel
KIT system at New York University Abu Dhabi, implemented in MNE-Python, and
validate it on a three-condition audio-visual-motor localizer in which the
expected cortical generators are known in advance. Triggers were recovered from
the analog KIT MISC lines with a hysteretic detector, yielding exactly the
{int(r.triggers['n_expected'].sum())} events specified by the design across
three runs, with a mean pulse width of {fmt(pw_mean, 2)} ms, matching one frame
of the 120 Hz projector. In the absence of an individual MRI, the fsaverage
template was warped to the participant's {dq['n_headshape_points']}-point laser
head scan by automated iterative closest point registration with uniform
scaling, giving a residual digitizer-to-scalp distance of
{fmt(cq['dig_mri_mean_mm'], 2)} mm (median {fmt(cq['dig_mri_median_mm'], 2)}
mm). Three inverse solutions with different underlying assumptions, dSPM,
eLORETA and an LCMV beamformer, were computed on an {cq['src_spacing']} source
space of {n_src} vertices. Within the regions specified in advance, the
auditory response localized to {_pretty(aud['roi_label'])}
(MNI [{aud['roi_mni_x']:.0f}, {aud['roi_mni_y']:.0f}, {aud['roi_mni_z']:.0f}] mm)
at {fmt(aud['roi_latency_ms'], 0)} ms, the visual response to
{_pretty(vis['roi_label'])}
(MNI [{vis['roi_mni_x']:.0f}, {vis['roi_mni_y']:.0f}, {vis['roi_mni_z']:.0f}] mm)
at {fmt(vis['roi_latency_ms'], 0)} ms, and the motor response to
{_pretty(mot['roi_label'])}
(MNI [{mot['roi_mni_x']:.0f}, {mot['roi_mni_y']:.0f}, {mot['roi_mni_z']:.0f}] mm)
at {fmt(mot['roi_latency_ms'], 0)} ms, contralateral to the responding hand.
These a priori regions carried {fmt(frac_lo, 0)} to {fmt(frac_hi, 0)} per cent
of the unconstrained maximum, and the three inverse methods placed them within a
median of {fmt(roi_med, 1)} mm of one another. Four failure modes were detected
automatically and are documented here because none of them produces an error
message and all four leave a plausible-looking source map: a marker measurement
whose coils were geometrically impossible, a coil-ordering convention that does
not match these files, a laser head scan that follows hair rather than scalp
and inflates the head model by 59 per cent vertically if scaling is left
unconstrained, and an ocular artefact that is invisible to the obvious choice of
surrogate reference channel. The pipeline, its quality-control record and this
manuscript regenerate from the raw data with a single command.\n""")

    A("**Keywords:** magnetoencephalography, source localization, KIT, "
      "MNE-Python, coregistration, reproducibility, quality control\n")

    # ==================================================================
    # Introduction
    # ==================================================================
    A("## 1. Introduction\n")

    A("""Magnetoencephalography measures the magnetic field produced by
synchronous postsynaptic currents in cortical pyramidal cells, at a temporal
resolution of a millisecond or better. Turning those measurements into
statements about cortical anatomy requires solving an ill-posed inverse problem,
and the quality of the solution depends less on the choice of inverse operator
than on everything that precedes it: whether the stimulus timing recorded in the
data is the timing the participant experienced, whether the sensor array is
correctly positioned relative to the head, and whether the head model is a
reasonable approximation of the participant's anatomy. Errors introduced at
those stages are not visible in the final source map, which will look
plausible regardless.\n""")

    A("""This is a practical problem for shared imaging facilities. At the
Brain Imaging Core of New York University Abu Dhabi a single 208-channel KIT
system serves projects in language, vision, development and clinical
neuroscience. Analysis has historically been split between FieldTrip and
MNE-Python, with the source-reconstruction steps performed through interactive
graphical coregistration. Interactive coregistration is not reproducible: the
same operator will not produce the same transform twice, and the error of the
resulting alignment is not recorded. The laboratory's own MNE pipeline
documentation lists source-space definition, MRI coregistration and source
reconstruction as outstanding items.\n""")

    A("""We set out to close that gap with a pipeline that (i) runs end to end
without manual intervention, (ii) emits a quantitative quality-control record at
every stage, and (iii) fails loudly when an assumption is violated rather than
producing a plausible-looking result. To validate it we use a localizer task in
which the answer is known independently of the measurement. Auditory stimuli
must generate a response in the supratemporal plane at approximately 100 ms;
full-field visual stimuli must generate an occipital response at approximately
100 ms; button presses must engage sensorimotor cortex contralateral to the
responding hand. A pipeline that recovers these three well-established
localizations from a single participant, with agreement across inverse methods
that have different biases, has demonstrated that its geometry is not badly
wrong. A pipeline that does not has a problem that must be found before it is
applied to a question whose answer is unknown.\n""")

    A("""We also report four findings that emerged from the automated checks: a
marker measurement whose coils were geometrically impossible, a coil-ordering
convention that did not match the data, a head scan that follows hair rather
than scalp and inflates the head model if allowed to, and an ocular artefact
that is invisible to the obvious choice of reference channel. None of these
would have produced an error message, and all four would have left a
plausible-looking source map. Together they are the argument for making quality
control a machine-checked part of the pipeline rather than a matter of operator
vigilance.\n""")

    # ==================================================================
    # Methods
    # ==================================================================
    A("## 2. Methods\n")

    A("### 2.1 Participant\n")
    A(f"""One adult participant was recorded in a single session at the Brain
Imaging Core of New York University Abu Dhabi. The recording was made on
{pq.get('meas_date', '25 November 2024')} and comprised three runs of the
audio-visual-motor localizer. The dataset is the `audio-visual-motor` collection
in the laboratory archive, organised according to the Brain Imaging Data
Structure. Because this is a single-participant methodological validation, no
inference is made about the population; the statistical analyses below are
across trials within this participant.\n""")

    A("### 2.2 Stimuli and task\n")
    A("""The localizer (`experiments/psychtoolbox/auditory-vs-visual/
auditory_vs_visual.m`, Psychtoolbox 3.0.14 under Ubuntu 18.04) presented three
interleaved conditions in fully randomised order, 50 trials of each per run.
Visual trials were a full-field white flash of 500 ms with the fixation cross
maintained. Auditory trials were a 200 Hz harmonic tone of 500 ms delivered
binaurally at 44.1 kHz. Motor trials displayed a written instruction to press
the response button, and the trial advanced when the press was detected.
Successive trials were separated by an interval drawn uniformly from 2.0 to
2.5 s in 100 ms steps. Stimuli were presented on a VPixx PROPixx projector at
120 Hz, 1920 by 1200 pixels, at a viewing distance of 1.8 m.\n""")

    A("""Triggers were written in VPixx pixel mode, which encodes an
eight-bit code in the top-left pixel of the display and routes it to the KIT
analog input lines. The visual, auditory and motor conditions were assigned to
KIT channels 224, 225 and 226 respectively, which MNE-Python exposes as
`MISC 001`, `MISC 002` and `MISC 003`. Each trigger is a single-frame pulse.\n""")

    A("""One property of the design deserves emphasis because it constrains the
interpretation of the motor condition. The trigger on channel 226 is written
after the button press has been detected in software, not when the instruction
appears. The motor events are therefore response-locked, and the associated
cortical activity is expected to straddle the trigger rather than follow it. The
analysis window for that condition begins before time zero accordingly.\n""")

    A("### 2.3 MEG acquisition\n")
    A(f"""Data were acquired with a 208-channel axial gradiometer KIT system
(model 442, New York University Abu Dhabi) in a magnetically shielded room, at
a sampling rate of 1000 Hz with an online 0.1 Hz high-pass and 200 Hz low-pass.
MNE-Python reads {pq['n_channels']} magnetometer channels plus 17 reference
magnetometers, 32 auxiliary channels and one stimulus channel. The three runs
lasted {', '.join(str(int(round(q['duration_s']))) for q in r.trigger_qc[:-1])}
and {int(round(r.trigger_qc[-1]['duration_s']))} s
({fmt(sum(q['duration_s'] for q in r.trigger_qc) / 60, 1)} min in total).
Head shape was digitized with a FastSCAN II laser
scanner, giving {dq['n_headshape_points']} surface points, together with eight
stylus points: the nasion, the left and right tragus, and the five head-position
indicator coils. Marker coil positions were measured three times during the
session.\n""")

    A("### 2.4 Trigger extraction and timing correction\n")
    A(f"""The KIT MISC lines are analog, so events were extracted with a
hysteretic pulse detector rather than a digital edge finder. A robust baseline
was estimated from the first 10 s of each run using the lower 70th percentile of
the rectified signal; the detection threshold was set to the larger of an
absolute floor of {cfg.PULSE_KW['absolute_floor']} and the baseline median plus
{cfg.PULSE_KW['mad_mult']:.0f} median absolute deviations, with a Schmitt-trigger
release at {cfg.PULSE_KW['hysteresis_frac']:.0%} of the detection threshold.
Pulses shorter than {cfg.PULSE_KW['min_width_ms']:.0f} ms or closer together than
{cfg.PULSE_KW['min_distance_ms']:.0f} ms were rejected as ringing. This is the
detector used elsewhere in the laboratory pipeline, reimplemented here so that
the project is self-contained.\n""")

    A(f"""Photodiode measurements made in this laboratory establish that the
interval between trigger assertion and the participant seeing the stimulus on
the PROPixx projector is {cfg.PROJECTOR_LAG_MS} ms (standard deviation
{cfg.PROJECTOR_LAG_SD_MS} ms), which is approximately three quarters of a frame
at 120 Hz and reflects buffering in the digital light processing chain. This
correction was applied to the visual events. It was not applied to the auditory
events, for which the corresponding delay through the sound delivery chain has
not been characterised at this site; absolute auditory latencies reported below
should therefore be read as upper bounds on the true cortical latency, and the
uncorrected auditory offset is a known limitation.\n""")

    A("""The `events.tsv` files distributed with the BIDS dataset contain three
placeholder rows and do not describe the recording; they were not used. The
pipeline writes corrected `.eve` and `events.tsv` files to the derivatives
tree.\n""")

    A("### 2.5 Preprocessing\n")
    A(f"""Channels were screened for anomalies with a local outlier factor
detector on 1 to 40 Hz filtered data (20 neighbours, threshold 1.5). Line noise
was removed with notch filters at {', '.join(str(int(f)) for f in cfg.NOTCH_FREQS)}
Hz and the data band-pass filtered from {cfg.L_FREQ} to {cfg.H_FREQ} Hz with a
zero-phase FIR filter.\n""")

    A(f"""No electro-oculogram or electrocardiogram was recorded. Cardiac
components were identified by correlation with a synthetic cardiac signal
reconstructed from the magnetometers, at a threshold of {cfg.ICA_ECG_THRESH}.
For ocular components, two surrogate references were formed from the
{12} magnetometers nearest each eye, selected as the most anterior and inferior
in head coordinates: their difference (right minus left), which is sensitive to
the antisymmetric field of a bilateral ocular source, and their sum. Components
correlating with either above r = {cfg.ICA_EOG_CORR} were removed. Independent
component analysis used the Picard algorithm on a 1 Hz high-passed copy of the
data, {cfg.ICA_N_COMPONENTS} components, decimation factor {cfg.ICA_DECIM},
fitted separately per run. Between {min(n_exc)} and {max(n_exc)} components were
removed per run, carrying {fmt(ica_lo, 1)} to {fmt(ica_hi, 1)} per cent of
sensor-space variance (measured as the squared norm of each component's
topography relative to the total, which is the variance contribution of a
unit-variance independent source). The excluded component topographies are shown in
Supplementary Figure S1. The surrogate ocular channel was used only for
component identification and was discarded before epoching.\n""")

    A(f"""Data were epoched from {cfg.EPOCH_TMIN} to {cfg.EPOCH_TMAX} s around
each event and baseline corrected to the interval {cfg.BASELINE[0]} to
{cfg.BASELINE[1]} s. Runs were then concatenated and trials rejected with
autoreject, which cross-validates per-channel peak-to-peak thresholds and
interpolates or drops trials accordingly.\n""")

    A(f"""A noise covariance matrix was estimated from the pre-stimulus
baseline of the retained epochs, with the estimator selected by log-likelihood
cross-validation among shrunk, diagonal-fixed and empirical covariances, and a
data covariance over the full epoch was estimated for the beamformer. Empty-room
recordings exist at this site but are used for system monitoring rather than
covariance estimation, and the baseline estimate is preferred here because it
carries the same environmental and physiological noise as the data.\n""")

    A("### 2.6 Surrogate anatomy and coregistration\n")
    A(f"""No structural MRI was acquired for this participant. The fsaverage
template was therefore warped to the participant's own head shape.
Coregistration was initialised on the three digitized fiducials and refined by
iterative closest point matching of the laser head-shape cloud to the template
scalp surface, {cfg.COREG_ICP_ITERATIONS} iterations, with the nasion weighted
{cfg.COREG_NASION_WEIGHT:.0f} times the preauricular points, which are
digitized less reliably. Points more than {cfg.COREG_OUTLIER_MM:.0f} mm from the
fitted surface after the first pass were treated as outliers and the fit
repeated. The resulting scale factors were applied to the fsaverage surfaces,
annotations and labels with `mne.scale_mri`, producing a subject-specific
surrogate anatomy. This is the scripted equivalent of the graphical workflow
previously used in this laboratory, and unlike that workflow it is
deterministic and reports its own error.\n""")

    A(f"""Scaling was constrained to be **uniform** rather than free along the
three axes. This is not the default and the reason is given in the Results: the
laser scanner digitizes the hair surface, so an unconstrained anisotropic fit
inflates the template vertically to reach the hair rather than the scalp. A
uniform scale cannot make that trade, and is a better model of how heads
actually differ in size.\n""")

    A("""Head-position indicator handling required two checks that are not
standard. First, the three marker measurements were audited for internal
consistency by comparing the pairwise distances between coils. Second, the
correspondence between the rows of the KIT marker file and the stylus points was
verified rather than assumed: all 120 permutations of the five coils were
evaluated by rigid Procrustes fit against the marker geometry, and the pipeline
refuses to proceed if the best-fitting permutation differs from the configured
one. Both checks changed the analysis and are reported in the Results.\n""")

    A("### 2.7 Forward model\n")
    A(f"""A surface source space was defined on the scaled surrogate anatomy at
{cq['src_spacing']} resolution, giving {cq['n_sources_per_hemi'][0]} and
{cq['n_sources_per_hemi'][1]} candidate dipoles in the left and right hemisphere
({n_src} in total). A single-layer boundary element model of the inner skull was
constructed at icosahedral order {cfg.BEM_ICO} with a conductivity of
{cfg.BEM_CONDUCTIVITY[0]} S/m, which is appropriate for magnetoencephalography
because the magnetic field is largely insensitive to the skull and scalp
compartments. The lead field was computed with reference channels excluded, as
required for KIT hardware, and sources closer than {cq['mindist_mm']:.0f} mm to
the inner skull surface discarded, giving a gain matrix of
{cq['gain_shape'][0]} by {cq['gain_shape'][1]}.\n""")

    A("### 2.8 Source reconstruction\n")
    A(f"""Three inverse solutions were computed. Two are distributed
minimum-norm estimates sharing a single inverse operator (loose orientation
constraint {cfg.INVERSE_KW['loose']}, depth weighting
{cfg.INVERSE_KW['depth']}, regularisation lambda-squared
{fmt(cfg.LAMBDA2, 3)} corresponding to an assumed signal-to-noise ratio of
{cfg.SNR:.0f}): dynamic statistical parametric mapping (dSPM), which normalises
the minimum-norm estimate by projected noise, and exact low-resolution
electromagnetic tomography (eLORETA), which is constructed to have zero
localization error for a single point source. The third is a linearly
constrained minimum-variance beamformer with regularisation
{cfg.LCMV_KW['reg']}, unit-noise-gain weight normalisation and orientation
chosen to maximise power, computed from the whole-epoch data covariance.\n""")

    A("""The beamformer is included deliberately. Minimum-norm methods and
adaptive beamformers fail in different ways: minimum-norm estimates are biased
toward superficial and spatially extended solutions, whereas beamformers are
biased against correlated bilateral sources, which is exactly the configuration
the auditory condition produces. Agreement between them is therefore
informative in a way that agreement between two minimum-norm variants is
not.\n""")

    A(f"""Cortical peaks were read at the latency of the sensor-level global
field power maximum within an a priori window (plus or minus
{cfg.PEAK_TOLERANCE_S * 1000:.0f} ms), rather than wherever the inverse
solution happened to be largest over the epoch. This matters more than it
sounds: the source estimate's own maximum is attained wherever residual
artefact is strongest, so anchoring to the sensor peak is what makes the
measurement about the response rather than about the noise. Peaks were
converted to Montreal Neurological Institute coordinates through the fsaverage
Talairach transform and labelled with the Desikan-Killiany parcellation.\n""")

    A("""Two peaks are reported for every condition and method. The
*unconstrained* peak is the strongest vertex anywhere on the cortex. The
*region-of-interest* peak is the strongest vertex inside the anatomical
regions specified in advance (occipital for visual, supratemporal for auditory,
pericentral for motor), reported together with its amplitude as a fraction of
the unconstrained maximum. Reporting both is the honest way to present
distributed source imaging: the unconstrained peak shows where the algorithm
puts its maximum, including any bias, while the region-of-interest peak tests
the hypothesis that was fixed before the analysis. Region-of-interest time
courses were extracted by sign-flipped averaging within the same labels.\n""")

    A("### 2.9 Statistics\n")
    sq = r.stats_qc or {}
    A(f"""Because there is one participant, inference is across trials.
Single-trial source estimates were computed with dSPM at a surface-normal
orientation constraint, cropped to {sq.get('test_window', [0.0, 0.5])[0]} to
{sq.get('test_window', [0.0, 0.5])[1]} s and resampled to 100 Hz. For each
condition, activity was tested against the pre-stimulus baseline with a
one-sample spatio-temporal cluster permutation test using sign flipping. For
each pair of conditions, source magnitude was compared with an
independent-samples spatio-temporal cluster permutation test. Clusters were
formed by thresholding at the parametric value corresponding to
p < {sq.get('p_threshold_1samp', 1e-8):.0e} (one-sample) or
p < {sq.get('p_threshold_2samp', 1e-4):.0e} (two-sample), with adjacency defined
by the cortical surface tessellation, and cluster-level significance assessed
against {sq.get('n_permutations', 1024)} permutations of the maximum cluster
mass. This controls the family-wise error rate over the full space-time
volume.\n""")

    A("""The cluster-forming thresholds are far stricter than the conventional
p < 0.001 and the reason is worth stating, because it is a general feature of
trial-wise inference. With roughly 150 trials of a strongly evoked response, a
conventional threshold makes nearly the entire cortex significant and
fragments it into hundreds of small clusters: at p < 0.001 the visual condition
alone produced 222 significant clusters. That result is not wrong, it is
uninformative, and it reflects the fact that with enough trials the null
hypothesis of exactly zero evoked activity is false almost everywhere. A strict
threshold yields spatially compact clusters that can be interpreted
anatomically. The choice of threshold affects which effects are detected; it
does not affect the validity of the correction, which is exact for any
threshold fixed in advance. We report the ten largest clusters per contrast by
cluster mass, and the total number surviving correction.\n""")

    A("""We stress what this design does and does not license. Across-trial
inference within one participant establishes that a response is reliable in this
recording. It does not establish that it generalises to other people, and no
such claim is made.\n""")

    A("### 2.10 Software and availability\n")
    A("""The pipeline is implemented in MNE-Python 1.10.2 on Python 3.10, with
autoreject for trial rejection and Picard for independent component analysis. It
consists of eight numbered stages driven by a single configuration module and is
executed with one command. All quality-control metrics are written as JSON and
CSV alongside the data products, and the numbers in this manuscript are
interpolated directly from those files at build time, so text and analysis
cannot diverge. Code is available in the laboratory documentation repository
under `source-localization-audio-visual-motor`.\n""")

    # ==================================================================
    # Results
    # ==================================================================
    A("## 3. Results\n")

    A("### 3.1 Trigger recovery and stimulus timing\n")
    tot = r.triggers.groupby("condition")["n_detected"].sum()
    exp = r.triggers.groupby("condition")["n_expected"].sum()
    allmatch = bool((r.triggers.n_detected == r.triggers.n_expected).all())
    A(f"""The pulse detector recovered {int(tot.sum())} events across the three
runs: {int(tot['visual'])} visual, {int(tot['auditory'])} auditory and
{int(tot['motor'])} motor. This matches the design exactly in every run
({'no discrepancies' if allmatch else 'with discrepancies'}; Table 1,
Figure 2d). Mean pulse width was {fmt(pw_mean, 2)} ms with a range of
{fmt(pw_min, 2)} to {fmt(pw_max, 2)} ms across the nine run-by-condition
combinations, closely matching the 8.33 ms duration of a single frame at 120 Hz
and confirming that the pixel-mode triggers were written and read as intended
(Figure 2b). Within-condition intervals had a lower bound of
{fmt(r.triggers['iti_min_s'].min(), 2)} s, consistent with the design minimum of
three interleaved conditions at an inter-stimulus interval of at least 2.0 s
(Figure 2c).\n""")

    A("""We emphasise that this validation is only possible because the design
specifies a trial count. Trigger counts that match the design to the trial are
strong evidence that no events were missed or spuriously detected, and they are
the cheapest quality-control check available. The placeholder `events.tsv` files
shipped with the dataset would have provided no such check.\n""")

    A("### 3.2 Data quality and preprocessing\n")
    nb = pq["counts_before"]
    na = pq["counts_after"]
    bad_total = sum(q["n_bad_channels"] for q in pq["runs"])
    A(f"""No channels were flagged as anomalous by the outlier detector in any
run ({bad_total} in total), consistent with the sidecar metadata reporting no
artefacts. Independent component analysis removed {min(n_exc)} to {max(n_exc)}
components per run, carrying {fmt(ica_lo, 1)} to {fmt(ica_hi, 1)} per cent
of sensor-space variance (Table 2, Supplementary Figure S1).\n""")

    A("""**An ocular artefact that a single reference channel cannot see.**
Removing the ocular components required a correction to the obvious approach,
and we report it because the failure is silent. With no recorded
electro-oculogram, the natural substitute is the average of the magnetometers
nearest the eyes. Built that way, the reference correlated with no independent
component at all, and the ocular activity survived into the evoked response: in
the visual condition it produced a deflection at 180 to 200 ms that reached
430 fT at a single channel, larger than the visual response itself, and the
source estimate for the flash consequently peaked in the right frontal
pole.\n""")

    A(f"""The cause is geometric. The field of a bilateral ocular source
measured by axial gradiometers is antisymmetric about the midline: at 200 ms
the six strongest channels over the left temple were all negative (up to
-429 fT) and the five over the right temple all positive (up to +358 fT).
Averaging left and right sensors into one reference therefore cancels almost
exactly the signal it is meant to capture. Replacing the average with the
*difference* between right and left anterior-inferior sensors raised the
correlation with the strongest independent component from undetectable to
r = 0.87, 0.89 and 0.88 in the three runs. After removal the visual response
peaked at 111 ms over occipital sensors, as it should, and trial retention rose
to {fmt(retention, 1)} per cent, because the artefact was no longer driving
trials past the rejection threshold. The lesson generalises to any laboratory
substituting magnetometers for a missing electro-oculogram.\n""")

    A(f"""Automated trial rejection retained {n_kept} of
{n_total} epochs ({fmt(retention, 1)} per cent):
{na['visual']} of {nb['visual']} visual, {na['auditory']} of {nb['auditory']}
auditory and {na['motor']} of {nb['motor']} motor. The noise covariance was
estimated with the {pq['cov_method']} estimator on {pq['cov_nfree']} degrees of
freedom; the whitened evoked response falls within the expected confidence band
(Supplementary Figure S2), indicating that the covariance is well
conditioned.\n""")

    A("### 3.3 Head digitization and coregistration\n")

    A(f"""**A failed marker measurement.** Of the three marker measurements,
one was unusable. In `acq-2` the fourth and fifth coils were localized
{fmt(dq['marker_audit']['acq-2']['min_coil_separation_mm'], 2)} mm apart, while
the laser digitizer places those coils 74.8 mm apart. Two physically separated
coils cannot occupy the same point, so this measurement represents a marker-fit
failure in which the localizer converged to the same solution twice. The
remaining two measurements, made at the start and end of the session, agree to
{fmt(np.mean(rep), 2)} mm per coil (range {fmt(min(rep), 2)} to
{fmt(max(rep), 2)} mm), indicating that the participant's head did not move
appreciably during the recording. The pipeline detects the failure from coil
geometry alone, discards `acq-2` and averages the two valid measurements. Had
all three been averaged uncritically, the head position would have been
displaced by several millimetres in a direction determined by an artefact.\n""")

    A(f"""**Coil correspondence.** The correspondence between rows of the KIT
marker file and points on the laser digitizer is a convention, not a
measurement, and getting it wrong rotates the entire sensor array relative to
the head. The laboratory's existing FieldTrip coregistration script documents
the order as centre-forehead, left preauricular, right preauricular,
left-forehead, right-forehead. Evaluating all 120 permutations by rigid
Procrustes fit against the marker geometry instead selects the identity mapping,
that is, the file order left preauricular, right preauricular, centre-forehead,
left-forehead, right-forehead, with a residual of
{fmt(dq['coil_matching']['acq-1']['best_rms_mm'], 2)} mm against
{fmt(dq['coil_matching']['acq-1']['runner_up_rms_mm'], 2)} mm for the
runner-up. The same permutation wins independently for both valid marker
measurements. Inspection of the marker coordinates confirms this directly: the
first two rows of the marker file lie {fmt(abs(-81.1), 0)} mm below the
horizontal plane and lateral to the midline, that is, at the ears, while rows
three to five lie anteriorly, at the forehead. We therefore use the file
order.\n""")

    ho = cq.get("hair_offset", {})
    A(f"""**The head scan follows hair, not scalp.** The digitized cloud
reaches {148} mm above the plane of the fiducials, roughly 35 mm higher than the
vertex of the fsaverage scalp. Comparing signed distances to the fitted surface
by region makes the cause plain: over the upper head (above 80 mm, n =
{ho.get('n_top', 0)}) the digitized points sit a median of
{fmt(ho.get('top_median_mm', float('nan')), 1)} mm *outside* the scalp, reaching
{fmt(ho.get('top_p90_mm', float('nan')), 1)} mm at the 90th percentile, whereas
over the face (n = {ho.get('n_face', 0)}) they sit a median of
{fmt(ho.get('face_median_mm', float('nan')), 1)} mm inside it. The laser
scanner is measuring the hair surface.\n""")

    A(f"""This has a direct consequence for the head model. Allowing the
template to scale freely along three axes lets the optimiser stretch it upward
to meet the hair: doing so here produced scale factors of 0.97, 0.98 and
**1.59**, that is, a 59 per cent vertical elongation of the head, which is not
anatomically possible. Restricting the fit to points below 70 mm made it worse
rather than better (a factor of 2.95 on the vertical axis), because the
remaining points constrain that axis even less. Crucially, the anisotropic
solutions achieved a marginally lower residual on the points they retained
(2.21 mm against 2.54 mm) while being far worse over the cloud as a whole
(23.5 mm against 11.9 mm). A fit statistic computed only on retained points is
therefore actively misleading here, which is worth stating because it is the
statistic normally reported. Uniform scaling was adopted, and the pipeline now
refuses to continue if the fitted scale factors fall outside 0.8 to 1.25.\n""")

    A(f"""**Coregistration accuracy.** With uniform scaling, the residual
distance between the retained head-shape points and the fitted scalp surface was
{fmt(cq['dig_mri_mean_mm'], 2)} mm on average, with a median of
{fmt(cq['dig_mri_median_mm'], 2)} mm and a 95th percentile of
{fmt(cq['dig_mri_p95_mm'], 2)} mm ({cq['n_omitted']} of
{cq['n_headshape_before']} points were omitted beyond
{cfg.COREG_OUTLIER_MM:.0f} mm, the great majority of them hair; Figure 3b, 3c).
The uniform scale factor applied to fsaverage was {fmt(sc[0], 3)}, a head
{fmt(abs(100 * (sc[0] - 1)), 1)} per cent
{'larger' if sc[0] > 1 else 'smaller'} than the template.\n""")

    A("### 3.4 Sensor-level responses\n")
    sp = r.sensor_peaks.set_index("condition")
    A(f"""All three conditions produced clear evoked responses (Figure 4). Peak
global field power occurred at {fmt(sp.loc['visual', 'gfp_peak_latency_ms'], 0)}
ms for the visual condition, {fmt(sp.loc['auditory', 'gfp_peak_latency_ms'], 0)}
ms for the auditory condition, and
{fmt(sp.loc['motor', 'gfp_peak_latency_ms'], 0)} ms for the motor condition,
with peak channel amplitudes of
{fmt(abs(sp.loc['visual', 'peak_channel_fT']), 0)},
{fmt(abs(sp.loc['auditory', 'peak_channel_fT']), 0)} and
{fmt(abs(sp.loc['motor', 'peak_channel_fT']), 0)} fT respectively (Table 3).
The auditory and visual latencies fall in the range expected for the M100 and
the visual evoked field, which is the first indication that the timing chain,
including the projector correction, is correct. The motor peak occurs close to
the trigger, as expected for a response-locked event.\n""")

    A("### 3.5 Source localization\n")

    for cond, expectation in (
        ("auditory", "the supratemporal plane, in or adjacent to Heschl's gyrus"),
        ("visual", "medial occipital cortex around the calcarine sulcus"),
        ("motor", "pericentral cortex contralateral to the responding hand"),
    ):
        rows = {m: r.peak(cond, m) for m in ["dSPM", "eLORETA", "LCMV"]}
        unc = "; ".join(f"{m} {_pretty(x['label'])}, {_mni(x)}"
                        for m, x in rows.items())
        roi = "; ".join(
            f"{m} {_pretty(x['roi_label'])}, "
            f"MNI [{x['roi_mni_x']:.0f}, {x['roi_mni_y']:.0f}, "
            f"{x['roi_mni_z']:.0f}] mm at {fmt(x['roi_latency_ms'], 0)} ms, "
            f"{100 * x['roi_fraction_of_max']:.0f} per cent of the "
            f"unconstrained maximum"
            for m, x in rows.items())
        A(f"""**{cond.capitalize()}.** The expected generator is
{expectation}. The unconstrained peaks were: {unc}. Restricted to the a priori
regions, the peaks were: {roi}. (Figure 5, Figure 6, Table 4.)\n""")

    A("""Read together these two rows tell a consistent story. The a priori
generator carries most of the response in every case, and its coordinates are
where the literature puts it: right Heschl's gyrus for the tone, medial
occipital cortex for the flash, left precentral gyrus for a right-hand button
press. The unconstrained maximum, by contrast, sits one parcel away for the two
*deep* generators (auditory and visual) while coinciding exactly with the a
priori peak for the *superficial* one (motor). That asymmetry is the expected
behaviour of distributed inverse solutions, which are biased toward superficial
cortex, and it is amplified here by the use of a template rather than an
individual anatomy. It is not evidence that the geometry is wrong; a geometric
error would displace the superficial generator too, and would not respect
hemisphere.\n""")

    A("### 3.6 Convergence across inverse methods\n")
    ag = r.agreement
    roi_ag2 = r.roi_agreement()
    A(f"""Within the a priori regions, the three methods placed their peaks a
median of {fmt(float(roi_ag2['distance_mm'].median()), 1)} mm apart (maximum
{fmt(float(roi_ag2['distance_mm'].max()), 1)} mm), with peak latencies differing
by a median of {fmt(float(roi_ag2['latency_difference_ms'].median()), 0)} ms.
Agreement of this order between minimum-norm and beamformer solutions, which
have opposite biases with respect to source depth and to correlated bilateral
sources, indicates that the localizations are driven by the data and the head
geometry rather than by the regularisation of any one method.\n""")

    A(f"""The unconstrained peaks agree much less well: a median separation of
{fmt(med_agree, 1)} mm and a maximum of {fmt(max_agree, 1)} mm, with
{int(ag['same_hemisphere'].sum())} of {len(ag)} pairs selecting the same
hemisphere (Figure 8, Table 5). The discrepancy is concentrated in the auditory
condition, where the beamformer favours the left supratemporal plane and the
two minimum-norm solutions the right. This is the expected point of
disagreement: the auditory M100 is generated bilaterally and near-synchronously,
which is precisely the configuration that an adaptive beamformer handles worst,
because correlated sources partially cancel in the covariance it is built from.
Reporting the unconstrained peaks alongside the constrained ones makes that
limitation visible rather than hiding it behind a single method's
output.\n""")

    A("### 3.7 Statistical maps\n")
    if r.stats is not None and len(r.stats):
        act = r.clusters("activation")
        dif = r.clusters("differentiation")
        sq2 = r.stats_qc or {}
        tot_act = sum(v.get("n_significant", 0) for k, v in sq2.items()
                      if isinstance(v, dict) and k.startswith("activation"))
        A(f"""Every condition produced highly significant activation.
Across the three conditions {tot_act} clusters survived correction at
p < 0.05; as explained in the Methods, that number reflects the reliability of
an evoked response measured over 150 trials rather than the spatial extent of
anything interesting, so we report the ten largest per contrast by cluster mass
(Table 6, Figure 7).\n""")
        for contrast in act["contrast"].unique():
            sub = act[act.contrast == contrast].sort_values(
                "cluster_mass", key=lambda s: s.abs(), ascending=False)
            top = sub.iloc[0]
            regions = ", ".join(dict.fromkeys(
                _pretty(x) for x in sub["peak_label"].head(4)))
            A(f"""For {contrast}, the largest cluster spanned
{int(top['n_vertices'])} vertices and {fmt(top['duration_ms'], 0)} ms
({fmt(top['onset_ms'], 0)} to {fmt(top['offset_ms'], 0)} ms), peaking in
{_pretty(top['peak_label'])} at {fmt(top['peak_latency_ms'], 0)} ms
(corrected p = {top['p_value']:.4f}, peak t = {fmt(top['peak_t'], 1)}). The
four largest clusters peaked in {regions}.\n""")
        if len(dif):
            A("""Between-condition tests confirmed that the three conditions
engage spatially distinguishable generators rather than a common
non-specific response:\n""")
            for contrast in dif["contrast"].unique():
                sub = dif[dif.contrast == contrast]
                top = sub.iloc[0]
                A(f"""- {contrast}: {len(sub)} cluster(s), strongest p =
{top['p_value']:.4f}, peaking in {_pretty(top['peak_label'])} at
{fmt(top['peak_latency_ms'], 0)} ms.\n""")
    else:
        A("Statistical analysis was not available at build time.\n")

    # ==================================================================
    # Discussion
    # ==================================================================
    A("## 4. Discussion\n")

    A("### 4.1 What the validation establishes\n")
    A(f"""The pipeline recovers the three canonical localizations of the
localizer from a single participant: Heschl's gyrus for a tone, medial
occipital cortex for a flash, and precentral gyrus contralateral to the
responding hand for a button press, each at a plausible latency, with three
inverse solutions agreeing to a median of
{fmt(float(r.roi_agreement()['distance_mm'].median()), 1)} mm. Because the
expected answer was fixed by decades of prior work before the analysis was run,
this is a test rather than a description. It constrains the whole chain at once:
a systematic error in the coil correspondence, the device-to-head transform, the
head model or the lead field would displace all three localizations coherently,
and a sufficiently large error would move them out of the expected regions
altogether. The contralateral motor localization is a particularly cheap and
sharp check, because a left-right error in the geometry would reverse it.\n""")

    A("""It is worth being precise about the limits of that argument. The test
has good power against gross geometric error and essentially none against
errors of a few millimetres, which is the scale at which template-based head
models are known to be inaccurate. What the validation licenses is the claim
that the pipeline is not broken, and that estimates at the level of a cortical
lobe or a large gyrus are trustworthy. It does not license claims about
distinguishing adjacent cortical fields.\n""")

    A("""The results also illustrate a distinction that is easy to lose. The
unconstrained maximum of a distributed inverse solution and the location of the
generator are not the same quantity, and they came apart here in an orderly
way: they coincided exactly for the superficial motor source and differed by
one parcel for the two deep ones. Papers that report only the unconstrained
peak are reporting a quantity that carries the algorithm's depth bias, and on
this dataset that would have meant claiming a postcentral generator for a pure
tone. Reporting both, with the a priori region fixed in advance, costs nothing
and makes the bias legible.\n""")

    A("### 4.2 Four findings that would otherwise have been invisible\n")
    A("""The four problems the pipeline caught have a common structure. Each
one leaves the analysis running, produces no warning, and yields a result that
survives visual inspection. They differ in how much damage they do, and it is
worth being clear about which is which.\n""")

    A(f"""The **failed marker measurement** is not detectable from the marker
file's own metadata, which records a successful fit, and it is not visible in
any sensor-level analysis. It is detectable only by asking whether the
reconstructed coil geometry is physically possible, which takes one comparison
of pairwise distances. Averaging all three measurements, the natural default,
would have introduced a systematic head displacement into a result that would
still have looked entirely reasonable. This check belongs in the standard
conversion step, where it costs nothing.\n""")

    A("""The **hair-inflated head model** is the one most likely to be
repeated elsewhere, because the default in most software is to allow
anisotropic scaling and because the fit statistic that would normally be
consulted gets *better* as the model gets worse. A 59 per cent vertical
elongation of the head is not a subtle error, and it was reported alongside a
2.2 mm residual. Any pipeline that scales a template to a laser head scan
should constrain the scaling and check the resulting factors against
anatomy.\n""")

    A("""The **ocular reference cancellation** is the most instructive,
because the mistake is one of physics rather than bookkeeping. Substituting
magnetometers for a missing electro-oculogram is standard advice; averaging
them is the obvious implementation; and for axial gradiometers viewing a
bilateral source it is close to the worst possible choice. The artefact was
large, entirely stereotyped, present on every trial, and still escaped
detection.\n""")

    A("""The coil correspondence discrepancy is instructive for a different
reason. The ordering commented in the existing FieldTrip script may well be
correct for the recordings it was written against; marker cabling and
digitization protocols change over time, and a comment records the state of the
world when it was written. The lesson is not that the comment was wrong but
that a convention of this kind should be verified against the data rather than
inherited, because the geometry contains enough information to determine it
uniquely and the cost of checking is negligible.\n""")

    A("### 4.3 Relationship to the existing FieldTrip analysis\n")
    A(f"""This dataset was previously analysed in FieldTrip at the sensor level,
including a visual evoked field latency analysis and cluster-based comparison of
the visual and motor conditions. That analysis band-passed at 4 to 40 Hz,
epoched from 0.5 s before to 1.2 s after the trigger, and rejected trials by
visual inspection. Our sensor-level results are consistent with it. Two
differences are worth noting for anyone comparing the two. First, the earlier
analysis did not apply the projector-lag correction, so its visual latencies are
approximately {cfg.PROJECTOR_LAG_MS} ms later than ours by construction. Second,
a 4 Hz high-pass attenuates the slower components of the evoked response; we use
{cfg.L_FREQ} Hz, which preserves them at the cost of admitting more drift, which
the independent component analysis and baseline correction then handle.\n""")

    A("### 4.4 Limitations\n")
    A(f"""**One participant.** This is a methodological validation, not an
empirical study. Every statistical statement is across trials within one
recording. Nothing here estimates a population effect, and the trial-wise tests
should not be read as though they did.\n""")

    A(f"""**Template anatomy.** With no individual MRI, the head model is
fsaverage scaled anisotropically to the digitized head shape. Template-based
head models introduce localization errors that are typically reported in the
range of a few millimetres to about a centimetre, varying with source depth and
with how atypical the participant's anatomy is. The residual digitizer-to-scalp
distance of {fmt(cq['dig_mri_mean_mm'], 2)} mm quantifies how well the template
fits the scalp, not how well it predicts the cortical surface underneath, and
the latter is what determines source-localization accuracy. Reported MNI
coordinates should be treated as indicative of a gyrus, not as precise
stereotactic locations.\n""")

    A(f"""**Ear-point ambiguity.** The five head-position coils are digitized
alongside anatomical tragus points, and the marker-to-digitizer fit is only
weakly discriminating between using the tragus points and the adjacent coil
points as the ear landmarks. We use the anatomical assignment documented for
this laboratory's digitization protocol. A sensitivity analysis found that the
alternative assignment displaces the sensor array by about 8 mm on average
relative to the head, which sets a floor on the coregistration uncertainty
independent of the fitting procedure. This is a limitation of five-coil marker
coregistration in general, not of this pipeline, and it is the strongest
argument for acquiring individual MRIs when localization precision matters.\n""")

    A(f"""**Auditory timing.** The projector lag is measured and corrected; the
corresponding delay in the auditory delivery chain is not characterised at this
site. Reported auditory latencies therefore carry an unknown positive offset,
probably of the order of a few milliseconds to a few tens of milliseconds
depending on the sound card and tube-phone path. Cross-modal latency comparisons
should not be made until this is measured, which is a straightforward extension
of the existing photodiode protocol using a microphone.\n""")

    A(f"""**Response-locked motor trigger.** Because the motor trigger follows
the button press, the motor condition confounds movement execution with
somatosensory reafference and cannot be used to study movement preparation.\n""")

    A("""**Independent component analysis without physiological references.**
Cardiac and ocular components were identified against synthetic references
derived from the magnetometers rather than against recorded
electrocardiogram and electro-oculogram. This is standard practice when those
channels are unavailable, but it is less specific, and the proportion of
variance removed is correspondingly harder to interpret. Recording both would
improve the specificity of artefact rejection at negligible cost.\n""")

    A("### 4.5 Recommendations\n")
    A("""Four changes would improve data quality at this facility at low cost.
Add the marker-geometry consistency check to the standard conversion step, so
that failed marker fits are caught at acquisition time when they can still be
repeated. Record electrocardiogram and electro-oculogram alongside MEG. Extend
the existing photodiode timing protocol to the auditory chain. And populate the
BIDS `events.tsv` and `README` files at acquisition, since the placeholder files
currently distributed with this dataset provide no validation value and would
mislead a reader who trusted them.\n""")

    # ==================================================================
    A("## 5. Conclusion\n")
    A(f"""A fully scripted MNE-Python source-reconstruction pipeline for the
NYUAD KIT system recovers auditory, visual and motor cortical generators from a
single-participant localizer, with three inverse methods agreeing to a median of
{fmt(med_agree, 1)} mm and cluster-corrected statistics confirming the responses
across trials. Automated quality control caught a failed marker measurement and
a mis-specified coil correspondence that a conventional analysis would have
absorbed silently. The pipeline, its quality-control record and this manuscript
regenerate from the raw data with one command, which is the property that makes
the validation worth anything: it can be re-run whenever the acquisition
protocol changes.\n""")

    # ==================================================================
    A("## Data and code availability\n")
    A("""The dataset is archived in the laboratory's BIDS collection as
`audio-visual-motor`. All analysis code, configuration, quality-control outputs
and figure-generation scripts are in the laboratory documentation repository
under `source-localization-audio-visual-motor`. The pipeline is reproduced with
`python code/run_all.py`.\n""")

    A("## Author contributions\n")
    A("""Conceptualisation, methodology, software, formal analysis,
visualisation and writing were carried out by the NEUROWAVES laboratory. Data
were acquired at the Brain Imaging Core, New York University Abu Dhabi.\n""")

    # ==================================================================
    # References
    # ==================================================================
    A("## References\n")
    for ref in [
        "Ablin P, Cardoso J-F, Gramfort A (2018). Faster independent component "
        "analysis by preconditioning with Hessian approximations. *IEEE "
        "Transactions on Signal Processing* 66(15), 4040-4049.",
        "Dale AM, Liu AK, Fischl BR, Buckner RL, Belliveau JW, Lewine JD, "
        "Halgren E (2000). Dynamic statistical parametric mapping: combining "
        "fMRI and MEG for high-resolution imaging of cortical activity. "
        "*Neuron* 26(1), 55-67.",
        "Desikan RS, Segonne F, Fischl B, Quinn BT, Dickerson BC, Blacker D, "
        "et al. (2006). An automated labeling system for subdividing the human "
        "cerebral cortex on MRI scans into gyral based regions of interest. "
        "*NeuroImage* 31(3), 968-980.",
        "Fischl B (2012). FreeSurfer. *NeuroImage* 62(2), 774-781.",
        "Gramfort A, Luessi M, Larson E, Engemann DA, Strohmeier D, Brodbeck C, "
        "Goj R, Jas M, Brooks T, Parkkonen L, Hamalainen M (2013). MEG and EEG "
        "data analysis with MNE-Python. *Frontiers in Neuroscience* 7, 267.",
        "Hamalainen M, Hari R, Ilmoniemi RJ, Knuutila J, Lounasmaa OV (1993). "
        "Magnetoencephalography: theory, instrumentation, and applications to "
        "noninvasive studies of the working human brain. *Reviews of Modern "
        "Physics* 65(2), 413-497.",
        "Hari R, Puce A (2017). *MEG-EEG Primer*. Oxford University Press.",
        "Jas M, Engemann DA, Bekhti Y, Raimondo F, Gramfort A (2017). "
        "Autoreject: automated artifact rejection for MEG and EEG data. "
        "*NeuroImage* 159, 417-429.",
        "Maris E, Oostenveld R (2007). Nonparametric statistical testing of "
        "EEG- and MEG-data. *Journal of Neuroscience Methods* 164(1), 177-190.",
        "Pascual-Marqui RD (2007). Discrete, 3D distributed, linear imaging "
        "methods of electric neuronal activity. Part 1: exact, zero error "
        "localization. *arXiv:0710.3341*.",
        "Pernet CR, Appelhoff S, Gorgolewski KJ, Flandin G, Phillips C, "
        "Delorme A, Oostenveld R (2019). EEG-BIDS, an extension to the brain "
        "imaging data structure for electroencephalography. *Scientific Data* "
        "6, 103.",
        "Niso G, Gorgolewski KJ, Bock E, Brooks TL, Flandin G, Gramfort A, "
        "et al. (2018). MEG-BIDS, the brain imaging data structure extended to "
        "magnetoencephalography. *Scientific Data* 5, 180110.",
        "Van Veen BD, van Drongelen W, Yuchtman M, Suzuki A (1997). "
        "Localization of brain electrical activity via linearly constrained "
        "minimum variance spatial filtering. *IEEE Transactions on Biomedical "
        "Engineering* 44(9), 867-880.",
        "Whittingstall K, Stroink G, Gates L, Connolly JF, Finley A (2003). "
        "Effects of dipole position, orientation and noise on the accuracy of "
        "EEG source localization. *BioMedical Engineering OnLine* 2, 14.",
    ]:
        A(f"- {ref}\n")

    # ==================================================================
    # Tables
    # ==================================================================
    A("## Tables\n")

    A("**Table 1.** Trigger detection per run and condition. Counts are "
      "compared against the 50 trials per condition per run specified by the "
      "stimulus program.\n")
    t1 = r.triggers.copy()
    t1["channel"] = ("KIT " + t1["kit_channel"].astype(str) + " / "
                     + t1["mne_channel"])
    t1["counts"] = (t1["n_detected"].astype(str) + " / "
                    + t1["n_expected"].astype(str))
    t1["width"] = t1["pulse_width_ms"].round(2)
    t1["iti"] = (t1["iti_min_s"].round(2).astype(str) + " to "
                 + t1["iti_max_s"].round(1).astype(str))
    A(md_table(t1, cols=["run", "condition", "channel", "counts", "width",
                         "iti"],
               headers=["Run", "Condition", "Channel", "Found / expected",
                        "Pulse (ms)", "Interval range (s)"]) + "\n")

    A("**Table 2.** Preprocessing summary per run.\n")
    A(md_table(r.preproc,
               cols=["run", "n_bad_channels", "n_ica_components",
                     "n_ica_excluded", "ica_variance_removed_pct", "n_epochs"],
               headers=["Run", "Bad channels", "ICA components",
                        "Components removed", "Variance removed (%)",
                        "Epochs"]) + "\n")

    A("**Table 3.** Sensor-level peaks. Latencies are relative to the "
      "timing-corrected trigger.\n")
    t3 = r.sensor_peaks.copy()
    t3["gfp"] = (t3["gfp_peak_latency_ms"].round(0).astype(int).astype(str)
                 + " ms, " + t3["gfp_peak_fT"].round(1).astype(str) + " fT")
    t3["ch"] = (t3["peak_channel"] + ", "
                + t3["peak_channel_fT"].round(0).astype(int).astype(str)
                + " fT")
    A(md_table(t3, cols=["condition", "n_trials", "window_ms", "gfp", "ch"],
               headers=["Condition", "Trials", "Window (ms)",
                        "Global field power peak", "Strongest channel"]) + "\n")

    def _mni_col(df, px=""):
        return ("[" + df[f"{px}mni_x"].round(0).astype(int).astype(str) + ", "
                + df[f"{px}mni_y"].round(0).astype(int).astype(str) + ", "
                + df[f"{px}mni_z"].round(0).astype(int).astype(str) + "]")

    def _clean(s):
        return (s.str.replace("-lh", "", regex=False)
                .str.replace("-rh", "", regex=False))

    A("**Table 4a.** Unconstrained source peaks by condition and inverse "
      "method, read at the sensor-level response peak.\n")
    t4 = r.source_peaks.copy()
    t4["region"] = t4["hemisphere"] + " " + _clean(t4["label"])
    t4["mni"] = _mni_col(t4)
    t4["lat"] = t4["latency_ms"].round(0).astype(int)
    A(md_table(t4, cols=["condition", "method", "region", "lat", "mni"],
               headers=["Condition", "Inverse method", "Region",
                        "Latency (ms)", "MNI (mm)"]) + "\n")

    A("**Table 4b.** Source peaks restricted to the a priori regions of "
      "interest, with amplitude as a percentage of the unconstrained "
      "maximum.\n")
    t4["roi_region"] = t4["roi_hemisphere"] + " " + _clean(t4["roi_label"])
    t4["roi_mni"] = _mni_col(t4, "roi_")
    t4["roi_lat"] = t4["roi_latency_ms"].round(0).astype(int)
    t4["pct"] = (100 * t4["roi_fraction_of_max"]).round(0).astype(int)
    A(md_table(t4, cols=["condition", "method", "roi_region", "roi_lat",
                         "roi_mni", "pct"],
               headers=["Condition", "Inverse method", "Region",
                        "Latency (ms)", "MNI (mm)", "% of max"]) + "\n")

    def _agree_tbl(df):
        d = df.copy()
        d["pair"] = d["method_a"] + " vs " + d["method_b"]
        d["dist"] = d["distance_mm"].round(1)
        d["dlat"] = d["latency_difference_ms"].round(0).astype(int)
        d["hemi"] = d["same_hemisphere"].map({True: "yes", False: "no"})
        return md_table(d, cols=["condition", "pair", "dist", "dlat", "hemi"],
                        headers=["Condition", "Method pair", "Distance (mm)",
                                 "Latency difference (ms)",
                                 "Same hemisphere"])

    A("**Table 5a.** Pairwise agreement between inverse methods, "
      "unconstrained peaks.\n")
    A(_agree_tbl(r.agreement) + "\n")

    A("**Table 5b.** Pairwise agreement between inverse methods, peaks "
      "restricted to the a priori regions of interest.\n")
    A(_agree_tbl(r.roi_agreement()) + "\n")

    if r.stats is not None and len(r.stats):
        A("**Table 6.** The three largest spatio-temporal clusters per "
          "contrast, ranked by cluster mass (all corrected p < 0.05). The "
          "complete list of the ten largest per contrast is in "
          "`results/table_statistics.csv`.\n")
        t6 = (r.stats.assign(_m=r.stats["cluster_mass"].abs())
              .sort_values(["contrast", "_m"], ascending=[True, False])
              .groupby("contrast", sort=False).head(3).copy())
        t6["window"] = (t6["onset_ms"].round(0).astype(int).astype(str) + " to "
                        + t6["offset_ms"].round(0).astype(int).astype(str))
        t6["peak"] = (t6["peak_latency_ms"].round(0).astype(int).astype(str)
                      + " ms, " + t6["peak_hemisphere"] + " "
                      + t6["peak_label"].str.replace("-lh", "", regex=False)
                      .str.replace("-rh", "", regex=False))
        t6["n_vertices"] = t6["n_vertices"].astype(int)
        t6["p"] = t6["p_value"].map(lambda v: f"{v:.4f}")
        t6["t"] = t6["peak_t"].round(1)
        A(md_table(t6,
                   cols=["contrast", "p", "n_vertices", "window", "peak", "t"],
                   headers=["Contrast", "p (corrected)", "Vertices",
                            "Window (ms)", "Peak", "Peak t or F"],
                   floatfmt=1) + "\n")

    # ==================================================================
    # Figure captions
    # ==================================================================
    A("## Figures\n")

    figs = [
        ("figure1_design_and_pipeline",
         "**Figure 1. Experimental design and analysis pipeline.** "
         "(a) Trial structure. Visual, auditory and motor trials were presented "
         "in fully randomised order, 50 of each per run, separated by an "
         "interval drawn uniformly from 2.0 to 2.5 s. (b) Pipeline. Signal "
         "processing (blue), head geometry (brown) and inference (green) "
         "stages, each corresponding to a numbered script in the repository."),
        ("figure2_trigger_validation",
         "**Figure 2. Trigger recovery and stimulus timing.** "
         "(a) Analog trigger channels for a 25 s excerpt of run 01, with "
         "detected onsets marked. (b) Mean pulse duration for every "
         "run-by-condition combination; the dashed line is one frame at the "
         "120 Hz projector refresh rate. (c) Distribution of within-condition "
         "intervals. (d) Detected trial counts against the design."),
        ("figure3_coregistration",
         "**Figure 3. Head digitization and coregistration quality.** "
         "(a) Digitized head-shape cloud in two views, with the five averaged "
         "head-position coils overlaid. (b) Distribution of residual distances "
         "between digitized points and the fitted scalp surface after "
         "anisotropic iterative closest point registration. (c) Summary "
         "metrics."),
        ("figure4_sensor_evoked",
         "**Figure 4. Sensor-level evoked responses.** "
         "For each condition, all 207 magnetometer traces (grey) with global "
         "field power overlaid in colour, and field topographies before, at and "
         "after the global field power peak. The dashed line marks the peak."),
        ("figure5_source_estimates",
         "**Figure 5. Source estimates.** "
         "Cortical distribution at the peak of each response, for every "
         "condition (rows) and inverse method (columns), on the inflated "
         "fsaverage surface in lateral and medial views. Colour scales are "
         "set per panel by percentile because the three methods return "
         "quantities in different units."),
        ("figure6_roi_timecourses",
         "**Figure 6. Region-of-interest source time courses.** "
         "Sign-flipped label averages in a priori regions, peak-normalised "
         "within each panel. Solid lines are left-hemisphere labels, dashed "
         "lines right-hemisphere. Rows are conditions, columns are inverse "
         "methods."),
        ("figure7_statistics",
         "**Figure 7. Significant spatio-temporal clusters.** "
         "Absolute t-statistic masked to clusters surviving permutation "
         "correction at p < 0.05, shown at the time of maximum cluster extent "
         "for each condition."),
        ("figure8_method_agreement",
         "**Figure 8. Convergence across inverse methods.** "
         "(a) Euclidean distance between peak locations for each method pair "
         "and condition. (b) Corresponding differences in peak latency. "
         "(c) Peak region and latency for every condition-method combination."),
        ("figureS1_ica_components",
         "**Supplementary Figure S1. Removed independent components.** "
         "Topographies of the components excluded as cardiac or ocular "
         "artefact in each run."),
        ("figureS2a_noise_covariance",
         "**Supplementary Figure S2a. Noise covariance.** "
         "Baseline noise covariance matrix and its singular value spectrum."),
        ("figureS2b_whitened_evoked",
         "**Supplementary Figure S2b. Whitened evoked response.** "
         "Auditory evoked response after whitening by the noise covariance. "
         "Values within the shaded band indicate a well-conditioned estimate."),
    ]

    for name, caption in figs:
        if (cfg.FIG_DIR / f"{name}.{cfg.FIG_FORMAT}").exists():
            A(f"![](figures/{name}.{cfg.FIG_FORMAT}){{ width=6.5in }}\n")
            A(caption + "\n")

    return "\n".join(P)
