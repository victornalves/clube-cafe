import io

import pytest
from PIL import Image
from weasyprint import HTML

from app.domain.models import Evento, Papel
from app.services import comite
from app.services.adesao import Arquivo, DadosProponente
from app.services.erros import AcessoNegado
from tests import fabricas
from tests.test_adesao import assinada, dados


def _pdf_valido(paginas: int = 2) -> bytes:
    corpo = '<div style="page-break-after: always">carta</div>' * paginas
    return HTML(string=corpo).write_pdf()


def _png() -> bytes:
    saida = io.BytesIO()
    Image.new('RGB', (40, 30), (120, 80, 40)).save(saida, format='PNG')
    return saida.getvalue()


@pytest.fixture
def operador(s):
    return fabricas.usuario(s, papel=Papel.OPERADOR)


def test_gera_relatorio_numerado_com_resumo_e_auditoria(s, operador):
    assinada(s)
    r = comite.gerar(s, operador)
    assert r.numero.startswith('REL-') and r.paginas >= 1 and r.pdf.startswith(b'%PDF')
    assert r.propostas and not r.com_anexos
    resumo = dict(comite.resumo(s))
    assert resumo['Pronta para o comitê'] >= 1
    assert s.query(Evento).filter_by(tipo='relatorio_comite_gerado', entidade_id=r.id).count() == 1
    assert comite.listar(s, operador)[0].id == r.id


def test_relatorio_identico_pergunta_antes(s, operador):
    assinada(s)
    primeiro = comite.gerar(s, operador)
    with pytest.raises(comite.RelatorioIdentico) as erro:
        comite.gerar(s, operador)
    assert erro.value.numero == primeiro.numero
    repetido = comite.gerar(s, operador, repetir=True)
    assert repetido.numero != primeiro.numero
    # Com anexos é outro conteúdo; e uma nova proposta pronta muda a impressão
    comite.gerar(s, operador, com_anexos=True)
    assinada(s, documento='111.444.777-35', email='outro@teste.com')
    assert comite.preparar(s, operador, com_anexos=False).identico is None


def test_dossie_junta_pdfs_e_imagens_e_lista_o_que_nao_abre(s, operador):
    proponentes = [
        DadosProponente('Helena Prado', 'helena@teste.com', '(35) 98888-0000',
                        Arquivo('carta-helena.pdf', 'application/pdf', _pdf_valido(2))),
        DadosProponente('Raimundo Castilho', 'raimundo@teste.com', '(35) 97777-0000',
                        Arquivo('carta-raimundo.png', 'image/png', _png())),
    ]  # fmt: skip
    assinada(s, proponentes=proponentes)
    sem = comite.gerar(s, operador)
    com = comite.gerar(s, operador, com_anexos=True)
    assert com.paginas == sem.paginas + 3  # 2 páginas da carta em PDF + 1 da imagem
    assert com.anexos_fora == []


def test_pdf_quebrado_fica_fora_do_dossie(s, operador):
    assinada(s)  # as cartas de dados() não são PDFs de verdade
    r = comite.gerar(s, operador, com_anexos=True)
    assert len(r.anexos_fora) == 2 and 'não abre' in r.anexos_fora[0]


def test_sem_propostas_prontas_e_so_operador(s, operador):
    with pytest.raises(comite.SemPropostas):
        comite.gerar(s, operador)
    membro = fabricas.usuario(s)
    with pytest.raises(AcessoNegado):
        comite.listar(s, membro)
    assert dados().nome
