param(
    [Parameter(Mandatory=$true)][string]$PackagePath,
    [switch]$Apply,
    [switch]$BackupsDosOutrosBancosConfirmados
)
$ErrorActionPreference='Stop'
# A atualização da instância afeta quatro outros bancos e requer janela própria.
# O padrão apenas valida e apresenta a ação; -Apply é uma decisão explícita.
$gdrExpectedHash='CB08B7AB9D18CC6DC16FF519DCFBD4316D0D6275A1B1FAC7EE021BBD9BC69086'
$gdrFile=Get-Item -LiteralPath $PackagePath
if($gdrFile.Name -ne 'SQLServer2025-KB5132748-x64.exe'){throw 'Pacote diferente da atualização GDR preparada.'}
if((Get-FileHash -LiteralPath $gdrFile.FullName -Algorithm SHA256).Hash -ne $gdrExpectedHash){throw 'O SHA-256 não corresponde ao publicado pela Microsoft.'}
$gdrSignature=Get-AuthenticodeSignature -FilePath $gdrFile.FullName
if($gdrSignature.Status -ne 'Valid' -or $gdrSignature.SignerCertificate.Subject -notmatch 'Microsoft Corporation'){throw 'Assinatura Microsoft inválida.'}
Write-Output 'Pacote validado: KB5132748, ramo RTM/GDR, destino SQLEXPRESS, versão 17.0.1155.3.'
Write-Output 'Origem e hash: https://support.microsoft.com/en-us/servicing/sql/sql-server-2025/general-distribution-release/kb5132748-november-2026'
if(-not $Apply){Write-Output 'Validação concluída. Nenhuma atualização ou reinicialização foi realizada.';return}
if(-not $BackupsDosOutrosBancosConfirmados){throw 'Confirme primeiro os backups e a janela dos outros bancos desta instância.'}
& 'C:\HSGPonto\runtime\python.exe' -X utf8 -u 'C:\HSGPonto\app\backup.py'
if($LASTEXITCODE -ne 0){throw 'O backup da aplicação não foi verificado.'}
Stop-Service -Name HSGPonto
try {
    $gdrProcess=Start-Process -FilePath $gdrFile.FullName -ArgumentList '/quiet /Action=Patch /InstanceName=SQLEXPRESS /IAcceptSQLServerLicenseTerms' -WindowStyle Hidden -Wait -PassThru
    if($gdrProcess.ExitCode -notin @(0,3010)){throw "O instalador retornou o código $($gdrProcess.ExitCode). Consulte os logs SQL Setup."}
    if($gdrProcess.ExitCode -eq 3010){Write-Output 'A Microsoft informou reinicialização do Windows pendente. O script não reinicia o computador.'}
} finally {
    if((Get-Service -Name 'MSSQL$SQLEXPRESS').Status -eq 'Running'){Start-Service -Name HSGPonto}
}
Write-Output 'Revalidar a versão, todos os bancos da instância e os acessos da aplicação após a manutenção.'
