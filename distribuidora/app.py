"""Sistema da distribuidora: painel, chat do cliente e WhatsApp. Usa só o Python, sem instalar nada."""
import argparse
import base64
import binascii
import csv
import hashlib
import hmac
import io
import json
import mimetypes
import re
import secrets
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timedelta
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import banco
import gestaoclick
import previsao
import robo
import whatsapp
from banco import Erro, linhas, transacao, um

ESTATICOS = Path(__file__).parent / "static"
LIMITE_CORPO = 6_000_000
SECRETOS = ("wa_token", "wa_segredo", "gc_token", "gc_segredo")
CAMPOS_CSV = ("codigo", "nome", "categoria", "marca", "modelos", "qualidade", "custo", "preco", "preco_atacado",
              "qtd_atacado", "estoque", "minimo", "local")
DINHEIRO = ("custo", "preco", "preco_atacado")
ROTAS = []
trava_senha = threading.Lock()


class SemAcesso(Exception):
    pass


class Pedido:
    """O que as rotas precisam saber da requisição."""

    def __init__(self, env):
        self.env = env
        self.metodo = env["REQUEST_METHOD"]
        self.caminho = env.get("PATH_INFO") or "/"
        self.busca = {k: v[0] for k, v in parse_qs(env.get("QUERY_STRING", "")).items()}
        tamanho = env.get("CONTENT_LENGTH") or "0"
        if not tamanho.isdigit() or int(tamanho) > LIMITE_CORPO:
            raise Erro("Arquivo grande demais.")
        self.corpo = env["wsgi.input"].read(int(tamanho)) if int(tamanho) else b""
        self.cabecalhos = []
        try:
            biscoito = SimpleCookie(env.get("HTTP_COOKIE", "")).get("sessao")
        except CookieError:
            biscoito = None
        self.sessao = biscoito.value if biscoito else ""

    def json(self):
        # Exigir JSON impede que outro site envie formulários em nome de quem está logado.
        if "application/json" not in self.env.get("CONTENT_TYPE", ""):
            raise Erro("Formato inválido.")
        try:
            dados = json.loads(self.corpo)
        except ValueError:
            raise Erro("Dados inválidos.") from None
        if not isinstance(dados, dict):
            raise Erro("Dados inválidos.")
        return dados

    def seguro(self):
        return self.env.get("HTTP_X_FORWARDED_PROTO", self.env.get("wsgi.url_scheme")) == "https"


def rota(metodo, padrao, aberta=False):
    def registrar(f):
        ROTAS.append((metodo, re.compile(padrao), aberta, f))
        return f
    return registrar


# ---------------------------------------------------------------- acesso

def embaralhar(senha, sal=None):
    sal = sal or secrets.token_hex(16)
    return f"{sal}${hashlib.scrypt(senha.encode(), salt=sal.encode(), n=2**14, r=8, p=1).hex()}"


def senha_ok(con, senha):
    guardada = banco.config(con).get("senha", "")
    return bool(guardada) and hmac.compare_digest(embaralhar(senha, guardada.split("$")[0]), guardada)


def impressao(token):
    return hashlib.sha256(token.encode()).hexdigest()


def logado(con, p):
    return bool(p.sessao) and con.execute("SELECT 1 FROM sessoes WHERE token = ? AND expira > ?",
                                          (impressao(p.sessao), banco.agora())).fetchone() is not None


def biscoito(p, valor, segundos):
    p.cabecalhos.append(("Set-Cookie", f"sessao={valor}; Path=/; HttpOnly; SameSite=Lax; Max-Age={segundos}"
                         + ("; Secure" if p.seguro() else "")))


