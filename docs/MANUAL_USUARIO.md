# HSG Ponto — Manual do usuário

Versão de 04/12/2026. Destinado aos usuários dos setores e ao perfil de leitura.
<!-- visual-guide: intro -->
**[Baixar o guia visual em PDF](manuais/Manual-Usuario-Ilustrado.pdf)**

As imagens usam dados fictícios. Siga os números nas telas e as legendas correspondentes; clique na imagem para ampliar.
<!-- /visual-guide -->

## 1. Entrar e identificar seu acesso

<!-- visual-guide: ## 1. Entrar e identificar seu acesso -->

![Guia visual: Entrar no sistema](imagens/manual/01-login.png)

<!-- /visual-guide -->

1. Conecte o computador à rede interna e abra o endereço HTTPS informado pela TI.
2. Preencha **Usuário** e **Senha** e clique em **Entrar no sistema**.
3. Confira o nome da conta e, quando aplicável, o setor exibido no topo da tela.

| Seu acesso | O que permite |
| --- | --- |
| Editor do setor | Consultar e cadastrar justificativas do setor vinculado à conta. Depois de salvar, somente consultar. |
| Leitor — todos os setores | Consultar justificativas de todos os setores, exportar e imprimir relatórios. |

O leitor não cadastra nem confere justificativas. Correções, cancelamentos e conferências são feitos pelo administrador. Se o setor ou perfil estiver incorreto, solicite o ajuste antes de cadastrar.

Ao reabrir ou recarregar a página, entre novamente. A sessão encerra após **30 minutos sem interação** e tem limite de **8 horas**, mesmo com uso contínuo. Alterações ainda não salvas podem ser perdidas.

## 2. Entender o menu

- **Visão geral:** apresenta totais e gráficos conforme os filtros e seu acesso.
- **Justificativas:** permite consultar os registros e, para editores, cadastrar novas ocorrências.
- **Conferência:** mostra registros aguardando análise do administrador. O número ao lado do menu corresponde às pendências dentro do seu acesso, sem aplicar os filtros da lista.
- **Alterar senha:** altera a senha da própria conta.
- **Sair:** encerra o acesso. Use este botão ao terminar, especialmente em computadores compartilhados.

## 3. Cadastrar uma justificativa

<!-- visual-guide: ## 3. Cadastrar uma justificativa -->

![Guia visual: Cadastrar: dados e motivo](imagens/manual/04-novo-dados.png)

![Guia visual: Cadastrar: revisar e salvar](imagens/manual/05-novo-salvar.png)

<!-- /visual-guide -->

Disponível para o editor do setor.

1. Clique em **Nova justificativa**.
2. Confira **Data da ocorrência** e **Setor**. São definidos automaticamente pelo sistema; somente o administrador pode alterá-los.
3. Informe o nome do **Colaborador** e confira a grafia.
4. Marque pelo menos um **Motivo da justificativa**: Falta, Banco de horas, Atestado, Saída antecipada, Troca de folga ou Outro motivo. Marque mais de um somente quando a ocorrência realmente envolver ambos.
5. Preencha a **Observação** com a descrição da ocorrência. Selecionar um motivo não substitui esse preenchimento. Ao escolher **Outro motivo**, explique qual foi a ocorrência.
6. Preencha o **Supervisor responsável**.
7. Revise todos os campos e clique em **Salvar justificativa**. Aguarde a confirmação de gravação.

O novo registro fica como **Registrado**, aguardando conferência administrativa. Depois de salvo, o editor não consegue editar nem cancelar. Para corrigir, informe ao administrador o número da justificativa e a alteração necessária.

Exemplo fictício de observação: “Banco de horas referente à saída antecipada autorizada pelo responsável.” Use os dados reais da ocorrência, sem copiar o exemplo automaticamente.

## 4. Localizar e abrir registros

<!-- visual-guide: ## 4. Localizar e abrir registros -->

![Guia visual: Encontrar e consultar justificativas](imagens/manual/02-consulta.png)

<!-- /visual-guide -->

1. Entre em **Justificativas**.
2. Use **Buscar** para pesquisar por colaborador, responsável ou observação.
3. Combine, se necessário, os filtros **Setor**, **Motivo**, **De**, **Até** e **Situação**. O editor permanece limitado ao próprio setor.
4. Clique em **Abrir** para consultar os detalhes. A lista é ordenada pela data mais recente.
5. Use **Anterior**, **Próxima** e **Por página** para navegar. **Limpar filtros** remove os critérios aplicados.

