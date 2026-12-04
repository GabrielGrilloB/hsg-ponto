"""Descriptografa para restauração administrativa; nunca restaura produção sozinho."""
import argparse
import base64
import getpass
import json
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from backup_crypto import decrypt_backup
from db import config
from secret_store import unprotect_bytes


def recovery_key(path,password):
    info=json.loads(Path(path).read_text(encoding='utf-8'))
    if info.get('version')!=1: raise ValueError('Formato de recuperação desconhecido.')
    salt=base64.b64decode(info['salt'],validate=True)
    nonce=base64.b64decode(info['nonce'],validate=True)
    wrapping=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=salt,iterations=600000).derive(password.encode('utf-8'))
    return AESGCM(wrapping).decrypt(nonce,base64.b64decode(info['key'],validate=True),b'HSGPonto-Backup-Recovery-v1')


def main():
    parser=argparse.ArgumentParser(description='Prepara um .bak para restauração em base separada.')
    parser.add_argument('source')
    parser.add_argument('destination')
    parser.add_argument('--recovery-key')
    args=parser.parse_args()
    key=recovery_key(args.recovery_key,getpass.getpass('Senha do arquivo de recuperação: ')) if args.recovery_key else unprotect_bytes(Path(config()['backup_key_file']).read_bytes())
    digest=decrypt_backup(args.source,key,args.destination)
    print('Backup autenticado e preparado. SHA-256: '+digest)
    print('Execute RESTORE VERIFYONLY e teste a restauração em uma base separada antes de usar produção.')


if __name__=='__main__':
    main()
