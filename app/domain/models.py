import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, Enum, ForeignKey, LargeBinary, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.domain.catalogos import KG_POR_SACA
from app.domain.estados import Estado


class Base(DeclarativeBase):
    pass


class Papel(enum.StrEnum):
    # Membro e backoffice nunca na mesma conta (RN-40). Aprovador e auditor entram depois.
    MEMBRO = 'membro'
    OPERADOR = 'operador'


class TipoPessoa(enum.StrEnum):
    PF = 'PF'
    PJ = 'PJ'


class Usuario(Base):
    """A pessoa: faz login e assina (sempre com e-CPF). Age por um ou mais membros, pelos vínculos."""

    __tablename__ = 'usuario'

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nome: Mapped[str] = mapped_column(String(200))
    cpf: Mapped[str | None] = mapped_column(String(11), unique=True)  # None só no backoffice
    senha_hash: Mapped[str | None] = mapped_column(String(200))  # None até a pessoa criar a senha
    papel: Mapped[Papel] = mapped_column(Enum(Papel, native_enum=False, length=20))
    ativo: Mapped[bool] = mapped_column(default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Link de primeiro acesso (RN-32, RN-33)
    convite_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    convite_expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Mostrado no Início do membro ("seu último acesso foi..."); o acesso atual vai para o anterior no login
    ultimo_acesso_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acesso_anterior_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Certificado e-CPF da pessoa, simulado: a assinatura sempre usa o certificado (reunião 4, decisão de 15/12)
    certificado_emissor: Mapped[str | None] = mapped_column(String(100))
    certificado_validade: Mapped[date | None] = mapped_column(Date)
    certificado_tipo: Mapped[str | None] = mapped_column(String(20))  # A1 | A3 | nuvem
    # Celular para o código de assinatura por WhatsApp (simulado: o MVP não envia)
    celular: Mapped[str | None] = mapped_column(String(20))

    vinculos: Mapped[list['Vinculo']] = relationship(back_populates='usuario', order_by='Vinculo.id')

    # Em nome de qual membro a pessoa está operando nesta sessão. Não é coluna: a camada de tela preenche a partir
    # da sessão do navegador, e membros.do_usuario confere que o vínculo existe.
    membro_ativo_id = None


class Membro(Base):
    """A parte de um registro: pessoa física ou jurídica. Quem age por ela está nos vínculos."""

    __tablename__ = 'membro'

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo_pessoa: Mapped[TipoPessoa] = mapped_column(Enum(TipoPessoa, native_enum=False, length=2))
    documento: Mapped[str] = mapped_column(String(14), unique=True)  # CPF ou CNPJ, só dígitos
    nome: Mapped[str] = mapped_column(String(200))  # nome ou razão social
    cidade: Mapped[str] = mapped_column(String(100))
    uf: Mapped[str] = mapped_column(String(2))  # vazio para quem é do exterior
    pais: Mapped[str] = mapped_column(String(60), default='Brasil', server_default='Brasil')
    # Imóvel de produção: só a CPR exige, e só de quem emite CPR. O backoffice preenche ao habilitar (15/12/2026)
    propriedade: Mapped[str | None] = mapped_column(String(200))
    matricula_imovel: Mapped[str | None] = mapped_column(String(200))
    # Como atua no mercado, mais de uma (uma cooperativa produz e compra). Valores de Atuacao
    atuacoes: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Habilitações, ligadas e desligadas só pelo backoffice, com linha na auditoria (15/12/2026)
    pode_vender: Mapped[bool] = mapped_column(default=False)
    emite_cpr: Mapped[bool] = mapped_column(default=False)  # só com pode_vender e atuação de produtor ou cooperativa
    ativo: Mapped[bool] = mapped_column(default=True)
    # Data local do servidor (o current_date do banco é UTC e virava o dia seguinte depois das 21h)
    membro_desde: Mapped[date] = mapped_column(Date, default=date.today, server_default=func.current_date())

    vinculos: Mapped[list['Vinculo']] = relationship(
        back_populates='membro', order_by='Vinculo.id', cascade='all, delete-orphan'
    )

    @property
    def corretor(self) -> bool:
        return 'corretor' in (self.atuacoes or [])

    @corretor.setter
    def corretor(self, valor: bool):
        atuacoes = [a for a in (self.atuacoes or []) if a != 'corretor']
        self.atuacoes = [*atuacoes, 'corretor'] if valor else atuacoes

    @property
    def produz(self) -> bool:
        """Pode emitir CPR: só quem produz o café, o produtor ou a cooperativa (Lei 8.929/1994, art. 2º)."""
        return bool({'produtor', 'cooperativa'} & set(self.atuacoes or []))

    def administradores(self) -> list['Vinculo']:
        return [v for v in self.vinculos if v.perfil == PerfilVinculo.ADMINISTRADOR and v.usuario.ativo]

    def signatarios(self) -> list['Vinculo']:
        """Todos os que assinam pelo membro. Numa empresa, todos assinam cada envelope (assinatura conjunta)."""
        return [v for v in self.vinculos if v.assina and v.usuario.ativo]

    def termos_pendentes(self) -> list['Vinculo']:
        return [v for v in self.signatarios() if v.termos_aceitos_em is None]

    def apto(self) -> bool:
        """Pode ser parte de registro: ativo, com quem assine, e todos os que assinam aceitaram os termos."""
        return self.ativo and bool(self.signatarios()) and not self.termos_pendentes()


class PerfilVinculo(enum.StrEnum):
    """Independente de assinar. O administrador vê as pessoas da empresa e pede inclusão e saída (15/12/2026)."""

    ADMINISTRADOR = 'administrador'
    USUARIO = 'usuario'


class Vinculo(Base):
    """Uma pessoa agindo por um membro: o titular da PF, ou sócio, diretor, procurador ou funcionário da PJ.

    Quem não assina opera (cria e acompanha registros), mas não assina envelopes nem os termos. Poderes por procuração
    e validade ficam para depois (decisão de 05/11/2026).
    """

    __tablename__ = 'vinculo'
    __table_args__ = (UniqueConstraint('usuario_id', 'membro_id'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    membro_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    funcao: Mapped[str] = mapped_column(String(100))  # Titular, Sócio-administrador, Procurador, Analista...
    assina: Mapped[bool] = mapped_column(default=True)
    perfil: Mapped[PerfilVinculo] = mapped_column(
        Enum(PerfilVinculo, native_enum=False, length=20), default=PerfilVinculo.USUARIO
    )
    # Cada pessoa que assina pelo membro assina os termos do Clube (RN-114)
    termos_aceitos_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    termos_versao: Mapped[str | None] = mapped_column(String(20))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    usuario: Mapped[Usuario] = relationship(back_populates='vinculos')
    membro: Mapped[Membro] = relationship(back_populates='vinculos')


class Evento(Base):
    """Log de eventos, append-only (RN-44). Uma trigger no banco recusa UPDATE e DELETE."""

    __tablename__ = 'evento'

    id: Mapped[int] = mapped_column(primary_key=True)
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))  # None quando é o sistema
    tipo: Mapped[str] = mapped_column(String(50))
    entidade: Mapped[str] = mapped_column(String(50))
    entidade_id: Mapped[int] = mapped_column()
    descricao: Mapped[str] = mapped_column(String(500))
    dados: Mapped[dict] = mapped_column(JSON, default=dict)


class SituacaoArmazem(enum.StrEnum):
    ATIVO = 'ativo'
    SUSPENSO = 'suspenso'  # temporário: some do formulário, volta com "reativar"
    DESCREDENCIADO = 'descredenciado'


class Armazem(Base):
    """Armazém geral credenciado: local de entrega do café. Só armazena, não negocia (RN-125, mockup 18).

    Cadastro direto pelo backoffice; o pedido de credenciamento com proponentes espera a pendência 1.37.
    """

    __tablename__ = 'armazem'

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(35), unique=True)  # vai na CPR e na B3 (local de entrega, até 35)
    razao_social: Mapped[str] = mapped_column(String(200))
    cnpj: Mapped[str] = mapped_column(String(14), unique=True)
    regiao: Mapped[str] = mapped_column(String(50))
    cidade: Mapped[str] = mapped_column(String(100))
    uf: Mapped[str] = mapped_column(String(2))
    capacidade_sacas: Mapped[int | None]
    observacao: Mapped[str | None] = mapped_column(String(1000))
    situacao: Mapped[SituacaoArmazem] = mapped_column(
        Enum(SituacaoArmazem, native_enum=False, length=20), default=SituacaoArmazem.ATIVO
    )
    motivo_situacao: Mapped[str | None] = mapped_column(String(500))
    credenciado_em: Mapped[date] = mapped_column(Date)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModalidadeLiquidacao(enum.StrEnum):
    """Como o contrato se liquida (RN-123). Só a física tem armazém e entrega (RN-124)."""

    FISICA = 'fisica'
    DIFERENCA = 'diferenca'
    ANTECIPADA = 'antecipada'
    WASHOUT = 'washout'


