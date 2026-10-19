"""
Stage 06 -- Publication figures (matplotlib / 2-D).

Figure 1  Experimental design and analysis pipeline
Figure 2  Trigger validation and data quality
Figure 3  Coregistration quality control
Figure 4  Sensor-level evoked responses
Figure 6  ROI source time courses
Figure 8  Cross-method agreement

Figures 5 and 7 (cortical surface renderings) are produced by s07_figures_3d.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import avm_config as cfg  # noqa: E402

plt = cfg.apply_rc()
import matplotlib.gridspec as gridspec  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

import mne  # noqa: E402

mne.set_log_level("ERROR")

PRE = cfg.DERIV_DIR / "preproc"
CO = cfg.DERIV_DIR / "coreg"
SRC_DIR = cfg.DERIV_DIR / "source"
CM = {c: v["color"] for c, v in cfg.CONDITIONS.items()}
MM = 1 / 25.4


def _save(fig, name):
    path = cfg.FIG_DIR / f"{name}.{cfg.FIG_FORMAT}"
    fig.savefig(path, dpi=cfg.DPI)
    fig.savefig(cfg.FIG_DIR / f"{name}.pdf")
    plt.close(fig)
    print(f"  wrote {path.name}")
    return path


def _panel(ax, letter, dx=-0.09, dy=1.06):
    ax.text(dx, dy, letter, transform=ax.transAxes, fontsize=10,
            fontweight="bold", va="top", ha="left")


# ==========================================================================
# Figure 1 -- design and pipeline
# ==========================================================================
def figure1():
    fig = plt.figure(figsize=(180 * MM, 105 * MM))
    gs = gridspec.GridSpec(2, 1, height_ratios=[1.0, 1.25], hspace=0.45,
                           figure=fig)

    # ---- A: trial timeline ----------------------------------------------
    ax = fig.add_subplot(gs[0])
    _panel(ax, "a", dx=-0.05)
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 1)
    ax.axis("off")

    seq = [("visual", 0.6), ("auditory", 3.2), ("motor", 5.9), ("visual", 8.6)]
    for cond, x0 in seq:
        col = CM[cond]
        ax.add_patch(FancyBboxPatch((x0, 0.42), 0.5, 0.30,
                                    boxstyle="round,pad=0.02,rounding_size=0.05",
                                    facecolor=col, edgecolor="none", alpha=0.85))
        ax.text(x0 + 0.25, 0.80, cond, ha="center", va="bottom", fontsize=7.5,
                color=col, fontweight="bold")
        ax.plot([x0, x0], [0.18, 0.42], color=col, lw=1.0)
        ax.text(x0 + 0.25, 0.30, "500 ms", ha="center", va="center", fontsize=6,
                color="white", fontweight="bold")

    for (c0, x0), (c1, x1) in zip(seq[:-1], seq[1:]):
        mid = (x0 + 0.5 + x1) / 2
        ax.annotate("", xy=(x1, 0.12), xytext=(x0 + 0.5, 0.12),
                    arrowprops=dict(arrowstyle="<->", lw=0.7, color="0.35"))
        ax.text(mid, 0.03, "ISI 2.0-2.5 s", ha="center", va="bottom",
                fontsize=6.2, color="0.35")

    ax.annotate("", xy=(11.4, 0.57), xytext=(10.0, 0.57),
                arrowprops=dict(arrowstyle="->", lw=0.9, color="0.2"))
    ax.text(11.45, 0.57, "time", ha="left", va="center", fontsize=7)
    ax.set_title("Randomised trial sequence: 50 trials per condition per run, "
                 "3 runs", fontsize=8.5, pad=2, loc="left")

    # ---- B: pipeline flow ------------------------------------------------
    ax = fig.add_subplot(gs[1])
    _panel(ax, "b", dx=-0.05)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4.4)
    ax.axis("off")

    boxes = [
        (0.15, 3.35, "KIT .con\n3 runs, 207 mag", "#e8eef6"),
        (0.15, 2.15, "MISC 224/225/226\npulse detection", "#e8eef6"),
        (0.15, 0.95, "Notch 50/100/150 Hz\nBand-pass 1-40 Hz", "#e8eef6"),
        (2.55, 3.35, "FastSCAN\n3398 head points", "#f2ece2"),
        (2.55, 2.15, "5 HPI coils\n(acq-1, acq-3)", "#f2ece2"),
        (2.55, 0.95, "ICA\nECG / ocular", "#e8eef6"),
        (4.95, 3.35, "fsaverage\n3-axis ICP scaling", "#f2ece2"),
        (4.95, 2.15, "ico-4 source space\nsingle-layer BEM", "#f2ece2"),
        (4.95, 0.95, "Epochs -0.3 to 0.8 s\nautoreject", "#e8eef6"),
        (7.35, 3.35, "Forward solution\n5124 x 207", "#f2ece2"),
        (7.35, 2.15, "dSPM / eLORETA\nLCMV", "#e6f0e8"),
        (7.35, 0.95, "Cluster permutation\nstatistics", "#e6f0e8"),
    ]
    w, h = 2.15, 0.78
    for x, y, txt, col in boxes:
        ax.add_patch(FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.08",
            facecolor=col, edgecolor="0.45", linewidth=0.7))
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=6.6)

    def arrow(p0, p1):
        ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=7,
                                     lw=0.7, color="0.4",
                                     shrinkA=0, shrinkB=0))

    arrow((1.23, 3.35), (1.23, 2.93))
    arrow((1.23, 2.15), (1.23, 1.73))
    arrow((2.30, 1.34), (2.55, 1.34))
    arrow((3.63, 3.35), (3.63, 2.93))
    arrow((4.70, 2.54), (4.95, 2.54))
    arrow((4.70, 1.34), (4.95, 1.34))
    arrow((6.03, 3.35), (6.03, 2.93))
    arrow((6.03, 2.54), (6.60, 2.54))
    ax.add_patch(FancyArrowPatch((6.03, 2.54), (7.35, 3.74), arrowstyle="-|>",
                                 mutation_scale=7, lw=0.7, color="0.4",
                                 connectionstyle="arc3,rad=0.0"))
    arrow((8.43, 3.35), (8.43, 2.93))
    arrow((8.43, 2.15), (8.43, 1.73))
    arrow((7.10, 1.34), (7.35, 1.34))

    ax.text(0.15, 4.25, "MEG signal", fontsize=7.2, fontweight="bold",
            color="#33506e")
    ax.text(2.55, 4.25, "Head geometry", fontsize=7.2, fontweight="bold",
            color="#7a6142")
    ax.text(7.35, 4.25, "Inference", fontsize=7.2, fontweight="bold",
            color="#3f6b48")

    _save(fig, "figure1_design_and_pipeline")


# ==========================================================================
# Figure 2 -- trigger validation
# ==========================================================================
def figure2():
    qc = cfg.load_json(cfg.DERIV_DIR / "events" / "trigger_qc.json")
    counts = pd.read_csv(cfg.RESULTS_DIR / "table_trigger_counts.csv")

    raw = mne.io.read_raw_kit(str(cfg.con_file("01")), preload=False, verbose=False)
    ev = mne.read_events(str(cfg.DERIV_DIR / "events" / "run-01_events.eve"))
    sf = raw.info["sfreq"]

    fig = plt.figure(figsize=(180 * MM, 108 * MM))
    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.55, wspace=0.35,
                           height_ratios=[1.0, 0.85])

    # A: raw trigger traces
    ax = fig.add_subplot(gs[0, :])
    _panel(ax, "a", dx=-0.045)
    t0, t1 = 20.0, 45.0
    sl = slice(int(t0 * sf), int(t1 * sf))
    tt = np.arange(sl.start, sl.stop) / sf
    for k, (cond, spec) in enumerate(cfg.CONDITIONS.items()):
        x = raw.get_data(picks=[spec["misc"]], start=sl.start, stop=sl.stop)[0]
        ax.plot(tt, x + k * 6.0, color=CM[cond], lw=0.7)
        ax.text(t0 - 0.35, k * 6.0 + 2.4, f"{spec['misc']}\n(KIT {spec['kit_channel']})",
                ha="right", va="center", fontsize=6.2, color=CM[cond])
        sel = ev[ev[:, 2] == spec["event_id"], 0] / sf
        sel = sel[(sel > t0) & (sel < t1)]
        ax.plot(sel, np.full(sel.size, k * 6.0 + 5.2), "v", ms=2.6,
                color=CM[cond], mec="none")
    ax.set_xlim(t0 - 1.6, t1)
    ax.set_xlabel("time (s)")
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_title("Analog trigger channels, run 01 (markers = detected onsets)",
                 fontsize=8.5, loc="left", pad=3)

    # B: pulse width
    ax = fig.add_subplot(gs[1, 0])
    _panel(ax, "b")
    widths = [q["channels"][c]["width_ms_mean"] for q in qc for c in cfg.CONDITIONS]
    ax.bar(range(len(widths)), widths, color=[CM[c] for _ in qc
                                              for c in cfg.CONDITIONS], width=0.72)
    ax.axhline(1000 / 120, ls="--", lw=0.8, color="0.25")
    ax.text(len(widths) - 0.4, 1000 / 120 + 0.12, "one frame\nat 120 Hz",
            fontsize=5.8, ha="right", va="bottom", color="0.25")
    ax.set_xticks(range(len(widths)))
    ax.set_xticklabels([f"{q['run']}\n{c[:3]}" for q in qc for c in cfg.CONDITIONS],
                       fontsize=5.6)
    ax.set_ylabel("pulse width (ms)")
    ax.set_ylim(0, 10.5)
    ax.set_title("Trigger pulse duration", fontsize=8, loc="left", pad=3)

    # C: inter-trial interval
    ax = fig.add_subplot(gs[1, 1])
    _panel(ax, "c")
    for cond, spec in cfg.CONDITIONS.items():
        alls = []
        for r in cfg.RUNS:
            e = mne.read_events(
                str(cfg.DERIV_DIR / "events" / f"run-{r}_events.eve"))
            s = np.sort(e[e[:, 2] == spec["event_id"], 0]) / sf
            alls.append(np.diff(s))
        d = np.concatenate(alls)
        d = d[d < 15]
        ax.hist(d, bins=np.arange(0, 15, 0.5), histtype="step", lw=1.0,
                color=CM[cond], label=cond)
    ax.set_xlabel("within-condition interval (s)")
    ax.set_ylabel("count")
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("Stimulus timing", fontsize=8, loc="left", pad=3)

    # D: trial counts
    ax = fig.add_subplot(gs[1, 2])
    _panel(ax, "d")
    piv = counts.pivot(index="run", columns="condition", values="n_detected")
    piv = piv[list(cfg.CONDITIONS)]
    x = np.arange(len(piv))
    wdt = 0.26
    for i, cond in enumerate(cfg.CONDITIONS):
        ax.bar(x + (i - 1) * wdt, piv[cond], wdt, color=CM[cond], label=cond)
    ax.axhline(50, ls="--", lw=0.8, color="0.25")
    ax.text(x[-1] + 0.42, 50.8, "design", fontsize=5.8, ha="right", color="0.25")
    ax.set_xticks(x)
    ax.set_xticklabels([f"run {r}" for r in piv.index])
    ax.set_ylabel("triggers detected")
    ax.set_ylim(0, 60)
    ax.set_title("Trials per run", fontsize=8, loc="left", pad=3)

    _save(fig, "figure2_trigger_validation")


# ==========================================================================
# Figure 3 -- coregistration QC
# ==========================================================================
def figure3():
    co = cfg.load_json(CO / "coreg_qc.json")
    dists = np.load(CO / "dig_mri_distances_mm.npy")
    dg = cfg.load_json(cfg.DERIV_DIR / "digitization" / "digitization_qc.json")

    # Read the digitization back from the epochs, i.e. in MNE head coordinates
    # (x right, y anterior, z superior), so that the axes mean something.
    info = mne.read_epochs(str(PRE / "task-avm_desc-clean_epo.fif"),
                           preload=False, verbose=False).info
    hsp = np.array([d["r"] for d in info["dig"] if d["kind"] == 4]) * 1000
    hpi = np.array([d["r"] for d in info["dig"] if d["kind"] == 2]) * 1000
    fid = np.array([d["r"] for d in info["dig"] if d["kind"] == 1]) * 1000

    fig = plt.figure(figsize=(180 * MM, 62 * MM))
    gs = gridspec.GridSpec(1, 4, figure=fig, wspace=0.42)

    for k, (i, j, xl, yl, ttl) in enumerate(
            [(0, 2, "left  <->  right (mm)", "inferior <-> superior (mm)",
              "front view"),
             (1, 2, "posterior <-> anterior (mm)", "inferior <-> superior (mm)",
              "side view")]):
        ax = fig.add_subplot(gs[0, k])
        if k == 0:
            _panel(ax, "a")
        ax.scatter(hsp[:, i], hsp[:, j], s=0.3, c="0.66", lw=0, rasterized=True,
                   label="head shape")
        ax.scatter(hpi[:, i], hpi[:, j], s=20, c="#d62728", marker="o",
                   edgecolors="k", linewidths=0.4, zorder=3, label="HPI coils")
        ax.scatter(fid[:, i], fid[:, j], s=26, c="#2c7fb8", marker="^",
                   edgecolors="k", linewidths=0.4, zorder=3, label="fiducials")
        ax.set_xlabel(xl, fontsize=6.2)
        ax.set_ylabel(yl, fontsize=6.2)
        ax.set_aspect("equal")
        ax.set_title(ttl, fontsize=7.5, pad=2)
        if k == 0:
            ax.legend(frameon=False, fontsize=5.6, loc="lower center",
                      handletextpad=0.2)

    # C: distance histogram
    ax = fig.add_subplot(gs[0, 2])
    _panel(ax, "b")
    ax.hist(dists, bins=40, color="#4a6fa5", alpha=0.85)
    ax.axvline(np.mean(dists), color="#d62728", lw=1.1)
    ax.text(np.mean(dists) + 0.25, ax.get_ylim()[1] * 0.92,
            f"mean {np.mean(dists):.2f} mm", fontsize=6.2, color="#d62728")
    ax.set_xlabel("digitizer to scalp distance (mm)")
    ax.set_ylabel("head-shape points")
    ax.set_title("Coregistration residual", fontsize=7.5, pad=2)

    # D: summary metrics
    ax = fig.add_subplot(gs[0, 3])
    _panel(ax, "c")
    ax.axis("off")
    sc = co["scale_factors"]
    rep = dg["marker_repeat_per_coil_mm"]
    ho = co.get("hair_offset", {})
    lines = [
        ("Anatomy", ""),
        ("template", "fsaverage"),
        ("scaling", str(co.get("scale_mode", "uniform"))),
        ("scale factor", f"{sc[0]:.3f}"),
        ("hair allowance", f"{co.get('grow_hair_mm', 0):.0f} mm"),
        ("Head shape", ""),
        ("digitized", f"{dg['n_headshape_points']}"),
        ("used in fit", f"{co['n_headshape_after']}"),
        ("omitted > 5 mm", f"{co['n_omitted']}"),
        ("Residual", ""),
        ("mean", f"{co['dig_mri_mean_mm']:.2f} mm"),
        ("median", f"{co['dig_mri_median_mm']:.2f} mm"),
        ("95th pct", f"{co['dig_mri_p95_mm']:.2f} mm"),
        ("Scalp offset", ""),
        ("over the face", f"{ho.get('face_median_mm', float('nan')):+.1f} mm"),
        ("over the vertex", f"{ho.get('top_median_mm', float('nan')):+.1f} mm"),
        ("HPI coils", ""),
        ("used", "acq-1, acq-3"),
        ("rejected", "acq-2"),
        ("repeatability", f"{np.mean(rep):.2f} mm"),
    ]
    y, dy = 1.02, 0.0485
    for key, val in lines:
        head = val == ""
        ax.text(-0.02 if head else 0.04, y, key, fontsize=5.9, va="top",
                ha="left", fontweight="bold" if head else "normal",
                color="0.1" if head else "0.35")
        if val:
            ax.text(1.02, y, val, fontsize=5.9, va="top", ha="right",
                    color="0.1")
        y -= dy * (1.25 if head else 1.0)
    ax.set_title("Quality metrics", fontsize=7.5, pad=2, loc="left")

    _save(fig, "figure3_coregistration")


# ==========================================================================
# Figure 4 -- sensor-level evoked responses
# ==========================================================================
def figure4():
    evokeds = {e.comment: e for e in
               mne.read_evokeds(str(PRE / "task-avm_desc-clean_ave.fif"),
                                verbose=False)}
    peaks = pd.read_csv(cfg.RESULTS_DIR / "table_sensor_peaks.csv") \
        .set_index("condition")

    fig = plt.figure(figsize=(180 * MM, 122 * MM))
    gs = gridspec.GridSpec(3, 4, figure=fig, hspace=0.55, wspace=0.30,
                           width_ratios=[1.55, 0.72, 0.72, 0.72])

    letters = "abc"
    for r, cond in enumerate(cfg.CONDITIONS):
        ev = evokeds[cond]
        lat = float(peaks.loc[cond, "gfp_peak_latency_ms"]) / 1000

        ax = fig.add_subplot(gs[r, 0])
        _panel(ax, letters[r], dx=-0.16)
        d = ev.data * 1e15
        ax.plot(ev.times * 1000, d.T, color="0.72", lw=0.25, rasterized=True)
        gfp = d.std(axis=0)
        ax.plot(ev.times * 1000, gfp, color=CM[cond], lw=1.5)
        ax.axvline(0, color="0.3", lw=0.6)
        ax.axvline(lat * 1000, color=CM[cond], ls="--", lw=0.9)
        ax.text(lat * 1000 + 8, ax.get_ylim()[1] * 0.86,
                f"{lat * 1000:.0f} ms", fontsize=6.4, color=CM[cond])
        ax.set_xlim(-200, 600)
        ax.set_ylabel("fT")
        if r == 2:
            ax.set_xlabel("time (ms)")
        ax.set_title(f"{cond}  (n = {ev.nave} trials)", fontsize=8,
                     loc="left", pad=3, color=CM[cond])

        times = [lat - 0.03, lat, lat + 0.05]
        vmax = np.abs(ev.copy().crop(times[0], times[-1]).data).max() * 1e15
        for c, tt in enumerate(times):
            axt = fig.add_subplot(gs[r, 1 + c])
            ev.plot_topomap(times=[tt], axes=axt, colorbar=False, show=False,
                            cmap="RdBu_r", contours=4, vlim=(-vmax, vmax),
                            sensors=False, res=96)
            axt.set_title(f"{tt * 1000:.0f} ms", fontsize=6.6, pad=1)

    _save(fig, "figure4_sensor_evoked")


# ==========================================================================
# Figure 6 -- ROI source time courses
# ==========================================================================
def figure6():
    z = np.load(SRC_DIR / "label_timecourses.npz", allow_pickle=True)
    lab_names = list(z["labels"])
    times = z["times"] * 1000

    peaks = pd.read_csv(cfg.RESULTS_DIR / "table_source_peaks.csv")
    anchors = peaks.groupby("condition")["sensor_peak_ms"].first()

    fig, axes = plt.subplots(3, 3, figsize=(180 * MM, 122 * MM), sharex=True)
    letters = "abc"
    tmask = (times >= -200) & (times <= 500)

    for r, cond in enumerate(cfg.CONDITIONS):
        rois = cfg.ROIS[cond]
        tc_all = {m: z[f"{cond}__{m}"] for m in ["dSPM", "eLORETA", "LCMV"]}
        for c, method in enumerate(["dSPM", "eLORETA", "LCMV"]):
            ax = axes[r, c]
            tc = tc_all[method]
            # One scale factor per panel, so relative amplitudes between
            # labels are preserved and weak labels are not noise-amplified.
            sel = [f"{roi}-{h}" for roi in rois for h in ("lh", "rh")
                   if f"{roi}-{h}" in lab_names]
            scale = max(np.abs(tc[lab_names.index(n)][tmask]).max()
                        for n in sel) or 1.0
            for n in sel:
                roi, hemi = n.rsplit("-", 1)
                y = tc[lab_names.index(n)][tmask] / scale
                ax.plot(times[tmask], y, "-" if hemi == "lh" else "--", lw=0.85,
                        label=f"{roi[:15]} {hemi}" if c == 0 else None)
            ax.axvline(0, color="0.35", lw=0.6)
            ax.axvline(anchors[cond], color=CM[cond], ls=":", lw=0.9)
            ax.axhline(0, color="0.88", lw=0.5)
            ax.set_xlim(-200, 500)
            ax.set_ylim(-1.1, 1.35)
            if r == 0:
                ax.set_title(method, fontsize=8.5, pad=4)
            if c == 0:
                ax.set_ylabel("normalised amplitude", fontsize=6.8)
                ax.text(-0.34, 0.5, cond, transform=ax.transAxes, rotation=90,
                        ha="center", va="center", fontsize=8.5, color=CM[cond],
                        fontweight="bold")
                _panel(ax, letters[r], dx=-0.24)
            if c == 2:
                ax.legend(frameon=False, fontsize=5.0, loc="upper left",
                          bbox_to_anchor=(1.01, 1.02), handlelength=1.4,
                          labelspacing=0.28, borderpad=0)
            if r == 2:
                ax.set_xlabel("time (ms)")
    for r, cond in enumerate(cfg.CONDITIONS):
        h, l = axes[r, 0].get_legend_handles_labels()
        axes[r, 2].legend(h, l, frameon=False, fontsize=5.0, loc="upper left",
                          bbox_to_anchor=(1.01, 1.02), handlelength=1.4,
                          labelspacing=0.28, borderpad=0)
    fig.suptitle("Source time courses in a priori regions of interest "
                 "(sign-flipped label average, one scale per panel; dotted "
                 "line = sensor peak)", fontsize=8, y=0.985)
    _save(fig, "figure6_roi_timecourses")


# ==========================================================================
# Figure 8 -- cross-method agreement
# ==========================================================================
def figure8():
    ag = pd.read_csv(cfg.RESULTS_DIR / "table_method_agreement.csv")
    pk = pd.read_csv(cfg.RESULTS_DIR / "table_source_peaks.csv")

    fig = plt.figure(figsize=(180 * MM, 62 * MM))
    gs = gridspec.GridSpec(1, 3, figure=fig, wspace=0.42,
                           width_ratios=[1.0, 1.0, 1.25])

    ax = fig.add_subplot(gs[0, 0])
    _panel(ax, "a")
    pairs = ag[["method_a", "method_b"]].drop_duplicates().values
    labels = [f"{a}\nvs {b}" for a, b in pairs]
    x = np.arange(len(pairs))
    wdt = 0.26
    for i, cond in enumerate(cfg.CONDITIONS):
        sub = ag[ag.condition == cond]
        vals = [float(sub[(sub.method_a == a) & (sub.method_b == b)]
                      ["distance_mm"].iloc[0]) for a, b in pairs]
        ax.bar(x + (i - 1) * wdt, vals, wdt, color=CM[cond], label=cond)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6)
    ax.set_ylabel("peak separation (mm)")
    ax.legend(frameon=False, fontsize=6)
    ax.set_title("Spatial agreement", fontsize=8, loc="left", pad=3)

    ax = fig.add_subplot(gs[0, 1])
    _panel(ax, "b")
    for i, cond in enumerate(cfg.CONDITIONS):
        sub = ag[ag.condition == cond]
        vals = [float(sub[(sub.method_a == a) & (sub.method_b == b)]
                      ["latency_difference_ms"].iloc[0]) for a, b in pairs]
        ax.bar(x + (i - 1) * wdt, vals, wdt, color=CM[cond])
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6)
    ax.set_ylabel("peak latency difference (ms)")
    ax.set_title("Temporal agreement", fontsize=8, loc="left", pad=3)

    ax = fig.add_subplot(gs[0, 2])
    _panel(ax, "c")
    ax.axis("off")
    tbl = pk[["condition", "method", "hemisphere", "label", "latency_ms"]].copy()
    tbl["label"] = tbl["label"].str.replace("-lh", "").str.replace("-rh", "")
    tbl["latency_ms"] = tbl["latency_ms"].round(0).astype(int)
    cell = tbl.values.tolist()
    t = ax.table(cellText=cell,
                 colLabels=["condition", "method", "hemi", "region", "ms"],
                 loc="center", cellLoc="left", colWidths=[.19, .18, .11, .38, .12])
    t.auto_set_font_size(False)
    t.set_fontsize(5.4)
    t.scale(1, 1.05)
    for (row, col), c in t.get_celld().items():
        c.set_linewidth(0.3)
        c.set_edgecolor("0.8")
        if row == 0:
            c.set_text_props(fontweight="bold")
            c.set_facecolor("0.93")
        elif col == 0 and row > 0:
            c.set_text_props(color=CM.get(cell[row - 1][0], "k"))
    ax.set_title("Peak locations by method", fontsize=8, loc="left", pad=8)

    _save(fig, "figure8_method_agreement")


# ==========================================================================
# Supplementary Figure 1 -- ICA components removed
# ==========================================================================
def figureS1():
    qc = cfg.load_json(PRE / "preproc_qc.json")
    raw = mne.io.read_raw_fif(str(PRE / "run-01_desc-clean_raw.fif"),
                              preload=False, verbose=False)
    fig, axes = plt.subplots(len(cfg.RUNS), 6, figsize=(180 * MM, 92 * MM))
    for r, run in enumerate(cfg.RUNS):
        ica = mne.preprocessing.read_ica(str(PRE / f"run-{run}_desc-ica_ica.fif"),
                                         verbose=False)
        rq = [q for q in qc["runs"] if q["run"] == run][0]
        exc = rq["ica_excluded"]
        for c in range(6):
            ax = axes[r, c]
            if c < len(exc):
                ica.plot_components(picks=[exc[c]], axes=ax, show=False,
                                    colorbar=False, title="", sensors=False,
                                    res=72)
                kind = []
                if exc[c] in rq["ica_ecg"]:
                    kind.append("cardiac")
                if exc[c] in rq["ica_eog"]:
                    kind.append("ocular")
                ax.set_title(f"IC{exc[c]}\n{'/'.join(kind)}", fontsize=6)
            else:
                ax.axis("off")
        axes[r, 0].set_ylabel(f"run {run}", fontsize=7)
        axes[r, 0].text(-0.42, 0.5,
                        f"run {run}\n{100 * rq['ica_variance_removed']:.0f}% var.",
                        transform=axes[r, 0].transAxes, rotation=90,
                        ha="center", va="center", fontsize=6.5)
    fig.suptitle("Independent components removed as cardiac or ocular artefact",
                 fontsize=8.5, y=0.99)
    _save(fig, "figureS1_ica_components")


# ==========================================================================
# Supplementary Figure 2 -- noise covariance and whitening
# ==========================================================================
def figureS2():
    cov = mne.read_cov(str(PRE / "task-avm_desc-baseline_cov.fif"), verbose=False)
    evokeds = {e.comment: e for e in
               mne.read_evokeds(str(PRE / "task-avm_desc-clean_ave.fif"),
                                verbose=False)}
    ev = evokeds["auditory"]
    f1 = cov.plot(ev.info, proj=False, show=False, show_svd=True)
    fig = f1[0] if isinstance(f1, (list, tuple)) else f1
    fig.set_size_inches(180 * MM, 62 * MM)
    _save(fig, "figureS2a_noise_covariance")

    fig2 = ev.plot_white(cov, time_unit="s", show=False, verbose=False)
    fig2.set_size_inches(150 * MM, 105 * MM)
    _save(fig2, "figureS2b_whitened_evoked")


# ==========================================================================
def main():
    cfg.banner("Generating 2-D figures")
    for fn in (figure1, figure2, figure3, figure4, figure6, figure8,
               figureS1, figureS2):
        try:
            fn()
        except Exception as exc:
            import traceback
            print(f"  {fn.__name__} FAILED: {exc}")
            traceback.print_exc()
    print("\nStage 06 complete.")


if __name__ == "__main__":
    main()
