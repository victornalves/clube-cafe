"""Tela 15: falhas na B3 que esperam uma pessoa, ordenadas pelo prazo legal."""

from datetime import UTC, datetime

from nicegui import ui

from app.db import sessao
from app.domain.formatos import prazo_legal
from app.domain.models import Papel, Usuario
from app.services import b3, ocorrencias
from app.ui.componentes import valor_total
from app.ui.tema import pagina, titulo_pagina

COLUNAS = [
    {'name': 'prazo', 'label': 'Prazo legal', 'field': 'prazo', 'align': 'left'},
    {'name': 'numero', 'label': 'Número', 'field': 'numero', 'align': 'left'},
    {'name': 'membro', 'label': 'Vendedor', 'field': 'membro', 'align': 'left'},
    {'name': 'valor', 'label': 'Valor', 'field': 'valor', 'align': 'right'},
    {'name': 'resposta', 'label': 'Última resposta da B3', 'field': 'resposta', 'align': 'left'},
    {'name': 'tentativas', 'label': 'Tentativas', 'field': 'tentativas', 'align': 'right'},
    {'name': 'parado', 'label': 'Parado há', 'field': 'parado', 'align': 'left'},
    {'name': 'responsavel', 'label': 'Responsável', 'field': 'responsavel', 'align': 'left'},
]


def _tempo(desde: datetime | None) -> str:
    if desde is None:
        return '—'
    minutos = int((datetime.now(UTC) - desde).total_seconds() // 60)
    if minutos < 60:
        return f'{minutos} min'
    if minutos < 60 * 24:
        return f'{minutos // 60} h'
    return f'{minutos // (60 * 24)} dias'


def _ocorrencias(abertas: list[tuple]):
    """Tela irmã da fila de pendências, que o mockup 31 deixou sem desenho: uma lista por ordem de abertura."""
    ui.label(f'Ocorrências abertas ({len(abertas)})').classes('text-subtitle1 text-weight-medium text-primary')
    ui.label('Primeiro contato com as duas partes em até 2 dias úteis (variação assumida, pendência 1.71).').classes(
        'text-caption text-grey-7'
    )
    if not abertas:
        ui.label('Nenhuma ocorrência aberta.').classes('text-body2 text-grey-6')
        return
    for registro_id, numero, quem, tipo, descricao, aberta_em in abertas:
        with (
            ui.card()
            .classes('w-full q-pa-sm cursor-pointer hover:shadow-md bg-red-1')
            .props('flat bordered')
            .on('click', lambda r=registro_id: ui.navigate.to(f'/backoffice/registros/{r}'))
        ):
            with ui.row().classes('w-full items-center gap-2'):
                ui.icon('report', color='negative')
                ui.label(f'{numero} · {tipo}').classes('text-body1 text-weight-medium')
                ui.space()
                ui.label(f'aberta {_tempo(aberta_em)} atrás por {quem}').classes('text-caption text-grey-7')
            ui.label(descricao).classes('text-body2 text-grey-8 ellipsis')


@pagina('/backoffice/pendencias', Papel.OPERADOR, 'Pendências')
def tela_pendencias(operador: Usuario):
    with sessao() as s:
        fila = b3.pendencias(s, operador)
        abertas = [
            (o.registro.id, o.registro.numero, o.aberta_por.nome, ocorrencias.ROTULO[o.tipo], o.descricao, o.aberta_em)
            for o in ocorrencias.abertas(s, operador)
        ]

    titulo_pagina(
        'Pendências',
        'O que precisa de uma pessoa do backoffice: ocorrências informadas pelas partes e registros na B3 que falharam.',
    )
    _ocorrencias(abertas)
    ui.label('Registros que falharam na B3').classes('text-subtitle1 text-weight-medium text-primary q-mt-md')
    ui.label('Ordenados pelo prazo legal: quem vence primeiro aparece primeiro.').classes('text-caption text-grey-7')
    if not fila:
        with ui.card().classes('w-full items-center q-pa-xl'):
            ui.icon('task_alt', size='xl', color='primary')
            ui.label('Nenhum contrato parado.').classes('text-grey-8')
        return

    urgente = fila[0].prazo.dias_uteis_restantes
    ui.label(f'{len(fila)} contrato(s) parado(s) · o mais urgente: {prazo_legal(urgente).lower()}').classes(
        'text-subtitle1 text-weight-medium ' + ('text-negative' if urgente <= 5 else 'text-accent')
    )
    linhas = [
        {
            'id': p.registro.id,
            'prazo': prazo_legal(p.prazo.dias_uteis_restantes),
            'vence': f'{p.prazo.limite:%d/%m/%Y}',
            'urgente': p.prazo.dias_uteis_restantes <= 5,
            'numero': p.registro.numero,
            'membro': p.registro.vendedor.nome,
            'valor': valor_total(p.registro),
            'resposta': f'{p.ultimo_envio.status_http} · {p.ultimo_envio.mensagem}' if p.ultimo_envio else '—',
            'tentativas': p.tentativas,
            'parado': _tempo(p.ultimo_envio.momento if p.ultimo_envio else None),
            'responsavel': p.registro.responsavel.nome if p.registro.responsavel else 'ninguém',
        }
        for p in fila
    ]
    tabela = ui.table(columns=COLUNAS, rows=linhas, row_key='id').props('flat bordered').classes('w-full')
    tabela.classes('cursor-pointer')
    tabela.add_slot(
        'body-cell-prazo',
        """<q-td :props="props">
             <q-badge :color="props.row.urgente ? 'negative' : 'accent'" :label="props.value" />
             <div class="text-caption text-grey-7">vence {{ props.row.vence }}</div>
           </q-td>""",
    )
    tabela.on('rowClick', lambda e: ui.navigate.to(f'/backoffice/registros/{e.args[1]["id"]}'))
    ui.label('Clique numa linha para resolver.').classes('text-caption text-grey-7')
