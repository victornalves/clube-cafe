"""Ver documentos na tela sem baixar (decisão de 15/12/2026): cada página do PDF vira uma imagem no servidor.

Funciona em qualquer navegador, inclusive no celular, onde o PDF dentro da página costuma não abrir ou mostrar só a
primeira folha. Guarda em memória as últimas páginas geradas, pelo hash do arquivo.
"""

import hashlib
import io
from collections import OrderedDict

import pypdfium2 as pdfium

_CACHE: OrderedDict[str, list[bytes]] = OrderedDict()
_LIMITE = 48


def paginas(pdf: bytes, escala: float = 1.6) -> list[bytes]:
    chave = hashlib.sha256(pdf).hexdigest()
    if chave in _CACHE:
        _CACHE.move_to_end(chave)
        return _CACHE[chave]
    documento = pdfium.PdfDocument(pdf)
    imagens = []
    try:
        for pagina in documento:
            imagem = pagina.render(scale=escala).to_pil()
            saida = io.BytesIO()
            imagem.save(saida, format='PNG', optimize=True)
            imagens.append(saida.getvalue())
    finally:
        documento.close()
    _CACHE[chave] = imagens
    while len(_CACHE) > _LIMITE:
        _CACHE.popitem(last=False)
    return imagens


def numero_de_paginas(pdf: bytes) -> int:
    documento = pdfium.PdfDocument(pdf)
    try:
        return len(documento)
    finally:
        documento.close()
