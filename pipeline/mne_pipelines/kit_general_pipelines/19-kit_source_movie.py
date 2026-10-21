# 19-kit_source_movie.py
# Stage 19: movies of the source estimates over time, to play and watch the
# activity unfold on the cortex, at the individual and at the group level.
#
# Input: the stage-15 estimates on fsaverage (individual level: one movie per
# subject and condition, the subject's recordings averaged with nave weights
# as in stage 16) and the stage-16 grand averages and contrasts (group level).
#
# Every frame is a grid of cortical surface views (hemispheres x views, as the
# still figures of stages 15 and 16) at one time point, above a time line: the
# peak absolute value of the estimate over the movie window with a cursor at
# the frame's time and the time in ms (0 = the event). Frames are rendered in parallel
# (source.movies.n_jobs; about two seconds per frame per core); the colour scale is
# computed once over the whole time window and kept fixed, so a frame that is
# brighter is an instant with more activity, not a rescaled one. Frames are
# rendered with MNE's matplotlib backend (no window, no GPU; MNE's 3-D Brain
# renders empty when hidden on this workstation).
#
# Outputs, under derivatives/19-kit_source_movie/:
#   sub-<id>/sub-<id>_cond-<name>_desc-<method>_space-fsaverage_movie.gif     individual
#   group/cond-<name>_desc-<method>_space-fsaverage_movie.gif                  group averages
#   group/contrast-<name>_desc-<method>_space-fsaverage_movie.gif              group contrasts
#   ... the same stem with .mp4 (H.264, shown with play/pause and a seek bar in
#       the HTML report; needs imageio-ffmpeg), .html (a stand-alone player:
#       play/pause, scrubbing, speed, opens in any browser), _movie.json (what
#       the movie was made from; a movie is re-rendered when its estimate or
#       the movie settings change) and _desc-peakframe.png (the frame at the
#       peak, a still image of the movie)
#   source_movie_summary.csv       one row per movie
#   configs/config_<timestamp>.yml
#
# Settings: source.movies (see pipeline_config_files/config_template.yml).

import argparse
import base64
import html
import io
import json
import sys
from pathlib import Path

import numpy as np

import mne

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from pipeline.mne_pipelines.kit_general_pipelines.report_generation.runner import render_pipeline_report  # noqa: E402
from pipeline.mne_pipelines.kit_general_pipelines.source_common import (  # noqa: E402
    FSAVERAGE,
    STAGE_GROUP,
    ConditionCatalog,
    figure_to_array,
    group_settings,
    load_config,
    natural_key,
    now_iso,
    read_stc,
    resolve_bids_root,
    select_subjects,
    snapshot_config,
    stage10_subject_conditions,
    stage_root,
    stc_brain_views,
    subject_condition_stc,
    template_subjects_dir,
    truthy,
)
from pipeline.mne_pipelines.kit_general_pipelines.utilities import load_summary_rows, merge_summary_rows, replace_file  # noqa: E402
from pipeline.mne_pipelines.kit_general_pipelines.source_common import read_json, use_agg, write_json  # noqa: E402

# Bump when the look of the frames changes, so existing movies are re-rendered.
MOVIE_VERSION = 2  # 2: time line under the brain views

STAGE_MOVIE = "19-kit_source_movie"
SUMMARY_COLUMNS = [
    "timestamp", "level", "subject", "kind", "name", "definition", "method", "n_frames", "tmin", "tmax",
    "step_ms", "fps", "clim", "peak_time_s", "gif", "mp4", "html", "peak_frame", "status", "message", "mne_version",
]
VALID_LEVELS = ("individual", "group")


