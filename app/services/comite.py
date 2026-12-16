"""Relatórios do comitê de admissão (decisão de 15/12/2026).

Cada relatório fica guardado com número, quem gerou e o PDF. Antes de gerar, o sistema compara a impressão digital do
conteúdo (as propostas prontas e a última alteração de cada uma) com a do último relatório: se nada mudou, pergunta
antes de gerar outro igual. O dossiê para papel junta no mesmo PDF as cartas e documentos anexados.
"""

import base64
import hashlib
import io
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html import escape

from pypdf import PdfReader, PdfWriter, Transformation
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, undefer
from weasyprint import HTML

from app.domain import adesao as dominio
from app.domain.adesao import SituacaoProposta as S
from app.domain.catalogos import ATUACOES
from app.domain.formatos import formatar_documento
from app.domain.models import (
    AnexoProposta,
    Papel,
    PropostaAdesao,
    RelatorioComite,
    SignatarioProposta,
    TipoPessoa,
    Usuario,
)
from app.services import adesao, eventos
from app.services.documentos import _jinja
from app.services.erros import ErroDeNegocio, NaoEncontrado, exigir_papel

ORDEM_SITUACOES = [
    S.AGUARDANDO_ASSINATURAS,
    S.EM_DILIGENCIA,
    S.EM_FILA_COMITE,
    S.APROVADA,
    S.RECUSADA,
    S.ASSINATURA_RECUSADA,
    S.EXPIRADA,
]
TIPO_ANEXO = {'carta': 'Carta de recomendação', 'documento': 'Documento', 'diligencia': 'Resposta à diligência'}


class RelatorioIdentico(Exception):
    """Já existe um relatório com o mesmo conteúdo. A tela pergunta antes de gerar outro."""

    def __init__(self, anterior: RelatorioComite):
        super().__init__(f'O relatório {anterior.numero} tem exatamente o mesmo conteúdo.')
        # Valores simples: a sessão já terá fechado quando a tela ler
        self.id, self.numero, self.gerado_em = anterior.id, anterior.numero, anterior.gerado_em


class SemPropostas(ErroDeNegocio):
    """Nenhuma proposta pronta para o comitê."""


@dataclass
class Previa:
    propostas: list[PropostaAdesao]
    impressao: str
    identico: RelatorioComite | None


def _agora() -> datetime:
    return datetime.now(UTC)


def _prontas(s: Session, com_conteudo: bool = False) -> list[PropostaAdesao]:
    anexos = selectinload(PropostaAdesao.anexos)
    if com_conteudo:
        anexos = anexos.undefer(AnexoProposta.conteudo)
    return list(
        s.scalars(
            select(PropostaAdesao)
            .options(selectinload(PropostaAdesao.signatarios).selectinload(SignatarioProposta.membro), anexos)
            .where(PropostaAdesao.situacao == S.EM_FILA_COMITE)
            .order_by(PropostaAdesao.id)
        )
    )


def impressao(propostas: list[PropostaAdesao], com_anexos: bool) -> str:
    """Igual quando as mesmas propostas estão na mesma versão (e o dossiê com ou sem anexos é o mesmo)."""
    partes = [f'{p.id}:{p.situacao}:{p.atualizado_em.isoformat()}:{len(p.anexos)}' for p in propostas]
    partes.append(f'anexos={com_anexos}')
    return hashlib.sha256('|'.join(partes).encode()).hexdigest()


def preparar(s: Session, operador: Usuario, com_anexos: bool, com_conteudo: bool = False) -> Previa:
    exigir_papel(operador, Papel.OPERADOR)
    propostas = _prontas(s, com_conteudo)
    digital = impressao(propostas, com_anexos)
    identico = s.scalar(
        select(RelatorioComite).where(RelatorioComite.impressao == digital).order_by(RelatorioComite.id.desc())
    )
    return Previa(propostas, digital, identico)