class ViaRegistro(enum.StrEnum):
    """Onde o contrato fica registrado (15/12/2026). Só a CPR vai à B3, e só o vendedor habilitado emite CPR."""

    B3 = 'b3'  # contrato e CPR; a CPR é registrada na B3
    CLUBE = 'clube'  # só o contrato, registrado no Clube


class PapelNoRegistro(enum.StrEnum):
    VENDEDOR = 'vendedor'  # emitente da CPR
    COMPRADOR = 'comprador'  # credor
    CORRETOR = 'corretor'  # intermediário, interveniente só no contrato


class Registro(Base):
    __tablename__ = 'registro'

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str | None] = mapped_column(String(20), unique=True)  # CRTC-AAAA-NNNN, definido após o insert
    estado: Mapped[Estado] = mapped_column(Enum(Estado, native_enum=False, length=30), default=Estado.RASCUNHO)
    via: Mapped[ViaRegistro] = mapped_column(Enum(ViaRegistro, native_enum=False, length=10), default=ViaRegistro.CLUBE)

    autor_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    papel_autor: Mapped[PapelNoRegistro] = mapped_column(Enum(PapelNoRegistro, native_enum=False, length=20))
    vendedor_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    comprador_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    # Até dois corretores, um de cada lado; o mesmo pode atender os dois (reunião 5, pendência 1.72)
    corretor_vendedor_id: Mapped[int | None] = mapped_column(ForeignKey('membro.id'))
    corretor_comprador_id: Mapped[int | None] = mapped_column(ForeignKey('membro.id'))

    # Objeto, preço e entrega: vazios enquanto o rascunho não passou da etapa 2
    produto: Mapped[str | None] = mapped_column(String(30))
    sacas: Mapped[int | None]
    preco_saca: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    regiao: Mapped[str | None] = mapped_column(String(50))
    armazem: Mapped[str | None] = mapped_column(String(100))
    # O armazém do cadastro; região e nome acima são a cópia do que foi escolhido (vão para a CPR e a B3)
    armazem_id: Mapped[int | None] = mapped_column(ForeignKey('armazem.id'))
    entrega_mes: Mapped[int | None]
    entrega_ano: Mapped[int | None]
    pagamento_adiantado: Mapped[bool] = mapped_column(default=False)
    # Quanto o comprador já adiantou: o valor total, ou parte dele (reunião 5)
    valor_adiantado: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    modalidade: Mapped[ModalidadeLiquidacao] = mapped_column(
        Enum(ModalidadeLiquidacao, native_enum=False, length=20), default=ModalidadeLiquidacao.FISICA
    )

    # Primeira vez que o envelope abriu: a partir daí as outras partes enxergam o registro
    enviado_as_partes_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Registro: na B3, com o número de controle; no Clube, registrado_em é a última assinatura
    numero_controle_b3: Mapped[str | None] = mapped_column(String(30))
    registrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Entrega no armazém, informada pelo vendedor (tela 24)
    entregue_em: Mapped[date | None] = mapped_column(Date)
    sacas_entregues: Mapped[int | None]
    recibo_armazem: Mapped[str | None] = mapped_column(String(60))  # número do recibo ou do certificado de depósito
    baixado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Operador que assumiu a correção (tela 15, coluna "Responsável")
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))

    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    autor: Mapped[Usuario] = relationship(foreign_keys=[autor_id])
    responsavel: Mapped[Usuario | None] = relationship(foreign_keys=[responsavel_id])
    vendedor: Mapped[Membro] = relationship(foreign_keys=[vendedor_id])
    comprador: Mapped[Membro] = relationship(foreign_keys=[comprador_id])
    corretor_vendedor: Mapped[Membro | None] = relationship(foreign_keys=[corretor_vendedor_id])
    corretor_comprador: Mapped[Membro | None] = relationship(foreign_keys=[corretor_comprador_id])
    armazem_credenciado: Mapped[Armazem | None] = relationship()
    pagamentos: Mapped[list['Pagamento']] = relationship(order_by='Pagamento.id')
    aceites: Mapped[list['AceiteRegistro']] = relationship(order_by='AceiteRegistro.id')
    comprovantes: Mapped[list['ComprovanteRegistro']] = relationship(order_by='ComprovanteRegistro.id')
    pedidos: Mapped[list['Pedido']] = relationship(back_populates='registro', order_by='Pedido.id')
    ocorrencias: Mapped[list['Ocorrencia']] = relationship(back_populates='registro', order_by='Ocorrencia.id')

    def ocorrencia_aberta(self) -> 'Ocorrencia | None':
        return next((o for o in self.ocorrencias if o.encerrada_em is None), None)

    def pedido_aberto(self) -> 'Pedido | None':
        return next((p for p in self.pedidos if p.situacao in ('aguardando_resposta', 'em_assinatura')), None)

    envelopes: Mapped[list['Envelope']] = relationship(back_populates='registro', order_by='Envelope.versao')

    @property
    def com_cpr(self) -> bool:
        return self.via == ViaRegistro.B3

    @property
    def peso_kg(self) -> int | None:
        return self.sacas * KG_POR_SACA if self.sacas else None

    @property
    def valor_total(self) -> Decimal | None:
        return self.sacas * self.preco_saca if self.sacas and self.preco_saca else None

    @property
    def adiantamento_total(self) -> bool:
        return self.pagamento_adiantado and self.valor_total is not None and self.valor_adiantado == self.valor_total

    @property
    def corretores(self) -> list[tuple[Membro, str]]:
        """Cada corretor uma vez, com o lado que atende: do vendedor, do comprador ou dos dois lados."""
        v, c = self.corretor_vendedor, self.corretor_comprador
        if v is not None and c is not None and v.id == c.id:
            return [(v, 'dos dois lados')]
        return [(m, lado) for m, lado in ((v, 'do vendedor'), (c, 'do comprador')) if m is not None]

    def corretor_ids(self) -> set[int]:
        return {i for i in (self.corretor_vendedor_id, self.corretor_comprador_id) if i}

    def membro_ids(self) -> set[int]:
        return {i for i in (self.vendedor_id, self.comprador_id) if i} | self.corretor_ids()


