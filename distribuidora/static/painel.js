const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const rs = c => (c / 100).toLocaleString('pt-BR', {style: 'currency', currency: 'BRL'});
const num = c => (c / 100).toFixed(2).replace('.', ',');
const data = s => s ? s.slice(8, 10) + '/' + s.slice(5, 7) + '/' + s.slice(0, 4) : '';
const hora = s => s.slice(8, 10) + '/' + s.slice(5, 7) + ' ' + s.slice(11, 16);
const mesCurto = m => ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'][m.slice(5) - 1] + '/' + m.slice(2, 4);
const ETAPAS = {novo: 'Novo contato', contato: 'Em conversa', proposta: 'Proposta enviada', cliente: 'Cliente', perdido: 'Perdido'};
const TELAS = {inicio: 'Início', conversas: 'Conversas', produtos: 'Produtos e estoque', pedidos: 'Pedidos', clientes: 'Clientes e projeção', gestaoclick: 'GestãoClick', ajustes: 'Ajustes'};
const ICONES = {inicio: 'M3 11l9-8 9 8v10h-6v-6H9v6H3z', conversas: 'M4 4h16v12H10l-6 4z', produtos: 'M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10', pedidos: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6', clientes: 'M9 11a4 4 0 100-8 4 4 0 000 8zM2 21c0-4 3-7 7-7s7 3 7 7M17 4a4 4 0 010 7M22 21c0-3-1-5-4-6', gestaoclick: 'M4 5c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3', ajustes: 'M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5v5M8 14.5v5'};
const icone = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONES[n]}"/></svg>`;
const saldo = p => `<span class="etq ${!p.estoque ? 'ru' : p.estoque <= p.minimo ? 'av' : 'ok'}">${!p.estoque ? 'Zerado' : p.estoque + ' un.' + (p.estoque <= p.minimo ? ' · repor' : '')}</span>`;
const zap = (c, texto) => c.telefone ? `<a class="bt" target="_blank" rel="noopener" href="https://wa.me/${exemplo ? '' : esc(c.telefone)}?text=${encodeURIComponent(texto)}">Chamar</a>` : '';
let verProdutos = 'fotos', tela = 'inicio', aberta = null, relogio, exemplo = false;

async function api(caminho, corpo) {
  let r;
  try {
    r = await fetch('/api/' + caminho, corpo && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});
  } catch { throw new Error('Sem conexão com o sistema. Veja se ele está aberto.'); }
  if (r.status === 401) { $('#app').hidden = true; $('#login').hidden = false; clearInterval(relogio); }
  const d = await r.json();
  if (!r.ok) throw new Error(d.erro);
  return d;
}
const tentar = f => async (...a) => { try { await f(...a); } catch (e) { avisar(e.message); } };
function avisar(texto) { abrir(`<h2>Aviso</h2><p>${esc(texto)}</p><button class="p" data-fechar>Entendi</button>`); }
function abrir(html) {
  const j = $('#janela'); j.innerHTML = html; if (!j.open) j.showModal();
  $$('[data-fechar]', j).forEach(b => b.onclick = () => j.close());
}
// Formulário em janela: envia, mostra o erro ali mesmo e só fecha se deu certo.
function formulario(html, enviar) {
  abrir(`<form>${html}<p class="erro" role="alert"></p><div class="acoes"><button class="p">Salvar</button><button type="button" data-fechar>Cancelar</button></div></form>`);
  const f = $('#janela form');
  f.onsubmit = async e => {
    e.preventDefault(); const b = $('button.p', f); b.disabled = true;
    try { await enviar(Object.fromEntries(new FormData(f)), f); $('#janela').close(); await ir(tela); }
    catch (x) { $('.erro', f).textContent = x.message; }
    b.disabled = false;
  };
  return f;
}
function confirmar(texto, botao, f) {
  abrir(`<h2>Confirmar</h2><p>${esc(texto)}</p><div class="acoes"><button class="p" id="sim">${esc(botao)}</button><button data-fechar>Voltar</button></div>`);
  $('#sim').onclick = tentar(async () => { $('#janela').close(); await f(); await ir(tela); });
}
const campo = (rotulo, nome, valor = '', extra = '', classe = '') => `<label class="${classe}">${rotulo}<input name="${nome}" value="${esc(valor)}" ${extra}></label>`;
const foto = (p, classe) => p.foto ? `<img class="${classe}" src="/fotos/${esc(p.foto)}" alt="${esc(p.nome)}" loading="lazy">` : `<div class="${classe}">${classe === 'foto' ? 'Sem foto' : ''}</div>`;
const tabela = (cab, linhas, vazio) => linhas.length ? `<div class="rolar"><table><thead><tr>${cab}</tr></thead><tbody>${linhas.join('')}</tbody></table></div>` : `<p class="f">${vazio}</p>`;
const topo = (titulo, acoes = '') => `${exemplo ? '<div class="faixa">Modo exemplo: produtos, preços e clientes são fictícios.</div>' : ''}<div class="topo"><h1>${titulo}</h1><div class="acoes">${acoes}</div></div>`;

async function ir(nome) {
  if (nome !== tela) scrollTo(0, 0);
  tela = nome; $$('nav button[data-t]').forEach(b => b.toggleAttribute('aria-current', b.dataset.t === nome));
  try { await desenhar[nome](); } catch (e) { if (!$('#app').hidden) avisar(e.message); }
  avisos();
}
async function avisos() {
  try {
    const a = await api('avisos');
    for (const [t, n] of [['conversas', a.mensagens], ['pedidos', a.pedidos]]) $(`[data-t=${t}] i`).outerHTML = `<i ${n ? '' : 'hidden'}>${n}</i>`;
  } catch {}
}

