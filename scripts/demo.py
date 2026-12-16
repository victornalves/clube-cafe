"""Zera o banco e monta os cenários de demonstração, um por situação do registro.

    uv run python -m scripts.demo --apagar-tudo

Rodar logo antes de apresentar: o envelope que aguarda assinatura usa a janela das Configurações do backoffice
(para uma reunião, 60 minutos é mais confortável que 15).
Tudo passa pelos serviços, então a linha do tempo e a auditoria saem como num uso real.
"""

import argparse
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select, text
from weasyprint import HTML

from app.db import engine, sessao
from app.domain.models import Base, Membro, PapelNoRegistro, PropostaAdesao, Registro, Usuario
from app.services import (
    acessos,
    adesao,
    b3,
    comunicados,
    envelopes,
    liquidacao,
    ocorrencias,
    parametros,
    pedidos,
    registros,
)
from app.services.adesao import Arquivo, DadosDecisao, DadosProponente, DadosProposta, DadosRepresentante
from app.services.liquidacao import DadosEntrega, DadosPagamento
from app.services.pedidos import DadosPedido
from app.services.registros import DadosObjeto, DadosPartes
from scripts import seed

V, C, CO = PapelNoRegistro.VENDEDOR, PapelNoRegistro.COMPRADOR, PapelNoRegistro.CORRETOR
ANO = datetime.now().year + 1

# Tabelas que ficam: a lista provisória de domínios da B3 vem da migração
PRESERVAR = {'dominio_b3', 'alembic_version'}


def zerar():
    tabelas = [t.name for t in Base.metadata.sorted_tables if t.name not in PRESERVAR]
    with engine.begin() as conexao:
        # TRUNCATE não dispara a trigger append-only do log, que é por linha (UPDATE/DELETE)
        conexao.execute(text(f'TRUNCATE {", ".join(tabelas)} RESTART IDENTITY CASCADE'))


# Apelido do membro → documento (seed)
MEMBROS = {
    'jose': '48291376069',
    'tostado': '09455218000105',
    'marta': '31845207904',
    'rogerio': '70531928497',
    'beatriz': '63058127057',
    'cooperativa': '21884653000150',
    'helena': '26371845071',
    'monteverde': '13772046000170',
    'aurora': '05661328000172',
}


class Cenario:
    def __init__(self, s):
        self.s = s
        self.u = {u.email.split('@')[0]: u for u in s.scalars(select(Usuario))}
        self.m = {apelido: s.scalar(select(Membro).where(Membro.documento == doc)) for apelido, doc in MEMBROS.items()}
        self.operador = self.u['claudia']

    def como(self, pessoa: str, membro: str) -> Usuario:
        """A pessoa operando por um dos membros dela."""
        usuario = self.u[pessoa]
        usuario.membro_ativo_id = self.m[membro].id
        return usuario

    def rascunho(self, autor, papel, vendedor, comprador, corretor=None, corretor_comprador=None, **objeto) -> Registro:
        """`corretor` atende os dois lados, a não ser que venha `corretor_comprador`: aí é um de cada lado."""
        meu = {V: vendedor, C: comprador, CO: corretor}[papel]
        usuario = self.como(autor, meu)
        cv = self.m[corretor].id if corretor else None
        cc = self.m[corretor_comprador].id if corretor_comprador else cv
        r = registros.criar_rascunho(
            self.s, usuario, DadosPartes(papel, self.m[vendedor].id, self.m[comprador].id, cv, cc)
        )
        if objeto:
            registros.salvar_objeto(self.s, usuario, r.id, DadosObjeto(**objeto))
        return r

    def objeto(self, sacas, preco, regiao, armazem, mes, ano=ANO, adiantado=False, cpr=True) -> dict:
        """`cpr`: registrar na B3 com CPR (só vale se o vendedor emite CPR); False registra no Clube."""
        return dict(
            com_cpr=cpr,
            sacas=sacas,
            preco_saca=Decimal(preco),
            regiao=regiao,
            armazem=armazem,
            entrega_mes=mes,
            entrega_ano=ano,
            # True: adiantado o total; um valor: adiantada uma parte
            adiantamento='total' if adiantado is True else 'parcial' if adiantado else 'nao',
            valor_adiantado=Decimal(adiantado) if adiantado and adiantado is not True else None,
        )

    def envelope(self, r: Registro, autor: str, *assinam: str):
        """Gera o envelope e faz assinar cada parte de `assinam` (todas as pessoas que assinam por ela)."""
        meu = {V: r.vendedor, C: r.comprador, CO: r.corretor_vendedor or r.corretor_comprador}[r.papel_autor]
        usuario = self.u[autor]
        usuario.membro_ativo_id = meu.id
        erros = envelopes.gerar_envelope(self.s, usuario, r.id)
        assert not erros, erros
        for membro in assinam:
            for v in self.m[membro].signatarios():
                self.assina(r, v.usuario.email.split('@')[0], membro)

    def assina(self, r: Registro, pessoa: str, membro: str):
        envelopes.assinar(self.s, self.como(pessoa, membro), r.id)

    def entregar(self, r: Registro, pessoa: str, membro: str):
        recibo = HTML(string=f'<h2>Recibo de depósito</h2><p>{r.armazem}: {r.sacas} sacas de café, registro {r.numero}. '
                             '(Documento de demonstração.)</p>').write_pdf()  # fmt: skip
        liquidacao.informar_entrega(
            self.s, self.como(pessoa, membro), r.id,
            DadosEntrega(date.today(), r.sacas, f'RA-{r.id:04d}', Arquivo('recibo.pdf', 'application/pdf', recibo)),
        )  # fmt: skip

    def pagar(self, r: Registro, pessoa: str, membro: str, valor):
        liquidacao.confirmar_pagamento(
            self.s, self.como(pessoa, membro), r.id, DadosPagamento(Decimal(valor), date.today(), 'TED')
        )

    def emitido_ha(self, r: Registro, dias: int):
        """Recua a emissão, para a fila de pendências mostrar prazos diferentes."""
        envelopes.atual(r).aberto_em -= timedelta(days=dias)

    def b3(self, modo: str):
        b3.definir_modo_simulador(self.s, self.operador, modo)
        b3.processar_assinados(self.s)


