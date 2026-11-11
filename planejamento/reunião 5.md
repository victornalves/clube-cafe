# Reunião 5 — validação do MVP — 10 de novembro de 2026

**Duração:** 1h30. **Presentes:** Victor Alves; Vinícius (Souza Barquette Advogados Associados); representantes da Câmara (nomes a confirmar).

Primeira reunião sobre o app rodando, não mais sobre o mockup. **Resultado:** protótipo aprovado, com ajustes: novo registro em destaque, adesão aberta a não produtores, operação sempre física. Segue em aberto o "local de desenvolvimento" na CPR em venda a descoberto.

Fontes: as anotações de Victor durante a reunião e o sumário da transcrição. Cada comentário tem o que mudou no MVP em 11/11. O que depende do cliente ou do escritório está em `docs/pendencias.md`, revisão 8 (1.72 a 1.75, 2.30 a 2.33).

---

## Decisões tomadas

- **Não existe modalidade de liquidação:** toda operação é física, conforme o contrato. Washout (operação reversa) fica para outro momento e precisa ser resolvido do lado burocrático.
- **Sacas por safra sai da adesão geral** e fica só para produtor. Exportadora vira **comerciante**, torrefadora vira **industrial**.
- **A contraparte é localizada por busca pelo nome**, sem lista de todos os membros.

## Registro

| # | Comentário | O que muda no MVP | Situação |
|---|---|---|---|
| R1 | **Novo registro tem que ter mais destaque.** É a primeira aba, com página só para isso; listagem e conta são secundárias | Menu do membro: *Novo registro* primeiro, *Meus registros* depois. Depois do login, o membro cai no novo registro. Se tiver assinatura pendente, um aviso no topo leva à lista | Feito |
| R2 | **Contrato e CPR acessíveis.** O registro mostra o status na B3 e o download da CPR e do contrato | O download já existia depois do envelope. Novo: na revisão, antes de gerar o envelope, botões abrem a prévia do contrato e da CPR em PDF, com a marca "PRÉVIA". Layout da tela de detalhe ainda a definir (1.75) | Feito |
| R3 | **Buscar a outra parte sem dropdown e sem lista de sugestão**, pelo nome. Os termos de privacidade autorizam consultar quem é membro | Campo de busca por nome (3 letras ou mais) ou CPF/CNPJ. Os resultados só aparecem depois de clicar em *Buscar*, até 10, com nome e cidade, sem documento | Feito |
| R4 | **Corretores: pode ter dois**, um do vendedor e um do comprador. Para um lado, para o outro ou para os dois. *Confirmar com o Adelson* | Sem corretor, um corretor para os dois lados, ou um de cada lado (ou só de um). Cada corretor assina o contrato uma vez, como interveniente. Demo: CRTC-2026-0016, Rogério pelo vendedor e Beatriz pela compradora | Feito; confirmar (1.72) |
| R5 | **Modalidade de liquidação: sempre física.** Tirar as demais | Sai a escolha do formulário. Todo registro é de liquidação física | Feito |
| R6 | **Pagamento adiantado: indicar o valor**, total ou parcial; o valor só no parcial; sem justificativa | Três opções: não, total, parcial com valor. O parcial abate do saldo na etapa de pagamento; o total pula a etapa. Contrato e CPR mostram o valor | Feito; detalhes em 1.74 |
| R7 | **Prazo de 999 dias na B3.** O campo aceita até 999 dias e não tem efeito jurídico. Prazo maior vai como 999 | O envio à B3 leva o *Prazo do Documento* em dias, limitado a 999. O vencimento real continua no contrato, na CPR e em `data_vencimento` | Feito |
| R8 | **Entrega:** região, armazém credenciado (com busca, conforme a lista crescer) e mês, até dezembro de 2029 | Ano de entrega até 2029, com validação. A lista de armazéns aceita digitar para filtrar | Feito |

## Proposta de adesão