def resumo(s: Session) -> list[tuple[str, int]]:
    """Quantas propostas há em cada situação, na ordem do pipeline."""
    contagem = dict.fromkeys(ORDEM_SITUACOES, 0)
    for situacao in s.scalars(select(PropostaAdesao.situacao)):
        contagem[S(situacao)] += 1
    return [(dominio.ROTULO[situacao], contagem[situacao]) for situacao in ORDEM_SITUACOES]


def _hora(momento: datetime | None) -> str:
    return momento.astimezone().strftime('%d/%m/%Y %H:%M') if momento else '—'


def _vinculo(sig) -> str:
    if sig.membro_id:
        return f'membro desde {sig.membro.membro_desde:%m/%Y}'
    return 'de fora do Clube'


def _local(p: PropostaAdesao) -> str:
    return f'{p.cidade}/{p.uf}' if p.uf else f'{p.cidade}, {p.pais}'


def _ficha(s: Session, p: PropostaAdesao) -> dict:
    return {
        'numero': p.numero,
        'nome': p.nome,
        'documento': formatar_documento(p.documento),
        'tipo': 'Pessoa jurídica' if p.tipo_pessoa == TipoPessoa.PJ else 'Pessoa física',
        'local': _local(p),
        'atuacoes': ', '.join(ATUACOES.get(a, a) for a in p.atuacoes) or '—',
        'enviada': _hora(p.criado_em),
        'assinam': [f'{c.nome} ({(c.funcao or "").lower()})' for c in p.candidatos()]
        if p.tipo_pessoa == TipoPessoa.PJ else [],
        'proponentes': [
            {'papel': dominio.PAPEIS[sig.papel], 'nome': sig.nome, 'vinculo': _vinculo(sig),
             'assinou': _hora(sig.assinado_em)}
            for sig in p.proponentes()
        ],
        'diligencia': (p.diligencia_pedido, p.diligencia_resposta) if p.diligencia_resposta else None,
        'conferencias': adesao.conferencias(s, p),
        'anexos': [f'{TIPO_ANEXO.get(a.tipo, a.tipo)}: {a.nome_arquivo}' for a in p.anexos],
    }  # fmt: skip


def _pagina_imagem(numero: str, indice: int, proposta: PropostaAdesao, anexo: AnexoProposta) -> bytes:
    """Um anexo em imagem vira uma página A4 com a identificação no alto e a imagem ajustada à folha."""
    contexto = {
        'relatorio': numero,
        'indice': indice,
        'proposta': f'{proposta.numero} — {proposta.nome}',
        'tipo': TIPO_ANEXO.get(anexo.tipo, anexo.tipo),
        'arquivo': anexo.nome_arquivo,
        'imagem': f'data:{anexo.content_type};base64,{base64.b64encode(anexo.conteudo).decode()}',
    }
    return HTML(string=_jinja.get_template('comite_anexo.html').render(contexto)).write_pdf()


def _carimbo(numero: str, indice: int, proposta: PropostaAdesao, anexo: AnexoProposta) -> PdfReader:
    """Faixa pequena aplicada no rodapé de cada página de um anexo em PDF: sem folha de abertura, papel economizado."""
    texto = f'{numero} · anexo {indice} · {proposta.numero} · {TIPO_ANEXO.get(anexo.tipo, anexo.tipo)}: {anexo.nome_arquivo}'
    html = (
        '<style>@page{size:18cm 0.7cm;margin:0}body{margin:0;font:7.5pt "Helvetica Neue",Arial,sans-serif;'
        'color:#6B4423}span{background:#FAF3E8;border:0.5pt solid #A8743A;padding:1pt 4pt}</style>'
        f'<span>{escape(texto)}</span>'
    )
    return PdfReader(io.BytesIO(HTML(string=html).write_pdf()))


def _carimbar(leitor: PdfReader, carimbo: PdfReader) -> PdfReader:
    escritor = PdfWriter(clone_from=leitor)
    for pagina in escritor.pages:
        pagina.merge_transformed_page(carimbo.pages[0], Transformation().translate(20, 6))
    saida = io.BytesIO()
    escritor.write(saida)
    return PdfReader(io.BytesIO(saida.getvalue()))


