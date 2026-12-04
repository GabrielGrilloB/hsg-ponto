import hashlib
import json
import os
import re
import secrets
from datetime import date
from pathlib import Path

import pyodbc
from secret_store import write_secrets
from security import hash_password

ROOT = Path(r'C:\HSGPonto')
DATABASE = 'HSGPonto'


def main():
    # Somente a instalação inicial usa uma conexão de manutenção, fornecida no ambiente.
    master_string=os.environ.get('HSG_SETUP_CONNECTION')
    if not master_string:
        raise RuntimeError('Defina HSG_SETUP_CONNECTION no ambiente da instalação.')
    if not re.search(r'(?i)(?:^|;)\s*Trusted_Connection\s*=\s*yes\s*(?:;|$)',master_string) or re.search(r'(?i)(?:^|;)\s*(?:UID|PWD|User ID|Password)\s*=',master_string):
        raise RuntimeError('Use autenticação Windows na instalação; a aplicação não utiliza uma conta SQL administrativa.')
    for folder in ('private','data','data/sources','backups','logs'):
        (ROOT/folder).mkdir(parents=True,exist_ok=True)
    config_path = ROOT/'private/config.json'
    with pyodbc.connect(master_string,autocommit=True,timeout=8) as admin:
        exists = admin.execute('SELECT DB_ID(?)',DATABASE).fetchone()[0]
        if exists is not None and not config_path.exists():
            raise RuntimeError('Já existe um banco HSGPonto sem a configuração desta instalação. Nada foi alterado.')
        if exists is None:
            admin.execute('CREATE DATABASE [HSGPonto]')
            admin.execute('ALTER DATABASE [HSGPonto] SET RECOVERY SIMPLE')
            admin.execute('ALTER DATABASE [HSGPonto] SET READ_COMMITTED_SNAPSHOT ON')
        if not admin.execute('SELECT 1 FROM sys.server_principals WHERE name=?',r'NT SERVICE\HSGPonto').fetchone():
            admin.execute(r'CREATE LOGIN [NT SERVICE\HSGPonto] FROM WINDOWS')
    if not config_path.exists():
        vault=ROOT/'private/web-secrets.dpapi'
        write_secrets(vault,{'connection_string':master_string.replace('DATABASE=master','DATABASE=HSGPonto'),'secret_key':secrets.token_hex(48)})
        settings = {'protected_secrets_file':str(vault),'host':'0.0.0.0','port':8443,'secure_cookie':True,'require_https':True,'log_dir':str(ROOT/'logs')}
        config_path.write_text(json.dumps(settings,indent=2),encoding='utf-8')
    os.environ['HSG_CONFIG'] = str(config_path)
    from db import connect, initialize, dump
    from migrate import migrate
    initialize()
    with connect() as connection:
        connection.execute("IF NOT EXISTS(SELECT 1 FROM dbo.Sectors WHERE name=N'Almoxarifado') INSERT dbo.Sectors(name) VALUES(N'Almoxarifado')")
        connection.execute(r"IF NOT EXISTS(SELECT 1 FROM sys.database_principals WHERE name=N'NT SERVICE\HSGPonto') CREATE USER [NT SERVICE\HSGPonto] FOR LOGIN [NT SERVICE\HSGPonto]")
        connection.execute("IF NOT EXISTS(SELECT 1 FROM sys.database_principals WHERE name='hsg_web') CREATE ROLE hsg_web")
        connection.execute(r"IF NOT EXISTS(SELECT 1 FROM sys.database_role_members m JOIN sys.database_principals r ON r.principal_id=m.role_principal_id JOIN sys.database_principals u ON u.principal_id=m.member_principal_id WHERE r.name=N'hsg_web' AND u.name=N'NT SERVICE\HSGPonto') ALTER ROLE hsg_web ADD MEMBER [NT SERVICE\HSGPonto]")
        permissions = {'Sectors':'SELECT','Employees':'SELECT,INSERT','Reasons':'SELECT','Users':'SELECT,INSERT,UPDATE','Records':'SELECT,INSERT,UPDATE','RecordReasons':'SELECT,INSERT,DELETE','SourceRows':'SELECT','Imports':'SELECT','Audit':'SELECT,INSERT','AuthThrottle':'SELECT,INSERT,UPDATE,DELETE','AccessSessions':'SELECT,INSERT,UPDATE,DELETE','SchemaVersion':'SELECT'}
        for table, grants in permissions.items():
            connection.execute('GRANT '+grants+' ON dbo.'+table+' TO hsg_web')
        if connection.execute('SELECT COUNT(*) FROM dbo.Users').fetchone()[0] == 0:
            initial = secrets.token_urlsafe(18)
            connection.execute('INSERT dbo.Users(username,display_name,password_hash,role,must_change) VALUES(?,?,?,?,0)','admin','Administrador HSG',hash_password(initial),'admin')
            (ROOT/'private/initial-access.json').write_text(json.dumps({'username':'admin','password':initial,'url':'https://127.0.0.1:8443','must_change':False}),encoding='utf-8')
    source = ROOT/'data/source.xlsx'
    if source.is_file():
        original = os.environ.get('HSG_SOURCE_LABEL', source.name)
        report = migrate(source,ROOT/'data/sources',original,date.today())
        (ROOT/'data/migration-report.json').write_text(dump(report),encoding='utf-8')
        print(dump({'database':DATABASE,'records':report['records'],'review_records':report['review_records'],'archived_rows':report['archived_rows'],'sha256':report['sha256'],'already_imported':report['already_imported']}))
    else:
        print(dump({'database':DATABASE,'status':'initialized','migration':'not_requested'}))



if __name__=='__main__':
    main()
