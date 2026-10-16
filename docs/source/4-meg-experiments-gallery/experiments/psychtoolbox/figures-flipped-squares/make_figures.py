"""Regenerate the figures of the flipped-squares documentation page.

Run from this folder:  python make_figures.py
Writes stimuli.png, trial-timeline.png and onset-offset-frames.png.
The stimulus values follow flipped_squares_make_images.m with the default
parameters (4 x 4 checks, contrast 0.40, grey background 128, gamma 1).
launcher.png is a screenshot of the launcher and is not generated here.
"""
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Default run parameters (flipped_squares_config.m)
CHECKS, CONTRAST, STIM, ISI, RAMP, BASELINE = 4, 0.40, 0.5, 1.5, 0.05, 2.0
IFI = 1 / 120
# Trigger channels and colours (validated categorical palette)
CH = {224: ("#2a78d6", "pattern_a"), 225: ("#eb6834", "pattern_b"),
      226: ("#1baf7a", "pattern_offset"), 228: ("#eda100", "run_start"),
      229: ("#6250d6", "run_end")}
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
    for ax, pol, ch in zip(axes, (0, 1), (224, 225)):
        img, (bg, light, dark) = checkerboard(polarity=pol)
        pad = 40
        canvas = np.full((img.shape[0] + 2 * pad,) * 2, bg)
        canvas[pad:-pad, pad:-pad] = img
        ax.imshow(canvas, cmap="gray", vmin=0, vmax=255, interpolation="nearest")
        cx = canvas.shape[0] / 2 - 0.5
        ax.plot(cx, cx, "o", ms=6, color="#dc0000", mec="none")
        ax.set_axis_off()
        ax.set_title(f"{CH[ch][1]}  (KIT {ch})", color=INK, fontsize=11)
    fig.text(0.5, 0.04, f"Background {bg}, light checks {light}, dark checks {dark} "
             f"(8-bit). Equal light/dark area: mean = background.",
             ha="center", color=INK, fontsize=9)
    fig.savefig("stimuli.png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


def contrast_envelope(t, onsets):
    env = np.zeros_like(t)
    for on in onsets:
        up = (t >= on) & (t < on + RAMP)
        env[up] = 0.5 * (1 - np.cos(np.pi * (t[up] - on) / RAMP))
        env[(t >= on + RAMP) & (t < on + STIM - RAMP)] = 1
        dn = (t >= on + STIM - RAMP) & (t < on + STIM)
        env[dn] = 0.5 * (1 + np.cos(np.pi * (t[dn] - (on + STIM - RAMP)) / RAMP))
    return env


def fig_timeline():
    soa = STIM + ISI
    onsets = [BASELINE + k * soa for k in range(3)]
    labels = ["A", "B", "B"]
    channels = [224, 225, 225]
    t = np.linspace(-0.6, 8.9, 8000)
    run_end = BASELINE + 3 * soa
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.4), sharex=True,
                                   gridspec_kw={"height_ratios": [1.2, 1.25]})
    env = contrast_envelope(t, onsets)
    ax1.fill_between(t, env, color="#9a9a96", lw=0)
    ax1.plot(t, env, color=INK, lw=1.5)
    for on, lab in zip(onsets, labels):
        ax1.text(on + STIM / 2, 1.08, lab, ha="center", color=INK, fontweight="bold")
    ax1.set_ylim(0, 1.45)
    ax1.set_yticks([0, 1], ["grey", "pattern"])
    ax1.set_ylabel("Pattern contrast")
    ax1.axvspan(-0.6, 0, color="#ecebe6", lw=0)
    ax1.text(-0.3, 0.55, "start\nscreen", ha="center", va="center", fontsize=8,
             color=MUTED)
    arrow = dict(arrowstyle="<->", color=MUTED, lw=1)
    for x0, x1, txt, y in [(0, BASELINE, "2 s grey baseline", 0.5),
                           (onsets[0], onsets[0] + STIM, "0.5 s", 0.55),
                           (onsets[0] + STIM, onsets[1], "1.5 s grey ISI", 0.5),
                           (onsets[1], onsets[2], "SOA 2 s (0.5 onsets/s)", 1.24)]:
        ax1.annotate("", (x0, y), (x1, y), arrowprops=arrow)
        ax1.text((x0 + x1) / 2, y + 0.06, txt, ha="center", fontsize=8.5, color=INK)
    ax1.text(0.08, 1.3, "SPACE: pixel mode on", fontsize=8, color=MUTED,
             va="center")
    # Trigger lines
    rows = {228: 4, 224: 3, 225: 2, 226: 1, 229: 0}
    events = ([(0.0, 228)] + list(zip(onsets, channels))
              + [(on + STIM - RAMP, 226) for on in onsets] + [(run_end, 229)])
    ax1.axvline(run_end, color=MUTED, lw=1, ls=":")
    ax1.text(run_end + 0.05, 0.75, "run end\n(after the\nlast ISI)", fontsize=8,
             color=MUTED)
    for ch, y in rows.items():
        ax2.hlines(y, t[0], t[-1], color=GRID, lw=1)
        ax2.text(t[0] - 0.08, y, f"KIT {ch}", ha="right", va="center", color=INK,
                 fontsize=9)
    for x, ch in events:
        y = rows[ch]
        ax2.vlines(x, y, y + 0.6, color=CH[ch][0], lw=2.2)
        ax2.text(x + 0.07, y + 0.3, CH[ch][1], va="center", fontsize=8, color=INK)
    ax2.text(t[-1] - 0.05, -0.6, "each pulse = 1 frame (8.33 ms at 120 Hz); "
             "example run with 3 trials", ha="right", fontsize=8, color=MUTED)
    ax2.set_ylim(-0.8, 4.8)
    ax2.set_yticks([])
    ax2.set_xlabel("Time from operator SPACE (s)")
    ax1.set_title("Pattern contrast and trigger pulses", color=INK, fontsize=11,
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
    a = ramp_alphas(n)
    on_alpha = np.r_[a, 1.0]
    nstim = round(STIM / IFI)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    # Onset: frames 0..n+3 ; offset: last n+3 frames of stimulus + grey
    on_frames = np.arange(n + 4)
    on_vals = np.r_[on_alpha, np.ones(3)]
    off_frames = np.arange(nstim - n - 3, nstim + 2)
    off_vals = np.r_[np.ones(3), a[::-1], 0, 0]
    for ax, fr, vals, title in [(axes[0], on_frames, on_vals, "Onset"),
                                (axes[1], off_frames, off_vals, "Offset")]:
        ms = fr * IFI * 1000
        ax.bar(ms, vals, width=IFI * 1000 - 1.2, align="edge", color="#9a9a96")
        ax.set_title(title, color=INK)
        ax.set_xlabel("Time from pattern onset (ms)")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_ylim(0, 1.45)
    axes[0].set_ylabel("Contrast scale (alpha)")
    c = CH[224][0]
    axes[0].bar(0, 1.32, width=IFI * 1000 - 1.2, align="edge", bottom=0,
                color="none", edgecolor=c, lw=2, hatch="///")
    axes[0].text(IFI * 1000 + 1, 1.25, "trigger pixel = [4 0 0] (KIT 224)\n"
                 "on frame 0 only, black from frame 1", fontsize=8, color=INK,
                 va="center")
    axes[0].text(n * IFI * 1000 + 1, 1.05, f"full contrast at {n * IFI * 1000:.0f} ms",
                 fontsize=8, color=INK)
    axes[1].text(nstim * IFI * 1000 + 0.5, 0.08, f"grey at {STIM * 1000:.0f} ms",
                 fontsize=8, color=INK)
    c2 = CH[226][0]
    x_off = (nstim - n) * IFI * 1000
    axes[1].bar(x_off, 1.32, width=IFI * 1000 - 1.2, align="edge", color="none",
                edgecolor=c2, lw=2, hatch="///")
    axes[1].text(x_off + IFI * 1000 + 1, 1.25, "trigger pixel = [64 0 0] (KIT 226)\n"
                 "first frame below full contrast", fontsize=8, color=INK,
                 va="center")
    fig.suptitle(f"{n}-frame raised-cosine ramp ({RAMP * 1000:.0f} ms) at 120 Hz",
                 color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig("onset-offset-frames.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    fig_stimuli()
    fig_timeline()
    fig_frames()
