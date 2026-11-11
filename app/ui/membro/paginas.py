from nicegui import ui

from app.db import sessao
from app.domain.estados import Estado
from app.domain.formatos import formatar_documento
from app.domain.models import Membro, Papel, Registro, TipoPessoa, Usuario
from app.services import envelopes, membros, registros
from app.ui.componentes import campo, resumo_objeto, selo_estado, valor_total
from app.ui.tema import pagina, titulo_pagina


def _contraparte(registro: Registro, eu: Membro) -> str:
    if eu.id in registro.corretor_ids():
        return f'{registro.vendedor.nome} → {registro.comprador.nome}'
    outro = registro.comprador if eu.id == registro.vendedor_id else registro.vendedor
    lado = 'Comprador' if outro is registro.comprador else 'Vendedor'
    return f'{lado}: {outro.nome}'


def _meu_papel(registro: Registro, eu: Membro) -> str:
    if eu.id == registro.vendedor_id:
        return 'Você vende'
    if eu.id == registro.comprador_id:
        return 'Você compra'
    return 'Você intermedeia'


@pagina('/', Papel.MEMBRO, 'Meus registros')
def meus_registros(usuario: Usuario):
    with sessao() as s:
        eu = membros.do_usuario(s, usuario)
        # Rascunho descartado (cancelado antes de chegar às partes) sai da lista
        lista = [
            r
            for r in registros.listar(s, usuario)
            if not (r.estado == Estado.CANCELADO and r.enviado_as_partes_em is None)
        ]

    with ui.row().classes('w-full items-end justify-between'):
        titulo_pagina('Meus registros', 'Contratos em que você é parte.')
        ui.button('Novo registro', icon='add', on_click=lambda: ui.navigate.to('/registros/novo')).props(
            'outline no-caps'
        )

    if not lista:
        with ui.card().classes('w-full items-center q-pa-xl'):
            ui.icon('description', size='xl').classes('text-grey-5')
            ui.label('Você ainda não tem registros.').classes('text-grey-8')
        return

    for r in lista:
        with (
            ui.card()
            .classes('w-full cursor-pointer hover:shadow-md')
            .on('click', lambda r=r: ui.navigate.to(f'/registros/{r.id}'))
        ):
            with ui.row().classes('w-full items-center justify-between'):
                with ui.row().classes('items-center gap-2'):
                    ui.label(r.numero).classes('text-subtitle1 text-weight-medium')
                    ui.label(_meu_papel(r, eu)).classes('text-caption text-grey-7')
                selo_estado(r.estado, texto=envelopes.situacao_para_o_membro(r, eu.id, usuario.id))
            ui.label(_contraparte(r, eu)).classes('text-body1')
            with ui.element('div').classes('grid grid-cols-2 sm:grid-cols-3 gap-2 w-full'):
                campo('Objeto', resumo_objeto(r))
                campo('Valor total', valor_total(r))
                campo('Atualizado', r.atualizado_em.astimezone().strftime('%d/%m/%Y %H:%M'))
            if r.estado == Estado.RASCUNHO and r.autor_id == usuario.id:
                ui.label('Continuar preenchendo →').classes('text-caption text-accent')
            elif r.estado == Estado.AGUARDANDO_ASSINATURAS and envelopes.minha_pendente(
                r.envelopes[-1], eu.id, usuario.id
            ):
                ui.label('Sua assinatura está pendente →').classes('text-caption text-weight-bold text-accent')


@pagina('/conta', Papel.MEMBRO, 'Minha conta')
def minha_conta(usuario: Usuario):
    with sessao() as s:
        meu = membros.vinculo_ativo(s, usuario)
        eu = meu.membro
        pessoas = [(v.usuario.nome, v.funcao, v.assina, v.termos_aceitos_em) for v in eu.vinculos]
    titulo_pagina('Minha conta', 'Para alterar algum dado, fale com o backoffice.')
    with ui.card().classes('w-full'):
        ui.label('Você').classes('text-subtitle1 text-weight-medium text-primary')
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'):
            campo('Nome', usuario.nome)
            campo('CPF', formatar_documento(usuario.cpf or ''))
            campo('E-mail de acesso', usuario.email)
            campo(f'Por {eu.nome}', f'{meu.funcao}{"" if meu.assina else " · não assina"}')
    with ui.card().classes('w-full'):
        ui.label('Membro').classes('text-subtitle1 text-weight-medium text-primary')
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            campo('Nome ou razão social', eu.nome)
            campo('CPF ou CNPJ', formatar_documento(eu.documento))
            campo('Cidade', f'{eu.cidade}/{eu.uf}')
            campo('Propriedade', eu.propriedade)
            campo('Matrícula do imóvel', eu.matricula_imovel)
            campo('Membro desde', eu.membro_desde.strftime('%d/%m/%Y'))
            campo('Perfil', 'Corretor' if eu.corretor else 'Membro')
    if eu.tipo_pessoa == TipoPessoa.PJ:
        with ui.card().classes('w-full gap-2'):
            ui.label('Pessoas da empresa').classes('text-subtitle1 text-weight-medium text-primary')
            ui.label('Todos os que assinam pela empresa assinam cada contrato e os termos da Câmara.').classes(
                'text-caption text-grey-7'
            )
            for nome, funcao, assina, termos in pessoas:
                with ui.row().classes('w-full items-center no-wrap gap-2'):
                    ui.icon('draw' if assina else 'visibility', color='primary' if assina else 'grey-6')
                    with ui.column().classes('gap-0'):
                        ui.label(f'{nome} · {funcao}').classes('text-body2')
                        if not assina:
                            situacao = 'Opera, não assina'
                        else:
                            situacao = 'Assina · termos aceitos' if termos else 'Assina · termos pendentes'
                        ui.label(situacao).classes('text-caption text-grey-7')
