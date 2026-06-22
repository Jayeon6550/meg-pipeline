// =============================================================================
//  SAMBA x MEG 2026 - Conference Poster (A0 portrait)
//  Benchmarking SQUID and OPM Magnetoencephalography with a Dry Phantom
//
//  Built automatically by GitHub Actions (see
//  .github/workflows/build-samba-poster.yml). No local build required.
//
//  To preview locally if you have Typst installed:
//      typst compile --root ../../../.. poster.typ
// =============================================================================

#import "../../../_templates/typst/nyuad-poster.typ": *

#show: nyuad-poster.with(
  title: "Benchmarking SQUID and OPM Magnetoencephalography with a Dry Phantom: Source Localization Accuracy and Its Dependence on Sensor Count",
  authors: [
    Hadi Zaatiti#super[1\*]  #h(20pt)
    Daisuke Oyama#super[2]  #h(20pt)
    Yoshiaki Adachi#super[2]
  ],
  affiliations: [
    #super[1] Biomedical Imaging Core & NeuroWaves MEG Laboratory, New York University Abu Dhabi, UAE
    #h(14pt)·#h(14pt)
    #super[2] Applied Electronics Laboratory, Kanazawa Institute of Technology, Japan
  ],
  conference: "SAMBA × MEG · University of Salzburg · 2 to 3 July 2026",
  contact: [*Presenting author:* hz3752\@nyu.edu],
  logo-width: 460pt,
)

// ------------------------------------------------------------------ Abstract
#section("Abstract")[
  #set text(size: 25pt)
  Magnetoencephalography (MEG) noninvasively records the magnetic fields of
  neuronal activity using either established cryogenic SQUID sensors or emerging
  optically pumped magnetometers (OPMs), which need no cooling and can sit closer
  to the scalp. Human comparisons are confounded by physiology, so we benchmarked
  both technologies on a dry phantom emulating 50 equivalent current dipoles
  (ECDs), measured by both a SQUID (Kanazawa Institute of Technology) and an OPM
  sensor system (HEDscan) in the same shielded room at NYU Abu Dhabi. Drive
  currents of 10 and 100 µA varied signal to noise ratio; sources were
  reconstructed with the Sarvas formula and scored against CT calibrated ECD
  positions. Placing OPMs closer to the source gave a peak signal 3 to 4× larger
  than SQUID (6.6 vs 2.2 pT), yet OPM localization error was about three times
  larger: 3.48 ± 0.58 mm versus 1.07 ± 0.17 mm at 10 µA, and 2.77 versus 0.74 mm
  at 100 µA. Controlled analyses showed this gap was not explained by signal to
  noise ratio, channel count, or spatial coverage; a 90 channel SQUID subset still
  reached 1.56 mm, and only around 40 SQUID channels were needed to match the 90
  channel OPM accuracy (3.13 mm), implicating OPM sensor array calibration as the
  dominant factor. A companion study resampling subsets of 30 to 90 of the 96 OPM
  sensors characterizes how accuracy improves and plateaus with array size,
  guiding cost effective, incrementally expandable OPM MEG. A dry phantom thus
  offers a reproducible, physiology free benchmark for cross technology
  comparison, identifying calibration, rather than noise or sensor count, as the
  key lever for improving OPM source localization.
  #v(6pt)
  #text(size: 22pt)[*Keywords:* magnetoencephalography; SQUID; optically pumped
    magnetometers; dry phantom; source localization; sensor array scalability]
]

