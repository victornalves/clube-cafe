# Pendências — Lista Única

11/11/2026 · revisão 8 · junta, sem repetição, as perguntas abertas das seis frentes mais o que as reuniões com o Wado abriram (24/09, 01/10, 07/10 e 10/11). Ver `planejamento/atas-reunioes-wado.md`, `planejamento/reunião 3.md`, `planejamento/reunião 4.md`, `planejamento/reunião 5.md` e `consolidacao-rev5.md`.

**Rev. 8 (reunião 5, 10/11, primeira sobre o MVP rodando):** entram 1.72 a 1.75 e 2.30 a 2.33. A 1.36 e a 2.21 (modalidades) e a 1.44 (pagamento adiantado) foram respondidas; a 1.45 ganhou o segundo corretor.

**Rev. 7:** entram 1.45 a 1.71, 2.28 e 2.29, que até aqui só existiam nas notas de rodapé dos mockups (reuniões 3 e 4). Novo tema: limite de negociação e análise de risco. A 1.29 (seguro) e a 1.44 (pagamento adiantado) foram atualizadas. A mesma lista, com coluna para a decisão, está em `pendencias-decisoes.xlsx`.

Organizada por **quem responde**, para cada bloco virar uma reunião ou um e-mail. Dentro de cada bloco, o que trava preço vem primeiro.

Legenda da coluna Trava: **P** preço · **A** arquitetura · **F** fluxo · **O** operação

---

## 1. Cliente — reunião de validação

Usar junto com o roteiro de `mockup/README.md`.

**Decidido em 01/10/2026:** o clube usa o termo **"membro"**, nunca "sócio" — na prática não é juridicamente um clube de sócios.

**Decidido em 07/10/2026** (reunião 4, com Gesiel; esclarecido por Victor em 21/10):

- **Toda assinatura usa certificado digital**, token ou arquivo: proposta de adesão, indicação dos recomendantes, termos iniciais, registros. Vale também para o recomendante de fora do clube. Isso encerra a linha da assinatura por e-mail sem certificado (1.25, 1.26, 2.18, 2.19, 3.14, 3.15). Se e-CNPJ também é aceito ainda está em aberto (1.40).
- O nível de exigência de assinatura fica **parametrizável** por uma ou mais flags (1.42). O padrão é certificado em tudo.
- **O corretor preenche, mas não assina pelo produtor.** Ele pode cadastrar a proposta de adesão do produtor e, na negociação, preencher o registro e mediar. O produtor recebe cada pedido de assinatura por e-mail e assina com o próprio certificado. O clube aprova a adesão normalmente.
- O membro assina os termos iniciais **uma vez só**, no primeiro ingresso. Mudança de termos vira **circular de aviso**, pelo sistema e por e-mail.
- **Intermediário (corretor)** passa a ser parte do registro. Se quem está logado é corretor, o papel vem marcado.
- Usar **"limite de negociação na plataforma"**, nunca "crédito".

**Decidido em 10/11/2026** (reunião 5, sobre o MVP; ver `planejamento/reunião 5.md`):

- **Não existe modalidade de liquidação:** toda operação é física, conforme o contrato. Washout fica para outro momento (responde 1.36 e 2.21; 1.41 e 2.26 continuam em aberto, sem pressa).
- **Novo registro é a primeira aba** e a página de entrada do membro; a listagem é secundária.
- **A contraparte é encontrada por busca pelo nome**, nunca por lista de todos os membros. Os termos de privacidade autorizam a consulta de quem é membro.
- **Adesão aberta a não produtores**, inclusive estrangeiros. Atuação: produtor, cooperativa, comerciante (no lugar de exportadora), industrial (no lugar de torrefadora), corretor. Sacas por safra e coordenadas da fazenda só para produtor; coordenadas opcionais.
- **Aceite na adesão**, no estilo de loja de aplicativos: termos de uso, LGPD, estatuto, comitês, contratos e padrões de qualidade. No primeiro acesso depois da aprovação, não há novo aceite.
- **Pagamento adiantado:** total ou parcial, com o valor no parcial, sem justificativa (responde 1.44).
- **Prazo na B3:** o campo de prazo tem 3 dígitos (até 999 dias), sem efeito jurídico. Prazo maior vai como 999.
- **Entrega** até dezembro de 2029.

### Travam preço ou arquitetura