def montar():
    with sessao() as s:
        c = Cenario(s)
        sul = ('Sul de Minas', 'Armazéns Gerais Varginha')
        tres_pontas = ('Sul de Minas', 'Armazéns Gerais Três Pontas')

        # 1. Registrado, com corretor
        r = c.rascunho('jose', V, 'jose', 'monteverde', 'rogerio', **c.objeto(600, '1610', *sul, 9))
        c.envelope(r, 'jose', 'jose', 'monteverde', 'rogerio')
        c.b3('sucesso')

        # 2. Registrado depois de uma recusa 422, resolvido pelo backoffice
        r = c.rascunho('helena', V, 'cooperativa', 'aurora', **c.objeto(1300, '1500', *tres_pontas, 7))
        c.envelope(r, 'helena', 'cooperativa', 'aurora')
        c.b3('recusa')
        b3.assumir(s, c.operador, r.id)
        b3.definir_modo_simulador(s, c.operador, 'sucesso')
        b3.reenviar(s, c.operador, r.id)

        # 3. Pendência urgente: 422, emitida há 5 semanas, ninguém assumiu
        r = c.rascunho('jose', V, 'jose', 'tostado', **c.objeto(1200, '1480', *sul, 5))
        c.envelope(r, 'jose', 'jose', 'tostado')
        c.emitido_ha(r, 39)
        c.b3('recusa')

        # 4. Pendência com prazo folgado: B3 fora do ar, 3 tentativas, já assumida
        r = c.rascunho('helena', V, 'cooperativa', 'tostado', 'rogerio', **c.objeto(800, '1520', *sul, 3))
        c.envelope(r, 'helena', 'cooperativa', 'tostado', 'rogerio')
        c.emitido_ha(r, 6)
        c.b3('indisponivel')
        b3.assumir(s, c.operador, r.id)

        # 5. Janela expirada: só a cooperativa assinou
        r = c.rascunho('helena', V, 'cooperativa', 'monteverde', **c.objeto(450, '1550', *tres_pontas, 8))
        c.envelope(r, 'helena', 'cooperativa')
        envelopes.atual(r).expira_em = datetime.now(UTC) - timedelta(minutes=1)
        envelopes.expirar_vencidos(s)

        # 6. Rascunho pela metade: partes escolhidas, objeto em branco
        c.rascunho('jose', V, 'jose', 'aurora')

        # 7. Rascunho pronto, pelo Clube: Marta vende, mas não emite CPR. Ela gera o envelope ao vivo, sem B3
        c.rascunho(
            'marta', V, 'marta', 'tostado', **c.objeto(750, '1490', 'Cerrado Mineiro', 'Armazém Geral Patrocínio', 3)
        )

        # 8. Helena produtora (PF) vendendo, preparado por Bruno, da Tostado, que opera mas não assina.
        #    Rascunho do comprador: Bruno gera o envelope ao vivo, e Rodrigo e Fernanda assinam juntos
        c.rascunho('bruno', C, 'helena', 'tostado', **c.objeto(320, '1530', *sul, 10))

        # Pós-registro: entrega neste mês, para dar para informar ao vivo
        hoje = date.today()
        neste_mes = dict(mes=hoje.month, ano=hoje.year)

        # 9. Registrado, entrega neste mês: José informa a entrega ao vivo
        r = c.rascunho('jose', V, 'jose', 'aurora', **c.objeto(500, '1540', *sul, **neste_mes))
        c.envelope(r, 'jose', 'jose', 'aurora')
        c.b3('sucesso')

        # 10. Entregue, com metade paga: a cooperativa confirma o restante
        r = c.rascunho('helena', V, 'cooperativa', 'monteverde', **c.objeto(700, '1500', *tres_pontas, **neste_mes))
        c.envelope(r, 'helena', 'cooperativa', 'monteverde')
        c.b3('sucesso')
        c.entregar(r, 'helena', 'cooperativa')
        c.pagar(r, 'helena', 'cooperativa', r.valor_total / 2)

        # 11. Pago, a Tostado já confirmou a liquidação; falta José
        r = c.rascunho('jose', V, 'jose', 'tostado', **c.objeto(400, '1520', *sul, **neste_mes))
        c.envelope(r, 'jose', 'jose', 'tostado')
        c.b3('sucesso')
        c.entregar(r, 'jose', 'jose')
        c.pagar(r, 'jose', 'jose', r.valor_total)
        liquidacao.confirmar_liquidacao(s, c.como('rodrigo', 'tostado'), r.id)

        # 12. Ciclo completo: liquidado e com a baixa confirmada na B3
        r = c.rascunho('helena', V, 'helena', 'aurora', **c.objeto(250, '1580', *sul, **neste_mes))
        c.envelope(r, 'helena', 'helena', 'aurora')
        c.b3('sucesso')
        c.entregar(r, 'helena', 'helena')
        c.pagar(r, 'helena', 'helena', r.valor_total)
        liquidacao.confirmar_liquidacao(s, c.como('helena', 'helena'), r.id)
        liquidacao.confirmar_liquidacao(s, c.como('paulo', 'aurora'), r.id)
        b3.processar_liquidados(s)

        # Ajustes e saídas: entrega daqui a 3 meses
        adiante = (hoje.replace(day=1) + timedelta(days=95)).replace(day=1)
        depois = dict(mes=adiante.month, ano=adiante.year)

        # 13. José pediu prorrogação de um mês; a Monte Verde (Cláudia F.) aceita ou recusa ao vivo
        r = c.rascunho('jose', V, 'jose', 'monteverde', **c.objeto(900, '1560', *sul, **depois))
        c.envelope(r, 'jose', 'jose', 'monteverde')
        c.b3('sucesso')
        prorroga = (adiante + timedelta(days=32)).replace(day=1)
        pedidos.propor(s, c.como('jose', 'jose'), r.id,
                       DadosPedido('ajuste', 'Chuva atrasou a colheita na região.', entrega_mes=prorroga.month,
                                   entrega_ano=prorroga.year))  # fmt: skip

        # 14. Distrato aceito pela Tostado, já assinado pela cooperativa; Rodrigo e Fernanda assinam ao vivo
        r = c.rascunho('helena', V, 'cooperativa', 'tostado', **c.objeto(350, '1490', *tres_pontas, **depois))
        c.envelope(r, 'helena', 'cooperativa', 'tostado')
        c.b3('sucesso')
        distrato = pedidos.propor(s, c.como('helena', 'cooperativa'), r.id,
                                  DadosPedido('distrato', 'Quebra de safra pela geada.', preco_referencia=Decimal(1560),
                                              quem_paga='vendedor'))  # fmt: skip
        pedidos.responder(s, c.como('rodrigo', 'tostado'), distrato.id, aceitar=True)
        pedidos.assinar(s, c.como('helena', 'cooperativa'), distrato.id)

        # 15. Entregue, e a Café Aurora informou café diferente do combinado: o backoffice encerra ao vivo
        r = c.rascunho('jose', V, 'jose', 'aurora', **c.objeto(300, '1530', *sul, **neste_mes))
        c.envelope(r, 'jose', 'jose', 'aurora')
        c.b3('sucesso')
        c.entregar(r, 'jose', 'jose')
        ocorrencias.abrir(s, c.como('paulo', 'aurora'), r.id, 'cafe_diferente',
                          'A amostra retirada no armazém veio com bebida rio, e o contrato é de bebida dura.')  # fmt: skip

        # 16. Um corretor de cada lado: Rogério pelo vendedor, Beatriz pela compradora; os dois assinam o contrato
        r = c.rascunho('rogerio', CO, 'jose', 'monteverde', 'rogerio', 'beatriz',
                       **c.objeto(800, '1580', *sul, 10))  # fmt: skip
        c.envelope(r, 'rogerio', 'jose', 'monteverde', 'rogerio', 'beatriz')
        c.b3('sucesso')

        # 18. Registrado no Clube, sem CPR: Marta vendeu à Café Aurora, e o contrato vale assim que todos assinam
        cerrado = ('Cerrado Mineiro', 'Armazém Geral Patrocínio')
        r = c.rascunho('marta', V, 'marta', 'aurora', **c.objeto(420, '1470', *cerrado, **depois))
        c.envelope(r, 'marta', 'marta', 'aurora')

        # 19. Helena, como produtora, escolheu registrar no Clube mesmo podendo emitir CPR; entrega neste mês
        r = c.rascunho('helena', V, 'helena', 'monteverde', **c.objeto(180, '1600', *sul, **neste_mes, cpr=False))
        c.envelope(r, 'helena', 'helena', 'monteverde')

        # 17. Aguardando assinaturas, por último, para a janela começar a contar agora.
        #    José e Fernanda já assinaram; Rodrigo (o outro da Tostado) e Rogério (corretor) assinam ao vivo
        r = c.rascunho('rogerio', CO, 'jose', 'tostado', 'rogerio', **c.objeto(2000, '1395', *sul, 12, ANO - 1))
        c.envelope(r, 'rogerio', 'jose')
        c.assina(r, 'fernanda', 'tostado')

        b3.definir_modo_simulador(s, c.operador, 'sucesso')

    montar_propostas()
    montar_comunicados()


