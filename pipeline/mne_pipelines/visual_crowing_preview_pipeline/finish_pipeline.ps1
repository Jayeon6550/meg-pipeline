# Final serial sequence after batch preprocessing completes.
$wd = "C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\visual_crowing_preview_pipeline"
$py = "C:\ProgramData\mne-python\1.9.0_0\python.exe"
$logf = "$wd\logs\finish_$(Get-Date -Format 'HHmmss').log"
cd $wd

function RunStage {
    param([string]$name, [string[]]$stageArgs)
    Write-Output ("=== {0} === {1:HH:mm:ss}" -f $name, (Get-Date))
    & $py -u run_pipeline.py @stageArgs 2>&1 |
        Tee-Object -Append -FilePath $logf |
        Select-Object -Last 3
}

RunStage "preproc-chaser" @("--stage","preproc")
& $py -u rebuild_qc_summary.py 2>&1 | Tee-Object -Append -FilePath $logf | Select-Object -Last 2
RunStage "evoked"       @("--stage","evoked")
RunStage "sensor-stats" @("--stage","sensor-stats")
RunStage "inverse"      @("--stage","inverse","--subjects","002","003","004","006","007","008","009","010","011","012","013","014","015","016","017","018","019")
RunStage "source-stats" @("--stage","source-stats")
RunStage "behavior"     @("--stage","behavior")
RunStage "report"       @("--stage","report")
& $py -u make_paper_figures.py 2>&1 | Tee-Object -Append -FilePath $logf | Select-Object -Last 3
& $py -u build_manuscript.py 2>&1 | Tee-Object -Append -FilePath $logf | Select-Object -Last 3
Write-Output "FINISH SEQUENCE COMPLETE"
