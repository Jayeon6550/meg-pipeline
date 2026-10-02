// =============================================================================
//  NYUAD Typst Poster Template
//  Bio-Medical Imaging Core & NeuroWaves MEG Laboratory
//  New York University Abu Dhabi
// -----------------------------------------------------------------------------
//  A reusable, dependency-free academic poster template.
//  Designed for large-format conference posters (default: A0 portrait).
//
//  Usage (from a sibling poster file):
//
//     #import "../../../_templates/typst/nyuad-poster.typ": *
//
//     #show: nyuad-poster.with(
//       title:        "My Poster Title",
//       authors:      [Jane Doe#super[1]#super[\*], John Roe#super[2]],
//       affiliations: [#super[1] NYU Abu Dhabi  ·  #super[2] Partner Lab],
//       conference:   "Conference Name · City · Dates",
//       contact:      [Presenting author: presenter@nyu.edu],
//     )
//
//     // body: build the layout with the provided helpers
//     #section("Abstract")[ ... ]
//     #two-col(
//       left:  [ #section("Background")[ ... ] ],
//       right: [ #section("Results")[ ... ] ],
//     )
//
//  Helpers exported: section, figure-card, highlight, metric-card,
//  metrics-row, two-col.
//
//  Notes
//  -----
//  * `logo` path resolves relative to THIS template file. The default points to
//    the bundled NYUAD logo, so most posters need not set it.
//  * The template is self-contained (no @preview package imports) so it builds
//    in CI without fetching anything from the Typst Universe.
// =============================================================================

// ----- NYUAD brand palette ---------------------------------------------------
#let nyu-violet   = rgb("#57068c")   // primary NYU violet
#let nyu-violet-2 = rgb("#8e44d8")   // brighter accent
#let nyu-violet-3 = rgb("#b07fe0")   // light accent
#let tint         = rgb("#f4eefb")   // very light violet section background
#let ink          = rgb("#1a1a1a")   // body text
#let muted        = rgb("#5a5a5a")   // captions / secondary text

// ----- A section block with a violet heading bar -----------------------------
#let section(title, body) = block(
  width: 100%,
  breakable: false,
  inset: 0pt,
  below: 30pt,
)[
  #block(
    width: 100%,
    fill: nyu-violet,
    inset: (x: 18pt, y: 12pt),
    radius: (top: 6pt),
    below: 0pt,
  )[
    #text(fill: white, weight: "bold", size: 33pt)[#title]
  ]
  #block(
    width: 100%,
    fill: tint,
    inset: 18pt,
    radius: (bottom: 6pt),
    stroke: (paint: nyu-violet-3, thickness: 0.8pt),
    above: 0pt,
  )[
    #set text(fill: ink, size: 26pt)
    #set par(justify: true, leading: 0.65em)
    #body
  ]
]

// ----- A framed figure card with a caption -----------------------------------
#let figure-card(img, caption: none) = block(
  width: 100%,
  breakable: false,
  below: 12pt,
)[
  #box(
    width: 100%,
    clip: true,
    radius: 4pt,
    stroke: (paint: nyu-violet-3, thickness: 0.8pt),
  )[#img]
  #if caption != none {
    v(6pt)
    text(size: 21pt, style: "italic", fill: muted)[#caption]
  }
]

// ----- A highlighted callout / key-finding strip -----------------------------
#let highlight(body) = block(
  width: 100%,
  fill: nyu-violet,
  inset: 14pt,
  radius: 6pt,
  below: 16pt,
)[
  #set text(fill: white, size: 28pt, weight: "medium")
  #body
]

// ----- A single metric / headline-number card --------------------------------
#let metric-card(value, label) = block(
  width: 100%,
  fill: tint,
  inset: 14pt,
  radius: 6pt,
  stroke: (paint: nyu-violet-3, thickness: 0.8pt),
)[
  #text(size: 38pt, weight: "bold", fill: nyu-violet)[#value]
  #linebreak()
  #text(size: 16pt, fill: muted)[#label]
]

// ----- A row of metric cards (pass (value, label) pairs) ---------------------
#let metrics-row(..items) = {
  let cards = items.pos()
  grid(
    columns: (1fr,) * cards.len(),
    column-gutter: 12pt,
    ..cards.map(c => metric-card(c.at(0), c.at(1))),
  )
}

// ----- Two-column body region ------------------------------------------------
#let two-col(left: [], right: [], gutter: 30pt) = grid(
  columns: (1fr, 1fr),
  column-gutter: gutter,
  left, right,
)

// ----- Main template ---------------------------------------------------------
#let nyuad-poster(
  title: "Poster Title",
  authors: none,
  affiliations: none,
  conference: none,
  contact: none,
  logo: "assets/nyuad-logo.png",
  logo-width: 380pt,
  logo2: none,
  paper: "a0",
  footer-note: none,
  doc,
) = {
  set document(title: title, author: "NYU Abu Dhabi")

  // Fully white page; footer rule sits ABOVE the footer text (no overlap).
  set page(
    paper: paper,
    fill: white,
    margin: (x: 26mm, top: 24mm, bottom: 26mm),
    footer: [
      #line(length: 100%, stroke: (paint: nyu-violet-3, thickness: 1pt))
      #v(6pt)
      #grid(
        columns: (1fr, auto),
        align: (left + horizon, right + horizon),
        text(size: 16pt, fill: muted)[
          #if footer-note != none { footer-note } else if conference != none { conference }
        ],
        text(size: 16pt, fill: muted)[New York University Abu Dhabi],
      )
    ],
  )

  set text(font: "Libertinus Serif", fill: ink, lang: "en")
  set par(leading: 0.6em)

  // ---------------- Header (white background, large embedded logo) ----------
  block(
    width: 100%,
    below: 24pt,
    inset: (bottom: 16pt),
    stroke: (bottom: (paint: nyu-violet, thickness: 3pt)),
  )[
    #grid(
      columns: (1fr, auto),
      column-gutter: 40pt,
      align: (left + horizon, right + horizon),
      [
        #if conference != none [
          #text(fill: nyu-violet-2, size: 21pt, weight: "bold", tracking: 1pt)[
            #upper(conference)
          ]
          #v(12pt)
        ]
        #text(fill: nyu-violet, size: 46pt, weight: "bold")[#title]
        #if authors != none [
          #v(18pt)
          #text(fill: ink, size: 27pt, weight: "medium")[#authors]
        ]
        #if affiliations != none [
          #v(6pt)
          #text(fill: muted, size: 20pt)[#affiliations]
        ]
        #if contact != none [
          #v(6pt)
          #text(fill: muted, size: 20pt)[#contact]
        ]
      ],
      [
        #image(logo, width: logo-width)
        #if logo2 != none [
          #v(18pt)
          #logo2
        ]
      ],
    )
  ]

  // ---------------- Body ----------------
  doc
}
