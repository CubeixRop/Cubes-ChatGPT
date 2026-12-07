param(
    [string]$OutputPath = 'C:\Users\cubei\AppData\Local\Temp\ChatGPT-Company-1.1.0-build\ChatGPT-Company\company-cli.exe'
)
$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:winexe /optimize+ /platform:anycpu /r:System.Web.Extensions.dll /out:$OutputPath (Join-Path $PSScriptRoot 'CompanyCli.cs')
if ($LASTEXITCODE -ne 0) { throw 'Company CLI bridge compilation failed.' }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'compaction-settings.json') -Destination (Join-Path (Split-Path -Parent $OutputPath) 'compaction-settings.json') -Force
Get-FileHash -Algorithm SHA256 -LiteralPath $OutputPath