def _carta(autor: str, candidato: str) -> Arquivo:
    pdf = HTML(string=f'<h2>Carta de recomendação</h2><p>Eu, {autor}, recomendo {candidato} para o Clube do '
                      'Café. (Documento de demonstração.)</p>').write_pdf()  # fmt: skip
    return Arquivo(f'carta-{autor.split()[0].lower()}.pdf', 'application/pdf', pdf)


def _proposta(s, nome, cpf, email, cidade, proponentes, corretor=None, atuacoes=('produtor',)) -> PropostaAdesao:
    return adesao.enviar_proposta(
        s,
        DadosProposta(
            nome=nome, documento=cpf, atuacoes=list(atuacoes), email=email, telefone='(35) 99812-4400',
            cidade=cidade, uf='MG', aceite_termos=True,
            corretor_nome=corretor[0] if corretor else None, corretor_email=corretor[1] if corretor else None,
            proponentes=[DadosProponente(n, e, '(35) 98877-1100', _carta(n, nome)) for n, e in proponentes],
        ),
    )  # fmt: skip


def montar_propostas():
    """Uma proposta de adesão em cada situação da fila do backoffice (tela 12)."""
    helena = ('Helena Duarte Ribeiro', 'helena@membro.demo')
    jose = ('José Ribamar Andrade', 'jose@membro.demo')
    raimundo = ('Raimundo Nonato Castilho', 'raimundo@externo.demo')
    with sessao() as s:
        operador = s.scalar(select(Usuario).where(Usuario.email == 'claudia@backoffice.demo'))

        def assinar(p, *quais):
            for i in quais:
                adesao.assinar(s, p.signatarios[i].token)

        # Pronta para o comitê, com 2 proponentes membros
        p = _proposta(s, 'Antônio Carlos Meireles', '338.417.250-74', 'antonio@sitio.demo', 'Carmo de Minas',
                      [helena, jose])  # fmt: skip
        assinar(p, 0, 1, 2)
        # Aguardando assinaturas: preenchida pelo corretor, falta o proponente de fora do Clube
        p = _proposta(s, 'Sebastião Ferraz de Almeida', '217.604.938-13', 'sebastiao@fazenda.demo', 'Varginha',
                      [helena, raimundo], corretor=('Rogério Pacheco Vilela', 'rogerio@membro.demo'))  # fmt: skip
        assinar(p, 0, 1)
        # Empresa com 2 que assinam por ela: Lia já assinou, falta o Davi (assinatura conjunta)
        p = adesao.enviar_proposta(
            s,
            DadosProposta(
                nome='Torrefação Serra Azul Ltda', documento='41.736.250/0001-71', atuacoes=['industrial'],
                email='contato@serraazul.demo', telefone='(35) 3221-4400', cidade='Poços de Caldas', uf='MG',
                aceite_termos=True,
                representantes=[
                    DadosRepresentante('Lia Campos Serra', '482.610.937-78', 'lia@serraazul.demo', 'Sócia-administradora'),
                    DadosRepresentante('Davi Campos Serra', '593.827.146-00', 'davi@serraazul.demo', 'Sócio'),
                ],
                proponentes=[DadosProponente(n, e, '(35) 98877-1100', _carta(n, 'Torrefação Serra Azul'))
                             for n, e in (jose, helena)],
            ),
        )  # fmt: skip
        assinar(p, 0, 2, 3)
        # Em diligência
        p = _proposta(s, 'Ivonete Carla Resende', '402.918.576-20', 'ivonete@fazenda.demo', 'Três Pontas',
                      [jose, raimundo], atuacoes=('produtor', 'comerciante'))  # fmt: skip
        assinar(p, 0, 1, 2)
        adesao.pedir_diligencia(s, operador, p.id, 'Comprovante de propriedade atualizado (matrícula do imóvel).')
        # Não seguiu: o proponente recusou
        p = _proposta(s, 'Lucas Henrique Tavares', '551.203.784-63', 'lucas@sitio.demo', 'Elói Mendes',
                      [helena, raimundo])  # fmt: skip
        assinar(p, 0, 1)
        adesao.recusar_assinatura(s, p.signatarios[2].token)
        # Recusada pelo comitê
        p = _proposta(s, 'Ivanilde Souza Ramalho', '619.084.532-06', 'ivanilde@fazenda.demo', 'Machado',
                      [jose, helena])  # fmt: skip
        assinar(p, 0, 1, 2)
        adesao.registrar_decisao(
            s, operador, p.id,
            DadosDecisao('recusar', date.today() - timedelta(days=2), 'Wado, Gesiel e Victor',
                         motivo_recusa='Propriedade não localizada no CAR informado.'),
        )  # fmt: skip


