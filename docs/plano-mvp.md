# Clube do Café — Plano do MVP

**Revisão 1** · 03/11/2026 · complementa `plano-do-projeto.md` (rev. 4)

---

## Contexto

Em 03/11/2026 o cliente pediu para não acelerar: o trabalho continua **por hora, R$ 300/h**, sem proposta de escopo fechado por enquanto. Este plano cobre o passo seguinte dentro desse modelo, que é um **MVP simplificado e semi-descartável** para o cliente usar o fluxo de verdade, e não só navegar pelo mockup.

"Semi-descartável" tem um sentido preciso aqui. A interface pode ser jogada fora. O domínio fica: modelo de dados, máquina de estados, regras e checagem de acesso são escritos para servir à Fase 1 sem reescrita.

| Fica para a Fase 1 | Pode ser descartado |
|---|---|
| Modelo de dados e migrações | Telas NiceGUI |
| Máquina de estados, como tabela de transições | Layout e estilo |
| Regras de negócio e checagem de acesso, na camada de serviços | Simulações de assinatura e da B3 |
| Log de eventos | |
| Modelos de documento (contrato, CPR) | |

**Só dado fictício.** O MVP fica sem criptografia de aplicação e sem MFA (ver "Fora do MVP"), então nenhum dado real de membro entra nele.

---

## Stack

| Peça | Escolha | Por quê |
|---|---|---|
| Linguagem | Python 3.12 | |
| Interface | **NiceGUI**, com os componentes do Quasar | Já dominado. Tabela, stepper, formulário, diálogo e upload prontos. Todas as telas, inclusive o backoffice, são da aplicação, para ter controle total. Sem Django admin, sem sqladmin |
| Servidor HTTP | O FastAPI que vem dentro do NiceGUI | Webhooks de assinatura e da B3 entram depois como rotas comuns, no mesmo processo |
| Banco | PostgreSQL | O mesmo banco da Fase 1, para o modelo de dados não mudar de banco depois |
| ORM e migrações | SQLAlchemy 2 + Alembic | |
| Configuração | pydantic-settings, por variável de ambiente | Nenhum prazo fica constante no código (RN-99, RN-119) |
| Documento | Jinja2 + WeasyPrint, de HTML para PDF | Modelo editável em HTML, sem ferramenta proprietária |
| Senha | argon2 | |
| Tarefas em segundo plano | `app.timer` / `asyncio` do próprio NiceGUI | Expirar janela e simular o envio à B3. Sem Celery, sem Redis |
| Ferramentas | uv, ruff, pytest | |
| Hospedagem | Uma VPS pequena com Docker Compose e Caddy (HTTPS) | O NiceGUI guarda o estado da tela no servidor por websocket, então roda em uma instância só. Para a escala do clube, sobra |

### Cuidados com o NiceGUI neste projeto

1. **Conexão fraca no campo.** Se o websocket cai, o que estava só em memória se perde. Por isso cada etapa do registro grava o rascunho no banco ao avançar, e não só no final.
2. **Isolamento testável sem API REST.** Toda leitura e escrita passa pela camada `services/`, que recebe o usuário logado e filtra na origem. A UI nunca consulta o banco direto. Os testes de autorização (membro A pede o registro de B e não recebe nada) rodam contra essa camada.
3. **Certificado no navegador, mais adiante.** O Web PKI da Lacuna, se for o escolhido, é JavaScript no cliente. No NiceGUI isso entra por `ui.add_body_html` + `ui.run_javascript`. Não bloqueia o MVP, porque a assinatura aqui é simulada.

---

## Escopo

### Dentro

Recortado do mockup (`mockup/index.html`). Onde a tela entra simplificada, a coluna da direita diz como.

**Área do membro**

| Tela | Entra como |
|---|---|
| `03` Login | E-mail e senha. A conta é criada pelo backoffice, sem convite |
| `04` Meus registros | Lista com o estado simplificado (camada 1) |
| `05` / `05c` Partes | Uma tela só, com "seu papel": vendedor, comprador ou corretor. Contraparte buscada entre os membros cadastrados |
| `06` Objeto, preço e entrega | Produto, sacas, preço, região, armazém (lista fixa, sem cadastro), mês e ano de entrega, pagamento adiantado |
| `07` Revisão | Sem seguro de performance e sem o aceite prévio da contraparte (ver "Decisões tomadas") |
| `08`, `08b`, `08c` Envelope | Resumo, contrato em PDF e CPR em PDF. A CPR parte de `planejamento/CPR V.1.pdf`. O contrato é **simulado**: três parágrafos (apresentação das partes, objeto, conclusão), marcado como simulado no título e no rodapé |
| `09` / `09c` Assinatura | Botão "assinar (simulado)" para cada signatário: vendedor, comprador e, se houver, corretor como interveniente só no contrato. Janela configurável |
| `10` / `10b` Detalhe | Dados, estado e linha do tempo, montada a partir do log de eventos. Sem o bloco de ações de liquidação |
| `11` Minha conta | Só leitura |