class Pagamento(Base):
    """Recebimento confirmado pelo vendedor. O pagamento acontece fora da plataforma (tela 26)."""

    __tablename__ = 'pagamento'

    id: Mapped[int] = mapped_column(primary_key=True)
    registro_id: Mapped[int] = mapped_column(ForeignKey('registro.id'))
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    recebido_em: Mapped[date] = mapped_column(Date)
    identificacao: Mapped[str | None] = mapped_column(String(100))  # TED, PIX, boleto...
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    usuario: Mapped[Usuario] = relationship()


class AceiteRegistro(Base):
    """Aceite simples de uma parte, sem certificado: confirmar a liquidação (tela 27), e depois aceitar aditivo
    ou distrato. Uma pessoa que assina pela parte aceita por ela."""

    __tablename__ = 'aceite_registro'
    __table_args__ = (UniqueConstraint('registro_id', 'tipo', 'membro_id'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    registro_id: Mapped[int] = mapped_column(ForeignKey('registro.id'))
    tipo: Mapped[str] = mapped_column(String(30))  # liquidacao
    membro_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    em: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    membro: Mapped[Membro] = relationship()
    usuario: Mapped[Usuario] = relationship()


class Pedido(Base):
    """Uma parte propõe, a outra aceita ou recusa; aceito, vira aditivo ou distrato que todos assinam
    (telas 23, 28, 29 e 30). Os dados da mudança ficam em `dados`, conforme o tipo."""

    __tablename__ = 'pedido'

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str | None] = mapped_column(String(20), unique=True)  # ADT-AAAA-NNNN ou DST-AAAA-NNNN
    registro_id: Mapped[int] = mapped_column(ForeignKey('registro.id'))
    tipo: Mapped[str] = mapped_column(String(20))  # antecipacao | ajuste | troca_partes | distrato
    # aguardando_resposta | recusado | cancelado | em_assinatura | assinado
    situacao: Mapped[str] = mapped_column(String(30), default='aguardando_resposta')
    proposto_por_membro_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    proposto_por_usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    motivo: Mapped[str | None] = mapped_column(String(1000))
    dados: Mapped[dict] = mapped_column(JSON, default=dict)
    # Troca de partes: quem entra assina o aditivo e passa a ver o registro; quem sai continua vendo o histórico
    entra_membro_id: Mapped[int | None] = mapped_column(ForeignKey('membro.id'))
    sai_membro_id: Mapped[int | None] = mapped_column(ForeignKey('membro.id'))
    respondido_por_usuario_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))
    respondido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_recusa: Mapped[str | None] = mapped_column(String(1000))
    concluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    registro: Mapped[Registro] = relationship(back_populates='pedidos')
    proposto_por: Mapped[Membro] = relationship(foreign_keys=[proposto_por_membro_id])
    entra: Mapped[Membro | None] = relationship(foreign_keys=[entra_membro_id])
    sai: Mapped[Membro | None] = relationship(foreign_keys=[sai_membro_id])
    proposto_por_usuario: Mapped[Usuario] = relationship(foreign_keys=[proposto_por_usuario_id])
    respondido_por: Mapped[Usuario | None] = relationship(foreign_keys=[respondido_por_usuario_id])
    envelope: Mapped['Envelope | None'] = relationship(back_populates='pedido')