def montar_comunicados():
    """Avisos do Clube no Início dos membros e um pedido de inclusão de pessoa esperando o backoffice."""
    with sessao() as s:
        operador = s.scalar(select(Usuario).where(Usuario.email == 'claudia@backoffice.demo'))
        comunicados.publicar(
            s, operador, 'Recesso de fim de ano',
            'Entre 24/12 e 01/01 o backoffice atende só pendências urgentes. Envelopes enviados nesse período seguem '
            'valendo; a janela de assinatura não muda.',
        )  # fmt: skip
        comunicados.publicar(
            s, operador, 'Assinatura agora com código e e-CPF',
            'Para assinar um contrato, confirme um código enviado por e-mail ou WhatsApp e assine com o seu e-CPF. '
            'Cadastre o certificado em Minha conta antes do primeiro contrato.',
            importante=True,
        )  # fmt: skip
        fernanda = s.scalar(select(Usuario).where(Usuario.email == 'fernanda@membro.demo'))
        acessos.pedir_inclusao(
            s, fernanda,
            acessos.DadosInclusao(nome='Lúcia Mendes Prado', cpf='853.513.468-93', email='lucia@tostado.demo',
                                  funcao='Analista comercial', observacao='Vai acompanhar as entregas de 2027.'),
        )  # fmt: skip


