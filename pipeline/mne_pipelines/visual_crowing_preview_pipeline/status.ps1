$d="C:\Users\hz3752\vcp-derivatives"
$ev=(Get-ChildItem "$d\events" -Directory -EA SilentlyContinue).Count
$ep=(Get-ChildItem "$d\epochs" -Directory -EA SilentlyContinue).Count
$evo=(Get-ChildItem "$d\evoked" -Directory -EA SilentlyContinue).Count
$src=(Get-ChildItem "$d\source" -Directory -EA SilentlyContinue).Count
$fs=Test-Path "$d\fs_subjects\fsaverage\surf\lh.white"
$py=(Get-Process python -EA SilentlyContinue | Measure-Object).Count
$last=(Get-ChildItem "$d\epochs" -Directory -EA SilentlyContinue | Sort-Object Name | Select-Object -Last 3).Name -join ","
"events=$ev epochs=$ep evoked=$evo source=$src fsavg=$fs pythons=$py lastepochs=$last"
