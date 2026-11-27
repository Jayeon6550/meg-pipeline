# 24-kit_source_movie.py
# Stage 24: the source estimates over time, browsed frame by frame with a slider
# as in the MNE-BIDS-Pipeline report (``mne.Report.add_stc``), at the individual
# and at the group level.
#
# Input: the stage-18 estimates on fsaverage (individual level: one estimate per
# subject and condition, the subject's recordings averaged with nave weights as
# in stage 21) and the stage-21 grand averages and contrasts (group level).
#
# Every frame shows the inflated cortex of both hemispheres in lateral and medial
# views (MNE's hemi='split' layout), drawn like MNE's 3-D Brain: binary curvature
# shading, the estimate smoothed onto the surface, MNE's transparent colour table
# ('hot' for one-sided values, 'mne' blue-red for contrasts), a colour bar and the
# time. Frames are rendered off-screen with PyVista (brain_render.py; MNE's own
# Brain renders black when hidden on the lab workstation); without PyVista the
# flat matplotlib backend is used and the summary says so. By default 51
# equidistant time points over the whole estimate, as mne.Report; the colour
# scale (MNE's clim 'auto': 96 / 97.5 / 99.95 percentiles of |data|) is computed
# once over the window and kept fixed, so a brighter frame is a stronger instant.
#
# Outputs, under derivatives/24-kit_source_movie/ (sub-<id>/ or group/), per estimate:
#   <stem>_frames/frame-NNN.jpg     the frames (the report's slider shows these)
#   <stem>_movie.json               frame list, times, start frame (closest to 0 s),
#                                   colour scale and what the frames were made from
#                                   (re-rendered when the estimate or the settings change)
#   <stem>_slider.html              stand-alone slider page (formats: html)
#   <stem>_movie.mp4 / .gif         optional videos of the same frames (formats: mp4, gif)
#   <stem>_desc-peakframe.png       the frame at the peak
#   source_movie_summary.csv        one row per estimate
#   configs/config_<timestamp>.yml
# with <stem> = sub-<id>_cond-<name>_desc-<method>_space-fsaverage (individual),
# cond-<name>_... or contrast-<name>_... (group).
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
from pipeline.mne_pipelines.kit_general_pipelines.utilities import (  # noqa: E402
    load_summary_rows, merge_summary_rows, replace_file, file_identity, identities_match,
)
from pipeline.mne_pipelines.kit_general_pipelines.source_common import read_json, use_agg, write_json  # noqa: E402


# Bump when the look of the frames changes, so existing frames are re-rendered.
MOVIE_VERSION = 4  # 3: MNE-style 3-D surface frames browsed with a slider (as mne.Report.add_stc); 4: colour-bar labels

STAGE_MOVIE = "24-kit_source_movie"
SUMMARY_COLUMNS = [
    "timestamp", "level", "subject", "kind", "name", "definition", "method", "renderer", "n_frames", "tmin", "tmax",
    "step_ms", "fps", "clim", "peak_time_s", "frames", "html", "gif", "mp4", "peak_frame", "status", "message",
    "mne_version",
]
VALID_LEVELS = ("individual", "group")
VALID_FORMATS = ("html", "mp4", "gif")
VALID_RENDERERS = ("auto", "pyvista", "matplotlib")


