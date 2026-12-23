"""Atendente automático: entende o pedido, consulta o estoque e responde com foto e preço."""
import difflib
import json
import re
import unicodedata

import banco
from banco import reais

POR_VEZ = 3  # cada foto conta como uma mensagem no WhatsApp

SINONIMOS = {
    "display": "tela", "frontal": "tela", "lcd": "tela", "visor": "tela", "touch": "tela", "telas": "tela",
    "capas": "capa", "peliculas": "pelicula", "cabos": "cabo", "carregadores": "carregador", "fones": "fone",
    "botoes": "botao", "placas": "placa", "lentes": "lente", "vidros": "vidro", "gavetas": "gaveta",
    "ip": "iphone", "iphones": "iphone", "sam": "samsung", "moto": "motorola", "mi": "xiaomi",
    "bat": "bateria", "baterias": "bateria", "dock": "conector", "conectores": "conector",
    "cameras": "camera", "flat": "flex", "tampas": "tampa", "traseira": "tampa", "promax": "pro max",
    "originais": "original", "incel": "incell",
}
VAZIAS = set("""a o as os um uma uns de do da dos das e em no na nos nas para pra pro por com sem que se eu me voce vc vcs
voces tem teria tens ter preciso precisando quero queria gostaria quanto qual quais custa custo preco valor valores
ta esta sai fica foto fotos manda mandar envia enviar ver veja procuro procurando busco buscando comprar compra
bom boa dia tarde noite ola oi opa amigo amiga por favor pf pfv ai aqui hoje celular aparelho modelo peca pecas
disponivel estoque pronta entrega unidade unidades ainda essa esse desse dessa la meu minha tudo bem""".split())
# "pro" é parte do nome de modelos: só é palavra vazia quando não vem depois de um número.
VARIANTES = {"pro", "max", "plus", "mini", "ultra", "lite", "note", "fe", "play", "power", "edge", "se", "xr", "xs", "x"}
MARCAS = {"iphone", "apple", "samsung", "motorola", "xiaomi", "redmi", "poco", "lg", "nokia", "asus", "realme",
          "huawei", "infinix", "tecno", "oppo", "vivo", "sony", "positivo", "multilaser", "zenfone", "galaxy"}
# Peças que, se pedidas e não cadastradas, nunca podem virar "outra peça do mesmo modelo".
PECAS = set("""tela bateria conector camera flex tampa carcaca aro alto falante autofalante microfone vibra botao placa
lente vidro pelicula capa capinha cabo carregador fone gaveta chip antena sensor biometria digital cola fita chave
ferramenta estacao solda parafuso campainha auricular display power home""".split())
ASSUNTOS = {
    "horario": r"\b(horario|que horas|abre|abrem|fecha|fecham|aberto|funcionamento)\b",
    "endereco": r"\b(endereco|onde fica|onde voces ficam|localizacao|retirar|retirada)\b",
    "entrega": r"\b(entrega|entregam|frete|envio|enviam|motoboy|correios|sedex)\b",
    "pagamento": r"\b(pagamento|pagar|pix|cartao|boleto|parcela|parcelam|parcelar)\b",
    "garantia": r"\b(garantia|troca|trocam|devolucao|defeito)\b",
}


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def palavras(texto):
    t = normalizar(texto)
    t = re.sub(r"\b([a-z]{3,})(\d+)", r"\1 \2", t)          # iphone11 -> iphone 11
    t = re.sub(r"\b(\d+)([a-z]{3,})\b", r"\1 \2", t)        # 12promax -> 12 promax
    t = re.sub(r"\b([asmjgk]) (\d{1,3})\b", r"\1\2", t)     # a 12 -> a12
    return " ".join(SINONIMOS.get(p, p) for p in t.split()).split()


def termos_da_busca(texto):
    saida = []
    for p in palavras(texto):
        if p == "pro" and saida and any(c.isdigit() for c in saida[-1]):
            saida.append(p)
        elif p == "se" and saida and saida[-1] == "iphone":
            saida.append(p)
        elif p not in VAZIAS:
            saida.append(p)
    return saida


def eh_modelo(p):
    return p in VARIANTES or any(c.isdigit() for c in p)


