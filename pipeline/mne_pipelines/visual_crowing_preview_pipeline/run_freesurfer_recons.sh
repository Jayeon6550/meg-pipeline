#!/usr/bin/env bash
# Run recon-all for every VCP subject with a T1 in the manifest.
# Run from WSL/Linux with FreeSurfer sourced. Adjust the two paths below
# (Windows C:\ -> /mnt/c/... under WSL).
#
#   bash run_freesurfer_recons.sh [n_parallel]
#
# Outputs land in DERIV/fs_subjects/sub-XXX, where the MNE pipeline's
# stage 07 picks them up automatically (rerun: --stage source-setup).

set -u
MANIFEST="/mnt/c/Users/hz3752/vcp-derivatives/manifest/manifest.csv"
SUBJECTS_DIR="/mnt/c/Users/hz3752/vcp-derivatives/fs_subjects"
NPAR="${1:-2}"

export SUBJECTS_DIR
mkdir -p "$SUBJECTS_DIR"

# manifest columns: subject,...,t1,... -> extract subject + t1 path
python3 - "$MANIFEST" <<'EOF' > /tmp/vcp_recon_list.txt
import csv, sys
with open(sys.argv[1], newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        t1 = (row.get('t1') or '').strip()
        if not t1:
            continue
        # windows -> wsl path
        t1 = t1.replace('\\', '/').replace('C:/', '/mnt/c/')
        print(f"{row['subject'].zfill(3)},{t1}")
EOF

echo "Recon list:"; cat /tmp/vcp_recon_list.txt

run_one() {
    sub="sub-$(echo "$1" | cut -d, -f1)"
    t1="$(echo "$1" | cut -d, -f2)"
    if [ -d "$SUBJECTS_DIR/$sub/surf" ]; then
        echo "$sub: recon exists, skipping"; return
    fi
    echo "$sub: recon-all starting ($t1)"
    recon-all -s "$sub" -i "$t1" -all -qcache \
        > "$SUBJECTS_DIR/${sub}_recon.log" 2>&1
    echo "$sub: done ($?)"
}
export -f run_one

xargs -a /tmp/vcp_recon_list.txt -P "$NPAR" -I{} bash -c 'run_one "$@"' _ {}
echo "All recons finished. Rerun the MNE pipeline source stages:"
echo "  python run_pipeline.py --stage source-setup && python run_pipeline.py --stage inverse && python run_pipeline.py --stage source-stats"
