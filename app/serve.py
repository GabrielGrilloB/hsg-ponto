"""HTTPS da aplicação e redirecionamento do endereço HTTP antigo."""
import logging
import ssl
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import quote

from cheroot.wsgi import Server
from cheroot.ssl.builtin import BuiltinSSLAdapter
from waitress import serve

from app import create_app
from db import config
from security import RedactSecrets


def configure_logging(settings):
    folder=Path(settings.get('log_dir',r'C:\HSGPonto\logs'))
    folder.mkdir(parents=True,exist_ok=True)
    handler=RotatingFileHandler(folder/'application.log',maxBytes=5000000,backupCount=6,encoding='utf-8')
    handler.addFilter(RedactSecrets())
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
    logging.basicConfig(level=logging.INFO,handlers=[handler])


def redirect_application(canonical_url):
    def redirect(environ,start_response):
        # HTTP nunca recebe login nem credenciais: somente navegação GET/HEAD.
        if environ.get('REQUEST_METHOD') not in ('GET','HEAD'):
            data=b'Use o endereco HTTPS da aplicacao.'
            start_response('426 Upgrade Required',[('Content-Type','text/plain; charset=utf-8'),('Content-Length',str(len(data))),('Cache-Control','no-store')])
            return [data]
        path=quote(environ.get('PATH_INFO','/'),safe='/')
        query=quote(environ.get('QUERY_STRING',''),safe='=&%')
        destination=canonical_url.rstrip('/')+path+('?' + query if query else '')
        start_response('308 Permanent Redirect',[('Location',destination),('Content-Length','0'),('Cache-Control','no-store')])
        return [b'']
    return redirect


def main():
    settings=config()
    configure_logging(settings)
    application=create_app()
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.options|=ssl.OP_NO_COMPRESSION
    context.set_ciphers('ECDHE+AESGCM:ECDHE+CHACHA20')
    context.load_cert_chain(settings['tls_certificate'],settings['tls_private_key'],password=settings['tls_private_key_password'])
    adapter=BuiltinSSLAdapter(settings['tls_certificate'],settings['tls_private_key'],private_key_password=settings['tls_private_key_password'])
    adapter.context=context
    server=Server((settings.get('host','0.0.0.0'),int(settings.get('https_port',8443))),application,numthreads=8,max=24,timeout=30,shutdown_timeout=10)
    server.ssl_adapter=adapter
    server.max_request_header_size=16384
    server.max_request_body_size=131072
    if settings.get('http_redirect_port'):
        threading.Thread(target=serve,kwargs={'app':redirect_application(settings['canonical_url']),'host':settings.get('host','0.0.0.0'),'port':int(settings['http_redirect_port']),'threads':2,'channel_timeout':15,'max_request_body_size':1024,'clear_untrusted_proxy_headers':True},name='redirecionamento-http',daemon=True).start()
    logging.info('HTTPS iniciado; versões TLS mínimas e limites de requisição aplicados.')
    try:
        server.start()
    finally:
        server.stop()


if __name__=='__main__':
    main()
