import pytest
from sqlalchemy import select

from app.domain.models import EmailSimulado, Papel, PerfilVinculo, TipoEmail, TipoPessoa
from app.services import adesao, membros
from app.services.erros import AcessoNegado, ErroDeNegocio
from app.services.membros import TITULAR, DadosMembro, DadosPessoa
from tests import fabricas

CNPJ = '09.455.218/0001-05'


def titular(**kwargs) -> DadosPessoa:
    return DadosPessoa(
        **{**dict(nome='Ana Souza', cpf='529.982.247-25', email='ana@teste.com', funcao=TITULAR), **kwargs}
    )


def dados(**kwargs) -> DadosMembro:
    base = dict(
        tipo_pessoa=TipoPessoa.PF,
        documento='529.982.247-25',
        nome='Ana Souza',
        cidade='Varginha',
        uf='mg',
        atuacoes=['produtor'],
        pessoas=[titular()],
    )
    return DadosMembro(**{**base, **kwargs})


def empresa(*pessoas: DadosPessoa, **kwargs) -> DadosMembro:
    return dados(
        **{'tipo_pessoa': TipoPessoa.PJ, 'documento': CNPJ, 'nome': 'Tostado Ltda', 'pessoas': list(pessoas), **kwargs}
    )


def socio(n: int, assina=True, **kwargs) -> DadosPessoa:
    cpf = fabricas.cpf_valido(900 + n)
    return DadosPessoa(**{**dict(nome=f'Sócio {n}', cpf=cpf, email=f's{n}@teste.com', funcao='Sócio',
                                 assina=assina), **kwargs})  # fmt: skip


@pytest.fixture
def operador(s):
    return fabricas.usuario(s, papel=Papel.OPERADOR)


def test_operador_cadastra_pf_e_a_pessoa_recebe_o_convite(s, operador):
    m = membros.criar(s, operador, dados())
    assert m.documento == '52998224725'
    assert m.uf == 'MG'
    [v] = m.vinculos
    assert (v.funcao, v.assina, v.usuario.cpf) == (TITULAR, True, '52998224725')
    assert v.usuario.senha_hash is None and v.usuario.convite_token
    assert not m.apto()  # termos pendentes
    convite = s.scalars(
        select(EmailSimulado).where(EmailSimulado.para_email == 'ana@teste.com').order_by(EmailSimulado.id.desc())
    ).first()
    assert convite.tipo == TipoEmail.CADASTRO_CONVITE and convite.link == f'/acesso/{v.usuario.convite_token}'


def test_membro_nao_cadastra(s):
    membro = fabricas.membro(s)
    with pytest.raises(AcessoNegado):
        membros.criar(s, membro.usuario, dados())


def test_pj_exige_quem_assine(s, operador):
    with pytest.raises(ErroDeNegocio, match='pelo menos uma pessoa que assina'):
        membros.criar(s, operador, empresa(socio(1, assina=False)))


def test_pf_so_o_titular_assina(s, operador):
    with pytest.raises(ErroDeNegocio, match='só o titular assina'):
        membros.criar(s, operador, dados(pessoas=[titular(), socio(1)]))
    # Outras pessoas podem operar pelo titular, sem assinar
    m = membros.criar(s, operador, dados(pessoas=[titular(), socio(1, assina=False)]))
    assert [v.assina for v in m.vinculos] == [True, False]


def test_documento_unico_e_cpf_repetido_na_lista(s, operador):
    membros.criar(s, operador, dados())
    with pytest.raises(ErroDeNegocio, match='documento'):
        membros.criar(s, operador, dados(pessoas=[titular()]))
    with pytest.raises(ErroDeNegocio, match='CPF aparece duas vezes'):
        membros.criar(s, operador, empresa(socio(1), socio(1, email='outro@teste.com')))


