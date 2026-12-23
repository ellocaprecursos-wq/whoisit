"""Rodar com: python3 -m unittest discover -s testes"""
import hashlib
import hmac
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import app  # noqa: E402
import banco  # noqa: E402
import gestaoclick  # noqa: E402
import previsao  # noqa: E402
import robo  # noqa: E402
import whatsapp  # noqa: E402

JPG = "/9j/4AAQSkZJRg=="


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        p = mock.patch.object(banco, "PASTA", Path(pasta.name))
        p.start()
        self.addCleanup(p.stop)
        app.preparar()
        self.con = banco.abrir()
        self.addCleanup(self.con.close)
        self.cookie = ""

    def http(self, metodo, caminho, dados=None, bruto=None, **cab):
        corpo = bruto if bruto is not None else (json.dumps(dados).encode() if dados is not None else b"")
        caminho, _, busca = caminho.partition("?")
        env = {"REQUEST_METHOD": metodo, "PATH_INFO": caminho, "QUERY_STRING": busca, "CONTENT_TYPE": "application/json",
               "CONTENT_LENGTH": str(len(corpo)), "wsgi.input": io.BytesIO(corpo), "wsgi.url_scheme": "http",
               "HTTP_COOKIE": self.cookie, **cab}
        r = {}
        saida = b"".join(app.aplicacao(env, lambda s, h: r.update(status=int(s[:3]), cab=dict(h))))
        try:
            return r["status"], json.loads(saida), r["cab"]
        except ValueError:
            return r["status"], saida, r["cab"]

    def entrar(self):
        senha = (banco.PASTA / "senha-inicial.txt").read_text()
        s, _, cab = self.http("POST", "/api/entrar", {"senha": senha})
        self.assertEqual(s, 200)
        self.cookie = cab["Set-Cookie"].split(";")[0]

    def produto(self, codigo, nome, modelos="", categoria="Tela", estoque=10, preco="100", **d):
        with banco.transacao(self.con):
            return banco.salvar_produto(self.con, {"codigo": codigo, "nome": nome, "modelos": modelos,
                                                   "categoria": categoria, "estoque": estoque, "preco": preco, **d})

    def estoque(self, pid):
        return self.con.execute("SELECT estoque FROM produtos WHERE id = ?", (pid,)).fetchone()[0]


class Estoque(Base):
    def test_valores(self):
        for t, v in {"1.234,56": 123456, "99,90": 9990, "120": 12000, "1.500": 150000, "12.50": 1250, "R$ 10": 1000}.items():
            self.assertEqual(banco.centavos(t), v, t)
        with self.assertRaises(banco.Erro):
            banco.centavos("-5")

    def test_pedido_baixa_e_devolve(self):
        pid = self.produto("A", "Tela A12", "A12", estoque=5)
        cliente = banco.achar_ou_criar_cliente(self.con, "Loja", "11912345678", "x")
        with banco.transacao(self.con):
            n = banco.criar_pedido(self.con, {pid: 3}, cliente)
        self.assertEqual(self.estoque(pid), 5)
        with banco.transacao(self.con):
            banco.confirmar_pedido(self.con, n)
        self.assertEqual(self.estoque(pid), 2)
        self.assertIsNotNone(self.con.execute("SELECT virou_cliente_em FROM clientes").fetchone()[0])
        with self.assertRaises(banco.Erro), banco.transacao(self.con):
            banco.confirmar_pedido(self.con, n)
        with banco.transacao(self.con):
            banco.cancelar_pedido(self.con, n)
        self.assertEqual(self.estoque(pid), 5)

    def test_falta_de_estoque_desfaz_tudo(self):
        a, b = self.produto("A", "Tela A12", estoque=5), self.produto("B", "Tela A13", estoque=1)
        with banco.transacao(self.con):
            n = banco.criar_pedido(self.con, {a: 2, b: 2})
        with self.assertRaises(banco.Erro), banco.transacao(self.con):
            banco.confirmar_pedido(self.con, n)
        self.assertEqual((self.estoque(a), self.estoque(b)), (5, 1))

    def test_atacado(self):
        pid = self.produto("A", "Tela A12", "A12", preco_atacado="80", qtd_atacado="5")
        with banco.transacao(self.con):
            a, b = banco.criar_pedido(self.con, {pid: 4}), banco.criar_pedido(self.con, {pid: 5})
        self.assertEqual([r[0] for r in self.con.execute("SELECT total FROM pedidos WHERE id IN (?,?)", (a, b))], [40000, 40000])
        for ruim in ({"preco_atacado": "80"}, {"qtd_atacado": "5"}, {"preco_atacado": "120", "qtd_atacado": "5"}):
            with self.assertRaises(banco.Erro):
                self.produto("B", "Tela", **ruim)

    def test_banco_antigo_ganha_atacado(self):
        self.con.execute("ALTER TABLE produtos DROP COLUMN preco_atacado")
        banco.preparar()
        self.produto("A", "Tela", preco_atacado="80", qtd_atacado="5")

    def test_mesmo_cliente_sem_nono_digito(self):
        a = banco.achar_ou_criar_cliente(self.con, "Loja", "(11) 91234-5678", "x")
        self.assertEqual(a, banco.achar_ou_criar_cliente(self.con, "Loja", "551112345678", "x"))
        self.assertNotEqual(a, banco.achar_ou_criar_cliente(self.con, "Outra", "21912345678", "x"))