| # | Pergunta | Trava | Origem |
|---|---|---|---|
| 1.1 | Que certificado os membros têm hoje: A1, A3 em token, A3 em nuvem, nenhum? Com proporção aproximada | P A | Panorama 1 |
| 1.2 | **Só se a 1.1 responder "token" e a 1.25 responder "não".** Algum membro assina de Mac ou Linux? Aceita usar Chrome ou Firefox, já que a Lacuna não suporta Safari? | P | Panorama 2; Lacuna §2. Com a D4Sign descartada, só muda teste e suporte, não o fornecedor |
| 1.3 | Quem emite CPR: só pessoa física, ou também cooperativa e empresa? | A | Panorama 4. Clicksign só aceita e-CPF |
| 1.4 | ~~A contraparte precisa ser membro aprovado, ou pode assinar como convidada externa?~~ **Respondida pelo cliente em 24/09/2026: todo signatário é membro. Não há assinatura com parte de fora do clube.** Vale a Hipótese A (RN-62) | — | Regras RN-62/63 |
| 1.5 | Volume esperado de CPRs por mês, e quantas partes por CPR | P | Panorama 8 |
| 1.6 | As CPRs terão garantia real (hipoteca, penhor, alienação fiduciária)? | A | Panorama 3. Muda o nível mínimo de assinatura |
| 1.7 | O clube banca certificado para quem não tem? Aceita assinatura avançada gov.br quando não houver garantia real? | P | Panorama 5, 6 |
| 1.8 | **Aceite informado, por escrito.** O fornecedor de assinatura também guarda uma cópia do contrato: administrador do painel dele vê todos os contratos, fora da nossa auditoria; a exclusão de contrato finalizado é manual; a guarda dura enquanto houver conta. Mitigações: poucos logins, logs de auditoria (plano Avançado), cópia própria baixada na hora, responsável nomeado pelo expurgo. De acordo? | A | Consolidação C-10; Clicksign §7. Se "não", sobra só a Lacuna Rest PKI clássica, que recebe apenas o hash |
| 1.9 | Campos reais do cadastro e do registro. Levar o mapa de campos da B3 | P | Regras RN-05, §3.2; B3 §2 |
| 1.10 | Três papéis de backoffice ou dois | P | Regras RN-37 |
| 1.25 | ~~Aceita assinatura por e-mail, sem certificado, para CPR sem garantia real?~~ **Respondida em 07/10/2026: não.** Toda assinatura usa certificado digital | — | `estudo-assinatura-sem-certificado.md` |
| 1.26 | ~~Haverá CPR com garantia real no início? Se sim: e-mail com fator extra, ICP só nesses casos, ou fora do MVP?~~ **Perde o sentido em 07/10/2026:** certificado vale para qualquer CPR, com ou sem garantia real | — | Idem, §4 |
| 1.40 | **Cadastro de empresa.** O membro é sempre uma pessoa (CPF) que pode estar vinculada a uma ou mais empresas (CNPJ), ou existe cadastro direto de CNPJ como membro? Junto com isso: aceitar **e-CNPJ** na assinatura, ou só o e-CPF do representante? Decide quem é a parte do registro, como se comprova o poder de representação (contrato social, procuração) e quais fornecedores de assinatura servem (a Clicksign só aceita e-CPF) | A P | Reunião 4, 07/10; esclarecimento de 21/10. Liga 1.3 e 1.31 |
| 1.42 | **Nível de exigência de assinatura parametrizável.** Quais níveis existem (certificado ICP-Brasil, avançada, e-mail), a que se aplica cada flag (tipo de documento, tipo de parte, valor, garantia real) e quem pode alterar. Padrão definido: certificado em tudo | A | Reunião 4, 07/10; esclarecimento de 21/10 |
| 1.29 | O item **"Seguro"**. **Respondida em parte, 01/10:** é um seguro de performance, oferecido aos dois lados da transação, como serviço padrão, se o clube conseguir quem ofereça. Resta: quem paga, como é cotado, quem oferece, e se é opcional ou padrão em todo registro | A | Reunião 2, 24/09; reunião 3, 01/10; mockup 07, 07b |
| 1.48 | O cadastro precisa de dados da propriedade (matrícula, área, CAR) além do que está no mockup? Muda o formulário da proposta e o tamanho da Fase 1 | P | Mockup 11. Liga 1.9 |
| 1.49 | Quantos modelos de contrato entram no escopo fechado? Proposta: um no primeiro ciclo, adicionais cotados por unidade | P | Mockup 07 |
| 1.55 | **Armazém com dois papéis:** armazém geral (só entrega, não negocia) e armazém negociante. Um cadastro com dois papéis, ou dois tipos de cadastro? O armazém credenciado vira membro automaticamente? Vado disse que sim, mas ficou de reavaliar | A | Reunião 3, 01/10; mockup 18, 18b; diagrama C2 |
| 1.58 | **Papel "cúpula"** (define limite, recebe aviso urgente, libera ou nega registro retido, expulsa membro): tem login no sistema ou só recebe o aviso? Quem está na lista, ordem de chamada, tempo antes de escalar, e se a ligação com IA só informa ou também recebe a decisão por voz | A | Reunião 3, 01/10; mockup 21, 22b; diagrama D1 |

