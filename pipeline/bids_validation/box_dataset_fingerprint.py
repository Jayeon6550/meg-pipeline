#!/usr/bin/env python3
"""Cheap change detection for the Box-hosted BIDS datasets.

Walks the Box folder tree using METADATA ONLY (id, name, size, sha1,
content_modified_at): nothing is downloaded. The sorted file list is hashed
into a fingerprint; if it matches the fingerprint recorded on the last
successful validation, the expensive download-and-validate pass is skipped.

Box computes the SHA1 of every stored file server side and returns it in the
listing, so any content change, upload, deletion, rename or move changes the
manifest and therefore the fingerprint.

Usage (in CI):
    python box_dataset_fingerprint.py \
        --box-folder-id 123456 \
        --state-file pipeline/bids_validation/box-dataset-fingerprint.json \
        --out-file /tmp/box-dataset-manifest.json \
        [--force]

Writes `changed`, `fingerprint` and counters to $GITHUB_OUTPUT when set, and
a human summary to $GITHUB_STEP_SUMMARY when set. Exit code is 0 unless the
walk itself fails. Auth comes from the BOX_CLIENT_SDK_CONFIG environment
variable (the same JWT settings JSON the validator uses).
"""

import argparse
import datetime
import hashlib
import json
import os
import sys

LIST_FIELDS = ["id", "name", "type", "size", "sha1", "content_modified_at"]

# Files the validation pipeline itself writes back into the dataset folders
# on Box. They must never take part in the fingerprint: including them means
# every validation run changes the dataset it just validated, so the next run
# always sees a change and revalidates, and the expensive full validation ends
# up running every single day.
EXCLUDE_NAMES = {
    "bids_validation_report.json",
    "bids_validation_report.md",
    "bids_validation_summary.csv",
    "bids_validation_summary.md",
}

# The fingerprint must cover exactly what the validator looks at, nothing more.
# Anything outside that scope (pipeline logs, ICA outputs, rendered reports,
# datasets that are never validated) changes almost daily; fingerprinting it
# triggers the ~5 hour full validation even though its result cannot change.
#
# 1) Top-level dataset folders the validator never validates.
#    github_action_validate_box_deno.py imports this as its --exclude-dataset
#    default, so the two scripts cannot drift apart.
EXCLUDE_DATASETS = {"kidlang", "non-nyu-data", "opm-install", "arabic-localizer"}

# 2) Folders at a dataset root that the BIDS validator ignores (it runs without
#    --recursive). The validator's mirror does not download them either.
DATASET_ROOT_SKIP_DIRS = {"derivatives", "sourcedata"}

_EXCLUDE_DATASETS_CF = {name.casefold() for name in EXCLUDE_DATASETS}
_DATASET_ROOT_SKIP_DIRS_CF = {name.casefold() for name in DATASET_ROOT_SKIP_DIRS}


def in_scope(path):
    """True if a Box path (relative to the datasets root) is seen by the validator.

    A trailing "/" marks a folder, so whole subtrees can be pruned during the walk.
    """
    parts = path.split("/")
    if len(parts) > 1 and parts[0].casefold() in _EXCLUDE_DATASETS_CF:
        return False
    if len(parts) > 2 and parts[1].casefold() in _DATASET_ROOT_SKIP_DIRS_CF:
        return False
    if parts[-1] in EXCLUDE_NAMES:
        return False
    return True


def authenticate():
    raw = os.environ.get("BOX_CLIENT_SDK_CONFIG")
    if not raw:
        sys.exit("BOX_CLIENT_SDK_CONFIG is not set; cannot reach Box.")
    from boxsdk import Client, JWTAuth

    settings = json.loads(raw)
    return Client(JWTAuth.from_settings_dictionary(settings))


