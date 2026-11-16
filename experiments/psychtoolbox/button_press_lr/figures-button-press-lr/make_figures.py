"""Regenerate the figures of the cued left/right button-press page.

Run from this folder:  python make_figures.py
Writes trial-timeline.png and cues.png (default parameters: 0.5 s cue,
1.5 s response window, SOA 3-4 s, 3 deg arrow at contrast 0.4).
launcher.png is a screenshot.
"""
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path

CUE, WIN, BASE, IFI = 0.5, 1.5, 2.0, 1 / 120
CH = {224: ("#2a78d6", "cue_left"), 225: ("#eb6834", "cue_right"),
      226: ("#1baf7a", "press_left"), 227: ("#e87ba4", "press_right"),
      228: ("#eda100", "run_start"), 229: ("#6250d6", "run_end")}
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#d9d8d2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED})


def arrow(width, direction):
    h, t, l = 0.6 * width, 0.2 * width, 0.45 * width
    pts = np.array([[-width / 2, -t / 2], [width / 2 - l, -t / 2], [width / 2 - l, -h / 2],
                    [width / 2, 0], [width / 2 - l, h / 2], [width / 2 - l, t / 2],
                    [-width / 2, t / 2]])
    if direction == "left":
        pts[:, 0] *= -1
    return pts


def fig_cues():
    side, w = 240, 150
    yy, xx = np.mgrid[0:side, 0:side] - (side - 1) / 2
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 3.6), facecolor="#808080")
    for ax, d, ch in zip(axes, ("left", "right"), (224, 225)):
        img = np.full((side, side, 3), 128, np.uint8)
        inside = Path(arrow(w, d)).contains_points(np.c_[xx.ravel(), yy.ravel()])
        img[inside.reshape(side, side)] = round(128 * 0.6)
        img[(xx ** 2 + yy ** 2) <= 15 ** 2] = (220, 0, 0)
        ax.imshow(img, interpolation="nearest")
        ax.set_axis_off()
        ax.set_title(f"{CH[ch][1]}  (KIT {ch})", color=INK, fontsize=11)
    fig.text(0.5, 0.04, "Arrow grey 77 on background 128 (contrast 0.4); "
             "magnified - actual size 3 deg", ha="center", color=INK, fontsize=9)
    fig.savefig("cues.png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


def fig_timeline():
    soas = [3.4, 3.1, 3.7]
    cues = BASE + np.r_[0, np.cumsum(soas[:-1])]
    hands = ["right", "left", "left"]
    run_end = cues[-1] + soas[-1]
    # (time from cue, hand, label): correct / wrong hand + extra / outside
    presses = [(cues[0] + 0.35, "right", "first, correct", 0.32),
               (cues[1] + 0.40, "right", "first, wrong hand", 0.36),
               (cues[1] + 0.85, "left", "extra", 0.24),
               (cues[2] + 2.20, "right", "outside window", 0.32)]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.5, 5.6), sharex=True,
                                   gridspec_kw={"height_ratios": [1, 1.5]})
    for c, h in zip(cues, hands):
        ax1.axvspan(c, c + WIN, ymin=0.05, ymax=0.45, color="#ecebe6", lw=0)
        ax1.add_patch(plt.Rectangle((c, 0.55), CUE, 0.35,
                                    color=CH[224 if h == "left" else 225][0], alpha=0.5, lw=0))
        ax1.text(c + CUE / 2, 0.95, f"{h} cue", ha="center", fontsize=8.5, color=INK)
        ax1.text(c + WIN / 2, 0.1, "response window", ha="center", fontsize=8,
                 color=MUTED)
    for t, h, lab, y in presses:
        ax1.plot(t, y, "v", ms=9, color=CH[226 if h == "left" else 227][0])
        ax1.text(t + 0.08, y, lab, fontsize=7.5, color=INK, va="center")
    ax1.set_ylim(0, 1.1)
    ax1.set_yticks([])
    ax1.set_title("Cues, response windows, presses and trigger pulses (3 example trials)",
                  color=INK, fontsize=11, loc="left")
    rows = {228: 5, 224: 4, 225: 3, 226: 2, 227: 1, 229: 0}
    delay = 0.012   # typical press-to-trigger delay (1-2 frames)
    events = ([(0.0, 228)] + [(c, 224 if h == "left" else 225) for c, h in zip(cues, hands)]
              + [(t + delay, 226 if h == "left" else 227) for t, h, _, _ in presses]
              + [(run_end, 229)])
    for ch, y in rows.items():
        ax2.hlines(y, -0.5, run_end + 0.6, color=GRID, lw=1)
        ax2.text(-0.58, y, f"KIT {ch}", ha="right", va="center", color=INK, fontsize=9)
    for x, ch in events:
        y = rows[ch]
        ax2.vlines(x, y, y + 0.6, color=CH[ch][0], lw=2.2)
        ax2.text(x + 0.06, y + 0.3, CH[ch][1], va="center", fontsize=8, color=INK)
    ax2.text(run_end + 0.55, -0.62, "press pulses follow the press by 1-2 frames; "
             "the delay is logged (trigger_delay)", ha="right", fontsize=8, color=MUTED)
    ax2.set_ylim(-0.8, 5.8)
    ax2.set_yticks([])
    ax2.set_xlim(-0.5, run_end + 0.6)
    ax2.set_xlabel("Time from operator SPACE (s)")
    for ax in (ax1, ax2):
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig("trial-timeline.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    fig_cues()
    fig_timeline()