class Ocorrencia(Base):
    """Uma parte avisa que a outra não cumpriu (tela 31). Enquanto aberta, o contrato fica parado e o backoffice
    media; sem acordo, vai para a arbitragem, fora da plataforma (RN-133)."""

    __tablename__ = 'ocorrencia'

    id: Mapped[int] = mapped_column(primary_key=True)
    registro_id: Mapped[int] = mapped_column(ForeignKey('registro.id'))
    tipo: Mapped[str] = mapped_column(String(40))
    descricao: Mapped[str] = mapped_column(String(2000))
    aberta_por_membro_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    aberta_por_usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    aberta_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolucao: Mapped[str | None] = mapped_column(String(2000))
    encerrada_por_usuario_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))
    encerrada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    registro: Mapped[Registro] = relationship(back_populates='ocorrencias')
    aberta_por: Mapped[Membro] = relationship(foreign_keys=[aberta_por_membro_id])
    aberta_por_usuario: Mapped[Usuario] = relationship(foreign_keys=[aberta_por_usuario_id])
    encerrada_por: Mapped[Usuario | None] = relationship(foreign_keys=[encerrada_por_usuario_id])


class ComprovanteRegistro(Base):
    """Arquivo anexado no pós-registro: recibo do armazém, comprovante de pagamento."""

    __tablename__ = 'comprovante_registro'

    id: Mapped[int] = mapped_column(primary_key=True)
    registro_id: Mapped[int] = mapped_column(ForeignKey('registro.id'))
    tipo: Mapped[str] = mapped_column(String(30))  # recibo_entrega
    nome_arquivo: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    tamanho: Mapped[int]
    conteudo: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SituacaoEnvelope(enum.StrEnum):
    ABERTO = 'aberto'
    CONCLUIDO = 'concluido'
    EXPIRADO = 'expirado'
    CANCELADO = 'cancelado'


