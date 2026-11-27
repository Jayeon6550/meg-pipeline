"""Regenerate the figures of the auditory two-tone documentation page.

Run from this folder:  python make_figures.py
Writes trial-timeline.png and tone-detail.png (default parameters:
500 / 1000 Hz, 0.1 s tones, 10 ms raised-cosine ramps, -2 dBFS,
SOA 1.2-1.6 s).  launcher.png is a screenshot.
"""
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

FS, TONE, RAMP, AMP, BASE = 48000, 0.1, 0.01, 10 ** (-2 / 20), 2.0
K = AMP / 0.1   # layout constants below were drawn for a 0.1 peak
CH = {224: ("#2a78d6", "tone_low"), 225: ("#eb6834", "tone_high"),
      226: ("#1baf7a", "tone_offset"), 228: ("#eda100", "run_start"),
      229: ("#6250d6", "run_end")}
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#d9d8d2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED})


def tone(freq):
    n = int(round(TONE * FS))
    t = np.arange(n) / FS
    env = np.ones(n)
    nr = int(round(RAMP * FS))
    up = 0.5 * (1 - np.cos(np.pi * np.arange(nr) / nr))
    env[:nr], env[-nr:] = up, up[::-1]
    return t, AMP * env * np.sin(2 * np.pi * freq * t), AMP * env


def fig_timeline():
    soas = [1.3, 1.55, 1.25]
    onsets = BASE + np.r_[0, np.cumsum(soas[:-1])]
    kinds = [224, 225, 225]
    run_end = onsets[-1] + soas[-1]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True,
                                   gridspec_kw={"height_ratios": [1, 1.25]})
    for on, k in zip(onsets, kinds):
        t, y, env = tone(500 if k == 224 else 1000)
        ax1.fill_between(on + t, -env, env, color=CH[k][0], alpha=0.35, lw=0)
        ax1.text(on + 0.05, 0.13 * K, "low" if k == 224 else "high", ha="center",
                 color=INK, fontsize=9)
    ax1.axhline(0, color=GRID, lw=1)
    ax1.set_ylim(-0.16 * K, 0.18 * K)
    ax1.set_yticks([])
    ax1.set_ylabel("Sound")
    ax1.axvspan(-0.5, 0, color="#ecebe6", lw=0)
    ax1.text(-0.25, 0, "start\nscreen", ha="center", va="center", fontsize=8,
             color=MUTED)
    arrow = dict(arrowstyle="<->", color=MUTED, lw=1)
    for x0, x1, txt, y in [(0, BASE, "2 s silent baseline", -0.1 * K),
                           (onsets[0], onsets[1], "SOA 1.2-1.6 s (jittered)", -0.1 * K),
                           (onsets[2], run_end, "last SOA", -0.1 * K)]:
        ax1.annotate("", (x0, y), (x1, y), arrowprops=arrow)
        ax1.text((x0 + x1) / 2, y - 0.045 * K, txt, ha="center", fontsize=8.5, color=INK)
    ax1.set_title("Tones and trigger pulses (example run with 3 tones)", color=INK,
                  fontsize=11, loc="left")
    rows = {228: 4, 224: 3, 225: 2, 226: 1, 229: 0}
    events = ([(0.0, 228)] + list(zip(onsets, kinds)) +
              [(on + TONE, 226) for on in onsets] + [(run_end, 229)])
    for ch, y in rows.items():
        ax2.hlines(y, -0.5, run_end + 0.6, color=GRID, lw=1)
        ax2.text(-0.58, y, f"KIT {ch}", ha="right", va="center", color=INK, fontsize=9)
    for x, ch in events:
        y = rows[ch]
        ax2.vlines(x, y, y + 0.6, color=CH[ch][0], lw=2.2)
        ax2.text(x + 0.05, y + 0.3, CH[ch][1], va="center", fontsize=8, color=INK)
    ax2.text(run_end + 0.55, -0.62, "each pulse = 1 frame (8.33 ms)", ha="right",
             fontsize=8, color=MUTED)
    ax2.set_ylim(-0.8, 4.8)
    ax2.set_yticks([])
    ax2.set_xlim(-0.5, run_end + 0.6)
    ax2.set_xlabel("Time from operator SPACE (s)")
    for ax in (ax1, ax2):
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig("trial-timeline.png", dpi=150)
    plt.close(fig)


def fig_detail():
    ifi = 1 / 120
    fig, ax = plt.subplots(figsize=(9, 3.6))
    t, y, env = tone(500)
    ax.plot(1000 * t, y, color=CH[224][0], lw=0.8)
    ax.plot(1000 * t, env, color=INK, lw=1)
    ax.plot(1000 * t, -env, color=INK, lw=1)
    for k in range(-2, 16):
        ax.axvline(1000 * k * ifi, color=GRID, lw=0.6, zorder=0)
    ax.bar(0, 0.05 * K, width=1000 * ifi, align="edge", bottom=-0.19 * K,
           color="none", edgecolor=CH[224][0], hatch="///", lw=1.5)
    ax.bar(1000 * 12 * ifi, 0.05 * K, width=1000 * ifi, align="edge", bottom=-0.19 * K,
           color="none", edgecolor=CH[226][0], hatch="///", lw=1.5)
    ax.text(1000 * ifi + 1.5, -0.165 * K, "onset trigger frame (KIT 224):\nsound scheduled "
            "to start here", fontsize=8, color=INK, va="center")
    ax.text(1000 * 13 * ifi + 1.5, -0.165 * K, "offset trigger (KIT 226):\nframe nearest "
            "sound end", fontsize=8, color=INK, va="center")
    ax.text(-15, 0.115 * K, "grey lines = 120 Hz frames", fontsize=8, color=MUTED)
    ax.set_xlim(-18, 160)
    ax.set_ylim(-0.2 * K, 0.14 * K)
    ax.set_xlabel("Time from the onset trigger frame (ms)")
    ax.set_ylabel("Amplitude (full scale = 1)")
    ax.set_title("0.1 s tone, 10 ms raised-cosine ramps, -2 dBFS peak", color=INK,
                 fontsize=11, loc="left")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig("tone-detail.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    fig_timeline()
    fig_detail()
