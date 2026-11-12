$env:PYTHONPATH = 'C:\Users\hz3752\nw-main'
$env:PYTHONUNBUFFERED = '1'
$env:MEG_DATA = 'C:\Users\hz3752\Box\MEG\Data'
Set-Location 'C:\Users\hz3752\nw-main'
foreach ($st in @('11-kit_group_source','12-kit_cluster_stats','13-kit_rsa_decoding')) {
  "=== START $st $(Get-Date -Format o)" | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_11_12_13.log' -Append -Encoding utf8
  & 'C:\Users\hz3752\AppData\Local\mne-python\1.13.2_0\python.exe' "pipeline\mne_pipelines\kit_general_pipelines\$st.py" -c 'C:\Users\hz3752\nw-main\_to_delete\kidlang_src_test.yml' 2>&1 | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_11_12_13.log' -Append -Encoding utf8
  "=== EXIT $st code $LASTEXITCODE $(Get-Date -Format o)" | Out-File -FilePath 'C:\Users\hz3752\nw-main\_to_delete\run_11_12_13.log' -Append -Encoding utf8
}