class Envelope(Base):
    """Envelope único (contrato + CPR), com janela curta (RN-119). Reabrir a janela cria uma versão nova."""

    __tablename__ = 'envelope'
    __table_args__ = (UniqueConstraint('registro_id', 'versao'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Envelope do registro (contrato + CPR) ou de um pedido (aditivo ou distrato): um dos dois
    registro_id: Mapped[int | None] = mapped_column(ForeignKey('registro.id'))
    pedido_id: Mapped[int | None] = mapped_column(ForeignKey('pedido.id'))
    versao: Mapped[int]
    situacao: Mapped[SituacaoEnvelope] = mapped_column(
        Enum(SituacaoEnvelope, native_enum=False, length=20), default=SituacaoEnvelope.ABERTO
    )
    aberto_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    registro: Mapped[Registro | None] = relationship(back_populates='envelopes')
    pedido: Mapped['Pedido | None'] = relationship(back_populates='envelope')
    documentos: Mapped[list['Documento']] = relationship(back_populates='envelope', order_by='Documento.id')
    assinaturas: Mapped[list['Assinatura']] = relationship(back_populates='envelope', order_by='Assinatura.id')

    def pendentes(self) -> list['Assinatura']:
        return [a for a in self.assinaturas if a.assinado_em is None]


class TipoDocumento(enum.StrEnum):
    CONTRATO = 'contrato'
    CPR = 'cpr'
    ADITIVO = 'aditivo'
    DISTRATO = 'distrato'


class Documento(Base):
    """PDF guardado no banco no MVP. Na Fase 1, storage privado com URL assinada curta."""

    __tablename__ = 'documento'

    id: Mapped[int] = mapped_column(primary_key=True)
    envelope_id: Mapped[int] = mapped_column(ForeignKey('envelope.id'))
    tipo: Mapped[TipoDocumento] = mapped_column(Enum(TipoDocumento, native_enum=False, length=20))
    pdf: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    sha256: Mapped[str] = mapped_column(String(64))

    envelope: Mapped[Envelope] = relationship(back_populates='documentos')


class Assinatura(Base):
    """Uma pessoa assinando por uma parte. Empresa com 2 signatários tem 2 linhas no envelope."""

    __tablename__ = 'assinatura'
    __table_args__ = (UniqueConstraint('envelope_id', 'membro_id', 'usuario_id'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    envelope_id: Mapped[int] = mapped_column(ForeignKey('envelope.id'))
    membro_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))  # a pessoa que assina, com e-CPF
    papel: Mapped[PapelNoRegistro] = mapped_column(Enum(PapelNoRegistro, native_enum=False, length=20))
    nome_assinante: Mapped[str] = mapped_column(String(200))  # cópia do nome no momento do envelope
    assinado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Carregado junto: `documentos` olha o envelope para saber se há CPR, inclusive com a sessão já fechada
    envelope: Mapped[Envelope] = relationship(back_populates='assinaturas', lazy='joined')
    membro: Mapped[Membro] = relationship()
    usuario: Mapped[Usuario] = relationship()

    @property
    def documentos(self) -> list[TipoDocumento]:
        """Do envelope do registro. No aditivo ou distrato, todos assinam o documento único do pedido."""
        # O corretor é interveniente só no contrato, não na CPR (pendência 1.45)
        if self.papel == PapelNoRegistro.CORRETOR:
            return [TipoDocumento.CONTRATO]
        # Registro pelo Clube: o envelope só tem o contrato
        if self.envelope.registro_id and TipoDocumento.CPR not in {d.tipo for d in self.envelope.documentos}:
            return [TipoDocumento.CONTRATO]
        return [TipoDocumento.CONTRATO, TipoDocumento.CPR]


class DominioB3(Base):
    """Lista provisória dos domínios fechados da B3 (produto, unidade). Troca-se sem mexer no código."""

    __tablename__ = 'dominio_b3'
    __table_args__ = (UniqueConstraint('tipo', 'codigo'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30))
    codigo: Mapped[str] = mapped_column(String(30))
    descricao: Mapped[str] = mapped_column(String(100))
    ativo: Mapped[bool] = mapped_column(default=True)


class EnvioB3(Base):
    """Cada chamada à B3, envio ou consulta, com payload e resposta inteiros (tela 16)."""

    __tablename__ = 'envio_b3'

    id: Mapped[int] = mapped_column(primary_key=True)
    registro_id: Mapped[int] = mapped_column(ForeignKey('registro.id'))
    momento: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    operacao: Mapped[str] = mapped_column(String(20))  # envio | consulta
    automatico: Mapped[bool]
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))
    status_http: Mapped[int]
    resultado: Mapped[str] = mapped_column(
        String(20)
    )  # sucesso | transitorio | definitivo | encontrado | nao_encontrado
    mensagem: Mapped[str] = mapped_column(String(300))
    payload: Mapped[dict | None] = mapped_column(JSON)
    resposta: Mapped[dict] = mapped_column(JSON)


