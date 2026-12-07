#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$SigningKeyPath,
    [Parameter(Mandatory = $true)][string]$PublicKeyPath,
    [switch]$ReplacePublicKey
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Publisher.Common.ps1')
if ([string]::IsNullOrWhiteSpace($SigningKeyPath)) { $SigningKeyPath = Get-DefaultSigningKeyPath }
$SigningKeyPath = [System.IO.Path]::GetFullPath($SigningKeyPath)
$PublicKeyPath = [System.IO.Path]::GetFullPath($PublicKeyPath)
if ($SigningKeyPath -ieq $PublicKeyPath) { throw 'Private and public key paths must be different.' }

$rsa = $null
$secure = $null
try {
    if ([System.IO.File]::Exists($SigningKeyPath)) {
        $rsa = Read-CompanySigningKey -Path $SigningKeyPath
    } else {
        $rsa = New-CompanyRsa
        $privateXml = $rsa.ToXmlString($true)
        $secure = ConvertTo-SecureString -String $privateXml -AsPlainText -Force
        $privateXml = $null
        $encrypted = ConvertFrom-SecureString -SecureString $secure
        Write-CompanyAtomicText -Path $SigningKeyPath -Text $encrypted
        Write-Host 'Created a signing key encrypted for this Windows account on this computer.'
    }
    $publicXml = $rsa.ToXmlString($false)
    if ([System.IO.File]::Exists($PublicKeyPath) -and [System.IO.File]::ReadAllText($PublicKeyPath).Trim() -ceq $publicXml) {
        Write-Host 'Existing public key already matches.'
    } else {
        Write-CompanyAtomicText -Path $PublicKeyPath -Text $publicXml -Replace:$ReplacePublicKey
        Write-Host ('Public key exported: ' + $PublicKeyPath)
    }
} finally {
    if ($null -ne $secure) { $secure.Dispose() }
    if ($null -ne $rsa) { $rsa.Dispose() }
}
