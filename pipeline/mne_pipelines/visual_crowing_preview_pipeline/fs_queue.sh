#!/usr/bin/env bash
# VCP FreeSurfer recon queue - runs inside WSL Ubuntu-22.04, detached.
#   bash fs_queue.sh            (launched via nohup/setsid by the caller)
# Reads /mnt/c/Users/hz3752/vcp-derivatives/fs_batch/recon_list.tsv
# Recons into ext4 SUBJECTS_DIR (fast), rsyncs each finished subject to
# /mnt/c/Users/hz3752/vcp-derivatives/fs_subjects, writes status lines to
# fs_batch/queue_status.tsv and per-subject logs to fs_batch/logs/.

set -u
# explicit FreeSurfer environment (SetUpFreeSurfer.sh hangs when run
# non-interactively under WSL, so we export everything it would set)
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
export FIX_VERTEX_AREA=
export FMRI_ANALYSIS_DIR=$FSFAST_HOME
export LOCAL_DIR=$FREESURFER_HOME/local
export PATH="$FREESURFER_HOME/bin:$FSFAST_HOME/bin:$FREESURFER_HOME/tktools:$MINC_BIN_DIR:$PATH"

BATCH=/mnt/c/Users/hz3752/vcp-derivatives/fs_batch
WIN_FS=/mnt/c/Users/hz3752/vcp-derivatives/fs_subjects
export SUBJECTS_DIR=$HOME/vcp_fs_subjects
mkdir -p "$SUBJECTS_DIR" "$BATCH/logs" "$WIN_FS"

NPAR=${NPAR:-5}
THREADS=${THREADS:-4}
STATUS=$BATCH/queue_status.tsv
echo -e "subject\tstate\ttime" > "$STATUS"

run_one() {
    local sub="$1" t1="$2"
    if [ -f "$WIN_FS/$sub/surf/lh.white" ] || \
       [ -f "$SUBJECTS_DIR/$sub/surf/lh.white" ]; then
        echo -e "$sub\tdone_already\t$(date +%H:%M)" >> "$STATUS"
        return
    fi
    rm -rf "$SUBJECTS_DIR/$sub"          # clear partial runs
    echo -e "$sub\trunning\t$(date +%H:%M)" >> "$STATUS"
    recon-all -s "$sub" -i "$t1" -all -openmp "$THREADS" \
        > "$BATCH/logs/${sub}.log" 2>&1
    rc=$?
    if [ $rc -eq 0 ] && [ -f "$SUBJECTS_DIR/$sub/surf/lh.white" ]; then
        rsync -a "$SUBJECTS_DIR/$sub" "$WIN_FS/" \
            >> "$BATCH/logs/${sub}.log" 2>&1
        echo -e "$sub\tfinished_synced\t$(date +%H:%M)" >> "$STATUS"
    else
        echo -e "$sub\tFAILED_rc$rc\t$(date +%H:%M)" >> "$STATUS"
    fi
}
export -f run_one
export SUBJECTS_DIR FREESURFER_HOME FS_LICENSE BATCH WIN_FS STATUS THREADS

# simple job pool
LIST=${LIST:-$BATCH/recon_list.tsv}
i=0
while IFS=$'\t' read -r sub t1; do
    [ -z "$sub" ] && continue
    while [ "$(jobs -rp | wc -l)" -ge "$NPAR" ]; do sleep 60; done
    run_one "$sub" "$t1" &
    i=$((i+1))
    sleep 5
done < "$BATCH/recon_list.tsv"
wait
echo -e "ALL\tqueue_complete\t$(date +%H:%M)" >> "$STATUS"