# Simulação da B3: some na Fase 3, quando a integração real entrar


class SimuladorB3(Base):
    """Uma linha só: o que a B3 simulada responde nos próximos envios."""

    __tablename__ = 'simulador_b3'

    id: Mapped[int] = mapped_column(primary_key=True)
    modo: Mapped[str] = mapped_column(String(30), default='sucesso')


class Parametros(Base):
    """Configurações que o backoffice muda pela tela, sem deploy (RN-119 revista em 15/12/2026). Uma linha só."""

    __tablename__ = 'parametros'

    id: Mapped[int] = mapped_column(primary_key=True)
    janela_assinatura_minutos: Mapped[int] = mapped_column(default=15)
    pagamento_adiantado: Mapped[bool] = mapped_column(default=False)  # escondido por ora (15/12/2026)
    dados_de_teste: Mapped[bool] = mapped_column(default=True)  # botões "preencher com dados de teste"
    atualizado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    atualizado_por_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))

    atualizado_por: Mapped[Usuario | None] = relationship()


class CprNaB3Simulada(Base):
    """O "lado da B3": o que ela registrou. Permite consultar antes de reenviar."""

    __tablename__ = 'cpr_na_b3_simulada'

    id: Mapped[int] = mapped_column(primary_key=True)
    chave: Mapped[str] = mapped_column(String(40), unique=True)
    numero_controle: Mapped[str] = mapped_column(String(30))
    registrado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    baixada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Proposta de adesão (regras-de-negocio.md §1). Base separada da de membros: só vira membro na aprovação (RN-112)


class Atuacao(enum.StrEnum):
    PRODUTOR = 'produtor'
    COOPERATIVA = 'cooperativa'
    COMERCIANTE = 'comerciante'
    INDUSTRIAL = 'industrial'  # era "torrefadora" (reunião 5)
    CORRETOR = 'corretor'


class PropostaAdesao(Base):
    __tablename__ = 'proposta_adesao'

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str | None] = mapped_column(String(20), unique=True)  # PROP-AAAA-NNNN
    situacao: Mapped[str] = mapped_column(String(30))  # domain/adesao.py
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Corretor que preencheu pelo produtor (reunião 4). Ele não assina pelo candidato
    corretor_nome: Mapped[str | None] = mapped_column(String(200))
    corretor_email: Mapped[str | None] = mapped_column(String(254))

    tipo_pessoa: Mapped[TipoPessoa] = mapped_column(Enum(TipoPessoa, native_enum=False, length=2))
    documento: Mapped[str] = mapped_column(String(14))  # pode repetir entre propostas (RN-112)
    nome: Mapped[str] = mapped_column(String(200))
    # Mais de uma: valores de Atuacao. Propriedade, safra e coordenadas saíram da proposta (15/12/2026)
    atuacoes: Mapped[list[str]] = mapped_column(JSON, default=list)
    email: Mapped[str] = mapped_column(String(254))
    telefone: Mapped[str] = mapped_column(String(20))
    cidade: Mapped[str] = mapped_column(String(100))
    uf: Mapped[str] = mapped_column(String(2))  # vazio para quem é do exterior
    pais: Mapped[str] = mapped_column(String(60), default='Brasil', server_default='Brasil')
    # Termos de uso, política de privacidade (LGPD) e estatuto, aceitos por quem enviou (reunião 5)
    termos_aceitos_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    assinaturas_vencem_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    diligencia_pedido: Mapped[str | None] = mapped_column(String(2000))
    diligencia_resposta: Mapped[str | None] = mapped_column(String(4000))
    diligencia_token: Mapped[str | None] = mapped_column(String(64), unique=True)

    reuniao_data: Mapped[date | None] = mapped_column(Date)
    reuniao_presentes: Mapped[str | None] = mapped_column(String(500))
    parecer: Mapped[str | None] = mapped_column(String(4000))
    motivo_recusa: Mapped[str | None] = mapped_column(String(2000))
    decidido_por_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    membro_id: Mapped[int | None] = mapped_column(ForeignKey('membro.id'))  # criado na aprovação

    signatarios: Mapped[list['SignatarioProposta']] = relationship(
        back_populates='proposta', order_by='SignatarioProposta.id'
    )
    anexos: Mapped[list['AnexoProposta']] = relationship(back_populates='proposta', order_by='AnexoProposta.id')
    decidido_por: Mapped[Usuario | None] = relationship()
    membro: Mapped[Membro | None] = relationship()

    def candidatos(self) -> list['SignatarioProposta']:
        """Quem assina pelo candidato: a própria pessoa (PF) ou todos os que assinam pela empresa (PJ)."""
        return [s for s in self.signatarios if s.papel == 'candidato']

    def proponentes(self) -> list['SignatarioProposta']:
        return [s for s in self.signatarios if s.papel != 'candidato']


