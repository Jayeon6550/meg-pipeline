"""
Utilities for the empty-room data quality dashboard.

Responsibilities
----------------
* Authenticate to NYU Box with a single JWT settings JSON.
* Walk the BIDS empty-room dataset (sub-emptyroom/ses-*/meg) recursively and
  classify recordings by the BIDS acq entity (acq-kit -> .con, acq-opm -> .fif).
* Compute per recording and per sensor noise metrics with MNE.
* Render sensor-topography noise maps (static PNGs and an interactive hover
  version) and sensor-by-session heatmaps, plus the noise time-series figures
  consumed by the .rst pages.

The system layer is data driven from config.SYSTEMS, so KIT and OPM share the
same code path and differ only by reader and thresholds.
"""

import json
import logging
import os
import re
import sys
import traceback

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")  # headless backend for CI / RTD
import matplotlib.pyplot as plt

import mne
import plotly.graph_objects as go

from config import (
    BOX_CONFIG_ENV_VAR,
    BOX_CONFIG_LOCAL_FILE,
    BOX_EMPTYROOM_FOLDER_ID,
    BOX_PARENT_FOLDER_ID,
    BOX_EMPTYROOM_RELPATH,
    BIDS_SUBJECT,
    SYSTEMS,
    DOWNLOAD_LIMITS,
    FORCE_REPROCESS,
    SKIP_DERIVATIVES,
    LOCAL_DATA_DIR,
    STATIC_DASHBOARD_DIR,
    DATA_DASHBOARD_DIR,
    TMIN,
    TMAX,
    PSD_FMIN,
    PSD_FMAX,
    NOISE_FLOOR_BAND,
    LINE_FREQ,
    N_TOPOMAP_SESSIONS,
)

mne.set_log_level("ERROR")

GREEN = "\U0001F7E2"  # green circle
RED = "\U0001F534"    # red circle

# Columns of the per recording metrics CSV.
METRIC_COLUMNS = [
    "File Name",
    "Session",
    "Date",
    "Run",
    "Acq",
    "Proc",
    "System",
    "N Channels",
    "RMS Median (fT)",
    "RMS Max (fT)",
    "Noise Floor Median (fT/sqrtHz)",
    "Line Noise Median (fT)",
    "Average (fT)",
    "Variance",
    "Maximum (fT)",
    "Status",
    "Processing State",
    "Details",
]

PER_CHANNEL_COLUMNS = [
    "File Name",
    "Session",
    "Date",
    "System",
    "Channel",
    "RMS (fT)",
    "Noise Floor (fT/sqrtHz)",
    "Line Noise (fT)",
]


# ---------------------------------------------------------------------------
# Setup / logging
# ---------------------------------------------------------------------------
def setup_logging():
    logging.getLogger("boxsdk").setLevel(logging.WARNING)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.makedirs(LOCAL_DATA_DIR, exist_ok=True)
    os.makedirs(STATIC_DASHBOARD_DIR, exist_ok=True)
    os.makedirs(DATA_DASHBOARD_DIR, exist_ok=True)
    os.makedirs(os.path.join(STATIC_DASHBOARD_DIR, "topomaps"), exist_ok=True)


# ---------------------------------------------------------------------------
# Box authentication and navigation
# ---------------------------------------------------------------------------
def _load_box_settings():
    raw = os.environ.get(BOX_CONFIG_ENV_VAR)
    if raw:
        logging.info("Loading Box settings from environment variable %s", BOX_CONFIG_ENV_VAR)
        return json.loads(raw)
    if os.path.exists(BOX_CONFIG_LOCAL_FILE):
        logging.info("Loading Box settings from file %s", BOX_CONFIG_LOCAL_FILE)
        with open(BOX_CONFIG_LOCAL_FILE, "r", encoding="utf-8") as handle:
            return json.load(handle)
    return None


def authenticate_box():
    """Return an authenticated Box Client, or None if no credentials are found."""
    settings = _load_box_settings()
    if settings is None:
        logging.error(
            "No Box credentials. Set %s or provide %s.",
            BOX_CONFIG_ENV_VAR,
            BOX_CONFIG_LOCAL_FILE,
        )
        return None
    try:
        from boxsdk import Client, JWTAuth  # imported lazily; only needed for Box runs

        auth = JWTAuth.from_settings_dictionary(settings)
        client = Client(auth)
        user = client.user(user_id="me").get()
        logging.info("Authenticated to Box as %s (id %s)", user.name, user.id)
        return client
    except Exception as exc:  # noqa: BLE001
        logging.error("Box authentication failed: %s", exc)
        return None