const desenhar = {
  async inicio() {
    const r = await api('resumo'), w = r.whatsapp;
    const dif = r.mes_anterior ? Math.round((r.faturado / r.mes_anterior - 1) * 100) : null, pct = r.meta ? Math.round(r.faturado / r.meta * 100) : 0;
    const c = (t, v, destino, sub = '', al = '') => `<button data-ir="${destino}" class="${al && v ? 'al' : ''}"><small>${t}</small><strong>${v}</strong><small>${sub}</small></button>`;
    const rank = (l, comFoto) => { const max = Math.max(...l.map(x => x.total)); return l.map(x => `<div class="rk ${comFoto ? '' : 's'}">${comFoto ? foto(x, 'mini') : ''}<div>${esc(x.nome)}<div class="tr"><i style="width:${x.total / max * 100}%"></i></div></div><div class="n"><b>${rs(x.total)}</b><br><small>${x.qtd} un.</small></div></div>`).join('') || '<p class="f">Aparece após a primeira venda confirmada.</p>'; };
    $('#tela').innerHTML = topo('Início', '<button class="p" id="venda">Nova venda</button>') + `<section class="vendas"><div class="esq"><small>Vendas confirmadas no mês</small><div class="valor">${rs(r.faturado)}</div>
      <div>${dif === null ? `${r.vendas} pedidos` : `<b>${dif >= 0 ? '▲' : '▼'} ${Math.abs(dif)}%</b> em relação ao mesmo período do mês passado`}</div>
      ${r.meta ? `<div class="barra-meta"><i style="width:${Math.min(100, pct)}%"></i></div><small>${pct}% da meta de ${rs(r.meta)}</small>` : '<p><small>Defina uma meta mensal em Ajustes para acompanhar aqui.</small></p>'}</div><div id="diario"></div></section>
      <div class="numeros">${c('Pedidos a confirmar', r.pendentes, 'pedidos', 'aguardando você')}${c('Clientes esperando', r.aguardando, 'conversas', 'com atendente', 1)}${c('Valor médio do pedido', rs(r.vendas ? r.faturado / r.vendas : 0), 'pedidos', `${r.vendas} vendas no mês`)}${c('Margem no mês', rs(r.margem), 'pedidos', 'preço menos custo atual')}${c('Clientes novos no mês', r.novos, 'clientes', 'primeira compra')}</div>
      ${w.ativo && +w.limite && w.enviadas >= w.limite * .8 ? `<div class="faixa">WhatsApp: ${w.enviadas} de ${esc(w.limite)} mensagens no mês. Ao chegar no limite, o robô para e as conversas ficam com você.</div>` : ''}
      <div class="dois"><div class="pilha"><section class="cartao"><h2>O que comprar para repor</h2>${tabela('<th></th><th>Peça</th><th class="n">Estoque</th><th class="n">Vendas 30 dias</th><th class="n">Comprar</th>',
        r.reposicao.slice(0, 8).map(p => `<tr><td>${foto(p, 'mini')}</td><td>${esc(p.nome)}<br><small>${esc(p.codigo)}</small></td><td class="n">${p.estoque ? p.estoque : '<span class="etq ru">Zerado</span>'}</td><td class="n">${p.vendidos30}</td><td class="n"><b>${p.sugestao}</b></td></tr>`), 'Nada para repor agora.')}
        <small>Sugestão = vendas de 30 dias + estoque mínimo − estoque atual.</small></section>
      <section class="cartao"><h2>Pediram e você não tinha</h2>${tabela('<th>Peça</th><th>Motivo</th><th class="n">Vezes</th>',
        r.procuras.map(p => `<tr><td>${esc(p.termo)}</td><td><small>${esc(p.motivo)}</small></td><td class="n"><b>${p.vezes}</b></td></tr>`), 'Aqui aparecem as peças pedidas ao robô que faltaram nos últimos 30 dias.')}</section></div>
      <div class="pilha"><section class="cartao"><h2>Mais vendidos em 30 dias</h2>${rank(r.mais_vendidos, 1)}</section><section class="cartao"><h2>Vendas por categoria</h2>${rank(r.categorias)}<small>Dinheiro parado em estoque: ${rs(r.estoque_custo)}, a preço de custo.</small></section></div></div>`;
    diario($('#diario'), r.dias);
    $$('[data-ir]').forEach(b => b.onclick = () => ir(b.dataset.ir));
    $('#venda').onclick = tentar(novaVenda);
  },

  async produtos() {
    const lista = await api('produtos');
    $('#tela').innerHTML = topo('Produtos e estoque', '<button id="imp">Importar planilha</button><button id="exp">Baixar planilha</button><button class="p" id="novo">Novo produto</button>') +
      `<div class="filtros"><input id="busca" type="search" placeholder="Buscar por nome, código ou modelo" aria-label="Buscar produto"><select id="cat" aria-label="Categoria"><option value="">Todas as categorias</option>${[...new Set(lista.map(p => p.categoria).filter(Boolean))].sort().map(c => `<option>${esc(c)}</option>`).join('')}</select>
      <div class="seg" id="sit"><button data-s="" aria-pressed="true">Todos</button><button data-s="repor" aria-pressed="false">Repor</button><button data-s="zero" aria-pressed="false">Zerados</button></div><div class="seg" id="modo-ver"><button data-s="fotos">Fotos</button><button data-s="lista">Lista</button></div></div><p class="f" id="conta" role="status"></p><div id="grade"></div>`;
    let sit = '';
    const margem = p => p.custo ? Math.round((p.preco - p.custo) / p.preco * 100) + '%' : '';
    const pintar = () => {
      const q = $('#busca').value.toLowerCase().split(/\s+/), cat = $('#cat').value;
      const v = lista.filter(p => { const t = `${p.nome} ${p.codigo} ${p.modelos} ${p.marca} ${p.categoria}`.toLowerCase(); return q.every(x => t.includes(x)) && (!cat || p.categoria === cat) && (!sit || (sit === 'zero' ? !p.estoque : p.estoque <= p.minimo)); });
      const bts = p => `<div class="acoes"><button data-m="${p.id}">Estoque</button><button data-e="${p.id}">Editar</button></div>`;
      $$('#modo-ver button').forEach(b => b.setAttribute('aria-pressed', b.dataset.s === verProdutos));
      $('#conta').textContent = `${v.length} produtos · ${v.reduce((s, p) => s + p.estoque, 0)} unidades · ${rs(v.reduce((s, p) => s + p.estoque * p.custo, 0))} em custo`;
      $('#grade').className = verProdutos === 'fotos' ? 'grade' : 'cartao';
      $('#grade').innerHTML = !v.length ? '<p class="f">Nenhum produto encontrado.</p>' : verProdutos === 'fotos' ? v.map(p => `<article class="prod">${foto(p, 'foto')}${saldo(p)}<div><strong>${esc(p.nome)}</strong><small>${esc(p.codigo)}${p.local ? ' · ' + esc(p.local) : ''}</small>
        <span class="preco">${rs(p.preco)}</span>${p.preco_atacado ? `<span class="atac">${rs(p.preco_atacado)} a partir de ${p.qtd_atacado} un.</span>` : ''}${margem(p) ? `<small>Margem ${margem(p)}</small>` : ''}${bts(p)}</div></article>`).join('')
        : tabela('<th></th><th>Produto</th><th>Local</th><th class="n">Custo</th><th class="n">Preço</th><th class="n">Atacado</th><th class="n">Margem</th><th>Estoque</th><th></th>', v.map(p => `<tr><td>${foto(p, 'mini')}</td><td>${esc(p.nome)}<br><small>${esc(p.codigo)}</small></td><td>${esc(p.local)}</td><td class="n">${rs(p.custo)}</td><td class="n"><b>${rs(p.preco)}</b></td><td class="n">${p.preco_atacado ? `${rs(p.preco_atacado)}<br><small>${p.qtd_atacado}+ un.</small>` : ''}</td><td class="n">${margem(p)}</td><td>${saldo(p)}</td><td>${bts(p)}</td></tr>`));
      $$('[data-e]').forEach(b => b.onclick = () => editarProduto(lista.find(p => p.id == b.dataset.e)));
      $$('[data-m]').forEach(b => b.onclick = tentar(() => mexerEstoque(lista.find(p => p.id == b.dataset.m))));
    };
    $('#busca').oninput = $('#cat').onchange = pintar;
    $$('#sit button').forEach(b => b.onclick = () => { sit = b.dataset.s; $$('#sit button').forEach(x => x.setAttribute('aria-pressed', x === b)); pintar(); });
    $$('#modo-ver button').forEach(b => b.onclick = () => { verProdutos = b.dataset.s; pintar(); });
    pintar();
    $('#novo').onclick = () => editarProduto();
    $('#exp').onclick = () => location.href = '/api/produtos.csv';
    $('#imp').onclick = importar;
  },

  async pedidos() {
    const lista = await api('pedidos'), cor = {pendente: 'av', confirmado: 'ok', cancelado: ''};
    $('#tela').innerHTML = topo('Pedidos', '<button class="p" id="venda">Nova venda</button>') + '<div class="cartao">' + tabela('<th>Nº</th><th>Cliente</th><th>Itens</th><th class="n">Total</th><th>Situação</th><th></th>',
      lista.map(o => `<tr><td>${o.id}<br><small>${hora(o.criado)}</small></td><td>${esc(o.cliente || 'Sem cadastro')}<br><small>${esc(o.telefone)}</small></td><td>${o.itens.map(i => `${i.qtd} x ${esc(i.nome)}`).join('<br>')}</td>
      <td class="n">${rs(o.total)}</td><td><span class="etq ${cor[o.status]}">${o.status}</span></td><td><div class="acoes">${o.status === 'pendente' ? `<button class="p" data-ok="${o.id}">Confirmar</button>` : ''}${o.status !== 'cancelado' ? `<button class="r" data-x="${o.id}">Cancelar</button>` : ''}</div></td></tr>`),
      'Nenhum pedido ainda. Os pedidos feitos pelo robô aparecem aqui.') + '</div>';
    $('#venda').onclick = tentar(novaVenda);
    $$('[data-ok]').forEach(b => b.onclick = () => confirmar(`Confirmar o pedido ${b.dataset.ok}? As peças saem do estoque.`, 'Confirmar pedido', () => api(`pedidos/${b.dataset.ok}/confirmar`, {})));
    $$('[data-x]').forEach(b => b.onclick = () => confirmar(`Cancelar o pedido ${b.dataset.x}? Se já estava confirmado, as peças voltam ao estoque.`, 'Cancelar pedido', () => api(`pedidos/${b.dataset.x}/cancelar`, {})));
  },

  async clientes() {
    const [lista, p] = await Promise.all([api('clientes'), api('projecao')]);
    const hoje = new Date(Date.now() - 108e5).toISOString().slice(0, 10), limite = new Date(Date.now() - 45 * 864e5).toISOString().slice(0, 10);
    const retomar = lista.filter(c => c.etapa !== 'perdido' && ((c.proximo_contato && c.proximo_contato <= hoje) || (c.ultima && c.ultima < limite)));
    $('#tela').innerHTML = topo('Clientes e projeção', '<button class="p" id="novo">Novo contato</button>') + `<div class="dois"><section class="cartao"><h2>Novos clientes por mês</h2><div id="graf"></div></section>
      <section class="cartao"><h2>Quem chamar agora</h2>${tabela('<th>Cliente</th><th></th>', retomar.slice(0, 6).map(c => `<tr><td><b>${esc(c.nome)}</b><br><small>${c.proximo_contato && c.proximo_contato <= hoje ? 'Retorno marcado para ' + data(c.proximo_contato) : 'Última compra em ' + data(c.ultima)}</small></td><td><div class="acoes" style="justify-content:flex-end">${zap(c, c.ultima ? 'Olá! Faz um tempo que você não compra com a gente. Precisa repor alguma peça esta semana?' : 'Olá! Combinei de falar com você sobre as peças. Posso ajudar com algum modelo?')}<button data-c="${c.id}">Abrir</button></div></td></tr>`), 'Ninguém pendente. Aqui aparecem retornos marcados e clientes sem comprar há 45 dias.')}</section></div>
      <h2>Funil de vendas <small style="font-weight:400">Arraste o cartão para mudar de etapa, ou toque para editar.</small></h2><div class="funil">${Object.entries(ETAPAS).map(([e, t]) => { const g = lista.filter(c => c.etapa === e); return `<div data-etapa="${e}"><h3>${t}<span>${g.length}</span></h3>${g.slice(0, 50).map(c => `<button draggable="true" data-c="${c.id}">${esc(c.nome)}<small>${esc([c.cidade, c.origem].filter(Boolean).join(' · '))}</small>${c.total ? `<small>${rs(c.total)} em ${c.compras} compra(s)</small>` : ''}</button>`).join('')}${g.length > 50 ? `<small>e mais ${g.length - 50}</small>` : ''}</div>`; }).join('')}</div>`;
    grafico($('#graf'), p);
    $$('[draggable]').forEach(b => b.ondragstart = e => e.dataTransfer.setData('text/plain', b.dataset.c));
    $$('[data-etapa]').forEach(q => {
      q.ondragover = e => { e.preventDefault(); q.classList.add('sobre'); }; q.ondragleave = () => q.classList.remove('sobre');
      q.ondrop = tentar(async e => { e.preventDefault(); const id = e.dataTransfer.getData('text/plain'); if (/^\d+$/.test(id)) { await api(`clientes/${id}/etapa`, {etapa: q.dataset.etapa}); await ir('clientes'); } });
    });
    $('#novo').onclick = () => editarCliente();
    $$('[data-c]').forEach(b => b.onclick = () => editarCliente(lista.find(c => c.id == b.dataset.c)));
  },

  async conversas() {
    $('#tela').innerHTML = topo('Conversas', '<button id="abrirloja">Ver loja do cliente</button>') + '<div class="cartao conv"><div class="lista"></div><div class="papo"><p class="f" style="padding:20px">Escolha uma conversa.</p></div></div>';
    $('#abrirloja').onclick = () => open('/loja');
    await listarConversas(); if (aberta) await abrirConversa(aberta);
  },

  async gestaoclick() {
    const c = await api('ajustes'), ligado = c.gc_token_ok && c.gc_segredo_ok;
    $('#tela').innerHTML = topo('GestãoClick', ligado ? '<button id="chaves">Trocar chaves</button><button class="r" id="desligar">Desligar</button>' : '') +
      `<p><span class="etq ok">Somente leitura</span> Esta tela só consulta. Nada é alterado no GestãoClick nem copiado para o estoque daqui.</p><div id="gc"></div>`;
    if (!ligado) return chavesGC(c);
    $('#chaves').onclick = () => chavesGC(c);
    $('#desligar').onclick = () => confirmar('Desligar a leitura? As chaves são apagadas deste sistema. No GestãoClick nada muda.', 'Desligar', () => api('gestaoclick/desligar', {}));
    await lerGC('produtos', 1);
  },

  async ajustes() {
    const c = await api('ajustes');
    const area = (t, n, ex) => `<label class="t">${t}<textarea name="${n}" rows="2" placeholder="${ex}">${esc(c[n])}</textarea></label>`;
    $('#tela').innerHTML = topo('Ajustes') + `<form class="cartao" id="fa"><h2>Empresa e respostas do robô</h2><p class="f">Se um assunto ficar em branco, o robô chama um atendente.</p><div class="campos">${campo('Nome da empresa', 'empresa', c.empresa, 'required', 't')}${campo('Cor da marca', 'cor', c.cor, 'type="color"')}${campo('Meta de vendas por mês', 'meta', +c.meta ? num(c.meta) : '', 'inputmode="decimal" placeholder="50.000,00"')}
      <label>Logo (de preferência PNG com fundo transparente)<input type="file" id="logo" accept="image/*"></label>
      ${area('Horário de atendimento', 'horario', 'Atendemos de segunda a sexta, das 9h às 18h.')}${area('Endereço e retirada', 'endereco', 'Onde fica e como retirar.')}${area('Entrega e frete', 'entrega', 'Regiões, prazo e valor.')}${area('Pagamento', 'pagamento', 'Formas aceitas.')}${area('Garantia e trocas', 'garantia', 'Prazo e condições.')}</div>
      <h2>WhatsApp oficial (Meta)</h2><p class="f">O passo a passo está no arquivo LEIA-ME. Endereço para o webhook: <b>https://seu-endereço/webhook</b></p><div class="campos">
      ${campo('ID do número de telefone', 'wa_numero_id', c.wa_numero_id, 'inputmode="numeric"')}${campo('Palavra de verificação (você inventa)', 'wa_verificacao', c.wa_verificacao)}
      ${campo('Token de acesso' + (c.wa_token_ok ? ' (já salvo)' : ''), 'wa_token', '', 'type="password" autocomplete="off" placeholder="Em branco mantém o atual"')}${campo('Chave secreta do app' + (c.wa_segredo_ok ? ' (já salva)' : ''), 'wa_segredo', '', 'type="password" autocomplete="off" placeholder="Em branco mantém a atual"')}
      ${campo('Limite de mensagens por mês (0 = sem limite)', 'wa_limite', c.wa_limite, 'inputmode="numeric"')}${campo('Versão da API', 'wa_versao', c.wa_versao)}</div><p class="erro" role="alert"></p><button class="p">Salvar ajustes</button></form>
      <form class="cartao" id="fs"><h2>Trocar senha</h2><div class="campos">${campo('Senha atual', 'atual', '', 'type="password" autocomplete="current-password" required')}${campo('Nova senha (8 ou mais caracteres)', 'nova', '', 'type="password" autocomplete="new-password" minlength="8" required')}</div><p class="erro" role="alert"></p><button>Trocar senha</button></form>
      <section class="cartao"><h2>Cópia de segurança</h2><p class="f">Baixa o banco de dados e as fotos. O arquivo tem dados de clientes: guarde em local restrito.</p><button id="copia">Baixar cópia completa</button></section>`;
    for (const [id, rota] of [['fa', 'ajustes'], ['fs', 'senha']]) $('#' + id).onsubmit = async e => {
      e.preventDefault(); const f = e.target, m = $('.erro', f);
      try { await api(rota, Object.fromEntries(new FormData(f))); m.textContent = 'Salvo.'; m.style.color = 'var(--marca-texto)'; if (id === 'fs') f.reset(); else { c.empresa = f.empresa.value; menu(c.empresa); $('link[href^="/marca"]').href = '/marca.css?' + Date.now(); }; }
      catch (x) { m.textContent = x.message; m.style.color = ''; }
    };
    $('#logo').onchange = tentar(async () => { const a = $('#logo').files[0]; if (!a) return; await api('logo', {imagem: await reduzir(a, 'image/png', 600)}); menu(c.empresa, true); });
    $('#copia').onclick = () => location.href = '/api/copia.zip';
  },
};

