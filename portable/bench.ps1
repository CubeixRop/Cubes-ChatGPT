$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$exe = $null
cargo test --locked --lib --no-run --message-format=json | ForEach-Object {
    $event = $_ | ConvertFrom-Json
    if ($event.executable) { $exe = $event.executable }
    if ($event.message.rendered) { Write-Host $event.message.rendered }
}
if ($LASTEXITCODE -or !$exe) { throw 'Test build failed' }
$process = [System.Diagnostics.Process]::new()
$process.StartInfo.FileName = $exe
$process.StartInfo.Arguments = '--ignored --nocapture constrained_history'
$process.StartInfo.UseShellExecute = $false
[void]$process.Start()
$process.ProcessorAffinity = 1
$peak = 0
while (!$process.WaitForExit(50)) {
    $process.Refresh()
    $peak = [Math]::Max([long]$peak, $process.PeakWorkingSet64)
}
Write-Host "One logical CPU; sampled peak working set: $([Math]::Round($peak / 1MB,1)) MiB"
if ($process.ExitCode) { throw "Benchmark failed: $($process.ExitCode)" }

