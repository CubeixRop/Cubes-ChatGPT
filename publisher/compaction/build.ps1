param(
    [string]$OutputPath = (Join-Path $PSScriptRoot 'company-cli.exe')
)
$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:winexe /optimize+ /platform:anycpu /r:System.Web.Extensions.dll /out:$OutputPath (Join-Path $PSScriptRoot 'CompanyCli.cs')
if ($LASTEXITCODE -ne 0) { throw 'Company CLI bridge compilation failed.' }
$settingsSource = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'compaction-settings.json'))
$settingsDestination = [IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $OutputPath) 'compaction-settings.json'))
if ($settingsSource -ine $settingsDestination) { Copy-Item -LiteralPath $settingsSource -Destination $settingsDestination -Force }
Get-FileHash -Algorithm SHA256 -LiteralPath $OutputPath
