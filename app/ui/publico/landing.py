"""Landing antes do login (versão C, "produto", aprovada em 15/12/2026). Mostrada no / para quem não entrou."""

from nicegui import ui

from app.ui.componentes import icone
from app.ui.tema import CORES, NOME

CHECK = icone('check')

HERO = f"""
<section class="cc-landing-hero">
  <div style="flex: 1 1 520px; min-width: 0">
    <h1>Palavra dada, contrato registrado.</h1>
    <p class="apoio">No {NOME}, quem compra e vende café formaliza o que combinou: o contrato sai no modelo do Clube,
    as partes assinam com certificado digital e o registro fica guardado. Quando há CPR, o Clube leva o registro à B3.</p>
    <ul>
      <li>{CHECK}Contrato (e CPR, quando houver) gerado no modelo do Clube</li>
      <li>{CHECK}Todas as partes assinam num envelope só, com código e e-CPF</li>
      <li>{CHECK}Cada passo acompanhado pelo celular, da assinatura à liquidação</li>
    </ul>
    <div style="display:flex; flex-wrap:wrap; gap:12px; margin-top:36px">
      <a class="cc-landing-botao primario" href="/adesao" style="height:52px; padding:0 28px">Propor adesão</a>
      <a class="cc-landing-botao contorno" href="/login" style="height:52px">Já sou membro</a>
    </div>
  </div>
  <div style="flex: 0 1 340px" role="img" aria-label="Celular mostrando um contrato registrado no {NOME}">
    <div class="cc-landing-celular">
      <div class="barra"><img src="/static/simbolo.png" alt=""><span>{NOME}</span></div>
      <div class="corpo">
        <span class="mono" style="font-size:13px; color:var(--tinta-suave)">CRTC-2026-0184</span>
        <span class="titulo">Venda para a Cooperativa Sul de Minas</span>
        <span class="cc-selo registrado" style="align-self:flex-start">Registrado</span>
        <div class="cartao">
          <div class="marco"><i></i><div><b>Rascunho criado</b><small>12/11 às 09:14</small></div></div>
          <div class="marco"><i></i><div><b>Vendedor assinou</b><small>12/11 às 10:40</small></div></div>
          <div class="marco"><i></i><div><b>Comprador assinou</b><small>13/11 às 08:55</small></div></div>
          <div class="marco"><i class="feito">✓</i><div><b>Contrato registrado</b><small>13/11 às 08:56</small></div></div>
        </div>
      </div>
    </div>
  </div>
</section>
"""

PASSOS = """
<section id="passos" class="cc-landing-passos">
  <div class="cc-landing-secao">
    <h2>Passo a passo</h2>
    <ol>
      <li>
        <div class="texto"><span class="numero">1</span><div><h3>Proponha sua adesão</h3>
          <p>Como pessoa física ou empresa, com a recomendação de dois nomes do mercado.</p></div></div>
        <div class="ilustra" aria-hidden="true">
          <div class="cc-landing-opcao marcada"><b>Empresa</b><span>Razão social e CNPJ</span></div>
          <div class="cc-landing-opcao"><b>Pessoa física</b><span>Nome e CPF</span></div>
        </div>
      </li>
      <li>
        <div class="texto"><span class="numero">2</span><div><h3>O comitê avalia</h3>
          <p>O comitê de admissão analisa a proposta e a resposta chega por e-mail.</p></div></div>
        <div class="ilustra" aria-hidden="true">
          <div class="cc-aviso sucesso" style="flex:1">ICONE_EMAIL<div><strong>Bem-vindo ao Clube do Café</strong>
          <span class="texto">Sua proposta foi aprovada. Crie sua senha para entrar.</span></div></div>
        </div>
      </li>
      <li>
        <div class="texto"><span class="numero">3</span><div><h3>Registre o contrato</h3>
          <p>Escolha a contraparte, descreva o café, o preço e a entrega, e revise antes de enviar.</p></div></div>
        <div class="ilustra" aria-hidden="true" style="flex-wrap:nowrap">
          <ol class="cc-etapas" style="width:100%"><li class="feita">Partes</li><li class="atual">Objeto</li>
          <li>Revisão</li></ol>
        </div>
      </li>
      <li>
        <div class="texto"><span class="numero">4</span><div><h3>Assine e acompanhe</h3>
          <p>Cada parte confirma um código por e-mail ou WhatsApp e assina com o seu e-CPF.
          Com CPR, o Clube leva o registro à B3.</p></div></div>
        <div class="ilustra" aria-hidden="true">
          <span class="cc-selo aguardando">Aguardando assinaturas</span><span style="color:var(--tinta-suave)">→</span>
          <span class="cc-selo registrado">Registrado</span>
        </div>
      </li>
    </ol>
  </div>
</section>
"""

