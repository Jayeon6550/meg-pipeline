#!/usr/bin/env python3
"""Verify that no internal-only content leaked into the public docs build.

Replaces the previous find/grep shell block so the check runs identically on
the GitHub hosted Linux runner and on the lab's self-hosted Windows runner.

usage: python scripts/check_public_leak.py <public-build-dir> <internal-build-dir>
"""
import sys
from pathlib import Path


def fail(message):
    print(f"::error::{message}")
    sys.exit(1)


def main():
    if len(sys.argv) != 3:
        fail("usage: check_public_leak.py <public-build-dir> <internal-build-dir>")
    public, internal = Path(sys.argv[1]), Path(sys.argv[2])

    # Never ship the build cache or the raw sources publicly: both would expose
    # the text inside ".. only:: internal" blocks.
    for name in (".doctrees", "_sources"):
        if (public / name).exists():
            fail(f"{name} found in the public output; it exposes internal content.")

    # Whole-file exclusion: the SOP section must be absent from public,
    # present in internal.
    sop = "9-meg-standard-operating-procedure"
    public_sop = [p for p in public.rglob("*.html") if sop in p.as_posix()]
    internal_sop = [p for p in internal.rglob("*.html") if sop in p.as_posix()]
    if public_sop:
        fail(f"An internal-only SOP page is present in the PUBLIC build: {public_sop[0]}")
    if not internal_sop:
        fail("SOP pages are missing from the INTERNAL build; the exclude setup is broken.")

    # ".. only:: internal" tagging: the MSR schematics.
    public_msr = list(public.rglob("msr1*"))
    internal_msr = list(internal.rglob("msr1*"))
    if public_msr:
        fail(f"An internal-only MSR schematic leaked into the PUBLIC build: {public_msr[0]}")
    if not internal_msr:
        fail("MSR schematic is missing from the INTERNAL build; only:: internal tagging is broken.")

    print(f"Leak check passed: {len(internal_sop)} SOP page(s) and "
          f"{len(internal_msr)} MSR file(s) are present internally and absent publicly.")


if __name__ == "__main__":
    main()