### Travam fluxo

| # | Pergunta | Trava | Origem |
|---|---|---|---|
| 1.11 | Critérios de entrada no clube e motivos de recusa | F | Regras RN-04, RN-13 a 23 |
| 1.12 | Recusado pode pedir de novo? Com carência, com limite? O que ele recebe como resposta? | F | ~~Regras RN-27, 28, 30~~ **Respondida em 24/09: sem bloqueio automático.** Proponente recusado pode propor de novo a qualquer momento; a proposta nasce em base separada, onde o CPF pode se repetir |
| 1.13 | ~~Quem pode criar um registro? O corretor cria pelas partes? O corretor assina?~~ | — | Regras RN-52, RN-59. **Respondida em 24/09 e 07/10:** qualquer parte membro pode preencher envolvendo a outra. O corretor é opcional, entra como parte "intermediário", pode preencher e mediar, e nunca assina pelo produtor |
| 1.14 | O autor pode descartar rascunho, cancelar durante a coleta de assinaturas, e corrigir depois de uma recusa? | F | Regras L-01, L-02, L-08. **Parcial, 24/09:** cancelar não exige motivo registrado nem aprovação, na leitura de Wado ("não quer saber de tentativa que não efetivou") — confirmar se isso vale também para cancelamento já assinado |
| 1.15 | Falha claramente passageira da B3 pode ser reenviada automaticamente, ou toda falha passa por uma pessoa? | F | Consolidação I-03. **Reforçado em 24/09:** Wado tratou falha de registro como "erro grave" e quer prevenção antes do envio, não só correção depois. Ver 1.35 |
| 1.16 | Cancelar ou reassinar contrato de valor alto exige segunda pessoa aprovando? | F | Mockup 10 |
| 1.17 | Membro pode alterar o próprio cadastro sem aprovação? Membro precisa de segundo fator para entrar? | F | Mockup 2, 3 |
| 1.18 | O membro pode ver quem do backoffice abriu o contrato dele? | F | Mockup 16 |
| 1.27 | **Respondida em parte, 07/10: o recomendante externo também assina com certificado digital.** Resta o fluxo: como ele recebe o pedido e se identifica sem ser membro. Pergunta original: um recomendante da proposta de adesão pode ser alguém de fora do clube ("de renome no mercado"). Como essa pessoa assina a recomendação, se ela não é membro e a Hipótese A (RN-62) diz que todo signatário é membro? É uma exceção só para a adesão, com um fluxo de assinatura próprio? | F | Reunião 2, 24/09. Contradiz RN-62/63 se não for tratado como exceção |
| 1.28 | O comitê de admissão precisa de registro formal no sistema (conta, voto individual), ou o backoffice só gera um relatório para a reunião semanal e depois materializa a decisão tomada offline, com um parecer opcional por pedido? | F | Reunião 2, 24/09 e esclarecimento de 01/10 |
| 1.31 | Uma parte do registro (empresa) pode precisar de mais de um signatário. Quantos signatários no máximo por parte? Todos precisam assinar dentro da mesma janela de 5 a 15 minutos do envelope? | F | Reunião 2, 24/09 |
| 1.35 | O que fazer quando o payload de um registro tem alta chance de falhar na B3 (dado fora do domínio, formato inválido). Existe validação prévia aceitável antes de liberar o envelope para assinatura, para nunca assinar um contrato que vai falhar no registro? | F A | Reunião 2, 24/09. Wado chama falha de registro de "erro grave": o contrato assinado não pode ficar sem efeito por erro técnico |
| 1.36 | ~~Washout, liquidação por diferença e mudança de local de entrega~~ **Respondida em 10/11: não existe modalidade de liquidação, toda operação é física. Washout fica para outro momento.** Texto original: o próprio Wado não tem certeza de como isso se encaixa numa CPR física só de liquidação física. Esclarecer o que são essas modalidades e se cabem no clube | F | Reunião 2, 24/09; esclarecimento de 01/10. Ver 1.41 |
| 1.41 | **Distrato / washout.** Ideia da reunião 4: um registro paralelo, criado já vinculado ao registro ativo que encerra. Tudo o mais está em aberto e depende do cliente e do escritório: nome, valor a pagar e como é calculado, quem pode propor, quem assina, se passa pelo comitê ou pelo backoffice, e o que acontece com a CPR na B3 (baixa, cancelamento, novo registro). **Ainda em discussão pelo time** | F A | Reunião 4, 07/10; esclarecimento de 21/10 |
| 1.43 | Produtor cadastrado por um corretor: até aceitar os termos iniciais com o próprio certificado, ele fica num estado "pendente" e não pode ser selecionado como parte. Confirma? O convite vai por e-mail com prazo de validade? | F | Reunião 4, 07/10. Proposta nossa para o estado |
| 1.44 | ~~Opção "pagamento já adiantado"~~ **Respondida em 10/11:** total ou parcial, com o valor no parcial. No MVP, o parcial abate do saldo na etapa de pagamento e o total pula a etapa. O que ainda falta detalhar está na 1.74 | F | Reunião 4, 07/10 |
| 1.45 | O corretor, como parte intermediário, também assina o envelope do registro, além do produtor e da outra parte? Já decidido: ele nunca assina pelo produtor. **Proposta nossa, 23/10 (tela 9c):** sim, como interveniente, só o contrato, não a CPR. Falta o aceite do cliente, e o que acontece se só ele não assinar dentro da janela | F | Reunião 4, 07/10; RN-59; mockup 05, 05c |
| 1.46 | Gravação da Mesa de Negociação: o aceite precisa ser de todos os participantes, ou só de quem abre a Mesa? O mockup assume todos. Texto e base legal ficam com o escritório (2.27) | F | Reunião 4, 07/10; mockup 05b |
| 1.50 | Negociação sem a Mesa: as contrapropostas ficam registradas no sistema, ou só o resultado, preenchido pelo autor e aceito pela contraparte? O mockup ilustra a segunda opção | F | Mockup 05b |
| 1.51 | A negociação pode continuar em paralelo à assinatura, ou termina antes de abrir o envelope? Vale com e sem Mesa | F | Mockup 05b |
| 1.52 | Depois de Registrado, o registro ganha status posteriores (em entrega, liquidado, vencido)? Mapear a partir do processo da B3 | F | Reunião 3, 01/10; mockup 10b |
| 1.53 | Depois de registrado: como se faz a liquidação antecipada ou em dia, o membro ainda pode cancelar ou alterar o contrato, e o clube acompanha o cumprimento ou a responsabilidade termina no registro? | F | Mockup 10b |
| 1.54 | **Troca de partes** na liquidação: aditivo (o contrato continua e troca a parte) ou distrato com novo contrato? Quem pode pedir, e o limite de quem assume entra na conta? Aditivo depois de Registrado é aditamento na B3, fora do MVP | F | Reunião 3, 01/10; mockup 23. Ver 2.28 |
| 1.68 | Na tela 05, qualquer membro pode escolher "Sou o corretor" num registro, ou só quem tem cadastro de corretor? Decide se "corretor" é um tipo de cadastro ou um papel por registro | F | Ajuste da tela 05, 23/10 |
| 1.69 | Entrega no armazém: quem informa, o vendedor ou o próprio armazém? O armazém geral emite certificado de depósito (CDA/WA) para o café do clube? | F | Ajuste da tela 10b, 23/10 |
| 1.70 | Liquidação: basta uma das partes confirmar, ou as duas? Quem dá baixa da CPR na B3, o escritório como Agente de Registro (2.10)? | F | Ajuste da tela 10b, 23/10 |
| 1.71 | Ocorrência por falta de entrega ou de pagamento: o que o backoffice faz com ela, além de orientar a arbitragem fora da plataforma (RN-133), e se ela pesa no limite ou no histórico do membro | F | Ajuste da tela 10b, 23/10 |
| 1.72 | **Um corretor de cada lado.** Confirmar com o Adelson se a negociação pode ter corretor do vendedor e corretor do comprador. O MVP já aceita os dois, cada um opcional, e o mesmo corretor nos dois lados; cada corretor assina o contrato como interveniente | F | Reunião 5, 10/11. Liga 1.45 |
| 1.73 | **Pessoas da empresa que só acessam.** Na proposta de empresa, hoje todas as pessoas informadas assinam. Prever na adesão quem só acessa (opera sem assinar) e quem assina com procuração, como no cadastro do backoffice? | F | Reunião 5, 10/11 (exemplo da UZCafé) |
| 1.74 | Pagamento adiantado: o campo fica sem justificativa, mas "ainda a elaborar". O que falta: data do adiantamento, forma (dinheiro ou insumos, como pede a CPR), comprovante? | F | Reunião 5, 10/11 |
| 1.75 | Registro registrado: o membro vê o status na B3 e baixa a CPR e o contrato em PDF. Layout e campos da tela de detalhe ainda a definir | F | Reunião 5, 10/11 |
| 1.62 | O membro vê só seis situações do registro: falha, recusa técnica e correção interna aparecem para ele como "em processamento". Concorda com esse recorte? | F | Mockup 04, 10 |
| 1.63 | Depois de um erro 422 da B3, o reenvio sem mudança fica liberado, ou bloqueado, obrigando outro caminho? | F | Mockup 16a |
| 1.64 | Quem pode editar o envio à B3: qualquer operador, ou só quem tem papel técnico? É a ação de maior poder do sistema | F | Mockup 16b. Liga 1.10 |
| 1.66 | Cancelamento pelo backoffice: o membro é avisado antes, ou só descobre pela tela? Segunda pessoa aprovando é a 1.16 | F | Mockup 16d |