# -------------------------------
# Settings
# -------------------------------
def movie_settings(cfg) -> dict:
    movies = ((cfg.get("source") or {}).get("movies") or {})
    levels = [str(v).strip().lower() for v in (movies.get("levels") or list(VALID_LEVELS))]
    bad = [v for v in levels if v not in VALID_LEVELS]
    if bad:
        raise ValueError(f"source.movies.levels must be a subset of {VALID_LEVELS} (got {bad})")
    formats = [str(v).strip().lower() for v in (movies.get("formats") if movies.get("formats") is not None else ["html"])]
    bad = [v for v in formats if v not in VALID_FORMATS]
    if bad:
        raise ValueError(f"source.movies.formats must be a subset of {', '.join(VALID_FORMATS)} (got {bad})")
    renderer = str(movies.get("renderer", "auto")).strip().lower()
    if renderer not in VALID_RENDERERS:
        raise ValueError(f"source.movies.renderer must be one of {', '.join(VALID_RENDERERS)}")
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
    step_ms = movies.get("step_ms")
    panel = movies.get("panel_size") or [450, 340]
    return {
        "enabled": truthy(movies.get("enabled", True), True),
        "levels": levels,
        "conditions": list(movies.get("conditions") or []),
        "contrasts": truthy(movies.get("contrasts", True), True),
        "tmin": None if movies.get("tmin") is None else float(movies["tmin"]),
        "tmax": None if movies.get("tmax") is None else float(movies["tmax"]),
        # frames: n_frames equidistant time points over the window (MNE's report uses 51),
        # or one every step_ms when that is set (at most max_frames)
        "n_frames": max(2, int(movies.get("n_frames", 51))),
        "step_ms": None if step_ms in (None, "", "null") else float(step_ms),
        "max_frames": max(2, int(movies.get("max_frames", 120))),
        "fps": float(movies.get("fps", 8.0)),
        "n_jobs": int(movies.get("n_jobs", -2)),  # matplotlib renderer only (joblib)
        "renderer": renderer,
        "hemis": [str(v) for v in (movies.get("hemis") or ["lh", "rh"])],
        "views": [str(v) for v in (movies.get("views") or ["lateral", "medial"])],
        "surface": str(movies.get("surface", "inflated")),
        "smoothing_steps": int(movies.get("smoothing_steps", 10)),
        "panel_size": [int(panel[0]), int(panel[1])],
        "colormap": str(movies.get("colormap", "auto")),
        "clim": clim,
        # MNE's clim 'auto': 96 / 97.5 / 99.95 percentiles of |data|
        "clim_percentiles": [float(v) for v in (movies.get("clim_percentiles") or [96.0, 97.5, 99.95])],
        "formats": formats,
        "jpeg_quality": int(movies.get("jpeg_quality", 88)),
        "dpi": int(movies.get("dpi", 80)),
        "timeline": truthy(movies.get("timeline", False), False),
        # panel names (hemisphere, view), direction letters (A/P, S/I, L/R) and a header on every frame
        "annotate": truthy(movies.get("annotate", True), True),
    }


# -------------------------------
# Rendering
# -------------------------------
def _frame_times(stc: mne.SourceEstimate, settings: dict) -> tuple[np.ndarray, float]:
    """Frame times inside the window, snapped to the estimate's own samples."""
    tmin = float(stc.tmin) if settings["tmin"] is None else max(float(settings["tmin"]), float(stc.tmin))
    tmax = float(stc.times[-1]) if settings["tmax"] is None else min(float(settings["tmax"]), float(stc.times[-1]))
    if tmax <= tmin:
        raise ValueError(f"movie window [{tmin}, {tmax}] is empty for an estimate spanning "
                         f"[{stc.tmin:.3f}, {stc.times[-1]:.3f}] s")
    if settings["step_ms"]:
        step = settings["step_ms"] / 1000.0
        n = int(np.floor((tmax - tmin) / step + 1e-9)) + 1
        if n > settings["max_frames"]:  # the step grows instead
            times = np.linspace(tmin, tmax, settings["max_frames"])
        else:
            times = tmin + np.arange(n) * step
    else:
        times = np.linspace(tmin, tmax, settings["n_frames"])
    idx = np.unique(np.argmin(np.abs(stc.times[None, :] - times[:, None]), axis=1))
    times = stc.times[idx]
    step = float(np.median(np.diff(times))) if len(times) > 1 else 0.0
    return times, step


def _fixed_clim(stc: mne.SourceEstimate, times: np.ndarray, settings: dict) -> dict:
    """One colour scale for every frame (computed over the window), so a brighter
    frame is a stronger instant and not a rescaled one."""
    if settings["clim"] != "auto":
        clim = dict(settings["clim"])
        if settings.get("diverging"):
            # a contrast is signed: both directions on one scale (pos_lims), whatever key the YAML used
            lims = clim.pop("lims", None) or clim.get("pos_lims")
            if lims is not None:
                clim["pos_lims"] = [abs(float(v)) for v in lims]
            if clim.get("kind") == "percent":
                sel_p = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
                data_p = np.abs(stc.data[:, sel_p])
                clim = {"kind": "value", "pos_lims": [float(np.percentile(data_p, p)) for p in clim["pos_lims"]]}
        return clim
    sel = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
    data = np.abs(stc.data[:, sel])
    lims = [float(np.percentile(data, p)) for p in settings["clim_percentiles"]]
    if lims[2] <= 0:
        lims = [0.0, 0.5, 1.0]
    if not (lims[0] < lims[1] < lims[2]):
        lims = [lims[2] * 0.5, lims[2] * 0.75, lims[2]]
    if settings.get("diverging"):
        # a contrast is signed: both directions on the same scale (as stage 21)
        return {"kind": "value", "pos_lims": lims}
    return {"kind": "value", "lims": lims}


