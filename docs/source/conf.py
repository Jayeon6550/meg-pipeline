# Configuration file for the Sphinx documentation builder.

# -- Project information
import os
import subprocess
import logging
from sphinx.application import Sphinx


# Dashboard Generation
import os, sys


import subprocess
import logging
from sphinx.application import Sphinx
import subprocess

sys.path.append(os.path.abspath('_ext'))  # so Sphinx finds _ext/my_checklist

# Experiment pages live next to the experiment code (experiments/**/<page>.rst,
# marked with ".. gallery-section: <section>"). Copy them, with their figures-*
# folders, into 4-meg-experiments-gallery/experiments/<section>/ before Sphinx
# reads the sources. See _ext/experiment_pages.py.
from experiment_pages import sync_experiment_pages
sync_experiment_pages(os.path.dirname(os.path.abspath(__file__)))

project = "NeuroWaves NYUAD Documentation"
copyright = "2025, Hadi Zaatiti, Haidee Paterson, Osama Abdullah"
#author = "Hadi Zaatiti hadi.zaatiti@nyu.edu, Haidee Paterson haidee.paterson@nyu.edu, Osama Abdullah osama.abdullah@nyu.edu"
author = "Hadi Zaatiti hadi.zaatiti@nyu.edu"
# author = (
#     "Hadi Zaatiti \\texttt{hadi.zaatiti@nyu.edu}\\\\"
#     "Haidee Paterson \\texttt{haidee.paterson@nyu.edu}\\\\"
#     "Osama Abdullah \\texttt{osama.abdullah@nyu.edu}"
# )

release = "0.1"
version = "0.1.0"

PDF_GENERATION_INDEX = os.getenv('PDF_GENERATION_INDEX', 'ALL_WEBSITE')

master_doc = 'index'

print('Global variable', PDF_GENERATION_INDEX)
if PDF_GENERATION_INDEX == 'LABMANUAL':
    master_doc = 'index_lab_manual'

elif PDF_GENERATION_INDEX == 'ALL_WEBSITE':
    master_doc = 'index'

elif PDF_GENERATION_INDEX == 'EEG_FMRI_MANUAL':
    master_doc = 'index_eeg_fmri'



# -- General configuration

# Load global substitutions for Sphinx so they apply to every RST page automatically
try:
    with open(os.path.join(os.path.dirname(__file__), 'global_substitutions.rst'), 'r', encoding='utf-8') as f:
        rst_prolog = f.read()
except FileNotFoundError:
    rst_prolog = ''

extensions = [
    "sphinx.ext.duration",
    "sphinx.ext.doctest",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "nbsphinx",
    "sphinx_gallery.load_style",
    "sphinx.ext.mathjax",
    "sphinx_togglebutton",
    "sphinx_panels",
    "sphinxcontrib.mermaid",
    "_checklist",
]



exclude_patterns = [
    '**/template_*.ipynb',
    'global_substitutions.rst',
    # This protocol page is an incomplete draft; keep it out of both deployed sites.
    '2-meg-kit-system/5-special_operational-protocol.rst',
]

# ---------------------------------------------------------------------------
# Public / internal split
# ---------------------------------------------------------------------------
# The documentation is built twice from this single source tree:
#
#   Public build   : sphinx-build -b html docs/source _build/public
#   Internal build : sphinx-build -b html -t internal docs/source _build/internal
#
# 1) In-page sections wrapped in ".. only:: internal" are rendered only in the
#    internal build. The public HTML physically does not contain that text.
# 2) Whole files and folders matching the patterns below are excluded from the
#    public build entirely. Anything excluded here must only be referenced from
#    toctrees wrapped in ".. only:: internal", otherwise the public build
#    emits warnings about unreferenced documents.
#
# "tags" is injected by Sphinx when it executes conf.py.
internal_build = tags.has("internal")  # noqa: F821

if not internal_build:
    exclude_patterns += [
        "**/internal/**",       # any folder named "internal", anywhere
        "**/*internal-only*",   # any file whose name contains "internal-only"
        # Whole sections kept off the public site. They are still built for
        # the internal site, and the standalone PDF workflows (which call
        # pandoc directly, not Sphinx) are unaffected.
        "9-meg-standard-operating-procedure/1-standard-operating-procedures.rst",
        "9-meg-standard-operating-procedure/2-ctp-shutdown-sop.rst",
        "9-meg-standard-operating-procedure/3-meg-lab-contingency-staffing-plan.rst",
    ]
    # Do NOT ship the raw .rst sources with the public site: pages containing
    # ".. only:: internal" blocks would expose the internal text through the
    # "View page source" links (the _sources/ folder). Leave this disabled.
    html_copy_source = False
    html_show_sourcelink = False
    # Adds the "NYU internal docs (login)" sidebar link that jumps to the
    # same page on the internal site (_static/variant-public.js).
    html_js_files = ["variant-public.js"]
