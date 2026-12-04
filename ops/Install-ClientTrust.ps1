param(
    [string]$CertificatePath=(Join-Path $PSScriptRoot 'HSGPonto-RootCA.cer'),
    [string]$ManifestPath=(Join-Path $PSScriptRoot 'trust-manifest.json'),
    [switch]$CurrentUser
)
$ErrorActionPreference='Stop'
# Distribuir somente o certificado público. Nunca copiar a chave da autoridade.
$trustManifest=Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
$trustHash=(Get-FileHash -LiteralPath $CertificatePath -Algorithm SHA256).Hash.ToLowerInvariant()
if($trustHash -ne $trustManifest.root_sha256){throw 'O certificado não corresponde ao manifesto fornecido pela TI.'}
$trustStore=if($CurrentUser){'Cert:\CurrentUser\Root'}else{'Cert:\LocalMachine\Root'}
if(-not $CurrentUser){
    $trustIdentity=New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if(-not $trustIdentity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Execute como administrador ou como script de inicialização do computador pela GPO.'}
}
Import-Certificate -FilePath $CertificatePath -CertStoreLocation $trustStore | Select-Object Subject,Thumbprint,NotAfter
Write-Output 'Confiança da autoridade HSG Ponto instalada.'