@rota("POST", r"/api/entrar", aberta=True)
def entrar(con, p):
    with trava_senha:       # uma tentativa por vez, com espera quando erra
        if not senha_ok(con, str(p.json().get("senha", ""))[:200]):
            time.sleep(1)
            raise Erro("Senha incorreta.")
    token = secrets.token_urlsafe(32)
    expira = (datetime.now(banco.BRASILIA) + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    con.execute("DELETE FROM sessoes WHERE expira < ?", (banco.agora(),))
    con.execute("INSERT INTO sessoes VALUES (?, ?)", (impressao(token), expira))
    biscoito(p, token, 7 * 86400)


@rota("POST", r"/api/sair")
def sair(con, p):
    con.execute("DELETE FROM sessoes WHERE token = ?", (impressao(p.sessao),))
    biscoito(p, "", 0)


@rota("POST", r"/api/senha")
def trocar_senha(con, p):
    d = p.json()
    if not senha_ok(con, str(d.get("atual", ""))):
        raise Erro("A senha atual não confere.")
    if len(str(d.get("nova", ""))) < 8:
        raise Erro("A nova senha precisa ter pelo menos 8 caracteres.")
    with transacao(con):
        banco.gravar_config(con, "senha", embaralhar(str(d["nova"])))
        con.execute("DELETE FROM sessoes WHERE token <> ?", (impressao(p.sessao),))
    (banco.PASTA / "senha-inicial.txt").unlink(missing_ok=True)


# ---------------------------------------------------------------- início

REPOSICAO = """
SELECT p.id, p.codigo, p.nome, p.estoque, p.minimo, p.foto, COALESCE(v.qtd, 0) AS vendidos30,
       max(0, COALESCE(v.qtd, 0) + p.minimo - p.estoque) AS sugestao
FROM produtos p LEFT JOIN (
  SELECT i.produto_id, sum(i.qtd) AS qtd FROM itens i JOIN pedidos o ON o.id = i.pedido_id
  WHERE o.status = 'confirmado' AND o.confirmado_em >= ? GROUP BY i.produto_id) v ON v.produto_id = p.id
WHERE p.ativo = 1 AND (p.estoque <= p.minimo OR p.estoque < COALESCE(v.qtd, 0))
ORDER BY p.estoque = 0 DESC, sugestao DESC LIMIT 50"""


@rota("GET", r"/api/resumo")
def resumo(con, p):
    mes = banco.agora()[:7]
    vendas = con.execute("SELECT count(*), COALESCE(sum(total), 0) FROM pedidos "
                         "WHERE status = 'confirmado' AND confirmado_em >= ?", (mes,)).fetchone()
    lucro = con.execute("SELECT COALESCE(sum(i.qtd * (i.preco - p.custo)), 0) FROM itens i JOIN pedidos o "
                        "ON o.id = i.pedido_id JOIN produtos p ON p.id = i.produto_id "
                        "WHERE o.status = 'confirmado' AND o.confirmado_em >= ?", (mes,)).fetchone()[0]
    ajustes, trinta = banco.config(con), banco.dias_atras(30)
    hoje = datetime.now(banco.BRASILIA)
    por_dia = dict(con.execute("SELECT substr(confirmado_em, 1, 10), sum(total) FROM pedidos WHERE status = 'confirmado' "
                               "AND confirmado_em >= ? GROUP BY 1", (trinta[:10],)).fetchall())
    passado = previsao.somar_mes(mes, -1)
    antes = con.execute("SELECT COALESCE(sum(total), 0) FROM pedidos WHERE status = 'confirmado' AND confirmado_em >= ? "
                        "AND confirmado_em <= ?", (passado, passado + banco.agora()[7:])).fetchone()[0]
    vendidos = ("SELECT {} AS nome, sum(i.qtd) AS qtd, sum(i.qtd * i.preco) AS total, max(p.foto) AS foto FROM itens i "
                "JOIN pedidos o ON o.id = i.pedido_id JOIN produtos p ON p.id = i.produto_id "
                "WHERE o.status = 'confirmado' AND o.confirmado_em >= ? GROUP BY 1 ORDER BY total DESC LIMIT 6")
    return {
        "dias": [{"dia": d, "total": por_dia.get(d, 0)} for d in
                 ((hoje - timedelta(days=n)).strftime("%Y-%m-%d") for n in range(29, -1, -1))],
        "mes_anterior": antes, "meta": int(ajustes["meta"] or 0),
        "mais_vendidos": linhas(con.execute(vendidos.format("p.nome"), (trinta,))),
        "categorias": linhas(con.execute(vendidos.format("COALESCE(NULLIF(p.categoria, ''), 'Outros')"), (trinta,))),
        "vendas": vendas[0], "faturado": vendas[1], "margem": lucro,
        "pendentes": con.execute("SELECT count(*) FROM pedidos WHERE status = 'pendente'").fetchone()[0],
        "aguardando": con.execute("SELECT count(*) FROM conversas WHERE modo = 'humano' AND nao_lidas > 0").fetchone()[0],
        "novos": con.execute("SELECT count(*) FROM clientes WHERE virou_cliente_em >= ?", (mes,)).fetchone()[0],
        "estoque_custo": con.execute("SELECT COALESCE(sum(estoque * custo), 0) FROM produtos WHERE ativo = 1").fetchone()[0],
        "reposicao": linhas(con.execute(REPOSICAO, (banco.dias_atras(30),))),
        "procuras": linhas(con.execute("SELECT termo, motivo, count(*) AS vezes FROM procuras WHERE criado >= ? "
                                       "GROUP BY termo, motivo ORDER BY vezes DESC LIMIT 10", (banco.dias_atras(30),))),
        "whatsapp": {"ativo": bool(ajustes["wa_token"]), "enviadas": whatsapp.enviadas_no_mes(con),
                     "limite": ajustes["wa_limite"]},
    }


@rota("GET", r"/api/avisos")
def avisos(con, p):
    return dict(con.execute("SELECT (SELECT COALESCE(sum(nao_lidas), 0) FROM conversas) AS mensagens, "
                            "(SELECT count(*) FROM pedidos WHERE status = 'pendente') AS pedidos").fetchone())


# ---------------------------------------------------------------- produtos

def guardar_foto(conteudo):
    try:
        imagem = base64.b64decode(str(conteudo).split(",")[-1], validate=True)
    except (binascii.Error, ValueError):
        raise Erro("Foto inválida.") from None
    if not imagem.startswith(b"\xff\xd8\xff"):
        raise Erro("A foto precisa estar em JPG.")
    nome = secrets.token_hex(12) + ".jpg"
    (banco.PASTA / "fotos" / nome).write_bytes(imagem)
    return nome


@rota("GET", r"/api/produtos")
def produtos(con, p):
    return linhas(con.execute("SELECT * FROM produtos WHERE ativo = 1 ORDER BY nome"))


@rota("POST", r"/api/produtos(?:/(\d+))?")
def gravar_produto(con, p, pid=None):
    d = p.json()
    with transacao(con):
        if pid:
            um(con, "SELECT 1 FROM produtos WHERE id = ?", (pid,))
        novo = banco.salvar_produto(con, d, pid)
        if d.get("foto_nova"):      # a antiga fica no disco: conversas passadas ainda a mostram
            con.execute("UPDATE produtos SET foto = ? WHERE id = ?", (guardar_foto(d["foto_nova"]), novo))
    return {"id": int(novo)}


@rota("POST", r"/api/produtos/(\d+)/movimento")
def movimento(con, p, pid):
    d = p.json()
    qtd = banco.inteiro(d.get("qtd"), minimo=0 if d.get("tipo") == "ajuste" else 1)
    with transacao(con):
        banco.movimentar(con, pid, d.get("tipo"), qtd, str(d.get("motivo", ""))[:200])


@rota("GET", r"/api/produtos/(\d+)/movimentos")
def movimentos(con, p, pid):
    return linhas(con.execute("SELECT * FROM movimentos WHERE produto_id = ? ORDER BY id DESC LIMIT 100", (pid,)))


@rota("POST", r"/api/produtos/(\d+)/excluir")
def excluir_produto(con, p, pid):
    con.execute("UPDATE produtos SET ativo = 0 WHERE id = ?", (pid,))


@rota("GET", r"/api/produtos\.csv")
def exportar(con, p):
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";")
    w.writerow(CAMPOS_CSV)
    for r in con.execute("SELECT * FROM produtos WHERE ativo = 1 ORDER BY nome"):
        w.writerow([f"{r[c] / 100:.2f}".replace(".", ",") if c in DINHEIRO else r[c] for c in CAMPOS_CSV])
    return "text/csv; charset=utf-8", ("\ufeff" + saida.getvalue()).encode(), "produtos.csv"