**Backoffice**

| Tela | Entra como |
|---|---|
| Membros | **Tela nova, fora do mockup.** Lista e formulário para cadastrar membro (PF ou PJ, quem assina pela empresa). Substitui a proposta de adesão enquanto ela está fora |
| `14` Todos os registros | Lista com filtro por situação interna e por membro |
| `15` Fila de pendências | Ordenada pelo prazo legal de 30 dias úteis |
| `16` Resolução de falha | Dois dos quatro caminhos: **reenviar** (com consulta antes, `16a`) e **cancelar** (`16d`) |
| `17` Auditoria | Log de eventos, filtrável por registro e por pessoa |
| Simulador da B3 | **Tela nova, só para demonstração.** Escolhe o que a B3 simulada vai responder no próximo envio: sucesso, 503 ou 422 |

**Estados do registro**

Subconjunto da camada 2 de `maquina-de-estados.md` (rev. 3), implementado como tabela de transições, não como `if` espalhado:

```
RASCUNHO ──► PRE_VALIDANDO ──► AGUARDANDO_ASSINATURAS ──► ASSINADO ──► ENVIANDO_B3 ──► REGISTRADO
   ▲              │                    │                                   │
   └── falhou ────┘                    ├─► JANELA_EXPIRADA ─► reabrir      └─► FALHA_B3 ─► EM_CORRECAO
                                       │          └──────────► CANCELADO              ├─► reenviar ─► ENVIANDO_B3
   RASCUNHO ─► CANCELADO               └─► CANCELADO (ninguém assinou)                └─► cancelar ─► CANCELADO
```

Fica de fora `RECUSADO_POR_PARTE` (no MVP, quem não quer assinar só não assina) e `AGUARDANDO_REASSINATURA`. A pré-validação confere obrigatoriedade, formato e tamanho dos campos do `estudo-api-b3.md` §2, localmente, sem chamar a B3. Os domínios fechados (produto, safra, unidade, acondicionamento) vêm de arquivos da B3 que ainda não temos. Até lá, ficam numa lista provisória, em tabela, para trocar sem mexer no código.

### Fora do MVP

| Bloco | Telas | Por quê |
|---|---|---|
| Landing | `01` | Ninguém entra sem conta nesta fase |
| Proposta de adesão e comitê | `02`, `02b`, `02c`, `12`, `12b`, `12c`, `13` | Bloco grande e com pendências abertas (1.27, 1.28, 1.43). O backoffice cadastra o membro direto |
| Termos do clube | `03b` | Pendência 1.43. Entra como flag "aceitou os termos" no cadastro, marcada pelo backoffice |
| Mesa de Negociação | `05b`, `06b`, `07b`, `09-assinatura-mesa*` | Serviço de terceiro, ainda sem provedor escolhido |
| Assinatura real com certificado | `09a`, `09b` | Fase 2. A simulação implementa a mesma interface que o fornecedor real vai implementar |
| Correção de payload e reassinatura | `16b`, `16c` | Os dois caminhos mais raros. Reenviar e cancelar cobrem a demonstração |
| Armazéns, árbitros, amostras | `18`, `18b`, `19`, `20`, `25`, `25b` | Fase 4. O armazém vira uma lista fixa no formulário |
| Limite de negociação | `21`, `21b`, `22`, `22b` | Pendências abertas |
| Liquidação e pós-registro | `23`, `24`, `26` a `31` | Pendências 1.69 a 1.71, ainda sem resposta |
| Segurança completa | — | Criptografia de aplicação, MFA no backoffice, log de acessos e exportação controlada. Por isso, só dado fictício |

---

## Arquitetura

