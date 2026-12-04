"""Restaura a configuração anterior se a publicação falhar, sem imprimir segredos."""
import json
import sys
from pathlib import Path
import pyodbc

root=Path(r'C:\HSGPonto')
sys.path.insert(0,str(root/'updates/security/app'))
from secret_store import read_secrets,unprotect_bytes

original=unprotect_bytes((root/'private/maintenance/config-before-security.dpapi').read_bytes())
settings=json.loads(original.decode('utf-8-sig'))
secret=read_secrets(settings['protected_secrets_file']) if settings.get('protected_secrets_file') else settings
connection=pyodbc.connect(secret['connection_string'],autocommit=True)
try:
    connection.execute('GRANT SELECT,INSERT,DELETE ON dbo.LoginAttempts TO hsg_web')
finally:
    connection.close()
(root/'private/config.json').write_bytes(original)
print('Configuração anterior restaurada; dados de negócio e auditoria preservados.')