@rota("POST", r"/api/produtos/importar")
def importar(con, p):
    texto = str(p.json().get("csv", "")).lstrip("\ufeff")
    primeira = texto.split("\n")[0]
    leitor = csv.DictReader(io.StringIO(texto), delimiter=";" if primeira.count(";") >= primeira.count(",") else ",")
    titulos = {t: robo.normalizar(t or "").replace(" ", "_") for t in leitor.fieldnames or []}
    if not {"codigo", "nome", "preco"} <= set(titulos.values()):
        raise Erro("A planilha precisa ter as colunas codigo, nome e preco na primeira linha.")
    novos = atualizados = 0
    with transacao(con):        # ou entra tudo, ou nada
        for n, linha in enumerate(leitor, 2):
            d = {titulos[k]: (v or "").strip() for k, v in linha.items() if k in titulos}
            if not any(d.values()):
                continue
            try:
                atual = con.execute("SELECT * FROM produtos WHERE codigo = ?", (d["codigo"],)).fetchone()
                if atual:
                    antigo = {**dict(atual), **{c: f"{atual[c] / 100:.2f}" for c in DINHEIRO}}
                    banco.salvar_produto(con, {**antigo, **d}, atual["id"])
                    if d.get("estoque") and banco.inteiro(d["estoque"], "Estoque") != atual["estoque"]:
                        banco.movimentar(con, atual["id"], "ajuste", int(d["estoque"]), "Importação de planilha")
                    atualizados += 1
                else:
                    banco.salvar_produto(con, d)
                    novos += 1
            except Erro as e:
                raise Erro(f"Linha {n}: {e} Nada foi importado.") from None
    return {"novos": novos, "atualizados": atualizados}


