"""
Generate the MEG system status dashboards (KIT, OPM, QD helium, Vpixx).

Reads the per system status CSVs and writes one interactive Plotly table per
system into docs/source/_static/1-systems-dashboard/. All paths are anchored to
this file's location so the script runs the same from the repository root,
docs/source, or a GitHub Action.
"""

import os

import pandas as pd
import plotly.graph_objs as go
import plotly.io as pio

# .../docs/source/scripts/dashboard-generating-scripts -> .../docs/source
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DOCS_SOURCE = os.path.abspath(os.path.join(SCRIPT_DIR, os.pardir, os.pardir))

STATUS_DATA_DIR = os.path.join(DOCS_SOURCE, "data", "system-status-dashboards")
OUTPUT_DIR = os.path.join(DOCS_SOURCE, "_static", "1-systems-dashboard")

CSV_FILES = [
    os.path.join(STATUS_DATA_DIR, "vpixx-system-status.csv"),
    os.path.join(STATUS_DATA_DIR, "qd-helium-system-status.csv"),
    os.path.join(STATUS_DATA_DIR, "opm-system-status.csv"),
    os.path.join(STATUS_DATA_DIR, "kit-system-status.csv"),
]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print("Output directory:", OUTPUT_DIR)

    for csv_file in CSV_FILES:
        if not os.path.exists(csv_file):
            print(f"Skipping missing status file: {csv_file}")
            continue

        log_df = pd.read_csv(csv_file)
        system_name = os.path.splitext(os.path.basename(csv_file))[0].replace("-", " ").title()
        timestamps = log_df["Timestamp"].unique()

        fig = go.Figure()
        for timestamp in timestamps:
            filtered = log_df[log_df["Timestamp"] == timestamp]
            fig.add_trace(
                go.Table(
                    visible=(timestamp == max(timestamps)),
                    header=dict(
                        values=["Status", "System Name"],
                        fill_color="paleturquoise",
                        align="left",
                    ),
                    cells=dict(
                        values=[filtered["Status"].tolist(), filtered["System Name"].tolist()],
                        fill_color="lavender",
                        align="left",
                    ),
                )
            )

        dropdown_buttons = [
            dict(
                args=[{"visible": [t == ts for ts in timestamps]}],
                label=f"Week {t}",
                method="update",
            )
            for t in timestamps
        ]

        fig.update_layout(
            title=f"{system_name} Status Dashboard",
            width=600,
            height=400,
            updatemenus=[
                dict(active=0, buttons=dropdown_buttons, x=1.15, xanchor="left", y=1.15, yanchor="top")
            ],
        )

        out_file = os.path.join(
            OUTPUT_DIR, f"plotly_dashboard_{system_name.lower().replace(' ', '_')}.html"
        )
        pio.write_html(fig, out_file, include_plotlyjs="cdn")
        print(f"Dashboard for {system_name} written to {out_file}")


if __name__ == "__main__":
    main()