### Limite de negociação e análise de risco

Tema novo da reunião 3 (01/10). Já decidido: o termo é **"limite de negociação na plataforma"**, nunca "crédito" (07/10). O membro não vê o próprio limite: ele fica só no backoffice, na área Limites (23/10). O algoritmo só chama a atenção, quem decide é uma pessoa. Registro de suspeito de fraude é assinado, mas não vai para a B3 até um humano confirmar.

| # | Pergunta | Trava | Origem |
|---|---|---|---|
| 1.56 | Limite: valor inicial, se tem período (hoje é geral, sem período), quem define, e o que conta como "em aberto" (só registrados, ou também assinados e em negociação) | F | Reunião 3, 01/10; mockup 21 |
| 1.57 | Ajuste de limite: quem aprova (uma ou duas pessoas), como o membro pede aumento, já que não vê o limite na plataforma (decidido em 23/10), e se há revisão periódica obrigatória | F | Mockup 21b |
| 1.59 | Registro retido para análise: quem decide é sempre uma pessoa da cúpula, ou o "agente" pode ser a IA da ligação? Em que momento o clube pode negar (antes ou depois da assinatura), e qual o tempo máximo de espera da análise, análogo aos 15 minutos da assinatura? | F | Reunião 3, 01/10; mockup 22 |
| 1.60 | Expulsão de membro: quem decide, com que rito, e o que acontece com os contratos em aberto dele | F | Reunião 3, 01/10 |
| 1.37 | Critério de credenciamento de armazéns: quem aprova, que documentos o armazém apresenta, prazo de validade do credenciamento | F | Reunião 2, 24/09, escopo novo de armazéns |
| 1.38 | Árbitros classificadores: cadastro é interno ao clube? Como o sistema confirma que um árbitro não tem vínculo com nenhuma das empresas envolvidas na negociação, antes de permiti-lo como classificador daquele registro? | F | Idem |
| 1.39 | Fluxo de amostras: quem coleta a amostra, quem aprova, e o que acontece se a amostra for reprovada (negócio cai, ou há tolerância de reclassificação)? | F | Idem |

