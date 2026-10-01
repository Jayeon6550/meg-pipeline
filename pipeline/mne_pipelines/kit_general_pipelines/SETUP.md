# Setting up the KIT general pipeline

This document is the single source of truth for installing every dependency the `kit_general_pipelines` scripts need, on **Windows, macOS, or Linux**. Follow it once and the entire pipeline — including the auto-generated HTML+PDF report — should run end-to-end.

If you only want a one-liner cheat sheet, skip to **[TL;DR](#tldr)** at the bottom.

---

## 1. What you are installing

The pipeline has three layers of dependencies. Knowing which layer something belongs to helps you debug install issues.

| Layer | What | Installed via |
|---|---|---|
| **Python interpreter** | Python ≥ 3.10 | conda / system Python |
| **Python packages** | `mne`, `mne-bids`, `mne-kit-gui`, `PySide6`, `numpy`, `pandas`, `matplotlib`, `pyvista`, `pyyaml`, `tabulate`, `joblib`, `jupyter`, `ipykernel`, `psutil` | conda or pip |
| **System tools** | `quarto` (CLI), `tinytex` (for PDF output) | OS-level installer |

The exact list lives in two manifest files in this folder:

- `requirements.txt` — pip dependencies (use with `pip install -r`)
- `environment.yml` — conda recipe (use with `conda env create -f`)

The pipeline scripts also import only stdlib + the packages above. No exotic dependencies, no Windows-only libraries, no GPU requirements.

---

## 2. Prerequisites (check these first)

Before installing anything:

- **Git** and access to the private repository. Request access at
  `nyuad.meg@nyu.edu` before cloning.
- **Disk space**: ~3 GB for the full conda env (mostly MNE + VTK).
- **Admin rights are NOT required** if you install conda in your user directory and Quarto via `quarto install tinytex`.

Check your shell can find conda or pip:

```bash
conda --version         # ideally Miniconda or Miniforge >= 23.x
python --version        # >= 3.10
```

If you don't have conda, install **Miniforge** (lightweight, conda-forge-first, multi-platform) from <https://github.com/conda-forge/miniforge>.

---

## 3. Install Python + dependencies — two paths

Pick **one** of the two paths. **Conda is strongly recommended** because PyVista/VTK and Quarto come pre-built and there's no compiler dance.

### 3a. Path A — Conda (recommended)

From the repo root:

```bash
conda env create -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml
conda activate neurowaves
```

This creates an environment named **`neurowaves`** containing every Python dependency *and* the Quarto CLI binary. Activation puts both `python` and `quarto` on PATH. If an IDE launches the pipeline without activating Conda, the report runner can locate this registered environment and invoke Quarto through `conda run` automatically.

If `neurowaves` already exists from a previous install and you want to update it in-place:

```bash
conda env update -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml --prune
```

### 3b. Path B — pip + venv

If you can't use conda (corporate restriction, lightweight machine, etc.):

```bash
# Create a fresh virtual environment with Python 3.10+
python -m venv .venv

# Activate it
#   Windows PowerShell:
.venv\Scripts\Activate.ps1
#   macOS / Linux:
source .venv/bin/activate

# Install Python deps
pip install -r pipeline/mne_pipelines/kit_general_pipelines/requirements.txt
```

You still need to install Quarto separately (see next section); pip won't manage it.

⚠️ **On Linux** `pyvista` may pull in `vtk` from PyPI which needs OpenGL headers. If the install fails with a `vtk` build error, switch to the conda path or run `sudo apt-get install libgl1-mesa-glx` first.

---

## 4. Install Quarto (the report renderer)

The pipeline scripts re-render an HTML + PDF report at the end of each run. That report is a Quarto document (`report.qmd`). Quarto may be on PATH, configured with `reports.quarto_path`, or installed in the registered Conda environment selected by `reports.quarto_env` (default: `neurowaves`).

| OS | How to install Quarto |
|---|---|
| **Conda path** | already installed by step 3a — verify with `quarto --version` |
| **Windows (pip path)** | download the `.msi` from <https://quarto.org/docs/get-started/> and install it |
| **macOS (pip path)** | `brew install --cask quarto`  *or* download the `.pkg` |
| **Linux (pip path)** | download the `.deb` / `.rpm` / tarball from <https://quarto.org/docs/get-started/> |

Verify after install:

```bash
quarto --version          # should print 1.4 or newer
```

### 4a. PDF rendering: install TinyTeX (one-time)

The HTML output works out of the box. For PDF, Quarto needs a LaTeX distribution. The cleanest way is to let Quarto manage it for you:

```bash
quarto install tinytex
```

This downloads a small (~150 MB) self-contained LaTeX distribution under your home directory. No admin rights needed. It works the same on Windows / macOS / Linux.

You only need to do this once per machine. If you have an existing system LaTeX (MacTeX / TeX Live / MiKTeX) you can skip this step — Quarto will pick it up automatically.

If you don't need PDF at all (only HTML), you can skip TinyTeX. In any pipeline YAML, set:

```yaml
reports:
  formats: ["html"]   # drop "pdf"
```

---

## 5. Verify your installation

Run these from the repo root with the `neurowaves` env activated:

```bash
# (1) Python imports load
python -c "import mne, mne_bids, mne_kit_gui, numpy, pandas, matplotlib, pyvista, yaml, joblib; print('Python deps OK')"

# (2) Quarto is on PATH
quarto --version

# (3) PDF toolchain is set up (only if you need PDF output)
quarto check
```

`quarto check` does a self-diagnosis: Python kernel detected, LaTeX detected, etc. Anything in red there will need fixing before the report's PDF will render.

---

## 6. Configure and run

The pipeline is driven by a single YAML config per dataset. There is one already prepared for the KidLang study:

```
pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml
```

Open it and either:

- Set `project.root_override` to the absolute path of the folder *containing* your BIDS dataset folder (e.g. `D:/MEG_Data` if your BIDS dataset lives at `D:/MEG_Data/kidlang/`). **Watch the YAML quoting on Windows paths** — see the note below.
- Or set the `MEG_DATA` environment variable to that path, in which case `root_override` can be left `null`.

Relative `root_override` or `MEG_DATA` paths are resolved from the YAML file's
directory, independently of the shell's current directory.

> **Windows path note:** YAML's double-quoted strings interpret `\` as an escape character, so `root_override: "D:\MEG_Data"` will fail to parse. Use any of these instead:
> ```yaml
> root_override: "D:/MEG_Data"        # forward slashes (recommended; cross-platform)
> root_override: 'D:\MEG_Data'        # single quotes (no escape interpretation)
> root_override: "D:\\MEG_Data"       # double-escaped backslashes
> ```

Then run any of the numbered scripts in order:

```bash
SCRIPTS_DIR=pipeline/mne_pipelines/kit_general_pipelines
CONFIG=$SCRIPTS_DIR/pipeline_config_files/kidlang_config.yml

python $SCRIPTS_DIR/1-kit_count_sanity_check_single_channel.py -c $CONFIG
python $SCRIPTS_DIR/2-kit_con_to_fif.py                         -c $CONFIG
python $SCRIPTS_DIR/3-kit_fif_plot_headshape_sensor_alignment.py -c $CONFIG
python $SCRIPTS_DIR/4-kit_apply_filters.py                       -c $CONFIG
python $SCRIPTS_DIR/5-a-kit_compute_events_STI014.py              -c $CONFIG
python $SCRIPTS_DIR/6-kit_evoked_response_single_channel.py      -c $CONFIG

# Stage 8 runs recon-all in Linux/WSL and plans jobs/threads from current resources.
python $SCRIPTS_DIR/8-freesurfer_reconstruction_script.py \
    -c $CONFIG
python $SCRIPTS_DIR/7-kit_mri_coreg.py                           -c $CONFIG
```

(On Windows PowerShell substitute `$SCRIPTS_DIR` with the `pipeline\...` path or define your own variable with `$SCRIPTS_DIR = "pipeline\..."`.)

With `reports.enabled: true`, the scripts request a report refresh after writing
their summaries. Stage 8 also writes a standalone CSV audit on the FreeSurfer
host. If Quarto is unavailable there, refresh the report later on a computer
with Quarto:

```bash
python -m pipeline.mne_pipelines.kit_general_pipelines.report_generation.refresh --config $CONFIG
```

---

## 7. Where the outputs land

The scripts write **only** under `<bids_root>/derivatives/`. The source code directory is never written to.

```
<bids_root>/derivatives/
    1-kit_count_sanity_check_single_channel/
        sanity_check_overview.csv
        config_<timestamp>.yml
    2-kit_con_to_fif/            # or 2-kit_con_to_fif_manual/
        sub-Y0312/
            sub-Y0312_..._desc-rawkit_raw.fif
            sub-Y0312_..._desc-coreg.png          ← coreg plot (chosen fit)
            sub-Y0312_..._desc-coregAll.png       ← coreg plot (before-drop view, only on DROP)
            kit2fiff_log.txt
        kit2fiff_summary.csv
    3-kit_fif_plot_headshape_sensor_alignment/
        alignment_summary.csv
        sub-*/ ... .png
    4-kit_apply_filters/
        ...
    5-kit_compute_events_single_channel/
        auto_events_index.csv
        sub-*/ ... .eve  *.tsv
    6-kit_evoked_response_single_channel/
        epochs_evoked_summary.csv
    7-kit_mri_coreg/
        coreg_summary.csv
        sub-*/sub-*-trans.fif                   ← save from the GUI
    8-freesurfer_reconstruction_script/
        subjects/sub-*/                         ← recon-all outputs (SUBJECTS_DIR)
        freesurfer_summary.csv                  ← latest per-subject audit
        runs/<run-id>/
            freesurfer_summary.csv
            run_metadata.txt
            logs/sub-*.log
    pipeline_report/                              ← the rendered report
        _output/
            report.html
            report.pdf
        render_log_<timestamp>.txt
        .quarto/                                  ← Quarto cache
        _output/, _freeze/                        ← Quarto's working dirs
```

---

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Quarto cannot be found | Quarto is neither on PATH nor in the configured Conda environment | Check `conda run -n neurowaves quarto --version`, set `reports.quarto_env`, or set `reports.quarto_path` explicitly. |
| `The papermill package is required for processing --execute-params` | An **old** runner was invoked | Pull the latest version of the repo. The current runner does not use `-P` and does not need papermill. |
| `ScannerError: while scanning a double-quoted scalar` on YAML load | Backslash in a double-quoted Windows path | See the Windows path note in §6. Use forward slashes or single quotes. |
| `vtk` install error from pip on Linux | Missing OpenGL headers | Either install `libgl1-mesa-glx` (Debian/Ubuntu) or switch to the conda path. |
| `tlmgr: command not found` during PDF render | LaTeX not installed | `quarto install tinytex` |
| FreeSurfer uses too much CPU or RAM | The automatic plan is too large for this workload | Set `freesurfer.jobs` and `freesurfer.threads_per_subject` explicitly in the YAML, or use the matching CLI options. |
| Stage 4 reports `existing_output_unverified` | The source, filter settings, or output changed, or an older output has no provenance file | Rerun stage 4 with `--overwrite` after checking the configured filters. |
| Reports show old data after a rerun | The report was not refreshed after the source files changed | Run the `report_generation.refresh` command in §6. |

If the report itself fails to render, the full Quarto stderr is in `<bids_root>/derivatives/pipeline_report/render_log_<timestamp>.txt`. The numbered scripts continue even if the render fails (unless you set `reports.fail_on_error: true`).

---

## 9. Updating

To pull new versions of dependencies:

```bash
# Conda path:
conda env update -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml --prune

# pip path:
pip install -U -r pipeline/mne_pipelines/kit_general_pipelines/requirements.txt
```

`mne` and `mne-bids` evolve fast; an update from time to time is recommended.

---

<a name="tldr"></a>
## TL;DR

```bash
# 1. Clone the repo and cd into it.
git clone https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation.git
cd neurowaves-lab-documentation

# 2. Create the env (one time).
conda env create -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml
conda activate neurowaves

# 3. (Optional, for PDF reports) install TinyTeX.
quarto install tinytex

# 4. Point the config at your data.
#    Set MEG_DATA to the folder containing kidlang, or edit
#    pipeline_config_files/kidlang_config.yml -> project.root_override

# 5. Run.
python pipeline/mne_pipelines/kit_general_pipelines/2-kit_con_to_fif.py \
    -c pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml

# 6. Open the report.
#    <bids_root>/derivatives/pipeline_report/_output/report.html
```
