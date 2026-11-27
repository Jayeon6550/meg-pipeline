# Setting up the KIT general pipeline

This document covers the numbered `kit_general_pipelines` stages, their helpers,
and the HTML report on Windows, macOS, and Linux. The dependency recipe is
[`environment.yml`](environment.yml) in this folder. Older project-specific
scripts elsewhere under `mne_pipelines` have separate requirements.

If you only want a one-liner cheat sheet, skip to **[TL;DR](#tldr)** at the bottom.

---

## 1. What you are installing

The dependencies are grouped by the work they support:

| Layer | What | Installed via |
|---|---|---|
| **Python interpreter** | Python 3.11 or 3.12 | Conda recipe |
| **MEG and MRI** | `mne-base` (imports as `mne`), `mne-bids`, `nibabel`, `scikit-learn`, numerical and table packages | Conda recipe |
| **Desktop GUIs and plots** | `mne-kit-gui` 2.x, `PySide6`, `qtpy`, `mne-qt-browser`, `pyvista`, `pyvistaqt`, `vtk`, `matplotlib` | Conda recipe |
| **Reports** | Quarto CLI, IPython, IPykernel, Jupyter client, `nbclient`, `nbformat`, `pyyaml`, `tabulate` | Conda recipe |
| **MRI reconstruction** | FreeSurfer, its license, and Linux/WSL Python with PyYAML | Separate, on the reconstruction host |

The recipe uses conda-forge only and selects OpenBLAS. `mne-base` supplies MNE
without installing every optional MNE application. The GUI dependencies are
listed explicitly, including the PyVista Qt backend used by stages 14 and 15.

New environments use KIT GUI 2.x with Qt. The manual conversion script
already supports this GUI; Mayavi/Traits are needed only by its older 1.x
compatibility path. The report runs through a Jupyter kernel without requiring
the Notebook or JupyterLab server applications.

---

## 2. Prerequisites (check these first)

Before installing anything:

- **Git** and access to the private repository. Request access at
  `nyuad.meg@nyu.edu` before cloning.
- **Disk space**: allow several GB for the environment and package cache,
  plus separate space for FreeSurfer, MRI reconstructions, and datasets.
- **A desktop/display with working OpenGL** for the manual GUIs and 3-D plots.
  Conda installs the libraries, but does not provide a display server or GPU driver.

Check your shell can find Conda:

```bash
conda --version
```

If you don't have conda, install **Miniforge** (lightweight, conda-forge-first, multi-platform) from <https://github.com/conda-forge/miniforge>.

---

## 3. Create or update the Conda environment

From the repo root:

```bash
conda env create -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml
conda activate neurowaves
```

This creates an environment named **`neurowaves`** containing every Python dependency *and* the Quarto CLI binary. Activation puts both `python` and `quarto` on PATH. If an IDE launches the pipeline without activating Conda, the report runner can locate this registered environment and invoke Quarto through `conda run` automatically.

In VS Code or Antigravity, select this environment with **Python: Select
Interpreter**. The launcher uses that selected interpreter. The report normally
uses the same Python as the pipeline.

If `neurowaves` already exists from a previous install and you want to update it in-place:

```bash
conda env update -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml --prune
```

Use `--prune` for this dedicated pipeline environment. It can remove packages
that were installed for unrelated work. The recipe specifies compatible version
ranges, rather than a lockfile: updating can change package versions. Save an
environment export alongside a completed analysis if you need its exact versions.

---

## 4. External tools

The pipeline scripts re-render an HTML report at the end of each run (HTML only: self-contained, with the source movies as videos; no LaTeX is needed). That report is a Quarto document (`report.qmd`). Quarto may be on PATH, configured with `reports.quarto_path`, or installed in the registered Conda environment selected by `reports.quarto_env` (default: `neurowaves`).

Quarto is included in `environment.yml`; a second Quarto installation is not
required. Its Pandoc dependency is also installed by Conda.

Verify after install:

```bash
quarto --version          # should print 1.4 or newer
```

### 4a. FreeSurfer and WSL for stage 13

The environment does not install FreeSurfer or its license. Install FreeSurfer
separately on the Linux reconstruction host and provide `FREESURFER_HOME` and
`FS_LICENSE`, or the corresponding YAML settings. See the
[FreeSurfer/WSL instructions](README.md#freesurfer-reconstruction-on-wsl-or-linuxhpc).

On Windows, the script invokes `python3` inside WSL (Ubuntu-22.04 by default).
That interpreter must have Python 3.10 or newer and PyYAML. Installing the
Windows Conda environment does not install these inside WSL. For the default
Ubuntu distribution, install its Python/YAML packages in a WSL terminal:

```bash
sudo apt update
sudo apt install python3 python3-yaml
python3 -c "import sys, yaml; print(sys.version)"
```

Set `FREESURFER_WSL_DISTRO` to use another installed distribution. The Windows
parent process renders the report after reconstruction. On a Linux host that
also renders reports, run the stage with the full `neurowaves` environment.

---

## 5. Verify your installation

Run these from the repo root with the `neurowaves` env activated:

```bash
# (1) Python imports load
python -c "import mne, mne_bids, mne_kit_gui, mne_qt_browser, nibabel, sklearn, numpy, scipy, pandas, matplotlib, pyvista, pyvistaqt, qtpy, yaml, joblib, tabulate, IPython, ipykernel, jupyter_client, nbclient, nbformat; print('Python deps OK'); mne.sys_info()"

# (2) Quarto is on PATH
quarto --version

# (3) Quarto finds the Python kernel
quarto check jupyter
```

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
MODULE=pipeline.mne_pipelines.kit_general_pipelines
CONFIG=pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml

python -m $MODULE.1-kit_count_sanity_check_single_channel -c $CONFIG
python -m $MODULE.2-kit_con_to_fif -c $CONFIG
python -m $MODULE.3-kit_fif_plot_headshape_sensor_alignment -c $CONFIG
python -m $MODULE.5-kit_detect_bad_channels -c $CONFIG            # GUI: inspect, candidates, confirm
# (python -m $MODULE.5-kit_detect_bad_channels -c $CONFIG --no-gui  # candidates only, labels nothing)
python -m $MODULE.6-kit_ica -c $CONFIG                            # GUI: COGNESTIC ICA, review the proposals
# (python -m $MODULE.6-kit_ica -c $CONFIG --no-gui                 # fit and propose only, excludes nothing)
python -m $MODULE.7-kit_apply_filters -c $CONFIG
python -m $MODULE.8-kit_compute_events_STI014 -c $CONFIG
python -m $MODULE.9-kit_evoked_response_single_channel -c $CONFIG

# Stage 13 runs recon-all + mkheadsurf in Linux/WSL and plans jobs/threads from current resources.
python -m $MODULE.10-freesurfer_reconstruction -c $CONFIG
# Stage 14: reconstruction QC, one review window per subject (--no-gui = compute only).
python -m $MODULE.11-freesurfer_qc -c $CONFIG
# Stage 15: MNE coregistration GUI for the subjects stage 14 approved.
python -m $MODULE.12-kit_mri_coreg -c $CONFIG
# Source analysis (see the docs page 14): 13 automatic coregistration (template),
# 14 forward, 15 inverse, 16 group, 17 cluster statistics, 18 RSA/decoding,
# 19 source movies, 20 dipole fits, 21 spectra of long recordings,
# 22 time-frequency power and inter-trial coherence.
python -m $MODULE.13-kit_auto_coreg -c $CONFIG
python -m $MODULE.14-kit_forward_model -c $CONFIG
python -m $MODULE.15-kit_inverse_solution -c $CONFIG
python -m $MODULE.16-kit_group_source -c $CONFIG
python -m $MODULE.19-kit_source_movie -c $CONFIG
python -m $MODULE.20-kit_dipole_fit -c $CONFIG
python -m $MODULE.21-kit_sleep_spectra -c $CONFIG
python -m $MODULE.22-kit_time_frequency -c $CONFIG
```

To run many stages in one go, set `KIT_PIPELINE_SKIP_REPORT=1` so that the
report is not rendered after every stage, and refresh it once at the end
(the `refresh` command below).

These variable assignments use Bash syntax. In PowerShell, use the full module
and config names as in the quick-start example below. Running with `python -m`
from the repository root makes the local `pipeline` package importable without
installing the repository as a Python distribution.

With `reports.enabled: true`, the scripts request a report refresh after writing
their summaries. Stage 13 also writes a standalone CSV audit on the FreeSurfer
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
        configs/config_<timestamp>.yml          ← every stage keeps the YAML of each run here
    2-kit_con_to_fif/
        sub-Y0312/
            sub-Y0312_..._desc-rawkit_raw.fif
            sub-Y0312_..._desc-coreg.png          ← coreg plot (chosen fit)
            sub-Y0312_..._desc-coregAll.png       ← coreg plot (before-drop view, only on DROP)
            kit2fiff_log.txt
        kit2fiff_summary.csv
    5-kit_fif_plot_headshape_sensor_alignment/
        alignment_summary.csv
        sub-*/ ... .png
    7-kit_detect_bad_channels/
        bad_channels_summary.csv
        sub-*/*_desc-badchannels.json, *_desc-badchannels_metrics.tsv
        sub-*/figures/*.png
    8-kit_ica/
        ica_summary.csv
        sub-*/*_desc-ica_ica.fif, *_desc-ica.json, *_desc-ica_scores.tsv
        sub-*/figures/*.png
    9-kit_apply_filters/
        filter_summary.csv                      ← bad_channels, ica_excluded columns
        sub-*/*_desc-filtered_raw.fif           ← info['bads'] from stage 7, ICA from 8 applied
    3-kit_compute_events_single_channel/
        auto_events_index.csv
        sub-*/ ... .eve  *.tsv
    10-kit_evoked_response_single_channel/
        epochs_evoked_summary.csv
    13-freesurfer_reconstruction/
        subjects/sub-*/                         ← recon-all outputs (SUBJECTS_DIR)
            surf/lh.seghead                     ← scalp (mkheadsurf, stage 13)
            bem/sub-*-head-{dense,medium,sparse}.fif  ← MNE scalp (stage 14)
            bem/sub-*-fiducials.fif             ← MRI fiducials saved in the GUI (stage 15)
        freesurfer_summary.csv                  ← latest per-subject audit
        runs/<run-id>/
            freesurfer_summary.csv
    14-freesurfer_qc/
        freesurfer_qc_summary.csv               ← verdict + key metrics per subject
        freesurfer_qc_metrics.tsv               ← all metrics with cohort z-scores
        sub-*/sub-*_desc-reconqc.json           ← metrics, flags, verdict, provenance
        sub-*/figures/*.png
    15-kit_mri_coreg/
        coreg_summary.csv                       ← one row per subject, with QA distances
        sub-*/sub-*-trans.fif                   ← save from the GUI
        sub-*/sub-*-trans.json                  ← provenance + QA
        sub-*/figures/sub-*_desc-coregqa.png
    16-kit_auto_coreg/ ... 24-kit_source_movie/  ← see the docs page 14 (source analysis)
    20-kit_dipole_fit/
        dipole_fit_summary.csv                  ← one row per fit and dipole (GOF, explained variance, position)
        sub-*/*_desc-dipole.{dip,json}, *_desc-dipole_timecourse.tsv, figures/*
    12-kit_sleep_spectra/
        spectra_summary.csv                     ← one row per recording (band powers, alpha peak)
        sub-*/ses-*/*_desc-psd.tsv, *_desc-bandpower_*.tsv, *_desc-spectra.json, figures/*
    11-kit_time_frequency/
        time_frequency_summary.csv              ← one row per recording and condition (band peaks, ITC peak)
        sub-*/*_cond-*_desc-{power,itc}_tfr.npz (+ .h5), *_desc-bandpower.tsv, *_desc-timefrequency.json, figures/*
            run_metadata.txt
            logs/sub-*.log
    pipeline_report/                              ← the rendered report
        _output/
            report.html
            source/report.qmd, _quarto.yml        ← the template that produced it
        logs/render_log_<timestamp>.txt           ← newest 30 kept
        state/render.lock, report_refresh.json    ← render lock and freshness stamp
        staging/                                  ← transient render folders, empty between renders
```

---

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Quarto cannot be found | Quarto is neither on PATH nor in the configured Conda environment | Check `conda run -n neurowaves quarto --version`, set `reports.quarto_env`, or set `reports.quarto_path` explicitly. |
| `The papermill package is required for processing --execute-params` | An **old** runner was invoked | Pull the latest version of the repo. The current runner does not use `-P` and does not need papermill. |
| `ScannerError: while scanning a double-quoted scalar` on YAML load | Backslash in a double-quoted Windows path | See the Windows path note in §6. Use forward slashes or single quotes. |
| GUI cannot initialize Qt/OpenGL | No desktop/display, incompatible driver, or wrong interpreter | Select the `neurowaves` interpreter and run on a machine with a working graphical session. |
| `No module named 'pipeline'` | The script was launched without the repository on Python's import path | Run `python -m pipeline.mne_pipelines.kit_general_pipelines.<script-name>` from the repository root. |
| Stage 13 cannot import `yaml` in WSL | PyYAML was installed only on Windows | Install `python3-yaml` inside the selected WSL distribution. |
| FreeSurfer uses too much CPU or RAM | The automatic plan is too large for this workload | Set `freesurfer.jobs` and `freesurfer.threads_per_subject` explicitly in the YAML, or use the matching CLI options. |
| Stage 9 reports `existing_output_unverified` | The source, filter settings, or output changed, the stage 7 bad-channel list or the stage 8 ICA exclusions changed, or an older output has no provenance file | Rerun stage 9 with `--overwrite` after checking the configured filters. |
| Reports show old data after a rerun | The report was not refreshed after the source files changed | Run the `report_generation.refresh` command in §6. |
| A stage prints `another render is in progress ... Not waiting.` | The VS Code watcher task or another stage is rendering the same report | Nothing to do: that render re-checks the inputs when it finishes and includes this stage's outputs. |
| A stage prints `quarto render ... exceeded N s and was killed` | Quarto or its Jupyter kernel hung (often while reading from a slow or syncing drive such as Box) | The last report is kept. Check the latest `logs/render_log_*.txt`, then run the `report_generation.refresh` command in §6; raise `reports.render_timeout_s` only if renders legitimately take longer. |

If the report itself fails to render, the full Quarto stderr is in `<bids_root>/derivatives/pipeline_report/logs/render_log_<timestamp>.txt`. The numbered scripts continue even if the render fails (unless you set `reports.fail_on_error: true`).

---

## 9. Updating

To pull new versions of dependencies:

```bash
conda env update -f pipeline/mne_pipelines/kit_general_pipelines/environment.yml --prune
```

Record the installed versions before updating an environment used for an analysis:

```bash
conda env export -n neurowaves > neurowaves-resolved.yml
```

This export records one platform's resolved dependencies. Use the maintained
`environment.yml` when creating the environment on a different operating system.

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

# 3. Point the config at your data.
#    Set MEG_DATA to the folder containing kidlang, or edit
#    pipeline_config_files/kidlang_config.yml -> project.root_override

# 4. Run.
python -m pipeline.mne_pipelines.kit_general_pipelines.2-kit_con_to_fif -c pipeline/mne_pipelines/kit_general_pipelines/pipeline_config_files/kidlang_config.yml

# 5. Open the report.
#    <bids_root>/derivatives/pipeline_report/_output/report.html
```
