"""Serve Quarto pipeline reports found in a Box MEG/Data directory.

The application only exposes each dataset's
``derivatives/pipeline_report/_output`` directory. It does not serve raw data,
the report source, or other files in the Box tree. Network access is intended
to be controlled by the company VPN and the host firewall/reverse proxy.
"""

from __future__ import annotations

import argparse
import html
import mimetypes
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from waitress import serve


REPORT_OUTPUT = Path("derivatives") / "pipeline_report" / "_output"
DEFAULT_DATA_ROOT = Path.home() / "Box" / "MEG" / "Data"


def _report_dirs(data_root: Path) -> list[tuple[str, Path, Path]]:
    """Return (dataset name, output directory, report file) triples."""
    reports = []
    try:
        datasets = sorted(data_root.iterdir(), key=lambda path: path.name.casefold())
    except OSError:
        return reports

    for dataset in datasets:
        if not dataset.is_dir():
            continue
        output = dataset / REPORT_OUTPUT
        report = output / "report.html"
        try:
            if report.is_file():
                reports.append((dataset.name, output.resolve(), report.resolve()))
        except OSError:
            continue
    return reports


def _page(data_root: Path) -> bytes:
    reports = _report_dirs(data_root)
    rows = []
    for dataset, _output, report in reports:
        modified = datetime.fromtimestamp(report.stat().st_mtime).astimezone()
        href = f"/reports/{quote(dataset, safe='')}/report.html"
        rows.append(
            "<li class=\"report-card\">"
            f"<h2>{html.escape(dataset)}</h2>"
            f"<p>Updated {html.escape(modified.strftime('%Y-%m-%d %H:%M %Z'))}</p>"
            f"<a class=\"open-report\" href=\"{html.escape(href, quote=True)}\">"
            "Open pipeline report</a></li>"
        )

    if rows:
        listing = "<ul class=\"reports\">" + "".join(rows) + "</ul>"
        count = f"{len(rows)} dataset report" + ("s" if len(rows) != 1 else "")
    else:
        listing = (
            "<p class=\"empty\">No rendered reports were found yet. "
            "Reports appear here after a dataset has a rendered "
            "<code>derivatives/pipeline_report/_output/report.html</code>.</p>"
        )
        count = "0 dataset reports"

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>NeuroWaves Pipeline Reports</title>
  <style>
    :root {{ color-scheme: light; --ink: #182536; --muted: #617184;
      --blue: #126e82; --line: #d9e1e8; --paper: #f5f8fa; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--paper); color: var(--ink);
      font: 16px/1.5 system-ui, sans-serif; }}
    header {{ background: #102a43; color: white; padding: 2.5rem max(1.25rem, calc((100vw - 980px)/2)); }}
    header p {{ color: #d9e7ef; margin: .4rem 0 0; }}
    main {{ max-width: 980px; margin: 2rem auto; padding: 0 1.25rem; }}
    .count {{ color: var(--muted); margin-bottom: 1rem; }}
    .reports {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 1rem; list-style: none; padding: 0; }}
    .report-card {{ background: white; border: 1px solid var(--line); border-radius: 10px;
      padding: 1.2rem; box-shadow: 0 2px 7px #102a430c; }}
    h1 {{ font-size: clamp(1.8rem, 4vw, 2.5rem); margin: 0; }}
    h2 {{ font-size: 1.2rem; margin: 0; overflow-wrap: anywhere; }}
    .report-card p {{ color: var(--muted); font-size: .9rem; }}
    .open-report {{ color: var(--blue); font-weight: 650; }}
    .empty {{ background: white; border: 1px solid var(--line); border-radius: 10px; padding: 1.2rem; }}
    footer {{ color: var(--muted); font-size: .85rem; margin-top: 2rem; }}
  </style>
</head>
<body>
  <header>
    <h1>NeuroWaves Pipeline Reports</h1>
    <p>Rendered reports available from the MEG data workspace.</p>
  </header>
  <main>
    <p class="count">{html.escape(count)}</p>
    {listing}
    <footer>Report availability follows the Box-synced dataset folders on the host computer.</footer>
  </main>
</body>
</html>"""
    return page.encode("utf-8")


def make_application(data_root: Path):
    root = data_root.expanduser().resolve()

    def application(environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET")
        if method not in {"GET", "HEAD"}:
            body = b"Method not allowed\n"
            start_response("405 Method Not Allowed", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
            return [body if method != "HEAD" else b""]

        path = environ.get("PATH_INFO", "/")
        headers = [("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")]
        if path == "/" or path == "/index.html":
            body = _page(root)
            headers.extend(
                [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")]
            )
            start_response("200 OK", headers)
            return [body if method == "GET" else b""]

        parts = path.split("/")
        if len(parts) < 4 or parts[1] != "reports" or not parts[2]:
            body = b"Not found\n"
            start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
            return [body if method == "GET" else b""]

        dataset_name = parts[2]
        relative_parts = parts[3:]
        if not relative_parts or any(part in {"", ".", ".."} for part in relative_parts):
            body = b"Not found\n"
            start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
            return [body if method == "GET" else b""]

        # Resolve dataset names only through the live index. This prevents a
        # crafted path segment from selecting a report directory outside the
        # configured Box root.
        output_dirs = {name: output for name, output, _report in _report_dirs(root)}
        output_dir = output_dirs.get(dataset_name)
        if output_dir is None:
            body = b"Not found\n"
            start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
            return [body if method == "GET" else b""]
        try:
            resolved_output = output_dir.resolve(strict=True)
            target = resolved_output.joinpath(*relative_parts).resolve(strict=True)
            if not target.is_file() or not target.is_relative_to(resolved_output):
                raise FileNotFoundError
            if not (resolved_output / "report.html").is_file():
                raise FileNotFoundError
            body = target.read_bytes()
        except (OSError, RuntimeError, ValueError):
            body = b"Not found\n"
            start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
            return [body if method == "GET" else b""]

        content_type, encoding = mimetypes.guess_type(target.name)
        if not content_type:
            content_type = "application/octet-stream"
        if encoding:
            headers.append(("Content-Encoding", encoding))
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        headers.extend([("Content-Type", content_type), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")])
        start_response("200 OK", headers)
        return [body if method == "GET" else b""]

    return application


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path(os.environ.get("NW_REPORTS_DATA_ROOT", DEFAULT_DATA_ROOT)),
                        help="Box MEG/Data folder (default: %(default)s)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="Address to bind; defaults to localhost until VPN and firewall access are configured")
    parser.add_argument("--port", type=int, default=8765, help="TCP port (default: %(default)s)")
    args = parser.parse_args()

    data_root = args.data_root.expanduser().resolve()
    if not data_root.is_dir():
        parser.error(f"Data root is not a directory: {data_root}")

    print(f"Serving pipeline reports from {data_root}")
    print(f"Listening at http://{args.host}:{args.port}/")
    print("This app has no user login; expose it only behind company VPN/firewall controls and HTTPS.")
    serve(make_application(data_root), host=args.host, port=args.port, threads=8)


if __name__ == "__main__":
    main()
