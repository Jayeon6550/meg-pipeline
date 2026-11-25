# Pipeline Configuration Report Generation

This directory contains the Quarto source (`report.qmd`, `_quarto.yml`) and the Python runner (`runner.py`) used to produce the pipeline's HTML report (HTML only; PDF/LaTeX output was removed on 2026-10-21).

## How it is used by the pipeline

Every numbered pipeline script ends its `main()` with:

```python
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner \
    import render_pipeline_report
render_pipeline_report(CFG, config_path, Path(__file__).stem)
```

The runner:

1. Resolves the BIDS root from `project.root_override` / `project.root_env` + `project.name`.
   Relative parent paths are resolved from the YAML config's directory.
2. Creates a workspace at `<bids_root>/derivatives/pipeline_report/` (overridable via `reports.output_dir` in the YAML; a relative override is resolved from the BIDS root).
3. Copies `report.qmd` and `_quarto.yml` into a fresh temporary directory beside the workspace.
4. Exports `KIT_PIPELINE_CONFIG_PATH=<abs config path>` to the subprocess.
5. Invokes `quarto render report.qmd` from the temporary directory using the
   pipeline Python for Jupyter, then publishes
   the result only after all requested formats succeed. If Quarto is not on
   `PATH`, it automatically falls back to `conda run` in the registered
   `neurowaves` environment.

The published `_output/report.html` (with the template that produced it in `_output/source/`) and the render logs in `logs/` (newest 30 kept) live **inside the workspace**, never in this source directory. Renders run in `<workspace>/staging/render-*`, which is removed afterwards; whatever an interrupted run left behind (including the `pipeline-report-staging-*` folders older versions created next to the workspace) is removed at the start of the next render. A failed render keeps the last published report. Re-rendering after each pipeline step incrementally fills in the report's sections. Set `QUARTO_PYTHON` before launching a stage to select a different report interpreter.

## One render at a time, never a stuck stage

Pipeline stages and the template watcher (`refresh.py --watch`, started
automatically by the VS Code task **Watch Quarto reports**) share the same
workspace. They coordinate through `<workspace>/state/render.lock` and the freshness
stamp `<workspace>/state/report_refresh.json` (logic in `freshness.py`, shared by
both):

- **Lock.** Only one `quarto render` runs per workspace. A producer that cannot
  take the lock within `reports.lock_wait_s` seconds (default 30) does not wait
  any longer: it prints `another render is in progress ... Not waiting.` and
  returns `RENDER_DEFERRED`. This is safe because the lock holder re-fingerprints
  the report inputs after its render and renders again (up to three times) when
  something changed meanwhile, so the deferring stage's summaries and figures
  still end up in the published report.
- **Freshness.** After taking the lock, a producer compares the fingerprint of
  the report inputs (templates, dataset YAML, stage summaries and config
  snapshots, saved figures, stage 5/13 provenance) with the stamp written by the
  last successful render and skips the render when nothing changed. This is why
  a stage that finishes right after the watcher rendered the same data reports
  `report already up to date`.
- **Timeout.** Each `quarto render` command is killed, together with its Jupyter
  kernel, after `reports.render_timeout_s` seconds (default 600). The run is
  logged with `# TIMED OUT`, the lock is released, the last published report is
  kept and `render_pipeline_report` returns `RENDER_TIMED_OUT`. The watcher
  retries after a minute; a stage simply continues. If a render keeps timing
  out, open the latest `logs/render_log_*.txt`, fix the cause and run the refresh
  command below.

Return codes of `render_pipeline_report`: `0` rendered or already up to date,
`-1` Quarto/qmd/workspace unavailable, `-2` deferred to the running render,
`-3` timed out, otherwise the Quarto exit code.


## Prerequisites

See **[`../SETUP.md`](../SETUP.md)** for the full cross-platform installation walkthrough (Windows / macOS / Linux). The summary:

- **Quarto**, either on PATH or installed in the registered `neurowaves` Conda
  environment.
- The `neurowaves` Python env from [`../environment.yml`](../environment.yml).
  Papermill is not required because the qmd reads its config path from
  `KIT_PIPELINE_CONFIG_PATH`.

The `requirements.txt` in this folder is an alternative for report-only Python
installations and still needs a separate Quarto CLI. The parent
[`environment.yml`](../environment.yml) is the authoritative recipe for the
whole KIT pipeline.

## Refreshing existing reports after a template change

Run these commands from the repository root. The report-only command calls the
same runner as the numbered stages and does not rerun MEG processing:

```bash
# Refresh each enabled dataset config that already has a rendered report.
python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh

# Select one or more datasets explicitly (repeat --config as needed).
python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh --config pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml

# Keep the command running while editing the template.
python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh --watch
```

An explicit config must point to an existing dataset, but its report does not
need to exist yet. Automatic discovery only refreshes existing reports and
skips disabled configs. The command compares fingerprints of `report.qmd`,
`_quarto.yml`, `results.py` (it writes the code blocks), the dataset config, visible stage summaries, stage configuration
snapshots, and saved plots. Plot size and modification time are used so a watch
poll does not reread every image. It records a freshness stamp only after a successful render with
all configured output formats present. `--watch` checks every two seconds,
waits briefly for edits to settle, and refreshes only when an input changes.
Stop it with Ctrl+C. The dataset root still comes from `project.root_env` or
`project.root_override` in each config.

The workspace also includes VS Code tasks **Watch Quarto reports** and
**Refresh Quarto reports now**. The watcher is configured to start when the
workspace opens; VS Code may ask you to allow automatic tasks once. It runs
while that editor workspace is open. The one-shot task is available from
**Terminal → Run Task**.

## YAML knobs

```yaml
reports:
  enabled: true                 # master switch
  quarto_env: neurowaves        # fallback if quarto is not on PATH
  quarto_path: null             # optional explicit executable path
  scripts:
    1-kit_count_sanity_check_single_channel: true
    1-kit_count_sanity_check_multi_channel: true
    2-kit_con_to_fif: true
    2-kit_con_to_fif: true
    5-kit_fif_plot_headshape_sensor_alignment: true
    9-kit_apply_filters: true
    3-kit_compute_events_STI014: true
    3-kit_compute_events_multi_channel: true
    3-kit_compute_events_single_channel: true
    10-kit_evoked_response_single_channel: true
    13-freesurfer_reconstruction: true
    14-freesurfer_qc: true
    15-kit_mri_coreg: true
    report_template_refresh: true
  formats: ["html"]             # HTML only; "pdf" in older configs is ignored
  fail_on_error: false          # if true, a render failure raises in the pipeline
  output_dir: null              # null = <bids_root>/derivatives/pipeline_report
  lock_wait_s: 30               # wait this long for another render, then defer to it
  render_timeout_s: 600         # kill a quarto render that runs longer than this
  comments:                     # shared comments on the report (Hypothesis), see below
    enabled: false
    document_id: null           # null = urn:x-neurowaves-report:<project.name>
    group_name: ""              # the private Hypothesis group reviewers post in
    group_url: ""               # its invite link, shown at the top of the report
    open_sidebar: false
    show_highlights: always     # always | never | whenSidebarOpen
```

## Shared comments on the report