class Robo(Base):
    def setUp(self):
        super().setUp()
        self.t11 = self.produto("T11", "Tela iPhone 11 Incell", "iPhone 11", preco="149", marca="Apple")
        self.t12 = self.produto("T12", "Tela iPhone 12 / 12 Pro", "iPhone 12, iPhone 12 Pro", marca="Apple")
        self.t11pm = self.produto("T11PM", "Tela iPhone 11 Pro Max", "iPhone 11 Pro Max", marca="Apple")
        self.a12 = self.produto("A12", "Tela Samsung A12", "Galaxy A12, Galaxy M12", marca="Samsung")
        self.b12 = self.produto("BA12", "Bateria Samsung A12", "Galaxy A12", "Bateria", marca="Samsung", estoque=0)
        self.g60 = self.produto("BG60", "Bateria Moto G60", "Moto G60", "Bateria", marca="Motorola")

    def ids(self, texto):
        return [p["id"] for p in robo.buscar(self.con, texto)[0]]

    def diz(self, texto, chave="x"):
        with banco.transacao(self.con):
            return robo.responder(self.con, banco.conversa(self.con, "site", chave), texto)

    def test_busca(self):
        casos = {
            "tem tela do iphone 11?": self.t11, "Boa tarde amigo, quanto custa o display do a12 pra hoje": self.a12,
            "iphone11": self.t11, "tela samsung a 12": self.a12, "tela 12 pro": self.t12, "frontal ip 11 promax": self.t11pm,
            "bateria moto g60": self.g60, "batria moto g60": self.g60, "2 telas a12": self.a12, "bg60": self.g60,
            "tela m12": self.a12,
        }
        for texto, esperado in casos.items():
            with self.subTest(texto):
                self.assertEqual(self.ids(texto)[:1], [esperado])

    def test_nao_oferece_modelo_errado(self):
        for texto in ("tela iphone 15", "tela nokia", "tela a13", "bateria iphone 11", "tela 11 pro xs", "conector a12",
                      "carregador", "tela redmi note 10"):
            with self.subTest(texto):
                self.assertEqual(self.ids(texto), [])

    def test_pedido_completo(self):
        r = self.diz("tela a12")
        self.assertIn("R$ 100,00", r[0]["texto"])
        self.assertIn("Quantas", r[0]["texto"])
        self.assertIn("temos 10", self.diz("11")[0]["texto"])
        self.assertIn("Total: R$ 200,00", self.diz("2")[0]["texto"])
        self.assertIn("temos 10", (self.diz("tela a12"), self.diz("9"))[1][0]["texto"])
        self.diz("finalizar")
        self.diz("Loja do Zé")
        self.assertIn("incompleto", self.diz("123")[0]["texto"])
        self.assertIn("Pedido 1 enviado", self.diz("11 91234-5678")[0]["texto"])
        self.assertEqual(self.con.execute("SELECT total, status FROM pedidos").fetchone()[:], (20000, "pendente"))
        self.assertEqual(self.con.execute("SELECT nome, telefone FROM clientes").fetchone()[:], ("Loja do Zé", "5511912345678"))

    def test_lista_e_escolha(self):
        r = self.diz("tela iphone 11")
        self.assertEqual(len(r), 2)
        self.assertTrue(r[0]["texto"].startswith("1) "))
        self.assertIn("Quantas", self.diz("quero o 1")[0]["texto"])

    def test_sem_estoque_e_procura(self):
        self.assertIn("Sem estoque", self.diz("bateria a12")[0]["texto"])
        self.diz("tela iphone 15")
        self.assertEqual([r[0] for r in self.con.execute("SELECT motivo FROM procuras ORDER BY id")],
                         ["sem estoque", "não encontrado"])

    def test_humano_cala_o_robo(self):
        self.assertIn("atendente", self.diz("quero falar com atendente")[0]["texto"])
        self.assertEqual(self.diz("tela a12"), [])
        self.assertIn("atendente", self.diz("qual o prazo de entrega?", "y")[0]["texto"])
        banco.gravar_config(self.con, "garantia", "90 dias.")
        self.assertEqual(self.diz("tem garantia?", "z")[0]["texto"], "90 dias.")


