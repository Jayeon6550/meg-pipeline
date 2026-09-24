#!/usr/bin/env bash
# Run FreeSurfer recon-all for every BIDS subject with a subject-level job pool.
#
# Expected input layout:
#   <bids-root>/sub-<label>/anat/*_T1w.nii or *_T1w.nii.gz
#
# FreeSurfer outputs:
#   <subjects-dir>/sub-<label>/
#
# Pipeline audit outputs:
#   <bids-root>/derivatives/8-freesurfer_reconstruction_script/
#       freesurfer_summary.csv              (latest run)
#       runs/<run-id>/freesurfer_summary.csv
#       runs/<run-id>/run_metadata.txt
#       runs/<run-id>/logs/sub-<label>.log

set -Eeuo pipefail
IFS=$'\n\t'

SCRIPT_NAME="8-freesurfer_reconstruction_script"
SCRIPT_VERSION="1.0"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

usage() {
    cat <<'EOF'
Usage:
  bash 8-freesurfer_reconstruction_script.sh -c CONFIG.yml [options]

Configuration:
  -c, --config PATH      Pipeline YAML. Default: the config_template.yml next
                         to this script. The project, subjects, and freesurfer
                         blocks supply all normal run settings.

Optional path overrides:
  --bids-root PATH       Override the BIDS root derived from project.root_env
                         or project.root_override plus project.name.

FreeSurfer output:
  --subjects-dir PATH    FreeSurfer SUBJECTS_DIR. Default:
                         $FREESURFER_SUBJECTS_DIR, otherwise
                         <bids-root>/derivatives/freesurfer/subjects.
  --freesurfer-home PATH Source PATH/SetUpFreeSurfer.sh when recon-all is not
                         already available. $FREESURFER_HOME is also honored.
  --license-file PATH    Override freesurfer.license_file / $FS_LICENSE.

Parallelization:
  --jobs N               Number of subjects processed concurrently. Default:
                         $FREESURFER_JOBS; on Slurm, floor(
                         $SLURM_CPUS_PER_TASK / threads); otherwise 1.
  --threads N            OpenMP threads per recon-all subject. Default:
                         $FREESURFER_THREADS_PER_SUBJECT, otherwise 1.

Subject selection:
  --subjects LIST        Comma-separated labels, with or without sub-.
                         Default: every sub-* directory in the BIDS root.
  --exclude LIST         Comma-separated labels to exclude.

Run behavior:
  --force                Run recon-all -all even when recon-all.done exists.
                         Existing subjects are resumed/rerun, never deleted.
  --dry-run              Discover inputs and write summaries without running
                         recon-all. FreeSurfer does not need to be installed.
  -h, --help             Show this help.

Examples:
  bash 8-freesurfer_reconstruction_script.sh \
    -c pipeline_config_files/kidlang_config_file.yml

  # One Slurm allocation with 16 CPUs: 4 subjects x 4 threads each
  bash 8-freesurfer_reconstruction_script.sh \
    -c pipeline_config_files/kidlang_config_file.yml --jobs 4 --threads 4

The script requires Bash 4.3+ for wait -n. Set --jobs according to both CPU
and memory allocation; recon-all jobs can use substantial RAM.
Reading YAML requires python3 with PyYAML (already part of the pipeline env).
EOF
}

die() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 2
}

warn() {
    printf 'WARNING: %s\n' "$*" >&2
}

is_positive_integer() {
    [[ "$1" =~ ^[1-9][0-9]*$ ]]
}

normalize_subject() {
    local value="${1//[[:space:]]/}"
    [[ -n "$value" ]] || return 1
    [[ "$value" == sub-* ]] || value="sub-${value}"
    [[ "$value" =~ ^sub-[A-Za-z0-9]+$ ]] || return 1
    printf '%s\n' "$value"
}

csv_write_row() {
    local output_file="$1"
    shift
    local delimiter=""
    local value escaped
    {
        for value in "$@"; do
            escaped="${value//$'\r'/ }"
            escaped="${escaped//$'\n'/ }"
            escaped="${escaped//\"/\"\"}"
            printf '%s"%s"' "$delimiter" "$escaped"
            delimiter=','
        done
        printf '\n'
    } > "$output_file"
}