def _clim_values(clim: dict) -> list[float]:
    return list(clim.get("lims") or clim.get("pos_lims") or [])


def _colormap(settings: dict) -> str:
    if settings["colormap"] != "auto":
        return settings["colormap"]
    return "mne" if settings.get("diverging") else "hot"


def _renderer(settings: dict) -> tuple[str, str]:
    """('pyvista' | 'matplotlib', note). 'auto' uses PyVista when it renders off-screen here."""
    if settings["renderer"] == "matplotlib":
        return "matplotlib", ""
    from pipeline.mne_pipelines.kit_general_pipelines import brain_render
    ok, reason = brain_render.available()
    if ok:
        return "pyvista", ""
    if settings["renderer"] == "pyvista":
        raise RuntimeError(f"source.movies.renderer is pyvista but PyVista cannot render here: {reason}")
    return "matplotlib", f"PyVista unavailable ({reason}); MNE's matplotlib backend used"


def _render_one(stc: mne.SourceEstimate, t: float, clim: dict, settings: dict, subjects_dir: Path,
                label: str, curve_times: np.ndarray | None = None, curve: np.ndarray | None = None) -> np.ndarray:
    """Matplotlib fallback: one grid of flat surface views (MNE's matplotlib backend)."""
    views = ["lat" if v.startswith("lat") else "med" if v.startswith("med") else v for v in settings["views"]]
    fig = stc_brain_views(
        stc, stc.subject or FSAVERAGE, subjects_dir, initial_time=float(t), clim=clim, hemis=tuple(settings["hemis"]),
        views=tuple(views), colormap=_colormap(settings), title=f"{label}    t = {t * 1000:.0f} ms",
        prefer_3d=False,
    )
    fig.set_dpi(settings["dpi"])
    frame = figure_to_array(fig)[:, :, :3]
    if settings.get("timeline") and curve is not None and len(curve) > 1:
        strip = _timeline(curve_times, curve, float(t), frame.shape[1], settings["dpi"])
        frame = np.vstack([frame, strip])
    return frame


def _render_frames(stc: mne.SourceEstimate, times: np.ndarray, clim: dict, settings: dict,
                   subjects_dir: Path, label: str, method: str, renderer: str) -> list[np.ndarray]:
    sel = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
    curve_times = stc.times[sel]
    curve = np.abs(stc.data[:, sel]).max(axis=0)
    frames = []
    if renderer == "pyvista":
        from pipeline.mne_pipelines.kit_general_pipelines.brain_render import BrainFrames
        with BrainFrames(stc, stc.subject or FSAVERAGE, subjects_dir, clim=clim, colormap=_colormap(settings),
                         hemis=tuple(settings["hemis"]), views=tuple(settings["views"]),
                         panel_size=tuple(settings["panel_size"]), surface=settings["surface"],
                         smoothing_steps=settings["smoothing_steps"], colorbar_label=method,
                         annotate=bool(settings.get("annotate")), title=label) as brain:
            for index, t in enumerate(times):
                frame = brain.frame(float(t))
                if settings.get("timeline") and len(curve) > 1:
                    frame = np.vstack([frame, _timeline(curve_times, curve, float(t), frame.shape[1], settings["dpi"])])
                frames.append(frame)
                if (index + 1) % 25 == 0 or index + 1 == len(times):
                    print(f"    {index + 1}/{len(times)} frames")
    else:
        n_jobs = settings["n_jobs"]
        if n_jobs != 1 and len(times) > 1:
            try:
                from joblib import Parallel, delayed
                frames = Parallel(n_jobs=n_jobs, prefer="processes", verbose=0)(
                    delayed(_render_one)(stc, float(t), clim, settings, subjects_dir, label, curve_times, curve)
                    for t in times
                )
            except ImportError:
                n_jobs = 1
        if n_jobs == 1 or len(times) == 1:
            frames = [_render_one(stc, float(t), clim, settings, subjects_dir, label, curve_times, curve) for t in times]
    # equal size (bbox differences between frames would break the GIF / video)
    h = min(f.shape[0] for f in frames)
    w = min(f.shape[1] for f in frames)
    return [np.ascontiguousarray(f[:h, :w]) for f in frames]


