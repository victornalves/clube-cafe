"""Configurações do Clube que o backoffice muda pela tela (RN-119 revista em 15/12/2026).

Uma linha só na tabela `parametros`. Se ainda não existe, valem os padrões; a janela de assinatura começa com o valor
do ambiente, para quem já tinha `CLUBE_JANELA_ASSINATURA_MINUTOS` no `.env`.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.config import config
from app.domain.models import Papel, Parametros, Usuario
from app.services import eventos
from app.services.erros import ErroDeNegocio, exigir_papel

JANELA_MINIMA = 5
JANELA_MAXIMA = 240


@dataclass
class DadosParametros:
    janela_assinatura_minutos: int
    pagamento_adiantado: bool
    dados_de_teste: bool


def obter(s: Session) -> Parametros:
    parametros = s.get(Parametros, 1)
    if parametros is None:
        parametros = Parametros(
            id=1, janela_assinatura_minutos=config().janela_assinatura_minutos, pagamento_adiantado=False,
            dados_de_teste=True,
        )  # fmt: skip
        s.add(parametros)
        s.flush()
    return parametros


def janela_minutos(s: Session) -> int:
    return obter(s).janela_assinatura_minutos


def pagamento_adiantado(s: Session) -> bool:
    return obter(s).pagamento_adiantado


def dados_de_teste(s: Session) -> bool:
    """Botões de preencher com dados de teste. Em produção, só se o ambiente também permitir a demonstração."""
    return obter(s).dados_de_teste and (not config().producao or config().login_demo)


ROTULOS = {
    'janela_assinatura_minutos': 'Janela de assinatura (minutos)',
    'pagamento_adiantado': 'Pagamento adiantado no registro',
    'dados_de_teste': 'Botões de dados de teste',
}


def salvar(s: Session, operador: Usuario, dados: DadosParametros) -> Parametros:
    exigir_papel(operador, Papel.OPERADOR)
    if not JANELA_MINIMA <= dados.janela_assinatura_minutos <= JANELA_MAXIMA:
        raise ErroDeNegocio(f'A janela de assinatura vai de {JANELA_MINIMA} a {JANELA_MAXIMA} minutos.')
    parametros = obter(s)
    mudancas = {}
    for campo, novo in vars(dados).items():
        antigo = getattr(parametros, campo)
        if antigo != novo:
            mudancas[campo] = {'de': antigo, 'para': novo}
            setattr(parametros, campo, novo)
    if not mudancas:
        return parametros
    parametros.atualizado_em = datetime.now(UTC)
    parametros.atualizado_por_id = operador.id
    texto = '; '.join(f'{ROTULOS[c]}: {_valor(m["de"])} → {_valor(m["para"])}' for c, m in mudancas.items())
    eventos.registrar(
        s, autor=operador, tipo='parametros_alterados', entidade='parametros', entidade_id=1,
        descricao=f'Configurações alteradas. {texto}', dados=mudancas,
    )  # fmt: skip
    return parametros


def _valor(v) -> str:
    if isinstance(v, bool):
        return 'ligado' if v else 'desligado'
    return str(v)