class SignatarioProposta(Base):
    """Quem assina a proposta: o candidato (na PJ, cada pessoa que assina pela empresa) e os 2 proponentes.
    Cada um assina pelo próprio link, membro do Clube ou não (pendência 1.27)."""

    __tablename__ = 'signatario_proposta'

    id: Mapped[int] = mapped_column(primary_key=True)
    proposta_id: Mapped[int] = mapped_column(ForeignKey('proposta_adesao.id'))
    papel: Mapped[str] = mapped_column(String(20))  # candidato | proponente_1 | proponente_2
    nome: Mapped[str] = mapped_column(String(200))
    cpf: Mapped[str | None] = mapped_column(String(11))  # do candidato: vira a pessoa na aprovação
    funcao: Mapped[str | None] = mapped_column(String(100))  # na PJ: sócio, diretor, procurador...
    email: Mapped[str] = mapped_column(String(254))
    telefone: Mapped[str | None] = mapped_column(String(20))
    token: Mapped[str] = mapped_column(String(64), unique=True)
    membro_id: Mapped[int | None] = mapped_column(ForeignKey('membro.id'))  # proponente que já é membro
    assinado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recusado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    proposta: Mapped[PropostaAdesao] = relationship(back_populates='signatarios')
    membro: Mapped[Membro | None] = relationship()


class AnexoProposta(Base):
    __tablename__ = 'anexo_proposta'

    id: Mapped[int] = mapped_column(primary_key=True)
    proposta_id: Mapped[int] = mapped_column(ForeignKey('proposta_adesao.id'))
    signatario_id: Mapped[int | None] = mapped_column(ForeignKey('signatario_proposta.id'))  # carta do proponente
    tipo: Mapped[str] = mapped_column(String(20))  # carta | documento | diligencia
    nome_arquivo: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    tamanho: Mapped[int]
    conteudo: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    proposta: Mapped[PropostaAdesao] = relationship(back_populates='anexos')
    signatario: Mapped[SignatarioProposta | None] = relationship()


class TipoEmail(enum.StrEnum):
    ADESAO_ASSINATURA = 'adesao_assinatura'
    ADESAO_FILA = 'adesao_fila'
    ADESAO_NAO_SEGUIU = 'adesao_nao_seguiu'
    ADESAO_DILIGENCIA = 'adesao_diligencia'
    ADESAO_RECUSADA = 'adesao_recusada'
    ADESAO_APROVADA = 'adesao_aprovada'
    REGISTRO_ASSINATURA = 'registro_assinatura'
    REGISTRO_ASSINADO = 'registro_assinado'
    REGISTRO_B3 = 'registro_b3'
    CADASTRO_CONVITE = 'cadastro_convite'
    CADASTRO_VINCULO = 'cadastro_vinculo'
    REGISTRO_PEDIDO = 'registro_pedido'
    REGISTRO_OCORRENCIA = 'registro_ocorrencia'
    REGISTRO_ENTREGA = 'registro_entrega'
    REGISTRO_PAGAMENTO = 'registro_pagamento'
    REGISTRO_LIQUIDACAO = 'registro_liquidacao'
    CODIGO_ASSINATURA = 'codigo_assinatura'
    ACESSO_PEDIDO = 'acesso_pedido'
    ACESSO_DECIDIDO = 'acesso_decidido'