# ---------------------------------------------------------------- clientes

@rota("GET", r"/api/clientes")
def clientes(con, p):
    return linhas(con.execute(
        "SELECT c.*, count(o.id) AS compras, COALESCE(sum(o.total), 0) AS total, max(o.confirmado_em) AS ultima "
        "FROM clientes c LEFT JOIN pedidos o ON o.cliente_id = c.id AND o.status = 'confirmado' "
        "GROUP BY c.id ORDER BY c.id DESC"))


@rota("POST", r"/api/clientes(?:/(\d+))?")
def gravar_cliente(con, p, cid=None):
    d = p.json()
    nome = str(d.get("nome", "")).strip()
    if not nome:
        raise Erro("Informe o nome.")
    valores = [nome, banco.telefone(d.get("telefone"))] + [
        str(d.get(c) or "").strip()[:2000] for c in ("cidade", "tipo", "origem", "proximo_contato", "notas")]
    with transacao(con):
        if cid:
            con.execute("UPDATE clientes SET nome=?, telefone=?, cidade=?, tipo=?, origem=?, proximo_contato=?, "
                        "notas=? WHERE id=?", (*valores, cid))
        else:
            cid = con.execute("INSERT INTO clientes (nome, telefone, cidade, tipo, origem, proximo_contato, notas, "
                              "criado) VALUES (?,?,?,?,?,?,?,?)", (*valores, banco.agora())).lastrowid
        banco.mudar_etapa(con, cid, d.get("etapa") or "novo")
    return {"id": int(cid)}


@rota("POST", r"/api/clientes/(\d+)/etapa")
def etapa_cliente(con, p, cid):
    banco.mudar_etapa(con, cid, p.json().get("etapa"))


@rota("POST", r"/api/clientes/(\d+)/excluir")
def excluir_cliente(con, p, cid):
    with transacao(con):    # apaga dados pessoais e conversas; os pedidos ficam sem nome
        con.execute("DELETE FROM conversas WHERE cliente_id = ?", (cid,))
        con.execute("DELETE FROM clientes WHERE id = ?", (cid,))


@rota("GET", r"/api/projecao")
def projecao(con, p):
    return previsao.projetar(con)


# ---------------------------------------------------------------- pedidos

@rota("GET", r"/api/pedidos")
def pedidos(con, p):
    lista = linhas(con.execute("SELECT o.*, c.nome AS cliente, c.telefone FROM pedidos o "
                               "LEFT JOIN clientes c ON c.id = o.cliente_id ORDER BY o.id DESC LIMIT 300"))
    for o in lista:
        o["itens"] = linhas(con.execute("SELECT nome, qtd, preco FROM itens WHERE pedido_id = ?", (o["id"],)))
    return lista


@rota("POST", r"/api/pedidos")
def novo_pedido(con, p):
    d, itens = p.json(), {}
    for i in d.get("itens") or []:
        pid = banco.inteiro(i.get("produto_id"), "Produto", 1)
        itens[pid] = itens.get(pid, 0) + banco.inteiro(i.get("qtd"), minimo=1)
    with transacao(con):
        numero = banco.criar_pedido(con, itens, d.get("cliente_id") or None)
        if d.get("confirmar"):
            banco.confirmar_pedido(con, numero)
    return {"id": numero}


@rota("POST", r"/api/pedidos/(\d+)/(confirmar|cancelar)")
def decidir_pedido(con, p, oid, acao):
    with transacao(con):
        (banco.confirmar_pedido if acao == "confirmar" else banco.cancelar_pedido)(con, oid)


