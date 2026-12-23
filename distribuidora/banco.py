"""Banco de dados (SQLite) e regras de estoque, pedidos e clientes."""
import json
import os
import re
import sqlite3
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

BRASILIA = timezone(timedelta(hours=-3))
PASTA = Path(os.environ.get("DISTRIBUIDORA_DADOS") or Path(__file__).parent / "dados")
ETAPAS = ("novo", "contato", "proposta", "cliente", "perdido")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessoes (token TEXT PRIMARY KEY, expira TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS produtos (
  id INTEGER PRIMARY KEY, codigo TEXT NOT NULL UNIQUE COLLATE NOCASE, nome TEXT NOT NULL,
  categoria TEXT NOT NULL DEFAULT '', marca TEXT NOT NULL DEFAULT '',
  modelos TEXT NOT NULL DEFAULT '', qualidade TEXT NOT NULL DEFAULT '',
  custo INTEGER NOT NULL DEFAULT 0 CHECK (custo >= 0),
  preco INTEGER NOT NULL CHECK (preco >= 0),
  preco_atacado INTEGER NOT NULL DEFAULT 0, qtd_atacado INTEGER NOT NULL DEFAULT 0,
  estoque INTEGER NOT NULL DEFAULT 0 CHECK (estoque >= 0),
  minimo INTEGER NOT NULL DEFAULT 0, local TEXT NOT NULL DEFAULT '',
  foto TEXT NOT NULL DEFAULT '', ativo INTEGER NOT NULL DEFAULT 1, criado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS movimentos (
  id INTEGER PRIMARY KEY, produto_id INTEGER NOT NULL REFERENCES produtos(id),
  tipo TEXT NOT NULL, qtd INTEGER NOT NULL, saldo INTEGER NOT NULL,
  motivo TEXT NOT NULL DEFAULT '', criado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clientes (
  id INTEGER PRIMARY KEY, nome TEXT NOT NULL, telefone TEXT NOT NULL DEFAULT '',
  cidade TEXT NOT NULL DEFAULT '', tipo TEXT NOT NULL DEFAULT '',
  origem TEXT NOT NULL DEFAULT '', etapa TEXT NOT NULL DEFAULT 'novo',
  proximo_contato TEXT NOT NULL DEFAULT '', notas TEXT NOT NULL DEFAULT '',
  virou_cliente_em TEXT, criado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversas (
  id INTEGER PRIMARY KEY, canal TEXT NOT NULL, chave TEXT NOT NULL,
  cliente_id INTEGER REFERENCES clientes(id) ON DELETE SET NULL,
  nome TEXT NOT NULL DEFAULT '', modo TEXT NOT NULL DEFAULT 'robo',
  estado TEXT NOT NULL DEFAULT '{}', nao_lidas INTEGER NOT NULL DEFAULT 0,
  atualizado TEXT NOT NULL, UNIQUE (canal, chave));
CREATE TABLE IF NOT EXISTS mensagens (
  id INTEGER PRIMARY KEY, conversa_id INTEGER NOT NULL REFERENCES conversas(id) ON DELETE CASCADE,
  de TEXT NOT NULL, texto TEXT NOT NULL, foto TEXT NOT NULL DEFAULT '',
  externo_id TEXT UNIQUE, status TEXT NOT NULL DEFAULT '', criado TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS mensagens_conversa ON mensagens (conversa_id, id);
CREATE TABLE IF NOT EXISTS pedidos (
  id INTEGER PRIMARY KEY, cliente_id INTEGER REFERENCES clientes(id) ON DELETE SET NULL,
  conversa_id INTEGER REFERENCES conversas(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pendente', total INTEGER NOT NULL,
  criado TEXT NOT NULL, confirmado_em TEXT);
CREATE TABLE IF NOT EXISTS itens (
  id INTEGER PRIMARY KEY, pedido_id INTEGER NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
  produto_id INTEGER NOT NULL REFERENCES produtos(id), nome TEXT NOT NULL,
  qtd INTEGER NOT NULL CHECK (qtd > 0), preco INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS procuras (
  id INTEGER PRIMARY KEY, termo TEXT NOT NULL, motivo TEXT NOT NULL, criado TEXT NOT NULL);
"""

PADROES = {
    "empresa": "Fortte Distribuidora", "cor": "#1537c4", "meta": "0", "horario": "", "endereco": "", "entrega": "",
    "pagamento": "", "garantia": "", "wa_token": "", "wa_numero_id": "",
    "wa_verificacao": "", "wa_segredo": "", "wa_versao": "v24.0", "wa_limite": "1000",
    "gc_endereco": "https://api.gestaoclick.com", "gc_token": "", "gc_segredo": "",
}


class Erro(Exception):
    """Erro com mensagem que pode ser mostrada para a pessoa."""


def agora():
    return datetime.now(BRASILIA).strftime("%Y-%m-%d %H:%M:%S")


def dias_atras(n):
    return (datetime.now(BRASILIA) - timedelta(days=n)).strftime("%Y-%m-%d %H:%M:%S")


def abrir():
    con = sqlite3.connect(PASTA / "distribuidora.db", timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


@contextmanager
def transacao(con):
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def preparar():
    (PASTA / "fotos").mkdir(parents=True, exist_ok=True)
    con = abrir()
    con.executescript(ESQUEMA)
    colunas = {r["name"] for r in con.execute("PRAGMA table_info(produtos)")}
    for nova in ("preco_atacado", "qtd_atacado"):       # bancos criados antes do preço de atacado
        if nova not in colunas:
            con.execute(f"ALTER TABLE produtos ADD COLUMN {nova} INTEGER NOT NULL DEFAULT 0")
    con.close()


def copia_do_dia():
    """Guarda uma cópia do banco por dia, mantendo as 7 últimas."""
    pasta = PASTA / "copias"
    pasta.mkdir(exist_ok=True)
    destino = pasta / f"distribuidora-{agora()[:10]}.db"
    if not destino.exists():
        copiar_banco(destino)
    for antiga in sorted(pasta.glob("distribuidora-*.db"))[:-7]:
        antiga.unlink()


def copiar_banco(destino):
    origem, copia = abrir(), sqlite3.connect(destino)
    try:
        origem.backup(copia)
    finally:
        copia.close()
        origem.close()


def pacote_completo(destino_zip):
    temporario = PASTA / f"copia-{os.getpid()}-{os.urandom(4).hex()}.db"
    try:
        copiar_banco(temporario)
        with zipfile.ZipFile(destino_zip, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(temporario, "distribuidora.db")
            for foto in (PASTA / "fotos").iterdir():
                z.write(foto, f"fotos/{foto.name}")
            if (PASTA / "logo.png").exists():
                z.write(PASTA / "logo.png", "logo.png")
    finally:
        temporario.unlink(missing_ok=True)


def config(con):
    return {**PADROES, **{r["chave"]: r["valor"] for r in con.execute("SELECT * FROM config")}}


def gravar_config(con, chave, valor):
    con.execute("INSERT INTO config VALUES (?, ?) ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                (chave, str(valor)))


def linhas(cursor):
    return [dict(r) for r in cursor]


def um(con, sql, args=(), erro="Registro não encontrado."):
    linha = con.execute(sql, args).fetchone()
    if linha is None:
        raise Erro(erro)
    return linha


def reais(centavos):
    return "R$ " + f"{centavos / 100:,.2f}".translate(str.maketrans(",.", ".,"))


def centavos(valor):
    """Aceita 1.234,56 / 1234,56 / 1234.56 / R$ 10."""
    texto = re.sub(r"[R$\s]", "", str(valor if valor is not None else ""))
    if not texto:
        return 0
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", texto):
        texto = texto.replace(".", "")
    if not re.fullmatch(r"\d{1,9}(\.\d+)?", texto):
        raise Erro(f"Valor inválido: {valor}")
    return round(float(texto) * 100)


def inteiro(valor, nome="Quantidade", minimo=0):
    texto = str(valor if valor not in (None, "") else 0).strip()
    if not re.fullmatch(r"-?\d{1,7}", texto) or int(texto) < minimo:
        raise Erro(f"{nome}: informe um número inteiro a partir de {minimo}.")
    return int(texto)


def telefone(valor):
    """Só os dígitos, com 55 na frente quando for número brasileiro."""
    d = re.sub(r"\D", "", str(valor or ""))
    return "55" + d if len(d) in (10, 11) else d


def preco_para(produto, qtd):
    """Preço unitário conforme a quantidade: atacado quando atinge o mínimo cadastrado."""
    tem = produto["preco_atacado"] and produto["qtd_atacado"] and qtd >= produto["qtd_atacado"]
    return produto["preco_atacado"] if tem else produto["preco"]


# ---------------------------------------------------------------- estoque

def movimentar(con, produto_id, tipo, qtd, motivo=""):
    """entrada soma, saida subtrai, ajuste define o saldo contado. Usar dentro de transacao()."""
    p = um(con, "SELECT nome, estoque FROM produtos WHERE id = ?", (produto_id,), "Produto não encontrado.")
    saldo = {"entrada": p["estoque"] + qtd, "saida": p["estoque"] - qtd, "ajuste": qtd}.get(tipo)
    if saldo is None:
        raise Erro("Tipo de movimento inválido.")
    if saldo < 0:
        raise Erro(f"Estoque insuficiente de {p['nome']}: há {p['estoque']} e foram pedidas {qtd}.")
    con.execute("UPDATE produtos SET estoque = ? WHERE id = ?", (saldo, produto_id))
    con.execute("INSERT INTO movimentos (produto_id, tipo, qtd, saldo, motivo, criado) VALUES (?,?,?,?,?,?)",
                (produto_id, tipo, qtd, saldo, motivo, agora()))


def salvar_produto(con, d, produto_id=None):
    codigo, nome = str(d.get("codigo", "")).strip(), str(d.get("nome", "")).strip()
    if not codigo or not nome:
        raise Erro("Código e nome são obrigatórios.")
    preco = centavos(d.get("preco"))
    if preco <= 0:
        raise Erro("Informe o preço de venda.")
    atacado, a_partir = centavos(d.get("preco_atacado")), inteiro(d.get("qtd_atacado"), "Quantidade do atacado")
    if bool(atacado) != bool(a_partir) or atacado > preco or a_partir == 1:
        raise Erro("Atacado: informe o preço (menor que o normal) e a quantidade mínima (2 ou mais), ou deixe os dois vazios.")
    valores = [codigo, nome] + [str(d.get(c) or "").strip() for c in
                                ("categoria", "marca", "modelos", "qualidade", "local")]
    valores += [centavos(d.get("custo")), preco, inteiro(d.get("minimo"), "Estoque mínimo"), atacado, a_partir]
    try:
        if produto_id:
            con.execute("UPDATE produtos SET codigo=?, nome=?, categoria=?, marca=?, modelos=?, qualidade=?, "
                        "local=?, custo=?, preco=?, minimo=?, preco_atacado=?, qtd_atacado=?, ativo=1 WHERE id=?", (*valores, produto_id))
        else:
            produto_id = con.execute(
                "INSERT INTO produtos (codigo, nome, categoria, marca, modelos, qualidade, local, custo, preco, "
                "minimo, preco_atacado, qtd_atacado, criado) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (*valores, agora())).lastrowid
            inicial = inteiro(d.get("estoque"), "Estoque")
            if inicial:
                movimentar(con, produto_id, "entrada", inicial, "Estoque inicial")
    except sqlite3.IntegrityError:
        raise Erro(f"Já existe um produto com o código {codigo} (pode estar entre os excluídos).") from None
    return produto_id


# ---------------------------------------------------------------- clientes e pedidos

def mudar_etapa(con, cliente_id, etapa):
    if etapa not in ETAPAS:
        raise Erro("Etapa inválida.")
    con.execute("UPDATE clientes SET etapa = ?, virou_cliente_em = CASE WHEN ? = 'cliente' "
                "THEN COALESCE(virou_cliente_em, ?) ELSE virou_cliente_em END WHERE id = ?",
                (etapa, etapa, agora(), cliente_id))


def achar_ou_criar_cliente(con, nome, fone, origem):
    fone = telefone(fone)
    # Compara DDD + 8 finais: o WhatsApp às vezes informa o celular sem o nono dígito.
    achado = con.execute("SELECT id FROM clientes WHERE telefone <> '' AND (telefone = ? OR (length(?) >= 12 AND "
                         "substr(telefone, 1, 4) = substr(?, 1, 4) AND substr(telefone, -8) = substr(?, -8)))",
                         (fone,) * 4).fetchone()
    if achado:
        return achado["id"]
    return con.execute("INSERT INTO clientes (nome, telefone, origem, criado) VALUES (?,?,?,?)",
                       (nome or fone, fone, origem, agora())).lastrowid


def criar_pedido(con, itens, cliente_id=None, conversa_id=None):
    """itens: {produto_id: qtd}. O preço é sempre o do cadastro."""
    if not itens:
        raise Erro("O pedido está vazio.")
    prontos = []
    for pid, qtd in itens.items():
        p = um(con, "SELECT * FROM produtos WHERE id = ? AND ativo = 1", (int(pid),), "Produto indisponível.")
        qtd = inteiro(qtd, minimo=1)
        prontos.append((p["id"], p["nome"], qtd, preco_para(p, qtd)))
    total = sum(q * preco for _, _, q, preco in prontos)
    pedido = con.execute("INSERT INTO pedidos (cliente_id, conversa_id, total, criado) VALUES (?,?,?,?)",
                         (cliente_id, conversa_id, total, agora())).lastrowid
    con.executemany("INSERT INTO itens (pedido_id, produto_id, nome, qtd, preco) VALUES (?,?,?,?,?)",
                    [(pedido, *i) for i in prontos])
    return pedido


def confirmar_pedido(con, pedido_id):
    p = um(con, "SELECT * FROM pedidos WHERE id = ?", (pedido_id,))
    if p["status"] != "pendente":
        raise Erro("Só pedidos pendentes podem ser confirmados.")
    for i in con.execute("SELECT * FROM itens WHERE pedido_id = ?", (pedido_id,)).fetchall():
        movimentar(con, i["produto_id"], "saida", i["qtd"], f"Pedido {pedido_id}")
    con.execute("UPDATE pedidos SET status = 'confirmado', confirmado_em = ? WHERE id = ?", (agora(), pedido_id))
    if p["cliente_id"]:
        mudar_etapa(con, p["cliente_id"], "cliente")


def cancelar_pedido(con, pedido_id):
    p = um(con, "SELECT * FROM pedidos WHERE id = ?", (pedido_id,))
    if p["status"] == "cancelado":
        raise Erro("Este pedido já está cancelado.")
    if p["status"] == "confirmado":
        for i in con.execute("SELECT * FROM itens WHERE pedido_id = ?", (pedido_id,)).fetchall():
            movimentar(con, i["produto_id"], "entrada", i["qtd"], f"Cancelamento do pedido {pedido_id}")
    con.execute("UPDATE pedidos SET status = 'cancelado' WHERE id = ?", (pedido_id,))


# ---------------------------------------------------------------- conversas

def conversa(con, canal, chave, nome=""):
    con.execute("INSERT OR IGNORE INTO conversas (canal, chave, nome, atualizado) VALUES (?,?,?,?)",
                (canal, chave, nome, agora()))
    return um(con, "SELECT * FROM conversas WHERE canal = ? AND chave = ?", (canal, chave))


def guardar_mensagem(con, conversa_id, de, texto, foto="", externo_id=None, status=""):
    mid = con.execute("INSERT INTO mensagens (conversa_id, de, texto, foto, externo_id, status, criado) "
                      "VALUES (?,?,?,?,?,?,?)",
                      (conversa_id, de, texto, foto, externo_id, status, agora())).lastrowid
    con.execute("UPDATE conversas SET atualizado = ?, nao_lidas = nao_lidas + ? WHERE id = ?",
                (agora(), int(de == "cliente"), conversa_id))
    return mid


def gravar_estado(con, conversa_id, estado):
    con.execute("UPDATE conversas SET estado = ? WHERE id = ?", (json.dumps(estado), conversa_id))
