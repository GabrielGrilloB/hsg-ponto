"""Backup SQL verificado, criptografado e com retenção controlada."""
import hashlib
import json
import re
from datetime import datetime,timedelta,timezone
from pathlib import Path

import pyodbc

from backup_crypto import encrypt_backup
from db import config
from secret_store import unprotect_bytes


def main():
    settings=config()
    root=Path(settings.get('application_root',r'C:\HSGPonto')).resolve()
    folder=(root/'backups').resolve()
    staging=(folder/'.staging').resolve()
    staging.mkdir(parents=True,exist_ok=True)
    if staging.parent!=folder:
        raise RuntimeError('Pasta de backup fora do destino autorizado.')
    name='HSGPonto_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'.bak'
    raw=staging/name
    protected=folder/(name+'.aes')
    key=unprotect_bytes(Path(settings['backup_key_file']).read_bytes())
    if len(key)!=32: raise RuntimeError('Chave de backup inválida.')
    connection=pyodbc.connect(settings['connection_string'],autocommit=True,timeout=8)
    try:
        connection.timeout=180
        cursor=connection.cursor()
        cursor.execute('DECLARE @path nvarchar(1000)=?; BACKUP DATABASE [HSGPonto] TO DISK=@path WITH INIT,CHECKSUM',str(raw))
        while cursor.nextset(): pass
        cursor.execute('DECLARE @path nvarchar(1000)=?; RESTORE VERIFYONLY FROM DISK=@path WITH CHECKSUM',str(raw))
        while cursor.nextset(): pass
    finally:
        connection.close()
    plain_sha=encrypt_backup(raw,protected,key)
    # O backup claro recém-criado só é removido após verificação SQL e AES-GCM.
    if raw.resolve().parent!=staging: raise RuntimeError('Arquivo temporário inesperado.')
    raw.unlink()
    cutoff=datetime.now(timezone.utc)-timedelta(days=14)
    pattern=re.compile(r'HSGPonto_\d{8}_\d{6}_\d{6}\.bak(?:\.aes)?\Z')
    for previous in folder.iterdir():
        if previous.is_file() and pattern.fullmatch(previous.name) and previous.resolve().parent==folder and datetime.fromtimestamp(previous.stat().st_mtime,timezone.utc)<cutoff:
            previous.unlink()
    with protected.open('rb') as encrypted_file:
        encrypted_sha=hashlib.file_digest(encrypted_file,'sha256').hexdigest()
    result={'status':'verified','encrypted':True,'encryption':'AES-256-GCM','file':protected.name,'created_at':datetime.now(timezone.utc).isoformat(),'bytes':protected.stat().st_size,'plaintext_sha256':plain_sha,'encrypted_sha256':encrypted_sha}
    (root/'data/last-backup.json').write_text(json.dumps(result),encoding='utf-8')
    print('Backup SQL e criptografia verificados: '+protected.name)


if __name__=='__main__':
    main()
