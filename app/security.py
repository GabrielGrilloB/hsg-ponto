"""Senhas, bloqueio de autenticação e validações comuns da aplicação."""
import hashlib
import ipaddress
import logging
import re
import socket
import unicodedata
import zipfile
from datetime import timedelta
from pathlib import Path

from argon2 import PasswordHasher, Type, extract_parameters
from argon2.exceptions import VerificationError, InvalidHashError
from werkzeug.security import check_password_hash

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 128
HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16, type=Type.ID)
DUMMY_HASH = HASHER.hash('Verificação interna de tempo; não é uma credencial de acesso.')
SERVER_MACHINE = socket.gethostname()[:150]
CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
COMMON_PASSWORDS = {'123456','654321','qwerty','12345678','senha123','123456789012','1234567890123456','password1234','password12345','senhasenha12','administrador','administrador123','qwertyuiop123','hospital1234','sangennaro123','bancodehoras'}


def password_problem(value, username=''):
    if not isinstance(value, str) or not MIN_PASSWORD_LENGTH <= len(value) <= MAX_PASSWORD_LENGTH:
        return f'A senha deve ter de {MIN_PASSWORD_LENGTH} a {MAX_PASSWORD_LENGTH} caracteres.'
    if CONTROL.search(value) or not value.strip() or len(set(value)) < 4:
        return 'Escolha uma senha menos previsível, sem caracteres de controle.'
    if value.casefold() in COMMON_PASSWORDS or (username and value.casefold() == username.casefold()):
        return 'Essa senha é muito previsível. Escolha outra.'
    return None


def hash_password(value):
    return HASHER.hash(value)


def verify_password(encoded, value):
    """Aceita o scrypt legado e devolve novo hash somente após senha correta."""
    try:
        if not isinstance(encoded, str) or not isinstance(value, str) or len(encoded) > 300:
            return False, None
        if encoded.startswith('$argon2'):
            parameters = extract_parameters(encoded)
            if parameters.memory_cost > 262144 or parameters.time_cost > 10 or parameters.parallelism > 16:
                return False, None
            valid = HASHER.verify(encoded, value)
            return valid, HASHER.hash(value) if HASHER.check_needs_rehash(encoded) else None
        # São os formatos históricos conhecidos. Não se aceita algoritmo arbitrário do banco.
        method = encoded.split('$', 1)[0]
        if method == 'scrypt:32768:8:1' and check_password_hash(encoded, value):
            return True, HASHER.hash(value)
        return False, None
    except (VerificationError, InvalidHashError, ValueError, TypeError):
        return False, None


def dummy_verify(value):
    try:
        HASHER.verify(DUMMY_HASH, value)
    except (VerificationError, InvalidHashError):
        pass


def normalized_login(value):
    # O banco distingue acentos, mas não maiúsculas. NFC mantém esse comportamento.
    return unicodedata.normalize('NFC', value).casefold()


def client_address(value):
    try:
        return str(ipaddress.ip_address(value or ''))
    except ValueError:
        return 'unknown'


def _bucket(kind, value):
    return hashlib.sha256((kind + ':' + value).encode('utf-8')).hexdigest()


def throttle_state(connection, username, address):
    """Trava os dois contadores em ordem fixa para impedir corridas concorrentes."""
    now = connection.execute('SELECT SYSUTCDATETIME()').fetchone()[0]
    result = []
    for kind, value, limit in (('ip', address, 30), ('account', normalized_login(username), 5)):
        bucket = _bucket(kind, value)
        connection.execute('''IF NOT EXISTS(SELECT 1 FROM dbo.AuthThrottle WITH (UPDLOCK,HOLDLOCK) WHERE bucket_hash=?)
            INSERT dbo.AuthThrottle(bucket_hash,kind,failed_count,window_started_at,updated_at) VALUES(?,?,0,?,?)''', bucket, bucket, kind, now, now)
        row = connection.execute('SELECT failed_count,window_started_at,locked_until FROM dbo.AuthThrottle WITH (UPDLOCK,HOLDLOCK) WHERE bucket_hash=?', bucket).fetchone()
        failures, started, locked = row
        if (locked and locked <= now) or (not locked and started <= now - timedelta(minutes=15)):
            connection.execute('UPDATE dbo.AuthThrottle SET failed_count=0,window_started_at=?,locked_until=NULL,updated_at=? WHERE bucket_hash=?', now, now, bucket)
            failures, locked = 0, None
        result.append({'bucket':bucket,'kind':kind,'limit':limit,'failures':failures,'locked':locked})
    return now, result


def throttle_failure(connection, now, states):
    for state in states:
        failed = state['failures'] + 1
        locked = now + timedelta(minutes=15) if failed >= state['limit'] else None
        connection.execute('UPDATE dbo.AuthThrottle SET failed_count=?,locked_until=?,updated_at=? WHERE bucket_hash=?', failed, locked, now, state['bucket'])


def throttle_success(connection, now, states):
    # Um login correto não apaga as falhas do IP para permitir alternância de ataques.
    state = next(item for item in states if item['kind'] == 'account')
    connection.execute('UPDATE dbo.AuthThrottle SET failed_count=0,window_started_at=?,locked_until=NULL,updated_at=? WHERE bucket_hash=?', now, now, state['bucket'])


def clear_account_throttle(connection,username):
    connection.execute("DELETE dbo.AuthThrottle WHERE bucket_hash=? AND kind='account'",_bucket('account',normalized_login(username)))


def validate_workbook(path):
    """Importação administrativa local: limita XLSX/ZIP e não executa macros."""
    path = Path(path)
    if path.suffix.casefold() != '.xlsx' or not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError('Use um arquivo XLSX de até 20 MB.')
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(item.file_size for item in entries) > 64 * 1024 * 1024:
                raise ValueError('A planilha excede o limite de conteúdo descompactado.')
            for item in entries:
                if item.flag_bits & 1 or item.file_size > 16 * 1024 * 1024 or item.file_size / max(item.compress_size, 1) > 200:
                    raise ValueError('A estrutura compactada da planilha não é permitida.')
                parts = Path(item.filename.replace('\\','/')).parts
                if '..' in parts or item.filename.startswith(('/', '\\')) or ':' in item.filename:
                    raise ValueError('A planilha contém um caminho inválido.')
            if '[Content_Types].xml' not in archive.namelist() or 'xl/workbook.xml' not in archive.namelist() or any('vbaproject' in item.filename.casefold() for item in entries):
                raise ValueError('O arquivo não é um XLSX permitido.')
    except zipfile.BadZipFile as error:
        raise ValueError('O arquivo XLSX está inválido.') from error


class RedactSecrets(logging.Filter):
    """Não permite credenciais acidentais nas mensagens textuais do log."""
    pattern = re.compile(r'(?i)(password|senha|pwd|secret_key|access_token|authorization)([\s"\x27:=]+)([^\s,;}]+)')
    hashes = re.compile(r'(?:scrypt:[^\s"\x27]+|\$argon2[^\s"\x27]+)')

    def filter(self, record):
        message = record.getMessage()
        record.msg = self.hashes.sub('[hash omitido]', self.pattern.sub(r'\1=[omitido]', message))
        record.args = ()
        return True
