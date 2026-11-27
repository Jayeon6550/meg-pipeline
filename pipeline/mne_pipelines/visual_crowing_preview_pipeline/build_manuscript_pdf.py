#!/usr/bin/env python3
"""Render the VCP manuscript markdown to an academic-styled PDF (reportlab).

Runs in the Linux sandbox:
  python3 build_manuscript_pdf.py <manuscript.md> <figures_dir> <out.pdf>
Figures (fig*.png) are appended as a numbered Figures section with captions
taken from FIG_CAPTIONS below.
"""
import re
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                PageBreak, Image, KeepTogether)

MD, FIGDIR, OUT = sys.argv[1], sys.argv[2], sys.argv[3]

FIG_CAPTIONS = {
    "fig1_stimuli": "Figure 1. Preview stimuli. One example item shown "
                    "across the 4 (connectedness) x 4 (crowding) design. "
                    "The post-saccadic target was always the clean (crwd0) "
                    "version of the same word and connectedness level.",
    "fig2_behavior": "Figure 2. Behavioral results. Proportion correct, "
                     "sensitivity (d'), and correct response times as a "
                     "function of preview crowding level, by connectedness "
                     "level. Error bars: SEM across participants.",
    "fig3_preview_sensor": "Figure 3. Preview-locked sensor results. Grand-"
                           "average RMS field (GFP) by preview crowding "
                           "level, with field topographies of the all-trial "
                           "grand average at representative latencies.",
    "fig4_target_sensor": "Figure 4. Target-locked (post-saccadic) sensor "
                          "results. Grand-average RMS field by preview "
                          "crowding level; the physical target was "
                          "identical across conditions, so differences "
                          "index the trans-saccadic preview trace.",
    "fig5_interaction": "Figure 5. Crowding x connectedness interaction in "
                        "the post-saccadic response. Mean field over the "
                        "sensors and time points of each significant "
                        "cluster (0-48 ms, 104-160 ms, 148-200 ms), per "
                        "preview crowding level and connectedness level. "
                        "Preview crowding modulates the field with "
                        "opposite signs for fully connected (conn 1) and "
                        "fully disconnected (conn 4) words, reversing "
                        "polarity across windows. Error bars: SEM.",
    "fig6_source_preview": "Figure 6. Preview-locked ROI source time "
                           "courses (dSPM, fsaverage) by preview crowding "
                           "level, in reading-relevant regions of both "
                           "hemispheres.",
    "fig7_source_target": "Figure 7. Target-locked ROI source time courses "
                          "(dSPM, fsaverage) by preview crowding level.",
}

styles = getSampleStyleSheet()
S = dict(
    title=ParagraphStyle("T", parent=styles["Title"], fontSize=15,
                         leading=19, spaceAfter=10),
    authors=ParagraphStyle("A", parent=styles["Normal"], fontSize=10,
                           alignment=1, spaceAfter=4),
    affil=ParagraphStyle("Af", parent=styles["Normal"], fontSize=8.5,
                         alignment=1, textColor="#444444", spaceAfter=2),
    h1=ParagraphStyle("H1", parent=styles["Heading1"], fontSize=12.5,
                      spaceBefore=14, spaceAfter=6),
    h2=ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11,
                      spaceBefore=10, spaceAfter=4),
    h3=ParagraphStyle("H3", parent=styles["Heading3"], fontSize=10,
                      spaceBefore=8, spaceAfter=3),
    body=ParagraphStyle("B", parent=styles["Normal"], fontSize=9.5,
                        leading=13.5, alignment=4, spaceAfter=6),
    ref=ParagraphStyle("R", parent=styles["Normal"], fontSize=8.5,
                       leading=11.5, leftIndent=14, firstLineIndent=-14,
                       spaceAfter=3),
    caption=ParagraphStyle("C", parent=styles["Normal"], fontSize=8.5,
                           leading=11, spaceBefore=4, spaceAfter=12),
    note=ParagraphStyle("N", parent=styles["Normal"], fontSize=8.5,
                        textColor="#8a6d00", backColor="#fff8e0",
                        borderPadding=3, spaceAfter=6),
)