```
clube-cafe/
├── app/
│   ├── main.py              # ui.run, tema, registro das páginas
│   ├── config.py            # prazos, janela, tentativas: tudo por variável de ambiente
│   ├── db.py
│   ├── domain/              # FICA
│   │   ├── models.py        # Membro, Registro, Parte, Envelope, Assinatura, Evento, EnvioB3
│   │   ├── estados.py       # tabela de transições + mapeamento interno → o que o membro vê
│   │   ├── prevalidacao.py
│   │   └── prazos.py        # dias úteis, prazo legal de 30 dias úteis
│   ├── services/            # FICA: todo caso de uso recebe o usuário e checa acesso
│   │   ├── membros.py
│   │   ├── registros.py
│   │   ├── documentos.py    # Jinja + WeasyPrint
│   │   ├── assinatura.py    # interface ProvedorAssinatura + simulação
│   │   ├── b3.py            # interface RegistradoraB3 + simulação
│   │   └── eventos.py       # log de eventos, append-only
│   ├── ui/                  # DESCARTÁVEL
│   │   ├── tema.py          # cores, cabeçalho, layout base
│   │   ├── componentes.py   # cartão de registro, selo de estado, linha do tempo
│   │   ├── membro/
│   │   └── backoffice/
│   └── templates/           # contrato.html, cpr.html
├── migrations/              # Alembic
├── tests/
│   ├── test_isolamento.py
│   ├── test_estados.py
│   └── test_prevalidacao.py
├── docker-compose.yml       # app + postgres + caddy
└── pyproject.toml
```

As duas interfaces, `ProvedorAssinatura` e `RegistradoraB3`, são o ponto de troca. Na Fase 2 entra uma implementação Clicksign ou Lacuna; na Fase 3, a B3 real. Nada acima de `services/` muda.

**Simplificação consciente:** a simulação de assinatura cobre só o modo embutido. O modo redirecionado, que a estratégia do `plano-do-projeto.md` pede para a Fase 1, fica para quando o fornecedor for escolhido.

---

## Visual

Sem design elaborado. Componentes padrão do Quasar com as cores da logo aplicadas como tema, e nada além disso. A direção "Cartório" do `estudo-ui-identidade.md` continua valendo para depois.

| Papel | Cor | Origem na logo |
|---|---|---|
| `primary` | `#3F5B2E` | Verde da folha e do nome |
| `secondary` | `#6B4423` | Marrom do grão |
| `accent` | `#A8743A` | Caramelo da folha |
| `dark` | `#2E2A24` | Texto |
| Fundo | `#FAF8F3` | Off-white |

Valores estimados a partir da imagem da logo e aprovados por Victor em 03/11/2026. Fonte serifada (Cormorant Garamond, por exemplo) só no nome do clube no cabeçalho; o resto fica com a fonte padrão do Quasar.

---

## Entregas e horas

Três marcos, cada um com demonstração para o cliente. Como o trabalho é por hora, o cliente pode parar em qualquer marco e ainda fica com algo que funciona.

### Marco 1 — Esqueleto e registro em rascunho

| Item | Horas |
|---|---|
| Projeto, banco, migrações, tema, layout base, deploy local | 6–8 |
| Login, sessão, papéis membro e backoffice | 3–4 |
| Modelo de dados, tabela de transições, log de eventos, testes | 6–8 |
| Backoffice: cadastro de membros | 3–4 |
| Registro em três etapas (partes, objeto, revisão), rascunho gravado a cada etapa | 10–13 |
| Meus registros e minha conta | 2–3 |
| **Subtotal** | **30–40** |

**Demonstração:** o membro entra, cria um registro com um colega, salva, sai e volta para continuar de onde parou.

### Marco 2 — Envelope e assinatura simulada

| Item | Horas |
|---|---|
| Pré-validação de formato e de lista provisória de domínios | 3–4 |
| Modelos de contrato e CPR em HTML, geração de PDF | 7–9 |
| Envelope, assinatura simulada por signatário, janela configurável e expiração | 5–7 |
| Detalhe do registro com linha do tempo | 3–4 |
| **Subtotal** | **18–24** |

**Demonstração:** registro sai do rascunho, gera contrato e CPR, cada parte assina na própria conta, e a janela expira se alguém demorar.

### Marco 3 — B3 simulada e backoffice

| Item | Horas |
|---|---|
| B3 simulada: envio, reenvio automático até N vezes, consulta antes de reenviar, simulador | 4–6 |
| Todos os registros, fila de pendências por prazo legal, resolução com reenviar e cancelar | 9–11 |
| Auditoria | 2–3 |
| Testes de isolamento entre membros | 3–4 |
| Deploy na VPS, HTTPS, dados de demonstração | 4–5 |
| **Subtotal** | **22–29** |

**Demonstração:** o operador força uma falha 422 no simulador, o registro aparece na fila com o prazo correndo, e é resolvido por reenvio.

### Total

| | Horas | R$ 300/h |
|---|---|---|
| Marcos 1 a 3 | 70–93 | R$ 21.000–27.900 |
| Ajustes depois das demonstrações | 6–10 | R$ 1.800–3.000 |
| **Total** | **76–103** | **R$ 22.800–30.900** |