else:
    # Make it obvious which variant of the site the reader is looking at.
    project += " (Internal)"
    # Adds the internal banner and the link back to the public version of
    # the same page (_static/variant-internal.js).
    html_js_files = ["variant-internal.js"]

# Canonical base URL per variant (custom domains on Cloudflare).
html_baseurl = "https://internal.neurowaves.science/" if internal_build else "https://neurowaves.science/"


intersphinx_mapping = {
    "python": ("https://docs.python.org/3/", None),
    "sphinx": ("https://www.sphinx-doc.org/en/master/", None),
}
intersphinx_disabled_domains = ["std"]



templates_path = ["_templates"]

# Do not convert -- and --- into en/em dashes (keeps CLI flags like --config
# literal and avoids long dashes in the rendered output). Quotes and ellipses stay.
smartquotes_action = "qe"

# -- Options for HTML output

html_theme = "sphinx_rtd_theme"
html_logo = "graphic/NYU_Logo.png"
html_favicon = "_static/favicon.ico"
html_theme_options = {
    "logo_only": False,
    "display_version": True,
    "prev_next_buttons_location": "bottom",
    "style_external_links": False,
    "vcs_pageview_mode": "",
    "style_nav_header_background": "#561A70",
    # Toc options
    "collapse_navigation": True,
    "sticky_navigation": True,
    "navigation_depth": 3,
    "includehidden": True,
    "titles_only": False,
}

suppress_warnings = [
    "epub.unknown_project_files"
]  # This allows us to avoid the warning caused by html files in _static directory (regarding mime types)

if not internal_build:
    # The public build intentionally references excluded internal documents
    # from toctrees wrapped in ".. only:: internal". Sphinx still emits a
    # "toctree contains reference to excluded document" warning for those at
    # parse time, so silence exactly that warning subtype, only in the
    # public build.
    suppress_warnings += ["toc.excluded"]

html_static_path = ["_static"]
html_css_files = ["custom.css",
                  "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css",
                  "checklist.css"
                  ]

# -- Options for EPUB output
epub_show_urls = "footnote"

# -- Options for LaTeX output
latex_engine = 'lualatex'

# Branding for the generated PDFs (lab manual and full documentation):
# custom title page with the NYUAD logo and affiliation block, and running
# headers/footers carrying the lab identity on every page.
latex_logo = "graphic/collaboration/nyuad_purple.png"
latex_pdf_author = 'Hadi Zaatiti (hadi.zaatiti@nyu.edu)'

latex_elements = {
    'fontpkg': r'''
\setmainfont{Latin Modern Roman}
\setsansfont{Latin Modern Sans}
\setmonofont{Latin Modern Mono}
''',
    # One-sided layout without forced blank pages: these PDFs are read on
    # screen, and it keeps headers/footers identical on every page.
    'extraclassoptions': 'oneside,openany',
    'preamble': r'''
\usepackage{fancyhdr}
\definecolor{NYUPurple}{HTML}{57068C}
\setlength{\headheight}{14pt}
\newcommand{\nwbrandline}{\footnotesize\textcolor{black!60}{NeuroWaves \textbar{} Bio-Medical Imaging Core \textbar{} Core Technology Platforms \textbar{} New York University Abu Dhabi}}
\fancypagestyle{normal}{
  \fancyhf{}
  \fancyhead[L]{\small\nouppercase{\leftmark}}
  \fancyhead[R]{\small\thepage}
  \renewcommand{\headrule}{{\color{NYUPurple}\hrule height 0.6pt width\headwidth}}
  \renewcommand{\footrule}{{\color{NYUPurple}\hrule height 0.4pt width\headwidth}}
  \renewcommand{\footrulewidth}{0.4pt}
  \fancyfoot[C]{\nwbrandline}
}
\fancypagestyle{plain}{
  \fancyhf{}
  \fancyhead[R]{\small\thepage}
  \renewcommand{\headrulewidth}{0pt}
  \renewcommand{\footrule}{{\color{NYUPurple}\hrule height 0.4pt width\headwidth}}
  \renewcommand{\footrulewidth}{0.4pt}
  \fancyfoot[C]{\nwbrandline}
}
''',
    'maketitle': r'''
\begin{titlepage}
  \centering
  \vspace*{8mm}
  \includegraphics[width=80mm]{nyuad_purple.png}\par
  \vspace{6mm}
  {\color{NYUPurple}\rule{\textwidth}{1.2pt}}\par
  \vfill
  \makeatletter
  {\Huge\sffamily\bfseries\color{NYUPurple}\@title\par}
  \vspace{5mm}
  {\Large\sffamily\color{black!70}\py@release\par}
  \vfill
  {\large\sffamily\bfseries Hadi Zaatiti\par}
  \vspace{1mm}
  {\normalsize\sffamily hadi.zaatiti@nyu.edu\par}
  \vspace{6mm}
  {\normalsize\sffamily NeuroWaves\par}
  \vspace{1mm}
  {\normalsize\sffamily Bio-Medical Imaging Core\par}
  \vspace{1mm}
  {\normalsize\sffamily Core Technology Platforms\par}
  \vspace{1mm}
  {\normalsize\sffamily New York University Abu Dhabi\par}
  \vfill
  {\color{NYUPurple}\rule{\textwidth}{1.2pt}}\par
  \vspace{4mm}
  {\sffamily\@date\par}
  \makeatother
  \vspace*{4mm}
\end{titlepage}
''',
}