def _write_frames(frames: list[np.ndarray], frame_dir: Path, quality: int) -> list[str]:
    """JPEG files frame-000.jpg ... (old frames removed first); returns the file names."""
    from PIL import Image
    frame_dir.mkdir(parents=True, exist_ok=True)
    for old in frame_dir.glob("frame-*.jpg"):
        try:
            old.unlink()
        except OSError:
            pass
    names = []
    for index, frame in enumerate(frames):
        name = f"frame-{index:03d}.jpg"
        temporary = frame_dir / f"{name}.pending.jpg"
        Image.fromarray(frame).save(temporary, format="JPEG", quality=quality, optimize=True)
        replace_file(temporary, frame_dir / name)
        names.append(name)
    return names


def _start_index(times: np.ndarray) -> int:
    """The frame closest to 0 s, where MNE's report slider starts."""
    return int(np.argmin(np.abs(times)))


def _write_slider_page(frame_dir: Path, names: list[str], times: np.ndarray, path: Path, title: str,
                       clim: dict, method: str) -> None:
    """A self-contained page like an mne.Report source section: the frames (embedded),
    a slider, the time point, click the image and use the arrow keys."""
    encoded = ["data:image/jpeg;base64," + base64.b64encode((frame_dir / n).read_bytes()).decode("ascii") for n in names]
    captions = [f"Time point: {t:0.3f} s" for t in times]
    start = _start_index(times)
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 16px; background: #fff; color: #222; max-width: 960px; }}
 img {{ max-width: 100%; display: block; cursor: pointer; }}
 input[type=range] {{ width: 100%; margin: 8px 0 2px 0; }}
 .caption {{ text-align: center; font-weight: 600; }}
 .small {{ color: #666; font-size: 0.9em; }}
</style></head><body>
<h3>{html.escape(title)}</h3>
<div class="small">{html.escape(method)} on fsaverage (inflated surface); colour scale fixed over the window
 ({html.escape(clim["kind"])} {", ".join(f"{v:.3g}" for v in _clim_values(clim))}{", signed" if "pos_lims" in clim else ""}).
 Move the slider or click on the image and use the &larr; and &rarr; keys to browse.</div>
<img id="frame" alt="source estimate" tabindex="0">
<input type="range" id="slider" min="0" max="{len(names) - 1}" value="{start}">
<div class="caption" id="caption"></div>
<script>
const frames = {json.dumps(encoded)};
const captions = {json.dumps(captions)};
const img = document.getElementById('frame'), slider = document.getElementById('slider');
const caption = document.getElementById('caption');
function show(k) {{ k = Math.max(0, Math.min(frames.length - 1, k)); img.src = frames[k]; slider.value = k;
  caption.textContent = captions[k]; }}
slider.oninput = () => show(parseInt(slider.value));
img.onclick = () => img.focus();
document.addEventListener('keydown', (e) => {{
  if (e.key === 'ArrowRight') {{ e.preventDefault(); show(parseInt(slider.value) + 1); }}
  else if (e.key === 'ArrowLeft') {{ e.preventDefault(); show(parseInt(slider.value) - 1); }} }});
show({start});
</script></body></html>
"""
    temporary = path.with_name(path.stem + ".pending.html")
    temporary.write_text(page, encoding="utf-8")
    replace_file(temporary, path)


def _make_movie(stc: mne.SourceEstimate, base: Path, label: str, settings: dict, subjects_dir: Path,
                method: str, overwrite: bool, sources: list[Path] | None = None) -> dict:
    """Render one estimate; returns the summary fields (files, frames, status, message)."""
    out = {"frames": "", "html": "", "gif": "", "mp4": "", "peak_frame": "", "status": "created", "message": ""}
    frame_dir = base.with_name(base.name + "_frames")
    gif, mp4 = base.with_name(base.name + "_movie.gif"), base.with_name(base.name + "_movie.mp4")
    page = base.with_name(base.name + "_slider.html")
    peak_png = base.with_name(base.name + "_desc-peakframe.png")
    sidecar = base.with_name(base.name + "_movie.json")
    wanted = {"gif": gif, "mp4": mp4, "html": page}
    formats = list(settings["formats"])
    mp4_problem = _mp4_unavailable() if "mp4" in formats else ""
    if mp4_problem:
        formats.remove("mp4")
    renderer, renderer_note = _renderer(settings)
    times, step = _frame_times(stc, settings)
    clim = _fixed_clim(stc, times, settings)
    out.update({"renderer": renderer, "n_frames": int(len(times)), "tmin": round(float(times[0]), 4),
                "tmax": round(float(times[-1]), 4), "step_ms": round(step * 1000.0, 3),
                "clim": json.dumps({"kind": clim["kind"], ("pos_lims" if "pos_lims" in clim else "lims"): [round(v, 4) for v in _clim_values(clim)]})})
    sel = (stc.times >= times[0] - 1e-9) & (stc.times <= times[-1] + 1e-9)
    peak_index = int(np.argmax(np.abs(stc.data[:, sel]).max(axis=0)))
    out["peak_time_s"] = round(float(stc.times[sel][peak_index]), 4)
    # Existing frames are reused only while they show the same estimate (size and
    # modification time of the source files: a rerun of stage 18, e.g. after a new
    # coregistration or ICA, re-renders) with the same settings and renderer.
    made_from = {
        "version": MOVIE_VERSION,
        "renderer": renderer,
        "settings": {k: settings[k] for k in ("tmin", "tmax", "n_frames", "step_ms", "max_frames", "hemis", "views",
                                              "surface", "smoothing_steps", "panel_size", "colormap", "clim",
                                              "clim_percentiles", "jpeg_quality", "timeline")}
                    | {"diverging": bool(settings.get("diverging"))}
                    | ({"annotate": True} if settings.get("annotate") else {}),
        "sources": [{"name": q.name, **file_identity(q)} for q in (sources or []) if q.is_file()],
    }
    saved = read_json(sidecar) or {}
    saved_names = saved.get("frames") or []
    frames_ok = bool(saved_names) and all((frame_dir / n).is_file() for n in saved_names)
    expected = [wanted[f] for f in formats] + [peak_png]
    if (not overwrite and frames_ok and all(p.is_file() for p in expected)
            and identities_match(saved.get("made_from"), made_from)):
        out.update({"status": "skipped_existing_output", "message": "frames up to date (same estimate and settings)",
                    "frames": str(sidecar), "gif": str(gif) if gif.is_file() and "gif" in formats else "",
                    "mp4": str(mp4) if mp4.is_file() and "mp4" in formats else "",
                    "html": str(page) if page.is_file() and "html" in formats else "", "peak_frame": str(peak_png)})
        notes = [n for n in (renderer_note, f"mp4 not written: {mp4_problem}" if mp4_problem else "") if n]
        if notes:
            out["message"] += "; " + "; ".join(notes)
        return out
    base.parent.mkdir(parents=True, exist_ok=True)
    print(f"  {label}: {len(times)} frames ({renderer}), {times[0] * 1000:.0f} to {times[-1] * 1000:.0f} ms, "
          f"clim {[round(v, 3) for v in _clim_values(clim)]}")
    frames = _render_frames(stc, times, clim, settings, subjects_dir, label, method, renderer)
    names = _write_frames(frames, frame_dir, settings["jpeg_quality"])
    from PIL import Image
    peak_frame_index = int(np.argmin(np.abs(times - out["peak_time_s"])))
    Image.fromarray(frames[peak_frame_index]).save(peak_png)
    out["peak_frame"] = str(peak_png)
    problems = [p for p in (renderer_note, f"mp4 not written: {mp4_problem}" if mp4_problem else "") if p]
    if "html" in formats:
        _write_slider_page(frame_dir, names, times, page, label, clim, method)
        out["html"] = str(page)
    elif page.is_file():
        page.unlink()
    if "gif" in formats:
        _write_gif(frames, gif, settings["fps"])
        out["gif"] = str(gif)
    if "mp4" in formats:
        problem = _write_mp4(frames, mp4, settings["fps"])
        if problem:
            problems.append(f"mp4 not written: {problem}")
        else:
            out["mp4"] = str(mp4)
    # outputs of the earlier versions that this run did not write
    for stale, keep in ((base.with_name(base.name + "_movie.html"), False), (gif, "gif" in formats), (mp4, "mp4" in formats)):
        if not keep and stale.is_file():
            try:
                stale.unlink()
            except OSError:
                pass
    if problems:
        out["message"] = "; ".join(problems)
    write_json(sidecar, {"made_from": made_from, "frame_dir": frame_dir.name, "frames": names,
                         "times": [round(float(t), 6) for t in times], "start_index": _start_index(times),
                         "clim": clim, "method": method, "label": label,
                         "outputs": {k: out[k] for k in ("html", "gif", "mp4", "peak_frame")},
                         "n_frames": out["n_frames"], "tmin": out["tmin"], "tmax": out["tmax"],
                         "peak_time_s": out["peak_time_s"], "timestamp": now_iso()})
    out["frames"] = str(sidecar)
    return out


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



# -------------------------------
# Main
# -------------------------------
def main():
    parser = argparse.ArgumentParser(description="Stage 24: frames of the source estimates over time, browsed with a slider (individual and group).")
    parser.add_argument("--config", "-c", type=str,
                        default=str(Path(__file__).resolve().parent / "pipeline_config_files" / "config_template.yml"))
    parser.add_argument("--overwrite", action="store_true", help="Re-render frames that are up to date.")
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
    print(f"Levels: {levels}; formats: frames + {settings['formats']}; views: {settings['hemis']} x {settings['views']}; "
          f"renderer: {_renderer(settings)[0]}")

    rows = []

    def base_row(level, subject, kind, name, definition=""):
        return {"timestamp": now_iso(), "level": level, "subject": subject, "kind": kind, "name": name,
                "definition": definition, "method": method, "fps": settings["fps"], "mne_version": mne.__version__}

    # ---- Individual level: one movie per subject and condition
    if "individual" in levels:
        per_subject = stage10_subject_conditions(bids_root, cfg)
        subjects = select_subjects(cfg, list(per_subject))
        print(f"\nIndividual level: {len(subjects)} subject(s) with stage-18 estimates")
        for subject in subjects:
            if subject not in per_subject:
                # listed in subjects.include but stage 18 has no estimate yet
                print(f"  sub-{subject}: no stage-18 estimates; skipped")
                continue
            for name in sorted(per_subject[subject], key=natural_key):
                if wanted_conditions is not None and name not in wanted_conditions:
                    continue
                entry = per_subject[subject][name]
                row = base_row("individual", subject, "condition", name, f"code {entry.get('code', '')}")
                try:
                    stc = subject_condition_stc(entry)
                    base = out_root / f"sub-{subject}" / f"sub-{subject}_cond-{name}_desc-{method}_space-{group_cfg['morph_to']}"
                    sources = [Path(str(r["stc"]) + f"-{h}.stc") for r in entry["recordings"] for h in ("lh", "rh")]
                    n_trials = sum(int(r.get("nave") or 0) for r in entry["recordings"])
                    n_rec = len(entry["recordings"])
                    label = f"sub-{subject} {name} ({n_trials} trials, {n_rec} recording{'s' if n_rec != 1 else ''})"
                    row.update(_make_movie(stc, base, label, settings, template_dir, method,
                                           args.overwrite, sources))
                except Exception as exc:  # noqa: BLE001
                    row.update(status="failed", message=f"{type(exc).__name__}: {exc}")
                    print(f"  sub-{subject} {name}: FAILED {row['message']}")
                rows.append(row)

    # ---- Group level: the stage-21 grand averages and contrasts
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
                base = out_root / "group" / f"{prefix}-{name}_desc-{method}_space-{group_cfg['morph_to']}"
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
