"""Protege segredos com DPAPI do Windows; nunca imprime valores protegidos."""
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path


class DataBlob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def _transform(value, protect):
    if os.name != 'nt':
        raise RuntimeError('O cofre DPAPI requer Windows. Use variáveis de ambiente em outros sistemas.')
    buffer = ctypes.create_string_buffer(value)
    source = DataBlob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = DataBlob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    if protect:
        operation = crypt.CryptProtectData
        operation.argtypes = [ctypes.POINTER(DataBlob), wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob)]
        args = (ctypes.byref(source), 'HSG Ponto', None, None, None, 0x4 | 0x1, ctypes.byref(target))
    else:
        operation = crypt.CryptUnprotectData
        operation.argtypes = [ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob)]
        args = (ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(target))
    operation.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not operation(*args):
        raise RuntimeError('Não foi possível acessar o cofre DPAPI.')
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel.LocalFree(target.data)


def protect_bytes(value):
    return _transform(value, True)


def unprotect_bytes(value):
    return _transform(value, False)


def write_secrets(path, values):
    """O instalador deve aplicar ACL restrita ao arquivo e à pasta."""
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_bytes(protect_bytes(json.dumps(values, ensure_ascii=False).encode('utf-8')))
    temporary.replace(path)


def read_secrets(path):
    return json.loads(unprotect_bytes(Path(path).read_bytes()))