# -------------------------------
# Settings
# -------------------------------
def movie_settings(cfg) -> dict:
    movies = ((cfg.get("source") or {}).get("movies") or {})
    levels = [str(v).strip().lower() for v in (movies.get("levels") or list(VALID_LEVELS))]
    bad = [v for v in levels if v not in VALID_LEVELS]
    if bad:
        raise ValueError(f"source.movies.levels must be a subset of {VALID_LEVELS} (got {bad})")
    formats = [str(v).strip().lower() for v in (movies.get("formats") or ["mp4", "gif", "html"])]
    bad = [v for v in formats if v not in ("gif", "html", "mp4")]
    if bad:
        raise ValueError(f"source.movies.formats must be a subset of gif, html, mp4 (got {bad})")
    clim = movies.get("clim", "auto")
    if isinstance(clim, dict):
        lims = [float(v) for v in clim.get("lims", [])]
        if len(lims) != 3:
            raise ValueError("source.movies.clim.lims needs three values [low, mid, high]")
        clim = {"kind": str(clim.get("kind", "value")), "lims": lims}
    elif clim is None or str(clim).lower() == "auto":
        clim = "auto"
    else:
        raise ValueError("source.movies.clim must be 'auto' or {kind: value|percent, lims: [a, b, c]}")
    return {
        "enabled": truthy(movies.get("enabled", True), True),
        "levels": levels,
        "conditions": list(movies.get("conditions") or []),
        "contrasts": truthy(movies.get("contrasts", True), True),
        "tmin": None if movies.get("tmin") is None else float(movies["tmin"]),
        "tmax": None if movies.get("tmax") is None else float(movies["tmax"]),
        "step_ms": float(movies.get("step_ms", 20.0)),
        "fps": float(movies.get("fps", 8.0)),
        "max_frames": max(2, int(movies.get("max_frames", 80))),
        "n_jobs": int(movies.get("n_jobs", -2)),  # joblib convention: -1 = all cores, -2 = all but one
        "hemis": [str(v) for v in (movies.get("hemis") or ["lh", "rh"])],
        "views": [str(v) for v in (movies.get("views") or ["lat", "med"])],
        "colormap": str(movies.get("colormap", "hot")),
        "clim": clim,
        "clim_percentiles": [float(v) for v in (movies.get("clim_percentiles") or [90.0, 95.0, 99.5])],
        "formats": formats,
        "dpi": int(movies.get("dpi", 80)),
        "timeline": truthy(movies.get("timeline", True), True),
    }


# -------------------------------
# Rendering
# -------------------------------
def _frame_times(stc: mne.SourceEstimate, settings: dict) -> tuple[np.ndarray, float]:
    """Frame times inside the window, at most max_frames (the step grows when needed)."""
    tmin = stc.tmin if settings["tmin"] is None else max(float(settings["tmin"]), float(stc.tmin))
    tmax = float(stc.times[-1]) if settings["tmax"] is None else min(float(settings["tmax"]), float(stc.times[-1]))
    if tmax <= tmin:
        raise ValueError(f"movie window [{tmin}, {tmax}] is empty for an estimate spanning "
                         f"[{stc.tmin:.3f}, {stc.times[-1]:.3f}] s")
    step = settings["step_ms"] / 1000.0
    n = int(np.floor((tmax - tmin) / step)) + 1
    if n > settings["max_frames"]:
        step = (tmax - tmin) / (settings["max_frames"] - 1)
        n = settings["max_frames"]
    times = tmin + np.arange(n) * step
    # snap to the estimate's own samples
    idx = np.unique(np.searchsorted(stc.times, times, side="left").clip(0, len(stc.times) - 1))
    return stc.times[idx], step


def _fixed_clim(stc: mne.SourceEstimate, times: np.ndarray, settings: dict) -> dict:
    if settings["clim"] != "auto":
        return dict(settings["clim"])
    sel = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
    data = np.abs(stc.data[:, sel])
    lims = [float(np.percentile(data, p)) for p in settings["clim_percentiles"]]
    if lims[2] <= 0:
        lims = [0.0, 0.5, 1.0]
    if not (lims[0] < lims[1] < lims[2]):
        lims = [lims[2] * 0.5, lims[2] * 0.75, lims[2]]
    if settings.get("diverging"):
        # a contrast is signed: both directions on the same scale (as stage 16)
        return {"kind": "value", "pos_lims": lims}
    return {"kind": "value", "lims": lims}


