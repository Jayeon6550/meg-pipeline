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

if ($env:CONDA_ENV_PATH) {
    $envArgs = @("-p", "$env:CONDA_ENV_PATH")
}
else {
    $envArgs = @("-n", "neurowaves-lab-documentation")
}

& $env:CONDA_EXE run @envArgs --no-capture-output python scripts/sync-gcal.py
exit $LASTEXITCODE