### Travam operação

| # | Pergunta | Trava | Origem |
|---|---|---|---|
| 1.19 | Quem é avisado quando um registro falha, por qual canal, e em quanto tempo precisa assumir e resolver | O | Regras RN-94 a 96 |
| 1.20 | Prazo de análise de cadastro: dois dias úteis (mockup) ou três (regras)? | O | **Superada em parte, 24/09.** A análise passa a depender da reunião semanal do comitê de admissão, então o prazo realista é de até ~7 dias corridos, não 2 ou 3 dias úteis. Confirmar o número com o cliente |
| 1.21 | Validade do convite, prazo de coleta de assinaturas, lembretes | O | **Superada em parte, 24/09.** A coleta de assinaturas do registro passa a ser uma janela curta e síncrona (5–15 minutos, configurável, default 15 min), não mais dias com lembretes. RN-89 a 92 revistas em `regras-de-negocio.md` |
| 1.22 | Por quanto tempo guardar os registros de auditoria | O | Mockup 14 |
| 1.30 | Prazo de reunião do comitê de admissão: sempre semanal, ou existe análise expressa para caso urgente? | O | Reunião 2, 24/09 |
| 1.47 | Proposta de adesão: validade do link de assinatura do candidato e dos proponentes (maior que os 15 minutos do registro; o mockup usa 10 dias como exemplo), e formato e quantidade de anexos aceitos | O | Mockup 02, 02b, 02c. Na reunião 3, "não colocar prazo" depois do envio ficou como questão de discussão |
| 1.65 | Reassinatura pedida pelo backoffice: que texto o membro recebe por e-mail, para não achar que houve fraude? | O | Mockup 16c |