Esse total não se soma à Fase 1 do `plano-do-projeto.md`, que continua sendo a referência do sistema completo. O que fica do MVP (domínio, serviços, modelos de documento, testes) reduz a Fase 1 quando ela for contratada. A redução só vai ser estimada depois do Marco 3.

Custo recorrente: VPS de US$ 6–12/mês e um domínio. Assinatura e B3 simuladas não custam nada.

---

## Decisões tomadas

| Decisão | Motivo |
|---|---|
| NiceGUI para todas as telas, inclusive o backoffice | Controle total da interface, decidido por Victor em 03/11/2026. Nada de Django admin ou sqladmin |
| PostgreSQL desde o início, e não SQLite | O modelo de dados é parte do que fica |
| Sem aceite prévio da contraparte, o estado "em negociação" das telas `04` e `07` | No MVP, assinar é aceitar. Volta quando a Mesa entrar |
| Membro cadastrado pelo backoffice, sem proposta de adesão | Corta o maior bloco com pendência aberta |
| Só dado fictício | Sem criptografia de aplicação nem MFA nesta fase |
| Contrato de compra e venda simulado, com três parágrafos | Ainda não há modelo do escritório. Decidido por Victor em 03/11/2026 |
| Cores da tabela "Visual" | Aprovadas por Victor em 03/11/2026 |
| Assinatura simulada só no modo embutido | Aprovado por Victor em 03/11/2026 |

## Para começar

1. ~~Conferir as cores~~ Aprovadas.
2. ~~Modelo de contrato~~ Simulado, em `app/templates/contrato.html`.
3. Ler `planejamento/CPR V.1.pdf` e transformar o texto em `app/templates/cpr.html` (Marco 2).
4. Marco 1, em andamento desde 03/11/2026. Como rodar: `README.md` na raiz.

### Andamento do Marco 1

| Item | Situação |
|---|---|
| Projeto, banco, migrações, tema, layout base | Feito, 03/11 |
| Login, sessão, papéis membro e backoffice | Feito, 03/11 |
| Modelo de dados, tabela de transições, log de eventos, testes | Feito, 03/11 |
| Backoffice: cadastro de membros | Feito, 03/11 |
| Registro em três etapas, rascunho gravado a cada etapa | Feito, 03/11 |
| Meus registros e minha conta | Feito, 03/11 |
| Deploy local | Pendente. Hoje roda com `uv run`; a imagem Docker do app entra com o deploy do Marco 3 |

Decisões de implementação deste marco:

- **Rascunho é só do autor.** As outras partes passam a ver o registro quando o envelope chega até elas (`enviado_as_partes_em`). Um rascunho descartado nunca aparece para elas.
- **Os CPFs e o CNPJ do mockup não têm dígito verificador válido.** Os dados de demonstração usam os mesmos números com os dois últimos dígitos corrigidos.
- **O servidor escuta só em `127.0.0.1` por padrão** (`CLUBE_HOST`). O padrão do NiceGUI é escutar em todas as interfaces, inclusive IP público.

### Andamento do Marco 2

| Item | Situação |
|---|---|
| Pré-validação de formato e de lista provisória de domínios | Feito, 03/11 |
| Modelos de contrato e CPR em HTML, geração de PDF | Feito, 03/11 |
| Envelope, assinatura simulada por signatário, janela configurável e expiração | Feito, 03/11 |
| Detalhe do registro com linha do tempo | Feito, 03/11 |

Decisões de implementação deste marco:

- **CPR transcrita de `planejamento/CPR V.1.pdf`**, cláusulas 1 a 16 na íntegra. O quadro é preenchido com o que o MVP coleta. O resto (estado civil, RG, IE, endereço, safra, tipo, bebida, peneira, umidade, área, essencialidade, custos de registro) sai como "[não coletado]". O contrato simulado passou a se chamar "a termo", como a CPR o cita.
- **Pré-validação** confere CPF/CNPJ, tamanhos da B3 (nome 100, município 50, imóvel e local de entrega 35), quantidade e valores, prazo entre emissão e entrega (até 999 dias), domínios de produto e unidade (tabela `dominio_b3`, com valores provisórios) e, pela CPR, **imóvel e matrícula do vendedor**. A demo de falha é a Marta como vendedora: ela não tem matrícula no cadastro.
- **Vencimento** é o último dia do mês de entrega.
- **Reabrir a janela** gera um envelope novo (documentos e assinaturas do zero). Assinatura dada no envelope expirado não vale no novo.
- **Corretor assina só o contrato**, como interveniente. Vendedor e comprador assinam contrato e CPR. Na PJ, quem assina é o representante.
- **Assinado por todos** leva a `ASSINADO`, que o membro vê como "Assinado". O envio à B3 é o Marco 3.
- **A outra parte vê a linha do tempo a partir do envelope.** O que aconteceu no rascunho, incluindo falhas de pré-validação, é só do autor.
- **PDFs ficam no banco** e saem por `/documentos/{id}`, com o mesmo isolamento do registro. Na Fase 1, storage privado.
- **O horário dos eventos é gravado pelo Python.** O `now()` do Postgres devolve o início da transação e embaralharia a ordem dos eventos.
- **WeasyPrint precisa do `pango`**: `brew install pango` no Mac. A imagem Docker do deploy vai precisar do equivalente no apt.