// ---------------------------------------------------------------- produtos
async function reduzir(arquivo, tipo = 'image/jpeg', lado = 1000) {      // foto do celular vira JPG leve antes de enviar
  let img;
  try { img = await createImageBitmap(arquivo); } catch { throw new Error('Não consegui abrir essa foto. Use JPG ou PNG.'); }
  const k = Math.min(1, lado / Math.max(img.width, img.height)), c = document.createElement('canvas');
  c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
  const x = c.getContext('2d'); if (tipo === 'image/jpeg') { x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); } x.drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL(tipo, .85);
}
function editarProduto(p = {}) {
  const f = formulario(`<h2>${p.id ? 'Editar produto' : 'Novo produto'}</h2><div class="campos">${campo('Nome da peça', 'nome', p.nome, 'required placeholder="Tela iPhone 11"', 't')}
    ${campo('Código', 'codigo', p.codigo, 'required')}${campo('Categoria', 'categoria', p.categoria, 'placeholder="Tela, Bateria, Conector" list="cats"')}${campo('Marca', 'marca', p.marca, 'placeholder="Apple"')}${campo('Qualidade', 'qualidade', p.qualidade, 'placeholder="Incell, OLED, Original"')}
    ${campo('Modelos compatíveis, separados por vírgula', 'modelos', p.modelos, 'placeholder="iPhone 11"', 't')}
    ${campo('Preço de venda', 'preco', p.id ? num(p.preco) : '', 'required inputmode="decimal" placeholder="120,00"')}${campo('Custo', 'custo', p.id ? num(p.custo) : '', 'inputmode="decimal"')}
    ${campo('Preço de atacado (opcional)', 'preco_atacado', p.preco_atacado ? num(p.preco_atacado) : '', 'inputmode="decimal"')}${campo('Atacado a partir de quantas unidades', 'qtd_atacado', p.qtd_atacado || '', 'type="number" min="2"')}
    ${p.id ? '' : campo('Estoque inicial', 'estoque', '', 'type="number" min="0"')}${campo('Estoque mínimo', 'minimo', p.minimo, 'type="number" min="0"')}${campo('Local na prateleira', 'local', p.local)}
    <label class="t">Foto<input type="file" name="arquivo" accept="image/*"></label><img id="previa" alt="Prévia da foto" class="t" style="max-width:200px;border-radius:8px" ${p.foto ? `src="/fotos/${esc(p.foto)}"` : 'hidden'}></div>
    <datalist id="cats"><option>Tela<option>Bateria<option>Conector<option>Câmera<option>Tampa<option>Flex<option>Alto-falante<option>Ferramenta</datalist>`,
    async d => { const a = d.arquivo; delete d.arquivo; if (a?.size) d.foto_nova = await reduzir(a); await api('produtos' + (p.id ? '/' + p.id : ''), d); });
  f.arquivo.onchange = async () => { const i = $('#previa'); if (f.arquivo.files[0]) try { i.src = await reduzir(f.arquivo.files[0]); i.hidden = false; $('.erro', f).textContent = ''; } catch (e) { f.arquivo.value = ''; $('.erro', f).textContent = e.message; } };
  if (p.id) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'r'; b.textContent = 'Excluir'; $('.acoes', f).append(b);
    b.onclick = () => confirmar(`Excluir ${p.nome}? O histórico de vendas é mantido.`, 'Excluir', () => api(`produtos/${p.id}/excluir`, {}));
  }
}
async function mexerEstoque(p) {
  const h = await api(`produtos/${p.id}/movimentos`), nomes = {entrada: 'Entrada', saida: 'Saída', ajuste: 'Contagem'};
  formulario(`<h2>Estoque: ${esc(p.nome)}</h2><p>Saldo atual: <b>${p.estoque}</b></p><div class="campos"><label>Movimento<select name="tipo"><option value="entrada">Entrada (comprei)<option value="saida">Saída (perda, uso)<option value="ajuste">Contagem (corrigir saldo)</select></label>
    ${campo('Quantidade', 'qtd', '', 'type="number" min="0" required')}${campo('Motivo', 'motivo', '', 'placeholder="Nota, fornecedor, defeito"', 't')}</div>
    ${tabela('<th>Quando</th><th>Movimento</th><th class="n">Qtd.</th><th class="n">Saldo</th>', h.slice(0, 15).map(m => `<tr><td>${hora(m.criado)}</td><td>${nomes[m.tipo]}<br><small>${esc(m.motivo)}</small></td><td class="n">${m.qtd}</td><td class="n">${m.saldo}</td></tr>`), 'Sem movimentos.')}`,
    d => api(`produtos/${p.id}/movimento`, d));
}
function importar() {
  formulario(`<h2>Importar planilha</h2><p>No Google Planilhas, use Arquivo, Fazer download, CSV. A primeira linha precisa ter estes títulos:</p>
    <p><b>codigo, nome, categoria, marca, modelos, qualidade, custo, preco, preco_atacado, qtd_atacado, estoque, minimo, local</b></p><p class="f">Só codigo, nome e preco são obrigatórios. Código que já existe é atualizado, inclusive o estoque se a coluna estiver preenchida.</p>
    <label>Arquivo CSV<input type="file" name="arquivo" accept=".csv,text/csv" required></label>`, async d => {
    const b = await d.arquivo.arrayBuffer(); let csv;
    try { csv = new TextDecoder('utf-8', {fatal: true}).decode(b); } catch { csv = new TextDecoder('windows-1252').decode(b); }
    const r = await api('produtos/importar', {csv});
    setTimeout(() => avisar(`Importação concluída: ${r.novos} novos e ${r.atualizados} atualizados.`), 50);
  });
}