def _clim_values(clim: dict) -> list[float]:
    return list(clim.get("lims") or clim.get("pos_lims") or [])


def _timeline(curve_times: np.ndarray, curve: np.ndarray, t: float, width_px: int, dpi: int) -> np.ndarray:
    """A strip as wide as the frame: the peak |value| of the estimate over the movie
    window, a cursor at ``t`` and the time in large type (0 ms = the event)."""
    from PIL import Image
    plt = use_agg()
    fig = plt.figure(figsize=(max(width_px, 200) / dpi, 120 / dpi), dpi=dpi)
    ax = fig.add_axes([0.07, 0.34, 0.78, 0.52])
    ms = curve_times * 1000.0
    ax.fill_between(ms, 0, curve, color="#f39c12", alpha=0.35, lw=0)
    ax.plot(ms, curve, color="#d35400", lw=1.2)
    if ms[0] <= 0 <= ms[-1]:
        ax.axvline(0, color="0.4", lw=0.8, ls="--")
    ax.axvline(t * 1000.0, color="black", lw=1.8)
    ax.set_xlim(ms[0], ms[-1])
    ax.set_ylim(0, float(np.max(curve)) * 1.08 if np.max(curve) > 0 else 1)
    ax.set_yticks([])
    ax.tick_params(labelsize=7)
    ax.set_xlabel("time (ms, 0 = event)", fontsize=7, labelpad=1)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    fig.text(0.93, 0.55, f"{t * 1000:.0f} ms", ha="center", va="center", fontsize=13, fontweight="bold")
    array = figure_to_array(fig)[:, :, :3]
    if array.shape[1] != width_px:
        height = max(1, int(round(array.shape[0] * width_px / array.shape[1])))
        array = np.asarray(Image.fromarray(array).resize((width_px, height), Image.LANCZOS))
    return array


def _render_one(stc: mne.SourceEstimate, t: float, clim: dict, settings: dict, subjects_dir: Path,
                label: str, curve_times: np.ndarray | None = None, curve: np.ndarray | None = None) -> np.ndarray:
    fig = stc_brain_views(
        stc, FSAVERAGE, subjects_dir, initial_time=float(t), clim=clim, hemis=tuple(settings["hemis"]),
        views=tuple(settings["views"]), colormap=settings["colormap"],
        title=f"{label}    t = {t * 1000:.0f} ms",
    )
    fig.set_dpi(settings["dpi"])
    frame = figure_to_array(fig)[:, :, :3]
    if settings.get("timeline", True) and curve is not None and len(curve) > 1:
        strip = _timeline(curve_times, curve, float(t), frame.shape[1], settings["dpi"])
        frame = np.vstack([frame, strip])
    return frame


def _render_frames(stc: mne.SourceEstimate, times: np.ndarray, clim: dict, settings: dict,
                   subjects_dir: Path, label: str) -> list[np.ndarray]:
    """One surface grid per frame; about two seconds each, so frames render in parallel (joblib)."""
    sel = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
    curve_times = stc.times[sel]
    curve = np.abs(stc.data[:, sel]).max(axis=0)
    n_jobs = settings["n_jobs"]
    if n_jobs != 1 and len(times) > 1:
        try:
            from joblib import Parallel, delayed
            frames = Parallel(n_jobs=n_jobs, prefer="processes", verbose=0)(
                delayed(_render_one)(stc, float(t), clim, settings, subjects_dir, label, curve_times, curve)
                for t in times
            )
            print(f"    {len(times)} frames rendered ({n_jobs} jobs)")
        except ImportError:
            print("    joblib is not installed; rendering the frames one by one")
            n_jobs = 1
    if n_jobs == 1 or len(times) == 1:
        frames = []
        for index, t in enumerate(times):
            frames.append(_render_one(stc, float(t), clim, settings, subjects_dir, label, curve_times, curve))
            if (index + 1) % 10 == 0 or index + 1 == len(times):
                print(f"    {index + 1}/{len(times)} frames")
    # equal size (bbox differences between frames would break the GIF)
    h = min(f.shape[0] for f in frames)
    w = min(f.shape[1] for f in frames)
    return [f[:h, :w] for f in frames]


