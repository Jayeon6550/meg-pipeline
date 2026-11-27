# Chain after new laser scans (subjects 020-033 minus 023):
# source-setup -> inverse -> source-stats -> source interaction cluster ->
# source figures. Gated; log = logs\newlasers_chain.log
$ErrorActionPreference = "Continue"
$py = "C:\ProgramData\mne-python\1.9.0_0\python.exe"
$pl = "C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\visual_crowing_preview_pipeline"
$srcdir = "C:\Users\hz3752\vcp-derivatives\source"
$log = "$pl\logs\newlasers_chain.log"
$subs = @("020","021","022","024","025","026","027","028","029","030","031","032","033")
function L($m){ Add-Content $log ("{0} {1}" -f (Get-Date -Format "HH:mm:ss"), $m) }
Set-Location $pl
$t0 = Get-Date
L "chain start; subjects: $($subs -join ' ')"
& $py run_pipeline.py --stage source-setup --subjects @subs *> "$pl\logs\source_setup_newlasers.log"
L "source-setup exited rc=$LASTEXITCODE"
$fwd = @(Get-ChildItem "$srcdir\sub-*\*-fwd.fif" | Where-Object {$_.LastWriteTime -gt $t0})
L ("fwd fresh: {0}/13" -f $fwd.Count)
if ($fwd.Count -lt 10) { L "FAIL source-setup (fewer than 10 forwards)"; exit 1 }
& $py run_pipeline.py --stage inverse --subjects @subs *> "$pl\logs\inverse_newlasers.log"
L "inverse exited rc=$LASTEXITCODE"
$roi = @(Get-ChildItem "$srcdir\sub-*\sub-*_roi_timecourses.tsv" | Where-Object {$_.LastWriteTime -gt $t0})
L ("roi fresh: {0}" -f $roi.Count)
if ($roi.Count -lt 10) { L "FAIL inverse"; exit 1 }
& $py run_pipeline.py --stage source-stats *> "$pl\logs\source_stats_newlasers.log"
L "source-stats exited rc=$LASTEXITCODE"
& $py source_interaction_cluster.py *> "$pl\logs\source_interaction_newlasers.log"
L "interaction cluster exited rc=$LASTEXITCODE"
& $py -c "import make_paper_figures as m; m.fig_source()" *> "$pl\logs\figsource_newlasers.log"
L "fig_source exited rc=$LASTEXITCODE"
L "CHAIN_COMPLETE"