class Http(Base):
    def test_acesso(self):
        for m, c in (("GET", "/api/produtos"), ("GET", "/api/copia.zip"), ("POST", "/api/ajustes"), ("GET", "/api/clientes")):
            self.assertEqual(self.http(m, c, {})[0], 401, c)
        with mock.patch("time.sleep"):
            self.assertEqual(self.http("POST", "/api/entrar", {"senha": "errada"})[0], 400)
        self.entrar()
        self.assertEqual(self.http("GET", "/api/produtos")[0], 200)
        self.assertEqual(self.http("GET", "/static/../app.py")[0], 404)
        self.assertEqual(self.http("GET", "/fotos/../distribuidora.db")[0], 404)
        self.assertEqual(self.http("POST", "/api/ajustes", bruto=b"empresa=x", CONTENT_TYPE="text/plain")[0], 400)

    def test_produto_com_foto_chega_ao_cliente_sem_custo(self):
        self.entrar()
        s, _, _ = self.http("POST", "/api/produtos", {"codigo": "A", "nome": "Tela A12", "modelos": "A12", "preco": "99,90",
                                                      "custo": "61,23", "estoque": "4", "categoria": "Tela", "foto_nova": JPG})
        self.assertEqual(s, 200)
        self.cookie = ""
        s, r, _ = self.http("POST", "/api/loja/mensagem", {"texto": "tela a12"})
        self.assertEqual(self.http("GET", "/fotos/" + r["mensagens"][-1]["foto"])[0], 200)
        self.assertIn("99,90", r["mensagens"][-1]["texto"])
        self.assertNotIn("61,23", json.dumps(r))
        self.assertEqual(self.http("POST", "/api/loja/novas", {"token": "x" * 43})[1], [])

    def test_loja(self):
        pid = self.produto("A", "Tela A12", "A12", estoque=5, custo="61,23")
        self.produto("B", "Bateria A12", "A12", "Bateria", estoque=0)
        s, lista, _ = self.http("GET", "/api/loja/produtos")
        self.assertEqual([x["situacao"] for x in lista], ["disponivel", "zerado"])
        self.assertFalse({"custo", "estoque", "local"} & set(lista[0]))
        self.assertEqual([x["id"] for x in self.http("GET", "/api/loja/produtos?busca=display+a12")[1]], [pid])
        d = {"nome": "Loja", "telefone": "11912345678", "itens": [{"id": pid, "qtd": 2}]}
        self.assertEqual(self.http("POST", "/api/loja/pedido", {**d, "telefone": "123"})[0], 400)
        self.assertEqual(self.http("POST", "/api/loja/pedido", {**d, "itens": []})[0], 400)
        self.assertIn("temos 5", self.http("POST", "/api/loja/pedido", {**d, "itens": [{"id": pid, "qtd": 6}]})[1]["erro"])
        self.assertEqual(self.http("POST", "/api/loja/pedido", d)[1]["id"], 1)
        self.assertEqual(self.estoque(pid), 5)
        for _ in range(4):
            self.http("POST", "/api/loja/pedido", d)
        self.assertEqual(self.http("POST", "/api/loja/pedido", d)[0], 400)

    def test_resumo_e_etapa(self):
        self.entrar()
        self.http("POST", "/api/ajustes", {"meta": "10.000,00"})
        pid = self.produto("A", "Tela A12", "A12")
        self.http("POST", "/api/pedidos", {"itens": [{"produto_id": pid, "qtd": 2}], "confirmar": True})
        r = self.http("GET", "/api/resumo")[1]
        self.assertEqual((r["meta"], r["dias"][-1]["total"], len(r["dias"])), (1000000, 20000, 30))
        self.assertEqual((r["mais_vendidos"][0]["nome"], r["categorias"][0]["nome"]), ("Tela A12", "Tela"))
        cid = self.http("POST", "/api/clientes", {"nome": "Ana"})[1]["id"]
        self.assertEqual(self.http("POST", f"/api/clientes/{cid}/etapa", {"etapa": "proposta"})[0], 200)
        self.assertEqual(self.http("POST", f"/api/clientes/{cid}/etapa", {"etapa": "x"})[0], 400)

    def test_segredos_nao_voltam(self):
        self.entrar()
        self.http("POST", "/api/ajustes", {"wa_token": "SEGREDO1", "wa_segredo": "SEGREDO2"})
        self.http("POST", "/api/ajustes", {"wa_token": "", "empresa": "Nova"})
        r = self.http("GET", "/api/ajustes")[1]
        self.assertNotIn("SEGREDO", json.dumps(r))
        self.assertNotIn("senha", r)
        self.assertTrue(r["wa_token_ok"])
        self.assertEqual(r["empresa"], "Nova")

    def test_marca(self):
        self.entrar()
        self.assertEqual(self.http("POST", "/api/ajustes", {"cor": "#ffd400"})[0], 200)
        self.assertIn(b"--sobre-marca:#111111", self.http("GET", "/marca.css")[1])
        self.assertEqual(self.http("POST", "/api/ajustes", {"cor": "red}body{"})[0], 400)
        self.assertEqual(self.http("GET", "/logo.png")[0], 400)
        self.assertEqual(self.http("POST", "/api/logo", {"imagem": "iVBORw0KGgo="})[0], 200)
        self.assertEqual(self.http("GET", "/logo.png")[0], 200)

    def test_planilha(self):
        self.entrar()
        s, r, _ = self.http("POST", "/api/produtos/importar", {"csv": "Código;Nome;Preço;Estoque\r\nA;Tela;1.099,90;3\r\nB;Flex;10;0\r\n"})
        self.assertEqual((s, r), (200, {"novos": 2, "atualizados": 0}))
        self.http("POST", "/api/produtos/importar", {"csv": "codigo,nome,preco,estoque\nA,Tela nova,50,7\n"})
        p = {x["codigo"]: x for x in self.http("GET", "/api/produtos")[1]}
        self.assertEqual((p["A"]["preco"], p["A"]["estoque"], p["A"]["nome"]), (5000, 7, "Tela nova"))
        s, r, _ = self.http("POST", "/api/produtos/importar", {"csv": "codigo,nome,preco\nC,Ok,5\nD,Ruim,abc\n"})
        self.assertEqual(s, 400)
        self.assertIn("Linha 3", r["erro"])
        self.assertEqual(len(self.http("GET", "/api/produtos")[1]), 2)
        self.assertIn(b"Tela nova", self.http("GET", "/api/produtos.csv")[1])

    def test_senha_copia_e_exclusao(self):
        self.entrar()
        atual = (banco.PASTA / "senha-inicial.txt").read_text()
        self.assertEqual(self.http("POST", "/api/senha", {"atual": atual, "nova": "outrasenha"})[0], 200)
        self.assertTrue(self.http("GET", "/api/copia.zip")[1].startswith(b"PK"))
        self.assertEqual(self.http("GET", "/api/resumo")[0], 200)
        cid = self.http("POST", "/api/clientes", {"nome": "Ana", "etapa": "cliente"})[1]["id"]
        self.assertEqual(self.http("GET", "/api/projecao")[1]["atual"], 1)
        self.assertEqual(self.http("POST", f"/api/clientes/{cid}/excluir", {})[0], 200)
        self.assertEqual(self.http("GET", "/api/clientes")[1], [])