### Detalhes de tela, não travam nada

| # | Pergunta | Origem |
|---|---|---|
| 1.61 | Mesa de Negociação: quem edita os campos (só quem está "com a palavra", ou qualquer participante) e como resolver edição simultânea. Fica para quando a integração de vídeo for cotada | Mockup 06b |
| 1.67 | A coluna "Membro vê" na lista do backoffice ajuda o operador ou polui a tela? | Mockup 14 |

### Identidade visual, só depois do fluxo aprovado

| # | Pergunta | Origem |
|---|---|---|
| 1.23 | O clube tem nome definitivo e material de marca? | UI 1, 4 |
| 1.24 | O backoffice usa a mesma identidade do membro? | UI 2 |

---

## 2. Escritório sócio

Dois e-mails: um técnico, um jurídico. O técnico destrava trabalho imediatamente.

### E-mail técnico

| # | Pedido | Trava | Origem |
|---|---|---|---|
| 2.1 | Pacote de acesso de **certificação** da B3: `.zip` com certificados, `client_id`, `client_secret` e senha do `.p12` | A | B3 §9.1 |
| 2.2 | Documentação técnica da API de CPR (Swagger ou manual do participante) | P | B3 §9.2 |
| 2.3 | Códigos de conta Cetip (8 dígitos, vão no payload de todo registro): registrador, custodiante, favorecido, agente de pagamento. Custodiante e favorecido são sempre o escritório ou mudam a cada CPR? Os códigos de certificação são os mesmos de produção? | A | B3 §9.3. Fixos viram configuração; variáveis viram campo do formulário |
| 2.4 | Arquivos de domínio vigentes (`Cestas_Produtos`, `Cadastro_Curvas_Moedas_Feeder_Dominios`), ou confirmação de que a API expõe isso por endpoint | P | B3 §9.4. Maior incerteza única da Fase 3, ~8h |
| 2.5 | Contato do RM na B3 e acesso ao SAT | O | B3 §9.8 |
| 2.6 | Quem recebe o aviso de vencimento do certificado da B3 | O | B3 §7 |

### E-mail jurídico

