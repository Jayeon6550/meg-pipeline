# fast_browser.py
"""Open MNE's raw-data browser so that it stays fast.

What the KIT general pipeline learned (stages 7 and 8):
  - use the Qt browser (mne-qt-browser) when it is installed;
  - mne-qt-browser restores "antialiasing" from its saved settings, and with
    Qt 6 software rendering antialiased traces cost seconds per redraw:
    switch it off after the window opens;
  - leave OpenGL off unless asked (use_opengl=True draws on the GPU).

Use ``plot_raw_fast(raw, ...)`` instead of ``raw.plot(block=True, ...)``; it
takes the same arguments and returns when the window is closed.
"""
import time

import mne


def plot_raw_fast(raw, antialiasing=False, use_opengl=False, **kwargs):
    """``raw.plot`` with the fast drawing settings; blocks until the window is closed."""
    kwargs.pop("block", None)
    kwargs.pop("show", None)
    try:
        mne.viz.set_browser_backend("qt", verbose=False)
        backend = "qt"
    except Exception:  # mne-qt-browser is not installed
        mne.viz.set_browser_backend("matplotlib", verbose=False)
        backend = "matplotlib"
    if backend != "qt":
        print("mne-qt-browser is not installed in this Python environment: using the slower "
              "matplotlib browser. Run with the 'neurowaves' environment for the fast one.", flush=True)
        return raw.plot(block=True, **kwargs)
    # Open without blocking, apply the drawing settings, then block.
    fig = raw.plot(block=False, show=True, use_opengl=use_opengl, **kwargs)
    try:
        if bool(getattr(fig.mne, "antialiasing", antialiasing)) != bool(antialiasing):
            fig._toggle_antialiasing()  # redraws; saved to the browser settings on close
        print(f"Browser drawing: antialiasing {'on' if antialiasing else 'off'}, "
              f"OpenGL {'on' if getattr(fig.mne, 'use_opengl', False) else 'off'}.", flush=True)
    except Exception as exc:  # depends on the browser version
        print(f"(could not apply the browser drawing settings: {exc})")
    _block_browser(fig)
    return fig


def _block_browser(fig):
    """Run the Qt event loop until the browser window is closed."""
    try:
        from mne.viz.utils import _show_browser
        _show_browser(show=False, block=True, fig=fig)
        return
    except Exception:
        pass
    from qtpy.QtWidgets import QApplication
    app = QApplication.instance()
    while not getattr(fig, "_closed", False):
        app.processEvents()
        time.sleep(0.02)