// ---------------------------------------------------------------- vendas e clientes
const precoPara = (p, q) => p.preco_atacado && q >= p.qtd_atacado ? p.preco_atacado : p.preco;
async function novaVenda() {
  const [ps, cs] = await Promise.all([api('produtos'), api('clientes')]), disp = ps.filter(p => p.estoque);
  if (!disp.length) throw new Error('Cadastre produtos com estoque antes de vender.');
  const linha = () => `<div class="campos item" style="grid-template-columns:1fr 90px;margin:8px 0"><select class="pr" aria-label="Produto"><option value="">Escolha a peça</option>${disp.map(p => `<option value="${p.id}">${esc(p.nome)} · ${rs(p.preco)} · ${p.estoque} un.</option>`).join('')}</select><input class="qt" type="number" min="1" value="1" aria-label="Quantidade"></div>`;
  const f = formulario(`<h2>Nova venda</h2><label>Cliente<select name="cliente_id"><option value="">Sem cadastro</option>${cs.map(c => `<option value="${c.id}">${esc(c.nome)} ${esc(c.telefone)}</option>`).join('')}</select></label><div id="itens">${linha()}</div><button type="button" id="mais">Mais uma peça</button><p>Total: <b id="tot">${rs(0)}</b></p>
    <label><input type="checkbox" name="confirmar" checked> Confirmar agora e baixar do estoque</label>`,
    d => api('pedidos', {cliente_id: +d.cliente_id || null, confirmar: !!d.confirmar, itens: itens()}));
  const itens = () => $$('.item', f).map(i => ({produto_id: $('.pr', i).value, qtd: $('.qt', i).value})).filter(i => i.produto_id);
  f.oninput = () => $('#tot').textContent = rs(itens().reduce((s, i) => s + i.qtd * precoPara(disp.find(p => p.id == i.produto_id), i.qtd), 0));
  $('#mais').onclick = () => $('#itens').insertAdjacentHTML('beforeend', linha());
}
function editarCliente(c = {}) {
  const f = formulario(`<h2>${c.id ? 'Contato' : 'Novo contato'}</h2><div class="campos">${campo('Nome ou loja', 'nome', c.nome, 'required', 't')}${campo('WhatsApp com DDD', 'telefone', c.telefone, 'inputmode="tel"')}${campo('Cidade', 'cidade', c.cidade)}
    ${campo('Tipo', 'tipo', c.tipo, 'placeholder="Assistência técnica, lojista"')}${campo('Como chegou', 'origem', c.origem, 'placeholder="Indicação, Instagram"')}
    <label>Etapa<select name="etapa">${Object.entries(ETAPAS).map(([v, t]) => `<option value="${v}" ${v === c.etapa ? 'selected' : ''}>${t}`).join('')}</select></label>${campo('Próximo contato', 'proximo_contato', c.proximo_contato, 'type="date"')}<label class="t">Anotações<textarea name="notas" rows="3">${esc(c.notas)}</textarea></label></div>`,
    d => api('clientes' + (c.id ? '/' + c.id : ''), d));
  if (c.id) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'r'; b.textContent = 'Excluir'; $('.acoes', f).append(b);
    b.onclick = () => confirmar(`Excluir ${c.nome}? Os dados e as conversas são apagados. Os pedidos ficam sem nome.`, 'Excluir', () => api(`clientes/${c.id}/excluir`, {}));
  }
}
function diario(alvo, dias) {
  const L = 760, A = 210, max = Math.max(...dias.map(d => d.total), 1), x = i => 8 + i * (L - 16) / (dias.length - 1), y = v => A - 26 - v / max * (A - 62);
  const pts = dias.map((d, i) => `${x(i)},${y(d.total)}`), pico = dias.findIndex(d => d.total === max), dm = d => d.slice(8) + '/' + d.slice(5, 7);
  alvo.innerHTML = `<small>Vendas por dia, últimos 30 dias</small><div class="graf"><svg viewBox="0 0 ${L} ${A}" role="img" aria-label="Vendas por dia nos últimos 30 dias"><polygon points="${x(0)},${A - 26} ${pts.join(' ')} ${x(29)},${A - 26}" fill="currentColor" opacity=".16"/><polyline points="${pts.join(' ')}" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
    ${dias[pico].total ? `<circle cx="${x(pico)}" cy="${y(max)}" r="5" fill="currentColor"/><text x="${Math.min(L - 70, Math.max(70, x(pico)))}" y="${y(max) - 13}" text-anchor="middle" style="font-size:14px;font-weight:700;opacity:1">${rs(max)}</text>` : ''}
    ${[0, 10, 20, 29].map(i => `<text x="${x(i)}" y="${A - 6}" text-anchor="${i ? i === 29 ? 'end' : 'middle' : 'start'}">${dm(dias[i].dia)}</text>`).join('')}<line id="mira" y1="20" y2="${A - 26}" stroke="currentColor" opacity=".6" visibility="hidden"/></svg><div class="dica" hidden></div></div>`;
  const g = $('.graf', alvo), dica = $('.dica', alvo), mira = $('#mira', alvo);
  g.onpointermove = e => { const k = g.clientWidth / L, i = Math.max(0, Math.min(29, Math.round(((e.clientX - g.getBoundingClientRect().left) / k - 8) / ((L - 16) / 29)))); mira.setAttribute('x1', x(i)); mira.setAttribute('x2', x(i)); mira.setAttribute('visibility', 'visible'); dica.textContent = `${dm(dias[i].dia)}: ${rs(dias[i].total)}`; dica.hidden = false; const m = dica.offsetWidth / 2; dica.style.left = Math.min(g.clientWidth - m, Math.max(m, x(i) * k)) + 'px'; dica.style.top = y(dias[i].total) * k - 6 + 'px'; };
  g.onpointerleave = () => { dica.hidden = true; mira.setAttribute('visibility', 'hidden'); };
}
function grafico(alvo, p) {
  if (!p.projecao) {
    alvo.innerHTML = `<p>Neste mês: <b>${p.atual}</b></p><p class="f">A projeção aparece após 3 meses completos de histórico. Até agora há ${p.historico.length}.</p>`; return;
  }
  const d = [...p.historico.slice(-9).map(h => ({mes: h.mes, v: h.novos, dica: `${h.novos} novos clientes`})), ...p.projecao.map(x => ({mes: x.mes, v: x.esperado, proj: 1, dica: `Projeção: ${x.esperado} (entre ${x.minimo} e ${x.maximo})`}))];
  const L = 640, A = 230, passo = Math.max(1, Math.ceil(Math.max(...d.map(x => x.v), 1) / 4)), topo = passo * 4, w = (L - 34) / d.length, y = v => A - 24 - v / topo * (A - 46);
  alvo.innerHTML = `<div class="leg"><span><i style="background:var(--marca-texto)"></i>Realizado</span><span><i style="background:var(--proj)"></i>Projeção</span></div><div class="graf"><svg viewBox="0 0 ${L} ${A}" role="img" aria-label="Novos clientes por mês, realizado e projeção">
    ${[0, 1, 2, 3, 4].map(i => `<line x1="30" x2="${L}" y1="${y(i * passo)}" y2="${y(i * passo)}" stroke="var(--linha)"/><text x="24" y="${y(i * passo) + 4}" text-anchor="end">${i * passo}</text>`).join('')}
    ${d.map((x, i) => { const cx = 34 + w * (i + .5), t = y(x.v), b = y(0), r = Math.min(4, b - t); return `<g data-i="${i}"><rect x="${cx - w / 2}" y="0" width="${w}" height="${A}" fill="transparent"/>${x.v ? `<path d="M${cx - 12} ${b}V${t + r}q0-${r} ${r}-${r}h${24 - 2 * r}q${r} 0 ${r} ${r}V${b}z" fill="var(${x.proj ? '--proj' : '--marca-texto'})"/>` : ''}${x.proj || i === p.historico.slice(-9).length - 1 ? `<text class="v" x="${cx}" y="${t - 6}" text-anchor="middle">${x.v}</text>` : ''}<text x="${cx}" y="${A - 6}" text-anchor="middle">${mesCurto(x.mes)}</text></g>`; }).join('')}</svg><div class="dica" hidden></div></div>
    <p>Neste mês já entraram <b>${p.atual}</b>. Projeção para o mês inteiro: <b>${p.projecao[0].esperado}</b>.</p>
    ${p.do_funil !== null ? `<p>Há ${p.abertos} contatos em aberto. Com a sua taxa de fechamento (${Math.round(p.taxa * 100)}%), cerca de <b>${p.do_funil}</b> devem virar clientes.</p>` : '<p class="f">A estimativa pelo funil aparece com 10 contatos já fechados ou perdidos.</p>'}
    <details><summary>Ver em tabela</summary>${tabela('<th>Mês</th><th class="n">Novos</th>', d.map(x => `<tr><td>${mesCurto(x.mes)}</td><td class="n">${x.dica}</td></tr>`))}</details><small>Estimativa pela tendência dos últimos 6 meses. Não considera sazonalidade nem campanhas.</small>`;
  const dica = $('.dica', alvo), g = $('.graf', alvo);
  $$('[data-i]', alvo).forEach(b => { b.onpointerenter = () => { const x = d[b.dataset.i], k = g.clientWidth / L; dica.textContent = `${mesCurto(x.mes)}: ${x.dica}`; dica.hidden = false; const m = dica.offsetWidth / 2; dica.style.left = Math.min(g.clientWidth - m, Math.max(m, (34 + w * (+b.dataset.i + .5)) * k)) + 'px'; dica.style.top = y(x.v) * k - 14 + 'px'; }; b.onpointerleave = () => dica.hidden = true; });
}