latex_documents = []
if PDF_GENERATION_INDEX == 'LABMANUAL':
    latex_documents = [
        (master_doc, 'meg-lab-manual.tex', 'MEG Lab Manual',
         latex_pdf_author, 'manual'),
    ]
elif PDF_GENERATION_INDEX == 'ALL_WEBSITE':
    latex_documents = [
        (master_doc, 'neurowaves-documentation.tex', 'NeuroWaves Documentation',
         latex_pdf_author, 'manual'),
    ]


# ---------------------------------------------------------------------------
# Dashboard generation
# ---------------------------------------------------------------------------
# The empty-room data quality dashboards and the system status dashboards are
# generated by the "Empty-room Data Quality Dashboard" GitHub Action, which
# downloads the data from NYU Box, computes the metrics and commits the figures
# (CSV / HTML / PNG) into the repository. ReadTheDocs then simply renders those
# committed static files, so the docs build stays fast and never fails because
# of a Box or network hiccup (note: fail_on_warning is enabled).
#
# For a local regeneration you can opt in by exporting BUILD_DASHBOARDS=1 before
# running sphinx-build. A Box run additionally needs BOX_CLIENT_SDK_CONFIG.

DASHBOARD_SCRIPTS_DIR = os.path.join(
    os.path.dirname(__file__), "scripts", "dashboard-generating-scripts"
)


def _run_dashboard_script(script_name, extra_args=None):
    """Run a dashboard generation script from its own directory."""
    logger = logging.getLogger(__name__)
    script_path = os.path.join(DASHBOARD_SCRIPTS_DIR, script_name)
    if not os.path.exists(script_path):
        logger.error("Dashboard script not found: %s", script_path)
        return
    logger.info("Running %s", script_path)
    result = subprocess.run(
        [sys.executable, script_path] + (extra_args or []),
        cwd=DASHBOARD_SCRIPTS_DIR,
        capture_output=True,
        text=True,
    )
    if result.stdout:
        logger.info(result.stdout)
    if result.returncode != 0:
        logger.error("%s failed (code %s)", script_name, result.returncode)
        if result.stderr:
            logger.error(result.stderr)


def run_dashboards(app: Sphinx):
    """Optional local dashboard regeneration, gated by BUILD_DASHBOARDS=1."""
    _run_dashboard_script("generate_system_status_dashboards.py")
    _run_dashboard_script("update_data_quality_dashboards.py")


def setup(app: Sphinx):

    logging.basicConfig(level=logging.INFO)
    if os.environ.get("BUILD_DASHBOARDS") == "1":
        app.connect("builder-inited", run_dashboards)



from docutils import nodes
from docutils.parsers.rst import roles

# -- tweak these to match your repo/branch docs layout --
GITHUB_USER   = "BioMedicalImaging-Core-NYUAD"
GITHUB_REPO   = "neurowaves-lab-documentation"
GITHUB_BRANCH = "main"



def github_file_role(role, rawtext, text, lineno, inliner, options=None, content=None):
    import re
    from docutils.utils import unescape

    options = options or {}

    # Check for custom link text using the format: Custom Text <path/to/file>
    match = re.match(r'(.+?)\s*<(.+)>', text)
    if match:
        display_text = match.group(1).strip()
        relpath = match.group(2).strip()
    else:
        relpath = text.strip()
        display_text = relpath

    is_dir = relpath.endswith("/")
    kind = "tree" if is_dir else "blob"
    relpath_clean = relpath.rstrip("/")  # remove trailing slash for URL

    url = f"https://github.com/{GITHUB_USER}/{GITHUB_REPO}/{kind}/{GITHUB_BRANCH}/{relpath_clean}"

    html = (
        f'<a class="github-link" href="{url}" target="_blank">'
        f'<i class="fab fa-github"></i> {unescape(display_text)}</a>'
    )
    return [nodes.raw("", html, format="html")], []


# register the role
roles.register_local_role("github-file", github_file_role)