def _write_gif(frames: list[np.ndarray], path: Path, fps: float) -> None:
    from PIL import Image
    images = [Image.fromarray(frame) for frame in frames]
    duration_ms = max(20, int(round(1000.0 / fps)))
    temporary = path.with_name(path.stem + ".pending.gif")
    images[0].save(temporary, save_all=True, append_images=images[1:], duration=duration_ms, loop=0, optimize=False)
    replace_file(temporary, path)


def _mp4_unavailable() -> str:
    """'' when MP4 can be written, else the reason (missing imageio / imageio-ffmpeg)."""
    try:
        import imageio  # noqa: F401
    except ImportError:
        return "imageio is not installed (pip install imageio imageio-ffmpeg)"
    try:
        import imageio_ffmpeg  # noqa: F401
    except ImportError:
        return "imageio-ffmpeg is not installed (pip install imageio-ffmpeg)"
    return ""


def _write_mp4(frames: list[np.ndarray], path: Path, fps: float) -> str:
    """Returns '' on success or the reason the MP4 could not be written."""
    try:
        import imageio.v2 as imageio
    except ImportError:
        try:
            import imageio
        except ImportError:
            return "imageio is not installed (pip install imageio imageio-ffmpeg)"
    try:
        import imageio_ffmpeg  # noqa: F401
    except ImportError:
        return "imageio-ffmpeg is not installed (pip install imageio-ffmpeg)"
    # H.264 wants even dimensions
    h, w = frames[0].shape[:2]
    frames = [f[: h - (h % 2), : w - (w % 2)] for f in frames]
    temporary = path.with_name(path.stem + ".pending.mp4")
    try:
        # yuv420p: the pixel format every browser plays; faststart: playable before fully loaded
        writer = imageio.get_writer(str(temporary), fps=fps, codec="libx264", quality=8, macro_block_size=None,
                                    pixelformat="yuv420p", ffmpeg_params=["-movflags", "+faststart"])
        for frame in frames:
            writer.append_data(frame)
        writer.close()
        replace_file(temporary, path)
    except Exception as exc:  # noqa: BLE001
        if temporary.exists():
            temporary.unlink()
        return f"{type(exc).__name__}: {exc}"
    return ""


