# HSG Ponto — Manual do administrador

Versão de 04/12/2026. Destinado à administração dos acessos e das justificativas pela interface do sistema.
<!-- visual-guide: intro -->
**[Baixar o guia visual em PDF](manuais/Manual-Administrador-Ilustrado.pdf)**

As imagens usam dados fictícios. Siga os números nas telas e as legendas correspondentes; clique na imagem para ampliar.
<!-- /visual-guide -->

## 1. Acesso e responsabilidades

Entre pelo endereço HTTPS fornecido pela TI com uma conta de **Administrador**. O menu **Usuários** identifica as funções de gestão de acessos.

| Ação | Administrador | Editor do setor | Leitor |
| --- | --- | --- | --- |
| Consultar justificativas | Todos os setores | Próprio setor | Todos os setores |
| Cadastrar justificativas | Todos os setores | Próprio setor | Não |
| Editar depois de salvar e alterar a data | Sim | Não | Não |
| Conferir ou cancelar justificativas | Sim | Não | Não |
| Exportar e imprimir | Todos os setores | Próprio setor | Todos os setores |
| Consultar origem e histórico no detalhe | Sim, quando disponíveis | Não | Não |
| Gerenciar contas e redefinir senhas de terceiros | Sim | Não | Não |
| Alterar a própria senha | Sim | Sim | Sim |

O uso geral de filtros, relatórios, acesso e troca da própria senha está no [Manual do usuário](MANUAL_USUARIO.md). A administração pela tela não exige acesso ao banco ou ao servidor.

## 2. Criar e ajustar acessos

<!-- visual-guide: ## 2. Criar e ajustar acessos -->

![Guia visual: Administrar os acessos](imagens/manual/07-acessos.png)

<!-- /visual-guide -->

### Criar uma conta

<!-- visual-guide: ### Criar uma conta -->

![Guia visual: Criar um usuário](imagens/manual/08-novo-usuario.png)

<!-- /visual-guide -->

1. Abra **Usuários** e clique em **Novo usuário**.
2. Preencha **Nome** e **Usuário**. O login aceita letras, números, ponto, hífen e sublinhado, sem espaços.
3. Em **Perfil / setor**, escolha **Administrador**, **Leitor — todos os setores** ou um setor no grupo **Editores por setor**.
4. Informe a senha inicial, com **12 a 128 caracteres**, e clique em **Salvar acesso**. A nova conta fica ativa.
5. Entregue a credencial ao responsável por um canal autorizado. A pessoa pode alterar a própria senha após entrar, sem exigência de troca no primeiro login.

Escolher um setor cria um editor restrito àquele setor. O perfil **Leitor — todos os setores** é o indicado para a Diretoria quando ela precisa acompanhar todos os setores sem alterar justificativas. Use Administrador somente para quem exercer a gestão.

Se o setor necessário não aparecer, solicite sua inclusão à TI. A tela de usuários seleciona setores já cadastrados.

### Alterar perfil, setor ou situação

<!-- visual-guide: ### Alterar perfil, setor ou situação -->

![Guia visual: Alterar perfil, senha ou situação](imagens/manual/09-editar-acesso.png)

<!-- /visual-guide -->

1. Em **Usuários**, encontre a conta e clique em **Editar acesso**.
2. Ajuste **Perfil / setor** e **Acesso ativo**, conforme necessário.
3. Deixe o campo de senha vazio para manter a senha atual.
4. Clique em **Salvar acesso**. A alteração encerra as sessões da conta, que precisará entrar novamente.

**Nome** e **Usuário** ficam bloqueados nessa edição. Solicite à TI uma correção desses dados. Para suspender uma conta, desmarque **Acesso ativo**; para reativá-la, marque novamente e salve. O administrador não pode desativar nem retirar o perfil administrativo da própria conta pela tela.

### Redefinir a senha de outra conta

1. Abra **Editar acesso** na conta correta.
2. Digite a nova senha em **Senha inicial ou nova senha**.
3. Confirme o perfil e a situação antes de clicar em **Salvar acesso**.
4. Informe a nova credencial ao responsável por um canal autorizado.

Não é necessário conhecer a senha anterior. A redefinição encerra as sessões da conta e limpa seu bloqueio por tentativas; um eventual bloqueio por IP pode continuar até o prazo de quinze minutos.

## 3. Conferir justificativas

<!-- visual-guide: ## 3. Conferir justificativas -->

![Guia visual: Localizar pendências de conferência](imagens/manual/10-fila.png)

![Guia visual: Revisar os dados da justificativa](imagens/manual/11-conferir.png)

![Guia visual: Concluir ou manter pendente](imagens/manual/12-concluir.png)

<!-- /visual-guide -->

1. Abra **Conferência**. A fila inclui as situações **Registrado** e **Conferir**; **Registrado** ainda aguarda análise administrativa.
2. Aplique os filtros desejados e clique em **Conferir** na linha do registro.
3. Revise data, setor, colaborador, motivos, observação e supervisor responsável. Leia os avisos de pendência.
4. Consulte **Origem na planilha**, quando disponível, e **Histórico de alterações** para apoiar a análise.
5. Corrija o que for necessário. Para concluir, preencha data, setor, colaborador, observação, supervisor e pelo menos um motivo.
6. Confirme **Situação: Conferido**. A **Nota de conferência (opcional)** pode registrar o que foi corrigido, mas não é obrigatória.
7. Clique em **Confirmar conferência** e aguarde a confirmação. O registro sai da fila e o contador é atualizado.