def get_folder_id_by_path(client, start_id, relpath):
    """Walk a relative folder path (slash separated) from start_id."""
    folder_id = start_id
    for name in [p for p in relpath.split("/") if p]:
        found = None
        for item in client.folder(folder_id).get_items(
            limit=1000, fields=["id", "name", "type"]
        ):
            if item.type == "folder" and item.name == name:
                found = item.id
                break
        if found is None:
            raise ValueError(f'Folder "{name}" not found while walking "{relpath}".')
        folder_id = found
    return folder_id


def resolve_emptyroom_folder_id(client):
    """Resolve the Box folder ID of the dataset root (contains sub-emptyroom).

    Order: the explicit BOX_EMPTYROOM_FOLDER_ID env var wins; otherwise walk a
    list of candidate relative paths from BOX_PARENT_FOLDER_ID, because that
    secret has pointed at different levels of the tree over time (the MEG
    folder, or the Data folder directly); finally, accept the parent itself if
    it already contains the BIDS subject folders.
    """
    if BOX_EMPTYROOM_FOLDER_ID:
        logging.info("Using BOX_EMPTYROOM_FOLDER_ID=%s", BOX_EMPTYROOM_FOLDER_ID)
        return BOX_EMPTYROOM_FOLDER_ID

    candidates = [BOX_EMPTYROOM_RELPATH, "empty-room", "MEG/Data/empty-room"]
    seen = set()
    for relpath in [c for c in candidates if c and not (c in seen or seen.add(c))]:
        try:
            folder_id = get_folder_id_by_path(client, BOX_PARENT_FOLDER_ID, relpath)
            logging.info(
                "Resolved empty-room folder %s from parent %s via '%s'",
                folder_id, BOX_PARENT_FOLDER_ID, relpath,
            )
            return folder_id
        except ValueError:
            logging.info(
                "Parent %s has no '%s'; trying next candidate.",
                BOX_PARENT_FOLDER_ID, relpath,
            )

    # Maybe the parent IS the empty-room root already.
    for item in client.folder(BOX_PARENT_FOLDER_ID).get_items(
        limit=1000, fields=["id", "name", "type"]
    ):
        if item.type == "folder" and item.name.startswith("sub-"):
            logging.info(
                "Parent %s already contains BIDS subject folders; using it directly.",
                BOX_PARENT_FOLDER_ID,
            )
            return BOX_PARENT_FOLDER_ID

    raise ValueError(
        "Could not locate the empty-room folder from parent "
        f"{BOX_PARENT_FOLDER_ID}: tried {candidates} and the parent itself. "
        "Set the BOX_EMPTYROOM_FOLDER_ID secret to the folder ID shown in the "
        "Box web URL of MEG/Data/empty-room."
    )


# ---------------------------------------------------------------------------
# BIDS file name parsing
# ---------------------------------------------------------------------------
_BIDS_RE = re.compile(
    r"sub-(?P<sub>[^_]+)_ses-(?P<ses>[^_]+)"
    r"(?:_task-(?P<task>[^_]+))?"
    r"(?:_acq-(?P<acq>[^_]+))?"
    r"(?:_run-(?P<run>[^_]+))?"
    r"(?:_proc-(?P<proc>[^_]+))?"
    r"_(?P<suffix>[a-zA-Z0-9]+)\.(?P<ext>[a-zA-Z.]+)$"
)


def parse_bids_filename(name):
    match = _BIDS_RE.match(name)
    if not match:
        return None
    return match.groupdict()


def session_to_date(ses):
    """Convert a ses label like 20240701 into an ISO date string."""
    if ses and len(ses) >= 8 and ses[:8].isdigit():
        return f"{ses[:4]}-{ses[4:6]}-{ses[6:8]}"
    return ses


# ---------------------------------------------------------------------------
# Recursive listing of empty-room recordings on Box
# ---------------------------------------------------------------------------
def list_emptyroom_files(client, system_key):
    """Return a list of dicts describing every recording for one system.

    Each dict has: id, name, ses, run, acq, proc, date, bids (parsed dict).
    """
    cfg = SYSTEMS[system_key]
    root_id = resolve_emptyroom_folder_id(client)

    # Locate the BIDS subject folder.
    subject_id = None
    for item in client.folder(root_id).get_items(limit=1000, fields=["id", "name", "type"]):
        if item.type == "folder" and item.name == BIDS_SUBJECT:
            subject_id = item.id
            break
    if subject_id is None:
        raise ValueError(f'"{BIDS_SUBJECT}" folder not found in empty-room root.')

    files = []
    # ses-* folders
    for ses_item in client.folder(subject_id).get_items(limit=10000, fields=["id", "name", "type"]):
        if ses_item.type != "folder" or not ses_item.name.startswith("ses-"):
            continue
        # meg/ subfolder
        for sub_item in client.folder(ses_item.id).get_items(limit=10000, fields=["id", "name", "type"]):
            if sub_item.type != "folder" or sub_item.name != "meg":
                continue
            for f in client.folder(sub_item.id).get_items(
                limit=10000, fields=["id", "name", "type", "content_modified_at"]
            ):
                if f.type != "file" or not f.name.endswith(cfg["extension"]):
                    continue
                bids = parse_bids_filename(f.name)
                if not bids or bids.get("acq") != cfg["acq"]:
                    continue
                if SKIP_DERIVATIVES and bids.get("proc"):
                    continue
                files.append(
                    {
                        "id": f.id,
                        "name": f.name,
                        "ses": bids.get("ses"),
                        "run": bids.get("run"),
                        "acq": bids.get("acq"),
                        "proc": bids.get("proc"),
                        "date": session_to_date(bids.get("ses")),
                        "modified_at": getattr(f, "content_modified_at", None),
                    }
                )
    files.sort(key=lambda d: (d["ses"] or "", d["run"] or ""))
    logging.info("Found %d %s recordings on Box.", len(files), cfg["label"])
    return files


