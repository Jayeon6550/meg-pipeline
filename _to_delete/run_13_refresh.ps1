$env:PYTHONPATH = 'C:\Users\hz3752\nw-main'
$env:PYTHONUNBUFFERED = '1'
$env:MEG_DATA = 'C:\Users\hz3752\Box\MEG\Data'
Set-Location 'C:\Users\hz3752\nw-main'
"=== START 13 $(Get-Date -Format o)" | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_13_refresh.log' -Append -Encoding utf8
& 'C:\Users\hz3752\AppData\Local\mne-python\1.13.2_0\python.exe' "pipeline\mne_pipelines\kit_general_pipelines\13-kit_rsa_decoding.py" -c 'C:\Users\hz3752\nw-main\_to_delete\kidlang_src_test.yml' 2>&1 | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_13_refresh.log' -Append -Encoding utf8
"=== EXIT 13 code $LASTEXITCODE $(Get-Date -Format o)" | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_13_refresh.log' -Append -Encoding utf8
"=== START refresh $(Get-Date -Format o)" | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_13_refresh.log' -Append -Encoding utf8
& 'C:\Users\hz3752\AppData\Local\mne-python\1.13.2_0\python.exe' "pipeline\mne_pipelines\kit_general_pipelines\report_generation\refresh.py" --config 'C:\Users\hz3752\nw-main\pipeline\mne_pipelines\kit_general_pipelines\pipeline_config_files\kidlang_config.yml' 2>&1 | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_13_refresh.log' -Append -Encoding utf8
"=== EXIT refresh code $LASTEXITCODE $(Get-Date -Format o)" | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_13_refresh.log' -Append -Encoding utf8
