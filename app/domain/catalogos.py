"""Listas fixas do MVP. Armazéns viram cadastro na Fase 4; produtos vêm dos domínios da B3 (pendência 2.4)."""

# Sempre arábica, e fora da interface (15/12/2026). Fica no registro porque a CPR e a B3 pedem o produto
PRODUTO_PADRAO = 'arabica'
PRODUTOS = {'arabica': 'Café arábica'}

# Região → armazéns gerais credenciados (lista fixa até o cadastro de armazéns existir)
# Armazéns credenciados: cadastro do backoffice (tabela armazem, app/services/armazens.py)

MESES = [
    'janeiro',
    'fevereiro',
    'março',
    'abril',
    'maio',
    'junho',
    'julho',
    'agosto',
    'setembro',
    'outubro',
    'novembro',
    'dezembro',
]

KG_POR_SACA = 60

# Último ano de entrega aceito com CPR: até dezembro de 2029 (reunião 5). Sem CPR, não há limite (15/12/2026)
ULTIMO_ANO_ENTREGA = 2029

# Modalidade de liquidação (RN-123). Só a física pode ser registrada por enquanto: a compatibilidade das outras com a
# CPR física depende do escritório (pendências 1.36 e 2.21)
MODALIDADES = {
    'fisica': ('Física', 'Entrega do café num armazém credenciado.'),
    'diferenca': (
        'Por diferença',
        'Sem entrega: quem perde paga a diferença entre o preço do contrato e o de mercado.',
    ),
    'antecipada': ('Antecipada', 'Liquidada antes do vencimento, com desconto combinado.'),
    'washout': ('Washout', 'O contrato é desfeito pela diferença de mercado, como nas bolsas de café.'),
}
MODALIDADES_REGISTRAVEIS = {'fisica'}

# Como o membro atua no mercado (valores de models.Atuacao). Mais de uma: uma cooperativa produz e compra
ATUACOES = {
    'produtor': 'Produtor',
    'cooperativa': 'Cooperativa',
    'comerciante': 'Comerciante',
    'industrial': 'Indústria',
    'corretor': 'Corretor',
}
