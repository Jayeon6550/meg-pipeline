#!/usr/bin/env bash
# Create BEM surfaces (mne watershed_bem -> FreeSurfer mri_watershed) for
# every finished VCP recon, then sync the bem/ folders into the Windows-side
# fs_subjects copies. Idempotent; run any time inside WSL Ubuntu-22.04:
#   bash /mnt/c/Users/hz3752/vcp-derivatives/fs_batch/make_bems.sh
set -u
export FREESURFER_HOME=/usr/local/freesurfer/7.4.1
export FS_LICENSE=$HOME/fs_license.txt
export FSFAST_HOME=$FREESURFER_HOME/fsfast
export FSF_OUTPUT_FORMAT=nii.gz
export MNI_DIR=$FREESURFER_HOME/mni
export MINC_BIN_DIR=$MNI_DIR/bin
export MINC_LIB_DIR=$MNI_DIR/lib
export MNI_DATAPATH=$MNI_DIR/data
export PERL5LIB=$MNI_DIR/share/perl5
export MNI_PERL5LIB=$PERL5LIB
export PATH="$FREESURFER_HOME/bin:$FSFAST_HOME/bin:$MINC_BIN_DIR:$PATH"

export SUBJECTS_DIR=$HOME/vcp_fs_subjects
WIN_FS=/mnt/c/Users/hz3752/vcp-derivatives/fs_subjects
LOG=/mnt/c/Users/hz3752/vcp-derivatives/fs_batch/bem_status.tsv
[ -f "$LOG" ] || echo -e "subject\tstate\ttime" > "$LOG"

# ensure mne cli is available
python3 -c "import mne" 2>/dev/null || pip3 install -q mne

for d in "$SUBJECTS_DIR"/sub-*; do
    [ -d "$d" ] || continue
    sub=$(basename "$d")
    [ -f "$d/surf/lh.white" ] || continue          # recon not finished
    if [ -f "$d/bem/inner_skull.surf" ]; then
        state=have_bem
    else
        echo "=== $sub watershed_bem ==="
        python3 -m mne watershed_bem -s "$sub" -d "$SUBJECTS_DIR" \
            --overwrite >/dev/null 2>&1
        if [ -f "$d/bem/inner_skull.surf" ]; then
            state=bem_ok
        else
            state=bem_FAILED
        fi
    fi
    # sync bem into the Windows copy (also refresh if missing there)
    if [ "$state" != "bem_FAILED" ] && [ -d "$WIN_FS/$sub" ]; then
        rsync -a "$d/bem" "$WIN_FS/$sub/" 2>/dev/null
    fi
    echo -e "$sub\t$state\t$(date +%H:%M)" >> "$LOG"
done
echo "bem pass complete"
