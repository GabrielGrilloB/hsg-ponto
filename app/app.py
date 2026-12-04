import csv
import hashlib
import hmac
import io
import json
import logging
import secrets
from datetime import date, timedelta
from functools import wraps

from flask import Flask, Response, abort, g, render_template, request, session
from werkzeug.exceptions import HTTPException
from security import (MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH, CONTROL, SERVER_MACHINE,
                      client_address, dummy_verify, hash_password, password_problem,
                      throttle_state, throttle_failure, throttle_success, verify_password,
                      clear_account_throttle)

from db import config, connect, dump, employee_id, one, rows

STATUS = {'registered':'Registrado','review':'Conferir','reviewed':'Conferido','cancelled':'Cancelado'}


class UpgradeRequired(HTTPException):
    """Werkzeug não registra o status 426 por padrão."""
    code=426
    description='Use o endereço HTTPS da aplicação.'


SELECT_RECORD = """SELECT r.*, s.name AS sector, sr.sheet_name AS source_sheet,
 sr.row_number AS source_row, i.filename AS source_filename, i.imported_at
 FROM dbo.Records r JOIN dbo.Sectors s ON s.id=r.sector_id
 LEFT JOIN dbo.SourceRows sr ON sr.id=r.source_row_id
 LEFT JOIN dbo.Imports i ON i.id=sr.import_id """


def reply(value, status=200):
    return Response(dump(value), status=status, mimetype='application/json')


def fail(message, status=400):
    abort(status, description=message)


def integer(value, label, minimum=1, maximum=2147483647):
    try:
        if isinstance(value,bool) or not isinstance(value,(int,str)) or (isinstance(value,str) and not value.isascii()):
            raise ValueError()
        if isinstance(value,str) and not value.isdigit():
            raise ValueError()
        result = int(value)
        if result < minimum or result > maximum:
            raise ValueError()
        return result
    except (ValueError, TypeError):
        fail(label + ' inválido.')


def clean(value, label, maximum, required=False):
    if value is None:
        value = ''
    if not isinstance(value, str):
        fail(label + ' inválido.')
    value = value.strip()
    if CONTROL.search(value):
        fail(label + ' contém caracteres de controle inválidos.')
    if (required and not value) or len(value) > maximum:
        fail(label + (' é obrigatório.' if not value else ' excede o tamanho permitido.'))
    return value or None


def body():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        fail('Envie um objeto JSON válido.')
    return value


def password_input(value, label, required=True, new=False, username=''):
    # Senhas não recebem strip: espaços podem fazer parte de uma frase secreta.
    if value is None or value == '':
        if required: fail(label + ' é obrigatória.')
        return None
    if not isinstance(value,str) or len(value)>256 or CONTROL.search(value):
        fail(label + ' inválida.')
    if new:
        problem=password_problem(value,username)
        if problem: fail(problem)
    return value


def public_user(user):
    return {key:user[key] for key in ('id','username','display_name','role','sector_id','sector_name')} | {'must_change':False}


def sector_filter():
    if g.user and g.user['role'] == 'editor':
        if not g.user['sector_id']:
            fail('Solicite ao administrador o vínculo do seu setor.',403)
        return ['r.sector_id=?'], [g.user['sector_id']]
    return [], []


def access_sector(connection, data):
    if data.get('role') in ('admin','reader'):
        return None
    sector_id = integer(data.get('sector_id'),'Setor do editor')
    if not connection.execute('SELECT id FROM dbo.Sectors WHERE id=? AND active=1',sector_id).fetchone():
        fail('Selecione um setor ativo para o editor.')
    return sector_id


def business_date(connection):
    return connection.execute("SELECT CONVERT(date,SYSUTCDATETIME() AT TIME ZONE 'UTC' AT TIME ZONE 'E. South America Standard Time')").fetchone()[0]


def record(connection, record_id, lock=False):
    clauses, parameters = sector_filter()
    where = ' WHERE r.id=?' + (' AND ' + ' AND '.join(clauses) if clauses else '')
    if lock:
        connection.execute('SELECT r.id FROM dbo.Records r WITH (UPDLOCK,HOLDLOCK)' + where,record_id,*parameters).fetchall()
    item = one(connection.execute(SELECT_RECORD + where,record_id,*parameters))
    if not item:
        fail('Justificativa não encontrada.',404)
    item['reasons'] = [r[0] for r in connection.execute('SELECT reason_code FROM dbo.RecordReasons WHERE record_id=? ORDER BY reason_code',record_id).fetchall()]
    item['review_flags'] = json.loads(item['review_flags'])
    return item