def indice(produto):
    """Uma lista de palavras por modelo compatível, para '11 pro' não casar com '11' + '12 pro'."""
    geral = palavras(f"{produto['nome']} {produto['categoria']} {produto['marca']} {produto['qualidade']}")
    codigo = normalizar(produto["codigo"]).split()
    modelos = [set(palavras(m)) for m in re.split(r"[,;/\n]", produto["modelos"]) if m.strip()]
    if not modelos:
        return [set(geral) | set(codigo)]
    comuns = {p for p in geral if not eh_modelo(p)} | set(codigo)
    return [comuns | m for m in modelos]


def buscar(con, texto):
    """Devolve (produtos, termos). Lista vazia quando não há correspondência segura."""
    termos = termos_da_busca(texto)
    if not termos:
        return [], []
    produtos = con.execute("SELECT * FROM produtos WHERE ativo = 1").fetchall()
    codigo = normalizar(texto)
    exatos = [p for p in produtos if normalizar(p["codigo"]) == codigo]
    if exatos:
        return exatos, termos
    indices = [(p, indice(p)) for p in produtos]
    vocabulario = {w for _, modelos in indices for m in modelos for w in m}
    categorias = {w for p in produtos for w in palavras(p["categoria"])}
    # "2 telas a12": o número antes da peça é quantidade, não modelo.
    if len(termos) > 1 and termos[0].isdigit() and termos[1] in categorias:
        termos = termos[1:]
    limpos = []
    for t in termos:
        if t in vocabulario:
            limpos.append(t)
        elif eh_modelo(t) or t in MARCAS or t in PECAS:
            return [], termos       # pediu algo específico que não existe no cadastro
        else:
            perto = difflib.get_close_matches(t, vocabulario, 1, 0.8) if len(t) > 4 else []
            if perto and not eh_modelo(perto[0]):
                limpos.append(perto[0])
    achados = []
    for p, modelos in indices:
        sobras = [len(m) for m in modelos if limpos and set(limpos) <= m]
        if sobras:
            achados.append((p["estoque"] == 0, min(sobras), p["preco"], p["id"], p))
    achados.sort(key=lambda a: a[:4])
    return [a[4] for a in achados], termos


def fala(texto, foto=""):
    return {"texto": texto, "foto": foto}


def ficha(p, numero=None):
    titulo = f"{numero}) {p['nome']}" if numero else p["nome"]
    if p["qualidade"] and normalizar(p["qualidade"]) not in normalizar(p["nome"]):
        titulo += f" - {p['qualidade']}"
    if p["estoque"] == 0:
        situacao = "Sem estoque no momento"
    elif p["estoque"] <= 3:
        situacao = "Últimas unidades"
    else:
        situacao = "Disponível"
    atacado = f"\nAtacado: {reais(p['preco_atacado'])} a partir de {p['qtd_atacado']} un." if p["preco_atacado"] else ""
    return f"{titulo}\n{reais(p['preco'])}{atacado}\n{situacao}"


def mostrar(con, estado):
    ids, inicio = estado["resultados"], estado["pagina"]
    lote = [con.execute("SELECT * FROM produtos WHERE id = ? AND ativo = 1", (i,)).fetchone()
            for i in ids[inicio:inicio + POR_VEZ]]
    falas = [fala(ficha(p, None if len(ids) == 1 else inicio + n), p["foto"])
             for n, p in enumerate(lote, 1) if p]
    if not falas:
        return [fala("Esses produtos não estão mais disponíveis. Qual peça você procura?")]
    if len(ids) == 1:
        if lote[0]["estoque"]:
            estado["escolhido"] = ids[0]
            fim = "Quantas unidades você quer?"
        else:
            fim = "Anotei o seu interesse. Digite ATENDENTE se quiser saber quando chega."
    else:
        fim = "Digite o número da opção que você quer."
        restam = len(ids) - inicio - POR_VEZ
        if restam > 0:
            fim += f" Há mais {restam}: digite MAIS, ou me diga o modelo exato."
    falas[-1]["texto"] += f"\n\n{fim}"      # junto da foto, para gastar menos mensagens
    return falas