class WhatsApp(Base):
    def setUp(self):
        super().setUp()
        for k, v in {"wa_token": "t", "wa_numero_id": "123", "wa_segredo": "s", "wa_verificacao": "abre"}.items():
            banco.gravar_config(self.con, k, v)
        self.produto("A", "Tela A12", "A12")
        nome = app.guardar_foto(JPG)
        self.con.execute("UPDATE produtos SET foto = ?", (nome,))
        self.chamadas = []

        def falso(ajustes, caminho, corpo, tipo):
            self.chamadas.append((caminho, corpo))
            return {"id": "FOTO"} if caminho == "media" else {"messages": [{"id": "ok"}]}
        p = mock.patch.object(whatsapp, "chamar", falso)
        p.start()
        self.addCleanup(p.stop)

    def chega(self, mid, texto=None, segredo="s"):
        m = {"from": "5511912345678", "id": mid, "type": "text" if texto else "audio"}
        if texto:
            m["text"] = {"body": texto}
        valor = {"metadata": {"phone_number_id": "123"}, "messages": [m],
                 "contacts": [{"wa_id": "5511912345678", "profile": {"name": "Zé"}}]}
        corpo = json.dumps({"entry": [{"changes": [{"value": valor}]}]}).encode()
        ass = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        return self.http("POST", "/webhook", bruto=corpo, HTTP_X_HUB_SIGNATURE_256=ass)[0]

    def test_verificacao(self):
        q = "/webhook?hub.mode=subscribe&hub.challenge=42&hub.verify_token="
        self.assertEqual(self.http("GET", q + "abre")[:2], (200, 42))
        self.assertEqual(self.http("GET", q + "errada")[0], 403)
        self.assertEqual(self.chega("m0", "oi", segredo="falso"), 403)

    def test_foto_e_preco_uma_vez_so(self):
        self.assertEqual(self.chega("m1", "tela a12"), 200)
        self.assertEqual(self.chega("m1", "tela a12"), 200)
        self.assertEqual([c for c, _ in self.chamadas], ["media", "messages"])
        envio = json.loads(self.chamadas[1][1])
        self.assertEqual(envio["image"]["id"], "FOTO")
        self.assertIn("R$ 100,00", envio["image"]["caption"])
        self.assertEqual(self.con.execute("SELECT nome, etapa FROM clientes").fetchone()[:], ("Zé", "novo"))
        self.assertEqual(whatsapp.enviadas_no_mes(self.con), 1)

    def test_limite_para_o_robo(self):
        banco.gravar_config(self.con, "wa_limite", "3")
        self.chega("m1", "oi")
        self.chega("m2", "tela a12")
        self.assertEqual(len(self.chamadas), 1)
        self.assertEqual(self.con.execute("SELECT modo FROM conversas").fetchone()[0], "humano")

    def test_audio_e_falha(self):
        self.chega("m1")
        self.assertIn(b"texto", self.chamadas[0][1])
        self.entrar()
        with mock.patch.object(whatsapp, "chamar", side_effect=banco.Erro("fora da janela")):
            s, r, _ = self.http("POST", "/api/conversas/1/responder", {"texto": "olá"})
        self.assertEqual((s, r["erro"]), (400, "fora da janela"))
        self.assertIn("falhou", self.con.execute("SELECT status FROM mensagens ORDER BY id DESC").fetchone()[0])


