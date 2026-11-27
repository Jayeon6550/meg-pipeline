"""
Generate the MEG system status dashboards (KIT, OPM, QD helium, Vpixx).

Reads the per system status CSVs and writes one small, self-contained HTML
status card per system into docs/source/_static/1-systems-dashboard/. The
docs page embeds these files in iframes. All paths are anchored to this
file's location so the script runs the same from the repository root,
docs/source, or a GitHub Action.

Output is deterministic for a given CSV (no build timestamps), so re-running
without data changes produces no git diff.
"""

import csv
import html
import os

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

# Status styling: tinted pill + dark text + icon, so state is never color
# alone and small text keeps proper contrast on the light surface.
STATUS_STYLES = {
    "active": ("#eaf6ea", "#006300", "#0ca30c", "&#10003;", "Active"),
    "inactive": ("#fbeaea", "#8f1f1f", "#d03b3b", "&#10007;", "Inactive"),
}
UNKNOWN_STYLE = ("#efefec", "#52514e", "#898781", "?", None)

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} status</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ background: transparent; }}
  body {{
    font-family: "Lato", "Helvetica Neue", Arial, sans-serif;
    color: #0b0b0b; padding: 2px;
  }}
  .card {{
    background: #fcfcfb; border: 1px solid #e1e0d9; border-radius: 10px;
    max-width: 680px; overflow: hidden;
  }}
  .toolbar {{
    display: flex; align-items: center; justify-content: space-between;
    gap: 12px; padding: 10px 14px; border-bottom: 1px solid #e1e0d9;
  }}
  .summary {{ font-size: 13px; color: #52514e; }}
  .summary strong {{ color: #0b0b0b; font-weight: 700; }}
  select {{
    font: inherit; font-size: 12px; color: #0b0b0b; background: #fff;
    border: 1px solid #c3c2b7; border-radius: 6px; padding: 3px 6px;
  }}
  table {{ width: 100%; border-collapse: collapse; }}
  td {{ padding: 9px 14px; border-top: 1px solid #eceae4; font-size: 14px; }}
  tr:first-child td {{ border-top: none; }}
  tr:hover td {{ background: #f6f5f1; }}
  td.name {{ color: #0b0b0b; }}
  td.status {{ text-align: right; white-space: nowrap; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 6px;
    padding: 2px 10px 2px 8px; border-radius: 999px;
    font-size: 12px; font-weight: 700; letter-spacing: .2px;
  }}
  .pill .ico {{ font-size: 11px; line-height: 1; }}
  .foot {{
    padding: 8px 14px; border-top: 1px solid #e1e0d9;
    font-size: 11.5px; color: #898781;
  }}
  .week {{ display: none; }}
  .week.on {{ display: table-row-group; }}
</style>
</head>
<body>
<div class="card">
  <div class="toolbar">
    <div class="summary" id="summary"></div>
    <label style="font-size:12px;color:#52514e;">Week
      <select id="week" onchange="show(this.value)">{options}</select>
    </label>
  </div>
  <table>{tbodies}</table>
  <div class="foot">Weekly operational status of the {title} subsystems. Latest data: {latest}.</div>
</div>
<script>
  var SUMMARIES = {summaries};
  function show(ts) {{
    var groups = document.querySelectorAll(".week");
    for (var i = 0; i < groups.length; i++) {{
      groups[i].className = groups[i].getAttribute("data-ts") === ts ? "week on" : "week";
    }}
    document.getElementById("summary").innerHTML = SUMMARIES[ts];
  }}
  show(document.getElementById("week").value);
</script>
</body>
</html>
"""


def pill(status):
    key = str(status).strip().lower()
    bg, ink, dot, icon, label = STATUS_STYLES.get(key, UNKNOWN_STYLE)
    text = label if label is not None else html.escape(str(status))
    return (
        '<span class="pill" style="background:%s;color:%s;border:1px solid %s33;">'
        '<span class="ico" style="color:%s;">%s</span>%s</span>'
        % (bg, ink, dot, dot, icon, text)
    )


def build_dashboard(csv_file):
    with open(csv_file, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("Timestamp")]
    if not rows:
        return None

    system_name = (
        os.path.splitext(os.path.basename(csv_file))[0]
        .replace("-system-status", "")
        .replace("-", " ")
        .upper()
        .replace("QD HELIUM", "QD Helium")
        .replace("VPIXX", "Vpixx")
    )

    timestamps = sorted({r["Timestamp"] for r in rows})
    latest = timestamps[-1]

    tbodies, options, summaries = [], [], {}
    for ts in timestamps:
        week = [r for r in rows if r["Timestamp"] == ts]
        n_active = sum(1 for r in week if str(r["Status"]).strip().lower() == "active")
        summaries[ts] = (
            "<strong>%d of %d</strong> subsystems active &middot; week of %s"
            % (n_active, len(week), html.escape(ts))
        )
        body = "".join(
            '<tr><td class="name">%s</td><td class="status">%s</td></tr>'
            % (html.escape(str(r["System Name"])), pill(r["Status"]))
            for r in week
        )
        tbodies.append(
            '<tbody class="week" data-ts="%s">%s</tbody>' % (html.escape(ts), body)
        )
        options.append(
            '<option value="%s"%s>%s</option>'
            % (html.escape(ts), " selected" if ts == latest else "", html.escape(ts))
        )

    import json

    return PAGE_TEMPLATE.format(
        title=html.escape(system_name),
        options="".join(options),
        tbodies="".join(tbodies),
        summaries=json.dumps(summaries),
        latest=html.escape(latest),
    )


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print("Output directory:", OUTPUT_DIR)
    for csv_file in CSV_FILES:
        if not os.path.exists(csv_file):
            print(f"Skipping missing status file: {csv_file}")
            continue
        page = build_dashboard(csv_file)
        if page is None:
            print(f"No rows in {csv_file}; skipping.")
            continue
        stem = os.path.splitext(os.path.basename(csv_file))[0].replace("-", "_")
        out_path = os.path.join(OUTPUT_DIR, f"plotly_dashboard_{stem}.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(page)
        print("Wrote", out_path)


if __name__ == "__main__":
    main()
