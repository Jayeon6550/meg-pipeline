#requires -Version 5.1
<#
.SYNOPSIS
    Runs the Booked to Google Calendar sync inside the correct conda environment.

.DESCRIPTION
    This logic lives in a committed script rather than inline in the workflow
    run block on purpose. The GOOGLE_SA_JSON secret is multi-line JSON whose
    first and last lines are a lone "{" and "}". GitHub Actions registers every
    line of a multi-line secret as a value to mask, so those brace-only lines
    cause every "{" and "}" in the job log to be replaced with "***". When the
    if/else braces were inline in the workflow, that masking broke the
    PowerShell parser. A committed file is checked out verbatim and is never
    rewritten by log masking, so the braces here are safe.

    All configuration is read from environment variables set by the workflow
    step (CONDA_EXE, CONDA_ENV_PATH, and the various BOOKED_/GOOGLE_ values).
#>

$ErrorActionPreference = "Stop"

# --- Diagnostics (safe: prints booleans only, never secret values) ---
Write-Host "CONDA_EXE set:        $([bool]$env:CONDA_EXE)"
Write-Host "CONDA_ENV_PATH set:   $([bool]$env:CONDA_ENV_PATH)"

$condaCmd = $null
if ($env:CONDA_EXE) {
    $condaCmd = Get-Command $env:CONDA_EXE -ErrorAction SilentlyContinue
}
Write-Host "CONDA_EXE resolves:   $([bool]$condaCmd)"

if (-not $env:CONDA_EXE) {
    throw "CONDA_EXE is empty. The LOCAL_CONDA_PATH secret is not set for this run, and the 'conda' fallback was not applied. Set the LOCAL_CONDA_PATH repository secret to the full path of conda.exe on the runner."
}
if (-not $condaCmd) {
    throw "CONDA_EXE is set but does not resolve to an executable on this runner. Check that the LOCAL_CONDA_PATH secret points to a valid conda.exe path that exists in this job's context."
}

# --- Select the conda environment ---
if ($env:CONDA_ENV_PATH) {
    $envArgs = @("-p", "$env:CONDA_ENV_PATH")
}
else {
    $envArgs = @("-n", "neurowaves-lab-documentation")
}

# --- Run the sync ---
& $env:CONDA_EXE run @envArgs --no-capture-output python scripts/sync-gcal.py
exit $LASTEXITCODE