With `reports.comments.enabled: true`, the report carries a comment layer
([Hypothesis](https://web.hypothes.is)): readers highlight any text and post
notes with threaded replies, in a panel on the right edge of the page. The
report itself is unchanged and still a single file on Box; the notes are stored
on hypothes.is and fetched when the page opens, so every copy (Box Drive, a
download, another machine) shows the same notes. Viewing or writing notes needs
internet and a free Hypothesis account.

How it is built (`runner.comments_settings`, `runner.comments_header_html`):

- the runner adds three head lines to the staged `_quarto.yml`: a
  `<link rel="canonical">` with the fixed document identity, the client settings
  (`js-hypothesis-config`) and the client script `https://hypothes.is/embed.js`.
  The Hypothesis client uses the canonical link as the document URI instead of
  the file location (`file:///C:/Users/<name>/...`, different for every reader);
  that is what makes the notes shared. Keep `document_id` fixed: notes are
  attached to it, and changing it starts an empty comment layer;
- `data-external="1"` keeps Pandoc from embedding the client into the
  self-contained HTML: it stays a live link, so readers load the current client;
- a notice at the top of the report explains how to comment and names the
  private group (`group_name`, `group_url`);
- the collapse script listens to the client's `scrolltorange` event and opens
  the section, folded table or code block that holds a note's passage before
  the client scrolls to it.

Set-up for a project: create a **private group** on hypothes.is, put its name
and invite link in the config, and send the link to the reviewers. Reviewers
must choose that group in the drop-down at the top of the panel: the default
layer, *Public*, is visible to anyone (the group cannot be imposed from the page
with ordinary Hypothesis accounts). Use tags (`open`, `resolved`, `stage-18`) to
track notes; the group page on hypothes.is lists every note with a link back to
its passage. A note whose passage changed in a new render is listed under
*Orphans*. Notes quote the passage they are attached to, so report text is
stored on hypothes.is: check that this is allowed for the dataset first.

## Features
- **Dataset Report**: auto-generated BIDS summary via `mne_bids.make_report`.
- **Configuration view**: the active YAML and saved stage snapshots are available in collapsible panels in HTML. A field guide at the end explains the template settings.
- **Reference guide**: MEG background and the glossary appear after the results, with links near the beginning.
- **Per-step explanations**: each processing section explains how to interpret its results.
- **Collapsible tables**: summary tables longer than `COLLAPSIBLE_TABLE_ROWS` (10) rows are folded into a collapsed callout in the HTML report. Dollar signs in displayed paths (`${MEG_DATA}/...`) are escaped so Pandoc does not turn two paths in one cell into an inline-math span.
- **Table of contents**: section headings are emitted from `output: asis` cells. Do not add the R-only `message: false` option to those cells: on the Jupyter engine it keeps a `div.cell` wrapper around the output and Quarto then drops the headings inside it from the TOC. Python and MNE warnings are silenced in the first cell instead.
- **Portable HTML**: saved PNG and SVG plots are embedded in the HTML report. PDF stimulus plots are identified by their derivative path and should be opened from the dataset.
- **Coregistration review**: a cumulative subject overview from verified saved FIF records, with a 300 dpi PNG, vector SVG, subject-level `coreg_rms_overview.csv`, and per-recording `coreg_rms_recordings.csv` in the stage-2 derivative folder. Each subject has one unlabeled point: the horizontal and vertical coordinates are duration-weighted arithmetic means of final-fit RMS and pre/post HPI coil displacement. Duration comes from saved Raw sample count divided by sampling frequency, including matching KIT-header or FIF-header recovery for existing saves. A single-marker recording has no displacement (`unavailable`, `single_marker_source_no_displacement`) and does not contribute to the displacement average. Invalid marker pairs and older records without a trustworthy displacement remain unknown and do not contribute to that coordinate's average; a subject with no known displacement is displayed at the plot baseline with a distinct unknown-value marker. This marker-based displacement is not exact head motion during the recording.
- **FreeSurfer reconstruction audit**: reports per-subject T1 input, run/resume/skip action, status, duration, scalp-surface status, output directory, and log paths from the latest stage-13 run.
- **Reconstruction QC (stage 14)**: explains every check and parameter, shows the review status and verdicts (rechecked against the current files), per-subject metrics and flags, cohort statistics, and the evidence figures per subject in collapsed blocks.
- **MRI coregistration (stage 15)**: rechecks each transform and its provenance, shows head-shape-to-scalp and fiducial distances per subject with cohort mean ± SD, median and range, and the 3-D QA figures.
- **Incremental**: processing sections appear in numeric script order when their relevant outputs are available, regardless of execution time. Re-rendering after a pipeline step adds or refreshes those sections. Stage 5 uses its latest alignment audit to show only plots whose source FIF still matches; older reports without an audit label their images as unverified. Stage 15 shows the saved participant transforms and rechecks readability and saved input provenance before displaying a current status.

For stage 10, set `events.desc` to the label emitted by the chosen stage-3
script. Each stage-3 variant uses this YAML value unless its `--desc` option
overrides it. Without a YAML value, STI 014 defaults to `sti014`; the other
variants default to `autopulses`. Match a CLI override in YAML before running
stage 10. `events.source` can select `single_channel`, `multi_channel`,
`sti014`, or `legacy`. With `source: null`, stage 10 searches all branches and
skips a recording if more than one event file matches.

For binary-coded multi-channel triggers, `events.multi_channel.max_onset_skew_ms`
sets the maximum delay between channel rising edges that make one event. Stages
1 and 3 both use this value (default `2.0` ms). A later rise begins another
event even when a previous channel is still high. Check overlap, noncoactive
code, and falling-edge warnings against the trigger traces, because some codes
can remain ambiguous. The event code combines channels that rose within the
configured interval, even when their pulses did not overlap.
A change caused only by falling edges cannot identify a new event reliably.
Review-required status is advisory; stage 10 can read the generated event file.
After changing the setting, rerun stage 3 with `--overwrite` to replace existing
event files.

`bids_selection.descriptions` selects `desc-` labels in the current stage's
input files. Stages write new descriptions in their derivatives, so a single
label does not persist as a selection across the full pipeline.
