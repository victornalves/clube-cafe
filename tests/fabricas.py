from datetime import UTC, date, datetime
from decimal import Decimal
from itertools import count

from app.domain.formatos import _digito
from app.domain.models import Membro, Papel, PapelNoRegistro, TipoPessoa, Usuario, Vinculo

_seq = count(1)


def cpf_valido(n: int) -> str:
    """CPF fictício com dígitos verificadores corretos, único por n."""
    base = f'{n:09d}'
    d1 = _digito(base, list(range(10, 1, -1)))
    return base + d1 + _digito(base + d1, list(range(11, 1, -1)))


def usuario(s, papel=Papel.MEMBRO, **kwargs) -> Usuario:
    n = next(_seq)
    u = Usuario(email=f'u{n}@teste.com', nome=f'Usuário {n}', senha_hash='x', papel=papel, **kwargs)
    s.add(u)
    s.flush()
    return u


def cnpj_valido(n: int) -> str:
    base = f'{n:08d}0001'
    pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = _digito(base, pesos)
    return base + d1 + _digito(base + d1, [6, *pesos])


def pessoa(s, **kwargs) -> Usuario:
    n = next(_seq)
    u = Usuario(
        email=f'p{n}@teste.com', nome=f'Pessoa {n}', cpf=cpf_valido(n + 200_000), senha_hash='x', papel=Papel.MEMBRO
    )
    for chave, valor in kwargs.items():
        setattr(u, chave, valor)
    s.add(u)
    s.flush()
    return u


def membro(s, *, corretor=False, termos=True, ativo=True, pj=False, assinam=1, operam=0, pode_vender=None) -> Membro:
    """Membro com as pessoas dele. Na PF, o titular. Na PJ, `assinam` pessoas que assinam e `operam` que não.

    Atalho dos testes: `m.usuario` é a primeira pessoa que assina, já operando por este membro.
    """
    n = next(_seq)
    assinantes = [pessoa(s) for _ in range(assinam)]
    operadores = [pessoa(s) for _ in range(operam)]
    m = Membro(
        tipo_pessoa=TipoPessoa.PJ if pj else TipoPessoa.PF,
        documento=cnpj_valido(n) if pj else assinantes[0].cpf,
        nome=f'Empresa {n} Ltda' if pj else assinantes[0].nome,
        cidade='Varginha',
        uf='MG',
        atuacoes=['corretor'] if corretor else ['produtor'],
        # Por padrão quem não é corretor pode vender; emitir CPR, só com imóvel (partes_com_imovel)
        pode_vender=not corretor if pode_vender is None else pode_vender,
        ativo=ativo,
        vinculos=[
            *(
                Vinculo(usuario=u, funcao='Sócio' if pj else 'Titular', assina=True,
                        termos_aceitos_em=datetime.now(UTC) if termos else None)
                for u in assinantes
            ),
            *(Vinculo(usuario=u, funcao='Analista', assina=False) for u in operadores),
        ],
    )  # fmt: skip
    s.add(m)
    s.flush()
    m.usuario = assinantes[0]
    m.usuario.membro_ativo_id = m.id
    return m


def como(usuario: Usuario, m: Membro) -> Usuario:
    """A pessoa operando por este membro."""
    usuario.membro_ativo_id = m.id
    return usuario


ANO = date.today().year + 1


def partes_com_imovel(s) -> dict:
    """Vendedor com imóvel e matrícula, para passar na pré-validação."""
    vendedor = membro(s)
    vendedor.propriedade = 'Fazenda Santa Luzia'
    vendedor.matricula_imovel = '14.882'
    vendedor.emite_cpr = True
    return {
        'vendedor': vendedor,
        'comprador': membro(s),
        'corretor': membro(s, corretor=True),
        'estranho': membro(s),
    }


def rascunho(s, partes, corretor=False, **objeto):
    from app.services import registros
    from app.services.registros import DadosObjeto, DadosPartes

    r = registros.criar_rascunho(
        s,
        partes['vendedor'].usuario,
        DadosPartes(
            PapelNoRegistro.VENDEDOR,
            partes['vendedor'].id,
            partes['comprador'].id,
            partes['corretor'].id if corretor else None,
            partes['corretor'].id if corretor else None,
        ),
    )
    dados = dict(
        com_cpr=True,  # vale só se o vendedor emite CPR; senão o registro vai pelo Clube
        sacas=2000,
        preco_saca=Decimal(1395),
        regiao='Sul de Minas',
        armazem='Armazéns Gerais Varginha',
        entrega_mes=12,
        entrega_ano=ANO,
    )
    registros.salvar_objeto(s, partes['vendedor'].usuario, r.id, DadosObjeto(**{**dados, **objeto}))
    return r


def gerar(s, partes, r):
    from app.services import envelopes

    return envelopes.gerar_envelope(s, partes['vendedor'].usuario, r.id)
