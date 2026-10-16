# Chain: wait for source-setup -> inverse (after clearing old stc/roi) ->
# source-stats -> figures -> manuscript -> git commit -> bidsify deriv.
# Gated: aborts with FAIL line in fsnative_chain.log if a stage is incomplete.
$ErrorActionPreference = "Continue"
$py = "C:\ProgramData\mne-python\1.9.0_0\python.exe"
$pl = "C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\visual_crowing_preview_pipeline"
$srcdir = "C:\Users\hz3752\vcp-derivatives\source"
$log = "$pl\logs\fsnative_chain.log"
$pri = @("003","004","006","007","009","010","011","013","015","016","018","019")
function L($m){ Add-Content $log ("{0} {1}" -f (Get-Date -Format "HH:mm:ss"), $m) }
L "chain start; waiting for source-setup to finish"
$n = 0
while ($true) {
  $p = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
       Where-Object { $_.CommandLine -match "source-setup" }
  if (-not $p) { break }
  Start-Sleep 30; $n++
  if ($n -gt 200) { L "FAIL source-setup timeout"; exit 1 }
}
$thr = Get-Date "11:10"
$rx = "sub-(" + ($pri -join "|") + ")-fwd"
$fwd = @(Get-ChildItem "$srcdir\sub-*\*-fwd.fif" |
  Where-Object { $_.LastWriteTime -gt $thr -and $_.Name -match $rx })
L ("fwd fresh count: {0}/12" -f $fwd.Count)
if ($fwd.Count -lt 12) { L "FAIL source-setup incomplete"; exit 1 }
L "STAGE source-setup OK"
foreach ($s in $pri) {
  Remove-Item "$srcdir\sub-$s\*.stc" -ErrorAction SilentlyContinue
  Remove-Item "$srcdir\sub-$s\sub-${s}_roi_timecourses.tsv" -ErrorAction SilentlyContinue
}
L "old stc/roi_timecourses deleted for 12 subjects"
Set-Location $pl
& $py run_pipeline.py --stage inverse --subjects 003 004 006 007 009 010 011 013 015 016 018 019 *> "$pl\logs\inverse_fsnative.log"
L "inverse exited rc=$LASTEXITCODE"
$roi = @(Get-ChildItem "$srcdir\sub-*\sub-*_roi_timecourses.tsv" |
  Where-Object { $_.LastWriteTime -gt $thr })
L ("roi timecourses fresh: {0}/12" -f $roi.Count)
if ($roi.Count -lt 12) { L "FAIL inverse incomplete"; exit 1 }
L "STAGE inverse OK"
& $py run_pipeline.py --stage source-stats *> "$pl\logs\source_stats_fsnative.log"
L "source-stats exited rc=$LASTEXITCODE"
$st = Get-Item "C:\Users\hz3752\vcp-derivatives\stats_source\roi_stats.tsv" -ErrorAction SilentlyContinue
if (-not $st -or $st.LastWriteTime -lt $thr) { L "FAIL source-stats not refreshed"; exit 1 }
L "STAGE source-stats OK"
& $py make_paper_figures.py *> "$pl\logs\figures_fsnative.log"
L "STAGE figures done rc=$LASTEXITCODE"
& $py build_manuscript.py *> "$pl\logs\manuscript_fsnative.log"
L "STAGE manuscript done rc=$LASTEXITCODE"
$repo = "C:\Users\hz3752\neurowaves-lab-documentation"
git -C $repo add -u 2>&1 | Out-Null
git -C $repo commit -m "manuscript: stats/figures rebuilt from individual-anatomy source models (12 laser-scan subjects; FreeSurfer recons + watershed BEMs)" 2>&1 |
  ForEach-Object { Add-Content $log "  git: $_" }
L "git commit rc=$LASTEXITCODE"
& $py bidsify.py --phase deriv *> "$pl\logs\bids_deriv.log"
L "STAGE bids-deriv done rc=$LASTEXITCODE"
L "CHAIN_COMPLETE"
