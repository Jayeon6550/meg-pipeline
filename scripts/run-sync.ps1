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

    Configuration comes from environment variables set by the workflow step:
    CONDA_EXE (from the LOCAL_CONDA_PATH secret), CONDA_ENV_PATH (from the
    LOCAL_CONDA_ENV_PATH secret), and the various BOOKED_/GOOGLE_ values.
#>

$ErrorActionPreference = "Stop"

function Resolve-Conda {
    param([string]$Candidate)

    if (-not $Candidate) {
        return $null
    }

    # Trim stray whitespace/newlines and surrounding quotes that often sneak
    # into a pasted secret value.
    $clean = $Candidate.Trim().Trim('"').Trim("'").Trim()
    if (-not $clean) {
        return $null
    }

    # Direct path to an existing file (conda.exe or conda.bat).
    if (Test-Path -LiteralPath $clean -PathType Leaf) {
        return (Resolve-Path -LiteralPath $clean).Path
    }

    # Otherwise treat it as a command name resolvable via PATH.
    $cmd = Get-Command $clean -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }

    return $null
}

# --- Safe diagnostics (no secret values, only derived facts) ---
$rawLen = if ($env:CONDA_EXE) { $env:CONDA_EXE.Length } else { 0 }
$trimLen = if ($env:CONDA_EXE) { $env:CONDA_EXE.Trim().Trim('"').Trim("'").Trim().Length } else { 0 }
Write-Host "CONDA_EXE set:            $([bool]$env:CONDA_EXE)"
Write-Host "CONDA_EXE raw length:     $rawLen"
Write-Host "CONDA_EXE trimmed length: $trimLen   (a gap from raw means stray whitespace/quotes)"
Write-Host "CONDA_ENV_PATH set:       $([bool]$env:CONDA_ENV_PATH)"

# --- Locate a usable conda ---
$condaExe = Resolve-Conda $env:CONDA_EXE

if (-not $condaExe) {
    Write-Host "Secret path did not resolve. Trying PATH and common install locations..."
    $fallbacks = @(
        "conda",
        "$env:USERPROFILE\miniconda3\condabin\conda.bat",
        "$env:USERPROFILE\miniconda3\Scripts\conda.exe",
        "$env:USERPROFILE\anaconda3\condabin\conda.bat",
        "$env:USERPROFILE\anaconda3\Scripts\conda.exe",
        "C:\ProgramData\miniconda3\condabin\conda.bat",
        "C:\ProgramData\Anaconda3\condabin\conda.bat",
        "C:\ProgramData\miniconda3\Scripts\conda.exe",
        "C:\ProgramData\Anaconda3\Scripts\conda.exe"
    )
    foreach ($cand in $fallbacks) {
        $resolved = Resolve-Conda $cand
        if ($resolved) {
            $condaExe = $resolved
            Write-Host "Found conda via fallback."
            break
        }
    }
}

if (-not $condaExe) {
    throw "Could not find a usable conda. The LOCAL_CONDA_PATH secret does not point to an existing conda.exe or conda.bat on the runner, and no conda was found on PATH or in the common install locations. Fix the LOCAL_CONDA_PATH secret to the full path of conda.exe (for example C:\Users\<you>\miniconda3\Scripts\conda.exe) with no quotes and no trailing spaces."
}

Write-Host "Using conda."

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