| # | Comentário | O que muda no MVP | Situação |
|---|---|---|---|
| A1 | **A plataforma não é só para o produtor vender:** inclui comerciante e estrangeiro. A adesão pode ser feita pelo próprio membro ou por corretor | Mantido o "sou corretor, preenchendo por quem quer entrar", agora para qualquer atuação | Feito |
| A2 | **Atuação:** produtor, cooperativa, comerciante (no lugar de exportadora), industrial (no lugar de torrefadora) | Lista nova, com corretor. Propostas antigas migradas | Feito |
| A3 | **Sacas por safra e coordenadas da fazenda só para produtor.** Coordenadas opcionais, úteis para compliance e mapa | O bloco *Produção* (fazenda, produtividade em sacas, latitude e longitude) só aparece para produtor. Coordenadas opcionais, com validação de faixa | Feito |
| A4 | **Nome da empresa separado do nome da pessoa.** O membro é o guarda-chuva da conta; a empresa tem pessoas que acessam ou assinam, com procuração (ex.: UZCafé) | A proposta começa com *Pessoa física* ou *Empresa*. Na empresa: razão social e CNPJ da empresa, e cada pessoa que assina com nome e CPF próprios. Quem só acessa ainda não entra pela adesão (1.73) | Feito em parte |
| A5 | **Entrada de alguém do exterior** | Campo *País*. Fora do Brasil, a UF some e o telefone aceita o código do país. CPF ou CNPJ brasileiro continua obrigatório: a B3 identifica as partes por eles, e a Receita emite os dois para não residentes | Feito; confirmar com o escritório (2.31) |
| A6 | **Aceite antes de enviar, no estilo de loja de aplicativos:** termos de uso, LGPD, estatuto da Câmara, comitês, contratos e padrões de qualidade. Os termos devem dizer que a admissão é discricionária e pode ser negada sem explicação | Caixa com rolagem com os 5 documentos e um aceite só, obrigatório para enviar. Quem assina pelo candidato aceita de novo no link de assinatura. Textos simulados até o Vinícius enviar os definitivos (2.32) | Feito |
| A7 | **No primeiro acesso depois da aprovação, o aceite já aconteceu na adesão** | Quem assinou a proposta já entra com os termos aceitos e não passa pela tela de termos. Ela continua para quem for incluído depois pelo backoffice | Feito |
| A8 | **Documentos:** nome, e-mail, telefone, carta de recomendação e outros (procuração, contrato social), a listar pelos advogados | Sem mudança até a lista chegar (2.33) | Aguardando |

## Visual

| # | Comentário | O que muda no MVP | Situação |
|---|---|---|---|
| V1 | **Cores: está pálido** | Cabeçalho verde sólido com o nome em branco, verde e caramelo da marca mais saturados, fundo menos creme, cartões com sombra, cinzas mais escuros | Feito |

## CPR e venda a descoberto

- **Local de desenvolvimento.** A lei da CPR exige o local onde o produto é desenvolvido. Preocupação: vendedor sem café, inclusive no exterior. Proposta: declarar o armazém de entrega (ex.: in-store Carapina) como local na CPR. Vinícius diz que tem solução simples (2.30).
- **Pré-condições do contrato:** qualidade, preço e ponto de entrega.
- Um dos representantes vai à Câmara no domingo, 15/11, por três ou quatro dias, e já acionou o Adelson.

## Próximos passos

| Quem | O quê |
|---|---|
| Victor | Revisar campos da adesão e aplicar os ajustes: novo registro no topo, categorias e campos de produtor. **Feito em 11/11** |
| Victor | Enviar material para estudar todas as ramificações de ação da plataforma: deck com as situações do sistema, print e explicação em português. **Feito em 11/11** |
| Victor | Mostrar o fluxo do primeiro login depois da aprovação, já sem novo aceite de termos |
| Cliente | Confirmar com o Adelson se há corretor de cada lado na negociação (1.72) |
| Vinícius | Redigir e enviar o texto dos termos de uso, com LGPD e admissão discricionária (2.32) |
| Vinícius | Enviar o modelo de CPR do grupo, com o quadro inicial (2.33) |
| Vinícius | Ligar para explicar o convite do podcast "Trajetórias" (fora do projeto) |
