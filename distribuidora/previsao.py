"""Projeção de novos clientes a partir do histórico e do funil."""
from datetime import datetime

from banco import BRASILIA


def somar_mes(mes, n):
    ano, m = map(int, mes.split("-"))
    total = ano * 12 + m - 1 + n
    return f"{total // 12}-{total % 12 + 1:02d}"


def reta(valores, frente=3):
    """Tendência em linha reta dos últimos 6 meses fechados, com margem pelo erro histórico."""
    if len(valores) < 3:
        return None
    v = valores[-6:]
    n = len(v)
    mx, my = (n - 1) / 2, sum(v) / n
    inclinacao = sum((x - mx) * (y - my) for x, y in enumerate(v)) / sum((x - mx) ** 2 for x in range(n))
    margem = (sum((y - (my + inclinacao * (x - mx))) ** 2 for x, y in enumerate(v)) / max(n - 2, 1)) ** 0.5
    saida = []
    for i in range(frente):
        c = max(0, my + inclinacao * (n + i - mx))
        saida.append({"esperado": round(c), "minimo": max(0, round(c - margem)), "maximo": round(c + margem)})
    return saida


def projetar(con, hoje=None):
    atual = hoje or datetime.now(BRASILIA).strftime("%Y-%m")
    por_mes = dict(con.execute("SELECT substr(virou_cliente_em, 1, 7), count(*) FROM clientes "
                               "WHERE virou_cliente_em IS NOT NULL GROUP BY 1").fetchall())
    historico, mes = [], min(por_mes, default=atual)
    while mes < atual:
        historico.append({"mes": mes, "novos": por_mes.get(mes, 0)})
        mes = somar_mes(mes, 1)
    futuro = reta([h["novos"] for h in historico])
    etapas = dict(con.execute("SELECT etapa, count(*) FROM clientes GROUP BY etapa").fetchall())
    ganhos, perdidos = etapas.get("cliente", 0), etapas.get("perdido", 0)
    abertos = sum(etapas.get(e, 0) for e in ("novo", "contato", "proposta"))
    # Com menos de 10 desfechos a taxa oscila demais para servir de base.
    taxa = ganhos / (ganhos + perdidos) if ganhos + perdidos >= 10 and perdidos else None
    return {
        "historico": historico[-12:], "mes_atual": atual, "atual": por_mes.get(atual, 0),
        "projecao": futuro and [{"mes": somar_mes(atual, i), **f} for i, f in enumerate(futuro)],
        "etapas": etapas, "abertos": abertos, "taxa": taxa,
        "do_funil": round(abertos * taxa) if taxa is not None else None,
    }
