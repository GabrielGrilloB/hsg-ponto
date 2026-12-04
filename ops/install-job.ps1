$ErrorActionPreference='Stop'
$root='C:\HSGPonto'
$installSubnet=if($env:HSG_ALLOWED_SUBNET){$env:HSG_ALLOWED_SUBNET}else{'LocalSubnet'}
# Somente instalação nova. A migração da instalação existente usa Apply-Security.ps1.
if(Test-Path -LiteralPath "$root\private\config.json"){throw 'Instalação existente: use o procedimento de atualização, preservando a configuração privada.'}
if(-not $env:HSG_SETUP_CONNECTION){throw 'Defina HSG_SETUP_CONNECTION no ambiente da manutenção, com autenticação Windows.'}
try {
  if(-not (Get-Service -Name HSGPonto -ErrorAction SilentlyContinue)){
    & sc.exe create HSGPonto binPath= '"C:\HSGPonto\ops\HsgService.exe"' start= auto obj= 'NT SERVICE\HSGPonto' depend= 'MSSQL$SQLEXPRESS' | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Não foi possível registrar o serviço limitado.'}
  }
  $installIdentity=(Get-CimInstance Win32_Service -Filter "Name='HSGPonto'").StartName
  if($installIdentity -ne 'NT SERVICE\HSGPonto'){throw 'A conta do serviço deve ser NT SERVICE\HSGPonto.'}
  foreach($folder in @('logs','private','data','backups')) {New-Item -ItemType Directory -Path (Join-Path $root $folder) -Force | Out-Null}
  & icacls.exe $root /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' 'NT SERVICE\HSGPonto:(OI)(CI)RX' | Out-Null
  if($LASTEXITCODE -ne 0){throw 'Falha ao configurar permissões da aplicação'}
  & icacls.exe "$root\logs" /grant 'NT SERVICE\HSGPonto:(OI)(CI)M' | Out-Null
  & icacls.exe "$root\backups" /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' 'NT SERVICE\MSSQL$SQLEXPRESS:(OI)(CI)M' | Out-Null
  if($LASTEXITCODE -ne 0){throw 'Falha ao restringir o acesso aos backups.'}
  foreach($installPrivate in @('authority','backup','maintenance')){
    $installPrivatePath=Join-Path "$root\private" $installPrivate
    New-Item -ItemType Directory -Path $installPrivatePath -Force | Out-Null
    & icacls.exe $installPrivatePath /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Falha ao proteger uma pasta de segredos.'}
  }
  $env:HSG_CONFIG="$root\private\config.json"
  & "$root\runtime\python.exe" -u "$root\app\bootstrap.py"
  if($LASTEXITCODE -ne 0){throw 'Falha ao criar o banco e migrar os dados'}
  & icacls.exe "$root\private\initial-access.json" /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
  & "$root\runtime\python.exe" -X utf8 -u "$root\ops\provision_security.py"
  if($LASTEXITCODE -ne 0){throw 'Falha ao preparar a configuração HTTPS.'}
  & "$root\runtime\python.exe" -X utf8 -u "$root\ops\apply_security_database.py"
  if($LASTEXITCODE -ne 0){throw 'Falha ao aplicar os privilégios mínimos.'}
  Copy-Item -LiteralPath "$root\private\security-next.json" -Destination "$root\private\config.json" -Force
  Import-Certificate -FilePath "$root\data\pki\HSGPonto-RootCA.cer" -CertStoreLocation Cert:\LocalMachine\Root | Out-Null
  $rule=Get-NetFirewallRule -Name 'HSGPonto-Intranet' -ErrorAction SilentlyContinue
  if(-not $rule){New-NetFirewallRule -Name 'HSGPonto-Intranet' -DisplayName 'HSG Ponto - Redirecionamento interno' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8088 -Profile Domain,Private -RemoteAddress $installSubnet | Out-Null}
  if(-not (Get-NetFirewallRule -Name 'HSGPonto-HTTPS' -ErrorAction SilentlyContinue)){New-NetFirewallRule -Name 'HSGPonto-HTTPS' -DisplayName 'HSG Ponto - HTTPS interno' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -Profile Domain,Private -RemoteAddress $installSubnet | Out-Null}
  & sc.exe privs HSGPonto SeChangeNotifyPrivilege | Out-Null
  if($LASTEXITCODE -ne 0){throw 'Falha ao limitar os privilégios do serviço.'}
  $backupAction=New-ScheduledTaskAction -Execute "$root\runtime\python.exe" -Argument '-u C:\HSGPonto\app\backup.py' -WorkingDirectory $root
  $backupTrigger=New-ScheduledTaskTrigger -Daily -At '03:00'
  $backupSettings=New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
  Register-ScheduledTask -TaskName 'HSG Ponto - Backup diario' -Action $backupAction -Trigger $backupTrigger -User 'SYSTEM' -RunLevel Highest -Settings $backupSettings -Force | Out-Null
  & "$root\runtime\python.exe" -u "$root\app\backup.py"
  if($LASTEXITCODE -ne 0){throw 'O backup inicial não passou na verificação'}
  Start-Service HSGPonto
  $report=[ordered]@{status='installed';server=$env:COMPUTERNAME;database='HSGPonto';url=(Get-Content -LiteralPath "$root\private\config.json" -Raw | ConvertFrom-Json).canonical_url;timezone=(Get-TimeZone).Id;installed_at=(Get-Date).ToString('o');service=(Get-Service HSGPonto).Status.ToString();client_trust_distribution_required=$true;backup_recovery_export_required=$true}
  $report | ConvertTo-Json | Set-Content "$root\ops\install-result.json" -Encoding UTF8
} catch {
  @{status='failed';message=$_.Exception.Message} | ConvertTo-Json | Set-Content "$root\ops\install-result.json" -Encoding UTF8
  Write-Error $_
  exit 1
}