# ---------------------------------------------------------------- conversas

@rota("GET", r"/api/conversas")
def conversas(con, p):
    return linhas(con.execute(
        "SELECT c.id, c.canal, c.modo, c.nao_lidas, c.atualizado, COALESCE(k.nome, NULLIF(c.nome, ''), 'Visitante ' || c.id) "
        "AS nome, k.telefone, (SELECT texto FROM mensagens WHERE conversa_id = c.id ORDER BY id DESC LIMIT 1) AS ultima "
        "FROM conversas c LEFT JOIN clientes k ON k.id = c.cliente_id "
        "ORDER BY (c.modo = 'humano' AND c.nao_lidas > 0) DESC, c.atualizado DESC LIMIT 200"))


@rota("GET", r"/api/conversas/(\d+)")
def ver_conversa(con, p, cid):
    con.execute("UPDATE conversas SET nao_lidas = 0 WHERE id = ?", (cid,))
    return linhas(con.execute("SELECT * FROM (SELECT * FROM mensagens WHERE conversa_id = ? ORDER BY id DESC "
                              "LIMIT 200) ORDER BY id", (cid,)))


@rota("POST", r"/api/conversas/(\d+)/responder")
def responder(con, p, cid):
    d, foto = p.json(), ""
    texto = str(d.get("texto", "")).strip()[:1000]
    with transacao(con):
        conv = um(con, "SELECT * FROM conversas WHERE id = ?", (cid,))
        if d.get("produto_id"):
            produto = um(con, "SELECT * FROM produtos WHERE id = ? AND ativo = 1", (d["produto_id"],))
            texto, foto = (robo.ficha(produto) + (f"\n\n{texto}" if texto else "")), produto["foto"]
        if not texto:
            raise Erro("Escreva uma mensagem.")
        # Quando uma pessoa responde, o robô se cala até ser devolvido.
        con.execute("UPDATE conversas SET modo = 'humano' WHERE id = ?", (cid,))
        mid = banco.guardar_mensagem(con, cid, "humano", texto, foto,
                                     status="enviando" if conv["canal"] == "whatsapp" else "")
    if conv["canal"] == "whatsapp":
        falha = whatsapp.entregar(con, conv, [(mid, texto, foto)])
        if falha:
            raise Erro(falha)


@rota("POST", r"/api/conversas/(\d+)/modo")
def modo(con, p, cid):
    novo = p.json().get("modo")
    if novo not in ("robo", "humano"):
        raise Erro("Modo inválido.")
    con.execute("UPDATE conversas SET modo = ? WHERE id = ?", (novo, cid))


# ---------------------------------------------------------------- ajustes

@rota("GET", r"/api/ajustes")
def ajustes(con, p):
    c = {k: v for k, v in banco.config(con).items() if k in banco.PADROES}
    for s in SECRETOS:          # segredos entram, mas nunca voltam para a tela
        c[s + "_ok"] = bool(c.pop(s))
    return {**c, "exemplo": (banco.PASTA / "MODO-EXEMPLO").exists(), "logo": tem_logo()}


@rota("POST", r"/api/ajustes")
def gravar_ajustes(con, p):
    d = p.json()
    if "wa_versao" in d and not re.fullmatch(r"v\d{1,3}\.\d", str(d["wa_versao"])):
        raise Erro("Versão da API inválida. Exemplo: v24.0")
    if "wa_numero_id" in d and not re.fullmatch(r"\d*", str(d["wa_numero_id"])):
        raise Erro("O ID do número tem só dígitos.")
    if "cor" in d and not re.fullmatch(r"#[0-9a-f]{6}", str(d["cor"])):
        raise Erro("Cor inválida.")
    if "gc_endereco" in d:
        if not gestaoclick.endereco_ok(str(d["gc_endereco"]).strip()):
            raise Erro("O endereço da API precisa começar com https://")
        # Trocar o endereço exige digitar as chaves de novo, para não mandá-las a outro lugar.
        if str(d["gc_endereco"]).strip() != banco.config(con)["gc_endereco"] and not (d.get("gc_token") and d.get("gc_segredo")):
            raise Erro("Ao mudar o endereço, digite as duas chaves de novo.")
    if "wa_limite" in d:
        banco.inteiro(d["wa_limite"], "Limite de mensagens")
    if "meta" in d:         # guardada em centavos
        d["meta"] = banco.centavos(d["meta"])
    with transacao(con):
        for k in banco.PADROES:
            if k in d and not (k in SECRETOS and not d[k]):
                banco.gravar_config(con, k, str(d[k]).strip()[:2000])