As datas **De** e **Até** filtram a data da ocorrência e incluem os dias informados. A data inicial deve ser anterior ou igual à final. Registros antigos sem data não aparecem quando há um filtro de período.

**Ativos**, no filtro Situação, reúne registros não cancelados; não significa apenas pendências. Para localizar cancelados, escolha **Cancelado** ou **Todas**.

Para buscar informações mais recentes, clique em **Atualizar**. Se a lista ficar vazia, confira os filtros antes de cadastrar a mesma ocorrência novamente.

## 5. Entender a situação

| Situação | Significado |
| --- | --- |
| Registrado | Cadastro salvo, aguardando conferência do administrador. |
| Conferir | Registro pendente de análise ou com informações que precisam ser verificadas. No formulário aparece como Aguardando conferência. |
| Conferido | Conferência concluída pelo administrador. |
| Cancelado | Registro cancelado, mantido para consulta e histórico. |

**Registrado** e **Conferir** aparecem na fila **Conferência**. O usuário pode acompanhar a pendência, mas a conclusão é administrativa.

## 6. Exportar e imprimir

<!-- visual-guide: ## 6. Exportar e imprimir -->

![Guia visual: Exportar, imprimir e atualizar](imagens/manual/03-relatorios.png)

<!-- /visual-guide -->

1. Aplique os filtros desejados em **Justificativas** ou **Conferência**.
2. Clique em **Exportar para Excel** para baixar `justificativas-hsg.csv`, um arquivo que pode ser aberto no Excel.
3. Para imprimir, clique em **Imprimir relatório** e escolha a impressora ou a opção de salvar em PDF, quando disponível no navegador.

A exportação e a impressão consideram todos os resultados dos filtros, inclusive outras páginas, respeitando o acesso da conta. Confira o período e o setor antes de compartilhar. Se o Excel abrir os dados em uma única coluna, importe o CSV usando **ponto e vírgula** como separador e **UTF-8** como codificação.

## 7. Alterar a própria senha

<!-- visual-guide: ## 7. Alterar a própria senha -->

![Guia visual: Alterar a própria senha](imagens/manual/06-senha.png)

<!-- /visual-guide -->

1. Clique em **Alterar senha**, no topo da tela.
2. Informe a **Senha atual**.
3. Digite uma **Nova senha** de **12 a 128 caracteres**, diferente da atual e sem combinações previsíveis.
4. Repita em **Confirme a nova senha** e clique em **Salvar nova senha**.

A alteração encerra outras sessões da mesma conta e mantém a sessão atual. Não é obrigatório trocar a senha no primeiro login. Se esquecer a senha, procure o administrador; não existe recuperação automática por e-mail na tela de acesso.

Após cinco tentativas incorretas na conta, o acesso pode ficar bloqueado por quinze minutos. Aguarde o prazo e confira a credencial antes de tentar novamente. Muitas falhas na mesma máquina/rede também podem provocar bloqueio.

## 8. Resolver dúvidas comuns

| O que aconteceu | Como proceder |
| --- | --- |
| Não consigo alterar a data, o setor ou um registro já salvo. | É a regra do editor. Solicite a alteração ao administrador. |
| Não aparece Nova justificativa. | Confira se o acesso é de leitor. Esse perfil permite consulta. |
| Não encontro um registro. | Use Limpar filtros, confira o período, a situação e o setor da conta. |
| O registro não saiu da Conferência. | Consulte sua situação: Registrado e Conferir continuam pendentes até a confirmação administrativa. |
| O registro parece não ter sido salvo. | Aguarde a mensagem, atualize e pesquise a ocorrência antes de repetir o cadastro. |
| A página voltou para o login. | Entre novamente. Isso pode ocorrer por expiração, recarga da página ou alteração do acesso. |
| O navegador alerta sobre o certificado ou o sistema não abre. | Acione a TI e informe o endereço utilizado e a mensagem exibida. |

Ao pedir ajuda, informe o número da justificativa, a ação realizada e a mensagem apresentada. Não envie sua senha.

Veja também o [Manual do administrador](MANUAL_ADMINISTRADOR.md).
