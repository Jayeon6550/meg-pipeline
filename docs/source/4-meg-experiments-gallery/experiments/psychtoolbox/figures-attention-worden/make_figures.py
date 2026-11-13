"""Regenerate the figures of the Worden et al. (2000) attention task page.

Run from this folder:  python make_figures.py
Writes trial-sequence.png and stimuli.png from the default parameters of
experiments/psychtoolbox/attention_task_worden/worden_config.m (sizes in
degrees of visual angle).  launcher.png is a screenshot.
"""
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle

# worden_config.m
MARKER, ECC_X, ECC_Y = 1.2, 3.5, 3.5
CUE_D, T_SIZE, T_LINE, DOT_D, DOT_STEP, FIX_D = 1.0, 1.0, 0.15, 0.25, 0.5, 0.15
RED, GREEN, GREY, WHITE = (1, 0, 0), (0, 76 / 255, 0), (64 / 255,) * 3, (1, 1, 1)
CUE_S, DELAY_S, T_S, ITI = 4 / 120, 1.0, 10 / 120, (1.5, 3.0)
CH = {224: ("#2a78d6", "cue_left"), 225: ("#eb6834", "cue_right"),
      226: ("#1baf7a", "stimulus_left"), 227: ("#e87ba4", "stimulus_right"),
      230: ("#6250d6", "response")}
INK, MUTED = "#1f1f1e", "#6b6a64"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED})


def box(ax, x, y, size, color):
    ax.add_patch(Rectangle((x - size / 2, y - size / 2), size, size, color=color, lw=0))


def draw_cue(ax, x, y, side, arrow_color, scale=1.0):
    r = scale * CUE_D / 2
    arrow, disc = (RED, GREEN) if arrow_color == "red" else (GREEN, RED)
    ax.add_patch(Circle((x, y), r, color=disc, lw=0))
    px = np.array([-0.62, 0.08, 0.08, 0.68, 0.08, 0.08, -0.62])
    py = np.array([-0.17, -0.17, -0.44, 0, 0.44, 0.17, 0.17])
    if side == "left":
        px = -px
    ax.add_patch(Polygon(np.c_[x + px * r, y + py * r], color=arrow, lw=0))


def draw_t(ax, x, y, angle, scale=1.0):
    """Upright T at angle 0, rotated clockwise (as seen on screen)."""
    h, w = scale * T_SIZE / 2, scale * T_LINE
    a = np.deg2rad(-angle)                      # y is up in this figure
    rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    for seg in (np.array([[-h, h], [h, h]]), np.array([[0, h], [0, -h]])):
        p = seg @ rot.T
        lo, hi = p.min(0) - w / 2, p.max(0) + w / 2
        ax.add_patch(Rectangle((x + lo[0], y + lo[1]), *(hi - lo), color=WHITE, lw=0))


def draw_motion(ax, x, y, direction, scale=1.0):
    v = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}[direction]
    v = np.array(v) * scale * DOT_STEP / 2
    ax.add_patch(Circle((x - v[0], y - v[1]), scale * DOT_D / 2, color=(0.55,) * 3, lw=0))
    ax.add_patch(Circle((x + v[0], y + v[1]), scale * DOT_D / 2, color=WHITE, lw=0))


def screen(ax, field="lower", center="fixation", cue=None, stim=None):
    ax.set_facecolor("black")
    y = -ECC_Y if field == "lower" else ECC_Y
    for sx in (-1, 1):
        box(ax, sx * ECC_X, y, MARKER, GREY)
    if center == "fixation":
        ax.add_patch(Circle((0, 0), FIX_D / 2 * 1.6, color=WHITE, lw=0))
    elif cue:
        draw_cue(ax, 0, 0, *cue)
    if stim:
        kind, side, what = stim
        x = ECC_X if side == "right" else -ECC_X
        (draw_t if kind == "T" else draw_motion)(ax, x, y, what)
    ax.set_xlim(-6, 6)
    ax.set_ylim(-5.2, 2.2) if field == "lower" else ax.set_ylim(-2.2, 5.2)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(MUTED)