join_by_semicolon() {
    local delimiter=""
    local value
    for value in "$@"; do
        printf '%s%s' "$delimiter" "$value"
        delimiter=';'
    done
}

command_as_string() {
    local output=""
    local arg quoted
    for arg in "$@"; do
        printf -v quoted '%q' "$arg"
        output+="${quoted} "
    done
    printf '%s' "${output% }"
}

utc_now() {
    date -u '+%Y-%m-%dT%H:%M:%SZ'
}

stop_background_jobs() {
    local pids=()
    mapfile -t pids < <(jobs -pr)
    if (( ${#pids[@]} )); then
        kill "${pids[@]}" 2>/dev/null || true
        wait "${pids[@]}" 2>/dev/null || true
    fi
}

on_signal() {
    printf '\nInterrupted; stopping active recon-all jobs...\n' >&2
    stop_background_jobs
    exit 130
}

trap on_signal INT TERM

if (( BASH_VERSINFO[0] < 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] < 3) )); then
    die "Bash 4.3 or newer is required (found ${BASH_VERSION})."
fi

ORIGINAL_ARGUMENTS=("$@")
CONFIG_PATH="$SCRIPT_DIR/pipeline_config_files/config_template.yml"

# Find the config before parsing overrides. --help must work without Python or
# a valid config, which is useful on a newly provisioned HPC login node.
for (( arg_index = 0; arg_index < ${#ORIGINAL_ARGUMENTS[@]}; arg_index++ )); do
    case "${ORIGINAL_ARGUMENTS[$arg_index]}" in
        -c|--config)
            next_index=$(( arg_index + 1 ))
            (( next_index < ${#ORIGINAL_ARGUMENTS[@]} )) || die \
                "${ORIGINAL_ARGUMENTS[$arg_index]} requires a path"
            CONFIG_PATH="${ORIGINAL_ARGUMENTS[$next_index]}"
            ;;
        -h|--help)
            usage
            exit 0
            ;;
    esac
done

[[ -f "$CONFIG_PATH" ]] || die "Config file not found: $CONFIG_PATH"
CONFIG_PATH="$(cd "$(dirname "$CONFIG_PATH")" && pwd -P)/$(basename "$CONFIG_PATH")"

PYTHON_BIN_VALUE="${PYTHON_BIN:-python3}"
command -v "$PYTHON_BIN_VALUE" >/dev/null 2>&1 || die \
    "python3 is required to read the pipeline YAML (or set PYTHON_BIN)."

CONFIG_VALUES_FILE="$(mktemp)"
if ! "$PYTHON_BIN_VALUE" - "$CONFIG_PATH" > "$CONFIG_VALUES_FILE" <<'PY'
import os
from pathlib import Path
import sys

try:
    import yaml
except ImportError as exc:
    raise SystemExit(
        "PyYAML is required to read the pipeline config; install pyyaml in "
        "the HPC Python environment."
    ) from exc

config_path = Path(sys.argv[1]).resolve()
with config_path.open("r", encoding="utf-8") as config_file:
    config = yaml.safe_load(config_file) or {}


def truthy(value, default=False):
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def labels(value):
    if value in (None, ""):
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [str(item).strip() for item in value if str(item).strip()]


def expand_path(value, relative_to):
    if value in (None, ""):
        return ""
    expanded = os.path.expandvars(os.path.expanduser(str(value)))
    path = Path(expanded)
    if not path.is_absolute():
        path = Path(relative_to) / path
    return str(path.resolve())


project = config.get("project", {}) or {}
project_name = str(project.get("name", "")).strip()
if not project_name:
    raise SystemExit("project.name is required in the pipeline config")

root_override = project.get("root_override")
if root_override:
    project_parent = Path(
        os.path.expandvars(os.path.expanduser(str(root_override)))
    )
    if not project_parent.is_absolute():
        project_parent = config_path.parent / project_parent
else:
    root_env = str(project.get("root_env", "MEG_DATA"))
    root_value = os.getenv(root_env)
    if not root_value:
        raise SystemExit(
            f"{root_env} is not set and project.root_override is not provided"
        )
    project_parent = Path(os.path.expanduser(root_value))

bids_root = (project_parent / project_name).resolve()
subject_config = config.get("subjects", {}) or {}
freesurfer = config.get("freesurfer", {}) or {}

values = [
    "1" if truthy(freesurfer.get("enabled"), False) else "0",
    str(bids_root),
    project_name,
    ",".join(labels(subject_config.get("include"))),
    ",".join(labels(subject_config.get("exclude"))),
    expand_path(freesurfer.get("subjects_dir"), bids_root),
    expand_path(freesurfer.get("freesurfer_home"), config_path.parent),
    expand_path(freesurfer.get("license_file"), config_path.parent),
    "" if freesurfer.get("jobs") is None else str(freesurfer.get("jobs")),
    (
        "" if freesurfer.get("threads_per_subject") is None
        else str(freesurfer.get("threads_per_subject"))
    ),
    "1" if truthy(freesurfer.get("force"), False) else "0",
    "1" if truthy(freesurfer.get("dry_run"), False) else "0",
]

for value in values:
    print(value)
PY
then
    rm -f "$CONFIG_VALUES_FILE"
    die "Could not load FreeSurfer settings from: $CONFIG_PATH"
fi

mapfile -t CONFIG_VALUES < "$CONFIG_VALUES_FILE"
rm -f "$CONFIG_VALUES_FILE"
(( ${#CONFIG_VALUES[@]} == 12 )) || die \
    "Internal config parser error: expected 12 values, got ${#CONFIG_VALUES[@]}."

FREESURFER_ENABLED="${CONFIG_VALUES[0]}"
if [[ "$FREESURFER_ENABLED" != "1" ]]; then
    printf 'FreeSurfer reconstruction is disabled by freesurfer.enabled=false in %s\n' \
        "$CONFIG_PATH"
    exit 0
fi

BIDS_ROOT_VALUE="${CONFIG_VALUES[1]}"
PROJECT_NAME="${CONFIG_VALUES[2]}"
SUBJECTS_VALUE="${CONFIG_VALUES[3]}"
EXCLUDE_VALUE="${CONFIG_VALUES[4]}"
SUBJECTS_DIR_VALUE="${CONFIG_VALUES[5]:-${FREESURFER_SUBJECTS_DIR:-}}"
FREESURFER_HOME_VALUE="${CONFIG_VALUES[6]:-${FREESURFER_HOME:-}}"
LICENSE_FILE_VALUE="${CONFIG_VALUES[7]:-${FS_LICENSE:-}}"
JOBS_VALUE="${CONFIG_VALUES[8]:-${FREESURFER_JOBS:-}}"
THREADS_VALUE="${CONFIG_VALUES[9]:-${FREESURFER_THREADS_PER_SUBJECT:-1}}"
FORCE="${CONFIG_VALUES[10]}"
DRY_RUN="${CONFIG_VALUES[11]}"

while (( $# )); do
    case "$1" in
        -c|--config)
            (( $# >= 2 )) || die "$1 requires a path"
            shift 2
            ;;
        --bids-root)
            (( $# >= 2 )) || die "--bids-root requires a path"
            BIDS_ROOT_VALUE="$2"
            shift 2
            ;;
        --subjects-dir)
            (( $# >= 2 )) || die "--subjects-dir requires a path"
            SUBJECTS_DIR_VALUE="$2"
            shift 2
            ;;
        --freesurfer-home)
            (( $# >= 2 )) || die "--freesurfer-home requires a path"
            FREESURFER_HOME_VALUE="$2"
            shift 2
            ;;
        --license-file)
            (( $# >= 2 )) || die "--license-file requires a path"
            LICENSE_FILE_VALUE="$2"
            shift 2
            ;;
        --jobs)
            (( $# >= 2 )) || die "--jobs requires an integer"
            JOBS_VALUE="$2"
            shift 2
            ;;
        --threads)
            (( $# >= 2 )) || die "--threads requires an integer"
            THREADS_VALUE="$2"
            shift 2
            ;;
        --subjects)
            (( $# >= 2 )) || die "--subjects requires a comma-separated list"
            SUBJECTS_VALUE="$2"
            shift 2
            ;;
        --exclude)
            (( $# >= 2 )) || die "--exclude requires a comma-separated list"
            EXCLUDE_VALUE="$2"
            shift 2
            ;;
        --force)
            FORCE=1
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        *)
            die "Unknown argument: $1 (use --help)"
            ;;
    esac
done

[[ -d "$BIDS_ROOT_VALUE" ]] || die "BIDS root does not exist: $BIDS_ROOT_VALUE"
BIDS_ROOT_VALUE="$(cd "$BIDS_ROOT_VALUE" && pwd -P)"

is_positive_integer "$THREADS_VALUE" || die "--threads must be a positive integer."
export OMP_NUM_THREADS="$THREADS_VALUE"
export ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS="$THREADS_VALUE"
export MKL_NUM_THREADS="$THREADS_VALUE"
export OPENBLAS_NUM_THREADS="$THREADS_VALUE"

if [[ -z "$JOBS_VALUE" ]]; then
    if is_positive_integer "${SLURM_CPUS_PER_TASK:-}"; then
        JOBS_VALUE=$(( SLURM_CPUS_PER_TASK / THREADS_VALUE ))
        (( JOBS_VALUE >= 1 )) || JOBS_VALUE=1
    else
        JOBS_VALUE=1
    fi
fi
is_positive_integer "$JOBS_VALUE" || die "--jobs must be a positive integer."

if is_positive_integer "${SLURM_CPUS_PER_TASK:-}"; then
    requested_cpus=$(( JOBS_VALUE * THREADS_VALUE ))
    if (( requested_cpus > SLURM_CPUS_PER_TASK )); then
        warn "jobs x threads = ${requested_cpus}, greater than SLURM_CPUS_PER_TASK=${SLURM_CPUS_PER_TASK}."
    fi
fi

if [[ -z "$SUBJECTS_DIR_VALUE" ]]; then
    SUBJECTS_DIR_VALUE="$BIDS_ROOT_VALUE/derivatives/freesurfer/subjects"
fi
mkdir -p "$SUBJECTS_DIR_VALUE"
SUBJECTS_DIR_VALUE="$(cd "$SUBJECTS_DIR_VALUE" && pwd -P)"
export SUBJECTS_DIR="$SUBJECTS_DIR_VALUE"
if [[ -n "$FREESURFER_HOME_VALUE" ]]; then
    export FREESURFER_HOME="$FREESURFER_HOME_VALUE"
fi
if [[ -n "$LICENSE_FILE_VALUE" ]]; then
    [[ -f "$LICENSE_FILE_VALUE" ]] || die \
        "FreeSurfer license file not found: $LICENSE_FILE_VALUE"
    LICENSE_FILE_VALUE="$(cd "$(dirname "$LICENSE_FILE_VALUE")" && pwd -P)/$(basename "$LICENSE_FILE_VALUE")"
    export FS_LICENSE="$LICENSE_FILE_VALUE"
fi

if (( ! DRY_RUN )) && ! command -v recon-all >/dev/null 2>&1; then
    if [[ -n "$FREESURFER_HOME_VALUE" && -f "$FREESURFER_HOME_VALUE/SetUpFreeSurfer.sh" ]]; then
        # FreeSurfer's setup script may inspect variables that are not defined.
        set +u
        # shellcheck disable=SC1090
        source "$FREESURFER_HOME_VALUE/SetUpFreeSurfer.sh"
        set -u
        export SUBJECTS_DIR="$SUBJECTS_DIR_VALUE"
    fi
fi

if (( ! DRY_RUN )); then
    command -v recon-all >/dev/null 2>&1 || die \
        "recon-all was not found. Source SetUpFreeSurfer.sh or use --freesurfer-home."
    if [[ -z "${FS_LICENSE:-}" && ! -f "${FREESURFER_HOME:-}/license.txt" ]]; then
        warn "No FS_LICENSE and no FREESURFER_HOME/license.txt detected; recon-all may fail its license check."
    fi
fi

if command -v recon-all >/dev/null 2>&1; then
    FREESURFER_VERSION="$(recon-all -version 2>&1 | head -n 1 || true)"
else
    FREESURFER_VERSION="not checked (dry-run)"
fi
[[ -n "$FREESURFER_VERSION" ]] || FREESURFER_VERSION="unknown"

# Discover or normalize subjects, then apply exclusions and de-duplicate.
declare -a candidate_subjects=()
if [[ -n "$SUBJECTS_VALUE" ]]; then
    IFS=',' read -r -a requested_subjects <<< "$SUBJECTS_VALUE"
    for value in "${requested_subjects[@]}"; do
        subject="$(normalize_subject "$value")" || die "Invalid subject label: $value"
        candidate_subjects+=("$subject")
    done
else
    shopt -s nullglob
    for subject_path in "$BIDS_ROOT_VALUE"/sub-*; do
        [[ -d "$subject_path" ]] || continue
        subject="$(basename "$subject_path")"
        [[ "$subject" =~ ^sub-[A-Za-z0-9]+$ ]] || continue
        candidate_subjects+=("$subject")
    done
fi

declare -A excluded_subjects=()
if [[ -n "$EXCLUDE_VALUE" ]]; then
    IFS=',' read -r -a requested_exclusions <<< "$EXCLUDE_VALUE"
    for value in "${requested_exclusions[@]}"; do
        subject="$(normalize_subject "$value")" || die "Invalid excluded subject label: $value"
        excluded_subjects["$subject"]=1
    done
fi

declare -A seen_subjects=()
declare -a subjects=()
for subject in "${candidate_subjects[@]}"; do
    [[ -z "${excluded_subjects[$subject]:-}" ]] || continue
    [[ -z "${seen_subjects[$subject]:-}" ]] || continue
    seen_subjects["$subject"]=1
    subjects+=("$subject")
done

(( ${#subjects[@]} > 0 )) || die "No BIDS sub-* directories matched the selection."
mapfile -t subjects < <(printf '%s\n' "${subjects[@]}" | sort -V)

RUN_ID="$(date -u '+%Y%m%dT%H%M%SZ')_${SLURM_JOB_ID:-local}_$$"
DERIVATIVE_ROOT="$BIDS_ROOT_VALUE/derivatives/$SCRIPT_NAME"
RUN_ROOT="$DERIVATIVE_ROOT/runs/$RUN_ID"
LOG_ROOT="$RUN_ROOT/logs"
RESULT_ROOT="$RUN_ROOT/results"
mkdir -p "$LOG_ROOT" "$RESULT_ROOT"
cp "$CONFIG_PATH" "$RUN_ROOT/config.yml"
CONFIG_SNAPSHOT="$DERIVATIVE_ROOT/config_${RUN_ID}.yml"
cp "$CONFIG_PATH" "$CONFIG_SNAPSHOT"

HOST_NAME="$(hostname -f 2>/dev/null || hostname)"
SLURM_JOB_VALUE="${SLURM_JOB_ID:-}"
SLURM_ARRAY_VALUE="${SLURM_ARRAY_TASK_ID:-}"
ORIGINAL_COMMAND="$(command_as_string "$0" "${ORIGINAL_ARGUMENTS[@]}")"

cat > "$RUN_ROOT/run_metadata.txt" <<EOF
script_name=$SCRIPT_NAME
script_version=$SCRIPT_VERSION
run_id=$RUN_ID
started_utc=$(utc_now)
config_path=$CONFIG_PATH
config_snapshot=$CONFIG_SNAPSHOT
project_name=$PROJECT_NAME
bids_root=$BIDS_ROOT_VALUE
subjects_dir=$SUBJECTS_DIR_VALUE
subject_count=${#subjects[@]}
subjects=$(join_by_semicolon "${subjects[@]}")
parallel_jobs=$JOBS_VALUE
threads_per_subject=$THREADS_VALUE
force=$FORCE
dry_run=$DRY_RUN
hostname=$HOST_NAME
slurm_job_id=$SLURM_JOB_VALUE
slurm_array_task_id=$SLURM_ARRAY_VALUE
slurm_cpus_per_task=${SLURM_CPUS_PER_TASK:-}
freesurfer_home=${FREESURFER_HOME:-$FREESURFER_HOME_VALUE}
license_file=${FS_LICENSE:-$LICENSE_FILE_VALUE}
freesurfer_version=$FREESURFER_VERSION
invocation=$ORIGINAL_COMMAND
EOF

write_subject_result() {
    local result_file="$1"
    shift
    csv_write_row "$result_file" \
        "$RUN_ID" "$CONFIG_PATH" "$@" \
        "$JOBS_VALUE" "$THREADS_VALUE" "$HOST_NAME" \
        "$SLURM_JOB_VALUE" "$SLURM_ARRAY_VALUE" "$FREESURFER_VERSION"
}

process_subject() {
    local subject="$1"
    local subject_dir="$BIDS_ROOT_VALUE/$subject"
    local anat_dir="$subject_dir/anat"
    local fs_subject_dir="$SUBJECTS_DIR_VALUE/$subject"
    local done_file="$fs_subject_dir/scripts/recon-all.done"
    local recon_log="$fs_subject_dir/scripts/recon-all.log"
    local pipeline_log="$LOG_ROOT/$subject.log"
    local result_file="$RESULT_ROOT/$subject.csv"
    local start_time end_time start_epoch end_epoch elapsed
    local status action exit_code message t1_path command_text
    local candidates=()
    local cmd=()

    start_time="$(utc_now)"
    start_epoch="$(date +%s)"
    status="failed"
    action="validate"
    exit_code=1
    message=""
    t1_path=""
    command_text=""

    if [[ ! -d "$subject_dir" ]]; then
        status="missing_subject_dir"
        message="Subject directory not found: $subject_dir"
    elif [[ ! -d "$anat_dir" ]]; then
        status="missing_t1"
        message="Anatomical directory not found: $anat_dir"
    else
        shopt -s nullglob
        candidates=("$anat_dir"/*_T1w.nii "$anat_dir"/*_T1w.nii.gz)
        if (( ${#candidates[@]} == 0 )); then
            status="missing_t1"
            message="No *_T1w.nii or *_T1w.nii.gz found in $anat_dir"
        elif (( ${#candidates[@]} > 1 )); then
            status="ambiguous_t1"
            message="Multiple T1w files found: $(join_by_semicolon "${candidates[@]}")"
        else
            t1_path="${candidates[0]}"
            if [[ -f "$done_file" && "$FORCE" -eq 0 ]]; then
                status="skipped_complete"
                action="skip"
                exit_code=0
                message="Existing recon-all.done found"
            else
                if [[ -f "$fs_subject_dir/mri/orig/001.mgz" ]]; then
                    action="resume"
                    [[ -f "$done_file" ]] && action="rerun_complete"
                    cmd=(recon-all -sd "$SUBJECTS_DIR_VALUE" -subjid "$subject" -all)
                else
                    action="fresh"
                    cmd=(recon-all -sd "$SUBJECTS_DIR_VALUE" -subjid "$subject" -i "$t1_path" -all)
                fi
                if (( THREADS_VALUE > 1 )); then
                    cmd+=(-openmp "$THREADS_VALUE")
                fi
                command_text="$(command_as_string "${cmd[@]}")"

                if (( DRY_RUN )); then
                    status="dry_run"
                    exit_code=0
                    message="Command validated but not executed"
                else
                    {
                        printf 'run_id=%s\nsubject=%s\nt1=%s\naction=%s\n' \
                            "$RUN_ID" "$subject" "$t1_path" "$action"
                        printf 'started_utc=%s\ncommand=%s\n\n' "$start_time" "$command_text"
                        "${cmd[@]}"
                    } > "$pipeline_log" 2>&1 && exit_code=0 || exit_code=$?

                    if (( exit_code == 0 )) && [[ -f "$done_file" ]]; then
                        status="success"
                        message="recon-all completed"
                    elif (( exit_code == 0 )); then
                        status="failed"
                        exit_code=1
                        message="recon-all exited 0 but recon-all.done was not created"
                    else
                        status="failed"
                        message="recon-all exited nonzero; inspect pipeline and recon-all logs"
                    fi
                fi
            fi
        fi
    fi

    end_time="$(utc_now)"
    end_epoch="$(date +%s)"
    elapsed=$(( end_epoch - start_epoch ))

    if [[ ! -f "$pipeline_log" ]]; then
        {
            printf 'run_id=%s\nsubject=%s\nt1=%s\naction=%s\n' \
                "$RUN_ID" "$subject" "$t1_path" "$action"
            printf 'started_utc=%s\ncommand=%s\n' "$start_time" "$command_text"
        } > "$pipeline_log"
    fi
    {
        printf '\nfinished_utc=%s\nstatus=%s\nexit_code=%s\n' \
            "$end_time" "$status" "$exit_code"
        printf 'elapsed_seconds=%s\nmessage=%s\n' "$elapsed" "$message"
    } >> "$pipeline_log"

    write_subject_result "$result_file" \
        "$start_time" "$end_time" "$subject" "$t1_path" \
        "$SUBJECTS_DIR_VALUE" "$fs_subject_dir" "$status" "$action" \
        "$exit_code" "$elapsed" "$recon_log" "$pipeline_log" "$done_file" \
        "$command_text" "$message"

    printf '[%s] status=%s action=%s elapsed=%ss\n' \
        "$subject" "$status" "$action" "$elapsed"
}

printf 'FreeSurfer batch run %s\n' "$RUN_ID"
printf 'Config:           %s\n' "$CONFIG_PATH"
printf 'BIDS root:        %s\n' "$BIDS_ROOT_VALUE"
printf 'SUBJECTS_DIR:     %s\n' "$SUBJECTS_DIR_VALUE"
printf 'Subjects:         %s\n' "${#subjects[@]}"
printf 'Parallel jobs:    %s\n' "$JOBS_VALUE"
printf 'Threads/subject:  %s\n' "$THREADS_VALUE"
printf 'FreeSurfer:       %s\n\n' "$FREESURFER_VERSION"

for subject in "${subjects[@]}"; do
    while (( $(jobs -pr | wc -l) >= JOBS_VALUE )); do
        wait -n || true
    done
    process_subject "$subject" &
done

while [[ -n "$(jobs -pr)" ]]; do
    wait -n || true
done

SUMMARY_HEADER='run_id,config_path,start_time_utc,end_time_utc,subject,t1_path,subjects_dir,recon_output_dir,status,action,exit_code,elapsed_seconds,recon_all_log,pipeline_log,done_file,command,message,parallel_jobs,threads_per_subject,hostname,slurm_job_id,slurm_array_task_id,freesurfer_version'
RUN_SUMMARY="$RUN_ROOT/freesurfer_summary.csv"
LATEST_SUMMARY="$DERIVATIVE_ROOT/freesurfer_summary.csv"
printf '%s\n' "$SUMMARY_HEADER" > "$RUN_SUMMARY"
for result_file in "$RESULT_ROOT"/*.csv; do
    cat "$result_file" >> "$RUN_SUMMARY"
done
LATEST_SUMMARY_TMP="$DERIVATIVE_ROOT/.freesurfer_summary.$$.tmp"
cp "$RUN_SUMMARY" "$LATEST_SUMMARY_TMP"
mv "$LATEST_SUMMARY_TMP" "$LATEST_SUMMARY"

count_status() {
    local status="$1"
    grep -c ",\"${status}\"," "$RUN_SUMMARY" || true
}

success_count="$(count_status success)"
skipped_count="$(count_status skipped_complete)"
dry_run_count="$(count_status dry_run)"
failed_count="$(count_status failed)"
missing_count=$(( $(count_status missing_t1) + $(count_status missing_subject_dir) ))
ambiguous_count="$(count_status ambiguous_t1)"
problem_count=$(( failed_count + missing_count + ambiguous_count ))

{
    printf 'finished_utc=%s\n' "$(utc_now)"
    printf 'success_count=%s\n' "$success_count"
    printf 'skipped_complete_count=%s\n' "$skipped_count"
    printf 'dry_run_count=%s\n' "$dry_run_count"
    printf 'failed_count=%s\n' "$failed_count"
    printf 'missing_input_count=%s\n' "$missing_count"
    printf 'ambiguous_input_count=%s\n' "$ambiguous_count"
    printf 'summary_csv=%s\n' "$RUN_SUMMARY"
} >> "$RUN_ROOT/run_metadata.txt"

printf '\nSummary: %s\n' "$RUN_SUMMARY"
printf 'Latest:  %s\n' "$LATEST_SUMMARY"
printf 'success=%s skipped_complete=%s dry_run=%s failed=%s missing=%s ambiguous=%s\n' \
    "$success_count" "$skipped_count" "$dry_run_count" "$failed_count" \
    "$missing_count" "$ambiguous_count"

if (( problem_count > 0 )); then
    exit 1
fi
