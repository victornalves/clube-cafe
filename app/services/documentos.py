import hashlib
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer
from weasyprint import HTML

from app.domain.catalogos import MESES, PRODUTOS
from app.domain.formatos import formatar_documento, formatar_inteiro, formatar_reais
from app.domain.models import Documento, Envelope, Membro, Registro, TipoDocumento, TipoPessoa, Usuario
from app.domain.prevalidacao import vencimento
from app.services import registros
from app.services.erros import NaoEncontrado

_jinja = Environment(
    loader=FileSystemLoader(Path(__file__).parent.parent / 'templates'),
    autoescape=select_autoescape(['html']),
)


def _parte(m: Membro | None) -> dict | None:
    if m is None:
        return None
    pj = m.tipo_pessoa == TipoPessoa.PJ
    signatarios = m.signatarios()
    return {
        'nome': m.nome,
        'pj': pj,
        'rotulo_documento': 'CNPJ' if pj else 'CPF',
        'documento_formatado': formatar_documento(m.documento),
        'cidade': m.cidade,
        'uf': m.uf,
        # Sem e-mail próprio da empresa no cadastro: vai o de quem assina primeiro por ela
        'email': signatarios[0].usuario.email if signatarios else '',
        'numero_cliente': m.id,
        'representante': ' e '.join(f'{v.usuario.nome}, {v.funcao.lower()}' for v in signatarios) if pj else None,
        'propriedade': m.propriedade,
        'matricula': m.matricula_imovel,
    }


def contexto(registro: Registro, emissao: date) -> dict:
    return {
        'registro': {
            'numero': registro.numero,
            'com_cpr': registro.com_cpr,
            'produto': PRODUTOS.get(registro.produto, 'Café arábica'),
            'sacas_formatado': formatar_inteiro(registro.sacas),
            'peso_formatado': formatar_inteiro(registro.peso_kg),
            'preco_formatado': formatar_reais(registro.preco_saca),
            'valor_total_formatado': formatar_reais(registro.valor_total),
            'regiao': registro.regiao,
            'armazem': registro.armazem,
            'mes_entrega': f'{MESES[registro.entrega_mes - 1]} de {registro.entrega_ano}',
            'vencimento': vencimento(registro).strftime('%d/%m/%Y'),
            'pagamento_adiantado': registro.pagamento_adiantado,
            'adiantamento_total': registro.adiantamento_total,
            'valor_adiantado_formatado': formatar_reais(registro.valor_adiantado) if registro.valor_adiantado else None,
            'emissao': emissao.strftime('%d/%m/%Y'),
            'emissao_extenso': f'{emissao.day} de {MESES[emissao.month - 1]} de {emissao.year}',
        },
        'vendedor': _parte(registro.vendedor),
        'comprador': _parte(registro.comprador),
        'corretores': [_parte(m) | {'lado': lado} for m, lado in registro.corretores],
    }


def renderizar(modelo: str, contexto: dict) -> bytes:
    return HTML(string=_jinja.get_template(modelo).render(contexto)).write_pdf()


def gerar_pdf(tipo: TipoDocumento, registro: Registro, emissao: date, previa: bool = False) -> bytes:
    html = _jinja.get_template(f'{tipo.value}.html').render(contexto(registro, emissao) | {'previa': previa})
    return HTML(string=html).write_pdf()


def previa(s: Session, usuario: Usuario, registro_id: int, tipo: TipoDocumento) -> tuple[bytes, str]:
    """Contrato ou CPR do rascunho, com a marca PRÉVIA, para conferir antes de gerar o envelope (reunião 5)."""
    registro = registros.rascunho_do_autor(s, usuario, registro_id)
    if tipo not in tipos_do_envelope(registro):
        raise NaoEncontrado
    if registros.pendencias_objeto(registro):
        raise NaoEncontrado
    nome = 'Contrato' if tipo == TipoDocumento.CONTRATO else 'CPR'
    return gerar_pdf(tipo, registro, date.today(), previa=True), f'{nome} {registro.numero} (prévia).pdf'


def tipos_do_envelope(registro: Registro) -> list[TipoDocumento]:
    """Com CPR, contrato e CPR; pelo Clube, só o contrato (15/12/2026)."""
    return [TipoDocumento.CONTRATO, TipoDocumento.CPR] if registro.com_cpr else [TipoDocumento.CONTRATO]


def gerar(registro: Registro, emissao: date) -> list[Documento]:
    documentos = []
    for tipo in tipos_do_envelope(registro):
        pdf = gerar_pdf(tipo, registro, emissao)
        documentos.append(Documento(tipo=tipo, pdf=pdf, sha256=hashlib.sha256(pdf).hexdigest()))
    return documentos


def obter_pdf(s: Session, usuario: Usuario, documento_id: int) -> tuple[Documento, str]:
    """PDF com o nome do arquivo. Só para quem enxerga o registro (mesmo isolamento do registro)."""
    documento = s.scalar(select(Documento).options(undefer(Documento.pdf)).where(Documento.id == documento_id))
    if documento is None:
        raise NaoEncontrado
    envelope = s.get(Envelope, documento.envelope_id)
    if envelope.pedido_id:
        # Aditivo ou distrato: quem vê o registro vê o pedido (inclusive quem entra numa troca de partes)
        registros.obter(s, usuario, envelope.pedido.registro_id)
        return documento, f'{documento.tipo.value.capitalize()} {envelope.pedido.numero}.pdf'
    registro = registros.obter(s, usuario, envelope.registro_id)
    nome = 'Contrato' if documento.tipo == TipoDocumento.CONTRATO else 'CPR'
    return documento, f'{nome} {registro.numero} v{envelope.versao}.pdf'
