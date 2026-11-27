#!/usr/bin/env python3
"""Remove files above the Cloudflare Pages 25 MiB per-file limit.

The full-site PDF used to exceed it and killed the whole deployment; PDFs are
served from R2 instead. Portable replacement for "find -size +25M -delete".

usage: python scripts/strip_large_files.py <dir> [<dir> ...]
"""
import sys
from pathlib import Path

LIMIT = 25 * 1024 * 1024


def main():
    removed = 0
    for root in sys.argv[1:]:
        for path in Path(root).rglob("*"):
            if path.is_file():
                size = path.stat().st_size
                if size > LIMIT:
                    print(f"removing {path} ({size / 1048576:.1f} MiB)")
                    path.unlink()
                    removed += 1
    print(f"Done. {removed} file(s) over 25 MiB removed.")


if __name__ == "__main__":
    main()