### Andamento do Marco 3

| Item | Situação |
|---|---|
| B3 simulada: envio, reenvio automático até N vezes, consulta antes de reenviar, simulador | Feito, 03/11 |
| Todos os registros, fila de pendências por prazo legal, resolução com reenviar e cancelar | Feito, 03/11 |
| Auditoria | Feito, 03/11 |
| Testes de isolamento entre membros | Feito, 03/11 |
| Deploy na VPS, HTTPS, dados de demonstração | Feito, 04/11. VM e2-micro na GCP (`camara-cafe-dev`), <https://35-196-32-152.sslip.io>. Runbook em `deploy/README.md` |

Decisões de implementação deste marco:

- **`RegistradoraB3` é a interface** (`registrar`, `consultar`). A `B3Simulada` guarda o "lado da B3" numa tabela própria, e é por isso que a consulta antes de reenviar funciona de verdade: o modo "tempo esgotado, mas registrou" devolve 504, a consulta acha a CPR, e ela não é mandada de novo.
- **O simulador tem cinco modos**: sucesso; instável (503 na primeira tentativa, depois sucesso); fora do ar (503 sempre); tempo esgotado mas registrou (504); recusa definitiva (422). O modo vale até alguém mudar.
- **Reenvio automático** acontece em erro transitório (408, 429, 5xx), até `CLUBE_TENTATIVAS_AUTOMATICAS_B3` (3), consultando antes de cada nova tentativa. Recusa 4xx não é repetida.
- **O envio roda num job a cada 5 s**, que pega o que ficou `ASSINADO`. A assinatura e o envio não acontecem no mesmo clique.
- **Resolução no MVP**: assumir, reenviar (sempre com consulta antes) e cancelar com motivo obrigatório. "Corrigir o envio" e "reassinatura" ficam para depois.
- **Prazo legal**: 30 dias úteis a partir da data de emissão impressa na CPR, que é a abertura do envelope. Feriados nacionais e de MG (biblioteca `holidays`); feriado municipal fica de fora. A pergunta da emissão (envio ou última assinatura) continua aberta com o escritório.
- **Para o membro**, falha e correção aparecem como "Assinado"; ele só vê a confirmação ou o cancelamento.
- **O backoffice usa layout mais largo** (`max-w-7xl`) por causa das tabelas.
- **Payload** com os nomes do Layout CPR 2.0 em snake_case, até o pacote de acesso trazer os nomes JSON reais.

---

## Marco 4 — Proposta de adesão e comitê de admissão

**Plano de 05/11/2026, aceito por Victor no mesmo dia e implementado.** Substitui o cadastro direto de membros como caminho principal de entrada (o cadastro direto continua no backoffice, para ajustes). Base: regras RN-01 a RN-114 (`regras-de-negocio.md` §1), máquina da proposta (`maquina-de-estados.md`), telas `02`, `02b`, `02c`, `03b`, `12`, `12b`, `12c` e `13`, e as decisões das reuniões 3 e 4.

### O fluxo

```
Candidato (ou corretor por ele) preenche a proposta, sem login, com 2 proponentes e a carta de cada um
   ▼
AGUARDANDO_ASSINATURAS ── candidato e os 2 proponentes assinam, cada um pelo seu link
   │        ├─ alguém recusa ──────────► ASSINATURA_RECUSADA  (não segue; o candidato refaz quando quiser)
   │        └─ link vence (10 dias) ───► EXPIRADA
   ▼  3 assinaturas
EM_FILA_COMITE ◄──────── resposta do candidato ────────┐
   │   └─ backoffice pede mais dados ─► EM_DILIGENCIA ─┘
   │
   │  comitê decide na reunião semanal, fora do sistema; o backoffice materializa com a referência da reunião
   ├──► RECUSADA  (motivo obrigatório; sem bloqueio, pode propor de novo — RN-110)
   └──► APROVADA ─► conta de membro criada sem senha ─► link para criar senha ─► primeiro acesso: assina os termos ─► membro ativo
```

