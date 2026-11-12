"""
Stage 11 -- Render source-estimate frames for the interactive time viewer.

Produces one cortical rendering per time point per condition, which the HTML
viewer in ``viewer/`` flips through under slider control.

The colour scale is fixed per condition across the whole time range. This is
the point of the exercise: if each frame were scaled to its own maximum, the
brain would look equally active at every moment and the animation would show
nothing. With a fixed scale, the pre-stimulus baseline is genuinely dark, the
response genuinely brightens, and the decay is visible.

Outputs
-------
viewer/frames/<condition>-NN.webp
viewer/frames/manifest.json
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mne  # noqa: E402

import avm_config as cfg  # noqa: E402

mne.set_log_level("ERROR")

SRC = cfg.DERIV_DIR / "source"
VIEW = cfg.PROJECT_ROOT / "viewer"
FRAMES = VIEW / "frames"
FRAMES.mkdir(parents=True, exist_ok=True)

METHOD = "dSPM"
TMIN, TMAX, STEP = -0.200, 0.500, 0.010      # 71 frames
SIZE = (560, 560)
# Percentiles of |dSPM| over the post-stimulus period, used to set a colour
# scale that is then held fixed across all frames of that condition.
CLIM_PCT = (96.0, 99.0, 99.95)


def frame_times():
    n = int(round((TMAX - TMIN) / STEP)) + 1
    return np.round(TMIN + STEP * np.arange(n), 4)


def render_condition(cond):
    """Render every frame for one condition.

    Deliberately run in its own process. Creating a second and third PyVista
    ``Brain`` in the same interpreter leaves the render context in a state
    where ``set_time`` silently stops updating the scene, so every frame after
    the first comes out identical. A fresh process per condition is the only
    reliable fix, and it costs nothing.
    """
    import mne.viz

    mne.viz.set_3d_backend("pyvistaqt")
    times = frame_times()
    stc = mne.read_source_estimate(str(SRC / f"{cond}_{METHOD}"),
                                   subject="fsaverage")
    post = stc.copy().crop(0.0, TMAX).data
    lims = [float(np.percentile(np.abs(post), p)) for p in CLIM_PCT]
    print(f"  {cond}: fixed colour scale {np.round(lims, 2).tolist()} "
          f"(percentiles {CLIM_PCT} of |{METHOD}| after stimulus)", flush=True)

    brain = stc.plot(
        subject="fsaverage", subjects_dir=str(cfg.SUBJECTS_DIR),
        hemi="split", views=["lateral", "medial"], surface="inflated",
        size=SIZE, background="white", foreground="black",
        cortex="low_contrast", colormap="hot",
        clim=dict(kind="value", lims=lims),
        initial_time=float(times[0]), time_viewer=False,
        show_traces=False, colorbar=False, smoothing_steps=7,
        time_label=None, verbose=False,
    )
    for i, t in enumerate(times):
        brain.set_time(float(t))
        brain.save_image(str(FRAMES / f"{cond}-{i:02d}.webp"))
        if i % 10 == 0:
            print(f"    frame {i:3d}/{len(times) - 1}  t = {t * 1000:+7.1f} ms",
                  flush=True)
    brain.close()
    cfg.save_json(dict(clim=lims, color=cfg.CONDITIONS[cond]["color"],
                       n_frames=len(times)),
                  FRAMES / f"_clim_{cond}.json")


def main():
    if len(sys.argv) > 1:                      # child process, one condition
        render_condition(sys.argv[1])
        return

    import subprocess

    cfg.banner("Rendering source-estimate frames")
    times = frame_times()
    print(f"  {len(times)} frames from {TMIN * 1000:.0f} to {TMAX * 1000:.0f} ms "
          f"in {STEP * 1000:.0f} ms steps, {METHOD}")

    manifest = dict(method=METHOD, times=times.tolist(),
                    step_ms=STEP * 1000, conditions={})

    for cond in cfg.CONDITIONS:
        print(f"\n  --- {cond} (separate process) ---", flush=True)
        rc = subprocess.run([sys.executable, "-u", str(Path(__file__).resolve()),
                             cond]).returncode
        if rc != 0:
            raise SystemExit(f"rendering failed for {cond} (exit {rc})")
        manifest["conditions"][cond] = cfg.load_json(FRAMES / f"_clim_{cond}.json")
        manifest["conditions"][cond]["pattern"] = f"frames/{cond}-{{i:02d}}.webp"

    # sensor-level global field power, drawn as a trace under the slider
    ev = {e.comment: e for e in mne.read_evokeds(
        str(cfg.DERIV_DIR / "preproc" / "task-avm_desc-clean_ave.fif"),
        verbose=False)}
    gfp = {}
    for cond, e in ev.items():
        c = e.copy().crop(TMIN, TMAX)
        g = c.data.std(axis=0) * 1e15
        idx = np.searchsorted(c.times, times)
        idx = np.clip(idx, 0, len(c.times) - 1)
        gfp[cond] = dict(times_ms=(times * 1000).tolist(),
                         gfp_fT=np.round(g[idx], 2).tolist(),
                         peak_ms=float(c.times[int(np.argmax(g))] * 1000),
                         n_trials=int(e.nave))
    manifest["gfp"] = gfp

    peaks = {}
    try:
        import pandas as pd
        df = pd.read_csv(cfg.RESULTS_DIR / "table_source_peaks.csv")
        for cond in cfg.CONDITIONS:
            row = df[(df.condition == cond) & (df.method == METHOD)].iloc[0]
            peaks[cond] = dict(
                roi_label=str(row["roi_label"]),
                roi_latency_ms=float(row["roi_latency_ms"]),
                sensor_peak_ms=float(row["sensor_peak_ms"]))
    except Exception as exc:
        print(f"  peak table unavailable: {exc}")
    manifest["peaks"] = peaks

    cfg.save_json(manifest, FRAMES / "manifest.json")
    # Also emit the manifest as a script, so the viewer works when the HTML is
    # opened directly from disk. A fetch() of a local JSON file is blocked by
    # the browser's cross-origin rules on file:// URLs; a <script> tag is not.
    import json as _json
    (FRAMES / "manifest.js").write_text(
        "window.AVM_MANIFEST = " + _json.dumps(manifest, indent=1) + ";\n",
        encoding="utf-8")
    for f in FRAMES.glob("_clim_*.json"):
        f.unlink()

    n = sum(len(times) for _ in cfg.CONDITIONS)
    total = sum(p.stat().st_size for p in FRAMES.glob("*.webp"))
    print(f"\n  {n} frames, {total / 1e6:.1f} MB total")
    print("\nStage 11 complete.")


if __name__ == "__main__":
    main()