def walk(client, folder_id, prefix, entries):
    """Collect every file under folder_id (metadata only, no downloads)."""
    for item in client.folder(folder_id).get_items(limit=1000, fields=LIST_FIELDS):
        path = f"{prefix}/{item.name}" if prefix else item.name
        if item.type == "folder":
            # Prune out-of-scope subtrees without listing them (also keeps
            # this metadata pass fast).
            if not in_scope(f"{path}/"):
                continue
            walk(client, item.id, path, entries)
        elif item.type == "file":
            if not in_scope(path):
                continue
            entries.append(
                {
                    "path": path,
                    "id": str(item.id),
                    "size": getattr(item, "size", None),
                    "sha1": getattr(item, "sha1", None),
                    "modified": getattr(item, "content_modified_at", None),
                }
            )


def fingerprint_of(entries):
    canonical = json.dumps(
        sorted(entries, key=lambda e: e["path"]),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_state(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"State file {path} unreadable ({exc}); treating dataset as changed.")
        return None


def diff(old_entries, new_entries):
    old = {e["path"]: e for e in old_entries}
    new = {e["path"]: e for e in new_entries}
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    modified = sorted(
        p
        for p in set(old) & set(new)
        if (old[p].get("sha1"), old[p].get("size")) != (new[p].get("sha1"), new[p].get("size"))
    )
    return added, removed, modified


def write_github_output(values):
    out = os.environ.get("GITHUB_OUTPUT")
    if not out:
        return
    with open(out, "a", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def write_summary(lines):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    text = "\n".join(lines)
    print(text)
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--box-folder-id", required=True)
    parser.add_argument("--state-file", required=True,
                        help="Manifest recorded on the last successful validation.")
    parser.add_argument("--out-file", required=True,
                        help="Where to write the freshly computed manifest.")
    parser.add_argument("--force", action="store_true",
                        help="Report changed=true even if the fingerprint matches.")
    args = parser.parse_args()

    client = authenticate()
    entries = []
    walk(client, args.box_folder_id, "", entries)
    entries.sort(key=lambda e: e["path"])
    new_fp = fingerprint_of(entries)

    manifest = {
        "box_folder_id": str(args.box_folder_id),
        "generated": datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0).isoformat(),
        "fingerprint": new_fp,
        "n_files": len(entries),
        "files": entries,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out_file)), exist_ok=True)
    with open(args.out_file, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1, sort_keys=True)

    state = load_state(args.state_file)
    same_folder = state is not None and str(state.get("box_folder_id")) == str(args.box_folder_id)
    # Re-derive the previous fingerprint from the recorded file list under the
    # CURRENT scope, so narrowing the scope never forces a spurious full run.
    old_entries = (
        [e for e in state.get("files", []) if in_scope(e.get("path", ""))]
        if same_folder else []
    )
    old_fp = fingerprint_of(old_entries) if same_folder else None

    unchanged = old_fp == new_fp and old_fp is not None
    changed = args.force or not unchanged

    added, removed, modified = diff(old_entries, entries)
    lines = ["### BIDS dataset fingerprint", ""]
    lines.append(f"- Files listed (metadata only, no downloads): **{len(entries)}**")
    lines.append(f"- Fingerprint: `{new_fp[:16]}...`")
    if state is None:
        lines.append("- No previous fingerprint recorded: full validation will run.")
    elif not same_folder:
        lines.append("- Previous fingerprint was for a different folder: full validation will run.")
    elif unchanged and not args.force:
        lines.append(f"- **Unchanged** since the last validated state ({state.get('generated', 'unknown date')}): validation skipped.")
    else:
        lines.append(f"- Changed: {len(added)} added, {len(removed)} removed, {len(modified)} modified.")
        for label, paths in (("Added", added), ("Removed", removed), ("Modified", modified)):
            for p in paths[:20]:
                lines.append(f"  - {label}: `{p}`")
            if len(paths) > 20:
                lines.append(f"  - {label}: ... and {len(paths) - 20} more")
    if args.force and unchanged:
        lines.append("- Force flag set: validation runs despite the matching fingerprint.")
    write_summary(lines)

    write_github_output(
        {
            "changed": "true" if changed else "false",
            "fingerprint": new_fp,
            "n_files": str(len(entries)),
            "n_added": str(len(added)),
            "n_removed": str(len(removed)),
            "n_modified": str(len(modified)),
        }
    )


if __name__ == "__main__":
    main()