Ao abrir uma pendência, o formulário pode trazer **Conferido** pré-selecionado. **A conclusão só acontece ao salvar.** Se ainda houver dúvida, selecione **Aguardando conferência** antes de salvar as correções, ou use **Fechar** para sair sem gravar as alterações.

O contador do menu considera todas as pendências acessíveis à conta, sem os filtros da lista. Por isso, pode ser maior que o número exibido após filtrar um setor ou período. Se o registro continuar aparecendo, clique em **Atualizar** e confira sua situação.

## 4. Cadastrar ou corrigir uma justificativa

Para cadastrar, clique em **Nova justificativa**, selecione setor e data, preencha os demais campos e escolha a situação antes de salvar. Somente o administrador altera a data e pode cadastrar em qualquer setor disponível.

Para corrigir um registro existente:

1. Localize-o em **Justificativas** e clique em **Abrir** ou **Conferir**.
2. Confira o número da justificativa e altere os campos necessários.
3. Confira a **Situação**: em uma pendência, mantenha **Aguardando conferência** se a análise ainda não terminou; use **Conferido** quando estiver concluída.
4. Clique em **Salvar justificativa** ou **Confirmar conferência**, conforme o botão exibido, e aguarde a confirmação.

Nos registros antigos, o texto `null` indica uma observação que estava vazia na migração. Preencha a descrição correta para salvar uma alteração. Esse texto não é aceito como nova observação. Use **Banco de horas** para o motivo correspondente e descreva o contexto no campo de observação; não suponha classificação automática pelo texto digitado.

Se o sistema avisar que outra pessoa alterou o registro, reabra a justificativa e confira a versão mais recente antes de repetir a alteração. Fechar o formulário sem salvar descarta as mudanças ainda não gravadas.

## 5. Cancelar um registro

<!-- visual-guide: ## 5. Cancelar um registro -->

![Guia visual: Cancelar com justificativa](imagens/manual/13-cancelar.png)

<!-- /visual-guide -->

1. Abra a justificativa correta e clique em **Cancelar registro**.
2. Preencha o **Motivo do cancelamento**, obrigatório.
3. Confira o número e os dados da ocorrência e clique em **Confirmar cancelamento**.

O registro permanece no histórico como **Cancelado** e sai das consultas de ativos e da fila de conferência. Para consultá-lo, use a situação **Cancelado** ou **Todas** em Justificativas.

Registros cancelados ficam somente para leitura, inclusive para administradores. A interface não oferece reativação. Se for necessário um novo lançamento, confira os dados e registre uma nova justificativa com referência ao cancelamento na observação, conforme o procedimento interno.

## 6. Consultar origem, histórico e relatórios

<!-- visual-guide: ## 6. Consultar origem, histórico e relatórios -->

![Guia visual: Exportar, imprimir e atualizar](imagens/manual/03-relatorios.png)

<!-- /visual-guide -->

- **Origem na planilha:** mostra arquivo, aba, linha e valores originais, somente em registros importados que possuam essa referência.
- **Histórico de alterações:** apresenta ações registradas, responsável e data/hora, com mudanças de campos quando disponíveis.
- **Exportar para Excel:** baixa `justificativas-hsg.csv`, compatível com Excel, considerando todos os resultados dos filtros.
- **Imprimir relatório:** reúne os resultados filtrados e abre a impressão do navegador; é possível salvar em PDF quando essa opção estiver disponível.

Confira busca, setor, motivo, período e situação antes de gerar um relatório. A paginação da tela não limita a exportação ou impressão. Totais e gráficos da **Visão geral** também respeitam os filtros; um registro pode ter vários motivos, portanto a soma dos motivos pode superar a quantidade de justificativas.

O histórico apresentado no detalhe é o das justificativas. A interface não possui uma tela geral de auditoria de login e segurança; solicite essa consulta à TI quando necessário.

## 7. Senha, sessão e encerramento

<!-- visual-guide: ## 7. Senha, sessão e encerramento -->

![Guia visual: Alterar a própria senha](imagens/manual/06-senha.png)

<!-- /visual-guide -->

Para trocar sua senha, use **Alterar senha**, informe a atual e confirme uma nova senha de 12 a 128 caracteres. A troca encerra outras sessões da conta e mantém a sessão atual.

O acesso pode ser bloqueado por quinze minutos após cinco falhas por conta ou excesso de falhas por IP. A sessão encerra após trinta minutos sem interação e tem limite de oito horas. Recarregar ou reabrir a página exige novo login. Salve o trabalho e use **Sair** ao encerrar o atendimento.

## 8. Rotina de acompanhamento e suporte

1. Confira as pendências em **Conferência** e priorize os registros que precisam de correção.
2. Resolva solicitações dos setores usando o número da justificativa, evitando lançamentos duplicados.
3. Revise acessos ao mudar responsáveis e suspenda as contas que não devem continuar ativas.
4. Verifique os filtros antes de compartilhar relatórios e use apenas os canais autorizados.
5. Encaminhe à TI falhas de conexão, certificado, lentidão persistente, novos setores ou necessidade de consultar logs técnicos. Informe a ação, o horário, o número do registro e a mensagem; não envie senhas.

Backup, restauração, distribuição de certificados, atualização do SQL Server e manutenção do serviço são tarefas de infraestrutura. Os procedimentos estão em [Instalação](INSTALACAO.md) e [Segurança e operação](SEGURANCA.md); não são executados pelos menus de utilização.