def _juntar(principal: bytes, numero: str, propostas: list[PropostaAdesao]) -> tuple[bytes, list[str]]:
    escritor = PdfWriter()
    escritor.append(PdfReader(io.BytesIO(principal)))
    fora: list[str] = []
    indice = 0
    for p in propostas:
        for anexo in p.anexos:
            rotulo = f'{p.numero}: {anexo.nome_arquivo}'
            if anexo.content_type == 'application/pdf':
                try:
                    leitor = PdfReader(io.BytesIO(anexo.conteudo))
                    _ = len(leitor.pages)
                except Exception:  # noqa: BLE001 — PDF corrompido ou protegido não derruba o dossiê
                    fora.append(f'{rotulo} (PDF que não abre)')
                    continue
                indice += 1
                escritor.append(_carimbar(leitor, _carimbo(numero, indice, p, anexo)))
            elif anexo.content_type in ('image/jpeg', 'image/png'):
                indice += 1
                escritor.append(PdfReader(io.BytesIO(_pagina_imagem(numero, indice, p, anexo))))
            else:
                fora.append(f'{rotulo} ({anexo.content_type})')
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue(), fora


def gerar(
    s: Session, operador: Usuario, reuniao_data: date | None = None, com_anexos: bool = False, repetir: bool = False
) -> RelatorioComite:
    """Gera e guarda o relatório. Sem `repetir`, recusa um relatório idêntico ao último (RelatorioIdentico)."""
    previa = preparar(s, operador, com_anexos, com_conteudo=com_anexos)
    if not previa.propostas:
        raise SemPropostas('Nenhuma proposta pronta para o comitê.')
    if previa.identico and not repetir:
        raise RelatorioIdentico(previa.identico)

    relatorio = RelatorioComite(
        gerado_em=_agora(), gerado_por_id=operador.id, reuniao_data=reuniao_data,
        propostas=[p.id for p in previa.propostas], impressao=previa.impressao, com_anexos=com_anexos, pdf=b'',
    )  # fmt: skip
    s.add(relatorio)
    s.flush()
    relatorio.numero = f'REL-{relatorio.gerado_em.year}-{relatorio.id:04d}'

    contexto = {
        'numero': relatorio.numero,
        'gerado_em': _hora(relatorio.gerado_em),
        'gerado_por': operador.nome,
        'reuniao': f'{reuniao_data:%d/%m/%Y}' if reuniao_data else None,
        'resumo': resumo(s),
        'fichas': [_ficha(s, p) for p in previa.propostas],
        'com_anexos': com_anexos,
    }
    pdf = HTML(string=_jinja.get_template('comite.html').render(contexto)).write_pdf()
    fora: list[str] = []
    if com_anexos:
        pdf, fora = _juntar(pdf, relatorio.numero, previa.propostas)
    relatorio.pdf, relatorio.anexos_fora = pdf, fora
    relatorio.paginas = len(PdfReader(io.BytesIO(pdf)).pages)

    eventos.registrar(
        s, autor=operador, tipo='relatorio_comite_gerado', entidade='relatorio_comite', entidade_id=relatorio.id,
        descricao=f'Relatório {relatorio.numero} gerado com {len(previa.propostas)} proposta(s)'
        + (' e os anexos' if com_anexos else ''),
        dados={'propostas': relatorio.propostas, 'repetido': bool(previa.identico)},
    )  # fmt: skip
    return relatorio


def listar(s: Session, operador: Usuario) -> list[RelatorioComite]:
    exigir_papel(operador, Papel.OPERADOR)
    return list(
        s.scalars(
            select(RelatorioComite)
            .options(selectinload(RelatorioComite.gerado_por))
            .order_by(RelatorioComite.id.desc())
        )
    )


def obter(s: Session, operador: Usuario, relatorio_id: int) -> RelatorioComite:
    exigir_papel(operador, Papel.OPERADOR)
    relatorio = s.scalar(
        select(RelatorioComite).options(undefer(RelatorioComite.pdf)).where(RelatorioComite.id == relatorio_id)
    )
    if relatorio is None:
        raise NaoEncontrado
    return relatorio