| # | Pergunta | Trava | Origem |
|---|---|---|---|
| 2.7 | ~~Conferir no texto consolidado da Lei 8.929/1994: art. 3º, § 4º, I e II, e art. 12~~ **Texto conferido em 12/09 na versão consolidada da Câmara.** Resta ao escritório validar a interpretação | — | `estudo-assinatura-sem-certificado.md` §1 |
| 2.8 | Qual é a data de emissão da CPR na plataforma: envio para assinatura ou última assinatura? | A | Consolidação I-02. Define quando os 30 dias úteis começam |
| 2.9 | As CPRs do clube entram no SCR? | P | B3 §9.5. Liga sete campos obrigatórios |
| 2.10 | O escritório atua como Agente de Registro? Conta própria, de cliente 1 ou de cliente 2? | F | B3 §9.6 |
| 2.11 | Acordo escrito de uso da credencial: responsabilidade, rotação, revogação | — | B3 §9.7 |
| 2.12 | ~~Corretor fica só no documento, sem campo no registro. Confirma?~~ **Revista em 07/10:** o corretor passa a ser parte "intermediário" no registro do clube. Pergunta nova: ele vai para o payload da B3 ou só para o contrato? | F | B3 §2; reunião 4 |
| 2.13 | Critério de "o contrato já produziu efeito", quem decide entre substituição e aditivo, e em quanto tempo | F | Regras L-05, RN-85, RN-97 |
| 2.14 | PAdES ou CAdES destacado? Carimbo do tempo é obrigatório? | P | Lacuna §8, Clicksign §8 |
| 2.15 | Tarifa da B3 por registro de CPR: valor e quem paga | P | Consolidação I-05 |
| 2.16 | LGPD: base legal, retenção, encarregado, e o que fazer com pedido de exclusão de dado que está em CPR registrada | A | Arquitetura, seção LGPD |
| 2.17 | O escritório ou a B3 já usam algum fornecedor de assinatura? | A | Panorama 9 |
| 2.18 | ~~Superada em 07/10: toda assinatura usa certificado.~~ Como Agente de Registro, aceita registrar CPR assinada por e-mail? Que cláusula de forma de assinatura vai no termo de adesão e na CPR? | A | `estudo-assinatura-sem-certificado.md` |
| 2.19 | ~~Superada em 07/10.~~ E-mail mais login com segundo fator na plataforma enquadra como assinatura avançada? | A | Idem, §3.1 |
| 2.20 | Pix ou biometria facial da Clicksign atendem o art. 3º, § 4º, II para garantia real? | A | Idem, §4 |
| 2.21 | **Respondida pelo cliente em 10/11: só liquidação física por enquanto.** A CPR é física e a liquidação sempre física nos casos até agora descritos. Washout e liquidação por diferença/antecipada aparecem citados pelo cliente como modalidades possíveis. São compatíveis com CPR física, ou pressupõem outro instrumento? | F | Reunião 2, 24/09; ver pendência 1.36 |
| 2.22 | O envelope de assinatura reúne CPR, contrato e eventuais outros documentos numa única sessão de assinatura, com janela curta (minutos). Isso é juridicamente equivalente a assinar cada documento separadamente, para efeito de validade da CPR e do contrato? | A | Reunião 2, 24/09 |
| 2.23 | O termo de adesão do clube (contrato-mãe) é reassinado sempre que a versão mudar. Isso precisa de alguma formalidade adicional (aviso prévio, prazo de carência), ou a reassinatura simples basta? | A | Reunião 2, 24/09 |
| 2.25 | Membro como pessoa física vinculada a empresas, ou cadastro direto de CNPJ? Para assinar pela empresa, basta o e-CPF do representante com poderes comprovados, ou é preciso e-CNPJ? Que documento comprova o poder no cadastro | A | Reunião 4, 07/10; ver 1.40 |
| 2.26 | Distrato / washout como registro paralelo vinculado ao original: que forma jurídica tem, como se calcula o valor e o que se faz com a CPR registrada na B3 | F A | Reunião 4, 07/10; ver 1.41 |
| 2.27 | Termo de aceite para gravar, ou não, a reunião na mesa de negociação: texto, base legal (LGPD) e por quanto tempo guardar a gravação | A | Reunião 4, 07/10 |
| 2.28 | Troca de partes de contrato registrado: que forma jurídica tem (cessão, aditivo, ou distrato com novo contrato) e o que se faz com a CPR registrada na B3 | F A | Reunião 3, 01/10; ver 1.54 |
| 2.30 | **"Local de desenvolvimento" na CPR em venda a descoberto.** A lei da CPR exige o local onde o produto é desenvolvido; o vendedor pode não ter o café ainda, inclusive no exterior. Proposta: declarar o armazém de entrega (ex.: in-store Carapina) como local. Vinícius diz que tem solução simples: qual? | F A | Reunião 5, 10/11 |
| 2.31 | **Estrangeiro como membro e parte de CPR.** O MVP exige CPF ou CNPJ brasileiro de todo candidato, mesmo do exterior (a B3 identifica as partes por CPF/CNPJ, e a Receita emite os dois para não residentes). Confirmar que isso basta para ser credor ou emitente de CPR, e se há registro no Banco Central (capital estrangeiro) | A | Reunião 5, 10/11 |
| 2.32 | **Texto dos termos de adesão:** termos de uso com LGPD, estatuto, comitês, contratos e padrões de qualidade, dizendo que a admissão é discricionária e pode ser negada sem explicação. Vinícius redige e envia | A | Reunião 5, 10/11. Liga 2.29 |
| 2.33 | Lista de documentos da proposta de adesão além da carta de recomendação: procuração, contrato social, outros. E o modelo de CPR do grupo, com o quadro inicial | F | Reunião 5, 10/11 |
| 2.29 | Termo "por decisão do clube, uma transação pode ser negada", sem explicação: redação e validade, inclusive quando as partes já assinaram e o registro fica retido antes da B3 | A | Reunião 3, 01/10; ver 1.59 |
| 2.24 | Recomendante de uma proposta de adesão que não é membro do clube: que natureza tem a assinatura dele (declaração, carta de recomendação, outra), e isso expõe o clube a algum risco se a recomendação for falsa ou interessada? | F | Reunião 2, 24/09; ver pendência 1.27 |

---

## 3. Clicksign

Só vale enviar enquanto a Clicksign for finalista. Nenhum dos dois exige conta criada.

### Suporte técnico

