"""Validação isolada. Nunca cria registros de teste no banco de produção."""
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pyodbc
pyodbc.pooling=False  # Testes com EXECUTE AS não reutilizam conexões impersonadas.
from werkzeug.security import generate_password_hash

ROOT=Path(r'C:\HSGPonto')
STAGE=Path(os.environ.get('HSG_TEST_APP_DIR',ROOT/'updates/security/app'))
if not STAGE.is_dir(): STAGE=ROOT/'app'
sys.path.insert(0,str(STAGE))
from secret_store import write_secrets

CHECKS=[]
def check(condition,label):
    if not condition: raise AssertionError(label)
    CHECKS.append(label)


def main():
    next_config=json.loads((ROOT/'private/config.json').read_text(encoding='utf-8-sig'))
    if not next_config.get('protected_secrets_file'):
        next_config=json.loads((ROOT/'private/security-next.json').read_text(encoding='utf-8'))
    from secret_store import read_secrets
    production=read_secrets(next_config['protected_secrets_file'])
    master_string=production['connection_string'].replace('DATABASE=HSGPonto;','DATABASE=master;')
    master=pyodbc.connect(master_string,autocommit=True)
    created=False
    folder=Path(tempfile.mkdtemp(prefix='security-qa-',dir=ROOT/'private/maintenance')).resolve()
    if folder.parent!=(ROOT/'private/maintenance').resolve(): raise RuntimeError('Destino de teste inesperado.')
    report={'status':'failed','checks':CHECKS}
    try:
        if master.execute("SELECT DB_ID(N'HSGPonto_Seguranca_QA')").fetchone()[0] is not None:
            raise RuntimeError('O banco isolado já existe; nada foi removido.')
        master.execute('CREATE DATABASE [HSGPonto_Seguranca_QA]')
        created=True
        secret_path=folder/'settings.dpapi'
        write_secrets(secret_path,{'connection_string':production['connection_string'].replace('DATABASE=HSGPonto;','DATABASE=HSGPonto_Seguranca_QA;'),'secret_key':secrets.token_hex(48)})
        qa=dict(next_config,protected_secrets_file=str(secret_path),session_cookie_name='hsg_security_qa')
        qa_path=folder/'config.json'
        qa_path.write_text(json.dumps(qa),encoding='utf-8')
        os.environ['HSG_CONFIG']=str(qa_path)
        from db import connect,initialize,rows,dump
        import app as application_module
        from security import hash_password,verify_password,validate_workbook,password_problem
        from backup_crypto import encrypt_backup,decrypt_backup
        from cryptography.exceptions import InvalidTag

        with connect() as connection:
            previous_schema=ROOT/'updates/security/previous/app/schema.sql'
            connection.execute((previous_schema if previous_schema.is_file() else ROOT/'app/schema.sql').read_text(encoding='utf-8'))
            check(connection.execute('SELECT MAX(version) FROM dbo.SchemaVersion').fetchone()[0] in (6,7),'Base isolada preparada para a migração de segurança')
        initialize()
        initialize()
        with connect() as connection:
            check(connection.execute('SELECT MAX(version) FROM dbo.SchemaVersion').fetchone()[0]==7,'Migração 7 idempotente e completa')
        privilege_file=ROOT/'updates/security/ops/sql/002_minimum_privileges.sql'
        if not privilege_file.is_file(): privilege_file=ROOT/'ops/sql/002_minimum_privileges.sql'
        privilege_script=privilege_file.read_text(encoding='utf-8').replace('USE [HSGPonto];','USE [HSGPonto_Seguranca_QA];')
        for batch in re.split(r'^GO\s*$',privilege_script,flags=re.MULTILINE|re.IGNORECASE):
            if batch.strip():
                cursor=master.execute(batch)
                while cursor.nextset(): pass

        password='ValidacaoSegura2026!'
        legacy_password='Legado6!'
        with connect() as connection:
            alpha=connection.execute("INSERT dbo.Sectors(name) OUTPUT INSERTED.id VALUES(N'Setor ALFA')").fetchone()[0]
            beta=connection.execute("INSERT dbo.Sectors(name) OUTPUT INSERTED.id VALUES(N'Setor BETA')").fetchone()[0]
            ids={}
            for username,role,sector in [('qa-admin','admin',None),('qa-editor','editor',alpha),('qa-reader','reader',None),('qa-idle','reader',None),('qa-locked','reader',None),('qa-legacy','reader',None)]:
                encoded=generate_password_hash(legacy_password) if username=='qa-legacy' else hash_password(password)
                ids[username]=connection.execute('INSERT dbo.Users(username,display_name,password_hash,role,sector_id) OUTPUT INSERTED.id VALUES(?,?,?,?,?)',username,username,encoded,role,sector).fetchone()[0]
            record_ids=[]
            for sector,name,status in [(alpha,'PESSOA ALFA','registered'),(beta,'PESSOA BETA','review')]:
                identifier=connection.execute("INSERT dbo.Records(event_date,sector_id,employee_name,observation,supervisor,status) OUTPUT INSERTED.id VALUES('2026-12-03',?,?,?,?,?)",sector,name,'Banco de horas','RESPONSÁVEL',status).fetchone()[0]
                connection.execute("INSERT dbo.RecordReasons(record_id,reason_code) VALUES(?,'banco_horas')",identifier)
                record_ids.append(identifier)

        # A API é testada com as permissões reais da conta do serviço.
        original_connect=connect
        @contextmanager
        def runtime_connect():
            with original_connect() as connection:
                connection.execute(r"EXECUTE AS LOGIN=N'NT SERVICE\HSGPonto'")
                try: yield connection
                finally: connection.execute('REVERT')
        application_module.connect=runtime_connect
        application=application_module.create_app()
        def call(client,path,method='GET',value=None,headers=None,address='192.0.2.85',**extra):
            return client.open(path,method=method,json=value,headers=headers or {},base_url='https://localhost:8443',environ_overrides={'REMOTE_ADDR':address},**extra)
        def login(username,secret=password,client=None,address='192.0.2.85'):
            client=client or application.test_client()
            csrf=call(client,'/api/session',address=address).json['csrf']
            response=call(client,'/api/login','POST',{'username':username,'password':secret},{'X-CSRF-Token':csrf},address)
            return client,response
        def authorized(response):
            return {'Authorization':'Bearer '+response.json['access_token'],'X-CSRF-Token':response.json['csrf']}

        admin,admin_login=login('qa-admin')
        editor,editor_login=login('qa-editor')
        reader,reader_login=login('qa-reader')
        check(all(item.status_code==200 for item in (admin_login,editor_login,reader_login)),'Administrador, técnico/editor e leitor entram com as permissões reais do serviço')
        ah,eh,rh=map(authorized,(admin_login,editor_login,reader_login))
        check(not any(item.json['user']['must_change'] for item in (admin_login,editor_login,reader_login)),'Sem troca obrigatória na primeira entrada')
        cookie=reader_login.headers.get('Set-Cookie','')
        check('Secure' in cookie and 'HttpOnly' in cookie and 'SameSite=Strict' in cookie,'Cookie anônimo protegido em HTTPS')
        check(call(reader,'/api/records').status_code==401,'Cookie sozinho não autentica outra abertura')
        check(call(reader,'/api/records?access_token='+reader_login.json['access_token']).status_code==401,'Token em URL não autentica')
        check(call(reader,'/api/records',headers=rh).json['total']==2,'Leitor consulta todos os setores')
        check(call(editor,'/api/records',headers=eh).json['total']==1,'Técnico/editor consulta somente seu setor')
        check(call(editor,'/api/records?sector='+str(beta),headers=eh).status_code==403,'Filtro de outro setor é recusado pelo servidor')
        check(call(editor,'/api/records/'+str(record_ids[1]),headers=eh).status_code==404,'Acesso direto a outro setor é recusado')
        check(len(call(reader,'/api/options',headers=rh).json['sectors'])==2,'Leitor recebe opções de todos os setores')
        check(len(call(reader,'/api/stats',headers=rh).json['by_sector'])==2,'Indicadores globais do leitor preservados')
        exported=call(reader,'/api/export',headers=rh)
        check(exported.status_code==200 and 'PESSOA BETA' in exported.get_data(as_text=True),'Exportação global preservada')
        check(call(reader,'/api/review-count',headers=rh).json['total']==2,'Contador inclui registrados e pendências')
        for method,path in [('POST','/api/records'),('PUT','/api/records/1'),('POST','/api/records/1/cancel'),('GET','/api/users'),('POST','/api/users'),('PUT','/api/users/1'),('GET','/api/imports')]:
            response=call(reader,path,method,{} if method!='GET' else None,rh)
            check(response.status_code==403,method+' '+path+': leitor sem escrita ou administração')
        data={'sector_id':alpha,'event_date':'2020-01-01','employee_name':'CADASTRO ALFA','observation':'Banco de horas','supervisor':'RESP ALFA','reasons':['banco_horas'],'status':'registered','review_note':''}
        check(call(editor,'/api/records','POST',data,{'Authorization':eh['Authorization']}).status_code==403,'CSRF ausente recusado')
        check(call(editor,'/api/records','POST',data,{**eh,'Origin':'https://host-invasor.invalid'}).status_code==403,'Origem externa recusada')
        created_record=call(editor,'/api/records','POST',data,{**eh,'Origin':'https://localhost:8443'})
        check(created_record.status_code==201,'Editor cadastra no setor com origem válida')
        check(created_record.json['event_date']!='2020-01-01','Data do editor continua automática no servidor')
        new_id=created_record.json['id']
        check(call(editor,'/api/records/'+str(new_id),'PUT',dict(data,version=1),eh).status_code==403,'Editor continua sem editar depois de salvar')
        check(call(editor,'/api/records/'+str(new_id)+'/cancel','POST',{'note':'Teste','version':1},eh).status_code==403,'Editor continua sem cancelar')
        check(call(editor,'/api/records','POST',dict(data,sector_id=beta),eh).status_code==403,'Setor forjado recusado')
        check(call(editor,'/api/records','POST',dict(data,sector_id=True),eh).status_code==400,'Booleano não é aceito como ID de setor')
        for observation in ('','  ','null','Texto\x00inválido'):
            check(call(editor,'/api/records','POST',dict(data,observation=observation),eh).status_code==400,'Observação inválida recusada: '+repr(observation))
        check(call(editor,'/api/records','POST',dict(data,reasons=["banco_horas'); DROP TABLE dbo.Users;--"]),eh).status_code==400,'Código de motivo malicioso recusado')
        confirmed=call(admin,'/api/records/'+str(new_id),'PUT',dict(data,event_date=created_record.json['event_date'],status='reviewed',version=1),ah)
        check(confirmed.status_code==200 and confirmed.json['status']=='reviewed','Administrador confere sem nota obrigatória')
        check(call(admin,'/api/records/'+str(new_id),'PUT',dict(data,version=1),ah).status_code==409,'Conflito de edição preservado')
        check(call(admin,'/api/records/'+str(new_id)+'/cancel','POST',{'note':'Cancelamento de teste','version':2},ah).status_code==200,'Cancelamento administrativo preservado')
        multipart=reader.open('/api/records',method='POST',data={'arquivo':'teste'},content_type='multipart/form-data',headers=rh,base_url='https://localhost:8443')
        check(multipart.status_code==415,'Upload HTTP é recusado: aplicação não possui esse recurso')
        oversized=reader.open('/api/login',method='POST',data='x'*131073,content_type='application/json',headers={'X-CSRF-Token':call(reader,'/api/session').json['csrf']},base_url='https://localhost:8443')
        check(oversized.status_code==413,'Corpo maior que 128 KB recusado')
        check(reader.get('/api/session',base_url='https://host-invasor.invalid').status_code==400,'Host externo recusado')
        check(reader.get('/api/session',base_url='http://localhost:8443').status_code==426,'Aplicação não responde autenticação em HTTP')

        # SQL Injection: entradas continuam sendo valores, nunca código SQL.
        intruder,injection=login("' OR 1=1;--",'senha-inválida',address='192.0.2.86')
        check(injection.status_code==401,'SQL Injection no login não autentica')
        search=call(reader,"/api/records?q=%27%20OR%201%3D1%3B%20DROP%20TABLE%20dbo.Users%3B--",headers=rh)
        check(search.status_code==200 and search.json['total']==0,'SQL Injection na busca não altera a consulta')
        with connect() as connection:
            check(connection.execute('SELECT COUNT(*) FROM dbo.Users').fetchone()[0]==6,'Tabela de usuários íntegra após injeções')
        malicious='<img src=x onerror=alert(1)> & <script>alert(2)</script>'
        saved=call(editor,'/api/records','POST',dict(data,employee_name=malicious,observation=malicious),eh)
        check(saved.status_code==201 and saved.json['observation']==malicious,'Conteúdo HTML é armazenado como texto para escape na interface')
        check("script-src 'self'" in call(reader,'/',headers=rh).headers['Content-Security-Policy'],'CSP impede execução de scripts inline')

        # Migração sem conhecer nem redefinir as senhas existentes.
        legacy,legacy_login=login('qa-legacy',legacy_password)
        check(legacy_login.status_code==200,'Senha legada curta continua válida para login')
        with connect() as connection:
            encoded=connection.execute('SELECT password_hash FROM dbo.Users WHERE id=?',ids['qa-legacy']).fetchone()[0]
            check(encoded.startswith('$argon2id$') and verify_password(encoded,legacy_password)[0],'Scrypt migra para Argon2id após autenticação correta')
        check(hash_password(password)!=hash_password(password),'Salt aleatório individual por hash')
        user_payload={'username':'qa-new-reader','display_name':'Leitor novo','role':'reader','password':'Ab9!x'}
        check(call(admin,'/api/users','POST',user_payload,ah).status_code==400,'Senha nova com cinco caracteres recusada')
        check(password_problem('123456789012') is not None,'Senha comum é recusada')
        new_user=call(admin,'/api/users','POST',dict(user_payload,password='Ab9!xY',sector_id=beta),ah)
        check(new_user.status_code==201,'Administrador cria leitor com senha de seis caracteres')
        with connect() as connection:
            check(connection.execute('SELECT sector_id FROM dbo.Users WHERE id=?',new_user.json['id']).fetchone()[0] is None,'Leitor permanece global sem setor')
        check(login('qa-new-reader','Ab9!xY')[1].status_code==200,'Senha de seis caracteres autentica a nova conta')
        second_reader,second_login=login('qa-reader')
        changed_password='Cd8@zW'
        for client,headers,profile in ((reader,rh,'Leitor'),(editor,eh,'Editor'),(admin,ah,'Administrador')):
            check(call(client,'/api/password','POST',{'current_password':password,'new_password':changed_password},headers).status_code==404,profile+' não acessa a rota removida de troca de senha')
        check(call(reader,'/api/records',headers=rh).status_code==200,'Tentativa na rota removida preserva a sessão e a senha')
        check(call(reader,'/api/users/'+str(ids['qa-reader']),'PUT',{'role':'reader','active':True,'password':changed_password},rh).status_code==403,'Leitor não redefine a própria senha pela API administrativa')
        check(call(editor,'/api/users/'+str(ids['qa-editor']),'PUT',{'role':'editor','active':True,'sector_id':alpha,'password':changed_password},eh).status_code==403,'Editor não redefine a própria senha pela API administrativa')
        check(call(admin,'/api/users/'+str(ids['qa-reader']),'PUT',{'role':'reader','active':True,'password':'Ab9!x'},ah).status_code==400,'Reset administrativo recusa senha com cinco caracteres')
        check(call(admin,'/api/users/'+str(ids['qa-reader']),'PUT',{'role':'reader','active':True,'password':changed_password},ah).status_code==200,'Somente administrador redefine senha, aceitando seis caracteres')
        check(call(reader,'/api/records',headers=rh).status_code==401,'Reset administrativo revoga a sessão antiga')
        check(call(second_reader,'/api/records',headers=authorized(second_login)).status_code==401,'Reset administrativo revoga outras sessões da conta')
        check(login('qa-reader',password)[1].status_code==401 and login('qa-reader',changed_password)[1].status_code==200,'Após reset somente a nova senha definida pelo administrador autentica')

        idle,idle_login=login('qa-idle')
        ih=authorized(idle_login)
        token_hash=hashlib.sha256(idle_login.json['access_token'].encode()).hexdigest()
        with connect() as connection:
            connection.execute('UPDATE dbo.AccessSessions SET last_seen_at=DATEADD(minute,-20,SYSUTCDATETIME()) WHERE token_hash=?',token_hash)
            prior=connection.execute('SELECT last_seen_at FROM dbo.AccessSessions WHERE token_hash=?',token_hash).fetchone()[0]
        check(call(idle,'/api/review-count',headers=ih).status_code==200,'Atualização automática funciona dentro do limite')
        with connect() as connection:
            check(connection.execute('SELECT last_seen_at FROM dbo.AccessSessions WHERE token_hash=?',token_hash).fetchone()[0]==prior,'Atualização automática não renova inatividade')
        check(call(idle,'/api/records',headers={**ih,'X-HSG-Activity':'1'}).status_code==200,'Atividade interativa aceita')
        with connect() as connection:
            check(connection.execute('SELECT last_seen_at FROM dbo.AccessSessions WHERE token_hash=?',token_hash).fetchone()[0]>prior,'Atividade interativa renova o prazo no servidor')
            connection.execute('UPDATE dbo.AccessSessions SET last_seen_at=DATEADD(minute,-31,SYSUTCDATETIME()) WHERE token_hash=?',token_hash)
        check(call(idle,'/api/records',headers={**ih,'X-HSG-Activity':'1'}).status_code==401,'Sessão inativa por 30 minutos não pode ser reativada')
        idle,idle_login=login('qa-idle')
        ih=authorized(idle_login)
        token_hash=hashlib.sha256(idle_login.json['access_token'].encode()).hexdigest()
        with connect() as connection:
            connection.execute('UPDATE dbo.AccessSessions SET expires_at=DATEADD(second,-1,SYSUTCDATETIME()) WHERE token_hash=?',token_hash)
        check(call(idle,'/api/records',headers=ih).status_code==401,'Prazo absoluto da sessão também é respeitado')
        idle,idle_login=login('qa-idle')
        ih=authorized(idle_login)
        check(call(idle,'/api/logout','POST',headers=ih).status_code==200 and call(idle,'/api/records',headers=ih).status_code==401,'Logout invalida o token no banco')

        # Cinco falhas por conta bloqueiam também quando o IP muda.
        for attempt in range(5):
            check(login('qa-locked','SenhaIncorreta2026!',address='192.0.2.90')[1].status_code==401,'Falha de autenticação contabilizada '+str(attempt+1))
        blocked=login('qa-locked',password,address='192.0.2.91')[1]
        check(blocked.status_code==429 and blocked.headers['Retry-After']=='900','Conta bloqueada por 15 minutos mesmo vindo de outro IP')
        with connect() as connection:
            connection.execute("UPDATE dbo.AuthThrottle SET locked_until=DATEADD(second,-1,SYSUTCDATETIME()) WHERE kind='account'")
        check(login('qa-locked',password,address='192.0.2.91')[1].status_code==200,'Acesso volta após o prazo de bloqueio')
        for attempt in range(30):
            response=login('conta-inexistente-'+str(attempt),'SenhaIncorreta2026!',address='192.0.2.92')[1]
            check(response.status_code==401,'Limite por IP contabiliza falha '+str(attempt+1))
        check(login('qa-idle',password,address='192.0.2.92')[1].status_code==429,'IP com muitas falhas não é liberado por senha correta de outra conta')

        with connect() as connection:
            audit=rows(connection.execute('SELECT action,username,client_machine,server_machine,outcome,created_at,before_json,after_json FROM dbo.Audit'))
            actions={item['action'] for item in audit}
            check({'login_success','login_failure','login_locked','logout','password_hash_migrated','create','update','cancel','user_create','user_update','permission_denied'}.issubset(actions),'Eventos de segurança e alterações ficam auditados')
            check(any(item['action']=='user_update' and json.loads(item['after_json'] or '{}').get('password_reset') is True for item in audit),'Redefinição administrativa de senha fica auditada sem expor a credencial')
            check(all(item['client_machine'] and item['server_machine'] and item['created_at'] for item in audit),'Auditoria contém máquina/IP e horário')
            text=dump(audit)
            check(all(secret not in text for secret in (password,legacy_password,changed_password,'ResetAdministrativo2026!')) and '$argon2' not in text,'Auditoria não contém senha ou hash')
        for forbidden,label in [('DELETE dbo.Audit WHERE id=-1','Aplicação não pode apagar auditoria'),('DELETE dbo.Records WHERE id=-1','Aplicação não pode apagar justificativas'),('ALTER TABLE dbo.Users ADD coluna_indevida int','Aplicação não pode alterar esquema')]:
            isolated=pyodbc.connect(production['connection_string'].replace('DATABASE=HSGPonto;','DATABASE=HSGPonto_Seguranca_QA;'),autocommit=True)
            try:
                isolated.execute(r"EXECUTE AS LOGIN=N'NT SERVICE\HSGPonto'")
                denied=False
                try: isolated.execute(forbidden)
                except pyodbc.Error: denied=True
                check(denied,label)
            finally:
                try: isolated.execute('REVERT')
                except pyodbc.Error: pass
                isolated.close()

        raw=folder/'fixture.bak'
        encrypted=folder/'fixture.bak.aes'
        restored=folder/'restored.bak'
        content=os.urandom(2*1024*1024+113)
        raw.write_bytes(content)
        key=os.urandom(32)
        encrypt_backup(raw,encrypted,key)
        check(decrypt_backup(encrypted,key,restored)==hashlib.sha256(content).hexdigest() and restored.read_bytes()==content,'Backup criptografado recupera exatamente os bytes originais')
        bad=folder/'bad.bak.aes'
        tampered=bytearray(encrypted.read_bytes())
        tampered[40]^=1
        bad.write_bytes(tampered)
        rejected=False
        try: decrypt_backup(bad,key,folder/'rejected.bak')
        except InvalidTag: rejected=True
        check(rejected and not (folder/'rejected.bak').exists() and not (folder/'rejected.bak.partial').exists(),'Backup adulterado é recusado sem arquivo parcial claro')
        for bad_name in ('entrada.exe','entrada.xlsx'):
            path=folder/bad_name
            path.write_bytes(b'conteudo que nao e XLSX')
            rejected=False
            try: validate_workbook(path)
            except ValueError: rejected=True
            check(rejected,'Arquivo inválido recusado: '+bad_name)
        check('connection_string' not in qa_path.read_text() and 'secret_key' not in qa_path.read_text(),'Configuração pública não contém conexão nem chave secreta')
        report.update(status='passed',check_count=len(CHECKS),schema_version=7,real_runtime_permissions=True,python_version=sys.version.split()[0],other_user_database_count=master.execute("SELECT COUNT(*) FROM sys.databases WHERE database_id>4 AND name NOT IN (N'HSGPonto',N'HSGPonto_Seguranca_QA')").fetchone()[0])
    finally:
        if created:
            master.execute('USE [master]')
            master.execute('ALTER DATABASE [HSGPonto_Seguranca_QA] SET SINGLE_USER WITH ROLLBACK IMMEDIATE')
            master.execute('DROP DATABASE [HSGPonto_Seguranca_QA]')
            report['qa_database_removed']=master.execute("SELECT DB_ID(N'HSGPonto_Seguranca_QA')").fetchone()[0] is None
        master.close()
        # Pasta criada exclusivamente por este teste; não contém arquivos de produção.
        if folder.parent==(ROOT/'private/maintenance').resolve():
            for path in folder.iterdir():
                if path.is_file(): path.unlink()
            folder.rmdir()
        report['qa_files_removed']=not folder.exists()
        (ROOT/'ops/security-regression-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':report['status'],'checks':len(CHECKS),'qa_removed':report['qa_database_removed']},ensure_ascii=False))


if __name__=='__main__':
    main()
