"""
Stage 01 -- Trigger extraction and validation.

Reads the three raw KIT ``.con`` runs, detects analog trigger pulses on
MISC 001/002/003 (KIT channels 224/225/226 = visual/auditory/motor), validates
the detected counts against the design (50 trials per condition per run),
applies the measured PROPixx projector lag to the visual events, and writes an
MNE ``.eve`` file plus a BIDS-style ``events.tsv`` per run.

Outputs
-------
derivatives/events/<run>_events.eve
derivatives/events/<run>_events.tsv
derivatives/events/trigger_qc.json
results/table_trigger_counts.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402

import avm_config as cfg  # noqa: E402
from avm_triggers import channel_diagnostics, detect_pulses_on_channel  # noqa: E402

mne.set_log_level("ERROR")

OUT = cfg.DERIV_DIR / "events"
OUT.mkdir(parents=True, exist_ok=True)


def process_run(run: str) -> dict:
    cfg.banner(f"Run {run}: trigger extraction")
    raw = mne.io.read_raw_kit(str(cfg.con_file(run)), preload=False, verbose=False)
    sfreq = raw.info["sfreq"]
    n_samp = raw.n_times

    rows, qc = [], dict(run=run, duration_s=n_samp / sfreq, sfreq=sfreq, channels={})

    for cond, spec in cfg.CONDITIONS.items():
        ch = spec["misc"]
        diag = channel_diagnostics(raw, ch)
        pulses, thr_hi, thr_lo, metrics = detect_pulses_on_channel(
            raw, ch, **cfg.PULSE_KW
        )

        widths = np.array([m["width_ms"] for m in metrics]) if metrics else np.array([])
        amps = np.array([m["amp_max"] for m in metrics]) if metrics else np.array([])
        iti = np.diff(pulses) / sfreq if pulses.size > 1 else np.array([])

        # Photodiode-derived correction: the trigger line is asserted before the
        # participant actually sees the flash on the PROPixx projector.
        shift_samp = 0
        if cond == "visual" and cfg.APPLY_PROJECTOR_CORRECTION:
            shift_samp = int(round(cfg.PROJECTOR_LAG_MS / 1000.0 * sfreq))

        onsets = pulses + shift_samp
        onsets = onsets[(onsets >= 0) & (onsets < n_samp)]

        qc["channels"][cond] = dict(
            channel=ch,
            kit_channel=spec["kit_channel"],
            n_detected=int(pulses.size),
            n_expected=cfg.N_TRIALS_EXPECTED_PER_RUN[cond],
            thr_hi=thr_hi,
            thr_lo=thr_lo,
            width_ms_mean=float(widths.mean()) if widths.size else None,
            width_ms_sd=float(widths.std(ddof=1)) if widths.size > 1 else None,
            amp_max_mean=float(amps.mean()) if amps.size else None,
            iti_s_mean=float(iti.mean()) if iti.size else None,
            iti_s_min=float(iti.min()) if iti.size else None,
            iti_s_max=float(iti.max()) if iti.size else None,
            projector_shift_samples=shift_samp,
            diagnostics=diag,
        )
        print(
            f"  {cond:9s} {ch}  n={pulses.size:3d} (expected "
            f"{cfg.N_TRIALS_EXPECTED_PER_RUN[cond]})  thr_hi={thr_hi:.3f}  "
            f"width={widths.mean() if widths.size else float('nan'):.1f} ms"
        )

        for s in onsets:
            rows.append(dict(sample=int(s), code=spec["event_id"], condition=cond))

    ev = pd.DataFrame(rows).sort_values("sample").reset_index(drop=True)

    events = np.column_stack(
        [ev["sample"].to_numpy(), np.zeros(len(ev), int), ev["code"].to_numpy()]
    ).astype(int)
    mne.write_events(str(OUT / f"run-{run}_events.eve"), events, overwrite=True)

    tsv = pd.DataFrame(
        dict(
            onset=ev["sample"] / sfreq,
            duration=0.0,
            trial_type=ev["condition"],
            value=ev["code"],
            sample=ev["sample"],
        )
    )
    tsv.to_csv(OUT / f"run-{run}_events.tsv", sep="\t", index=False, float_format="%.4f")

    qc["n_events_total"] = int(len(ev))
    return qc


def main():
    qcs = [process_run(r) for r in cfg.RUNS]
    cfg.save_json(qcs, OUT / "trigger_qc.json")

    recs = []
    for q in qcs:
        for cond, c in q["channels"].items():
            recs.append(
                dict(
                    run=q["run"],
                    condition=cond,
                    kit_channel=c["kit_channel"],
                    mne_channel=c["channel"],
                    n_detected=c["n_detected"],
                    n_expected=c["n_expected"],
                    pulse_width_ms=c["width_ms_mean"],
                    iti_mean_s=c["iti_s_mean"],
                    iti_min_s=c["iti_s_min"],
                    iti_max_s=c["iti_s_max"],
                )
            )
    df = pd.DataFrame(recs)
    df.to_csv(cfg.RESULTS_DIR / "table_trigger_counts.csv", index=False)

    cfg.banner("Trigger summary")
    print(df.to_string(index=False))
    tot = df.groupby("condition")[["n_detected", "n_expected"]].sum()
    print("\nTotals across runs:")
    print(tot.to_string())
    ok = bool((df["n_detected"] == df["n_expected"]).all())
    print(f"\nAll runs match design: {ok}")


if __name__ == "__main__":
    main()