### Telas

| Tela | Quem | O que faz |
|---|---|---|
| `02` Propor adesão | Público | "Eu mesmo" ou "sou corretor, preenchendo por um produtor". Dados do candidato (PF ou PJ, atuação, contato, propriedade, município, volume por safra), 2 proponentes com carta anexada, outros documentos opcionais. Recusa CPF/CNPJ inválido na hora (RN-06); documento de membro ativo vai para o login sem revelar a conta (RN-07) |
| `02b` Proposta enviada | Público | Número `PROP-AAAA-NNNN` e a situação das 3 assinaturas |
| `02c` Assinar a proposta | Link | Resumo da proposta, a carta do proponente, "Assinar (simulado)" ou "Recusar". Vale para o candidato e para os proponentes, membros ou não |
| `12` Propostas de adesão | Backoffice | Seções: aguardando assinaturas, prontas para o comitê, em diligência, não seguiram, decididas nos últimos 30 dias |
| `13` Detalhe da proposta | Backoffice | Dados, proponentes (membro ou externo), anexos, conferências automáticas, histórico, pedir diligência |
| `12b` Relatório para o comitê | Backoffice | Página para imprimir com todas as propostas prontas |
| `12c` Registrar a decisão | Backoffice | Data da reunião (obrigatória), presentes, parecer opcional, aprovar / recusar com motivo / pedir diligência |
| Responder diligência | Link | O candidato lê o pedido, responde em texto e anexa documentos |
| Criar senha | Link | Primeiro acesso do aprovado |
| `03b` Termos da Câmara | Membro | Na primeira entrada, antes de qualquer outra tela: lê o termo e assina (simulado). Sem isso, não entra no resto do sistema (RN-114) |

### Decisões propostas, para Victor confirmar

| # | Decisão | Pendência |
|---|---|---|
| 1 | **E-mail simulado.** O MVP não envia e-mail. Cada link (assinar, responder diligência, criar senha) aparece na tela de confirmação e no detalhe do backoffice, marcado como "na versão final, vai por e-mail" | — |
| 2 | **Proponente de fora da Câmara assina pelo link, sem criar conta.** É a exceção à regra "todo signatário é membro", só para a proposta | 1.27 |
| 3 | **O comitê decide fora do sistema.** O backoffice gera o relatório e materializa a decisão com a referência da reunião; o comitê não tem login | 1.28 |
| 4 | **Proponente que recusa ou deixa vencer encerra a proposta** (situação "não seguiu"). O candidato faz uma nova; não há troca de proponente na mesma proposta | — |
| 5 | **Validade dos links de assinatura: 10 dias**, configurável | — |
| 6 | **Limite inicial do membro fica fora**, porque o módulo de limites ainda não existe | — |
| 7 | **Termo de adesão simulado**, versão única. Circular de mudança de termos fica para depois | 1.43 |
| 8 | **Anexos no banco**, PDF ou imagem, até 10 MB cada | — |
| 9 | **Conferência na Receita fora**: só formato do documento e duplicidade com membro ativo | — |

### Horas

| Item | Horas |
|---|---|
| Modelo, máquina de estados da proposta, migração, serviços e testes | 6–8 |
| Formulário público com anexos e validações | 5–7 |
| Assinatura por link dos 3 signatários, recusa, expiração | 3–4 |
| Backoffice: fila, detalhe, conferências, anexos | 5–6 |
| Diligência: pedido e resposta por link | 2–3 |
| Relatório para o comitê e registro da decisão | 3–4 |
| Aprovação: criação da conta, criar senha, termos no primeiro acesso | 4–5 |
| Cenários de demonstração e ajustes | 2–3 |
| **Total** | **30–40** |

### Andamento do Marco 4

Feito em 05/11/2026, com as decisões 1 a 9 acima aceitas. Acréscimos durante a implementação:

