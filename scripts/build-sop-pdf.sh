#!/bin/sh
# Build one SOP PDF inside the pandoc/latex Docker image.
#   usage: build-sop-pdf.sh <input.rst> <output.pdf>   (run from the SOP dir)
#
# The pandoc/latex image ships whatever TeX Live release is current when the
# image was last rebuilt, so a fixed tlmgr repository (for example a pinned
# 2024 historic snapshot) breaks the moment the image moves to a newer release.
# Instead: try the live current tlnet (matches a freshly built image), and if
# that mismatches the installed release, fall back to the frozen historic
# snapshot for the image's own TeX Live year.
#
# This file must keep LF line endings: it is executed by sh inside the Linux
# container, and CRLF endings break shell line continuations.
set -e

RST="$1"
OUT="$2"

install_pkgs() {
  if tlmgr option repository https://mirror.ctan.org/systems/texlive/tlnet \
       && tlmgr install titlesec; then
    return 0
  fi
  YEAR=$(tlmgr --version | sed -n 's/.*version \(20[0-9][0-9]\).*/\1/p' | head -1)
  echo "current tlnet did not match; falling back to historic TeX Live ${YEAR}"
  tlmgr option repository "https://ftp.math.utah.edu/pub/tex/historic/systems/texlive/${YEAR}/tlnet-final"
  tlmgr install titlesec
}

install_pkgs
pandoc "$RST" ../global_substitutions.rst \
  --template=../pandoc-template.tex \
  -o "$OUT" \
  --pdf-engine=lualatex
