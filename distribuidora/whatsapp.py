"""Ligação com a API oficial do WhatsApp (Meta Cloud API)."""
import hashlib
import hmac
import json
import urllib.error
import urllib.request
import uuid

import banco
import robo

GRAPH = "https://graph.facebook.com"


def assinatura_ok(segredo, corpo, cabecalho):
    if not segredo:
        return False
    certa = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(certa.encode(), (cabecalho or "").encode("utf-8", "replace"))


def chamar(ajustes, caminho, corpo, tipo):
    pedido = urllib.request.Request(
        f"{GRAPH}/{ajustes['wa_versao']}/{ajustes['wa_numero_id']}/{caminho}", data=corpo, method="POST",
        headers={"Authorization": f"Bearer {ajustes['wa_token']}", "Content-Type": tipo})
    try:
        with urllib.request.urlopen(pedido, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            detalhe = json.load(e)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            detalhe = f"código {e.code}"
        raise banco.Erro(f"WhatsApp recusou o envio: {detalhe}") from None
    except (OSError, ValueError):
        raise banco.Erro("Sem conexão com o WhatsApp.") from None


def subir_foto(ajustes, nome):
    imagem = (banco.PASTA / "fotos" / nome).read_bytes()
    limite = uuid.uuid4().hex
    corpo = (f'--{limite}\r\nContent-Disposition: form-data; name="messaging_product"\r\n\r\nwhatsapp\r\n'
             f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="{nome}"\r\n'
             "Content-Type: image/jpeg\r\n\r\n").encode() + imagem + f"\r\n--{limite}--\r\n".encode()
    return chamar(ajustes, "media", corpo, f"multipart/form-data; boundary={limite}")["id"]


def enviar(ajustes, para, texto, foto=""):
    if not ajustes["wa_token"] or not ajustes["wa_numero_id"]:
        raise banco.Erro("WhatsApp ainda não configurado em Ajustes.")
    msg = {"messaging_product": "whatsapp", "to": para}
    if foto and (banco.PASTA / "fotos" / foto).exists():
        msg |= {"type": "image", "image": {"id": subir_foto(ajustes, foto), "caption": texto[:1024]}}
    else:
        msg |= {"type": "text", "text": {"body": texto[:4096]}}
    return chamar(ajustes, "messages", json.dumps(msg).encode(), "application/json")["messages"][0]["id"]


def enviadas_no_mes(con):
    return con.execute("SELECT count(*) FROM mensagens m JOIN conversas c ON c.id = m.conversa_id "
                       "WHERE c.canal = 'whatsapp' AND m.status = 'enviado' AND m.criado >= ?",
                       (banco.agora()[:7],)).fetchone()[0]


def entregar(con, conv, mensagens):
    """Envia mensagens já gravadas [(id, texto, foto)] e anota o resultado. Fora de transação."""
    ajustes, falha = banco.config(con), None
    for mid, texto, foto in mensagens:
        try:
            enviar(ajustes, conv["chave"], texto, foto)
            situacao = "enviado"
        except (banco.Erro, OSError, KeyError, IndexError) as e:
            falha = str(e) if isinstance(e, banco.Erro) else "Falha ao enviar pelo WhatsApp."
            situacao = f"falhou: {falha}"[:300]
        con.execute("UPDATE mensagens SET status = ? WHERE id = ?", (situacao, mid))
    return falha


def receber(con, dados):
    ajustes = banco.config(con)
    for entrada in dados.get("entry", []):
        for mudanca in entrada.get("changes", []):
            valor = mudanca.get("value", {})
            if valor.get("metadata", {}).get("phone_number_id") != ajustes["wa_numero_id"]:
                continue
            nomes = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in valor.get("contacts", [])}
            for m in valor.get("messages", []):
                if m.get("from") and m.get("id") and m.get("type") != "reaction":
                    tratar(con, m, nomes.get(m["from"], ""))


def tratar(con, m, nome):
    texto = m.get("text", {}).get("body", "").strip()[:1000] if m.get("type") == "text" else ""
    envios = []
    with banco.transacao(con):
        # A Meta reenvia avisos quando demoramos; o id evita responder duas vezes.
        if con.execute("SELECT 1 FROM mensagens WHERE externo_id = ?", (m["id"],)).fetchone():
            return
        conv = banco.conversa(con, "whatsapp", m["from"], nome)
        if not conv["cliente_id"]:
            cliente = banco.achar_ou_criar_cliente(con, nome, m["from"], "WhatsApp")
            con.execute("UPDATE conversas SET cliente_id = ? WHERE id = ?", (cliente, conv["id"]))
            conv = banco.conversa(con, "whatsapp", m["from"])
        banco.guardar_mensagem(con, conv["id"], "cliente", texto or "[mensagem sem texto: áudio, foto ou outro]",
                               externo_id=m["id"])
        limite = int(banco.config(con)["wa_limite"] or 0)
        # O robô manda até POR_VEZ mensagens por resposta; para antes de passar do limite.
        if limite and enviadas_no_mes(con) + robo.POR_VEZ > limite:
            con.execute("UPDATE conversas SET modo = 'humano' WHERE id = ?", (conv["id"],))
            return
        if texto:
            falas = robo.responder(con, conv, texto)
        elif conv["modo"] == "robo":
            falas = [robo.fala("Por enquanto só entendo texto. Escreva a peça e o modelo, por exemplo: "
                               "tela iPhone 11. Para falar com uma pessoa, digite ATENDENTE.")]
        else:
            falas = []
        for f in falas:
            mid = banco.guardar_mensagem(con, conv["id"], "robo", f["texto"], f["foto"], status="enviando")
            envios.append((mid, f["texto"], f["foto"]))
    entregar(con, conv, envios)
