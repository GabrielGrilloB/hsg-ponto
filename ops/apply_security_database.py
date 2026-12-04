"""Aplica somente o esquema/permissões da aplicação, preservando dados de negócio."""
import hashlib
import json
import os
import re
import socket
import sys
from pathlib import Path
import pyodbc

root=Path(r'C:\HSGPonto')
sys.path.insert(0,str(root/'updates/security/app'))
os.environ['HSG_CONFIG']=str(root/'private/security-next.json')
from db import connect,config,dump,initialize,rows


def snapshot(connection):
    tables={}
    for table in ('Records','RecordReasons','SourceRows','Imports'):
        # Os identificadores abaixo são constantes internas, nunca dados de formulário.
        order='record_id,reason_code' if table=='RecordReasons' else 'id'
        values=rows(connection.execute('SELECT * FROM dbo.'+table+' ORDER BY '+order))
        tables[table]={'count':len(values),'sha256':hashlib.sha256(dump(values).encode('utf-8')).hexdigest()}
    return tables


def main():
    with connect() as connection:
        before=snapshot(connection)
        credentials=[tuple(row) for row in connection.execute('SELECT id,password_hash,role,active,sector_id FROM dbo.Users ORDER BY id')]
        if connection.execute('SELECT MAX(version) FROM dbo.SchemaVersion').fetchone()[0] not in (6,7):
            raise RuntimeError('Versão de esquema inesperada; publicação interrompida.')
    initialize()
    master=pyodbc.connect(config()['connection_string'].replace('DATABASE=HSGPonto;','DATABASE=master;'),autocommit=True)
    try:
        script_path=root/'updates/security/ops/sql/002_minimum_privileges.sql'
        if not script_path.is_file(): script_path=root/'ops/sql/002_minimum_privileges.sql'
        script=script_path.read_text(encoding='utf-8')
        for batch in re.split(r'^GO\s*$',script,flags=re.MULTILINE|re.IGNORECASE):
            if batch.strip():
                cursor=master.execute(batch)
                while cursor.nextset(): pass
    finally:
        master.close()
    with connect() as connection:
        after=snapshot(connection)
        if before!=after: raise RuntimeError('Os dados de negócio mudaram durante a migração.')
        if credentials!=[tuple(row) for row in connection.execute('SELECT id,password_hash,role,active,sector_id FROM dbo.Users ORDER BY id')]:
            raise RuntimeError('Credenciais ou vínculos foram alterados inesperadamente.')
        connection.execute("INSERT dbo.Audit(action,username,server_machine,outcome,after_json) VALUES('security_policy',N'Manutenção Windows',?,'success',?)",socket.gethostname(),dump({'schema_version':7,'argon2id_migration':'on_successful_login','idle_minutes':30,'password_minimum_new':12,'tls_required':True}))
        result={'status':'complete','schema_version':7,'business_data_preserved':True,'existing_passwords_preserved':True,'roles_and_sectors_preserved':True,'sessions_invalidated':True,'tables':after,'user_count':len(credentials)}
    (root/'ops/security-database-result.json').write_text(dump(result),encoding='utf-8')
    print(dump({key:result[key] for key in ('status','schema_version','business_data_preserved','existing_passwords_preserved')}))


if __name__=='__main__':
    main()