PERGUNTAS = """
<section id="perguntas" class="cc-landing-secao">
  <h2>Perguntas frequentes</h2>
  <div class="cc-landing-perguntas">
    <div><h3>Quem pode entrar?</h3><p>Produtores, cooperativas, comerciantes, indústrias e corretores, pessoa física
      ou empresa, no Brasil ou fora dele. A entrada depende de recomendação e da aprovação do comitê.</p></div>
    <div><h3>O Clube negocia o preço?</h3><p>Não. Preço e condições são combinados entre as partes. O Clube formaliza
      o contrato, colhe as assinaturas e registra.</p></div>
    <div><h3>Todo contrato tem CPR?</h3><p>Não. O contrato pode ser registrado só no Clube. Quando o vendedor é
      produtor ou cooperativa habilitado, pode emitir a CPR junto, e aí o registro vai à B3.</p></div>
    <div><h3>Preciso de certificado digital?</h3><p>Sim. Toda assinatura no Clube usa o e-CPF de quem assina, em
      token, na nuvem ou em arquivo A1, além de um código enviado por e-mail ou WhatsApp.</p></div>
    <div><h3>Quanto custa?</h3><p>[CONDIÇÕES E VALORES DO CLUBE]</p></div>
  </div>
</section>
"""

CHAMADA = """
<section class="cc-landing-chamada"><div>
  <div style="flex: 1 1 480px"><h2>Pronto para o primeiro registro?</h2><p>Comece pela proposta de adesão.</p></div>
  <a class="cc-landing-botao claro" href="/adesao" style="height:52px; padding:0 28px">Propor adesão</a>
</div></section>
"""


def landing():
    ui.colors(**CORES)
    ui.query('.nicegui-content').classes('p-0 gap-0')
    with ui.element('div').classes('cc-landing'):
        ui.html(f"""
<header class="cc-landing-topo"><div class="cc-landing-faixa">
  <a class="cc-marca no-papel" href="/" aria-label="{NOME}, início"><img src="/static/simbolo.png" alt="">
    <span>{NOME}</span></a>
  <nav><a href="#passos">Passo a passo</a><a href="#perguntas">Perguntas</a></nav>
  <div style="display:flex; gap:8px"><a class="cc-landing-botao texto" href="/login">Entrar</a>
    <a class="cc-landing-botao primario" href="/adesao">Propor adesão</a></div>
</div></header>""")
        ui.html(HERO)
        ui.html(PASSOS.replace('ICONE_EMAIL', icone('mail')))
        ui.html(PERGUNTAS)
        ui.html(CHAMADA)
        ui.html(f"""
<footer class="cc-landing-rodape"><div class="cc-landing-faixa">
  <span class="serif" style="font-size:16px; font-weight:600; letter-spacing:.1em; text-transform:uppercase;
    color:var(--verde)">{NOME}</span>
  <span>Registro de contratos de café entre membros</span>
  <nav><a href="/termos-do-clube">Termos do Clube</a><a href="/termos-do-clube#privacidade">Privacidade</a>
    <a href="/emails">E-mails (simulado)</a></nav>
</div></footer>""")