def test_mesma_pessoa_age_por_varias_empresas(s, operador):
    pf = membros.criar(s, operador, dados())
    ana = pf.vinculos[0].usuario
    tostado = membros.criar(s, operador, empresa(titular(funcao='Sócia-administradora'), socio(1)))
    assert tostado.vinculos[0].usuario is ana  # o mesmo CPF é a mesma pessoa
    assert {v.membro for v in ana.vinculos} == {pf, tostado}
    # E-mail diferente para o mesmo CPF é erro, não pessoa nova
    with pytest.raises(ErroDeNegocio, match='já está cadastrado com o e-mail ana@teste.com'):
        membros.criar(
            s, operador, empresa(titular(email='ana2@teste.com'), documento=fabricas.cnpj_valido(77), nome='Outra')
        )


def test_operar_por_cada_vinculo(s, operador):
    pf = membros.criar(s, operador, dados())
    ana = pf.vinculos[0].usuario
    tostado = membros.criar(s, operador, empresa(titular(funcao='Sócia'), socio(1)))
    assert membros.do_usuario(s, ana) == pf  # sem escolha, o primeiro vínculo
    ana.membro_ativo_id = tostado.id
    assert membros.do_usuario(s, ana) == tostado
    ana.membro_ativo_id = fabricas.membro(s).id  # membro de que ela não faz parte: ignora e volta ao primeiro
    assert membros.do_usuario(s, ana) == pf


def test_cada_signatario_assina_os_termos(s, operador):
    m = membros.criar(s, operador, empresa(socio(1), socio(2), socio(3, assina=False)))
    um, dois, opera = (v.usuario for v in m.vinculos)
    assert [p.nome for p in (v.usuario for v in m.termos_pendentes())] == ['Sócio 1', 'Sócio 2']
    # Quem só opera também aceita os termos para entrar (RN-154), mas o membro fica apto pelos que assinam
    assert adesao.precisa_assinar_termos(s, opera)
    adesao.assinar_termos(s, um)
    assert not m.apto()
    adesao.assinar_termos(s, dois)
    assert m.apto() and m in membros.selecionaveis(s)


def test_passar_a_assinar_pede_os_termos_de_novo(s, operador):
    m = membros.criar(s, operador, empresa(socio(1), socio(2, assina=False)))
    adesao.assinar_termos(s, m.vinculos[0].usuario)
    assert m.apto()
    membros.editar(s, operador, m.id, empresa(socio(1), socio(2, assina=True)))
    assert not m.apto() and [v.usuario.nome for v in m.termos_pendentes()] == ['Sócio 2']


def test_editar_tira_e_poe_pessoas(s, operador):
    m = membros.criar(s, operador, empresa(socio(1), socio(2)))
    membros.editar(s, operador, m.id, empresa(socio(2, funcao='Diretor'), socio(3), cidade='Santos'))
    assert m.cidade == 'Santos'
    assert [(v.usuario.nome, v.funcao) for v in m.vinculos] == [('Sócio 2', 'Diretor'), ('Sócio 3', 'Sócio')]


def test_desativado_nao_e_selecionavel(s, operador):
    m = fabricas.membro(s)
    assert m in membros.selecionaveis(s)
    membros.alterar_ativo(s, operador, m.id, False)
    assert m not in membros.selecionaveis(s)


def test_outras_empresas_e_perfil_mantido_ao_editar(s, operador):
    a = membros.criar(s, operador, empresa(socio(1), socio(2, perfil=PerfilVinculo.ADMINISTRADOR)))
    b = membros.criar(s, operador, empresa(socio(1), documento='11.222.333/0001-81', nome='Outra Ltda'))
    outras = membros.outras_empresas(s, operador, a)
    s1 = next(v for v in a.vinculos if v.usuario.email == 's1@teste.com')
    assert outras == {s1.usuario_id: [b.nome]}
    membros.editar(s, operador, a.id, empresa(socio(1), socio(2, perfil=PerfilVinculo.ADMINISTRADOR)))
    perfis = {v.usuario.email: v.perfil for v in a.vinculos}
    assert perfis == {'s1@teste.com': PerfilVinculo.USUARIO, 's2@teste.com': PerfilVinculo.ADMINISTRADOR}
