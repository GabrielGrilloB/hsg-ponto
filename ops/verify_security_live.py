"""Verifica a instalação sem alterar justificativas ou redefinir senhas."""
import hashlib
import http.cookiejar
import json
import os
import secrets
import socket
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

import openpyxl
import pyodbc

ROOT=Path(r'C:\HSGPonto')
sys.path.insert(0,str(ROOT/'app'))
os.environ['HSG_CONFIG']=str(ROOT/'private/config.json')
from db import config,connect,dump,rows
from security import verify_password
from backup_crypto import decrypt_backup
from secret_store import unprotect_bytes


def snapshot(connection):
    result={}
    for table in ('Records','RecordReasons','SourceRows','Imports'):
        order='record_id,reason_code' if table=='RecordReasons' else 'id'
        result[table]=hashlib.sha256(dump(rows(connection.execute('SELECT * FROM dbo.'+table+' ORDER BY '+order))).encode()).hexdigest()
    return result


def main():
    checks=[]
    def check(condition,label):
        if not condition: raise AssertionError(label)
        checks.append(label)
    settings=config()
    ca=ROOT/'data/pki/HSGPonto-RootCA.pem'
    context=ssl.create_default_context(cafile=str(ca))
    base=settings['canonical_url'].rstrip('/')
    def opener():
        return urllib.request.build_opener(urllib.request.HTTPSHandler(context=context),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(client,path,method='GET',value=None,headers=None):
        req=urllib.request.Request(base+path,data=json.dumps(value).encode() if value is not None else None,method=method,headers={'Content-Type':'application/json',**(headers or {})})
        try:
            with client.open(req,timeout=15) as response: return response.status,response.read(),response.headers
        except urllib.error.HTTPError as error: return error.code,error.read(),error.headers
    client=opener()
    status,body,headers=request(client,'/health')
    check(status==200 and json.loads(body)['status']=='ok','HTTPS responde com certificado e nome verificados')
    _,_,headers=request(client,'/')
    check(headers['X-Content-Type-Options']=='nosniff' and headers['X-Frame-Options']=='DENY','Cabeçalhos de proteção ativos')
    check("script-src 'self'" in headers['Content-Security-Policy'] and headers['Strict-Transport-Security']=='max-age=31536000','CSP e HSTS ativos')
    status,body,headers=request(client,'/api/session')
    check(status==200 and json.loads(body)['user'] is None and headers['Cache-Control']=='no-store','Nova abertura exige login e não usa cache de dados')
    check(request(client,'/api/records')[0]==401,'Dados não são expostos sem autenticação')
    check(request(client,'/api/session',headers={'Host':'host-externo.invalid'})[0]==400,'Host inesperado é recusado em produção')
    public=json.loads((ROOT/'private/config.json').read_text(encoding='utf-8-sig'))
    check('secret_key' not in public and 'connection_string' not in public,'Segredos removidos do JSON público')
    with connect() as connection:
        before=snapshot(connection)
        total=connection.execute("SELECT COUNT(*) FROM dbo.Records WHERE status<>'cancelled'").fetchone()[0]
        users=rows(connection.execute('SELECT id,username,password_hash,role,sector_id FROM dbo.Users'))
        connection.execute(r"EXECUTE AS LOGIN=N'NT SERVICE\HSGPonto'")
        try:
            permission=connection.execute("SELECT IS_SRVROLEMEMBER('sysadmin'),IS_MEMBER('db_owner'),HAS_PERMS_BY_NAME(DB_NAME(),'DATABASE','ALTER'),HAS_PERMS_BY_NAME('dbo.Audit','OBJECT','DELETE')").fetchone()
            check(tuple(permission)==(0,0,0,0),'Conta real do serviço sem administração ou exclusão de auditoria')
        finally: connection.execute('REVERT')
    accounts=[]
    source=ROOT/'private/usuarios-fonte.xlsx'
    if source.exists():
        book=openpyxl.load_workbook(source,read_only=True,data_only=True)
        for number,values in enumerate(book.worksheets[0].iter_rows(values_only=True),1):
            if number==1 or not any(value is not None for value in values): continue
            login,password,_,_=values
            user=next((item for item in users if item['username'].casefold()==login.casefold()),None)
            if not user or not verify_password(user['password_hash'],password)[0]:
                accounts.append({'username':login,'status':'preserved_without_login','reason':'Credencial atual diferente da origem histórica; nenhuma tentativa realizada.'})
                continue
            browser=opener()
            _,session,_=request(browser,'/api/session')
            csrf=json.loads(session)['csrf']
            status,data,login_headers=request(browser,'/api/login','POST',{'username':login,'password':password},{'X-CSRF-Token':csrf})
            check(status==200,'Login HTTPS preservado: '+login)
            data=json.loads(data)
            auth={'Authorization':'Bearer '+data['access_token'],'X-CSRF-Token':data['csrf']}
            status,listing,_=request(browser,'/api/records?page_size=1',headers=auth)
            check(status==200,'Consulta autenticada: '+login)
            options=json.loads(request(browser,'/api/options',headers=auth)[1])
            if user['role']=='reader':
                check(json.loads(listing)['total']==total and len(options['sectors'])>1,'Diretoria continua com consulta global')
                check(request(browser,'/api/records','POST',{},auth)[0]==403 and request(browser,'/api/users',headers=auth)[0]==403,'Diretoria sem escrita ou administração')
            elif user['role']=='editor':
                check(len(options['sectors'])==1 and options['sectors'][0]['id']==user['sector_id'],'Isolamento de setor em produção: '+login)
            check(request(browser,'/api/logout','POST',None,auth)[0]==200 and request(browser,'/api/records',headers=auth)[0]==401,'Logout revoga token: '+login)
            accounts.append({'username':login,'status':'passed','role':user['role']})
        book.close()
    with connect() as connection:
        check(snapshot(connection)==before,'Validação real preservou todos os dados de negócio')
        algorithms={}
        for (encoded,) in connection.execute('SELECT password_hash FROM dbo.Users'):
            algorithm='argon2id' if encoded.startswith('$argon2id$') else encoded.split('$',1)[0]
            algorithms[algorithm]=algorithms.get(algorithm,0)+1
    tls12=ssl.create_default_context(cafile=str(ca))
    tls12.minimum_version=ssl.TLSVersion.TLSv1_2
    tls12.maximum_version=ssl.TLSVersion.TLSv1_2
    with socket.create_connection(('127.0.0.1',8443),timeout=8) as raw:
        with tls12.wrap_socket(raw,server_hostname='127.0.0.1') as secure:
            check(secure.version()=='TLSv1.2','TLS 1.2 disponível com certificado validado')
    # Restauração de verdade em base separada, seguida de comparação dos dados.
    metadata=json.loads((ROOT/'data/last-backup.json').read_text())
    protected=ROOT/'backups'/metadata['file']
    check(metadata['encrypted'] and metadata['status']=='verified','Último backup SQL é criptografado e verificado')
    clear=ROOT/'backups/.staging'/('RestoreTest_'+secrets.token_hex(6)+'.bak')
    key=unprotect_bytes(Path(settings['backup_key_file']).read_bytes())
    master=pyodbc.connect(settings['connection_string'].replace('DATABASE=HSGPonto;','DATABASE=master;'),autocommit=True)
    restore_started=False
    try:
        if master.execute("SELECT DB_ID(N'HSGPonto_Restauracao_QA')").fetchone()[0] is not None: raise RuntimeError('A base de restauração já existe; nenhuma alteração foi realizada.')
        check(decrypt_backup(protected,key,clear)==metadata['plaintext_sha256'],'Backup protegido autentica e descriptografa corretamente')
        cursor=master.execute('DECLARE @path nvarchar(1000)=?; RESTORE VERIFYONLY FROM DISK=@path WITH CHECKSUM',str(clear))
        while cursor.nextset(): pass
        logical=rows(master.execute('DECLARE @path nvarchar(1000)=?; RESTORE FILELISTONLY FROM DISK=@path',str(clear)))
        check({item['LogicalName'] for item in logical}=={'HSGPonto','HSGPonto_log'},'Arquivos lógicos do backup conferidos')
        data_root=Path(master.execute("SELECT CONVERT(nvarchar(1000),SERVERPROPERTY('InstanceDefaultDataPath'))").fetchone()[0]).resolve()
        data_file=(data_root/'HSGPonto_Restauracao_QA.mdf').resolve()
        log_file=(data_root/'HSGPonto_Restauracao_QA_log.ldf').resolve()
        if data_file.parent!=data_root or log_file.parent!=data_root or data_file.exists() or log_file.exists(): raise RuntimeError('Destino de restauração fora do esperado ou já existente.')
        restore_started=True
        cursor=master.execute("DECLARE @path nvarchar(1000)=?,@data nvarchar(1000)=?,@log nvarchar(1000)=?; RESTORE DATABASE [HSGPonto_Restauracao_QA] FROM DISK=@path WITH MOVE N'HSGPonto' TO @data,MOVE N'HSGPonto_log' TO @log,RECOVERY",str(clear),str(data_file),str(log_file))
        while cursor.nextset(): pass
        restored=pyodbc.connect(settings['connection_string'].replace('DATABASE=HSGPonto;','DATABASE=HSGPonto_Restauracao_QA;'),autocommit=True)
        try: check(snapshot(restored)==before,'Restauração SQL real reproduz integralmente as justificativas e a origem')
        finally: restored.close()
    finally:
        if restore_started and master.execute("SELECT DB_ID(N'HSGPonto_Restauracao_QA')").fetchone()[0] is not None:
            master.execute('ALTER DATABASE [HSGPonto_Restauracao_QA] SET SINGLE_USER WITH ROLLBACK IMMEDIATE')
            master.execute('DROP DATABASE [HSGPonto_Restauracao_QA]')
        master.close()
        if clear.exists() and clear.resolve().parent==(ROOT/'backups/.staging').resolve(): clear.unlink()
    result={'status':'passed','check_count':len(checks),'checks':checks,'verified_accounts':accounts,'password_algorithms':algorithms,'business_data_preserved':True,'real_restore_passed':True,'restore_database_removed':True,'canonical_url':base,'python_version':sys.version.split()[0]}
    (ROOT/'ops/security-live-result.json').write_text(dump(result),encoding='utf-8')
    print(dump({'status':'passed','checks':len(checks),'accounts_verified':sum(item['status']=='passed' for item in accounts),'real_restore_passed':True,'business_data_preserved':True}))


if __name__=='__main__':
    main()
