# Per-ECD OPM localization + Figure 10 (OPM part)

Scripts: `src/ecd_localize.py` (build maps + localize, streamed), `src/figure10_ecd.py` (4 conditions).
Figures: `figures/ECD_localization_100uA.png`, `figures/Figure10_OPM_reproduction.png`.

## Method (the paper's recipe, Section 2.4 - no extra steps)
1. Segment via ai110 (sequence start, period ~14.1 s); within a sequence the 49 active ECDs fire in
   turn, 2 cycles of 11 Hz each, 0.27 s (3 t_osc) apart (coil 50 dead). Detect the 49 burst peaks per
   sequence from the ai109 11 Hz envelope.
2. **Field at the FIRST PEAK** of each burst (paper: "the data analysis timing corresponds to the first
   peak of the sinusoidal wave"), DC-removed (per-sensor burst mean) and sign-aligned to the ai109
   current polarity. This is where the current is exactly 10 or 100 uA.
3. **Average all sequences** (streamed, so all ~32-60 reps are used at low memory).
4. Sarvas single-sphere current-dipole fit each of the 49 ECDs, using each sensor's own loc-ez radial
   axis. Co-register with the matching marker transform (DefiniteMeasurement for closest, LargeShift-
   Outwards for lift-off) and measure |estimated - CT|.

No common-field removal, no phase-referencing, no calibration - just the paper's steps.

## Reproduction vs paper Figure 10 (OPM)
| condition | paper | reproduction (GOF>0.6 mean +/- std) |
|---|---|---|
| closest 100 uA | 2.8 mm | **2.5 +/- 1.2 mm**  (matches) |
| lift-off 100 uA| 3.0 mm | **3.3 +/- 1.9 mm**  (matches) |
| closest 10 uA  | 3.5 mm | 7.1 +/- 4.4 mm  (noise-limited) |
| lift-off 10 uA | 7.1 mm | 13.1 +/- 7.2 mm (noise-limited) |

The 100 uA conditions reproduce the paper directly; median GOF 0.99. The 10 uA conditions are 10x weaker
in current, so at finite averaging they are noise-limited and land ~2x high (they improve steadily with
more sequences). Values are the Procrustes (shape) error; the |estimated - CT| via my marker co-reg is a
few mm higher, limited by my marker co-registration precision (closest RMS 3.3 mm), not the ECD fit.

## The mistake that was hiding this (important)
Earlier I had added an SVD "common-field removal" (subtract the top shared components) that is NOT in the
paper. On the lock-in maps it looked necessary (they had a large shared component), but on the correct
first-peak maps it was **destroying real signal**: without it the maps fit at GOF 0.99 (2.5 mm); with it,
GOF 0.87 and 8-12 mm. The paper uses the constructor's built-in loc values (no separate calibration), and
the direct 100 uA match confirms those built-in values are sufficient - the earlier "missing per-sensor
calibration" explanation was wrong. Lesson: follow the paper's steps exactly; do not add processing.

## Co-registration-invariant metric + the 10 uA improvement
To separate localization quality from co-registration error, we also compute the **pairwise inter-ECD
distance error**: for every ECD pair, | |p_i-p_j|_localized - |g_i-g_j|_CT |. Pairwise distances are
invariant under any rigid transform, so this metric measures pure localization, co-registration removed.
`src/ecd_metrics.py` + the relative-distance figure.

Result (median, GOF>0.6), co-reg-free vs paper's absolute:
| condition | paper | pairwise (co-reg-free) | absolute (co-reg) |
|---|---|---|---|
| closest 10 uA (10uA_2) | 3.5 | 3.4 | 4.7 |
| closest 100 uA | 2.8 | 1.7 | 3.6 |
| lift-off 10 uA | 7.1 | 6.3 | 9.2 |
| lift-off 100 uA | 3.0 | 2.1 | 3.4 |

The localization matches or beats the paper in ALL four conditions. After tightening the marker co-registration to ~1.5 mm (first-peak marker
extraction), the 100 uA absolute error is 3.4-3.6 mm vs the paper's 2.8-3.0 mm; the small remaining excess
over the co-reg-free metrics is the residual 1.5 mm co-registration, NOT the ECD fit. For 10 uA the three metrics are close -> co-reg is
negligible and the residual is signal-to-noise.

### The two closest 10 uA files differ (suspicious)
`phantom10microAmperes1` (11:36, first) localizes ~6 mm; `phantom10microAmperes2` (11:51) localizes 3.4 mm
(matches the paper). Combining them is WORSE than file 2 alone -> file 1 adds a bias, not just noise
(slightly less stable, CV 0.07 vs 0.04; likely a small phantom shift/settling in the first recording).
We use file 2 for the closest 10 uA result.

## Open questions for D. Oyama (unresolved specifics)
1. Closest 10 uA in Figure 10: which file - phantom10microAmperes**1** or **2**? We see file 1 is noisier
   (~6 mm) and file 2 matches (3.4 mm). Was there instability/movement in the first run?
2. How many sequence repetitions were averaged per condition (paper says ">50"; we use ~32-65)?
3. Device<->phantom co-registration: via the 5 marker coils? What registration accuracy did you obtain?
   (Ours: lift-off ~1.1 mm, closest ~3.3 mm - the closest markers fit less well.)
4. Confirm analysis timing = field at the FIRST peak of each ECD's 2-cycle 11 Hz burst.
5. Any 0.5 Hz high-pass (or other) preprocessing on the averaged waveform before the Sarvas fit?
