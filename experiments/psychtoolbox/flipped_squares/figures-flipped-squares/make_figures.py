"""Regenerate the figures of the flipped-squares documentation page.

Run from this folder:  python make_figures.py
Writes stimuli.png, trial-timeline.png (block timeline with triggers) and
onset-offset-frames.png (frame-level view of the fade-in and a reversal).
The stimulus values follow flipped_squares_make_images.m with the default
parameters (4 x 4 checks, contrast 0.40, grey background 128, gamma 1).
launcher.png is a screenshot of the launcher and is not generated here.
"""
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Default run parameters (flipped_squares_config.m)
CHECKS, CONTRAST, RATE, RAMP, BASELINE, POST = 4, 0.40, 2.0, 1.0, 2.0, 2.0
PERIOD = 1 / RATE
IFI = 1 / 120
# Trigger channels and colours (validated categorical palette)
CH = {224: ("#2a78d6", "reversal_to_a"), 225: ("#eb6834", "reversal_to_b"),
      226: ("#1baf7a", "pattern_fade_out"), 227: ("#c94f9a", "pattern_fade_in"),
      228: ("#eda100", "run_start"), 229: ("#6250d6", "run_end")}
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#d9d8d2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED})


def pixel(lum):
    return int(np.floor(255 * lum + 0.5))  # MATLAB round, gamma 1


def checkerboard(side=160, polarity=0):
    bg, light, dark = pixel(.5), pixel(.5 * (1 + CONTRAST)), pixel(.5 * (1 - CONTRAST))
    check = side // CHECKS
    r, c = np.indices((check * CHECKS, check * CHECKS)) // check
    is_light = ((r + c) % 2 == 0) ^ bool(polarity)
    return np.where(is_light, light, dark), (bg, light, dark)


def ramp_alphas(n):
    k = np.arange(1, n + 1)
    return 0.5 * (1 - np.cos(np.pi * k / (n + 1)))


def fig_stimuli():
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.9), facecolor="#808080")
    for ax, pol, ch, name in zip(axes, (0, 1), (224, 225), ("Pattern A", "Pattern B")):
        img, (bg, light, dark) = checkerboard(polarity=pol)
        pad = 40
        canvas = np.full((img.shape[0] + 2 * pad,) * 2, bg)
        canvas[pad:-pad, pad:-pad] = img
        ax.imshow(canvas, cmap="gray", vmin=0, vmax=255, interpolation="nearest")
        cx = canvas.shape[0] / 2 - 0.5
        ax.plot(cx, cx, "o", ms=6, color="#dc0000", mec="none")
        ax.set_axis_off()
        ax.set_title(f"{name}  (reversal to it: KIT {ch})", color=INK, fontsize=11)
    fig.text(0.5, 0.04, f"Background {bg}, light checks {light}, dark checks {dark} "
             f"(8-bit). Equal light/dark area: mean = background.",
             ha="center", color=INK, fontsize=9)
    fig.savefig("stimuli.png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


def signed_contrast(t, n_rev):
    """Contrast of the top-left check: + light (pattern A), - dark (B)."""
    fade_in = BASELINE
    full = fade_in + RAMP
    fade_out = full + (n_rev + 1) * PERIOD
    off = fade_out + RAMP
    env = np.zeros_like(t)
    up = (t >= fade_in) & (t < full)
    env[up] = 0.5 * (1 - np.cos(np.pi * (t[up] - fade_in) / RAMP))
    env[(t >= full) & (t < fade_out)] = 1
    dn = (t >= fade_out) & (t < off)
    env[dn] = 0.5 * (1 + np.cos(np.pi * (t[dn] - fade_out) / RAMP))
    k = np.floor((t - full) / PERIOD).clip(0, n_rev)  # reversals so far
    sign = np.where(k % 2 == 0, 1.0, -1.0)
    return env * sign, fade_in, full, fade_out, off


def fig_timeline():
    n_rev = 8                                   # short example block
    t = np.linspace(-0.6, 14.2, 12000)
    c, fade_in, full, fade_out, off = signed_contrast(t, n_rev)
    revs = [full + k * PERIOD for k in range(1, n_rev + 1)]
    run_end = off + POST
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.5, 5.8), sharex=True,
                                   gridspec_kw={"height_ratios": [1.3, 1.4]})
    ax1.fill_between(t, c, color="#9a9a96", lw=0, step="post")
    ax1.plot(t, c, color=INK, lw=1.2)
    ax1.axhline(0, color=GRID, lw=1)
    ax1.set_ylim(-1.5, 1.6)
    ax1.set_yticks([-1, 0, 1], ["B", "grey", "A"])
    ax1.set_ylabel("Top-left check")
    ax1.axvspan(-0.6, 0, color="#ecebe6", lw=0)
    ax1.text(-0.3, 0.0, "start\nscreen", ha="center", va="center", fontsize=8,
             color=MUTED)
    arrow = dict(arrowstyle="<->", color=MUTED, lw=1)
    for x0, x1, txt, y in [(0, BASELINE, "2 s grey", 1.25),
                           (fade_in, full, "1 s fade in", 1.25),
                           (revs[0], revs[1], "0.5 s", -1.25),
                           (fade_out, off, "1 s fade out", 1.25),
                           (off, run_end, "2 s grey", 1.25)]:
        ax1.annotate("", (x0, y), (x1, y), arrowprops=arrow)
        ax1.text((x0 + x1) / 2, y + 0.1, txt, ha="center", fontsize=8.5, color=INK)
    ax1.text((full + fade_out) / 2, 1.35, "abrupt reversals A <-> B, 2 per second",
             ha="center", fontsize=8.5, color=INK)
    rows = {228: 5, 227: 4, 224: 3, 225: 2, 226: 1, 229: 0}
    events = ([(0.0, 228), (fade_in, 227)]
              + [(r, 225 if k % 2 == 0 else 224) for k, r in enumerate(revs)]
              + [(fade_out, 226), (run_end, 229)])
    for ch, y in rows.items():
        ax2.hlines(y, t[0], t[-1], color=GRID, lw=1)
        ax2.text(t[0] - 0.1, y, f"KIT {ch}", ha="right", va="center", color=INK,
                 fontsize=9)
    last = {}
    for x, ch in events:
        y = rows[ch]
        ax2.vlines(x, y, y + 0.6, color=CH[ch][0], lw=2.2)
        last[ch] = x
    for ch, x in last.items():   # label after the last pulse of each channel
        ax2.text(x + 0.12, rows[ch] + 0.3, CH[ch][1], va="center", fontsize=8,
                 color=INK)
    ax2.text(t[-1] - 0.05, -0.65, "each pulse = 1 frame (8.33 ms at 120 Hz); "
             f"example block with {n_rev} reversals (default 240)", ha="right",
             fontsize=8, color=MUTED)
    ax2.set_ylim(-0.9, 5.8)
    ax2.set_yticks([])
    ax2.set_xlabel("Time from the run-start trigger (s)")
    ax1.set_title("Pattern polarity and trigger pulses", color=INK, fontsize=11,
                  loc="left")
    ax2.set_xlim(t[0], t[-1])
    for ax in (ax1, ax2):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    ax2.spines["left"].set_visible(False)
    fig.tight_layout()
    fig.savefig("trial-timeline.png", dpi=150)
    plt.close(fig)