def resumo_carrinho(con, estado):
    linhas, total = [], 0
    for pid, qtd in list(estado.get("carrinho", {}).items()):
        p = con.execute("SELECT * FROM produtos WHERE id = ? AND ativo = 1", (pid,)).fetchone()
        if not p:
            del estado["carrinho"][pid]
            continue
        valor = banco.preco_para(p, qtd) * qtd
        total += valor
        linhas.append(f"{qtd} x {p['nome']} = {reais(valor)}")
    return "\n".join(linhas + [f"Total: {reais(total)}"]) if linhas else ""


def adicionar(con, estado, pid, qtd):
    p = con.execute("SELECT * FROM produtos WHERE id = ? AND ativo = 1", (pid,)).fetchone()
    if not p:
        estado.pop("escolhido", None)
        return [fala("Esse produto não está mais disponível. Qual peça você procura?")]
    carrinho = estado.setdefault("carrinho", {})
    ja = carrinho.get(str(pid), 0)
    if qtd < 1:
        return [fala("Informe uma quantidade a partir de 1.")]
    if qtd + ja > p["estoque"]:
        extra = f" (já há {ja} no seu pedido)" if ja else ""
        return [fala(f"No momento temos {p['estoque']} unidade(s) de {p['nome']}{extra}. Quantas você quer?")]
    carrinho[str(pid)] = ja + qtd
    estado.pop("escolhido", None)
    return [fala(f"Adicionado ao pedido:\n{resumo_carrinho(con, estado)}\n\n"
                 "Digite FINALIZAR para enviar o pedido ou escreva outra peça.")]


def finalizar(con, conv, estado):
    if not resumo_carrinho(con, estado):
        return [fala("Seu pedido está vazio. Qual peça e modelo você procura?")]
    cliente = conv["cliente_id"]
    if not cliente:
        if not estado.get("nome"):
            estado["aguardando"] = "nome"
            return [fala("Para enviar o pedido, qual é o seu nome ou o da sua loja?")]
        estado["aguardando"] = "telefone"
        return [fala("Qual é o seu WhatsApp, com DDD?")]
    return fechar(con, conv, estado, cliente)


def fechar(con, conv, estado, cliente):
    resumo = resumo_carrinho(con, estado)
    if not resumo:
        return [fala("Seu pedido está vazio. Qual peça e modelo você procura?")]
    numero = banco.criar_pedido(con, estado["carrinho"], cliente, conv["id"])
    estado.clear()
    return [fala(f"Pedido {numero} enviado.\n{resumo}\n\nNossa equipe vai conferir o estoque e "
                 "combinar o pagamento e a entrega com você.")]


def chamar_humano(con, conv, texto="Certo. Vou chamar um atendente. Ele responde por aqui."):
    con.execute("UPDATE conversas SET modo = 'humano' WHERE id = ?", (conv["id"],))
    return [fala(texto)]


def responder(con, conv, texto):
    """Processa uma mensagem e devolve as respostas. Usar dentro de transacao()."""
    if conv["modo"] == "humano":
        return []
    estado = json.loads(conv["estado"])
    falas = pensar(con, conv, estado, texto)
    banco.gravar_estado(con, conv["id"], estado)
    return falas