def download_file(client, file_id, dest_path):
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with open(dest_path, "wb") as handle:
        client.file(file_id).download_to(handle)
    logging.info("Downloaded %s", os.path.basename(dest_path))


# ---------------------------------------------------------------------------
# MEG reading and metric computation
# ---------------------------------------------------------------------------
def read_raw(file_path, system_key):
    if system_key == "kit":
        raw = mne.io.read_raw_kit(file_path, preload=False, verbose="ERROR")
    else:
        raw = mne.io.read_raw_fif(file_path, preload=False, verbose="ERROR")
    try:
        raw.pick("meg")
    except ValueError:
        # OPM fif may not tag channels as meg; fall back to L*/R* names.
        sel = [ch for ch in raw.ch_names if ch.startswith(("L", "R"))]
        if sel:
            raw.pick(sel)
    return raw


def crop_window(raw):
    dur = raw.times[-1]
    if dur > TMIN + 1.0:
        raw.crop(TMIN, min(TMAX, dur))
    raw.load_data(verbose="ERROR")
    return raw


def remove_zero_channels(raw):
    data = raw.get_data()
    nonzero = np.any(data != 0, axis=1)
    keep = [raw.ch_names[i] for i in range(len(nonzero)) if nonzero[i]]
    if keep and len(keep) < len(raw.ch_names):
        raw.pick(keep)
    return raw


def compute_metrics(file_path, system_key, meta):
    """Compute per recording summary metrics and a per channel DataFrame."""
    raw = read_raw(file_path, system_key)
    raw = crop_window(raw)
    raw = remove_zero_channels(raw)

    data = raw.get_data()  # (n_channels, n_times), tesla
    n_ch = data.shape[0]

    # Per channel RMS in femtotesla.
    rms = np.sqrt(np.mean(data ** 2, axis=1)) * 1e15

    # PSD based metrics.
    psd = raw.compute_psd(
        method="welch", fmin=PSD_FMIN, fmax=min(PSD_FMAX, raw.info["sfreq"] / 2 - 1),
        verbose="ERROR",
    )
    psd_data, freqs = psd.get_data(return_freqs=True)  # (n_channels, n_freqs), T^2/Hz
    band = (freqs >= NOISE_FLOOR_BAND[0]) & (freqs <= NOISE_FLOOR_BAND[1])
    if band.any():
        noise_floor = np.sqrt(np.median(psd_data[:, band], axis=1)) * 1e15  # fT/sqrtHz
    else:
        noise_floor = np.full(n_ch, np.nan)
    line_idx = int(np.argmin(np.abs(freqs - LINE_FREQ)))
    line_noise = np.sqrt(psd_data[:, line_idx]) * 1e15  # fT/sqrtHz at line freq

    # Median amplitude spectrum across channels (fT/sqrtHz) for the PSD figure.
    median_amp = np.sqrt(np.median(psd_data, axis=0)) * 1e15
    psd_spectrum = (freqs, median_amp)

    summary = {
        "N Channels": n_ch,
        "RMS Median (fT)": float(np.median(rms)),
        "RMS Max (fT)": float(np.max(rms)),
        "Noise Floor Median (fT/sqrtHz)": float(np.nanmedian(noise_floor)),
        "Line Noise Median (fT)": float(np.median(line_noise)),
        "Average (fT)": float(np.mean(data) * 1e15),
        "Variance": float(np.var(data)),
        "Maximum (fT)": float(np.max(data) * 1e15),
    }

    per_channel = pd.DataFrame(
        {
            "File Name": meta["name"],
            "Session": meta["ses"],
            "Date": meta["date"],
            "System": SYSTEMS[system_key]["label"],
            "Channel": raw.ch_names,
            "RMS (fT)": rms,
            "Noise Floor (fT/sqrtHz)": noise_floor,
            "Line Noise (fT)": line_noise,
        }
    )

    # Render the sensor-topography map for this recording immediately, while the
    # sensor positions are available, and store the 2D layout so interactive
    # topomaps can be rebuilt later without the raw files.
    _dump_sensor_positions(raw, system_key)
    topo_rel = render_topomap(raw, rms, system_key, meta)

    return summary, per_channel, topo_rel, psd_spectrum