| # | Pergunta | Origem |
|---|---|---|
| 3.1 | Política de reentrega de webhook: tentativas, intervalo, reenvio manual | Clicksign §12.1 |
| 3.2 | Certificado ICP-Brasil funciona dentro do Widget Embedded? | §12.2 |
| 3.3 | São três provedores de nuvem ou seis? Por escrito | §12.3 |
| 3.4 | O sandbox aceita assinatura com certificado ICP real? | §12.4 |
| 3.5 | Perfil PAdES entregue e política de assinatura aplicada | §12.7 |
| 3.6 | O campo `role` aceita os ~60 papéis ou só os 3 do enum? | §12.8 |
| 3.7 | Existe endpoint REST com as URLs de download do assinado? | §12.10 |
| 3.8 | Polling de envelope é permitido? | §12.11 |
| 3.9 | Existe evento de falha de autenticação por certificado? | §12.13 |
| 3.14 | Como funciona a autenticação da `embedded_signature`, e o que aparece no log do documento? | `estudo-assinatura-sem-certificado.md` |
| 3.15 | Quais combinações de autenticação a Clicksign declara como avançada? | Idem |

### Comercial

| # | Pergunta | Origem |
|---|---|---|
| 3.10 | Preço do plano Avançado para 100 documentos/mês | §12.5 |
| 3.11 | Preço do carimbo do tempo, e se pode ser add-on do Start | §12.5, 12.6 |
| 3.12 | Representante legal com e-CPF resolve CPR emitida por PJ? | §12.9 |
| 3.13 | Prazo e custo para liberar o Widget Embedded em produção | §12.12 |

---

## 4. Lacuna

### Comercial

| # | Pergunta | Origem |
|---|---|---|
| 4.1 | O que conta como uma "transação": uma assinatura, ou preparar e completar contam duas? | Lacuna §12.1. Única variável que estoura a opex |
| 4.2 | A isenção de licença do Web PKI vale para o Rest PKI **Core**? | §12.2 |
| 4.3 | O Rest PKI Core SaaS usa a tabela de preço publicada? | §12.4 |
| 4.4 | Preço do PKI Express | §12.3 |

### Suporte ao desenvolvedor

| # | Pergunta | Origem |
|---|---|---|
| 4.5 | O `POST /api/signature` do Core aceita assinar só com o hash, sem enviar o PDF? | Consolidação I-01. Decide o argumento de segurança |
| 4.6 | Existe reentrega de webhook? | §12.5 |
| 4.7 | Valor padrão de `availableUntil` | §12.6 |
| 4.8 | Suporte a Safari em 2026 | §12.8 |
| 4.9 | Situação da política PAdES ICP-Brasil | §12.9 |

---

## O que fecha a proposta

**Mudança de estratégia em 01/10/2026:** antes de fechar preço, o mockup vai crescer para cobrir **tudo** o que a reunião 2 trouxe — inclusive o que ainda não está validado (armazéns, árbitros, amostras, vídeo). O cliente vê a ideia completa, depois cada bloco é estimado e precificado em separado, e ele compõe o MVP dele conforme o orçamento. A lista abaixo continua valendo para fechar o **núcleo** (adesão, registro, assinatura, B3); os blocos novos (seção "Novo escopo" em `plano-do-projeto.md`) são cotados à parte.

Nem tudo acima precisa estar respondido. Para emitir proposta de escopo fechado do **núcleo**, bastam:

- Cliente: ~~1.4~~, 1.9, 1.10, 1.14, 1.15, ~~1.25~~, 1.27, 1.28, 1.31, 1.35, 1.40, 1.42, 1.43, 1.45, 1.48, 1.49, 1.50, 1.68
- Escritório: 2.8, 2.9, 2.12, ~~2.18~~, 2.21, 2.22, 2.25

Para fechar **Fases 2 e 3** com número, somam-se:

- Cliente: 1.1, 1.3, 1.5, 1.6, 1.8
- Escritório: 2.1, 2.2, 2.4, 2.14
- Fornecedor escolhido: o bloco dele inteiro

Para cotar os **blocos novos** (armazéns, árbitros, amostras, vídeo, seguro, distrato, troca de partes, liquidação, limite e risco):

- Cliente: 1.29, 1.36, 1.37, 1.38, 1.39, 1.41, 1.46, 1.51, 1.52, 1.53, 1.54, 1.55, 1.56, 1.69, 1.70, 1.71, 1.57, 1.58, 1.59
- Escritório: 2.26, 2.27, 2.28, 2.29
