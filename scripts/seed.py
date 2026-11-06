"""Dados fictícios de demonstração. Pode rodar mais de uma vez: quem já existe é mantido.

uv run python -m scripts.seed
"""

import os
from datetime import UTC, datetime

from sqlalchemy import select

from app.db import sessao
from app.domain.models import Membro, Papel, TipoPessoa, Usuario, Vinculo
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
    'helena': ('Helena Duarte Ribeiro', '26371845071'),
    'claudia.ferraz': ('Cláudia Ferraz Pimentel', '59401728305'),
    'paulo': ('Paulo Henrique Tamashiro', '38120657462'),
}

# Membros: a parte do contrato. Vínculos: (pessoa, função, assina)
MEMBROS = [
    dict(
        nome='José Ribamar Andrade',
        tipo_pessoa=TipoPessoa.PF,
        documento='48291376069',
        cidade='Varginha',
        uf='MG',
        propriedade='Fazenda Santa Luzia — Sul de Minas',
        matricula_imovel='14.882 — 1º Ofício de Registro de Imóveis de Varginha/MG',
        vinculos=[('jose', 'Titular', True)],
    ),
    dict(
        nome='Tostado Brasil Comércio de Café Ltda',
        tipo_pessoa=TipoPessoa.PJ,
        documento='09455218000105',
        cidade='Santos',
        uf='SP',
        # Assinatura conjunta: Rodrigo e Fernanda assinam todo contrato; Bruno prepara, mas não assina
        vinculos=[
            ('rodrigo', 'Procurador', True),
            ('fernanda', 'Sócia-administradora', True),
            ('bruno', 'Analista de originação', False),
        ],
    ),
    dict(
        nome='Marta Yumi Sakamoto',
        tipo_pessoa=TipoPessoa.PF,
        documento='31845207904',
        cidade='Patrocínio',
        uf='MG',
        propriedade='Sítio Bela Vista — Cerrado Mineiro',
        vinculos=[('marta', 'Titular', True)],
    ),
    dict(
        nome='Rogério Pacheco Vilela',
        tipo_pessoa=TipoPessoa.PF,
        documento='70531928497',
        cidade='Três Pontas',
        uf='MG',
        corretor=True,
        vinculos=[('rogerio', 'Titular', True)],
    ),
    dict(
        nome='Cooperativa Agrária do Sul de Minas',
        tipo_pessoa=TipoPessoa.PJ,
        documento='21884653000150',
        cidade='Varginha',
        uf='MG',
        propriedade='Lavouras dos cooperados',  # até 35 caracteres (B3)
        matricula_imovel='Diversas — 1º Ofício de Varginha/MG',
        vinculos=[('helena', 'Diretora comercial', True)],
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
        vinculos=[('helena', 'Titular', True)],
    ),
    dict(
        nome='Exportadora Monte Verde Ltda',
        tipo_pessoa=TipoPessoa.PJ,
        documento='13772046000170',
        cidade='Santos',
        uf='SP',
        vinculos=[('claudia.ferraz', 'Sócia-administradora', True)],
    ),
    dict(
        nome='Café Aurora Exportação S.A.',
        tipo_pessoa=TipoPessoa.PJ,
        documento='05661328000172',
        cidade='São Paulo',
        uf='SP',
        vinculos=[('paulo', 'Diretor de originação', True)],
    ),
]


def main():
    hash_demo = gerar_hash(SENHA_DEMO)
    agora = datetime.now(UTC)
    with sessao() as s:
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
                s.add(pessoa)
            pessoas[apelido] = pessoa

        documentos = set(s.scalars(select(Membro.documento)))
        for dados in MEMBROS:
            dados = dict(dados)
            vinculos = dados.pop('vinculos')
            if dados['documento'] in documentos:
                continue
            membro = Membro(**dados)
            for apelido, funcao, assina in vinculos:
                membro.vinculos.append(
                    Vinculo(
                        usuario=pessoas[apelido], funcao=funcao, assina=assina,
                        termos_aceitos_em=agora if assina else None, termos_versao='1' if assina else None,
                    )
                )  # fmt: skip
            s.add(membro)
    print(f'Pronto. Senha de todos os usuários de demonstração: {SENHA_DEMO}')


if __name__ == '__main__':
    main()