def esc(t):
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", t)
    t = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", t)
    t = re.sub(r"\{\{([A-Z_]+)\}\}",
               r'<font color="#b36b00">[\1 - to be completed]</font>', t)
    t = t.replace("---", "—")
    return t


story = []
lines = Path(MD).read_text(encoding="utf-8").splitlines()
in_refs = False
first_h1_seen = False
para = []
after_title = 0

# figure map: number -> (path, caption); figures are placed INLINE right
# after the paragraph that first cites them
figmap = {}
for f in sorted(Path(FIGDIR).glob("fig*.png")):
    m = re.match(r"fig(\d+)_", f.stem)
    if m:
        figmap[int(m.group(1))] = (f, FIG_CAPTIONS.get(f.stem,
                                                       f"Figure: {f.stem}"))
placed = set()


def fig_flowables(n):
    f, cap = figmap[n]
    img = ImageReader(str(f))
    iw, ih = img.getSize()
    scale = min(16.5 * cm / iw, 17 * cm / ih, 1.0)
    return KeepTogether([Spacer(1, 6),
                         Image(str(f), width=iw * scale, height=ih * scale),
                         Paragraph(esc(cap), S["caption"])])


def flush(para):
    if not para:
        return
    txt = " ".join(para).strip()
    if not txt:
        return
    style = S["ref"] if in_refs and not txt.startswith("(") else S["body"]
    story.append(Paragraph(esc(txt), style))
    # inline figure placement at first citation
    for m in re.findall(r"Figure (\d+)", txt):
        n = int(m)
        if n in figmap and n not in placed:
            placed.add(n)
            story.append(fig_flowables(n))


i = 0
title_done = False
while i < len(lines):
    ln = lines[i].rstrip()
    if ln.startswith("# ") and not title_done:
        story.append(Paragraph(esc(ln[2:]), S["title"]))
        title_done = True
        # author block: subsequent non-empty, non-heading lines until '---'
        i += 1
        while i < len(lines) and not lines[i].startswith("#"):
            t = lines[i].strip()
            if t == "---":
                i += 1
                break
            if t:
                st = S["authors"] if "," in t and "¹" in t or "NYU" not in t \
                    else S["affil"]
                if t.startswith("**"):
                    st = S["affil"]
                story.append(Paragraph(esc(t), S["authors"]
                                       if "¹" in t else S["affil"]))
            i += 1
        continue
    if ln.startswith("## "):
        flush(para); para = []
        h = ln[3:]
        in_refs = h.strip().lower().startswith("reference")
        story.append(Paragraph(esc(h), S["h1"]))
    elif ln.startswith("### "):
        flush(para); para = []
        story.append(Paragraph(esc(ln[4:]), S["h2"]))
    elif ln.strip() == "---":
        flush(para); para = []
    elif ln.startswith("|"):
        flush(para); para = []   # tables: render rows as mono lines
        story.append(Paragraph(
            "<font face='Courier' size='7'>" +
            esc(ln).replace(" ", "&nbsp;") + "</font>", styles["Code"]))
    elif ln.startswith("- "):
        flush(para); para = []
        story.append(Paragraph("• " + esc(ln[2:]), S["body"]))
    elif not ln.strip():
        flush(para); para = []
    else:
        para.append(ln)
    i += 1
flush(para)

# ---- fallback: any figure never cited in the text lands at the end ----
leftover = [n for n in sorted(figmap) if n not in placed]
if leftover:
    story.append(PageBreak())
    story.append(Paragraph("Additional figures", S["h1"]))
    for n in leftover:
        story.append(fig_flowables(n))
        print(f"warning: figure {n} was not cited in the text")

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=2.2 * cm,
                        rightMargin=2.2 * cm, topMargin=2.0 * cm,
                        bottomMargin=2.0 * cm,
                        title="Crowding and connectedness shape "
                              "trans-saccadic preview effects in Arabic "
                              "reading")
doc.build(story)
print(f"wrote {OUT}")
