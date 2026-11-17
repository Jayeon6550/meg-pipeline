# brain_render.py
# Off-screen cortical surface rendering in the style of MNE's 3-D Brain
# (``SourceEstimate.plot``, as used by ``mne.Report.add_stc`` and the
# MNE-BIDS-Pipeline report): the inflated surface with the binary curvature
# shading of MNE's "classic" cortex, the estimate smoothed onto the full mesh
# (MNE's smoothing matrix), MNE's transparent colour table (``hot`` for
# one-sided values, ``mne`` blue-red for signed ones, the same clim rules),
# lateral and medial views of each hemisphere.
#
# Why not ``stc.plot`` itself: MNE's Brain needs a visible Qt window; hidden or
# off-screen it returns an empty (black) buffer on the lab workstation
# (checked 2026-10-12 and 2026-10-21). Plain PyVista plotters render
# off-screen correctly there (the stage-12 QA figure uses them), so the
# surfaces are drawn with PyVista directly and the MNE colour logic is reused.
#
# Usage:
#   with BrainFrames(stc, "fsaverage", subjects_dir, clim=clim) as brain:
#       image = brain.frame(0.100)        # RGB uint8 array, one grid of views
#
# ``annotate=True`` (stage 19: ``source.movies.annotate``) writes on every panel
# which hemisphere and view it shows and the anatomical directions at its edges
# (A anterior, P posterior, S superior, I inferior, L left, R right), and adds a
# header with ``title`` and a line saying what the surface and the colours are.
#
# ``available()`` tells whether PyVista can render here; callers fall back to
# MNE's matplotlib backend otherwise.
#
# ``screenshot_mne_3d(fig, ...)`` saves any other MNE 3-D figure (for example
# ``mne.viz.plot_alignment``) by moving its actors into a plain off-screen
# PyVista plotter, for the same reason: MNE's own plotter screenshots black.

from __future__ import annotations

from pathlib import Path

import numpy as np

import mne

VIEW_ALIASES = {"lat": "lateral", "lateral": "lateral", "med": "medial", "medial": "medial",
                "dor": "dorsal", "dorsal": "dorsal", "ven": "ventral", "ventral": "ventral",
                "ros": "rostral", "rostral": "rostral", "cau": "caudal", "caudal": "caudal"}

# Side of the brain the camera sits on, and the up vector, per hemisphere and view,
# in FreeSurfer surface RAS (x right, y anterior, z superior).
_CAMERA = {
    ("lh", "lateral"): ((-1, 0, 0), (0, 0, 1)), ("lh", "medial"): ((1, 0, 0), (0, 0, 1)),
    ("rh", "lateral"): ((1, 0, 0), (0, 0, 1)), ("rh", "medial"): ((-1, 0, 0), (0, 0, 1)),
    ("lh", "dorsal"): ((0, 0, 1), (0, 1, 0)), ("rh", "dorsal"): ((0, 0, 1), (0, 1, 0)),
    ("lh", "ventral"): ((0, 0, -1), (0, 1, 0)), ("rh", "ventral"): ((0, 0, -1), (0, 1, 0)),
    ("lh", "rostral"): ((0, 1, 0), (0, 0, 1)), ("rh", "rostral"): ((0, 1, 0), (0, 0, 1)),
    ("lh", "caudal"): ((0, -1, 0), (0, 0, 1)), ("rh", "caudal"): ((0, -1, 0), (0, 0, 1)),
}

# Annotations (``annotate=True``): which hemisphere and view a panel shows, and
# where anterior / posterior, superior / inferior, left / right lie in it.
_AXIS_LETTERS = {(1, 0, 0): "R", (-1, 0, 0): "L", (0, 1, 0): "A", (0, -1, 0): "P", (0, 0, 1): "S", (0, 0, -1): "I"}
_HEMI_NAMES = {"lh": "Left hemisphere", "rh": "Right hemisphere"}