// ---------------------------------------------------------------- GestãoClick (só leitura)
function chavesGC(c) {
  $('#gc').innerHTML = `<form class="cartao" style="max-width:720px"><h2>Ligar a leitura</h2>${exemplo ? '<p class="faixa">Esta é a demonstração. Não digite chaves reais aqui; use o sistema instalado.</p>' : ''}<ol><li>No GestãoClick, abra <b>Meus aplicativos</b>, <b>API</b>, <b>Credenciais</b>.</li><li>Clique em <b>Nova chave</b> e dê o nome "Leitura". Se puder, use um usuário com permissão só para visualizar.</li><li>Copie os dois códigos e cole abaixo. O segundo aparece uma vez só.</li></ol>
    <div class="campos">${campo('Access Token', 'gc_token', '', 'type="password" autocomplete="off" required')}${campo('Secret Access Token', 'gc_segredo', '', 'type="password" autocomplete="off" required')}${campo('Endereço da API (confira na Documentação do GestãoClick)', 'gc_endereco', c.gc_endereco, 'required', 't')}</div><p class="erro" role="alert"></p><button class="p">Salvar e testar</button></form>`;
  const f = $('#gc form');
  f.onsubmit = async e => {
    e.preventDefault(); const b = $('button', f); b.disabled = true; $('.erro', f).textContent = '';
    try { await api('ajustes', Object.fromEntries(new FormData(f))); await api('gestaoclick/produtos'); await ir('gestaoclick'); }
    catch (x) { $('.erro', f).textContent = x.message; b.disabled = false; }
  };
}
async function lerGC(recurso, pagina) {
  const nomes = {produtos: 'Produtos', clientes: 'Clientes', vendas: 'Vendas'}, v = x => x === null ? '' : rs(x * 100), t = x => `<td>${esc(x)}</td>`, n = x => `<td class="n">${x}</td>`;
  const dia = d => /^\d{4}-\d\d-\d\d/.test(d) ? data(d) : d;
  const cab = {produtos: '<th>Código</th><th>Produto</th><th>Grupo</th><th class="n">Custo</th><th class="n">Preço</th><th class="n">Estoque</th><th class="n">Fotos</th>', clientes: '<th>Cliente</th><th>Telefone</th><th>Cidade</th>', vendas: '<th>Nº</th><th>Cliente</th><th>Data</th><th>Situação</th><th class="n">Total</th>'};
  const linha = {produtos: i => t(i.codigo) + t(i.nome) + t(i.grupo) + n(v(i.custo)) + n(v(i.preco)) + n(i.estoque === null ? '' : i.estoque.toLocaleString('pt-BR')) + n(i.fotos), clientes: i => t(i.nome) + t(i.telefone) + t(i.cidade), vendas: i => t(i.codigo) + t(i.cliente) + t(dia(i.data)) + t(i.situacao) + n(v(i.total))};
  const abas = `<div class="topo"><div class="seg">${Object.entries(nomes).map(([k, x]) => `<button data-gc="${k}" aria-pressed="${k === recurso}">${x}</button>`).join('')}</div>`;
  const ligar = () => $$('[data-gc]').forEach(b => b.onclick = () => lerGC(b.dataset.gc, 1));
  $('#gc').innerHTML = abas + '</div><div class="cartao" role="status">Consultando o GestãoClick…</div>'; ligar();
  let r; try { r = await api(`gestaoclick/${recurso}?pagina=${pagina}`); } catch (e) { if ($('#gc')) { $('#gc').innerHTML = abas + `</div><div class="cartao"><p class="erro" role="alert">${esc(e.message)}</p><button id="denovo">Tentar de novo</button></div>`; ligar(); $('#denovo').onclick = () => lerGC(recurso, pagina); } return; }
  if (!$('#gc') || $('[data-gc][aria-pressed=true]').dataset.gc !== recurso) return;
  $('#gc').innerHTML = abas + `<span class="f">${r.total === null ? '' : `${r.total.toLocaleString('pt-BR')} registros · `}página ${r.pagina}</span></div><div class="cartao"><input type="search" id="gcf" placeholder="Filtrar nesta página" aria-label="Filtrar nesta página" style="margin-bottom:12px"><div id="gct"></div>
    <div class="acoes" style="margin-top:14px"><button id="ant" ${pagina < 2 ? 'disabled' : ''}>Anterior</button><button id="prox" ${r.tem_mais ? '' : 'disabled'}>Próxima</button></div></div>
    <details class="cartao"><summary>Campos que o GestãoClick enviou</summary><p class="f">Só os nomes, sem dados de clientes. Serve para conferir se a leitura está completa.</p><p style="overflow-wrap:anywhere">${esc(r.campos.join(', '))}</p></details>`;
  const pintar = () => { const q = $('#gcf').value.toLowerCase(); $('#gct').innerHTML = tabela(cab[recurso], r.itens.filter(i => Object.values(i).join(' ').toLowerCase().includes(q)).map(i => `<tr>${linha[recurso](i)}</tr>`), 'Nenhum registro.'); };
  ligar(); pintar(); $('#gcf').oninput = pintar; $('#ant').onclick = () => lerGC(recurso, pagina - 1); $('#prox').onclick = () => lerGC(recurso, pagina + 1);
}