- **Caixa de e-mails simulada** (`/emails`), pedida por Victor: cada e-mail que o sistema mandaria fica gravado com o link, e o link abre a tela do destinatário. Existe só com `CLUBE_LOGIN_DEMO` ligado, como os botões de login.
- **Atalhos na tela de login**: "Propor adesão" e "E-mails enviados", ao lado das personas. Fora da demonstração, o login ganhou o link real "Ainda não é membro? Propor adesão à Câmara".
- **Situação nova `ASSINATURA_RECUSADA`** na máquina da proposta (não estava na rev. 3 de `maquina-de-estados.md`), e `PREENCHENDO` saiu, porque o formulário é enviado de uma vez.
- **Membro aprovado entra sem matrícula do imóvel**: a proposta não pede matrícula (o mockup não pede). Como vendedor, a pré-validação da CPR vai barrar até o backoffice completar o cadastro. Vale levar ao cliente se a matrícula entra na proposta.
- **Tokens dos links guardados em claro** no banco, para o backoffice poder reexibir o link. Na Fase 1, com e-mail de verdade, guardar só o hash.
- **Cenários de demonstração**: `scripts.demo` cria cinco propostas, uma em cada seção da fila (pronta, aguardando assinatura, em diligência, não seguiu, recusada).

### Depois do Marco 4

- **Selo do registro por parte**: "Aguardando sua assinatura" ou "Aguardando o comprador e o corretor", em vez de "Aguardando assinaturas" para todos. O membro vê "Assinado" no lugar de "Em processamento" entre a última assinatura e a confirmação da B3.
- **E-mails do registro** (simulados, na mesma caixa): pedido de assinatura ao gerar o envelope e ao reabrir a janela, aviso de assinado por todas as partes e aviso de registrado na B3. Vão para todas as partes, inclusive quem criou. Não há e-mail a cada assinatura intermediária. Na caixa, o link do registro entra como o destinatário (só para as personas de demonstração) e abre o detalhe; a caixa ganhou filtro por destinatário e por tipo (o tipo é gravado com o e-mail).

### Pessoas e membros (05/11/2026)

Decisões de Victor, com as respostas que ele já tinha do cliente:

1. **Assinatura conjunta.** Todos os que assinam por uma empresa assinam cada envelope dela, mesmo quem não participou da negociação.
2. **Sem procuração por enquanto.** Poderes, documento que os comprova e validade ficam para um ajuste futuro.
3. **Quem opera sem assinar** existe: cria e acompanha registros, recebe os e-mails, não assina envelopes nem termos.
4. **Sempre e-CPF.** A assinatura é da pessoa, mesmo quando é pela empresa.
5. **Corretor pode ser PJ** (corretora).
6. **Termos por pessoa.** Cada pessoa que assina por um membro aceita os termos por ele. O membro só pode ser parte de registro quando todos os que assinam por ele aceitaram.

Como ficou:

- **Pessoa** (`usuario`, com CPF) e **membro** (a parte do contrato, PF ou PJ) separados pelo **vínculo** N:N, com função, se assina e o aceite dos termos. A PF tem um vínculo "Titular" com a própria pessoa; só o titular assina por ela.
- A pessoa é única pelo CPF: cadastrar o mesmo CPF em outra empresa reaproveita a pessoa, e o e-mail precisa bater.
- Quem age por mais de um membro escolhe por quem opera no cabeçalho ("Olá, Helena (Cooperativa…) ▾"). Toda regra de acesso do membro parte do membro escolhido.
- O envelope tem uma assinatura por pessoa: a empresa com 2 signatários tem 2 linhas, e a parte só conta como assinada com as duas. O selo diz de qual parte falta.
- Pessoa nova cadastrada pelo backoffice nasce sem senha e recebe o link de primeiro acesso; pessoa existente recebe um aviso do novo vínculo. Passar alguém a assinar pede os termos de novo.
- O backoffice cadastra pela página do membro (`/backoffice/membros/{id}`), com a lista de pessoas.
- **Proposta de adesão de PJ:** lista todos os que assinam pela empresa (nome, CPF, e-mail, função). Todos assinam a proposta, e na aprovação cada um vira uma pessoa com vínculo; quem já é pessoa na Câmara (mesmo CPF) é reaproveitado e entra com a conta que tem. Quem só opera entra depois, pelo backoffice.

### Armazéns credenciados (05/11/2026)

Cadastro direto pelo backoffice, escolhido por Victor; o pedido de credenciamento com 2 proponentes (mockup 18b) espera a pendência 1.37.

