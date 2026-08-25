# Launch preprocessing in 3 parallel workers (63 GB RAM box -> ~12 GB each).
# Usage:  powershell -File batch_preproc.ps1
$wd  = "C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\visual_crowing_preview_pipeline"
$py  = "C:\ProgramData\mne-python\1.9.0_0\python.exe"

$chunks = @(
    @("002","003","004","005","006","007","008","010","011"),
    @("012","013","014","015","016","017","018","019","020","021"),
    @("022","023","024","025","026","027","028","029","030","031","032","033")
)

$i = 0
foreach ($chunk in $chunks) {
    $i++
    $args = @("-u","run_pipeline.py","--stage","preproc","--subjects") + $chunk
    Start-Process -FilePath $py -ArgumentList $args -WorkingDirectory $wd `
        -RedirectStandardOutput "$wd\logs\preproc_batch$i.log" `
        -RedirectStandardError  "$wd\logs\preproc_batch$i.err" `
        -WindowStyle Hidden -PassThru | ForEach-Object {
            Write-Output ("worker{0} pid={1} subjects={2}" -f $i, $_.Id, ($chunk -join " "))
        }
    Start-Sleep -Seconds 20   # stagger startup / file reads
}