// ---------------------------------------------------------------- conversas
let listaConv = [], marca = '';
async function listarConversas() {
  listaConv = await api('conversas');
  if (tela !== 'conversas') return;
  $('.lista').innerHTML = listaConv.map(c => `<button data-v="${c.id}" ${c.id === aberta ? 'aria-current="true"' : ''}><i class="ava" style="font-style:normal" aria-hidden="true">${esc(c.nome.trim()[0]?.toUpperCase())}</i><div><span><b>${esc(c.nome)}</b>${c.nao_lidas ? `<i class="etq av">${c.nao_lidas}</i>` : ''}</span><small>${esc(c.ultima)}</small><small>${c.canal === 'whatsapp' ? 'WhatsApp' : 'Chat do site'} · ${c.modo === 'humano' ? '<b>com atendente</b>' : 'com o robô'} · ${hora(c.atualizado)}</small></div></button>`).join('') || '<p class="f" style="padding:16px">Nenhuma conversa ainda.</p>';
  $$('[data-v]').forEach(b => b.onclick = tentar(async () => { await abrirConversa(+b.dataset.v); await listarConversas(); avisos(); }));
}
async function abrirConversa(id) {
  const c = listaConv.find(x => x.id === id); if (!c) { aberta = null; return; }
  const ps = await api('produtos'); aberta = id; marca = '';
  $('.papo').innerHTML = `<header class="acoes"><b style="flex:1">${esc(c.nome)}<br><small>${esc(c.telefone)}</small></b><button id="modo"></button></header><div class="msgs"></div>
    <form><select name="produto_id" aria-label="Enviar produto"><option value="">Enviar produto com foto e preço (opcional)</option>${ps.map(p => `<option value="${p.id}">${esc(p.nome)} · ${rs(p.preco)}</option>`).join('')}</select><input name="texto" maxlength="1000" placeholder="Escreva sua resposta" aria-label="Resposta" autocomplete="off"><button class="p">Enviar</button><p class="erro" role="alert" style="grid-column:1/-1;margin:0;min-height:0"></p></form>`;
  const f = $('.papo form'), b = $('#modo'), rotulo = () => b.textContent = c.modo === 'humano' ? 'Devolver ao robô' : 'Assumir conversa'; rotulo();
  b.onclick = tentar(async () => { const m = c.modo === 'humano' ? 'robo' : 'humano'; await api(`conversas/${id}/modo`, {modo: m}); c.modo = m; rotulo(); await listarConversas(); });
  f.onsubmit = async e => {
    e.preventDefault(); const bt = $('button', f); bt.disabled = true; $('.erro', f).textContent = '';
    try { await api(`conversas/${id}/responder`, Object.fromEntries(new FormData(f))); f.reset(); } catch (x) { $('.erro', f).textContent = x.message; }
    c.modo = 'humano'; bt.disabled = false; await mensagens(id); await listarConversas(); const n = listaConv.find(x => x.id === id); if (n) c.modo = n.modo; rotulo();
  };
  await mensagens(id);
}
async function mensagens(id) {
  const ms = await api('conversas/' + id), m = $('.msgs'), nova = id + JSON.stringify(ms.map(x => [x.id, x.status])); if (!m || aberta !== id || nova === marca) return; marca = nova;
  m.innerHTML = ms.map(x => `<div class="msg ${x.de === 'cliente' ? '' : 'eu'}">${x.foto ? `<img src="/fotos/${esc(x.foto)}" alt="Foto do produto">` : ''}${esc(x.texto)}<small>${{cliente: 'Cliente', robo: 'Robô', humano: 'Você'}[x.de]} · ${hora(x.criado)}${x.status.startsWith('falhou') ? ` · <b style="color:var(--ruim)">${esc(x.status)}</b>` : ''}</small></div>`).join('');
  const descer = () => m.scrollTop = 1e9; $$('img', m).forEach(i => i.onload = descer); descer();
}