def status_from_metrics(system_key, summary):
    cfg = SYSTEMS[system_key]
    ok = (
        summary["Noise Floor Median (fT/sqrtHz)"] <= cfg["noise_floor_threshold"]
        and summary["RMS Median (fT)"] <= cfg["rms_threshold"]
    )
    return f"{GREEN} Within thresholds" if ok else f"{RED} Above thresholds"


# ---------------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------------
def render_topomap(raw, rms, system_key, meta):
    """Save a sensor-topography PNG of per channel RMS. Returns relative path."""
    cfg = SYSTEMS[system_key]
    fname = os.path.splitext(meta["name"])[0] + ".png"
    out_dir = os.path.join(STATIC_DASHBOARD_DIR, "topomaps")
    out_path = os.path.join(out_dir, fname)
    try:
        fig, ax = plt.subplots(figsize=(4, 4))
        im, _ = mne.viz.plot_topomap(
            rms, raw.info, axes=ax, show=False, cmap="viridis", contours=4
        )
        fig.colorbar(im, ax=ax, label="RMS (fT)", shrink=0.7)
        ax.set_title(f"{cfg['label']} {meta['date']} run-{meta['run']}", fontsize=9)
        fig.savefig(out_path, dpi=130, bbox_inches="tight")
        plt.close(fig)
        return os.path.join("topomaps", fname)
    except Exception as exc:  # noqa: BLE001
        logging.warning("Topomap failed for %s: %s", meta["name"], exc)
        plt.close("all")
        return ""


def build_recent_topomap_grid(system_key, metrics_df):
    """Composite the most recent topomap PNGs into one stable-named figure.

    The per recording PNGs already carry their own title and colorbar, so the
    grid only tiles them: no extra titles (they used to duplicate and collide)
    and no tight-bbox cropping. Topomap paths recorded on Windows contain
    backslashes; they are normalised so the grid also builds on Linux CI.
    """
    df = metrics_df[metrics_df["Processing State"] == "PROCESSED"].copy()
    if df.empty:
        return
    df = df.sort_values(["Date", "Run"]).tail(N_TOPOMAP_SESSIONS)
    pngs = []
    for _, row in df.iterrows():
        rel = str(row.get("Topomap", "") or "").replace("\\", "/")
        path = os.path.join(STATIC_DASHBOARD_DIR, *rel.split("/")) if rel else ""
        if rel and os.path.exists(path):
            pngs.append(path)
    if not pngs:
        logging.warning("No topomap PNGs found for %s; grid not rebuilt.", system_key)
        return
    n = len(pngs)
    cols = min(3, n)
    rows = int(np.ceil(n / cols))
    first = plt.imread(pngs[0])
    aspect = first.shape[0] / first.shape[1]  # height / width
    cell_w = 4.6
    fig, axes = plt.subplots(
        rows, cols,
        figsize=(cell_w * cols, cell_w * aspect * rows),
        constrained_layout=True,
    )
    axes = np.atleast_1d(axes).ravel()
    for ax in axes:
        ax.axis("off")
    for ax, path in zip(axes, pngs):
        ax.imshow(plt.imread(path))
    out_path = os.path.join(STATIC_DASHBOARD_DIR, f"{system_key}_topomap_recent.png")
    fig.savefig(out_path, dpi=100, facecolor="white")
    plt.close(fig)
    logging.info("Wrote %s", out_path)


# ---------------------------------------------------------------------------
# Interactive (hoverable) sensor topomap
# ---------------------------------------------------------------------------
def _positions_csv_path(system_key):
    return os.path.join(DATA_DASHBOARD_DIR, f"{system_key}-sensor-positions.csv")


def _dump_sensor_positions(raw, system_key):
    """Persist the 2D sensor layout (Channel, x, y) next to the metrics CSVs.

    Written on every processed recording so regeneration-only CI runs (which
    have no raw files) can still rebuild the interactive topomap.
    """
    try:
        lay = mne.channels.find_layout(raw.info)
        centres = lay.pos[:, :2] + lay.pos[:, 2:4] / 2.0
        pd.DataFrame(
            {"Channel": lay.names, "x": centres[:, 0], "y": centres[:, 1]}
        ).to_csv(_positions_csv_path(system_key), index=False)
    except Exception as exc:  # noqa: BLE001
        logging.warning("Could not store sensor positions for %s: %s", system_key, exc)


