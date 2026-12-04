"""Prepara cofre, autoridade interna e certificado sem trocar a configuração ativa."""
import argparse
import hashlib
import ipaddress
import json
import os
import secrets
import sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID,NameOID


def prepare(root):
    root=Path(root).resolve()
    code=root/'updates/security/app'
    sys.path.insert(0,str(code if code.is_dir() else root/'app'))
    from secret_store import protect_bytes,read_secrets,write_secrets
    current_path=root/'private/config.json'
    current=json.loads(current_path.read_text(encoding='utf-8-sig'))
    previous_secrets=read_secrets(current['protected_secrets_file']) if current.get('protected_secrets_file') else current
    public_url = os.environ.get('HSG_PUBLIC_URL') or current.get('canonical_url', 'https://localhost:8443')
    public_url = public_url.rstrip('/')
    parsed_url = urlsplit(public_url)
    if (parsed_url.scheme != 'https' or not parsed_url.hostname or parsed_url.port != 8443
            or parsed_url.username or parsed_url.password or parsed_url.path or parsed_url.query or parsed_url.fragment):
        raise RuntimeError('Configure HSG_PUBLIC_URL como https://nome-ou-ip-do-servidor:8443.')
    public_host = parsed_url.hostname
    trusted_hosts = list(dict.fromkeys([public_host, 'localhost', '127.0.0.1']))
    allowed_subnet = os.environ.get('HSG_ALLOWED_SUBNET', current.get('allowed_subnet', 'LocalSubnet'))
    connection=previous_secrets['connection_string']
    if 'Trusted_Connection=yes' not in connection:
        raise RuntimeError('Esta instalação exige autenticação integrada Windows.')
    authority=root/'private/authority'
    tls=root/'private/tls'
    backup=root/'private/backup'
    maintenance=root/'private/maintenance'
    public=root/'data/pki'
    for folder in (authority,tls,backup,maintenance,public): folder.mkdir(parents=True,exist_ok=True)
    now=datetime.now(timezone.utc)
    authority_vault=authority/'authority.dpapi'
    authority_key=authority/'ca-key.pem'
    root_pem=public/'HSGPonto-RootCA.pem'
    if authority_vault.exists():
        authority_password=read_secrets(authority_vault)['private_key_password']
        ca_key=serialization.load_pem_private_key(authority_key.read_bytes(),password=authority_password.encode())
        ca_cert=x509.load_pem_x509_certificate(root_pem.read_bytes())
    else:
        authority_password=secrets.token_urlsafe(36)
        ca_key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        subject=x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME,'Hospital San Gennaro'),x509.NameAttribute(NameOID.COMMON_NAME,'HSG Ponto - Autoridade Interna')])
        ca_cert=(x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=1825)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=False,decipher_only=False),critical=True).add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),critical=False).sign(ca_key,hashes.SHA256()))
        authority_key.write_bytes(ca_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(authority_password.encode())))
        write_secrets(authority_vault,{'private_key_password':authority_password})
        root_pem.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    ca_der=public/'HSGPonto-RootCA.cer'
    ca_der.write_bytes(ca_cert.public_bytes(serialization.Encoding.DER))
    leaf_key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    leaf_password=secrets.token_urlsafe(36)
    leaf_subject=x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME,'Hospital San Gennaro'),x509.NameAttribute(NameOID.COMMON_NAME,public_host)])
    names = []
    for host_name in trusted_hosts:
        try:
            names.append(x509.IPAddress(ipaddress.ip_address(host_name)))
        except ValueError:
            names.append(x509.DNSName(host_name.encode('idna').decode('ascii')))
    leaf_cert=(x509.CertificateBuilder().subject_name(leaf_subject).issuer_name(ca_cert.subject).public_key(leaf_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=365)).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.SubjectAlternativeName(names),critical=False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=True,data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=False,decipher_only=False),critical=True).add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),critical=False).sign(ca_key,hashes.SHA256()))
    certificate=tls/'server-chain.pem'
    private_key=tls/'server-key.pem'
    certificate.write_bytes(leaf_cert.public_bytes(serialization.Encoding.PEM)+ca_cert.public_bytes(serialization.Encoding.PEM))
    private_key.write_bytes(leaf_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(leaf_password.encode())))
    backup_key=backup/'backup-key.dpapi'
    if not backup_key.exists(): backup_key.write_bytes(protect_bytes(os.urandom(32)))
    original_copy=maintenance/'config-before-security.dpapi'
    if not original_copy.exists(): original_copy.write_bytes(protect_bytes(current_path.read_bytes()))
    web_vault=root/'private/web-secrets.dpapi'
    write_secrets(web_vault,{'connection_string':connection,'secret_key':secrets.token_hex(48),'tls_private_key_password':leaf_password})
    settings={key:value for key,value in current.items() if key not in ('connection_string','secret_key','tls_private_key_password')}
    settings.update(application_root=str(root),protected_secrets_file=str(web_vault),host='0.0.0.0',port=8443,https_port=8443,http_redirect_port=8088,secure_cookie=True,require_https=True,canonical_url=public_url,idle_timeout_minutes=30,session_hours=8,trusted_hosts=trusted_hosts,allowed_subnet=allowed_subnet,tls_certificate=str(certificate),tls_private_key=str(private_key),backup_key_file=str(backup_key))
    (root/'private/security-next.json').write_text(json.dumps(settings,indent=2),encoding='utf-8')
    info={'root_sha256':hashlib.sha256(ca_der.read_bytes()).hexdigest(),'leaf_sha256':leaf_cert.fingerprint(hashes.SHA256()).hex(),'leaf_expires_at':leaf_cert.not_valid_after_utc.isoformat(),'root_expires_at':ca_cert.not_valid_after_utc.isoformat(),'canonical_url':settings['canonical_url'],'allowed_subnet':allowed_subnet,'authority_private_key_not_distributed':True}
    (public/'trust-manifest.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    (root/'ops/security-provision-result.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    print('Cofre, certificado e configuração HTTPS preparados sem publicar segredos.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',default=r'C:\HSGPonto')
    prepare(parser.parse_args().root)
