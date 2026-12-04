"""Exporta a chave de recuperação protegida por uma senha informada no console."""
import argparse
import base64
import getpass
import json
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

root=Path(r'C:\HSGPonto')
sys.path.insert(0,str(root/'app'))
from db import config
from secret_store import unprotect_bytes
from restore_backup import recovery_key


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',help='Arquivo de recuperação em unidade ou compartilhamento seguro separado.')
    destination=Path(parser.parse_args().destination).resolve()
    if destination.is_relative_to(root) or destination.exists():
        raise ValueError('Escolha um arquivo novo fora da pasta da aplicação.')
    password=getpass.getpass('Senha da recuperação, com pelo menos 16 caracteres: ')
    if len(password)<16 or password!=getpass.getpass('Confirme a senha: '):
        raise ValueError('Senha curta ou confirmação diferente.')
    key=unprotect_bytes(Path(config()['backup_key_file']).read_bytes())
    salt,nonce=os.urandom(16),os.urandom(12)
    wrapping=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=salt,iterations=600000).derive(password.encode())
    encrypted=AESGCM(wrapping).encrypt(nonce,key,b'HSGPonto-Backup-Recovery-v1')
    encode=lambda value:base64.b64encode(value).decode('ascii')
    result={'version':1,'salt':encode(salt),'nonce':encode(nonce),'key':encode(encrypted),'kdf':'PBKDF2-HMAC-SHA256','iterations':600000,'encryption':'AES-256-GCM'}
    with destination.open('x',encoding='utf-8') as output: json.dump(result,output,indent=2)
    if recovery_key(destination,password)!=key: raise RuntimeError('Falha ao validar a exportação.')
    print('Recuperação exportada e verificada. Guarde o arquivo e a senha em locais seguros separados.')


if __name__=='__main__':
    main()
