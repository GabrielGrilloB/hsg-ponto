"""Formato autenticado de backup AES-256-GCM, com leitura em blocos."""
import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC=b'HSGBAK1\x00'
CHUNK=1024*1024


def encrypt_backup(source,destination,key):
    nonce=os.urandom(12)
    header=MAGIC+nonce
    encryptor=Cipher(algorithms.AES(key),modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    digest=hashlib.sha256()
    with Path(source).open('rb') as reader,Path(destination).open('xb') as writer:
        writer.write(header)
        while block:=reader.read(CHUNK):
            digest.update(block)
            writer.write(encryptor.update(block))
        writer.write(encryptor.finalize())
        writer.write(encryptor.tag)
    if decrypt_backup(destination,key)!=digest.hexdigest():
        raise RuntimeError('A cópia criptografada divergiu do backup original.')
    return digest.hexdigest()


def decrypt_backup(source,key,destination=None):
    """Sem destino, valida a autenticação e calcula o hash sem criar texto claro."""
    source=Path(source)
    if source.stat().st_size<len(MAGIC)+12+16:
        raise ValueError('Backup protegido incompleto.')
    writer=None
    target=Path(destination) if destination else None
    partial=target.with_name(target.name+'.partial') if target else None
    if target and (target.exists() or partial.exists()):
        raise ValueError('O destino da restauração já existe.')
    try:
        with source.open('rb') as reader:
            header=reader.read(len(MAGIC)+12)
            if not header.startswith(MAGIC):
                raise ValueError('Formato de backup desconhecido.')
            reader.seek(-16,2)
            tag=reader.read(16)
            reader.seek(len(header))
            remaining=source.stat().st_size-len(header)-16
            decryptor=Cipher(algorithms.AES(key),modes.GCM(header[len(MAGIC):],tag)).decryptor()
            decryptor.authenticate_additional_data(header)
            digest=hashlib.sha256()
            if partial: writer=partial.open('xb')
            while remaining:
                block=reader.read(min(CHUNK,remaining))
                if not block: raise ValueError('Backup protegido truncado.')
                remaining-=len(block)
                plain=decryptor.update(block)
                digest.update(plain)
                if writer: writer.write(plain)
            final=decryptor.finalize()
            digest.update(final)
            if writer: writer.write(final)
        if writer:
            writer.close()
            writer=None
            partial.replace(target)
        return digest.hexdigest()
    finally:
        if writer: writer.close()
        # Somente o arquivo parcial criado nesta operação é descartado em caso de falha.
        if partial and partial.exists(): partial.unlink()