def fig_frames():
    n = round(RAMP / IFI)
    period = round(PERIOD / IFI)
    a = ramp_alphas(n)
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.5), sharey=True,
                             gridspec_kw={"width_ratios": [1.25, 1]})
    # Left: whole fade-in (every 4th frame drawn for legibility).
    fr = np.arange(n + 1)
    vals = np.r_[a, 1.0]
    ms = fr * IFI * 1000
    axes[0].bar(ms, vals, width=IFI * 1000 * 0.8, align="edge", color="#9a9a96")
    axes[0].bar(0, 1.32, width=IFI * 1000 * 2.5, align="edge", color="none",
                edgecolor=CH[227][0], lw=2, hatch="///")
    axes[0].text(25, 1.25, "trigger [0 1 0] (KIT 227) on the first fade frame",
                 fontsize=8, color=INK, va="center")
    axes[0].text(n * IFI * 1000 - 5, 1.07, f"full contrast at {n * IFI * 1000:.0f} ms",
                 fontsize=8, color=INK, ha="right")
    axes[0].set_title(f"Fade-in: {n} frames, raised cosine", color=INK)
    axes[0].set_xlabel("Time from fade-in trigger (ms)")
    axes[0].set_ylabel("Contrast (A positive, B negative)")
    # Right: frames around the first reversal (A -> B).
    fr = np.arange(-4, 6)
    vals = np.where(fr < 0, 1.0, -1.0)
    ms = fr * IFI * 1000
    axes[1].bar(ms, vals, width=IFI * 1000 - 1.2, align="edge",
                color=np.where(vals > 0, "#9a9a96", "#5c5c58"))
    axes[1].bar(0, -1.32, width=IFI * 1000 - 1.2, align="edge", color="none",
                edgecolor=CH[225][0], lw=2, hatch="///")
    axes[1].axhline(0, color=GRID, lw=1)
    axes[1].text(IFI * 1000 + 1, -1.25, "trigger [16 0 0] (KIT 225)\non the first B frame only",
                 fontsize=8, color=INK, va="center")
    axes[1].set_title(f"Reversal: abrupt, one frame (every {period} frames)", color=INK)
    axes[1].set_xlabel("Time from reversal trigger (ms)")
    for ax in axes:
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_ylim(-1.45, 1.45)
    fig.tight_layout()
    fig.savefig("onset-offset-frames.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    fig_stimuli()
    fig_timeline()
    fig_frames()
