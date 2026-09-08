$py = "C:\ProgramData\mne-python\1.9.0_0\python.exe"
$pl = "C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\visual_crowing_preview_pipeline"
$log = "$pl\logs\sub023_chain.log"
function L($m){ Add-Content $log ("{0} {1}" -f (Get-Date -Format "HH:mm:ss"), $m) }
Set-Location $pl
L "sub-023 chain start (audit refresh + source-setup + inverse)"
& $py run_pipeline.py --stage audit *> "$pl\logs\audit_sub023.log"
L "audit rc=$LASTEXITCODE"
& $py run_pipeline.py --stage source-setup --subjects 023 *> "$pl\logs\source_setup_sub023.log"
L "source-setup rc=$LASTEXITCODE"
& $py run_pipeline.py --stage inverse --subjects 023 *> "$pl\logs\inverse_sub023.log"
L "inverse rc=$LASTEXITCODE"
$roi = "C:\Users\hz3752\vcp-derivatives\source\sub-023\sub-023_roi_timecourses.tsv"
if (Test-Path $roi) { L "sub-023 roi timecourses present: OK" } else { L "sub-023 FAIL: no roi timecourses" }
L "SUB023_COMPLETE"
