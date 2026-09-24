# Pipeline Configuration Report Generation

This directory contains the Quarto source (`report.qmd`, `_quarto.yml`) and the Python runner (`runner.py`) used to produce the pipeline's PDF + HTML report.

## How it is used by the pipeline

Every numbered pipeline script ends its `main()` with:

```python
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner \
    import render_pipeline_report
render_pipeline_report(CFG, config_path, Path(__file__).stem)
```

The runner:

1. Resolves the BIDS root from `project.root_override` / `project.root_env` + `project.name`.
2. Creates a workspace at `<bids_root>/derivatives/pipeline_report/` (overridable via `reports.output_dir` in the YAML).
3. Copies `report.qmd` and `_quarto.yml` into the workspace.
4. Exports `KIT_PIPELINE_CONFIG_PATH=<abs config path>` to the subprocess.
5. Invokes `quarto render report.qmd` from the workspace. If Quarto is not on
   `PATH`, it automatically falls back to `conda run` in the registered
   `neurowaves` environment.

All Quarto artifacts — the `.quarto/` cache, the `_output/report.html`, the `_output/report.pdf`, and `render_log_<timestamp>.txt` — land **inside the workspace**, never in this source directory. Re-rendering after each pipeline step incrementally fills in the report's sections.

## Prerequisites

See **[`../SETUP.md`](../SETUP.md)** for the full cross-platform installation walkthrough (Windows / macOS / Linux). The summary:

- **Quarto**, either on PATH or installed in the registered `neurowaves` Conda
  environment. For PDF output, also run `quarto install tinytex` once.
- The `neurowaves` Python env (conda recipe in [`../environment.yml`](../environment.yml), pip recipe in [`../requirements.txt`](../requirements.txt)). Papermill is **not** required — the qmd reads its config path from the `KIT_PIPELINE_CONFIG_PATH` env var, not from Quarto's `-P` flag.

The `requirements.txt` *in this folder* is a minimal report-only subset; the parent `../requirements.txt` is the authoritative dependency list for the whole pipeline.

## Manual rendering (outside the pipeline)

If you want to render the report by hand, set the env var and run quarto directly:

```bash
# bash / zsh
export KIT_PIPELINE_CONFIG_PATH="/abs/path/to/pipeline_config_files/kidlang_config_file.yml"
conda run -n neurowaves quarto render report.qmd

# Windows PowerShell
$env:KIT_PIPELINE_CONFIG_PATH = "C:\path\to\pipeline_config_files\kidlang_config_file.yml"
conda run -n neurowaves quarto render report.qmd
```

Without the env var, the qmd falls back to `../pipeline_config_files/config_template.yml`.

## YAML knobs

```yaml
reports:
  enabled: true                 # master switch
  quarto_env: neurowaves        # fallback if quarto is not on PATH
  quarto_path: null             # optional explicit executable path
  scripts:
    1-kit_count_sanity_check_single_channel: true
    2-kit_con_to_fif: true
    2-kit_con_to_fif_manual: true
    ...
  formats: ["html", "pdf"]      # any subset
  fail_on_error: false          # if true, a render failure raises in the pipeline
  output_dir: null              # null = <bids_root>/derivatives/pipeline_report
```

## Features
- **Dataset Report**: auto-generated BIDS summary via `mne_bids.make_report`.
- **Per-step explanations**: every section opens with plain-English background on the abbreviations, file formats, coordinate frames, and metrics used.
- **Coregistration optimization**: shows kept-vs-dropped coils per recording, with the chosen RMS, the "drop policy" decision, and the visualization PNG.
- **FreeSurfer reconstruction audit**: reports per-subject T1 input, run/resume/skip action, status, duration, output directory, and log paths from the latest stage-8 run.
- **Incremental**: each section is gated on the existence of its summary CSV. Re-rendering after any pipeline step adds (or refreshes) that section.
