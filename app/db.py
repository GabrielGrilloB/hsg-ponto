import json
import os
import logging
from functools import lru_cache
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pyodbc
from secret_store import read_secrets

CONFIG_PATH = Path(os.environ.get('HSG_CONFIG', r'C:\HSGPonto\private\config.json'))


@lru_cache(maxsize=1)
def config():
    """Configuração pública separada dos segredos; variáveis têm precedência."""
    settings = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
    protected = read_secrets(settings['protected_secrets_file']) if settings.get('protected_secrets_file') else {}
    connection_string = os.environ.get('HSG_SQL_CONNECTION') or protected.get('connection_string')
    secret_key = os.environ.get('HSG_SECRET_KEY') or protected.get('secret_key')
    if not connection_string or not secret_key or len(secret_key) < 32:
        raise RuntimeError('Configure a conexão e a chave de sessão no cofre protegido ou no ambiente.')
    settings.update(protected)
    settings.update(connection_string=connection_string,secret_key=secret_key)
    settings.setdefault('idle_timeout_minutes',30)
    settings.setdefault('session_hours',8)
    settings.setdefault('trusted_hosts',['localhost','127.0.0.1'])
    return settings


@contextmanager
def connect():
    connection = pyodbc.connect(config()['connection_string'], timeout=8, autocommit=False)
    connection.timeout = 15
    try:
        connection.execute('SET XACT_ABORT ON; SET NOCOUNT ON; SET LOCK_TIMEOUT 5000;')
        yield connection
        connection.commit()
    except Exception:
        try:
            connection.rollback()
        except pyodbc.Error:
            logging.getLogger(__name__).error('Não foi possível reverter uma transação encerrada.')
        raise
    finally:
        connection.close()


def rows(cursor):
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def one(cursor):
    values = rows(cursor)
    return values[0] if values else None


def json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(type(value).__name__)


def dump(value):
    return json.dumps(value, ensure_ascii=False, default=json_default)


def employee_id(connection, name):
    if not name or not name.strip():
        return None
    clean = ' '.join(name.split())
    key = clean.upper()
    connection.execute("IF NOT EXISTS(SELECT 1 FROM dbo.Employees WITH (UPDLOCK,HOLDLOCK) WHERE name_key=?) INSERT dbo.Employees(name,name_key) VALUES(?,?)", key, clean, key)
    return connection.execute('SELECT id FROM dbo.Employees WHERE name_key=?', key).fetchone()[0]


def initialize():
    with connect() as connection:
        connection.execute(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