def panel_orientation(hemi: str, view: str) -> dict:
    """Anatomical direction at each edge of a panel: ``{"left", "right", "top", "bottom"}`` ->
    A(nterior), P(osterior), S(uperior), I(nferior), L(eft), R(ight)."""
    direction, up = _CAMERA[(hemi, VIEW_ALIASES[view])]
    up = np.asarray(up, float)
    right = np.cross(-np.asarray(direction, float), up)   # camera looks along -direction
    letter = lambda v: _AXIS_LETTERS[tuple(int(round(c)) for c in v)]  # noqa: E731
    return {"left": letter(-right), "right": letter(right), "top": letter(up), "bottom": letter(-up)}


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    try:
        from matplotlib import font_manager
        path = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold" if bold else "normal"))
        return ImageFont.truetype(path, size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


_AVAILABLE: tuple[bool, str] | None = None


def available() -> tuple[bool, str]:
    """(True, '') when PyVista renders off-screen here, else (False, reason). Cached."""
    global _AVAILABLE
    if _AVAILABLE is not None:
        return _AVAILABLE
    try:
        import pyvista as pv
        plotter = pv.Plotter(off_screen=True, window_size=(64, 64))
        plotter.set_background("white")
        plotter.add_mesh(pv.Sphere(), color="red")
        image = plotter.screenshot(return_img=True)
        plotter.close()
        ok = image is not None and image.size and float(np.asarray(image)[..., :3].std()) > 1.0
        _AVAILABLE = (True, "") if ok else (False, "PyVista renders an empty image off-screen")
    except Exception as exc:  # noqa: BLE001
        _AVAILABLE = (False, f"{type(exc).__name__}: {exc}")
    return _AVAILABLE


def normalize_views(views) -> list[str]:
    out = []
    for view in views:
        key = str(view).strip().lower()
        if key not in VIEW_ALIASES:
            raise ValueError(f"unknown view {view!r}; use lateral, medial, dorsal, ventral, rostral or caudal")
        out.append(VIEW_ALIASES[key])
    return out


def _cortex_colors(curv: np.ndarray) -> np.ndarray:
    """MNE's 'classic' cortex: Greys colormap over the binary curvature, vmin -1, vmax 2."""
    import matplotlib
    greys = matplotlib.colormaps["Greys"]
    binary = (curv > 0).astype(float)  # 1 = sulcus
    return np.asarray(greys((binary + 1.0) / 3.0))[:, :3]


class BrainFrames:
    """One PyVista plotter per (view, hemisphere) panel, reused for every frame."""

    def __init__(self, stc: mne.SourceEstimate, subject: str, subjects_dir: str | Path, *, clim="auto",
                 colormap="auto", hemis=("lh", "rh"), views=("lateral", "medial"), panel_size=(450, 340),
                 surface: str = "inflated", smoothing_steps: int = 10, background: str = "white",
                 colorbar: bool = True, colorbar_label: str = "", time_label: bool = True, zoom: float = 1.0,
                 annotate: bool = False, title: str = "", subtitle: str | None = None):
        import pyvista as pv
        from mne.morph import _hemi_morph
        from mne.viz._3d import _process_clim
        from mne.viz._brain.colormap import calculate_lut

        self.stc = stc
        self.hemis = [h for h in hemis if h in ("lh", "rh")]
        self.views = normalize_views(views)
        self.panel_size = (int(panel_size[0]), int(panel_size[1]))
        self.background = background
        self.colorbar = colorbar
        self.colorbar_label = colorbar_label
        self.time_label = time_label
        # annotate: every panel names its hemisphere and view and carries the anatomical
        # directions at its edges; a header gives the title and what the surface shows
        self.annotate = bool(annotate)
        self.title = str(title or "")
        self.subtitle = subtitle
        self.subject, self.surface = str(subject), str(surface)
        subjects_dir = Path(subjects_dir)

        # Colour table exactly as MNE builds it (clim 'auto' = percentiles 96 / 97.5 / 99.95 of |data|).
        processed = _process_clim(clim, colormap, True, stc.data)
        clim_out = processed["clim"]
        self.divergent = "pos_lims" in clim_out
        lims = [float(v) for v in (clim_out["pos_lims"] if self.divergent else clim_out["lims"])]
        if not lims[0] <= lims[1] <= lims[2]:
            lims = sorted(lims)
        if lims[2] <= lims[0]:
            lims = [lims[0], lims[0] + 0.5e-12 + abs(lims[0]) * 0.5, lims[0] + 1e-12 + abs(lims[0])]
        self.lims = lims
        self.lut = calculate_lut(processed["colormap"], 1.0, *lims, center=0.0 if self.divergent else None)
        self.range = (-lims[2], lims[2]) if self.divergent else (lims[0], lims[2])

        # Surfaces, cortex shading and smoothing matrices per hemisphere.
        import nibabel as nib
        self._geometry = {}
        for index, hemi in enumerate(("lh", "rh")):
            if hemi not in self.hemis:
                continue
            surf_dir = subjects_dir / subject / "surf"
            rr, tris = mne.read_surface(str(surf_dir / f"{hemi}.{surface}"))
            try:
                curv = nib.freesurfer.read_morph_data(str(surf_dir / f"{hemi}.curv"))
            except Exception:  # noqa: BLE001
                curv = np.zeros(len(rr))
            vertno = np.asarray(stc.vertices[index])
            if len(vertno):
                smooth = _hemi_morph(tris, np.arange(len(rr)), vertno, smoothing_steps, None, False)
            else:
                smooth = None
            data = stc.data[:len(stc.vertices[0])] if index == 0 else stc.data[len(stc.vertices[0]):]
            self._geometry[hemi] = {"rr": rr, "tris": tris, "cortex": _cortex_colors(curv),
                                    "smooth": smooth, "data": data}

        # Panels: rows = views, columns = hemispheres (MNE's hemi='split' layout).
        self._panels = []
        for view in self.views:
            row = []
            for hemi in self.hemis:
                geo = self._geometry[hemi]
                faces = np.hstack([np.full((len(geo["tris"]), 1), 3), geo["tris"]]).astype(np.int64).ravel()
                mesh = pv.PolyData(geo["rr"].astype(float), faces)
                mesh.point_data["rgb"] = (geo["cortex"] * 255).astype(np.uint8)
                plotter = pv.Plotter(off_screen=True, window_size=self.panel_size)
                plotter.set_background(background)
                plotter.add_mesh(mesh, scalars="rgb", rgb=True, smooth_shading=True, show_scalar_bar=False,
                                 ambient=0.25, diffuse=0.75, specular=0.05)
                direction, up = _CAMERA[(hemi, view)]
                center = mesh.center
                distance = 4.0 * float(np.ptp(geo["rr"], axis=0).max())
                plotter.camera.focal_point = center
                plotter.camera.position = tuple(np.asarray(center) + np.asarray(direction, float) * distance)
                plotter.camera.up = up
                plotter.reset_camera()
                plotter.camera.zoom(1.35 * zoom)
                try:
                    plotter.enable_anti_aliasing("fxaa")
                except Exception:  # noqa: BLE001
                    pass
                row.append({"hemi": hemi, "view": view, "plotter": plotter, "mesh": mesh})
            self._panels.append(row)

    # -- colours --------------------------------------------------------------
    def _colors(self, hemi: str, time_index: int) -> np.ndarray:
        geo = self._geometry[hemi]
        cortex = geo["cortex"]
        if geo["smooth"] is None:
            return (cortex * 255).astype(np.uint8)
        values = geo["smooth"] @ geo["data"][:, time_index]
        lo, hi = self.range
        position = np.clip(np.round((values - lo) / (hi - lo) * 255.0), 0, 255).astype(int)
        rgba = self.lut[position]
        alpha = rgba[:, 3:4]
        mixed = cortex * (1.0 - alpha) + rgba[:, :3] * alpha
        return np.clip(mixed * 255.0, 0, 255).astype(np.uint8)

    def _colorbar_strip(self, width: int, t: float | None) -> np.ndarray:
        from matplotlib.colors import ListedColormap, Normalize
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        dpi = 100
        fig = Figure(figsize=(width / dpi, 0.62), dpi=dpi)
        FigureCanvasAgg(fig)
        fig.patch.set_facecolor(self.background)
        ax = fig.add_axes([0.30, 0.52, 0.40, 0.26])
        cmap = ListedColormap(self.lut[:, :3])
        import matplotlib as mpl
        bar = mpl.colorbar.ColorbarBase(ax, cmap=cmap, norm=Normalize(*self.range), orientation="horizontal")
        ticks = ([-self.lims[2], -self.lims[1], -self.lims[0], self.lims[0], self.lims[1], self.lims[2]]
                 if self.divergent else list(self.lims))
        # labels closer than 12 % of the bar would overlap: the ends first, then
        # fmin (where colour starts), then fmid
        span = self.range[1] - self.range[0]
        fmin, fmid, fmax = self.lims
        sign = (-1, 1) if self.divergent else (1,)
        priority = [s_ * fmax for s_ in sign] + [s_ * fmin for s_ in sign] + [s_ * fmid for s_ in sign]
        kept = []
        for value in priority:
            if all(abs(value - k) >= 0.12 * span for k in kept):
                kept.append(value)
        kept = sorted(kept)
        bar.set_ticks(kept)
        bar.set_ticklabels([f"{v:.3g}" for v in kept])
        ax.tick_params(labelsize=8, length=2, pad=1)
        if self.colorbar_label:
            fig.text(0.29, 0.65, self.colorbar_label, ha="right", va="center", fontsize=9)
        if self.time_label and t is not None:
            fig.text(0.97, 0.6, f"{t * 1000:.0f} ms", ha="right", va="center", fontsize=12, fontweight="bold")
        fig.canvas.draw()
        strip = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
        if strip.shape[1] != width:
            from PIL import Image
            strip = np.asarray(Image.fromarray(strip).resize((width, strip.shape[0])))
        return strip

    # -- annotations ----------------------------------------------------------
    def _annotate_panel(self, image: np.ndarray, hemi: str, view: str) -> np.ndarray:
        """The panel with its name (hemisphere, view) and the direction letters at its edges."""
        from PIL import Image, ImageDraw
        picture = Image.fromarray(np.ascontiguousarray(image))
        draw = ImageDraw.Draw(picture)
        width, height = picture.size
        ink, soft = (40, 40, 40), (110, 110, 110)
        draw.text((8, 5), f"{_HEMI_NAMES.get(hemi, hemi)}, {view} view", fill=ink, font=_font(13, bold=True))
        letters, font = panel_orientation(hemi, view), _font(15, bold=True)
        for edge, letter in letters.items():
            box = draw.textbbox((0, 0), letter, font=font)
            w, h = box[2] - box[0], box[3] - box[1]
            x = {"left": 8, "right": width - w - 8}.get(edge, (width - w) // 2)
            y = {"top": 24, "bottom": height - h - 10}.get(edge, (height - h) // 2)
            draw.text((x, y), letter, fill=soft, font=font)
        return np.asarray(picture)

    def _header_strip(self, width: int) -> np.ndarray:
        """Title and, under it, what the surface and the colours are."""
        from PIL import Image, ImageDraw
        subtitle = self.subtitle
        if subtitle is None:
            shown = (f"values between -{self.lims[0]:.3g} and {self.lims[0]:.3g} are not shown" if self.divergent
                     else f"values below {self.lims[0]:.3g} are not shown")
            subtitle = (f"{self.surface} surface of {self.subject} (gyri light, sulci dark); "
                        f"{self.colorbar_label or 'colour'}: {shown}. "
                        "A anterior, P posterior, S superior, I inferior, L left, R right.")
        strip = Image.new("RGB", (int(width), 46 if self.title else 24), self.background)
        draw = ImageDraw.Draw(strip)
        y = 4
        if self.title:
            draw.text((8, y), self.title, fill=(20, 20, 20), font=_font(15, bold=True))
            y += 22
        draw.text((8, y), subtitle, fill=(90, 90, 90), font=_font(11))
        return np.asarray(strip)

    # -- frames ---------------------------------------------------------------
    def frame(self, t: float) -> np.ndarray:
        """The grid of views at the estimate sample closest to ``t`` (s), RGB uint8."""
        time_index = int(np.argmin(np.abs(self.stc.times - t)))
        colors = {hemi: self._colors(hemi, time_index) for hemi in self._geometry}
        rows = []
        for row in self._panels:
            images = []
            for panel in row:
                panel["mesh"].point_data["rgb"] = colors[panel["hemi"]]
                panel["plotter"].render()
                image = np.asarray(panel["plotter"].screenshot(return_img=True))[..., :3]
                if self.annotate:
                    image = self._annotate_panel(image, panel["hemi"], panel["view"])
                images.append(image)
            h = min(i.shape[0] for i in images)
            rows.append(np.hstack([i[:h] for i in images]))
        w = min(r.shape[1] for r in rows)
        grid = np.vstack([r[:, :w] for r in rows])
        if self.annotate:
            grid = np.vstack([self._header_strip(grid.shape[1]), grid])
        if self.colorbar or self.time_label:
            grid = np.vstack([grid, self._colorbar_strip(grid.shape[1], float(self.stc.times[time_index]))])
        return np.ascontiguousarray(grid)

    def close(self):
        for row in getattr(self, "_panels", []):
            for panel in row:
                try:
                    panel["plotter"].close()
                except Exception:  # noqa: BLE001
                    pass
        self._panels = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


_VIEW_CAMERAS = {
    # side the camera sits on, up vector (MEG device / head frames: x right, y anterior, z up)
    "front": ((0, 1, 0), (0, 0, 1)), "back": ((0, -1, 0), (0, 0, 1)),
    "left": ((-1, 0, 0), (0, 0, 1)), "right": ((1, 0, 0), (0, 0, 1)),
    "top": ((0, 0, 1), (0, 1, 0)), "bottom": ((0, 0, -1), (0, 1, 0)),
}


def screenshot_mne_3d(fig, path: str | Path | None = None, *, views=("front", "left", "top"),
                      panel_size=(560, 480), background=None, title: str = "") -> np.ndarray:
    """
    Render an MNE 3-D figure (``mne.viz.plot_alignment``, ``create_3d_figure`` ...)
    off-screen, one panel per view, and optionally save it as an image.

    MNE's figure lives in a Qt plotter that screenshots black when hidden on the
    lab workstation; its actors (meshes, glyphs, points, colours, opacities) are
    moved as they are into a plain ``pyvista.Plotter(off_screen=True)``, which
    renders correctly. The views look at the centre of the scene from the given
    side (x right, y anterior, z up).
    """
    import pyvista as pv

    source = getattr(fig, "plotter", fig)
    if background is None:
        try:
            background = tuple(source.background_color.float_rgb)
        except Exception:  # noqa: BLE001
            background = (0.5, 0.5, 0.5)
    plotter = pv.Plotter(off_screen=True, window_size=tuple(int(v) for v in panel_size))
    plotter.set_background(background)
    for name, actor in list(source.renderer.actors.items()):
        plotter.add_actor(actor, name=name, reset_camera=False)
    # The same framing in every view: the bounding sphere of the scene, seen
    # under a fixed angle from a fixed distance.
    bounds = np.asarray(plotter.bounds, float).reshape(3, 2)
    focal = bounds.mean(axis=1)
    radius = 0.5 * float(np.linalg.norm(bounds[:, 1] - bounds[:, 0]))
    view_angle = 30.0
    distance = radius / np.tan(np.radians(view_angle / 2.0)) / 1.3
    images = []
    for view in views:
        side, up = _VIEW_CAMERAS[str(view)]
        # camera_position (not the camera's own setters) marks the camera as set,
        # so PyVista does not reset it to its default on the first render
        plotter.camera_position = [tuple(focal + np.asarray(side, float) * distance), tuple(focal), tuple(up)]
        plotter.camera.view_angle = view_angle
        plotter.reset_camera_clipping_range()
        plotter.render()  # screenshot() alone returns the first rendered image again
        images.append(np.asarray(plotter.screenshot(return_img=True))[..., :3])
    plotter.close()
    h = min(i.shape[0] for i in images)
    grid = np.hstack([i[:h] for i in images])
    if path is not None:
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        dpi = 100
        figure = Figure(figsize=(grid.shape[1] / dpi, grid.shape[0] / dpi + 0.45), dpi=dpi)
        FigureCanvasAgg(figure)
        figure.patch.set_facecolor("white")
        width = 1.0 / len(images)
        for index, (view, image) in enumerate(zip(views, images)):
            ax = figure.add_axes([index * width, 0, width, grid.shape[0] / (grid.shape[0] + 45)])
            ax.imshow(image[:h])
            ax.set_title(str(view), fontsize=10, pad=2)
            ax.axis("off")
        if title:
            figure.suptitle(title, fontsize=10, y=0.995)
        figure.savefig(str(path), dpi=dpi, facecolor="white")
    return grid
