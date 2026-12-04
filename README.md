# HSG Ponto

Sistema web de justificativas de ponto, com organização por setor, conferência administrativa e importação de planilhas Excel. Desenvolvido em Python/Flask, JavaScript e SQL Server para uso interno em Windows.

Esta publicação contém código e exemplos de configuração. Dados de colaboradores, contas reais, senhas, bancos, backups, certificados da instalação e endereços internos não fazem parte do repositório. O histórico Git começa nesta publicação.

## Manuais de utilização

- [Manual do usuário](docs/MANUAL_USUARIO.md): acesso, cadastro pelo setor, consulta, relatórios e senha.
- [Manual do administrador](docs/MANUAL_ADMINISTRADOR.md): gestão de contas, conferência, correções, cancelamento e acompanhamento.

- Guias ilustrados em PDF: [Usuário](docs/manuais/Manual-Usuario-Ilustrado.pdf) e [Administrador](docs/manuais/Manual-Administrador-Ilustrado.pdf), com telas e marcações numeradas.

## Funcionalidades

- Justificativas com data, setor, colaborador, responsável, observação e múltiplos motivos.
- Motivos: falta, banco de horas, atestado, saída antecipada, troca de folga e outro motivo.
- Listagem por data mais recente, filtros, paginação, exportação e impressão.
- Conferência de registros e preservação da origem importada.
- Administrador com acesso global e gestão de usuários.
- Técnico/editor limitado ao próprio setor, com cadastro e consulta; sem edição após salvar.
- Leitor com consulta global, exportação e impressão, sem alteração de justificativas.
- Data e setor definidos automaticamente para o editor.
- Alteração da própria senha com confirmação da atual; reset de outras contas exclusivo do administrador.

## Segurança

Argon2id com salt individual e migração dos hashes scrypt após login correto; senhas novas de 12 a 128 caracteres; bloqueio por conta/IP; expiração por inatividade e limite absoluto de sessão; autorização no servidor; SQL parametrizado; proteção CSRF e XSS; auditoria; HTTPS; cofre DPAPI; serviço sem privilégios administrativos e backups autenticados com AES-256-GCM.

Consulte [a documentação de segurança](docs/SEGURANCA.md) para limites e procedimentos.

## Estrutura

```text
app/                         API, interface, esquema, importação e backup
app/static/                  JavaScript, CSS e identidade visual
app/templates/               Página da aplicação
ops/                         Serviço Windows, instalação e manutenção
ops/sql/                     Migração e privilégios mínimos do SQL Server
docs/                        Instalação, segurança e distribuição de confiança
requirements-lock.txt        Dependências Python fixadas
requirements-hashed.txt      Hashes dos pacotes Windows x64/CPython 3.14
.env.example                 Variáveis de exemplo, sem credenciais
```

## Instalação

Pré-requisitos: Windows, Python 3.14 x64, SQL Server, Microsoft ODBC Driver 18 e uma identidade administrativa autorizada à instalação. A conta web usa autenticação Windows com privilégios mínimos; não execute a aplicação como administrador ou `sa`.

Siga [o procedimento de instalação](docs/INSTALACAO.md). Os exemplos usam `C:\HSGPonto`, SQL Express `SQLEXPRESS` e HTTPS em `8443`; configure a instância, o endereço e a faixa de rede da sua instalação antes de executar.

A importação inicial é opcional. Sem `data/source.xlsx`, o banco começa sem justificativas. Planilhas e arquivos de acesso inicial devem permanecer privados. O código de importação permite configurar um responsável padrão da Farmácia por `HSG_PHARMACY_SUPERVISOR`, sem nomes pessoais no código.

## Verificações

```powershell
python -m compileall -q app ops
node ops/security_ui.cjs app/static/app.js
```

`ops/security_regression.py` cria um banco isolado para verificar autenticação, bloqueio, sessões, permissões, SQL Injection e entradas. Leia o arquivo antes de executar: exige uma instalação de testes e uma identidade SQL de manutenção autorizada. As credenciais fixas presentes nesses testes são fictícias.

`ops/verify_security_live.py` é uma ferramenta administrativa de validação e restauração em base separada. Não deve ser executada como parte de uma requisição web. A atualização do mecanismo SQL possui procedimento próprio e deve considerar todos os bancos da instância.

Os logos e a marca HSG identificam a aplicação; mantenha a gestão de direitos desses arquivos separada de qualquer licença futura do código.