@rota("GET", r"/api/gestaoclick/(produtos|clientes|vendas)")
def ler_gestaoclick(con, p, recurso):
    return gestaoclick.ler(banco.config(con), recurso, banco.inteiro(p.busca.get("pagina", 1), "Página", 1))


@rota("POST", r"/api/gestaoclick/desligar")
def desligar_gestaoclick(con, p):
    con.execute("DELETE FROM config WHERE chave IN ('gc_token', 'gc_segredo')")


@rota("GET", r"/api/copia\.zip")
def copia(con, p):
    memoria = io.BytesIO()
    banco.pacote_completo(memoria)
    return "application/zip", memoria.getvalue(), f"copia-distribuidora-{banco.agora()[:10]}.zip"


# ---------------------------------------------------------------- marca

def luz(cor):
    canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canais)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def cores_da_marca(cor):
    """Texto sobre a cor e versão escura da cor, para continuar legível com qualquer marca."""
    sobre = "#ffffff" if 1.05 / (luz(cor) + 0.05) >= 4.5 else "#111111"
    texto = cor
    while 1.05 / (luz(texto) + 0.05) < 5.5:
        texto = "#" + "".join(f"{int(int(texto[i:i + 2], 16) * 0.92):02x}" for i in (1, 3, 5))
    return f":root{{--marca:{cor};--sobre-marca:{sobre};--marca-texto:{texto}}}"


@rota("GET", r"/marca\.css", aberta=True)
def marca_css(con, p):
    return "text/css; charset=utf-8", cores_da_marca(banco.config(con)["cor"]).encode(), None


@rota("GET", r"/logo\.png", aberta=True)
def logo(con, p):
    caminho = banco.PASTA / "logo.png"
    if not caminho.is_file():
        raise Erro("Sem logo.")
    return "image/png", caminho.read_bytes(), None


@rota("POST", r"/api/logo")
def gravar_logo(con, p):
    d = p.json()
    if not d.get("imagem"):
        (banco.PASTA / "logo.png").unlink(missing_ok=True)
        return
    try:
        imagem = base64.b64decode(str(d["imagem"]).split(",")[-1], validate=True)
    except (binascii.Error, ValueError):
        raise Erro("Logo inválida.") from None
    if not imagem.startswith(b"\x89PNG"):
        raise Erro("A logo precisa estar em PNG.")
    (banco.PASTA / "logo.png").write_bytes(imagem)


def tem_logo():
    return (banco.PASTA / "logo.png").is_file()


# ---------------------------------------------------------------- chat do cliente (público)

def conversa_do_visitante(con, token):
    if re.fullmatch(r"[\w-]{43}", str(token or "")):
        return con.execute("SELECT * FROM conversas WHERE canal = 'site' AND chave = ?", (token,)).fetchone()


def para_visitante(con, cid, depois):
    return linhas(con.execute("SELECT id, de, texto, foto, criado FROM mensagens WHERE conversa_id = ? AND id > ? "
                              "ORDER BY id LIMIT 200", (cid, depois)))


@rota("GET", r"/api/loja", aberta=True)
def loja(con, p):
    return {"empresa": banco.config(con)["empresa"], "logo": tem_logo()}


@rota("GET", r"/api/loja/produtos", aberta=True)
def loja_produtos(con, p):
    busca = p.busca.get("busca", "")[:100].strip()
    if busca:
        achados = robo.buscar(con, busca)[0]
    else:
        achados = con.execute("SELECT * FROM produtos WHERE ativo = 1 ORDER BY estoque = 0, categoria, nome").fetchall()
    # Só o que o cliente pode ver: nada de custo nem quantidade exata em estoque.
    publicos = ("id", "nome", "categoria", "marca", "modelos", "qualidade", "preco", "preco_atacado", "qtd_atacado", "foto")
    return [{**{c: a[c] for c in publicos}, "situacao": "zerado" if not a["estoque"] else
             "ultimas" if a["estoque"] <= 3 else "disponivel"} for a in achados[:300]]