def _load_sensor_positions(system_key):
    """Sensor positions DataFrame (Channel, x, y), or None if unavailable.

    Prefers the committed positions CSV written during processing; for KIT it
    falls back to MNE's builtin KIT-AD layout, whose 208 channel names match
    the per channel CSV ("MEG 001" ... "MEG 208").
    """
    path = _positions_csv_path(system_key)
    if os.path.exists(path):
        df = pd.read_csv(path)
        if {"Channel", "x", "y"}.issubset(df.columns) and not df.empty:
            return df
    if system_key == "kit":
        lay = mne.channels.read_layout("KIT-AD")
        centres = lay.pos[:, :2] + lay.pos[:, 2:4] / 2.0
        return pd.DataFrame(
            {"Channel": lay.names, "x": centres[:, 0], "y": centres[:, 1]}
        )
    return None


def build_interactive_topomap(system_key):
    """Hoverable sensor-noise topomap with a session dropdown (plotly HTML).

    Built entirely from the committed per channel CSV plus stored sensor
    positions, so it refreshes even on runs that download nothing new.
    Hovering a sensor dot shows the sensor name with its RMS, noise floor and
    line noise; the dropdown switches between the recent recordings.
    """
    from scipy.interpolate import CloughTocher2DInterpolator

    cfg = SYSTEMS[system_key]
    per_channel = load_per_channel_csv(system_key)
    if per_channel.empty:
        return
    positions = _load_sensor_positions(system_key)
    if positions is None:
        logging.info(
            "No sensor positions stored for %s yet; the interactive topomap "
            "will appear after the next recording is processed.", cfg["label"],
        )
        return

    # Normalise sensor coordinates to a centred cloud of unit radius.
    px = positions["x"].to_numpy(dtype=float)
    py = positions["y"].to_numpy(dtype=float)
    px = px - px.mean()
    py = py - py.mean()
    scale = float(np.max(np.hypot(px, py))) or 1.0
    pos = pd.DataFrame(
        {"Channel": positions["Channel"], "x": px / scale, "y": py / scale}
    )

    # Most recent recordings, newest first (same count as the static grid).
    recs = per_channel[["File Name", "Date"]].drop_duplicates()

    def _run_of(name):
        bids = parse_bids_filename(str(name))
        return (bids or {}).get("run") or ""

    recs = recs.assign(Run=recs["File Name"].map(_run_of))
    recs = recs.sort_values(["Date", "Run"]).tail(N_TOPOMAP_SESSIONS).iloc[::-1]

    grid = np.linspace(-1.08, 1.08, 101)
    gx, gy = np.meshgrid(grid, grid)

    sessions = []  # (label, contour_z, zmax, scatter DataFrame)
    for rec in recs.itertuples(index=False):
        sel = per_channel[per_channel["File Name"] == rec[0]]
        merged = pos.merge(sel, on="Channel", how="inner")
        if len(merged) < 4:
            continue
        vals = merged["RMS (fT)"].to_numpy(dtype=float)
        interp = CloughTocher2DInterpolator(
            np.column_stack([merged["x"].to_numpy(), merged["y"].to_numpy()]), vals
        )
        z = interp(gx, gy)
        label = f"{rec[1]} run-{rec[2] or '?'}"
        sessions.append((label, z, float(np.nanmax(vals)), merged))
    if not sessions:
        logging.warning("No per channel data for the %s interactive topomap.", cfg["label"])
        return

    fig = go.Figure()
    for i, (label, z, zmax, merged) in enumerate(sessions):
        visible = i == 0
        fig.add_trace(
            go.Contour(
                x=grid, y=grid, z=z,
                colorscale="Viridis",
                zmin=0.0, zmax=zmax,
                contours=dict(coloring="heatmap"),
                line=dict(width=0.5, color="rgba(0,0,0,0.25)"),
                ncontours=12,
                colorbar=dict(title="RMS (fT)", thickness=14, len=0.8),
                hoverinfo="skip",
                connectgaps=False,
                visible=visible,
                name=label,
            )
        )
        custom = np.column_stack(
            [
                merged["Channel"].astype(str),
                [f"{v:.1f}" for v in merged["RMS (fT)"]],
                [f"{v:.2f}" for v in merged["Noise Floor (fT/sqrtHz)"]],
                [f"{v:.1f}" for v in merged["Line Noise (fT)"]],
            ]
        )
        fig.add_trace(
            go.Scatter(
                x=merged["x"], y=merged["y"], mode="markers",
                marker=dict(
                    size=7, color="rgba(255,255,255,0.85)",
                    line=dict(color="#111111", width=1),
                ),
                customdata=custom,
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "RMS %{customdata[1]} fT<br>"
                    "Noise floor %{customdata[2]} fT/sqrtHz<br>"
                    "Line noise %{customdata[3]} fT<extra></extra>"
                ),
                visible=visible,
                showlegend=False,
                name=label,
            )
        )

    buttons = []
    for i, (label, _, _, _) in enumerate(sessions):
        mask = [j // 2 == i for j in range(2 * len(sessions))]
        buttons.append(
            dict(
                label=label, method="update",
                args=[{"visible": mask},
                      {"title.text": f"{cfg['label']} sensor RMS - {label}"}],
            )
        )

    fig.update_layout(
        title=dict(
            text=f"{cfg['label']} sensor RMS - {sessions[0][0]}",
            x=0.5, xanchor="center",
        ),
        xaxis=dict(visible=False, range=[-1.18, 1.18]),
        yaxis=dict(visible=False, range=[-1.18, 1.18], scaleanchor="x", scaleratio=1),
        height=560,
        margin=dict(l=10, r=10, t=80, b=10),
        plot_bgcolor="white",
        paper_bgcolor="white",
        updatemenus=[
            dict(
                buttons=buttons, direction="down",
                x=0.0, xanchor="left", y=1.18, yanchor="top",
            )
        ],
        shapes=[
            dict(
                type="circle", x0=-0.72, y0=-0.72, x1=0.72, y1=0.72,
                line=dict(color="#333333", width=1.5),
            ),
            dict(
                type="path", path="M -0.09,0.715 L 0,0.83 L 0.09,0.715",
                line=dict(color="#333333", width=1.5),
            ),
        ],
    )
    out_path = os.path.join(
        STATIC_DASHBOARD_DIR, f"{system_key}_topomap_interactive.html"
    )
    # A fixed div_id keeps the file byte-identical between runs with unchanged
    # data, so the daily CI commit does not rewrite it needlessly.
    fig.write_html(out_path, include_plotlyjs="cdn",
                   div_id=f"{system_key}-topomap-interactive")
    logging.info("Wrote %s", out_path)


def build_sensor_session_heatmap(system_key):
    """Interactive sensor-by-session noise heatmap from the per channel CSV."""
    cfg = SYSTEMS[system_key]
    csv_path = cfg["per_channel_csv"]
    if not os.path.exists(csv_path):
        return
    df = pd.read_csv(csv_path)
    if df.empty:
        return
    # Average across runs within a session.
    pivot = df.pivot_table(
        index="Channel", columns="Date", values="RMS (fT)", aggfunc="mean"
    )
    # Keep channel order stable (natural sort by trailing number when present).
    def chan_key(name):
        m = re.search(r"(\d+)", str(name))
        return (re.sub(r"\d+", "", str(name)), int(m.group(1)) if m else 0)

    pivot = pivot.reindex(sorted(pivot.index, key=chan_key))

    fig = go.Figure(
        go.Heatmap(
            z=pivot.values,
            x=[str(c) for c in pivot.columns],
            y=[str(i) for i in pivot.index],
            colorscale="Viridis",
            colorbar=dict(title="RMS (fT)"),
            hovertemplate="Session %{x}<br>%{y}<br>RMS %{z:.1f} fT<extra></extra>",
        )
    )
    fig.update_layout(
        title=f"{cfg['label']} empty-room noise per sensor across sessions",
        xaxis_title="Session",
        yaxis_title="Sensor",
        height=800,
    )
    out_path = os.path.join(STATIC_DASHBOARD_DIR, f"{system_key}_sensor_heatmap.html")
    fig.write_html(out_path, include_plotlyjs="cdn",
                   div_id=f"{system_key}-sensor-heatmap")
    logging.info("Wrote %s", out_path)


def build_psd_plot(system_key, freqs, median_amp, label):
    """Median amplitude spectrum of the most recent recording (fT/sqrtHz)."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=freqs, y=median_amp, mode="lines", line=dict(color="#561A70"),
                   name="median across sensors")
    )
    fig.update_layout(
        title=f"{SYSTEMS[system_key]['label']} amplitude spectrum (most recent session: {label})",
        xaxis_title="Frequency (Hz)",
        yaxis_title="Amplitude (fT/sqrtHz)",
        yaxis_type="log",
    )
    out_path = os.path.join(STATIC_DASHBOARD_DIR, f"{system_key}_fft_plot.html")
    fig.write_html(out_path, include_plotlyjs="cdn",
                   div_id=f"{system_key}-fft-plot")
    logging.info("Wrote %s", out_path)


def _scatter_over_time(df, column, title, ytitle, out_name, color):
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["Date"],
            y=df[column],
            mode="markers",
            marker=dict(color=color, size=9),
            text=df["File Name"],
            name=column,
        )
    )
    fig.update_layout(title=title, xaxis_title="Session", yaxis_title=ytitle)
    out_path = os.path.join(STATIC_DASHBOARD_DIR, out_name)
    fig.write_html(out_path, include_plotlyjs="cdn",
                   div_id=os.path.splitext(out_name)[0])
    logging.info("Wrote %s", out_path)


def build_timeseries_plots(system_key, metrics_df):
    df = metrics_df[metrics_df["Processing State"] == "PROCESSED"].copy()
    if df.empty:
        return
    df = df.sort_values("Date")
    p = system_key
    # New metric figures.
    _scatter_over_time(df, "RMS Median (fT)", f"{SYSTEMS[p]['label']} median sensor RMS over time",
                       "RMS median (fT)", f"{p}_rms_plot.html", "#561A70")
    _scatter_over_time(df, "Noise Floor Median (fT/sqrtHz)",
                       f"{SYSTEMS[p]['label']} median noise floor over time",
                       "Noise floor (fT/sqrtHz)", f"{p}_noisefloor_plot.html", "#1f77b4")
    _scatter_over_time(df, "Line Noise Median (fT)",
                       f"{SYSTEMS[p]['label']} {int(LINE_FREQ)} Hz line noise over time",
                       "Line noise (fT)", f"{p}_linenoise_plot.html", "#d62728")
    # Backward compatible figure names used by existing .rst pages.
    _scatter_over_time(df, "Average (fT)", f"{SYSTEMS[p]['label']} average over time",
                       "Average (fT)", f"{p}_average_plot.html", "#1f77b4")
    _scatter_over_time(df, "Variance", f"{SYSTEMS[p]['label']} variance over time",
                       "Variance", f"{p}_variance_plot.html", "grey")
    _scatter_over_time(df, "Maximum (fT)", f"{SYSTEMS[p]['label']} maximum over time",
                       "Maximum (fT)", f"{p}_max_plot.html", "#1f77b4")


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------
def load_metrics_csv(system_key):
    path = SYSTEMS[system_key]["metrics_csv"]
    if os.path.exists(path):
        df = pd.read_csv(path).dropna(how="all")
        for col in METRIC_COLUMNS + ["Topomap"]:
            if col not in df.columns:
                df[col] = pd.NA
        return df
    return pd.DataFrame(columns=METRIC_COLUMNS + ["Topomap"])


def load_per_channel_csv(system_key):
    path = SYSTEMS[system_key]["per_channel_csv"]
    if os.path.exists(path):
        return pd.read_csv(path)
    return pd.DataFrame(columns=PER_CHANNEL_COLUMNS)


def save_metrics_csv(system_key, df):
    df.to_csv(SYSTEMS[system_key]["metrics_csv"], index=False)


# Human readable subset of columns rendered as a table in the .rst pages.
DISPLAY_COLUMNS = [
    "Date",
    "Run",
    "Status",
    "RMS Median (fT)",
    "Noise Floor Median (fT/sqrtHz)",
    "Line Noise Median (fT)",
    "N Channels",
    "Details",
]

# Rows of the always-visible "most recent recordings" table; the complete
# history is rendered in a collapsed dropdown below it.
RECENT_DISPLAY_ROWS = 8


def save_display_csv(system_key, df):
    """Write the tables for the documentation csv-table directives.

    Two files: the full history (…-display.csv, shown collapsed on the page)
    and its first RECENT_DISPLAY_ROWS rows (…-recent.csv, always visible).
    """
    if df.empty:
        return
    disp = df[df["Processing State"] == "PROCESSED"].copy()
    if disp.empty:
        return
    for col in ["RMS Median (fT)", "Noise Floor Median (fT/sqrtHz)", "Line Noise Median (fT)"]:
        disp[col] = pd.to_numeric(disp[col], errors="coerce").round(1)
    disp = disp[[c for c in DISPLAY_COLUMNS if c in disp.columns]]
    # Newest first; mergesort keeps the order deterministic between runs.
    disp = disp.sort_values(["Date", "Run"], ascending=False, kind="mergesort")
    # The placeholder text adds noise to every row; show it as an empty cell.
    if "Details" in disp.columns:
        disp["Details"] = disp["Details"].replace("Nothing added yet", "")
    out_path = os.path.join(
        DATA_DASHBOARD_DIR, f"{system_key}-empty-room-metrics-display.csv"
    )
    disp.to_csv(out_path, index=False)
    logging.info("Wrote %s", out_path)
    recent_path = os.path.join(
        DATA_DASHBOARD_DIR, f"{system_key}-empty-room-metrics-recent.csv"
    )
    disp.head(RECENT_DISPLAY_ROWS).to_csv(recent_path, index=False)
    logging.info("Wrote %s", recent_path)


def save_per_channel_csv(system_key, df):
    df.to_csv(SYSTEMS[system_key]["per_channel_csv"], index=False)


# ---------------------------------------------------------------------------
# Orchestration for one system
# ---------------------------------------------------------------------------
def process_system(client, system_key, local_only_dir=None):
    """Download (or read locally), compute metrics and regenerate figures."""
    cfg = SYSTEMS[system_key]
    metrics_df = load_metrics_csv(system_key)
    per_channel_df = load_per_channel_csv(system_key)
    processed_names = set(
        metrics_df.loc[metrics_df["Processing State"] == "PROCESSED", "File Name"]
    )

    if local_only_dir:
        recordings = _scan_local_dir(local_only_dir, system_key)
    else:
        recordings = list_emptyroom_files(client, system_key)

    limit = DOWNLOAD_LIMITS.get(system_key)
    count = 0
    newest = None  # (date, freqs, median_amp, label) for the PSD figure
    for rec in recordings:
        if rec["name"] in processed_names and not FORCE_REPROCESS:
            logging.info("Already processed: %s", rec["name"])
            continue
        if limit is not None and count >= limit:
            logging.info("Download limit reached for %s.", cfg["label"])
            break

        # Obtain a local path.
        if local_only_dir:
            local_path = rec["local_path"]
        else:
            local_path = os.path.join(
                LOCAL_DATA_DIR, system_key, f"ses-{rec['ses']}", rec["name"]
            )
            if not os.path.exists(local_path):
                try:
                    download_file(client, rec["id"], local_path)
                except Exception as exc:  # noqa: BLE001
                    logging.error("Download failed for %s: %s", rec["name"], exc)
                    continue

        try:
            summary, per_channel, topo_rel, psd_spectrum = compute_metrics(
                local_path, system_key, rec
            )
        except Exception as exc:  # noqa: BLE001
            logging.error("Metric computation failed for %s: %s", rec["name"], exc)
            logging.error(traceback.format_exc())
            continue

        label = f"{rec['date']} run-{rec['run']}"
        if newest is None or (rec["date"] or "") >= newest[0]:
            newest = (rec["date"] or "", psd_spectrum[0], psd_spectrum[1], label)

        row = {
            "File Name": rec["name"],
            "Session": rec["ses"],
            "Date": rec["date"],
            "Run": rec["run"],
            "Acq": rec["acq"],
            "Proc": rec["proc"],
            "System": cfg["label"],
            "Status": status_from_metrics(system_key, summary),
            "Processing State": "PROCESSED",
            "Details": "Nothing added yet",
            "Topomap": topo_rel,
        }
        row.update(summary)

        # Update metrics CSV (replace any existing row for this file).
        metrics_df = metrics_df[metrics_df["File Name"] != rec["name"]]
        new_row = pd.DataFrame([row])
        metrics_df = new_row if metrics_df.empty else pd.concat(
            [metrics_df, new_row], ignore_index=True
        )
        save_metrics_csv(system_key, metrics_df)

        # Update per-channel CSV.
        per_channel_df = per_channel_df[per_channel_df["File Name"] != rec["name"]]
        per_channel_df = per_channel if per_channel_df.empty else pd.concat(
            [per_channel_df, per_channel], ignore_index=True
        )
        save_per_channel_csv(system_key, per_channel_df)

        count += 1
        logging.info("Processed %s (%s)", rec["name"], row["Status"])

    # Regenerate all figures and the display table from the accumulated CSVs.
    metrics_df = load_metrics_csv(system_key)
    build_timeseries_plots(system_key, metrics_df)
    build_sensor_session_heatmap(system_key)
    build_recent_topomap_grid(system_key, metrics_df)
    build_interactive_topomap(system_key)
    if newest is not None:
        build_psd_plot(system_key, newest[1], newest[2], newest[3])
    save_display_csv(system_key, metrics_df)
    return metrics_df


def _scan_local_dir(base_dir, system_key):
    """Build a recordings list from a local BIDS tree (used for testing)."""
    cfg = SYSTEMS[system_key]
    recordings = []
    for root, _, files in os.walk(base_dir):
        for name in files:
            if not name.endswith(cfg["extension"]):
                continue
            bids = parse_bids_filename(name)
            if not bids or bids.get("acq") != cfg["acq"]:
                continue
            if SKIP_DERIVATIVES and bids.get("proc"):
                continue
            recordings.append(
                {
                    "id": None,
                    "name": name,
                    "ses": bids.get("ses"),
                    "run": bids.get("run"),
                    "acq": bids.get("acq"),
                    "proc": bids.get("proc"),
                    "date": session_to_date(bids.get("ses")),
                    "local_path": os.path.join(root, name),
                }
            )
    recordings.sort(key=lambda d: (d["ses"] or "", d["run"] or ""))
    return recordings