def audit(connection, action, before=None, after=None, record_id=None, actor=None, username=None, outcome='success'):
    """Auditoria persistente e log sem corpo de requisição, senha, hash ou token."""
    actor=actor or g.user
    address=getattr(g,'client_ip',client_address(request.remote_addr))
    login=username or (actor['username'] if actor else None)
    agent=CONTROL.sub('',request.headers.get('User-Agent',''))[:300]
    connection.execute('''INSERT dbo.Audit(record_id,user_id,action,before_json,after_json,ip_address,username,client_machine,server_machine,user_agent,outcome,request_id)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',record_id,actor['id'] if actor else None,action,dump(before) if before is not None else None,dump(after) if after is not None else None,address,login,address,SERVER_MACHINE,agent,outcome,g.request_id)
    logging.getLogger('hsg.security').info('%s',dump({'event':action,'user_id':actor['id'] if actor else None,'username':login,'outcome':outcome,'client_machine':address,'server_machine':SERVER_MACHINE,'request_id':g.request_id}))


def roles(*allowed):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            if not g.user:
                fail('Entre para continuar.',401)
            if allowed and g.user['role'] not in allowed:
                with connect() as connection:
                    audit(connection,'permission_denied',after={'path':request.path,'method':request.method},outcome='denied')
                fail('Seu perfil não permite esta ação.',403)
            return function(*args, **kwargs)
        return wrapped
    return decorate


def filters():
    clauses, parameters = sector_filter()
    for key, operator in (('date_from','>='),('date_to','<=')):
        value = request.args.get(key)
        if value:
            try:
                value = date.fromisoformat(value)
            except ValueError:
                fail('Período inválido.')
            clauses.append('r.event_date ' + operator + ' ?')
            parameters.append(value)
    if request.args.get('date_from') and request.args.get('date_to') and request.args['date_from'] > request.args['date_to']:
        fail('A data inicial deve ser anterior ou igual à final.')
    if request.args.get('sector'):
        sector_id = integer(request.args['sector'],'Setor')
        if g.user['role']=='editor' and sector_id!=g.user['sector_id']:
            fail('Seu acesso está limitado ao próprio setor.',403)
        clauses.append('r.sector_id=?')
        parameters.append(sector_id)
    if request.args.get('status'):
        if request.args['status']=='pending':
            clauses.append("r.status IN ('registered','review')")
        else:
            if request.args['status'] not in STATUS:
                fail('Situação inválida.')
            clauses.append('r.status=?')
            parameters.append(request.args['status'])
    elif request.args.get('include_cancelled') != '1':
        clauses.append("r.status<>'cancelled'")
    if request.args.get('reason'):
        clauses.append('EXISTS(SELECT 1 FROM dbo.RecordReasons fr WHERE fr.record_id=r.id AND fr.reason_code=?)')
        parameters.append(request.args['reason'])
    query = request.args.get('q','').strip()
    if len(query) > 300:
        fail('Busca muito longa.')
    if query:
        query = query.replace('~','~~').replace('%','~%').replace('_','~_').replace('[','~[')
        clauses.append("(r.employee_name COLLATE Latin1_General_100_CI_AI LIKE ? ESCAPE '~' OR r.supervisor COLLATE Latin1_General_100_CI_AI LIKE ? ESCAPE '~' OR r.observation COLLATE Latin1_General_100_CI_AI LIKE ? ESCAPE '~')")
        parameters.extend(['%'+query+'%']*3)
    return (' WHERE ' + ' AND '.join(clauses)) if clauses else '', parameters


def validate_record(connection, data):
    sector_id = integer(data.get('sector_id'),'Setor')
    if g.user['role']=='editor' and sector_id!=g.user['sector_id']:
        fail('Você só pode cadastrar justificativas do próprio setor.',403)
    if not connection.execute('SELECT id FROM dbo.Sectors WHERE id=? AND active=1',sector_id).fetchone():
        fail('Selecione um setor ativo.')
    if g.user['role']=='editor':
        event_date = business_date(connection)
    else:
        event_date = data.get('event_date')
        try:
            event_date = date.fromisoformat(event_date) if event_date else None
        except (ValueError,TypeError):
            fail('Data inválida.')
    employee = clean(data.get('employee_name'),'Colaborador',300)
    supervisor = clean(data.get('supervisor'),'Responsável',300)
    observation = clean(data.get('observation'),'Observação',10000,True)
    if observation.casefold() == 'null':
        fail('Preencha a observação. O texto null é reservado aos registros antigos sem observação.')
    reasons = data.get('reasons',[])
    if not isinstance(reasons,list) or any(not isinstance(code,str) for code in reasons):
        fail('Motivos inválidos.')
    reasons = list(dict.fromkeys(reasons))
    known = {row[0] for row in connection.execute('SELECT code FROM dbo.Reasons').fetchall()}
    if not set(reasons).issubset(known):
        fail('Motivo desconhecido.')
    status = data.get('status','registered')
    if g.user['role']=='editor' and (status!='registered' or data.get('review_note')):
        fail('A conferência é realizada pelo administrador.',403)
    if status not in ('registered','review','reviewed'):
        fail('Situação inválida.')
    if status in ('registered','reviewed'):
        if not event_date or not employee or not supervisor or not reasons:
            fail('Preencha data, colaborador, responsável e pelo menos um motivo para concluir o registro.')
        if employee.upper() in ('COLABORADOR','NOME','NOME DO COLABORADOR'):
            fail('Informe o nome do colaborador.')
    if 'outro' in reasons and not observation:
        fail('Descreva o outro motivo no campo de observação.')
    if status == 'review' and not any([event_date,employee,supervisor,observation,reasons]):
        fail('Preencha ao menos um campo da justificativa.')
    review_note = clean(data.get('review_note'),'Nota de conferência',2000)
    flags = []
    if status == 'review':
        if not event_date: flags.append('Data não preenchida')
        if not employee: flags.append('Colaborador não preenchido')
        if not supervisor: flags.append('Responsável não preenchido')
        if not reasons: flags.append('Motivo não marcado')
        if not flags: flags.append('Conferência solicitada')
    return {'sector_id':sector_id,'event_date':event_date,'employee_name':employee,'supervisor':supervisor,'observation':observation,'reasons':reasons,'status':status,'review_flags':flags,'review_note':review_note}


def create_app():
    app = Flask(__name__)
    app.aborter.mapping[426]=UpgradeRequired
    settings = config()
    app.config.update(SECRET_KEY=settings['secret_key'],SESSION_COOKIE_NAME=settings.get('session_cookie_name','hsg_ponto'),SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict',SESSION_COOKIE_SECURE=settings.get('secure_cookie',True),PERMANENT_SESSION_LIFETIME=timedelta(hours=8),MAX_CONTENT_LENGTH=128*1024,TRUSTED_HOSTS=settings['trusted_hosts'])
    idle_minutes=int(settings['idle_timeout_minutes'])
    session_hours=int(settings['session_hours'])
    if not 5<=idle_minutes<=120 or not 1<=session_hours<=8:
        raise RuntimeError('Limites de sessão fora da política permitida.')

    @app.before_request
    def guard():
        g.user = None
        g.access_hash = None
        g.request_id=secrets.token_hex(12)
        g.client_ip=client_address(request.remote_addr)
        if settings.get('require_https',True) and not request.is_secure:
            fail('Use o endereço HTTPS da aplicação.',426)
        if request.path.startswith('/static/') or request.path == '/health':
            return
        if request.method in ('POST','PUT','PATCH','DELETE'):
            # Consome o corpo limitado mesmo quando a autorização será negada.
            # Isso permite devolver o JSON de erro completo antes de encerrar o TLS.
            request.get_data(cache=True)
        if session.get('user_id') or session.permanent:
            session.clear()
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        g.csrf = session['csrf']
        authorization = request.headers.get('Authorization','')
        if authorization:
            scheme, _, token = authorization.partition(' ')
            if scheme != 'Bearer' or not token or len(token)>128:
                fail('Entre novamente para continuar.',401)
            token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
            with connect() as connection:
                user = one(connection.execute('''SELECT u.id,u.username,u.display_name,u.role,u.session_version,u.sector_id,s.name AS sector_name,s.active AS sector_active,a.csrf
                    FROM dbo.AccessSessions a JOIN dbo.Users u ON u.id=a.user_id
                    LEFT JOIN dbo.Sectors s ON s.id=u.sector_id
                    WHERE a.token_hash=? AND a.expires_at>SYSUTCDATETIME()
                    AND a.last_seen_at>DATEADD(minute,?,SYSUTCDATETIME())
                    AND a.session_version=u.session_version AND u.active=1''',token_hash,-idle_minutes))
                if not user:
                    connection.execute('DELETE dbo.AccessSessions WHERE token_hash=?',token_hash)
                elif request.headers.get('X-HSG-Activity')=='1' or request.method in ('POST','PUT','PATCH','DELETE'):
                    # Consultas automáticas sem atividade não renovam a inatividade.
                    connection.execute('UPDATE dbo.AccessSessions SET last_seen_at=SYSUTCDATETIME() WHERE token_hash=? AND last_seen_at<DATEADD(second,-60,SYSUTCDATETIME())',token_hash)
            if not user:
                fail('Entre novamente para continuar.',401)
            if user['role'] not in ('admin','editor','reader') or (user['role']=='editor' and (not user['sector_id'] or not user['sector_active'])):
                fail('Solicite ao administrador o vínculo de um setor ativo.',401)
            g.csrf = user.pop('csrf')
            g.user = user
            g.access_hash = token_hash
        if request.method in ('POST','PUT','PATCH','DELETE'):
            origin=request.headers.get('Origin')
            if origin and origin!=request.host_url.rstrip('/'):
                fail('Origem da solicitação inválida.',403)
            if request.content_length and not request.is_json:
                fail('Envie os dados no formato JSON. Uploads não são aceitos pela API.',415)
            supplied = request.headers.get('X-CSRF-Token','')
            if not hmac.compare_digest(supplied,g.csrf):
                fail('A sessão expirou. Atualize a página.',403)

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
        response.headers['X-Request-ID']=getattr(g,'request_id','')
        if request.is_secure:
            response.headers['Strict-Transport-Security']='max-age=31536000'
        if response.status_code==429:
            response.headers['Retry-After']='900'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        if request.path.startswith('/api/') or request.path=='/':
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        value = {'error':error.description}
        if error.code == 401:
            value['csrf'] = session.get('csrf','')
        return reply(value,error.code)

    @app.errorhandler(Exception)
    def unexpected(error):
        app.logger.exception('Falha na solicitação %s',request.path)
        return reply({'error':'Não foi possível concluir a operação. Tente novamente ou contate a TI.'},503)

    @app.get('/')
    def index():
        return render_template('index.html')

    @app.get('/health')
    def health():
        with connect() as connection:
            connection.execute('SELECT 1 FROM dbo.SchemaVersion WHERE version=1').fetchone()
        return reply({'status':'ok','application':'HSG Ponto'})

    @app.get('/api/session')
    def session_info():
        return reply({'user':public_user(g.user) if g.user else None,'csrf':g.csrf,'idle_timeout_seconds':idle_minutes*60,'minimum_password_length':MIN_PASSWORD_LENGTH})

    @app.post('/api/login')
    def login():
        data = body()
        username = clean(data.get('username'),'Usuário',100,True)
        password = password_input(data.get('password'),'Senha')
        address=g.client_ip
        access_token=None
        failure=None
        with connect() as connection:
            now,throttle=throttle_state(connection,username,address)
            if any(item['locked'] and item['locked']>now for item in throttle):
                audit(connection,'login_locked',username=username,outcome='blocked')
                failure=('Muitas tentativas. Aguarde 15 minutos para tentar novamente.',429)
            else:
                user=one(connection.execute('SELECT u.*,s.name AS sector_name,s.active AS sector_active FROM dbo.Users u LEFT JOIN dbo.Sectors s ON s.id=u.sector_id WHERE u.username=? AND u.active=1',username))
                valid,upgraded=verify_password(user['password_hash'],password) if user else (False,None)
                if not user: dummy_verify(password)
                if not valid:
                    throttle_failure(connection,now,throttle)
                    audit(connection,'login_failure',username=username,outcome='failure')
                    failure=('Usuário ou senha incorretos.',401)
                elif user['role'] not in ('admin','editor','reader') or (user['role']=='editor' and (not user['sector_id'] or not user['sector_active'])):
                    audit(connection,'login_denied',actor=user,outcome='denied')
                    failure=('Solicite ao administrador a regularização do acesso.',403)
                else:
                    throttle_success(connection,now,throttle)
                    if upgraded:
                        connection.execute('UPDATE dbo.Users SET password_hash=? WHERE id=?',upgraded,user['id'])
                        audit(connection,'password_hash_migrated',actor=user)
                    access_token=secrets.token_urlsafe(48)
                    csrf=secrets.token_urlsafe(32)
                    connection.execute('DELETE dbo.AccessSessions WHERE expires_at<=SYSUTCDATETIME() OR last_seen_at<=DATEADD(minute,?,SYSUTCDATETIME())',-idle_minutes)
                    connection.execute('''INSERT dbo.AccessSessions(token_hash,user_id,session_version,csrf,expires_at,last_seen_at)
                        VALUES(?,?,?,?,DATEADD(hour,?,SYSUTCDATETIME()),SYSUTCDATETIME())''',hashlib.sha256(access_token.encode('utf-8')).hexdigest(),user['id'],user['session_version'],csrf,session_hours)
                    audit(connection,'login_success',actor=user)
            connection.execute('DELETE dbo.AuthThrottle WHERE updated_at<DATEADD(day,-1,SYSUTCDATETIME()) AND (locked_until IS NULL OR locked_until<SYSUTCDATETIME())')
        # Falhas são devolvidas depois do commit para preservar bloqueio e auditoria.
        if failure: fail(*failure)
        session.clear()
        session['csrf'] = secrets.token_urlsafe(32)
        session.permanent = False
        return reply({'user':public_user(user),'csrf':csrf,'access_token':access_token,'idle_timeout_seconds':idle_minutes*60,'minimum_password_length':MIN_PASSWORD_LENGTH})

    @app.post('/api/logout')
    def logout():
        if g.access_hash:
            with connect() as connection:
                connection.execute('DELETE dbo.AccessSessions WHERE token_hash=?',g.access_hash)
                audit(connection,'logout')
        session.clear()
        session['csrf'] = secrets.token_urlsafe(32)
        return reply({'ok':True,'csrf':session['csrf']})

    @app.post('/api/password')
    @roles()
    def password():
        data = body()
        current=password_input(data.get('current_password'),'Senha atual')
        new_password=password_input(data.get('new_password'),'Nova senha',new=True,username=g.user['username'])
        if new_password == current:
            fail('Escolha uma senha diferente da atual.')
        rejected=False
        locked=False
        with connect() as connection:
            now,throttle=throttle_state(connection,g.user['username'],g.client_ip)
            locked=any(item['locked'] and item['locked']>now for item in throttle)
            user = one(connection.execute('SELECT * FROM dbo.Users WITH (UPDLOCK) WHERE id=?',g.user['id']))
            if locked:
                audit(connection,'password_change_locked',outcome='blocked')
            elif not verify_password(user['password_hash'],current)[0]:
                throttle_failure(connection,now,throttle)
                audit(connection,'password_change_failure',outcome='failure')
                rejected=True
            else:
                throttle_success(connection,now,throttle)
                connection.execute('UPDATE dbo.Users SET password_hash=?,must_change=0,session_version=session_version+1 WHERE id=?',hash_password(new_password),g.user['id'])
                connection.execute('UPDATE dbo.AccessSessions SET session_version=? WHERE token_hash=?',user['session_version']+1,g.access_hash)
                connection.execute('DELETE dbo.AccessSessions WHERE user_id=? AND token_hash<>?',g.user['id'],g.access_hash)
                audit(connection,'password_change',after={'user_id':g.user['id']})
        if locked: fail('Muitas tentativas. Aguarde 15 minutos para tentar novamente.',429)
        if rejected: fail('Senha atual incorreta.')
        return reply({'ok':True})

    @app.get('/api/options')
    @roles()
    def options():
        with connect() as connection:
            if g.user['role']=='editor':
                sectors = rows(connection.execute('SELECT id,name,active FROM dbo.Sectors WHERE id=?',g.user['sector_id']))
                employees = [row[0] for row in connection.execute("SELECT DISTINCT employee_name FROM dbo.Records WHERE sector_id=? AND employee_name IS NOT NULL AND status<>'cancelled' ORDER BY employee_name",g.user['sector_id']).fetchall()]
                supervisors = [row[0] for row in connection.execute("SELECT DISTINCT supervisor FROM dbo.Records WHERE sector_id=? AND supervisor IS NOT NULL AND supervisor<>'' AND status<>'cancelled' ORDER BY supervisor",g.user['sector_id']).fetchall()]
            else:
                sectors = rows(connection.execute('SELECT id,name,active FROM dbo.Sectors ORDER BY name'))
                employees = [row[0] for row in connection.execute('SELECT name FROM dbo.Employees WHERE active=1 ORDER BY name').fetchall()]
                supervisors = [row[0] for row in connection.execute("SELECT DISTINCT supervisor FROM dbo.Records WHERE supervisor IS NOT NULL AND supervisor<>'' ORDER BY supervisor").fetchall()]
            return reply({'sectors':sectors,'reasons':rows(connection.execute('SELECT code,label FROM dbo.Reasons ORDER BY sort_order')),'employees':employees,'supervisors':supervisors})

    @app.get('/api/current-date')
    @roles()
    def current_date():
        with connect() as connection:
            return reply({'current_date':business_date(connection)})

    @app.get('/api/records')
    @roles()
    def list_records():
        where, parameters = filters()
        page = integer(request.args.get('page',1),'Página')
        size = integer(request.args.get('page_size',25),'Tamanho da página',1,100)
        with connect() as connection:
            total = connection.execute('SELECT COUNT(*) FROM dbo.Records r'+where,*parameters).fetchone()[0]
            items = rows(connection.execute(SELECT_RECORD+where+' ORDER BY r.event_date DESC,r.id DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY',*parameters,(page-1)*size,size))
            ids = [item['id'] for item in items]
            reason_map = {key:[] for key in ids}
            if ids:
                for row in connection.execute('SELECT record_id,reason_code FROM dbo.RecordReasons WHERE record_id IN ('+','.join('?' for _ in ids)+')',*ids).fetchall():
                    reason_map[row[0]].append(row[1])
            for item in items:
                item['reasons'] = reason_map[item['id']]
                item['review_flags'] = json.loads(item['review_flags'])
        return reply({'items':items,'total':total,'page':page,'page_size':size})

    @app.get('/api/stats')
    @roles()
    def stats():
        where, parameters = filters()
        with connect() as connection:
            totals = one(connection.execute("SELECT COUNT(*) AS total,COALESCE(SUM(CASE WHEN r.status IN ('registered','review') THEN 1 ELSE 0 END),0) AS review,COUNT(DISTINCT r.employee_id) AS employees,COUNT(DISTINCT r.sector_id) AS sectors FROM dbo.Records r"+where,*parameters))
            totals['by_sector'] = rows(connection.execute('SELECT s.name,COUNT(*) AS total FROM dbo.Records r JOIN dbo.Sectors s ON s.id=r.sector_id'+where+' GROUP BY s.name ORDER BY total DESC,s.name',*parameters))
            totals['by_reason'] = rows(connection.execute('SELECT re.code,re.label,COUNT(*) AS total FROM dbo.Records r JOIN dbo.RecordReasons rr ON rr.record_id=r.id JOIN dbo.Reasons re ON re.code=rr.reason_code'+where+' GROUP BY re.code,re.label,re.sort_order ORDER BY re.sort_order',*parameters))
            totals['by_month'] = rows(connection.execute("SELECT CONVERT(char(7),r.event_date,126) AS month,COUNT(*) AS total FROM dbo.Records r"+where+(" AND " if where else " WHERE ")+"r.event_date IS NOT NULL GROUP BY CONVERT(char(7),r.event_date,126) ORDER BY month",*parameters))
        return reply(totals)

    @app.get('/api/review-count')
    @roles()
    def review_count():
        clauses, parameters = sector_filter()
        clauses.append("r.status IN ('registered','review')")
        with connect() as connection:
            total = connection.execute('SELECT COUNT(*) FROM dbo.Records r WHERE '+' AND '.join(clauses),*parameters).fetchone()[0]
        return reply({'total':total})

    @app.get('/api/records/<int:record_id>')
    @roles()
    def detail(record_id):
        with connect() as connection:
            item = record(connection,record_id)
            if g.user['role']=='admin':
                item['history'] = rows(connection.execute('SELECT a.action,a.created_at,u.display_name AS author,a.before_json,a.after_json FROM dbo.Audit a LEFT JOIN dbo.Users u ON u.id=a.user_id WHERE a.record_id=? ORDER BY a.id DESC',record_id))
                if item['source_row_id']:
                    item['source_cells'] = json.loads(connection.execute('SELECT raw_json FROM dbo.SourceRows WHERE id=?',item['source_row_id']).fetchone()[0])
            else:
                item.update(history=[],source_row_id=None,source_sheet=None,source_filename=None,source_row=None)
        return reply(item)

    @app.post('/api/records')
    @roles('admin','editor')
    def add_record():
        with connect() as connection:
            value = validate_record(connection,body())
            person_id = employee_id(connection,value['employee_name'])
            record_id = connection.execute('INSERT dbo.Records(event_date,sector_id,employee_id,employee_name,observation,supervisor,review_flags,status,review_note,created_by,updated_by) OUTPUT INSERTED.id VALUES(?,?,?,?,?,?,?,?,?,?,?)',value['event_date'],value['sector_id'],person_id,value['employee_name'],value['observation'],value['supervisor'],dump(value['review_flags']),value['status'],value['review_note'],g.user['id'],g.user['id']).fetchone()[0]
            for reason in value['reasons']:
                connection.execute('INSERT dbo.RecordReasons(record_id,reason_code) VALUES(?,?)',record_id,reason)
            after = record(connection,record_id)
            audit(connection,'create',after=after,record_id=record_id)
        return reply(after,201)

    @app.put('/api/records/<int:record_id>')
    @roles('admin')
    def update_record(record_id):
        data = body()
        version = integer(data.get('version'),'Versão')
        with connect() as connection:
            before = record(connection,record_id,lock=True)
            if before['version'] != version:
                fail('Este registro foi alterado por outra pessoa. Reabra a justificativa para conferir os dados.',409)
            if before['status'] == 'cancelled':
                fail('Uma justificativa cancelada não pode ser alterada.',409)
            value = validate_record(connection,data)
            person_id = employee_id(connection,value['employee_name'])
            connection.execute('UPDATE dbo.Records SET event_date=?,sector_id=?,employee_id=?,employee_name=?,observation=?,supervisor=?,review_flags=?,status=?,review_note=?,updated_by=?,updated_at=SYSUTCDATETIME(),version=version+1 WHERE id=?',value['event_date'],value['sector_id'],person_id,value['employee_name'],value['observation'],value['supervisor'],dump(value['review_flags']),value['status'],value['review_note'],g.user['id'],record_id)
            connection.execute('DELETE dbo.RecordReasons WHERE record_id=?',record_id)
            for reason in value['reasons']:
                connection.execute('INSERT dbo.RecordReasons(record_id,reason_code) VALUES(?,?)',record_id,reason)
            after = record(connection,record_id)
            audit(connection,'update',before,after,record_id)
        return reply(after)

    @app.post('/api/records/<int:record_id>/cancel')
    @roles('admin')
    def cancel_record(record_id):
        data = body()
        note = clean(data.get('note'),'Motivo do cancelamento',1000,True)
        version = integer(data.get('version'),'Versão')
        with connect() as connection:
            before = record(connection,record_id,True)
            if before['version']!=version or before['status']=='cancelled':
                fail('O registro mudou. Atualize a lista e tente novamente.',409)
            connection.execute("UPDATE dbo.Records SET status='cancelled',cancellation_note=?,updated_by=?,updated_at=SYSUTCDATETIME(),version=version+1 WHERE id=?",note,g.user['id'],record_id)
            after = record(connection,record_id)
            audit(connection,'cancel',before,after,record_id)
        return reply({'ok':True})

    @app.get('/api/export')
    @roles()
    def export():
        where, parameters = filters()
        with connect() as connection:
            items = rows(connection.execute(SELECT_RECORD+where+' ORDER BY r.event_date DESC,r.id DESC',*parameters))
            reason_map = {}
            for rec_id,label in connection.execute('SELECT rr.record_id,re.label FROM dbo.RecordReasons rr JOIN dbo.Reasons re ON re.code=rr.reason_code JOIN dbo.Records r ON r.id=rr.record_id'+where+' ORDER BY re.sort_order',*parameters).fetchall():
                reason_map.setdefault(rec_id,[]).append(label)
        stream = io.StringIO(newline='')
        writer = csv.writer(stream,delimiter=';')
        writer.writerow(['ID','Data','Setor','Colaborador','Motivos','Observação','Responsável','Situação','Conferência','Aba de origem','Linha de origem'])
        def safe(value):
            value = str(value or '')
            return "'"+value if value.lstrip().startswith(('=','+','-','@')) else value
        for item in items:
            writer.writerow([item['id'],item['event_date'].strftime('%d/%m/%Y') if item['event_date'] else '',safe(item['sector']),safe(item['employee_name']),safe(', '.join(reason_map.get(item['id'],[]))),safe(item['observation']),safe(item['supervisor']),STATUS[item['status']],safe('; '.join(json.loads(item['review_flags']))),safe(item['source_sheet']),item['source_row'] or ''])
        return Response('\ufeff'+stream.getvalue(),mimetype='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="justificativas-hsg.csv"'})

    @app.get('/api/imports')
    @roles('admin')
    def imports():
        with connect() as connection:
            items = rows(connection.execute('SELECT id,filename,sha256,imported_at,report_json FROM dbo.Imports ORDER BY id DESC'))
        for item in items:
            item['report'] = json.loads(item.pop('report_json'))
        return reply(items)

    @app.get('/api/users')
    @roles('admin')
    def users():
        with connect() as connection:
            return reply(rows(connection.execute('SELECT u.id,u.username,u.display_name,u.role,u.active,u.sector_id,s.name AS sector_name,CAST(0 AS bit) AS must_change FROM dbo.Users u LEFT JOIN dbo.Sectors s ON s.id=u.sector_id ORDER BY u.display_name')))

    @app.post('/api/users')
    @roles('admin')
    def add_user():
        data = body()
        username = clean(data.get('username'),'Usuário',100,True)
        if not all(char.isalnum() or char in '._-' for char in username):
            fail('Use letras, números, ponto, hífen ou sublinhado no usuário.')
        display = clean(data.get('display_name'),'Nome',150,True)
        role = data.get('role')
        if role not in ('admin','editor','reader'):
            fail('Perfil inválido.')
        password=password_input(data.get('password'),'Senha inicial',new=True,username=username)
        with connect() as connection:
            sector_id = access_sector(connection,data)
            if connection.execute('SELECT id FROM dbo.Users WITH (UPDLOCK,HOLDLOCK) WHERE username=?',username).fetchone():
                fail('Esse usuário já existe.',409)
            user_id = connection.execute('INSERT dbo.Users(username,display_name,password_hash,role,must_change,sector_id) OUTPUT INSERTED.id VALUES(?,?,?,?,0,?)',username,display,hash_password(password),role,sector_id).fetchone()[0]
            audit(connection,'user_create',after={'id':user_id,'username':username,'role':role,'sector_id':sector_id})
        return reply({'id':user_id},201)

    @app.put('/api/users/<int:user_id>')
    @roles('admin')
    def update_user(user_id):
        data = body()
        role = data.get('role')
        active = data.get('active')
        if role not in ('admin','editor','reader') or type(active) is not bool:
            fail('Perfil ou situação inválidos.')
        if user_id == g.user['id'] and (role!='admin' or not active):
            fail('Você não pode desativar seu próprio acesso de administrador.')
        password=password_input(data.get('password'),'Nova senha',required=False,new=True)
        with connect() as connection:
            sector_id = access_sector(connection,data)
            user = one(connection.execute('SELECT id,username,role,active,sector_id FROM dbo.Users WITH (UPDLOCK,HOLDLOCK) WHERE id=?',user_id))
            if not user: fail('Usuário não encontrado.',404)
            connection.execute('UPDATE dbo.Users SET role=?,active=?,sector_id=?,must_change=0,session_version=session_version+1 WHERE id=?',role,active,sector_id,user_id)
            if password:
                connection.execute('UPDATE dbo.Users SET password_hash=?,must_change=0 WHERE id=?',hash_password(password),user_id)
                clear_account_throttle(connection,user['username'])
            connection.execute('DELETE dbo.AccessSessions WHERE user_id=?',user_id)
            audit(connection,'user_update',before=user,after={'id':user_id,'role':role,'active':active,'sector_id':sector_id,'password_reset':bool(password)})
        return reply({'ok':True})

    return app