def _write_html_player(frames: list[np.ndarray], times: np.ndarray, path: Path, fps: float, title: str,
                       clim: dict, method: str) -> None:
    """A self-contained player: the frames as PNG data URLs, a slider, play/pause and speed."""
    from PIL import Image
    encoded = []
    for frame in frames:
        buffer = io.BytesIO()
        Image.fromarray(frame).save(buffer, format="PNG", optimize=True)
        encoded.append("data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"))
    labels = [f"{t * 1000:.0f} ms" for t in times]
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 16px; background: #fafafa; color: #222; }}
 .bar {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin: 8px 0; }}
 img {{ max-width: 100%; border: 1px solid #ddd; background: white; }}
 input[type=range] {{ flex: 1; min-width: 200px; }}
 button {{ padding: 4px 12px; }}
 .small {{ color: #666; font-size: 0.9em; }}
</style></head><body>
<h2>{html.escape(title)}</h2>
<div class="small">{html.escape(method)} estimate on fsaverage; colour scale fixed over the movie
 (lims {", ".join(f"{v:.3g}" for v in _clim_values(clim))}, {html.escape(clim["kind"])}{", signed" if "pos_lims" in clim else ""}).
 Space = play/pause, arrows = step.</div>
<div class="bar">
 <button id="play">Play</button>
 <label>speed <select id="speed"><option value="0.25">0.25x</option><option value="0.5">0.5x</option>
 <option value="1" selected>1x</option><option value="2">2x</option></select></label>
 <input type="range" id="slider" min="0" max="{len(frames) - 1}" value="0">
 <span id="time" style="min-width: 7em; font-weight: bold"></span>
 <span class="small" id="idx"></span>
</div>
<img id="frame" alt="frame">
<script>
const frames = {json.dumps(encoded)};
const labels = {json.dumps(labels)};
const fps = {fps};
let i = 0, timer = null;
const img = document.getElementById('frame'), slider = document.getElementById('slider');
const timeEl = document.getElementById('time'), idxEl = document.getElementById('idx'), play = document.getElementById('play');
function show(k) {{ i = (k + frames.length) % frames.length; img.src = frames[i]; slider.value = i;
  timeEl.textContent = labels[i]; idxEl.textContent = 'frame ' + (i + 1) + ' / ' + frames.length; }}
function tick() {{ show(i + 1); }}
function start() {{ if (timer) return; const speed = parseFloat(document.getElementById('speed').value);
  timer = setInterval(tick, 1000 / (fps * speed)); play.textContent = 'Pause'; }}
function stop() {{ if (!timer) return; clearInterval(timer); timer = null; play.textContent = 'Play'; }}
play.onclick = () => timer ? stop() : start();
document.getElementById('speed').onchange = () => {{ if (timer) {{ stop(); start(); }} }};
slider.oninput = () => {{ stop(); show(parseInt(slider.value)); }};
document.addEventListener('keydown', (e) => {{
  if (e.code === 'Space') {{ e.preventDefault(); play.onclick(); }}
  else if (e.code === 'ArrowRight') {{ stop(); show(i + 1); }}
  else if (e.code === 'ArrowLeft') {{ stop(); show(i - 1); }} }});
show(0);
</script></body></html>
"""
    temporary = path.with_name(path.stem + ".pending.html")
    temporary.write_text(page, encoding="utf-8")
    replace_file(temporary, path)


def _make_movie(stc: mne.SourceEstimate, base: Path, label: str, settings: dict, subjects_dir: Path,
                method: str, overwrite: bool, sources: list[Path] | None = None) -> dict:
    """Render one estimate; returns the summary fields (files, frames, status, message)."""
    out = {"gif": "", "mp4": "", "html": "", "peak_frame": "", "status": "created", "message": ""}
    gif, mp4, page = base.with_name(base.name + "_movie.gif"), base.with_name(base.name + "_movie.mp4"), \
        base.with_name(base.name + "_movie.html")
    peak_png = base.with_name(base.name + "_desc-peakframe.png")
    sidecar = base.with_name(base.name + "_movie.json")
    wanted = {"gif": gif, "mp4": mp4, "html": page}
    formats = list(settings["formats"])
    mp4_problem = _mp4_unavailable() if "mp4" in formats else ""
    if mp4_problem:
        formats.remove("mp4")
    expected = [wanted[f] for f in formats] + [peak_png]
    times, step = _frame_times(stc, settings)
    clim = _fixed_clim(stc, times, settings)
    out.update({"n_frames": int(len(times)), "tmin": round(float(times[0]), 4), "tmax": round(float(times[-1]), 4),
                "step_ms": round(step * 1000.0, 3), "clim": json.dumps({"kind": clim["kind"], ("pos_lims" if "pos_lims" in clim else "lims"): [round(v, 4) for v in _clim_values(clim)]})})
    sel = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
    peak_index = int(np.argmax(np.abs(stc.data[:, sel]).max(axis=0)))
    out["peak_time_s"] = round(float(stc.times[sel][peak_index]), 4)
    # Existing movies are reused only while they show the same estimate (size
    # and modification time of the source files: a rerun of stage 15, e.g.
    # after a new coregistration, re-renders) with the same movie settings.
    made_from = {
        "version": MOVIE_VERSION,
        "settings": {k: settings[k] for k in ("tmin", "tmax", "step_ms", "max_frames", "fps", "hemis", "views",
                                              "colormap", "clim", "clim_percentiles", "dpi", "timeline")}
                    | {"diverging": bool(settings.get("diverging"))},
        "sources": [{"name": q.name, "size": q.stat().st_size, "mtime_ns": q.stat().st_mtime_ns}
                    for q in (sources or []) if q.is_file()],
    }
    if not overwrite and all(p.is_file() for p in expected) and (read_json(sidecar) or {}).get("made_from") == made_from:
        out.update({"status": "skipped_existing_output", "message": "movie up to date (same estimate and settings)",
                    "gif": str(gif) if gif.is_file() else "", "mp4": str(mp4) if mp4.is_file() else "",
                    "html": str(page) if page.is_file() else "", "peak_frame": str(peak_png)})
        if mp4_problem:
            out["message"] += f"; mp4 not written: {mp4_problem}"
        return out
    base.parent.mkdir(parents=True, exist_ok=True)
    print(f"  {label}: {len(times)} frames, {times[0] * 1000:.0f} to {times[-1] * 1000:.0f} ms, "
          f"step {step * 1000:.1f} ms, clim {[round(v, 3) for v in _clim_values(clim)]}")
    frames = _render_frames(stc, times, clim, settings, subjects_dir, label)
    from PIL import Image
    peak_frame_index = int(np.argmin(np.abs(times - out["peak_time_s"])))
    Image.fromarray(frames[peak_frame_index]).save(peak_png)
    out["peak_frame"] = str(peak_png)
    problems = [f"mp4 not written: {mp4_problem}"] if mp4_problem else []
    if "gif" in formats:
        _write_gif(frames, gif, settings["fps"])
        out["gif"] = str(gif)
    if "html" in formats:
        _write_html_player(frames, times, page, settings["fps"], label, clim, method)
        out["html"] = str(page)
    if "mp4" in formats:
        problem = _write_mp4(frames, mp4, settings["fps"])
        if problem:
            problems.append(f"mp4 not written: {problem}")
        else:
            out["mp4"] = str(mp4)
    if problems:
        out["message"] = "; ".join(problems)
    write_json(sidecar, {"made_from": made_from, "outputs": {k: out[k] for k in ("gif", "mp4", "html", "peak_frame")},
                         "n_frames": out["n_frames"], "tmin": out["tmin"], "tmax": out["tmax"],
                         "peak_time_s": out["peak_time_s"], "timestamp": now_iso()})
    return out


# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 19: movies of the source estimates (individual and group).")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--overwrite", action="store_true", help="Re-render movies whose files exist.")
    parser.add_argument("--levels", nargs="+", choices=VALID_LEVELS, help="Override source.movies.levels.")
    args = parser.parse_args()

    cfg, config_path = load_config(args.config)
    settings = movie_settings(cfg)
    if not settings["enabled"]:
        print("source.movies.enabled is false; nothing to do.")
        return
    levels = args.levels or settings["levels"]
    group_cfg = group_settings(cfg)
    method = group_cfg["method"]
    bids_root = resolve_bids_root(cfg, config_path)
    catalog = ConditionCatalog(cfg, bids_root)
    out_root = stage_root(bids_root, STAGE_MOVIE)
    snapshot_config(cfg, out_root, config_path)
    template_dir = template_subjects_dir(cfg, bids_root)
    wanted_conditions = set(catalog.expand(settings["conditions"])) if settings["conditions"] else None
    print(f"Levels: {levels}; formats: {settings['formats']}; views: {settings['hemis']} x {settings['views']}")

    rows = []

    def base_row(level, subject, kind, name, definition=""):
        return {"timestamp": now_iso(), "level": level, "subject": subject, "kind": kind, "name": name,
                "definition": definition, "method": method, "fps": settings["fps"], "mne_version": mne.__version__}

    # ---- Individual level: one movie per subject and condition
    if "individual" in levels:
        per_subject = stage10_subject_conditions(bids_root, cfg)
        subjects = select_subjects(cfg, list(per_subject))
        print(f"\nIndividual level: {len(subjects)} subject(s) with stage-15 estimates")
        for subject in subjects:
            if subject not in per_subject:
                # listed in subjects.include but stage 15 has no estimate yet
                print(f"  sub-{subject}: no stage-15 estimates; skipped")
                continue
            for name in sorted(per_subject[subject], key=natural_key):
                if wanted_conditions is not None and name not in wanted_conditions:
                    continue
                entry = per_subject[subject][name]
                row = base_row("individual", subject, "condition", name, f"code {entry.get('code', '')}")
                try:
                    stc = subject_condition_stc(entry)
                    base = out_root / f"sub-{subject}" / f"sub-{subject}_cond-{name}_desc-{method}_space-{FSAVERAGE}"
                    sources = [Path(str(r["stc"]) + f"-{h}.stc") for r in entry["recordings"] for h in ("lh", "rh")]
                    row.update(_make_movie(stc, base, f"sub-{subject} {name}", settings, template_dir, method,
                                           args.overwrite, sources))
                except Exception as exc:  # noqa: BLE001
                    row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
                    print(f"  sub-{subject} {name}: FAILED {row['message']}")
                rows.append(row)

    # ---- Group level: the stage-16 grand averages and contrasts
    if "group" in levels:
        group_summary = stage_root(bids_root, STAGE_GROUP, create=False) / "group_source_summary.csv"
        group_rows = [r for r in load_summary_rows(group_summary)
                      if r.get("status") in ("created", "skipped_existing_output") and r.get("stc")]
        print(f"\nGroup level: {len(group_rows)} estimate(s) in {group_summary.name}")
        for grp in group_rows:
            kind, name = str(grp.get("kind") or ""), str(grp.get("name") or "")
            if kind == "contrast" and not settings["contrasts"]:
                continue
            if kind == "condition" and wanted_conditions is not None and name not in wanted_conditions:
                continue
            row = base_row("group", "group", kind, name, str(grp.get("definition") or ""))
            try:
                stc_base = str(grp["stc"])
                if not Path(stc_base + "-lh.stc").is_file():
                    raise FileNotFoundError(f"{stc_base}-lh.stc")
                stc = read_stc(stc_base)
                prefix = "cond" if kind == "condition" else "contrast"
                base = out_root / "group" / f"{prefix}-{name}_desc-{method}_space-{FSAVERAGE}"
                movie_settings_here = dict(settings, colormap="mne", diverging=True) if kind == "contrast" else settings
                row.update(_make_movie(stc, base, f"group {kind} {name} ({grp.get('n_subjects', '')} subjects)",
                                       movie_settings_here, template_dir, method, args.overwrite,
                                       [Path(stc_base + "-lh.stc"), Path(stc_base + "-rh.stc")]))
            except Exception as exc:  # noqa: BLE001
                row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
                print(f"  group {kind} {name}: FAILED {row['message']}")
            rows.append(row)

    summary = out_root / "source_movie_summary.csv"
    merged = merge_summary_rows(summary, rows, ("level", "subject", "kind", "name"), SUMMARY_COLUMNS)
    print(f"\nWrote {summary} ({len(merged)} rows, {len(rows)} from this run)")
    render_pipeline_report(cfg, config_path, Path(__file__).stem)


if __name__ == "__main__":
    main()
