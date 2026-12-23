"""Gera demo/index.html: as telas reais com dados fictícios, em um arquivo só, sem servidor."""
import base64
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ))
import banco  # noqa: E402
import robo  # noqa: E402
from exemplo import carregar  # noqa: E402

CSS = """
.barra{position:sticky;top:0;z-index:9;height:52px;display:flex;gap:8px;align-items:center;padding:0 14px;background:#fff;border-bottom:1px solid var(--linha)}
.barra button{white-space:nowrap;min-height:38px;padding:5px 14px}.barra button[aria-current]{background:var(--marca);color:var(--sobre-marca)}.barra small{margin-left:auto;text-align:right;line-height:1.2}
#app{min-height:calc(100vh - 52px)}nav{top:52px;height:calc(100vh - 52px)}nav .fim{display:none}.conv{height:calc(100vh - 265px)}.l-topo{top:52px}.l-cats{scroll-margin-top:118px}
@media(max-width:860px){nav{height:auto}.conv{height:calc(100dvh - 230px)}}
@media(max-width:620px){.barra small{display:none}}
"""


def trocar(texto, *pares):
    for a, b in pares:
        if a not in texto:
            sys.exit(f"Trecho não encontrado nas telas: {a}")
        texto = texto.replace(a, b)
    return texto


def dados():
    pasta = Path(tempfile.mkdtemp())
    banco.PASTA = pasta
    try:
        carregar.carregar()
        con = banco.abrir()
        d = {t: banco.linhas(con.execute(f"SELECT * FROM {t} ORDER BY 1")) for t in
             ("produtos", "movimentos", "clientes", "conversas", "mensagens", "pedidos", "procuras")}
        for o in d["pedidos"]:
            o["itens"] = banco.linhas(con.execute("SELECT produto_id, nome, qtd, preco FROM itens WHERE pedido_id = ?", (o["id"],)))
        for c in d["conversas"]:
            c["estado"] = json.loads(c["estado"])
        d["config"] = {k: v for k, v in banco.config(con).items() if k in banco.PADROES and k not in ("wa_token", "wa_segredo", "gc_token", "gc_segredo")}
        d["gerado"], d["logo"] = banco.agora().replace(" ", "T"), ""
        con.close()
        nomes = {f"{i:024x}.jpg": p[-1] for i, p in enumerate(carregar.PRODUTOS, 1)}
        return d, nomes
    finally:
        shutil.rmtree(pasta)


def main():
    d, nomes = dados()
    r = {n: v if isinstance(v, dict) else sorted(v) for n, v in
         ((n, getattr(robo, n)) for n in ("SINONIMOS", "VAZIAS", "VARIANTES", "MARCAS", "PECAS", "ASSUNTOS"))}
    imagens = {i: "data:image/jpeg;base64," + base64.b64encode((RAIZ / "exemplo" / f"{i}.jpg").read_bytes()).decode()
               for i in sorted(set(nomes.values()))}
    le = lambda n: (RAIZ / "static" / n).read_text(encoding="utf-8")  # noqa: E731
    painel = trocar(le("painel.js"), ("/fotos/", ""), ("await fetch(", "await demoFetch("),
                    ('/logo.png?${Date.now()}', "${D.logo}"), ("open('/loja')", "demoVer('cliente')"),
                    ("$('link[href^=\"/marca\"]').href = '/marca.css?' + Date.now()", "demoMarca()"),
                    ("location.href = '/api/produtos.csv'", "avisar('O download funciona no sistema instalado.')"),
                    ("location.href = '/api/copia.zip'", "avisar('A cópia funciona no sistema instalado.')"))
    loja = trocar(le("loja.js"), ("await fetch(", "await demoFetch("), ("'/logo.png'", "D.logo"), (" = document.title", ""),
                  ("/fotos/", ""), ("localStorage.getItem(k)", "null"), ("localStorage.setItem(k, v)", ""))
    loja += "self.lojaAtualizar = async () => { todos = await api('/api/loja/produtos'); $('#l-busca').reset(); await buscar(''); };\n"
    fonte = base64.b64encode((RAIZ / "static" / "archivo.woff2").read_bytes()).decode()
    estilo = trocar(le("estilo.css"), ("/static/archivo.woff2", "data:font/woff2;base64," + fonte))
    corpo = lambda n: re.search(r"<body>(.*?)<script", le(n), re.S)[1]  # noqa: E731
    js = lambda v: json.dumps(v, ensure_ascii=False).replace("<", "\\u003c")  # noqa: E731
    pagina = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fortte Distribuidora: demonstração</title>
<meta name="claude:search" content="Demonstração navegável de um sistema para distribuidora de peças de celular, com dados fictícios. Tem painel com estoque com foto, pedidos, conversas, funil e projeção de novos clientes, e a loja do cliente com busca, carrinho e robô que responde com foto e preço.">
<style>{estilo}{CSS}</style></head><body>
<div class="barra"><button data-ver="painel">Painel da empresa</button><button data-ver="cliente">Loja do cliente</button><small>Demonstração com dados fictícios. Nada fica salvo.</small></div>
<div id="painel">{corpo("painel.html")}</div>{corpo("loja.html").replace('<div id="cliente">', '<div id="cliente" hidden>')}
<script>
const R = {js(r)};
const IMG = {js(imagens)}, FOTOS_DEMO = Object.fromEntries(Object.entries({js(nomes)}).map(([k, v]) => [k, IMG[v]]));
const DADOS_DEMO = {js(d)};
</script>
<script>
{(Path(__file__).parent / "servidor-demo.js").read_text(encoding="utf-8")}</script>
<script>
{painel}</script>
<script>{{
{loja}}}
demoMarca();
document.querySelectorAll('.barra button').forEach(b => b.onclick = () => demoVer(b.dataset.ver));
document.querySelector('[data-ver=painel]').setAttribute('aria-current', 'true');
</script></body></html>
"""
    (Path(__file__).parent / "index.html").write_text(pagina, encoding="utf-8")


if __name__ == "__main__":
    main()
