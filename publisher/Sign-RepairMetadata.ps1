#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$PayloadPath,
    [Parameter(Mandatory=$true)][string]$OutputPath,
    [string]$SigningKeyPath,
    [string]$TargetVersion = '1.1.7'
)
$ErrorActionPreference = 'Stop'
# Desktop parents may pass PowerShell 7 module paths to Windows PowerShell.
foreach ($moduleName in @('Microsoft.PowerShell.Management','Microsoft.PowerShell.Utility','Microsoft.PowerShell.Security','CimCmdlets')) {
    Import-Module -Name ([IO.Path]::Combine($PSHOME, ('Modules\' + $moduleName + '\' + $moduleName + '.psd1'))) -ErrorAction Stop
}
. (Join-Path $PSScriptRoot 'Publisher.Common.ps1')
Assert-CompanyVersion -Value $TargetVersion
if (-not $SigningKeyPath) { $SigningKeyPath = Get-DefaultSigningKeyPath }
$bytes = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $PayloadPath).ProviderPath)
if ($bytes.Length -gt 1048576) { throw 'Repair metadata exceeds its size limit.' }
$payload = [Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json
if ($payload.schema -ne 1 -or $payload.kind -cne 'Cube-GPT-portable-repair' -or $payload.targetVersion -cne $TargetVersion -or $payload.sourceVersion -cne '1.1.6') { throw 'Unexpected repair metadata.' }
$rsa = Read-CompanySigningKey $SigningKeyPath
try {
    $signature = $rsa.SignData($bytes, [Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256'))
    $envelope = @{schema=1;payload=[Convert]::ToBase64String($bytes);signature=[Convert]::ToBase64String($signature)} | ConvertTo-Json -Compress
    Write-CompanyAtomicText -Path $OutputPath -Text $envelope
} finally { $rsa.Dispose() }
Write-Host 'Repair metadata signed. No GitHub connection was made.'
