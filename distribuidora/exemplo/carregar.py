"""Dados fictícios para conhecer o sistema. Ficam em dados-exemplo/, separados dos dados reais."""
import json
import random
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import banco
import robo

# código, nome, categoria, marca, modelos, qualidade, custo, preço, estoque, mínimo, imagem
PRODUTOS = [
    ("TL-IP11-IN", "Tela iPhone 11 Incell", "Tela", "Apple", "iPhone 11", "Incell", "95", "149", 60, 8, "tl-ip11-in"),
    ("TL-IP11-OR", "Tela iPhone 11 Original", "Tela", "Apple", "iPhone 11", "Retirada", "260", "349", 34, 2, "tl-ip11-or"),
    ("TL-IP12P", "Tela iPhone 12 / 12 Pro OLED", "Tela", "Apple", "iPhone 12, iPhone 12 Pro", "OLED", "310", "429", 34, 3, "tl-ip12p"),
    ("TL-A12", "Tela Samsung A12 com aro", "Tela", "Samsung", "Galaxy A12, Galaxy M12", "Incell", "62", "99,90", 70, 10, "tl-a12"),
    ("TL-RN10", "Tela Redmi Note 10 OLED", "Tela", "Xiaomi", "Redmi Note 10, Redmi Note 10S", "OLED", "120", "189", 20, 3, "tl-rn10"),
    ("BT-IP11", "Bateria iPhone 11", "Bateria", "Apple", "iPhone 11", "Premium", "48", "89", 45, 6, "bt-ip11"),
    ("BT-A12", "Bateria Samsung A12", "Bateria", "Samsung", "Galaxy A12, Galaxy A13, Galaxy A21s", "Original", "28", "54,90", 40, 8, "bt-a12"),
    ("BT-G60", "Bateria Moto G60", "Bateria", "Motorola", "Moto G60, Moto G60S", "Premium", "35", "69", 36, 4, "bt-g60"),
    ("CN-A12", "Placa conector de carga Samsung A12", "Conector", "Samsung", "Galaxy A12", "Original", "12", "29,90", 50, 10, "cn-a12"),
    ("CN-G60", "Placa conector de carga Moto G60", "Conector", "Motorola", "Moto G60", "Premium", "14", "32", 22, 5, "cn-g60"),
    ("CM-IP11", "Câmera traseira iPhone 11", "Câmera", "Apple", "iPhone 11", "Original", "110", "179", 0, 2, "cm-ip11"),
    ("TP-IP12", "Tampa traseira iPhone 12", "Tampa", "Apple", "iPhone 12", "Premium", "38", "75", 25, 5, "tp-ip12"),
]

ATACADO = {"TL-IP11-IN": {"preco_atacado": "132", "qtd_atacado": 5}, "TL-A12": {"preco_atacado": "86,90", "qtd_atacado": 10},
           "BT-IP11": {"preco_atacado": "76", "qtd_atacado": 5}, "BT-A12": {"preco_atacado": "46", "qtd_atacado": 10},
           "CN-A12": {"preco_atacado": "23,90", "qtd_atacado": 10}}