@rota("POST", r"/api/loja/pedido", aberta=True)
def loja_pedido(con, p):
    d, itens = p.json(), {}
    nome, fone = str(d.get("nome", "")).strip()[:80], banco.telefone(d.get("telefone"))
    if len(nome) < 2:
        raise Erro("Informe o seu nome ou o da loja.")
    if not re.fullmatch(r"55\d{10,11}", fone):
        raise Erro("Informe o WhatsApp com DDD.")
    for i in (d.get("itens") or [])[:100]:
        pid = banco.inteiro(i.get("id"), "Produto", 1)
        itens[pid] = itens.get(pid, 0) + banco.inteiro(i.get("qtd"), minimo=1)
    with transacao(con):
        for pid, qtd in itens.items():
            a = um(con, "SELECT nome, estoque FROM produtos WHERE id = ? AND ativo = 1", (pid,), "Produto indisponível.")
            if qtd > a["estoque"]:
                raise Erro(f"{a['nome']}: no momento temos {a['estoque']} unidade(s).")
        conv = conversa_do_visitante(con, d.get("token")) or banco.conversa(con, "site", secrets.token_urlsafe(32))
        cliente = banco.achar_ou_criar_cliente(con, nome, fone, "Loja online")
        if con.execute("SELECT count(*) FROM pedidos WHERE cliente_id = ? AND status = 'pendente'",
                       (cliente,)).fetchone()[0] >= 5:
            raise Erro("Você já tem pedidos aguardando confirmação. Fale com a gente pelo chat.")
        con.execute("UPDATE conversas SET cliente_id = ?, nome = ? WHERE id = ?", (cliente, nome, conv["id"]))
        numero = banco.criar_pedido(con, itens, cliente, conv["id"])
        banco.guardar_mensagem(con, conv["id"], "robo", f"Recebemos o pedido {numero}. Vamos conferir o estoque e combinar "
                               "o pagamento e a entrega com você por aqui ou pelo WhatsApp.")
    return {"id": numero, "token": conv["chave"]}


@rota("POST", r"/api/loja/novas", aberta=True)
def loja_novas(con, p):
    d = p.json()
    conv = conversa_do_visitante(con, d.get("token"))
    return para_visitante(con, conv["id"], banco.inteiro(d.get("depois"), "depois")) if conv else []


