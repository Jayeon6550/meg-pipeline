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
//       subtitle:     "An optional one-line subtitle",
//       authors:      [Jane Doe#super[1]*, John Roe#super[2]],
//       affiliations: [#super[1] NYU Abu Dhabi  ·  #super[2] Partner Lab],
//       conference:   "Conference Name · City · Dates",
//       contact:      "presenter@nyu.edu",
//     )
//
//     // body: build the layout with the provided helpers
//     #two-col(
//       left:  [ #section("Background")[ ... ] ],
//       right: [ #section("Results")[ ... ] ],
//     )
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
  below: 22pt,
)[
  #block(
    width: 100%,
    fill: nyu-violet,
    inset: (x: 16pt, y: 10pt),
    radius: (top: 6pt),
  )[
    #text(fill: white, weight: "bold", size: 30pt)[#title]
  ]
  #block(
    width: 100%,
    fill: tint,
    inset: 16pt,
    radius: (bottom: 6pt),
    stroke: (paint: nyu-violet-3, thickness: 0.8pt),
  )[
    #set text(fill: ink, size: 24pt)
    #set par(justify: true, leading: 0.65em)
    #body
  ]
]

// ----- A framed figure card with a caption -----------------------------------
#let figure-card(img, caption: none) = block(
  width: 100%,
  breakable: false,
  below: 14pt,
)[
  #box(
    width: 100%,
    clip: true,
    radius: 4pt,
    stroke: (paint: nyu-violet-3, thickness: 0.8pt),
  )[#img]
  #if caption != none {
    v(5pt)
    text(size: 19pt, style: "italic", fill: muted)[#caption]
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
  #set text(fill: white, size: 25pt, weight: "medium")
  #body
]

// ----- Two-column body region ------------------------------------------------
#let two-col(left: [], right: [], gutter: 34pt) = grid(
  columns: (1fr, 1fr),
  column-gutter: gutter,
  left, right,
)

// ----- Main template ---------------------------------------------------------
#let nyuad-poster(
  title: "Poster Title",
  subtitle: none,
  authors: none,
  affiliations: none,
  conference: none,
  contact: none,
  logo: "assets/nyuad-logo.png",
  paper: "a0",
  accent: nyu-violet,
  footer-note: none,
  doc,
) = {
  set document(title: title, author: "NYU Abu Dhabi")

  set page(
    paper: paper,
    margin: (x: 26mm, top: 24mm, bottom: 22mm),
    footer: context [
      #set text(size: 16pt, fill: muted)
      #grid(
        columns: (1fr, auto),
        align: (left + horizon, right + horizon),
        [#if footer-note != none { footer-note } else if conference != none { conference }],
        [New York University Abu Dhabi],
      )
      #place(top, line(length: 100%, stroke: (paint: nyu-violet-3, thickness: 1pt)))
    ],
  )

  set text(font: ("Libertinus Serif", "Linux Libertine", "DejaVu Serif"), fill: ink, lang: "en")
  set par(leading: 0.6em)

  // ---------------- Header band ----------------
  block(
    width: 100%,
    fill: accent,
    inset: (x: 30pt, y: 26pt),
    radius: 8pt,
    below: 26pt,
  )[
    #grid(
      columns: (1fr, auto),
      column-gutter: 28pt,
      align: (left + horizon, right + horizon),
      [
        #if conference != none [
          #text(fill: nyu-violet-3, size: 22pt, weight: "bold", tracking: 1pt)[
            #upper(conference)
          ]
          #v(8pt)
        ]
        #text(fill: white, size: 58pt, weight: "bold")[#title]
        #if subtitle != none [
          #v(6pt)
          #text(fill: rgb("#e9dcf7"), size: 32pt, style: "italic")[#subtitle]
        ]
        #if authors != none [
          #v(16pt)
          #text(fill: white, size: 28pt, weight: "medium")[#authors]
        ]
        #if affiliations != none [
          #v(6pt)
          #text(fill: rgb("#e9dcf7"), size: 20pt)[#affiliations]
        ]
        #if contact != none [
          #v(6pt)
          #text(fill: rgb("#e9dcf7"), size: 20pt)[#contact]
        ]
      ],
      // logo box
      block(
        fill: white,
        inset: 14pt,
        radius: 6pt,
      )[
        #image(logo, width: 230pt)
      ],
    )
  ]

  // ---------------- Body ----------------
  doc
}
