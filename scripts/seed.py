"""Dados fictícios de demonstração. Pode rodar mais de uma vez: quem já existe é mantido.

uv run python -m scripts.seed
"""

import os
from datetime import UTC, date, datetime

from sqlalchemy import select

from app.db import sessao
from app.domain.models import Armazem, Membro, Papel, PerfilVinculo, SituacaoArmazem, TipoPessoa, Usuario, Vinculo
from app.services.auth import gerar_hash

# No servidor público, a senha vem do ambiente; cafe123 é só para a máquina local
SENHA_DEMO = os.environ.get('CLUBE_SENHA_DEMO', 'cafe123')

OPERADORES = [('claudia@backoffice.demo', 'Cláudia Bittencourt Salgado')]

# Pessoas: quem faz login e assina. Uma pessoa pode agir por mais de um membro (Helena).
PESSOAS = {
    'jose': ('José Ribamar Andrade', '48291376069'),
    'rodrigo': ('Rodrigo Sampaio Leite', '14822037746'),
    'fernanda': ('Fernanda Leite Ayres', '61720485380'),
    'bruno': ('Bruno Teixeira Moraes', '73401596225'),
    'marta': ('Marta Yumi Sakamoto', '31845207904'),
    'rogerio': ('Rogério Pacheco Vilela', '70531928497'),
    'beatriz': ('Beatriz Nogueira Lacerda', '63058127057'),
    'helena': ('Helena Duarte Ribeiro', '26371845071'),
    'claudia.ferraz': ('Cláudia Ferraz Pimentel', '59401728305'),
    'paulo': ('Paulo Henrique Tamashiro', '38120657462'),
}

# Certificado e-CPF de quem assina (simulado): emissor, tipo. Bruno não assina, então não tem
CERTIFICADOS = {
    'jose': ('AC Certisign RFB G5', 'A3'),
    'rodrigo': ('AC Serasa RFB v5', 'nuvem'),
    'fernanda': ('AC Valid RFB v5', 'A1'),
    'marta': ('AC Certisign RFB G5', 'nuvem'),
    'rogerio': ('AC Soluti Múltipla v5', 'A3'),
    'beatriz': ('AC Serasa RFB v5', 'nuvem'),
    'helena': ('AC Valid RFB v5', 'A3'),
    'claudia.ferraz': ('AC Certisign RFB G5', 'A1'),
    'paulo': ('AC Soluti Múltipla v5', 'nuvem'),
}

# Quem não cadastrou celular: o código de assinatura só vai por e-mail
SEM_CELULAR = {'bruno', 'helena'}

# Membros: a parte do contrato. Vínculos: (pessoa, função, assina, administra).
# Habilitações (decisão de 15/12/2026): só quem produz emite CPR, e só com o imóvel e a matrícula no cadastro
MEMBROS = [
    dict(
        nome='José Ribamar Andrade',
        tipo_pessoa=TipoPessoa.PF,
        documento='48291376069',
        cidade='Varginha',
        uf='MG',
        propriedade='Fazenda Santa Luzia — Sul de Minas',
        matricula_imovel='14.882 — 1º Ofício de Registro de Imóveis de Varginha/MG',
        atuacoes=['produtor'],
        pode_vender=True,
        emite_cpr=True,
        vinculos=[('jose', 'Titular', True, True)],
    ),
    dict(
        nome='Tostado Brasil Comércio de Café Ltda',
        tipo_pessoa=TipoPessoa.PJ,
        documento='09455218000105',
        cidade='Santos',
        uf='SP',
        atuacoes=['comerciante'],
        # Assinatura conjunta: Rodrigo e Fernanda assinam todo contrato; Bruno prepara, mas não assina.
        # Só Fernanda administra: assinar e administrar são independentes (15/12/2026)
        vinculos=[
            ('rodrigo', 'Procurador', True, False),
            ('fernanda', 'Sócia-administradora', True, True),
            ('bruno', 'Analista de originação', False, False),
        ],
    ),
    dict(
        nome='Marta Yumi Sakamoto',
        tipo_pessoa=TipoPessoa.PF,
        documento='31845207904',
        cidade='Patrocínio',
        uf='MG',
        propriedade='Sítio Bela Vista — Cerrado Mineiro',
        # Vende, mas sem matrícula no cadastro não emite CPR: os contratos dela ficam registrados no Clube
        atuacoes=['produtor'],
        pode_vender=True,
        vinculos=[('marta', 'Titular', True, True)],
    ),
    dict(
        nome='Rogério Pacheco Vilela',
        tipo_pessoa=TipoPessoa.PF,
        documento='70531928497',
        cidade='Três Pontas',
        uf='MG',
        atuacoes=['corretor'],
        vinculos=[('rogerio', 'Titular', True, True)],
    ),
    # Segunda corretora: um corretor de cada lado (reunião 5)
    dict(
        nome='Beatriz Nogueira Lacerda',
        tipo_pessoa=TipoPessoa.PF,
        documento='63058127057',
        cidade='Santos',
        uf='SP',
        atuacoes=['corretor'],
        vinculos=[('beatriz', 'Titular', True, True)],
    ),
    dict(
        nome='Cooperativa Agrária do Sul de Minas',
        tipo_pessoa=TipoPessoa.PJ,
        documento='21884653000150',
        cidade='Varginha',
        uf='MG',
        propriedade='Lavouras dos cooperados',  # até 35 caracteres (B3)
        matricula_imovel='Diversas — 1º Ofício de Varginha/MG',
        atuacoes=['cooperativa', 'comerciante'],
        pode_vender=True,
        emite_cpr=True,
        vinculos=[('helena', 'Diretora comercial', True, True)],
    ),
    dict(
        # Helena também produz: a mesma pessoa, agora como titular de uma PF
        nome='Helena Duarte Ribeiro',
        tipo_pessoa=TipoPessoa.PF,
        documento='26371845071',
        cidade='Varginha',
        uf='MG',
        propriedade='Sítio Ribeirão — Sul de Minas',
        matricula_imovel='9.317 — 1º Ofício de Varginha/MG',
        atuacoes=['produtor'],
        pode_vender=True,
        emite_cpr=True,
        vinculos=[('helena', 'Titular', True, True)],
    ),
    dict(
        nome='Exportadora Monte Verde Ltda',
        tipo_pessoa=TipoPessoa.PJ,
        documento='13772046000170',
        cidade='Santos',
        uf='SP',
        atuacoes=['comerciante'],
        vinculos=[('claudia.ferraz', 'Sócia-administradora', True, True)],
    ),
    dict(
        nome='Café Aurora Exportação S.A.',
        tipo_pessoa=TipoPessoa.PJ,
        documento='05661328000172',
        cidade='São Paulo',
        uf='SP',
        atuacoes=['comerciante', 'industrial'],
        vinculos=[('paulo', 'Diretor de originação', True, True)],
    ),
]


