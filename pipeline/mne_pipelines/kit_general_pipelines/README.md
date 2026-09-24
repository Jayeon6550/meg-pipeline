# NeuroWaves KIT general pipeline

Generic, YAML-driven pipeline for processing **MEG data** acquired on the **KIT system** at NYUAD. Each numbered script in this folder is one stage; together they take raw `.con` recordings through KIT→FIF conversion, coregistration, filtering, event extraction, epoching, and (optionally) source-level analysis. After every successful stage the pipeline re-renders an HTML + PDF report that explains what happened.

The pipeline is **dataset-agnostic** — point a YAML config at any BIDS-organized KIT MEG dataset and the same scripts work. The KidLang study is one example configured under `pipeline_config_files/kidlang_config_file.yml`.

---

## I just want to run it — where do I start?

→ **[`SETUP.md`](SETUP.md)** — full cross-platform installation walkthrough (Windows / macOS / Linux). Conda or pip, with troubleshooting.

The dependency manifests are next to `SETUP.md`:

- [`environment.yml`](environment.yml) — conda recipe (recommended). Creates an env named `neurowaves`.
- [`requirements.txt`](requirements.txt) — pip alternative.

System tools (Quarto, optional LaTeX) are described in §4 of `SETUP.md`.

---

## The pipeline stages

| # | Script | Reads | Writes (under `<bids_root>/derivatives/`) |
|---|---|---|---|
| 1 | `1-kit_count_sanity_check_single_channel.py` | raw `.con`, `events.csv` | `1-kit_count_sanity_check_single_channel/sanity_check_overview.csv` |
| 2 | `2-kit_con_to_fif.py` (automatic) or `2-kit_con_to_fif_manual.py` (GUI) | `.con`, `.mrk`, ELP, HSP | selected step-2 folder under `derivatives/`, containing `sub-*/*_desc-rawkit_raw.fif` |
| 3 | `3-kit_fif_plot_headshape_sensor_alignment.py` | step-2 `.fif` | `3-kit_fif_plot_headshape_sensor_alignment/sub-*/*.png` |
| 4 | `4-kit_apply_filters.py` | step-2 `.fif` | `4-kit_apply_filters/sub-*/*_desc-filtered_raw.fif` |
| 5 | `5-kit_compute_events_single_channel.py` *(or `5-a-...STI014.py`)* | filtered `.fif` | `5-kit_compute_events_single_channel/sub-*/*_events.eve`, `*_events_detail.tsv`, stim plots |
| 6 | `6-kit_evoked_response_single_channel.py` | filtered `.fif` + `.eve` | `6-kit_evoked_response_single_channel/epochs_evoked_summary.csv` + per-event-type `_epo.fif` / `_ave.fif` |
| 7 | `7-kit_mri_coreg.py` | step-2 `.fif` + per-subject MRI | manual GUI; produces a `*-trans.fif` file |

Run them in numerical order against the **same YAML config**:

```bash
python <stage_script>.py -c pipeline_config_files/<your_dataset>_config_file.yml
```

Each script writes a timestamped copy of the config it was run with into its own output folder, so you always know which parameters produced which derivatives.

Stage 2 is selected with `kit2fiff.coreg.mode`:

```yaml
kit2fiff:
  coreg:
    mode: automatic  # or manual
```

You can continue invoking `2-kit_con_to_fif.py` in both cases. When the mode is
`manual`, it dispatches to `2-kit_con_to_fif_manual.py`, which opens one
preloaded KIT-to-FIFF GUI per recording. Adjust the alignment and close the GUI;
the script then saves the accepted transform under
`derivatives/2-kit_con_to_fif_manual/`. Manual mode is serial and ignores
`kit2fiff.n_jobs`. See
`pipeline_config_files/config_template_manual.yml` for a complete example.

---

## The YAML config

One file controls every stage. The full schema and per-key documentation are in the config itself (see [`pipeline_config_files/config_template.yml`](pipeline_config_files/config_template.yml) and [`pipeline_config_files/kidlang_config_file.yml`](pipeline_config_files/kidlang_config_file.yml) for working examples). The top-level blocks are:

- `project` — dataset name and where it lives (`root_override` or `root_env`).
- `subjects` — `include` / `exclude` lists; empty `include` means "all subjects".
- `bids_selection` — optional filters on `sessions`, `tasks`, `runs`, `splits`, `processings`.
- `kit2fiff` — KIT→FIF stim-channel decoding (`stim`, `slope`, `stimthresh`, `stim_code`), coregistration selection (`coreg.mode`: `automatic` or `manual`), **subject-level parallelism** for automatic mode (`n_jobs`), and the automatic **conservative drop policy** (`coreg.min_improvement_abs_mm`, `coreg.min_improvement_rel`).
- `filters` — notch + bandpass settings for stage 4.
- `events` — event-detection parameters for stage 5 / 5-a.
- `epoching` — global and per-event-type epoch windows for stage 6.
- `plots` — stim plot output settings.
- `reports` — switch for the auto-rendered HTML + PDF report (`enabled`, `scripts.<name>`, `formats`, `output_dir`, `fail_on_error`).

---

## The auto-generated report

After every successful run of a numbered script, the pipeline re-renders a Quarto report. By default it lives at:

```
<bids_root>/derivatives/pipeline_report/_output/report.html
<bids_root>/derivatives/pipeline_report/_output/report.pdf
```

(Quarto cache, render logs, and the working copies of `report.qmd` / `_quarto.yml` all live under the same `pipeline_report/` folder — nothing is written back into the source tree.)

The report includes a glossary, per-step explanations, the actual configuration that was used, summary tables, and visualizations (sensor-headshape alignment, automatic-mode before/after coregistration optimization, stim plots, etc.). It is **incremental** — each section appears only if its source data exists — so re-rendering after a new step simply adds that section.

See [`report_generation/README.md`](report_generation/README.md) for details on the runner and how to render the report manually.

---

## Roadmap

Things we'd like to add next (originally tracked in the previous version of this README):

- Averaging using groups from `trial_type`.
- Compute evoked from both filtered and unfiltered data.
- Incremental filtering.
- Allow event code from `trial_type` rather than channel number.
- "Smart plots" that can be downloaded as variables.
- Source space definition.
- MRI alignment coregistration as an automated stage.
- Source space reconstruction.

Contributions welcome — open a PR or an issue on the [GitHub repo](https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation).