def pensar(con, conv, estado, texto):
    t = normalizar(texto)
    ajustes = banco.config(con)
    if re.search(r"\b(atendente|humano|vendedor|vendedora|falar com (alguem|uma pessoa))\b", t):
        estado.pop("aguardando", None)
        return chamar_humano(con, conv)
    if re.fullmatch(r"(cancelar|cancela|limpar|esvaziar)( (o |meu )?(pedido|carrinho))?", t):
        estado.clear()
        return [fala("Pronto, limpei o pedido em aberto. Para cancelar um pedido já enviado, digite ATENDENTE.")]

    if estado.get("aguardando") == "nome":
        if len(t) < 2:
            return [fala("Não entendi o nome. Pode escrever de novo?")]
        estado["nome"], estado["aguardando"] = texto.strip()[:80], "telefone"
        return [fala("Qual é o seu WhatsApp, com DDD?")]
    if estado.get("aguardando") == "telefone":
        fone = banco.telefone(texto)
        if not re.fullmatch(r"55\d{10,11}", fone):
            return [fala("Esse número parece incompleto. Escreva com DDD, por exemplo: 11 91234-5678.")]
        cliente = banco.achar_ou_criar_cliente(con, estado["nome"], fone, "Chat do site")
        con.execute("UPDATE conversas SET cliente_id = ?, nome = ? WHERE id = ?", (cliente, estado["nome"], conv["id"]))
        return fechar(con, conv, estado, cliente)

    if not t or re.fullmatch(r"(oi+|ola|opa|e ai|bom dia|boa tarde|boa noite|menu|inicio|comecar|tudo bem| )+", t):
        return [fala(f"Olá! Aqui é o atendimento automático da {ajustes['empresa']}.\n"
                     "Escreva a peça e o modelo, por exemplo: tela iPhone 11.\n"
                     "Para falar com uma pessoa, digite ATENDENTE.")]
    if re.fullmatch(r"(quero )?(finalizar|finaliza|fechar|fecha|concluir)( (o |meu )?pedido)?", t):
        return finalizar(con, conv, estado)
    if re.fullmatch(r"(ver )?(o |meu )?(carrinho|pedido)", t):
        resumo = resumo_carrinho(con, estado)
        return [fala(f"{resumo}\n\nDigite FINALIZAR para enviar." if resumo else "Seu pedido está vazio.")]
    if re.fullmatch(r"(muito )?(obrigad[oa]|valeu|ok|certo|beleza|blz|tchau)( (muito )?obrigad[oa])?", t):
        return [fala("Eu que agradeço. Se precisar de outra peça, é só escrever.")]

    resultados = estado.get("resultados", [])
    numero = re.fullmatch(r"(?:quero |me ve |pode ser |opcao |manda )?(?:o |a |as |os )?(?:opcao |numero )?(\d{1,4})"
                          r"(?: x| un| unid| unidades?| pecas?)?", t)
    if numero:
        n = int(numero[1])
        if estado.get("escolhido"):
            return adicionar(con, estado, estado["escolhido"], n)
        if 1 <= n <= len(resultados):
            p = con.execute("SELECT * FROM produtos WHERE id = ? AND ativo = 1", (resultados[n - 1],)).fetchone()
            if p and p["estoque"]:
                estado["escolhido"] = p["id"]
                return [fala(f"{p['nome']}, {reais(p['preco'])} cada. Quantas unidades?")]
            return [fala("Essa opção está sem estoque. Escolha outra ou digite ATENDENTE.")]
    if t in ("mais", "ver mais", "mostrar mais") and resultados:
        if estado["pagina"] + POR_VEZ >= len(resultados):
            return [fala("Essas são todas as opções. Digite o número da que você quer ou escreva outra peça.")]
        estado["pagina"] += POR_VEZ
        return mostrar(con, estado)

    produtos, termos = buscar(con, texto)
    assunto = next((a for a, padrao in ASSUNTOS.items() if re.search(padrao, t)), None)
    if assunto and (not produtos or not any(eh_modelo(x) for x in termos)):
        if ajustes[assunto]:
            return [fala(ajustes[assunto])]
        return chamar_humano(con, conv, "Vou pedir para um atendente responder essa. Ele fala com você por aqui.")

    estado.pop("escolhido", None)
    if not produtos:
        estado.pop("resultados", None)
        if termos:
            con.execute("INSERT INTO procuras (termo, motivo, criado) VALUES (?, 'não encontrado', ?)",
                        (" ".join(termos)[:80], banco.agora()))
        return [fala("Não encontrei essa peça no cadastro. Escreva só a peça e o modelo, um por vez, "
                     "por exemplo: bateria A12. Se preferir, digite ATENDENTE.")]
    if not produtos[0]["estoque"]:
        con.execute("INSERT INTO procuras (termo, motivo, criado) VALUES (?, 'sem estoque', ?)",
                    (produtos[0]["nome"], banco.agora()))
    estado["resultados"], estado["pagina"] = [p["id"] for p in produtos[:30]], 0
    return mostrar(con, estado)
