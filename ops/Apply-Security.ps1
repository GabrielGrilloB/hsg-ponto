$ErrorActionPreference='Stop'
$securityRoot='C:\HSGPonto'
$securityStage=Join-Path $securityRoot 'updates\security'
$securityPrevious=Join-Path $securityStage 'previous'
$securityRuntime=Join-Path $securityRoot 'runtime'
$securityNextRuntime=Join-Path $securityStage 'runtime'
$securityOldRuntime=Join-Path $securityPrevious 'runtime'
$securityReport=Get-Content -LiteralPath "$securityRoot\ops\security-regression-result.json" -Raw | ConvertFrom-Json
if($securityReport.status -ne 'passed' -or $securityReport.check_count -lt 100 -or -not $securityReport.qa_database_removed){throw 'A versão preparada não tem validação completa.'}
if(Test-Path -LiteralPath $securityOldRuntime){throw 'Já existe uma cópia anterior. Revise a publicação antes de repetir.'}
$securityService=Get-CimInstance Win32_Service -Filter "Name='HSGPonto'"
if($securityService.StartName -ne 'NT SERVICE\HSGPonto'){throw 'A identidade do serviço é diferente da validada.'}
# Verificação obrigatória antes de mover diretórios no Windows.
$securityBoundary=(Resolve-Path -LiteralPath $securityRoot).Path.TrimEnd('\')+'\'
foreach($securityTarget in @($securityRuntime,$securityNextRuntime,$securityOldRuntime)){
    $securityAbsolute=[IO.Path]::GetFullPath($securityTarget)
    if(-not $securityAbsolute.StartsWith($securityBoundary,[StringComparison]::OrdinalIgnoreCase)){throw 'Uma pasta de publicação saiu da raiz autorizada.'}
}
foreach($securityBinary in @('python.exe','python314.dll')){
    $securitySignature=Get-AuthenticodeSignature -FilePath (Join-Path $securityNextRuntime $securityBinary)
    if($securitySignature.Status -ne 'Valid' -or $securitySignature.SignerCertificate.Subject -notmatch 'Python Software Foundation'){throw 'Assinatura do runtime Python inválida.'}
}
& "$securityRuntime\python.exe" -X utf8 -u "$securityRoot\app\backup.py"
if($LASTEXITCODE -ne 0){throw 'O backup anterior não foi verificado.'}
Copy-Item -LiteralPath "$securityRoot\data\last-backup.json" -Destination "$securityRoot\ops\security-backup-before.json" -Force
New-Item -ItemType Directory -Path $securityPrevious -Force | Out-Null
Copy-Item -LiteralPath "$securityRoot\app" -Destination $securityPrevious -Recurse -Force
Stop-Service -Name HSGPonto
$securityPublished=$false
try {
    & "$securityNextRuntime\python.exe" -X utf8 -u "$securityRoot\ops\run_security_task.py" "$securityStage\ops\apply_security_database.py"
    if($LASTEXITCODE -ne 0){throw 'A migração do banco não foi validada.'}
    $securitySourceApp=(Resolve-Path -LiteralPath "$securityStage\app").Path
    Get-ChildItem -LiteralPath $securitySourceApp -Recurse -File | Where-Object {$_.FullName -notmatch '\\__pycache__\\'} | ForEach-Object {
        $securityRelative=$_.FullName.Substring($securitySourceApp.Length+1)
        $securityDestination=Join-Path "$securityRoot\app" $securityRelative
        New-Item -ItemType Directory -Path (Split-Path -Parent $securityDestination) -Force | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $securityDestination -Force
    }
    # O wrapper já instalado permanece em execução na tarefa de manutenção.
    Get-ChildItem -LiteralPath "$securityStage\ops" -File | Where-Object {$_.Extension -ne '.exe'} | ForEach-Object {
        $securityOpsTarget=Join-Path "$securityRoot\ops" $_.Name
        $securityOpsSame=(Test-Path -LiteralPath $securityOpsTarget) -and ((Get-FileHash -LiteralPath $_.FullName).Hash -eq (Get-FileHash -LiteralPath $securityOpsTarget).Hash)
        if(-not $securityOpsSame){
            if($_.Extension -eq '.exe'){throw 'Este procedimento não substitui o wrapper de serviço em execução.'}
            Copy-Item -LiteralPath $_.FullName -Destination $securityOpsTarget -Force
        }
    }
    Copy-Item -LiteralPath "$securityStage\ops\sql" -Destination "$securityRoot\ops" -Recurse -Force
    Copy-Item -LiteralPath "$securityRoot\private\security-next.json" -Destination "$securityRoot\private\config.json" -Force
    Move-Item -LiteralPath $securityRuntime -Destination $securityOldRuntime
    Move-Item -LiteralPath $securityNextRuntime -Destination $securityRuntime
    # O serviço web não lê backups ou a chave de recuperação.
    $securityBackupAcl=New-Object Security.AccessControl.DirectorySecurity
    $securityBackupAcl.SetAccessRuleProtection($true,$false)
    foreach($securityPrincipal in @('SYSTEM','BUILTIN\Administrators')){
        $securitySid=if($securityPrincipal -eq 'SYSTEM'){New-Object Security.Principal.SecurityIdentifier('S-1-5-18')}else{New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')}
        $securityBackupAcl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($securitySid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')))
    }
    $securitySqlAccount=New-Object Security.Principal.NTAccount('NT SERVICE\MSSQL$SQLEXPRESS')
    $securityBackupAcl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($securitySqlAccount,'Modify','ContainerInherit,ObjectInherit','None','Allow')))
    Set-Acl -LiteralPath "$securityRoot\backups" -AclObject $securityBackupAcl
    & icacls.exe "$securityRoot\backups\*" /reset /T /C | Out-Null
    if($LASTEXITCODE -ne 0){throw 'As permissões dos backups não foram aplicadas completamente.'}
    # Retira privilégios de serviço que a aplicação não utiliza.
    & sc.exe privs HSGPonto SeChangeNotifyPrivilege | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Não foi possível limitar os privilégios do serviço.'}
    Set-NetFirewallRule -Name 'HSGPonto-Intranet' -RemoteAddress 'LocalSubnet' -Profile Domain,Private
    if(-not (Get-NetFirewallRule -Name 'HSGPonto-HTTPS' -ErrorAction SilentlyContinue)){
        New-NetFirewallRule -Name 'HSGPonto-HTTPS' -DisplayName 'HSG Ponto - HTTPS interno' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -Profile Domain,Private -RemoteAddress 'LocalSubnet' | Out-Null
    } else {Set-NetFirewallRule -Name 'HSGPonto-HTTPS' -RemoteAddress 'LocalSubnet' -Profile Domain,Private}
    Start-Service -Name HSGPonto
    $securityHealthy=$false
    for($securityAttempt=0;$securityAttempt -lt 20;$securityAttempt++){
        try {if((Invoke-RestMethod -Uri 'https://127.0.0.1:8443/health' -TimeoutSec 5).status -eq 'ok'){$securityHealthy=$true;break}}catch{Start-Sleep -Seconds 1}
    }
    if(-not $securityHealthy){throw 'A aplicação não passou na validação HTTPS após publicar.'}
    $securityPublished=$true
} catch {
    $securityFailure=$_.Exception.Message
    Stop-Service -Name HSGPonto -ErrorAction SilentlyContinue
    if(Test-Path -LiteralPath $securityOldRuntime){
        if((Test-Path -LiteralPath $securityRuntime) -and -not (Test-Path -LiteralPath $securityNextRuntime)){Move-Item -LiteralPath $securityRuntime -Destination $securityNextRuntime}
        if(-not (Test-Path -LiteralPath $securityRuntime)){Move-Item -LiteralPath $securityOldRuntime -Destination $securityRuntime}
    }
    if(Test-Path -LiteralPath "$securityPrevious\app"){
        Get-ChildItem -LiteralPath "$securityPrevious\app" | Copy-Item -Destination "$securityRoot\app" -Recurse -Force
    }
    & "$securityRuntime\python.exe" -X utf8 -u "$securityRoot\ops\run_security_task.py" "$securityStage\ops\rollback_security.py"
    Start-Service -Name HSGPonto
    throw "Publicação revertida. Motivo: $securityFailure"
}
if($securityPublished){
    & "$securityRuntime\python.exe" -X utf8 -u "$securityRoot\app\backup.py"
    if($LASTEXITCODE -ne 0){throw 'Aplicação publicada; o backup protegido posterior precisa ser verificado.'}
    Copy-Item -LiteralPath "$securityRoot\data\last-backup.json" -Destination "$securityRoot\ops\security-backup-after.json" -Force
    @{status='complete';url='https://127.0.0.1:8443';python='3.14.10';schema_version=7;service_account=$securityService.StartName;firewall_subnet='LocalSubnet';published_at=(Get-Date).ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath "$securityRoot\ops\security-deployment-result.json" -Encoding utf8
    Write-Output 'Publicação HTTPS concluída, serviço limitado e backup criptografado verificado.'
}
