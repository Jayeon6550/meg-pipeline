#requires -Version 5.1
<#
.SYNOPSIS
    Runs the Booked to Google Calendar sync inside the correct conda environment.

.DESCRIPTION
    This logic lives in a committed script rather than inline in the workflow
    run block on purpose. The GOOGLE_SA_JSON secret is multi-line JSON whose
    first and last lines are a lone "{" and "}". GitHub Actions registers every
    line of a multi-line secret as a value to mask, so those brace-only lines
    cause every "{" and "}" in the job log to be replaced with "***". A committed
    file is checked out verbatim and is never rewritten by masking, so the braces
    here are safe.

    IMPORTANT runner note: if CONDA_EXE points at a path inside a user profile
    (for example C:\Users\<name>\...\conda.exe) the GitHub Actions runner service
    must be logged on AS that same Windows user, otherwise Windows denies access
    to the profile folder and conda cannot be reached. The alternative is to use
    a conda installed in a shared location (C:\ProgramData\... or C:\miniconda3).

    Configuration comes from environment variables set by the workflow step:
    CONDA_EXE (LOCAL_CONDA_PATH secret), CONDA_ENV_PATH (LOCAL_CONDA_ENV_PATH
    secret), and the various BOOKED_/GOOGLE_ values.
#>

$ErrorActionPreference = "Stop"

function Get-CleanPath {
    param([string]$Value)
    if (-not $Value) { return $null }
    $clean = $Value.Trim().Trim('"').Trim("'").Trim()
    if (-not $clean) { return $null }
    return $clean
}

# Returns 'exists', 'missing', or 'denied' without ever terminating the script.
function Get-PathStatus {
    param([string]$Path)
    try {
        if (Test-Path -LiteralPath $Path -PathType Leaf -ErrorAction Stop) {
            return "exists"
        }
        return "missing"
    }
    catch [System.UnauthorizedAccessException] {
        return "denied"
    }
    catch {
        return "missing"
    }
}

# Attempts to actually run a conda candidate. Returns $true only if it executes.
function Test-CondaCandidate {
    param([string]$Path)
    $clean = Get-CleanPath $Path
    if (-not $clean) { return $false }
    try {
        $null = & $clean --version 2>&1
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

# --- Safe diagnostics (no secret values, only derived facts) ---
$secretPath = Get-CleanPath $env:CONDA_EXE
$rawLen = if ($env:CONDA_EXE) { $env:CONDA_EXE.Length } else { 0 }
$trimLen = if ($secretPath) { $secretPath.Length } else { 0 }
$secretStatus = if ($secretPath) { Get-PathStatus $secretPath } else { "unset" }

Write-Host "CONDA_EXE set:            $([bool]$env:CONDA_EXE)"
Write-Host "CONDA_EXE raw length:     $rawLen"
Write-Host "CONDA_EXE trimmed length: $trimLen"
Write-Host "CONDA_EXE path status:    $secretStatus   (denied = runner account cannot access that location)"
Write-Host "CONDA_ENV_PATH set:       $([bool]$env:CONDA_ENV_PATH)"

# --- Locate a usable conda by actually trying to run it ---
$candidates = @()
if ($secretPath) { $candidates += $secretPath }
$candidates += @(
    "conda",
    "C:\ProgramData\miniconda3\condabin\conda.bat",
    "C:\ProgramData\Anaconda3\condabin\conda.bat",
    "C:\ProgramData\miniconda3\Scripts\conda.exe",
    "C:\ProgramData\Anaconda3\Scripts\conda.exe",
    "C:\miniconda3\condabin\conda.bat",
    "C:\miniconda3\Scripts\conda.exe"
)

$condaExe = $null
foreach ($candidate in $candidates) {
    if (Test-CondaCandidate $candidate) {
        $condaExe = (Get-CleanPath $candidate)
        break
    }
}

if (-not $condaExe) {
    if ($secretStatus -eq "denied") {
        throw @"
Access to the conda path in LOCAL_CONDA_PATH is denied to the GitHub Actions runner.
This means conda is installed inside a user profile that the runner service account
cannot read. Fix it in one of these ways:
  1. Set the self-hosted runner Windows service to log on as the user who owns that
     conda install (services.msc -> the Actions Runner service -> Log On tab ->
     This account -> enter that user's credentials -> restart the service), or
  2. Install conda in a shared location such as C:\ProgramData\miniconda3 or
     C:\miniconda3 and point LOCAL_CONDA_PATH there, or
  3. Grant the runner's service account read and execute permission on the conda folder.
No conda was usable on PATH or in the common shared locations either.
"@
    }
    throw @"
No usable conda was found. LOCAL_CONDA_PATH did not resolve to a runnable conda,
and none was found on PATH or in the common shared install locations. Set
LOCAL_CONDA_PATH to the full path of a conda the runner account can execute
(for example C:\ProgramData\miniconda3\Scripts\conda.exe), with no quotes.
"@
}

Write-Host "Using a working conda."

# --- Select the conda environment ---
if ($env:CONDA_ENV_PATH) {
    $envArgs = @("-p", "$($env:CONDA_ENV_PATH.Trim())")
}
else {
    $envArgs = @("-n", "neurowaves-lab-documentation")
}

# --- Run the sync ---
& $condaExe run @envArgs --no-capture-output python scripts/sync-gcal.py
exit $LASTEXITCODE