class EmailSimulado(Base):
    """O MVP não envia e-mail: cada mensagem fica aqui, com o link que ela levaria (caixa de e-mails simulada)."""

    __tablename__ = 'email_simulado'

    id: Mapped[int] = mapped_column(primary_key=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    para_nome: Mapped[str] = mapped_column(String(200))
    para_email: Mapped[str] = mapped_column(String(254))
    assunto: Mapped[str] = mapped_column(String(300))
    corpo: Mapped[str] = mapped_column(String(4000))
    link: Mapped[str | None] = mapped_column(String(300))
    rotulo_link: Mapped[str | None] = mapped_column(String(100))
    proposta_id: Mapped[int | None] = mapped_column(ForeignKey('proposta_adesao.id'))
    tipo: Mapped[TipoEmail] = mapped_column(Enum(TipoEmail, native_enum=False, length=30))
    registro_id: Mapped[int | None] = mapped_column(ForeignKey('registro.id'))
    # Notificações dentro do app (Início do membro): o e-mail recebido também pode ser lido por lá
    lido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    canal: Mapped[str] = mapped_column(String(10), default='email', server_default='email')  # email | whatsapp


class AvisoClube(Base):
    """Aviso publicado pelo backoffice para todos os membros (Início do membro, 15/12/2026)."""

    __tablename__ = 'aviso_clube'

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(150))
    texto: Mapped[str] = mapped_column(String(3000))
    importante: Mapped[bool] = mapped_column(default=False)
    publicado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    publicado_por_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    retirado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    publicado_por: Mapped[Usuario] = relationship()


class LeituraAviso(Base):
    __tablename__ = 'leitura_aviso'
    __table_args__ = (UniqueConstraint('aviso_id', 'usuario_id'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    aviso_id: Mapped[int] = mapped_column(ForeignKey('aviso_clube.id'))
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    lido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PedidoAcesso(Base):
    """O administrador de um membro pede a inclusão ou a saída de uma pessoa. Sempre o backoffice decide (RN-154)."""

    __tablename__ = 'pedido_acesso'

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20))  # inclusao | saida
    membro_id: Mapped[int] = mapped_column(ForeignKey('membro.id'))
    pedido_por_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Inclusão: quem entra. Saída: o vínculo que sai
    nome: Mapped[str | None] = mapped_column(String(200))
    cpf: Mapped[str | None] = mapped_column(String(11))
    email: Mapped[str | None] = mapped_column(String(254))
    funcao: Mapped[str | None] = mapped_column(String(100))
    assina: Mapped[bool] = mapped_column(default=False)
    perfil: Mapped[PerfilVinculo] = mapped_column(
        Enum(PerfilVinculo, native_enum=False, length=20), default=PerfilVinculo.USUARIO
    )
    vinculo_id: Mapped[int | None] = mapped_column(ForeignKey('vinculo.id', ondelete='SET NULL'))
    observacao: Mapped[str | None] = mapped_column(String(1000))
    situacao: Mapped[str] = mapped_column(String(20), default='aguardando')  # aguardando | aprovado | recusado
    decidido_por_id: Mapped[int | None] = mapped_column(ForeignKey('usuario.id'))
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    motivo_recusa: Mapped[str | None] = mapped_column(String(1000))

    membro: Mapped[Membro] = relationship()
    pedido_por: Mapped[Usuario] = relationship(foreign_keys=[pedido_por_id])
    decidido_por: Mapped[Usuario | None] = relationship(foreign_keys=[decidido_por_id])


class RelatorioComite(Base):
    """Relatório gerado para a reunião do comitê de admissão, guardado para consulta (decisão de 15/12/2026)."""

    __tablename__ = 'relatorio_comite'

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str | None] = mapped_column(String(20), unique=True)  # REL-AAAA-NNNN
    gerado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    gerado_por_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    reuniao_data: Mapped[date | None] = mapped_column(Date)
    propostas: Mapped[list[int]] = mapped_column(JSON, default=list)
    # Impressão digital do conteúdo: propostas e a última alteração de cada uma. Igual = relatório idêntico
    impressao: Mapped[str] = mapped_column(String(64))
    com_anexos: Mapped[bool] = mapped_column(default=False)
    pdf: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    paginas: Mapped[int] = mapped_column(default=0)
    anexos_fora: Mapped[list[str]] = mapped_column(JSON, default=list)  # anexos que não viram PDF

    gerado_por: Mapped[Usuario] = relationship()


class CodigoAssinatura(Base):
    """Código de confirmação enviado antes de assinar (e-mail ou WhatsApp, simulado). Só o hash fica gravado."""

    __tablename__ = 'codigo_assinatura'

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey('usuario.id'))
    envelope_id: Mapped[int] = mapped_column(ForeignKey('envelope.id'))
    canal: Mapped[str] = mapped_column(String(10))  # email | whatsapp
    codigo_hash: Mapped[str] = mapped_column(String(100))  # sal$sha256
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tentativas: Mapped[int] = mapped_column(default=0)
    confirmado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
