#!/usr/bin/env python3
"""Generate an HTML build-status table from the GitHub Actions API.

Runs during the docs build in CI. Needs GITHUB_REPOSITORY (owner/repo) and a
token in GITHUB_TOKEN or GH_TOKEN with "actions: read" permission. Writes
docs/source/_generated/build-status.html, which the Build Status section of the
homepage includes via a raw-html directive.

If no token is available (for example a local build) it writes a small
placeholder so the docs still build.
"""
import os, json, datetime, urllib.request

OUT = os.path.join(
    os.path.dirname(__file__), "..", "docs", "source", "_generated", "build-status.html"
)

# GitHub run conclusion (or status while running) -> (colour, label)
STATE = {
    "success": ("#1e7e34", "Passing"),
    "failure": ("#c62828", "Failing"),
    "startup_failure": ("#c62828", "Failing"),
    "timed_out": ("#c62828", "Timed out"),
    "cancelled": ("#6c757d", "Cancelled"),
    "skipped": ("#6c757d", "Skipped"),
    "neutral": ("#6c757d", "Neutral"),
    "action_required": ("#f9a825", "Action needed"),
    "in_progress": ("#f9a825", "Running"),
    "queued": ("#f9a825", "Queued"),
    "requested": ("#f9a825", "Queued"),
    "waiting": ("#f9a825", "Waiting"),
    None: ("#9e9e9e", "No runs"),
}


def _api(url, token):
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def render_html(rows, generated_at):
    """rows: list of dicts with name, conclusion, when, url."""
    out = []
    out.append('<div class="nw-status">')
    out.append(
        '<table style="width:100%;border-collapse:collapse;font-size:14px;margin:0 0 8px;">'
    )
    out.append(
        '<thead><tr>'
        '<th style="text-align:left;padding:8px 10px;border-bottom:2px solid #ddd;">Pipeline</th>'
        '<th style="text-align:left;padding:8px 10px;border-bottom:2px solid #ddd;">Status</th>'
        '<th style="text-align:left;padding:8px 10px;border-bottom:2px solid #ddd;">Last run (UTC)</th>'
        "</tr></thead><tbody>"
    )
    for row in rows:
        colour, label = STATE.get(row["conclusion"], ("#c62828", str(row["conclusion"])))
        name = row["name"]
        if row.get("url"):
            name = '<a href="%s" style="text-decoration:none;">%s</a>' % (row["url"], name)
        pill = (
            '<span style="display:inline-block;padding:2px 10px;border-radius:10px;'
            'background:%s;color:#fff;font-weight:600;font-size:12px;">%s</span>'
            % (colour, label)
        )
        out.append(
            '<tr>'
            '<td style="padding:8px 10px;border-bottom:1px solid #eee;">%s</td>'
            '<td style="padding:8px 10px;border-bottom:1px solid #eee;">%s</td>'
            '<td style="padding:8px 10px;border-bottom:1px solid #eee;color:#555;">%s</td>'
            "</tr>" % (name, pill, row.get("when") or "")
        )
    out.append("</tbody></table>")
    out.append(
        '<p style="font-size:12px;color:#777;margin:0;">Generated %s UTC. '
        "Refreshes on every documentation deploy and daily.</p>" % generated_at
    )
    out.append("</div>")
    return "\n".join(out) + "\n"


def _write(html):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)


def placeholder(msg):
    _write('<p style="color:#777;font-size:13px;">Build status is generated during '
           "the CI build. %s</p>\n" % msg)


def main():
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    stamp = os.environ.get("BUILD_STATUS_NOW")  # tests can pin the time
    if not stamp:
        stamp = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    if not token or not repo:
        placeholder("Not available in this build.")
        print("generate_build_status: no token/repo, wrote placeholder")
        return
    try:
        wfs = _api(
            "https://api.github.com/repos/%s/actions/workflows?per_page=100" % repo,
            token,
        ).get("workflows", [])
    except Exception as e:  # noqa: BLE001
        placeholder("(status fetch failed)")
        print("generate_build_status: workflow list failed:", e)
        return
    rows = []
    for wf in sorted(wfs, key=lambda w: w["name"].lower()):
        if wf.get("state") != "active":
            continue
        conclusion, when, url = None, "", wf.get("html_url", "")
        try:
            runs = _api(
                "https://api.github.com/repos/%s/actions/workflows/%s/runs?per_page=1"
                % (repo, wf["id"]),
                token,
            ).get("workflow_runs", [])
            if runs:
                run = runs[0]
                conclusion = run.get("conclusion") or run.get("status")
                when = (run.get("updated_at") or "").replace("T", " ").replace("Z", "")[:16]
                url = run.get("html_url", url)
        except Exception as e:  # noqa: BLE001
            print("generate_build_status: runs failed for", wf.get("name"), e)
        rows.append({"name": wf["name"], "conclusion": conclusion, "when": when, "url": url})
    _write(render_html(rows, stamp))
    print("generate_build_status: wrote %d rows" % len(rows))


if __name__ == "__main__":
    main()