def carregar():
    if (banco.PASTA / "MODO-EXEMPLO").exists():
        return
    banco.preparar()
    sorte, con, hoje = random.Random(7), banco.abrir(), datetime.now(banco.BRASILIA)
    with banco.transacao(con):
        for k, v in {"horario": "Atendemos de segunda a sexta, das 9h às 18h.",
                     "entrega": "Entregamos por motoboy na região. O valor depende do bairro.",
                     "meta": "900000", "pagamento": "Aceitamos Pix, cartão e boleto para clientes com cadastro."}.items():
            banco.gravar_config(con, k, v)
        ids = []
        for i, (*dados, imagem) in enumerate(PRODUTOS, 1):
            campos = ("codigo", "nome", "categoria", "marca", "modelos", "qualidade", "custo", "preco", "estoque", "minimo")
            pid = banco.salvar_produto(con, {**dict(zip(campos, dados)), **ATACADO.get(dados[0], {}), "local": f"Prateleira {(i - 1) // 4 + 1}"})
            nome = f"{i:024x}.jpg"
            shutil.copy(Path(__file__).parent / f"{imagem}.jpg", banco.PASTA / "fotos" / nome)
            con.execute("UPDATE produtos SET foto = ? WHERE id = ?", (nome, pid))
            ids.append(pid)
        vendaveis, n = [i for i, p in zip(ids, PRODUTOS) if p[8]], 0
        cidades, origens = ["São Paulo", "Osasco", "Guarulhos", "Campinas"], ["Instagram", "Indicação", "WhatsApp", "Visita"]

        def contato(etapa, dias, virou=None):
            nonlocal n
            n += 1
            quando = (hoje - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M:%S")
            return con.execute(
                "INSERT INTO clientes (nome, telefone, cidade, tipo, origem, etapa, virou_cliente_em, criado) "
                "VALUES (?,?,?,?,?,?,?,?)", (f"Assistência Exemplo {n:02d}", f"55119000{n:05d}", sorte.choice(cidades),
                                             "Assistência técnica", sorte.choice(origens), etapa, virou, quando)).lastrowid

        for meses, quantos in zip(range(7, -1, -1), (2, 3, 3, 5, 4, 6, 7, 3)):
            for _ in range(quantos):
                base = hoje.replace(day=1) - timedelta(days=30.4 * meses)
                dia = base + timedelta(days=sorte.randint(0, 24) if meses else 0)
                virou = min(dia, hoje)
                cliente = contato("cliente", (hoje - virou).days, virou.strftime("%Y-%m-%d %H:%M:%S"))
                for repeticao in range(sorte.randint(1, 3)):
                    data = min(hoje, virou + timedelta(days=repeticao * 21)).strftime("%Y-%m-%d %H:%M:%S")
                    itens = {pid: sorte.randint(1, 3) for pid in sorte.sample(vendaveis, 2)}
                    pedido = banco.criar_pedido(con, itens, cliente)
                    try:
                        con.execute("SAVEPOINT venda")
                        banco.confirmar_pedido(con, pedido)
                    except banco.Erro:
                        con.execute("ROLLBACK TO venda")
                        con.execute("DELETE FROM pedidos WHERE id = ?", (pedido,))
                    con.execute("RELEASE venda")
                    con.execute("UPDATE pedidos SET criado = ?, confirmado_em = ? WHERE id = ?", (data, data, pedido))
        for etapa, quantos in (("novo", 4), ("contato", 3), ("proposta", 3), ("perdido", 12)):
            for i in range(quantos):
                c = contato(etapa, sorte.randint(1, 20))
                if etapa == "proposta":
                    con.execute("UPDATE clientes SET proximo_contato = ? WHERE id = ?", (hoje.strftime("%Y-%m-%d"), c))
        for textos in (["oi", "tem tela do iphone 11?", "1", "2", "finalizar"], ["camera iphone 11"],
                       ["bateria a12", "vocês dão garantia?"], ["tela iphone 15"]):
            cliente = contato("novo", 0)
            conv = banco.conversa(con, "site", f"exemplo-{cliente}")
            con.execute("UPDATE conversas SET cliente_id = ? WHERE id = ?", (cliente, conv["id"]))
            for texto in textos:
                conv = banco.conversa(con, "site", f"exemplo-{cliente}")
                banco.guardar_mensagem(con, conv["id"], "cliente", texto)
                for f in robo.responder(con, conv, texto):
                    banco.guardar_mensagem(con, conv["id"], "robo", f["texto"], f["foto"])
    con.close()
    (banco.PASTA / "MODO-EXEMPLO").write_text(json.dumps({"aviso": "dados fictícios"}), encoding="utf-8")