// ------------------------------------------------------------------ Two columns
#two-col(
  left: [
    #section("Background")[
      Magnetoencephalography (MEG) noninvasively records the weak magnetic fields
      of neuronal activity. Two sensor technologies dominate: the established
      cryogenic *SQUID* and the emerging *optically pumped magnetometer (OPM)*,
      which needs no liquid helium cooling and can sit closer to the scalp.

      Prior SQUID versus OPM comparisons rely on human data, where physiology
      confounds a fair hardware level assessment. We use a *dry phantom* to deliver
      a reproducible, physiology free benchmark for cross technology comparison.
    ]

    #section("Methods")[
      A dry phantom emulating *50 equivalent current dipoles (ECDs)* on a 65 mm
      sphere was measured by a *202 channel axial gradiometer SQUID* and a
      *90 channel OPM* system (HEDscan, FieldLine) in the *same shielded room* at
      NYUAD, on the same day.

      Drive currents of *10 µA* and *100 µA* varied SNR. Sources were reconstructed
      with the *Sarvas formula* and scored against *CT calibrated* ECD positions.
    ]

    #section("Experimental setup")[
      #grid(
        columns: (1fr, 1fr),
        column-gutter: 14pt,
        figure-card(
          image("assets/fig_msr.jpg", width: 100%),
          caption: [OPM (left) and SQUID (right) systems in one shielded room.],
        ),
        figure-card(
          image("assets/fig_phantom.png", width: 100%),
          caption: [Dry phantom: 50 triangular coils (KIT).],
        ),
      )
      *Sensor to source distance:* 54.6 mm (SQUID) vs 25.1 mm (OPM, closest).
    ]

    #section("Significance")[
      Among the first phantom based, physiology free comparisons of SQUID and OPM
      MEG on identical sources, published open access in *Sensors* (2025). The dry
      phantom isolates hardware and reconstruction effects from biological
      variability, providing a clean and repeatable reference for benchmarking new
      sensor arrays across laboratories and over time.
    ]

    #section("Practical guidance")[
      For laboratories scaling modular OPM arrays, accuracy improves with sensor
      count but plateaus, so most of the benefit is reached well before the full
      array. Calibration quality, not channel count, sets the ceiling on OPM
      localization. Investing in accurate per sensor position, orientation and gain
      calibration yields larger gains than simply adding more sensors.
    ]
  ],

  right: [
    #section("Results: phantom comparison")[
      #grid(
        columns: (1fr, 1fr),
        column-gutter: 14pt,
        figure-card(
          image("assets/chart_signal.png", width: 100%),
          caption: [Peak signal amplitude (10 µA).],
        ),
        figure-card(
          image("assets/chart_error.png", width: 100%),
          caption: [Source localization error by drive current.],
        ),
      )
      OPMs placed closer to the source give a *3 to 4× larger* peak signal
      (6.6 vs 2.2 pT), yet localize *about 3× less accurately*: 3.48 ± 0.58 mm vs
      1.07 ± 0.17 mm at 10 µA, and 2.77 vs 0.74 mm at 100 µA.
    ]

    #highlight[
      *Key finding.* Stronger OPM signals do *not* translate into better
      localization. The accuracy gap persists across drive currents.
    ]

    #section("Why is OPM error larger?")[
      Controlled analyses ruled out the obvious suspects. The gap is *not* from
      SNR (it persists at 100 µA), *nor* channel count (a 90 channel SQUID subset
      reached 1.56 mm, and only around 40 SQUID channels matched the 90 channel OPM
      accuracy, 3.13 vs 3.48 mm), *nor* spatial coverage. The dominant remaining
      factor is *OPM sensor array calibration*, namely per sensor position,
      orientation and gain.
    ]

    #section("Results: scaling the OPM array")[
      #figure-card(
        image("assets/chart_scaling.png", width: 100%),
        caption: [Companion study: subsets of 30 to 90 of 96 OPM sensors (×8
          arrangements) characterize how accuracy improves and plateaus with array
          size, guiding cost effective, incrementally expandable OPM MEG.],
      )
    ]
  ],
)

// ------------------------------------------------------------- Conclusions (full width)
#section("Conclusions")[
  A dry phantom delivers a reproducible, physiology free benchmark for cross
  technology MEG comparison. OPMs produce markedly stronger signals but currently
  trail SQUID in localization accuracy, with *sensor array calibration*, not noise
  or channel count, the decisive factor. Quantifying the accuracy versus sensor
  count tradeoff gives laboratories practical guidance for scaling modular OPM
  arrays, and establishes the dry phantom as a shared reference for benchmarking
  future sensor technologies under identical, physiology free conditions.
]

// Push the reference strip to the very bottom of the page.
#v(1fr)

// ------------------------------------------------------------------ Footer note
#block(
  width: 100%,
  fill: tint,
  inset: 14pt,
  radius: 6pt,
)[
  #set text(size: 18pt, fill: muted)
  *Reference.* Oyama, D. & Zaatiti, H. Phantom Based Approach for Comparing
  Conventional and Optically Pumped Magnetometer Magnetoencephalography Systems.
  _Sensors_ *2025*, 25(7), 2063. doi:10.3390/s25072063 (CC BY).
  #linebreak()
  *Acknowledgment.* This study utilized resources from the Core Technology
  Platforms and the Center for Research Computing at NYUAD. We sincerely thank
  Haidee Paterson and Osama Abdullah from the Core Technology Platforms at NYUAD
  for their invaluable support during data acquisition. We also appreciate the
  members of the Applied Electronics Laboratory at Kanazawa Institute of
  Technology for their contribution to building and maintaining the SQUID-MEG
  system.
]