def fig_sequence():
    fig = plt.figure(figsize=(11, 5.9))
    gs = fig.add_gridspec(2, 4, height_ratios=[1.0, 1.0], hspace=0.42, wspace=0.08,
                          top=0.80, bottom=0.10, left=0.04, right=0.98)
    panels = [("Cue: 35 ms\narrow points left or right", dict(center="cue", cue=("right", "red"))),
              ("Delay: 1000 ms\nattend the cued square,\neyes on the dot", {}),
              ("Stimulus: 85 ms\nat the left or right square", dict(stim=("T", "right", 90))),
              ("1.5 to 3 s to the next cue\npress only for a target\nat the cued square", {})]
    for i, (title, kw) in enumerate(panels):
        ax = fig.add_subplot(gs[0, i])
        screen(ax, **kw)
        ax.set_title(title, fontsize=9.5, color=INK)
    fig.text(0.5, 0.95, "One trial, lower-visual-field block (central part of the screen; "
             "squares 3.5 deg from fixation)", ha="center", color=INK, fontsize=11)

    ax = fig.add_subplot(gs[1, :])
    soa = CUE_S + DELAY_S
    iti = 2.2
    nxt = soa + T_S + iti
    rt = 0.48
    ax.axvspan(0.75, 1.0, ymin=0.52, ymax=0.97, color="#f3e3b5", lw=0)
    ax.text(0.875, 1.02, "paper's alpha window\n750 to 1000 ms after the cue", ha="center",
            va="bottom", fontsize=8.5, color=INK, transform=ax.get_xaxis_transform())
    ax.axvspan(soa, nxt, ymin=0.52, ymax=0.97, color="#ecebe6", lw=0)
    ax.text((soa + nxt) / 2 + 0.3, 0.55, "response window (until the next cue)", ha="center",
            fontsize=8.5, color=MUTED)
    for t, w, label in ((0, CUE_S, "cue"), (soa, T_S, "stimulus"), (nxt, CUE_S, "next cue")):
        ax.add_patch(Rectangle((t, 0.58), w, 0.25, color=INK, lw=0))
        ax.text(t, 0.86, label, ha="left", fontsize=9, color=INK)
    ax.plot([soa + rt], [0.70], marker="v", color=CH[230][0], ms=9)
    ax.text(soa + rt + 0.05, 0.70, "button press", va="center", fontsize=9, color=INK)
    pulses = [(0, 225), (soa, 227), (soa + rt + 0.012, 230), (nxt, 224)]
    for t, ch in pulses:
        ax.plot([t, t], [0.08, 0.38], color=CH[ch][0], lw=2.5, solid_capstyle="butt")
        ax.text(t + 0.03, 0.40, f"KIT {ch}\n{CH[ch][1]}", fontsize=8.5, color=INK, va="bottom")
    ax.text(-0.42, 0.705, "screen", fontsize=9, color=MUTED, va="center")
    ax.text(-0.42, 0.23, "triggers", fontsize=9, color=MUTED, va="center")
    ax.axhline(0.5, color="#d9d8d2", lw=0.8)
    ax.set_xlim(-0.45, nxt + 0.6)
    ax.set_ylim(0, 1)
    ax.set_yticks([])
    ax.set_xlabel("Time from cue onset (s); one-frame trigger pulses drawn wider than they are")
    for s in ("top", "left", "right"):
        ax.spines[s].set_visible(False)
    fig.savefig("trial-sequence.png", dpi=150, facecolor="white")
    plt.close(fig)


def fig_stimuli():
    fig, axes = plt.subplots(3, 4, figsize=(8.4, 6.6), facecolor="black")
    cues = [("left", "red"), ("left", "green"), ("right", "red"), ("right", "green")]
    names = {"red": "red arrow on green", "green": "green arrow on red"}
    for ax, (side, col) in zip(axes[0], cues):
        draw_cue(ax, 0, 0, side, col)
        ax.set_title(f"cue_{side}\n{names[col]}", color="white", fontsize=9)
    for ax, ang in zip(axes[1], (0, 90, 180, 270)):
        box(ax, 0, 0, MARKER, GREY)
        draw_t(ax, 0, 0, ang)
        ax.set_title(f"T_{ang:03d}", color="white", fontsize=9)
    for ax, d in zip(axes[2], ("up", "right", "down", "left")):
        box(ax, 0, 0, MARKER, GREY)
        draw_motion(ax, 0, 0, d)
        ax.set_title(f"motion_{d}", color="white", fontsize=9)
    for ax in axes.ravel():
        ax.set_facecolor("black")
        ax.set_xlim(-0.9, 0.9)
        ax.set_ylim(-0.9, 0.9)
        ax.set_aspect("equal")
        ax.set_axis_off()
    fig.text(0.5, 0.015, "Magnified. Cue 1 deg at fixation; T 1 deg and dots 0.25 deg inside the "
             "1.2 deg grey location marker.\nMotion: the grey dot is shown first, the white dot "
             "second. Cue green at the nominal default (76 of 255).",
             ha="center", color="white", fontsize=8.5)
    fig.subplots_adjust(hspace=0.45, top=0.92, bottom=0.11)
    fig.savefig("stimuli.png", dpi=150, facecolor="black")
    plt.close(fig)


if __name__ == "__main__":
    fig_sequence()
    fig_stimuli()