- Tabela `armazem` no lugar da lista fixa em `catalogos.py`. O **nome** tem até 35 caracteres porque vai na CPR e na B3 como local de entrega; a razão social fica à parte.
- Situações: **ativo**, **suspenso** (temporário, sai do formulário até reativar) e **descredenciado** (fim; credenciar de novo atualiza a data). Suspender e descredenciar pedem motivo, e tudo fica no histórico do armazém.
- O registro guarda o vínculo com o cadastro (`armazem_id`) e uma cópia da região e do nome, que é o que vai para os documentos. Rascunho com armazém suspenso não gera envelope: o membro escolhe outro. Registros já assinados não mudam.
- Região nova nasce ao credenciar o primeiro armazém dela; região sem armazém ativo some do formulário.
- A página do armazém lista os registros com entrega nele, para o backoffice ver o impacto antes de suspender.
- Menu do backoffice: Membros e Armazéns credenciados agrupados em "Cadastros".
- **Em aberto (1.55):** o armazém credenciado não vira membro; o armazém que também negocia entra como membro, por adesão.

### Pós-registro: entrega, pagamento e liquidação (05/11/2026)

Telas 10b, 24, 26 e 27, com as variações assumidas nos mockups enquanto as pendências 1.69 a 1.71 não voltam.

- Estados novos: **Entregue**, **Pago**, **Liquidado** (as partes confirmaram, baixa pendente) e **Baixado** (baixa confirmada pela B3). O membro vê "Liquidado" nos dois últimos.
- **Entrega:** só o vendedor (quem opera por ele, assinando ou não), a partir do mês de entrega, com data dentro do mês, sacas, número do recibo do armazém e o recibo anexado. Entrega parcial ainda é recusada; vira "informar problema" ou "pedir ajuste".
- **Pagamento:** o vendedor confirma o recebimento; parcial deixa saldo em aberto. Com "pagamento adiantado" no registro, a etapa é pulada sozinha.
- **Liquidação:** vendedor e comprador confirmam por aceite simples (tabela `aceite_registro`, que também vai servir para aditivo e distrato). Numa empresa, basta uma pessoa que assina por ela. O corretor não confirma.
- **Baixa na B3:** automática, pelo simulador (`baixar`), num job a cada 5 segundos; fora do ar, tenta de novo a cada minuto.
- A **amostra** (tela 25) fica para quando houver árbitros: entra entre a entrega e o pagamento.

### Ajustes e saídas do contrato (05/11/2026)

Telas 23, 28, 29, 30 e 31, com as variações assumidas nos mockups.

- **Pedido** (tabela `pedido`), com um rito só para quatro casos: uma parte propõe, quem assina pela outra aceita ou recusa, e, aceito, todos os que assinam pelas partes assinam o aditivo ou o distrato (envelope do pedido, com PDF simulado). Só um pedido em andamento por registro; quem propôs cancela enquanto não houver resposta. Vale com o contrato registrado, antes da entrega.
  - **Liquidação antecipada (28):** novo mês antes do combinado, mesmo preço e armazém.
  - **Prorrogação ou ajuste (29):** prazo, armazém e quantidade (até ±5%, tolerância de exemplo).
  - **Troca de partes (23):** só do comprador, por aditivo; quem entra assina e passa a ver o registro, quem sai continua vendo o histórico. Trocar o vendedor muda o emitente da CPR, então fica como distrato e registro novo.
  - **Distrato (30):** valor pela diferença de mercado vezes a quantidade, pago fora da plataforma. Assinado, o registro fica **Distratado** e a CPR é baixada na B3 pelo mesmo job da liquidação.
- **Aditamento na B3 fora do MVP:** o aditivo muda o contrato na plataforma; a CPR registrada não muda, e o aditivo diz isso.
- **Ocorrência (31):** vendedor ou comprador informa o problema (tipos por lado), com descrição e anexos, a partir do mês de entrega. Enquanto aberta, o membro vê "Em ocorrência" e as ações de entrega, pagamento, liquidação e pedidos ficam travadas. O backoffice vê as ocorrências no topo de *Pendências* e encerra com a resolução (acordo ou encaminhamento à arbitragem).

### Modalidade de liquidação (05/11/2026)

- Campo obrigatório no registro, com as quatro opções da RN-123: física, por diferença, antecipada e washout. Registros antigos ficaram como física.
- RN-124: fora da física, região e armazém somem do formulário e não são exigidos (o rascunho guarda sem armazém).
- **Só a física gera envelope.** A CPR que a plataforma emite é física, com local de entrega; se as outras modalidades cabem nela depende do escritório (pendências 1.36 e 2.21). Até lá, a pré-validação barra as outras com essa explicação, e o rascunho fica salvo. Liberar uma modalidade é acrescentá-la em `MODALIDADES_REGISTRAVEIS` (`catalogos.py`) e definir o pós-registro dela (por diferença não tem entrega; a liquidação é o pagamento da diferença).
- Antecipação e washout também existem como pedidos sobre um contrato físico já registrado (telas 28 e 30), que é o caminho que funciona hoje.

