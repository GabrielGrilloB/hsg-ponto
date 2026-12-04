# Segurança e operação

## Autenticação e senhas

- Novas senhas têm 6 a 128 caracteres; senhas previsíveis e controles inválidos são recusados.
- Argon2id: 64 MiB, três iterações, paralelismo dois e salt aleatório de 16 bytes.
- Hashes scrypt legados são verificados e migrados após um login correto, sem armazenar a senha em texto claro.
- Cinco falhas por conta ou trinta por IP bloqueiam por quinze minutos.
- Sessões expiram após trinta minutos sem interação, com teto de oito horas. Atualizações automáticas não renovam a atividade.
- Logout revoga a sessão e limpa os dados locais da interface. Não há persistência do token de login no armazenamento do navegador.

## Permissões e entradas

O servidor verifica cada ação sensível. Administradores gerenciam todos os setores; editores acessam o próprio setor e não editam registros após salvar; leitores consultam todos os setores sem alterar justificativas. Senhas são definidas e redefinidas somente pelo administrador, na gestão de usuários.

Queries usam parâmetros para valores. Textos exibidos são escapados; mutações verificam CSRF e origem. JSON tem limite de 128 KiB. Não existe upload HTTP de planilhas. A importação administrativa offline limita o XLSX a 20 MiB, o total descompactado a 64 MiB e rejeita macros e caminhos inválidos.

## Serviço, banco e segredos

Use o serviço virtual `NT SERVICE\HSGPonto`, sem administração do Windows, e os privilégios mínimos de `ops/sql/002_minimum_privileges.sql`. A identidade usada para criar/migrar o banco é separada da identidade de execução.

Segredos ficam em cofre DPAPI com ACL restrita, ou no ambiente protegido do processo. A proteção DPAPI LocalMachine depende das permissões dos arquivos e não torna o segredo portátil. A conta web não deve ler chaves da autoridade, chave de recuperação ou backups. Não versione `.env`, configurações privadas, planilhas, logs ou arquivos gerados.

## HTTPS e auditoria

Emita certificados novos para cada instalação. Distribua somente a CA pública aos clientes, por GPO ou procedimento administrativo, conferindo seu hash. Nunca distribua a chave privada da autoridade. Restrinja as portas 8443 e 8088 à rede autorizada; HTTP serve somente para redirecionar navegação.

A auditoria registra logins, bloqueios, logout, alterações, cancelamentos e recusas de acesso, com usuário, UTC, IP do cliente, servidor e identificador da requisição. Não registra senhas, hashes de senha nem tokens. Erros técnicos ficam no log interno; o usuário recebe uma mensagem genérica.

## Backup e atualização

Backups novos são verificados pelo SQL Server e protegidos com AES-256-GCM. Exporte a chave de recuperação com `ops/export_backup_key.py` para um cofre externo protegido, usando senha forte, e teste uma restauração em banco separado. A chave DPAPI local sozinha não permite recuperar após perda do servidor.

Mantenha cópias externas, retenção definida e permissões restritas. Atualize Windows, SQL Server, Python e dependências, validando em ambiente separado. O script específico de GDR fornecido deve ser revisto conforme versão/ramo da instância; não representa diagnóstico de nenhuma instalação pública.

```powershell
python -m pip_audit -r requirements-lock.txt --no-deps --disable-pip
```

O `pip-audit` é uma ferramenta de manutenção e não uma dependência do processo web. Uma verificação sem vulnerabilidades conhecidas não substitui revisão de código e manutenção contínua.