class GestaoClick(Base):
    def setUp(self):
        super().setUp()
        self.entrar()
        self.urls, self.resposta = [], {}
        gestaoclick.ultima[0] = -9

        def falso(url, cab):
            self.urls.append((url, cab))
            if isinstance(self.resposta, Exception):
                raise self.resposta
            return json.dumps(self.resposta).encode()
        p = mock.patch.object(gestaoclick, "buscar_url", falso)
        p.start()
        self.addCleanup(p.stop)

    def ligar(self):
        return self.http("POST", "/api/ajustes", {"gc_token": "AAA", "gc_segredo": "BBB"})[0]

    def test_le_sem_gravar(self):
        self.assertEqual(self.http("GET", "/api/gestaoclick/produtos")[0], 400)
        self.assertEqual(self.urls, [])
        self.ligar()
        self.resposta = {"meta": {"total_registros": 150, "total_paginas": 2}, "data": [
            {"nome": "Tela A12", "codigo_interno": "T1", "valor_venda": "99.90", "valor_custo": "60", "estoque": "7", "fotos": ["u"]},
            {"Produto": {"nome": "Flex", "estoque": None}}]}
        antes = "".join(self.con.iterdump())
        s, r, _ = self.http("GET", "/api/gestaoclick/produtos")
        self.assertEqual(s, 200)
        self.assertEqual((r["itens"][0]["preco"], r["itens"][0]["estoque"], r["itens"][0]["fotos"]), (99.9, 7, 1))
        self.assertEqual((r["itens"][1]["nome"], r["itens"][1]["estoque"]), ("Flex", None))
        self.assertEqual((r["total"], r["tem_mais"]), (150, True))
        self.assertEqual("".join(self.con.iterdump()), antes)
        self.assertEqual(self.urls[0][0], "https://api.gestaoclick.com/produtos?pagina=1")
        self.assertEqual(self.urls[0][1]["secret-access-token"], "BBB")

    def test_so_get_e_sem_desvio(self):
        for metodo, caminho in (("POST", "produtos"), ("GET", "usuarios"), ("DELETE", "produtos")):
            self.assertEqual(self.http(metodo, f"/api/gestaoclick/{caminho}", {})[0], 404)
        self.assertIsNone(gestaoclick.SemDesvio().redirect_request(None, None, 302, "", {}, "https://outro.com"))

    def test_erros_e_formatos(self):
        self.ligar()
        for codigo, trecho in ((401, "chaves"), (402, "contratada"), (429, "Limite"), (500, "500")):
            self.resposta = gestaoclick.urllib.error.HTTPError("u", codigo, "x", {}, None)
            self.assertIn(trecho, self.http("GET", "/api/gestaoclick/vendas")[1]["erro"])
        self.resposta = ["estranho"]
        self.assertEqual(self.http("GET", "/api/gestaoclick/clientes")[0], 400)
        self.resposta = {"data": [{"nome": "Ana", "enderecos": [{"endereco": {"nome_cidade": "Osasco"}}]}, {"nome": "B", "enderecos": [None]}]}
        self.assertEqual([i["cidade"] for i in self.http("GET", "/api/gestaoclick/clientes")[1]["itens"]], ["Osasco", ""])

    def test_chaves_protegidas(self):
        self.ligar()
        self.assertNotIn("AAA", json.dumps(self.http("GET", "/api/ajustes")[1]))
        self.assertEqual(self.http("POST", "/api/ajustes", {"gc_endereco": "http://api.gestaoclick.com"})[0], 400)
        self.assertEqual(self.http("POST", "/api/ajustes", {"gc_endereco": "https://outro.com"})[0], 400)
        self.http("POST", "/api/gestaoclick/desligar", {})
        self.assertFalse(self.http("GET", "/api/ajustes")[1]["gc_token_ok"])


class Projecao(Base):
    def test_reta(self):
        self.assertIsNone(previsao.reta([1, 2]))
        self.assertEqual([x["esperado"] for x in previsao.reta([1, 2, 3, 4])], [5, 6, 7])
        self.assertEqual(previsao.reta([6, 3, 0])[2]["esperado"], 0)
        self.assertEqual(previsao.somar_mes("2026-12", 1), "2027-01")

    def test_mes_vazio_conta_zero(self):
        for d in ("2026-01-10", "2026-01-20", "2026-03-05"):
            self.con.execute("INSERT INTO clientes (nome, etapa, virou_cliente_em, criado) VALUES ('x','cliente',?,?)", (d, d))
        r = previsao.projetar(self.con, "2026-04")
        self.assertEqual([h["novos"] for h in r["historico"]], [2, 0, 1])
        self.assertEqual(r["projecao"][0]["mes"], "2026-04")


if __name__ == "__main__":
    unittest.main()