def resumo():
    with sessao() as s:
        for r in s.scalars(select(Registro).order_by(Registro.id)):
            print(f'  {r.numero}  {r.estado.value:<24} {r.vendedor.nome} → {r.comprador.nome}')
        for p in s.scalars(select(PropostaAdesao).order_by(PropostaAdesao.id)):
            print(f'  {p.numero}  {p.situacao:<24} {p.nome}')


def refazer() -> tuple[int, int]:
    """Zera o banco e monta os cenários. Usado pelo comando e pelo botão das Configurações do backoffice."""
    zerar()
    seed.main()
    montar()
    with sessao() as s:
        return len(s.scalars(select(Registro.id)).all()), len(s.scalars(select(PropostaAdesao.id)).all())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        '--apagar-tudo', action='store_true', help='confirma que todos os dados do banco serão apagados'
    )
    args = parser.parse_args()
    if not args.apagar_tudo:
        parser.error(f'isto apaga todos os dados de {engine.url.render_as_string(hide_password=True)}. '
                     'Repita com --apagar-tudo para confirmar.')  # fmt: skip
    refazer()
    with sessao() as s:
        janela = parametros.janela_minutos(s)
    print(f'Cenários montados (janela de assinatura: {janela} min):')
    resumo()


if __name__ == '__main__':
    main()