@rota("POST", r"/api/loja/mensagem", aberta=True)
def loja_mensagem(con, p):
    d = p.json()
    texto = str(d.get("texto", "")).strip()[:500]
    if not texto:
        raise Erro("Escreva uma mensagem.")
    with transacao(con):
        conv = conversa_do_visitante(con, d.get("token")) or banco.conversa(con, "site", secrets.token_urlsafe(32))
        minuto = (datetime.now(banco.BRASILIA) - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
        if con.execute("SELECT count(*) FROM mensagens WHERE conversa_id = ? AND de = 'cliente' AND criado > ?",
                       (conv["id"], minuto)).fetchone()[0] >= 20:
            raise Erro("Muitas mensagens seguidas. Aguarde um minuto.")
        banco.guardar_mensagem(con, conv["id"], "cliente", texto)
        for f in robo.responder(con, conv, texto):
            banco.guardar_mensagem(con, conv["id"], "robo", f["texto"], f["foto"])
    return {"token": conv["chave"], "mensagens": para_visitante(con, conv["id"], banco.inteiro(d.get("depois"), "depois"))}


# ---------------------------------------------------------------- WhatsApp (público, com assinatura)

@rota("GET", r"/webhook", aberta=True)
def verificar_webhook(con, p):
    esperado = banco.config(con)["wa_verificacao"]
    if not esperado or not hmac.compare_digest(p.busca.get("hub.verify_token", "").encode(), esperado.encode()):
        raise SemAcesso
    return "text/plain; charset=utf-8", p.busca.get("hub.challenge", "").encode(), None


@rota("POST", r"/webhook", aberta=True)
def webhook(con, p):
    if not whatsapp.assinatura_ok(banco.config(con)["wa_segredo"], p.corpo, p.env.get("HTTP_X_HUB_SIGNATURE_256")):
        raise SemAcesso
    whatsapp.receber(con, p.json())


# ---------------------------------------------------------------- servidor

def arquivo(p):
    paginas = {"/": "painel.html", "/loja": "loja.html"}
    foto = re.fullmatch(r"/fotos/([0-9a-f]{24}\.jpg)", p.caminho)
    if foto:
        caminho, guardar = banco.PASTA / "fotos" / foto[1], "public, max-age=31536000, immutable"
    else:
        nome = paginas.get(p.caminho) or (re.fullmatch(r"/static/([\w-]+\.(?:css|js|woff2))", p.caminho) or [None, None])[1]
        caminho, guardar = nome and ESTATICOS / nome, "no-cache"
    if not caminho or not caminho.is_file():
        return None
    tipo = mimetypes.types_map.get(caminho.suffix, "application/octet-stream")
    if caminho.suffix == ".woff2":
        tipo = "font/woff2"
    if caminho.suffix == ".js":     # o Windows às vezes registra .js com tipo errado
        tipo = "text/javascript"
    if tipo.startswith("text/"):
        tipo += "; charset=utf-8"
    return tipo, caminho.read_bytes(), guardar


def aplicacao(env, iniciar):
    def devolver(status, tipo, corpo, extras=()):
        iniciar(status, [("Content-Type", tipo), ("Content-Length", str(len(corpo))),
                         ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                         ("Referrer-Policy", "same-origin"),
                         ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; "
                          "style-src 'self' 'unsafe-inline'"), *extras])
        return [corpo]

    def em_json(status, dados, extras=()):
        return devolver(status, "application/json; charset=utf-8", json.dumps(dados, ensure_ascii=False).encode(),
                        [("Cache-Control", "no-store"), *extras])

    con = None
    try:
        p = Pedido(env)
        achado = arquivo(p) if p.metodo == "GET" else None
        if achado:
            return devolver("200 OK", achado[0], achado[1], [("Cache-Control", achado[2])])
        for metodo, padrao, aberta, funcao in ROTAS:
            partes = padrao.fullmatch(p.caminho)
            if not partes or metodo != p.metodo:
                continue
            con = banco.abrir()
            if not aberta and not logado(con, p):
                return em_json("401 Unauthorized", {"erro": "Entre com a senha."})
            r = funcao(con, p, *partes.groups())
            if isinstance(r, tuple):
                extra = [("Content-Disposition", f'attachment; filename="{r[2]}"')] if r[2] else []
                return devolver("200 OK", r[0], r[1], [("Cache-Control", "no-store"), *extra])
            return em_json("200 OK", {"ok": True} if r is None else r, p.cabecalhos)
        return em_json("404 Not Found", {"erro": "Não encontrado."})
    except Erro as e:
        return em_json("400 Bad Request", {"erro": str(e)})
    except SemAcesso:
        return em_json("403 Forbidden", {"erro": "Sem acesso."})
    except Exception:
        traceback.print_exc()
        return em_json("500 Internal Server Error", {"erro": "Erro interno. Tente de novo."})
    finally:
        if con:
            con.close()


def preparar():
    banco.preparar()
    con = banco.abrir()
    if "senha" not in banco.config(con):
        senha = "exemplo123" if (banco.PASTA / "MODO-EXEMPLO").exists() else secrets.token_urlsafe(9)
        banco.gravar_config(con, "senha", embaralhar(senha))
        (banco.PASTA / "senha-inicial.txt").write_text(senha, encoding="utf-8")
    con.close()
    banco.copia_do_dia()


class Servidor(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class SemRegistro(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def main():
    a = argparse.ArgumentParser(description="Sistema da distribuidora")
    a.add_argument("--porta", type=int, default=8000)
    a.add_argument("--rede", action="store_true", help="permite abrir em outros aparelhos da mesma rede")
    a.add_argument("--exemplo", action="store_true", help="abre com dados fictícios, em pasta separada")
    a.add_argument("--sem-navegador", action="store_true")
    o = a.parse_args()
    if o.exemplo:
        banco.PASTA = Path(__file__).parent / "dados-exemplo"
        from exemplo import carregar
        carregar.carregar()
    preparar()
    try:
        servidor = make_server("0.0.0.0" if o.rede else "127.0.0.1", o.porta, aplicacao, Servidor, SemRegistro)
    except OSError:
        sys.exit(f"A porta {o.porta} já está em uso. O sistema talvez já esteja aberto.")
    endereco = f"http://localhost:{o.porta}"
    print(f"\n  Painel da empresa:  {endereco}\n  Loja do cliente:    {endereco}/loja")
    inicial = banco.PASTA / "senha-inicial.txt"
    if inicial.exists():
        print(f"  Senha inicial:      {inicial.read_text(encoding='utf-8')}  (troque em Ajustes)")
    print("\n  Deixe esta janela aberta. Para encerrar, feche-a.\n", flush=True)
    if not o.sem_navegador:
        webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