# Armazéns gerais credenciados: (nome na CPR, razão social, CNPJ, região, município, UF, capacidade, situação)
ARMAZENS = [
    ('Armazéns Gerais Varginha', 'Armazéns Gerais Varginha Ltda', '31408520000161', 'Sul de Minas', 'Varginha',
     'MG', 120_000, SituacaoArmazem.ATIVO),
    ('Armazéns Gerais Três Pontas', 'Armazéns Gerais Três Pontas Ltda', '31408521000106', 'Sul de Minas',
     'Três Pontas', 'MG', 80_000, SituacaoArmazem.ATIVO),
    ('Armazém Geral Patrocínio', 'Armazém Geral Patrocínio Ltda', '31408522000150', 'Cerrado Mineiro', 'Patrocínio',
     'MG', 150_000, SituacaoArmazem.ATIVO),
    ('AG Carmo do Paranaíba', 'Armazéns Gerais Carmo do Paranaíba S.A.', '31408524000140', 'Cerrado Mineiro',
     'Carmo do Paranaíba', 'MG', 60_000, SituacaoArmazem.ATIVO),
    # Suspenso: some do formulário, e a Mogiana fica sem armazém para escolher
    ('Armazém Geral Franca', 'Armazém Geral Franca Ltda', '31408523000103', 'Mogiana', 'Franca', 'SP', 40_000,
     SituacaoArmazem.SUSPENSO),
]  # fmt: skip


def armazens(s):
    """Idempotente: cadastra os que faltam, pelo CNPJ. Também usado pelos testes."""
    existentes = set(s.scalars(select(Armazem.cnpj)))
    for nome, razao, cnpj, regiao, cidade, uf, capacidade, situacao in ARMAZENS:
        if cnpj not in existentes:
            s.add(
                Armazem(
                    nome=nome, razao_social=razao, cnpj=cnpj, regiao=regiao, cidade=cidade, uf=uf,
                    capacidade_sacas=capacidade, situacao=situacao, credenciado_em=date(2026, 3, 14),
                    motivo_situacao='Apólice de seguro vencida; aguardando renovação.'
                    if situacao == SituacaoArmazem.SUSPENSO else None,
                )
            )  # fmt: skip


def main():
    hash_demo = gerar_hash(SENHA_DEMO)
    agora = datetime.now(UTC)
    with sessao() as s:
        armazens(s)
        existentes = set(s.scalars(select(Usuario.email)))
        for email, nome in OPERADORES:
            if email not in existentes:
                s.add(Usuario(email=email, nome=nome, senha_hash=hash_demo, papel=Papel.OPERADOR))

        pessoas = {}
        for apelido, (nome, cpf) in PESSOAS.items():
            pessoa = s.scalar(select(Usuario).where(Usuario.cpf == cpf))
            if pessoa is None:
                pessoa = Usuario(
                    email=f'{apelido}@membro.demo', nome=nome, cpf=cpf, senha_hash=hash_demo, papel=Papel.MEMBRO
                )
                if apelido in CERTIFICADOS:
                    emissor, tipo = CERTIFICADOS[apelido]
                    pessoa.certificado_emissor, pessoa.certificado_tipo = emissor, tipo
                    pessoa.certificado_validade = date(agora.year + 1 + len(apelido) % 2, 1 + len(apelido) % 12, 28)
                if apelido not in SEM_CELULAR:
                    pessoa.celular = f'3599{cpf[-7:]}'  # para o código por WhatsApp (simulado)
                s.add(pessoa)
            pessoas[apelido] = pessoa

        documentos = set(s.scalars(select(Membro.documento)))
        for dados in MEMBROS:
            dados = dict(dados)
            vinculos = dados.pop('vinculos')
            if dados['documento'] in documentos:
                continue
            membro = Membro(**dados)
            for apelido, funcao, assina, administra in vinculos:
                membro.vinculos.append(
                    Vinculo(
                        usuario=pessoas[apelido], funcao=funcao, assina=assina,
                        perfil=PerfilVinculo.ADMINISTRADOR if administra else PerfilVinculo.USUARIO,
                        termos_aceitos_em=agora if assina else None, termos_versao='1' if assina else None,
                    )
                )  # fmt: skip
            s.add(membro)
    print(f'Pronto. Senha de todos os usuários de demonstração: {SENHA_DEMO}')


if __name__ == '__main__':
    main()
