"""Leitura do GestãoClick. Só consulta: este arquivo nunca envia, altera ou apaga nada lá.

Nada do que é lido fica guardado aqui; a tela mostra e descarta.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

from banco import Erro

RECURSOS = ("produtos", "clientes", "vendas")
trava, ultima = threading.Lock(), [0.0]


class SemDesvio(urllib.request.HTTPRedirectHandler):
    """Não segue redirecionamento, para as chaves nunca irem parar em outro endereço."""

    def redirect_request(self, *args):
        return None


def buscar_url(url, cabecalhos):
    pedido = urllib.request.Request(url, headers=cabecalhos, method="GET")
    with urllib.request.build_opener(SemDesvio).open(pedido, timeout=25) as r:
        return r.read(20_000_000)


def endereco_ok(endereco):
    return bool(re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}(/[\w./-]*)?", endereco))


def primeiro(d, *nomes):
    for n in nomes:
        if d.get(n) not in (None, "", [], {}):
            return d[n]
    return ""


def texto(v):
    return str(v)[:200] if isinstance(v, (str, int, float)) else ""


def numero(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def cidade(c):
    lista = c.get("enderecos")
    e = lista[0] if isinstance(lista, list) and lista else {}
    e = e.get("endereco", e) if isinstance(e, dict) else {}
    return texto(primeiro(e, "nome_cidade", "cidade")) if isinstance(e, dict) else ""


def resumir(recurso, d):
    if recurso == "produtos":
        fotos = d.get("fotos")
        return {"codigo": texto(primeiro(d, "codigo_interno", "codigo", "codigo_barra")), "nome": texto(d.get("nome")),
                "grupo": texto(primeiro(d, "nome_grupo", "grupo")), "custo": numero(d.get("valor_custo")),
                "preco": numero(primeiro(d, "valor_venda", "preco")), "estoque": numero(d.get("estoque")),
                "fotos": len(fotos) if isinstance(fotos, list) else int(bool(primeiro(d, "foto", "imagem")))}
    if recurso == "clientes":
        return {"nome": texto(primeiro(d, "nome", "razao_social")), "telefone": texto(primeiro(d, "celular", "telefone")),
                "cidade": cidade(d)}
    return {"codigo": texto(primeiro(d, "codigo", "id")), "cliente": texto(d.get("nome_cliente")),
            "data": texto(primeiro(d, "data", "data_venda")), "situacao": texto(d.get("nome_situacao")),
            "total": numero(d.get("valor_total"))}


def ler(ajustes, recurso, pagina=1):
    if recurso not in RECURSOS:
        raise Erro("Consulta não permitida.")
    if not ajustes["gc_token"] or not ajustes["gc_segredo"]:
        raise Erro("Preencha as duas chaves do GestãoClick.")
    url = f"{ajustes['gc_endereco'].rstrip('/')}/{recurso}?{urlencode({'pagina': pagina})}"
    cab = {"access-token": ajustes["gc_token"], "secret-access-token": ajustes["gc_segredo"], "Accept": "application/json"}
    try:
        with trava:     # no máximo duas consultas por segundo
            time.sleep(max(0, ultima[0] + 0.5 - time.monotonic()))
            ultima[0] = time.monotonic()
            bruto = buscar_url(url, cab)
    except urllib.error.HTTPError as e:
        raise Erro({401: "O GestãoClick não reconheceu as chaves. Confira as duas.",
                    402: "O GestãoClick respondeu que a API não está contratada nesta conta.",
                    403: "As chaves não têm permissão para ver esta informação.",
                    404: "Consulta não encontrada. Confira o endereço da API na documentação do GestãoClick.",
                    429: "Limite de consultas do GestãoClick atingido. Aguarde e tente de novo.",
                    }.get(e.code, f"O GestãoClick respondeu com erro {e.code}.")) from None
    except (OSError, ValueError):
        raise Erro("Sem conexão com o GestãoClick. Confira a internet e o endereço da API.") from None
    try:
        r = json.loads(bruto)
    except ValueError:
        r = None
    lista = r.get("data") if isinstance(r, dict) else None
    if not isinstance(lista, list):
        raise Erro("O GestãoClick respondeu em um formato que o sistema não conhece.")
    # Alguns retornos embrulham cada registro: {"Produto": {...}}
    itens = [next(iter(i.values())) if len(i) == 1 and isinstance(next(iter(i.values())), dict) else i
             for i in lista if isinstance(i, dict)]
    meta = r["meta"] if isinstance(r.get("meta"), dict) else {}
    paginas, total = numero(meta.get("total_paginas")), numero(meta.get("total_registros"))
    return {"itens": [resumir(recurso, i) for i in itens], "pagina": pagina,
            "tem_mais": pagina < paginas if paginas is not None else bool(meta.get("proxima_pagina")),
            "total": int(total) if total is not None else None,
            "campos": sorted({str(k) for i in itens for k in i})}     # só os nomes, para conferência