// ---------------------------------------------------------------- entrada
let comLogo = false;
function menu(empresa, logo = comLogo) {
  comLogo = logo;
  $('nav').innerHTML = `${logo ? `<img class="logo" src="/logo.png?${Date.now()}" alt="">` : ''}<b>${esc(empresa)}</b>${Object.entries(TELAS).map(([t, n]) => `<button data-t="${t}" ${t === tela ? 'aria-current="true"' : ''}>${icone(t)}${n}<i hidden></i></button>`).join('')}<button class="fim" id="sair">Sair</button>`;
  $$('nav [data-t]').forEach(b => b.onclick = () => ir(b.dataset.t));
  $('#sair').onclick = async () => { try { await api('sair', {}); } catch {} location.reload(); };
}
async function comecar() {
  const a = await api('ajustes'); exemplo = a.exemplo;
  $('#login').hidden = true; $('#app').hidden = false; menu(a.empresa, a.logo); await ir(tela);
  clearInterval(relogio);
  relogio = setInterval(async () => {
    if (document.hidden) return;
    avisos(); if (tela === 'conversas') try { await listarConversas(); if (aberta) await mensagens(aberta); } catch {}
  }, 5000);
}
$('#login').onsubmit = async e => {
  e.preventDefault(); const f = e.target;
  try { await api('entrar', {senha: f.senha.value}); f.reset(); $('.erro', f).textContent = ''; await comecar(); } catch (x) { $('.erro', f).textContent = x.message; }
};
comecar().catch(() => {});
