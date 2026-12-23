// Versão de demonstração: imita o servidor (app.py, robo.py, previsao.py) só na memória do navegador.
const D = DADOS_DEMO, POR_VEZ = 3;
const p2 = n => String(n).padStart(2, '0');
const iso = d => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
const agora = () => iso(new Date()), diasAtras = n => iso(new Date(Date.now() - n * 864e5));
const dinheiro = c => 'R$ ' + (c / 100).toLocaleString('pt-BR', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const falha = m => { throw new Error(m); };
const achar = (t, id) => D[t].find(x => x.id == id) || falha('Registro não encontrado.');
const novoId = t => Math.max(0, ...D[t].map(x => x.id)) + 1;
const ativos = () => D.produtos.filter(p => p.ativo);
const foneDe = v => { const d = String(v || '').replace(/\D/g, ''); return [10, 11].includes(d.length) ? '55' + d : d; };
{ // aproxima as datas do exemplo do dia de hoje
  const dif = Math.floor((Date.now() - new Date(D.gerado)) / 864e5) * 864e5, mover = s => s && iso(new Date(+new Date(s.replace(' ', 'T')) + dif)).slice(0, s.length);
  if (dif > 0) for (const t of ['clientes', 'pedidos', 'movimentos', 'conversas', 'mensagens', 'procuras']) for (const x of D[t]) for (const k of ['criado', 'confirmado_em', 'virou_cliente_em', 'atualizado', 'proximo_contato']) if (x[k]) x[k] = mover(x[k]);
  for (const p of D.produtos) p.foto = FOTOS_DEMO[p.foto] || p.foto;
  for (const m of D.mensagens) m.foto = FOTOS_DEMO[m.foto] || m.foto;
}
function centavos(v) {
  let t = String(v ?? '').replace(/[R$\s]/g, ''); if (!t) return 0;
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.'); else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, '');
  return /^\d{1,9}(\.\d+)?$/.test(t) ? Math.round(t * 100) : falha(`Valor inválido: ${v}`);
}
const inteiro = (v, min = 0) => { const n = Number(v || 0); return Number.isInteger(n) && n >= min ? n : falha(`Informe um número inteiro a partir de ${min}.`); };
function movimentar(id, tipo, qtd, motivo = '') {
  const p = achar('produtos', id), saldo = {entrada: p.estoque + qtd, saida: p.estoque - qtd, ajuste: qtd}[tipo];
  if (saldo < 0) falha(`Estoque insuficiente de ${p.nome}: há ${p.estoque} e foram pedidas ${qtd}.`);
  p.estoque = saldo; D.movimentos.push({id: novoId('movimentos'), produto_id: p.id, tipo, qtd, saldo, motivo, criado: agora()});
}
function mudarEtapa(c, e) { c.etapa = e; if (e === 'cliente') c.virou_cliente_em ||= agora(); }
const precoDe = (p, q) => p.preco_atacado && q >= p.qtd_atacado ? p.preco_atacado : p.preco;
function criarPedido(itens, cliente_id, conversa_id = null) {
  const prontos = Object.entries(itens).map(([id, qtd]) => { const p = achar('produtos', id), q = inteiro(qtd, 1); return {produto_id: p.id, nome: p.nome, qtd: q, preco: precoDe(p, q)}; });
  if (!prontos.length) falha('O pedido está vazio.');
  const o = {id: novoId('pedidos'), cliente_id, conversa_id, status: 'pendente', total: prontos.reduce((s, i) => s + i.qtd * i.preco, 0), criado: agora(), confirmado_em: null, itens: prontos};
  D.pedidos.push(o); return o;
}
function confirmarPedido(o) {
  for (const i of o.itens) { const p = achar('produtos', i.produto_id); if (p.estoque < i.qtd) falha(`Estoque insuficiente de ${p.nome}: há ${p.estoque} e foram pedidas ${i.qtd}.`); }
  o.itens.forEach(i => movimentar(i.produto_id, 'saida', i.qtd, `Pedido ${o.id}`)); o.status = 'confirmado'; o.confirmado_em = agora();
  const c = D.clientes.find(c => c.id === o.cliente_id); if (c) mudarEtapa(c, 'cliente');
}
function guardar(conv, de, texto, foto = '') { D.mensagens.push({id: novoId('mensagens'), conversa_id: conv.id, de, texto, foto, status: '', criado: agora()}); conv.atualizado = agora(); if (de === 'cliente') conv.nao_lidas++; }

// ---------------------------------------------------------------- robô
const SIN = R.SINONIMOS, VAZIAS = new Set(R.VAZIAS), VARIANTES = new Set(R.VARIANTES), MARCAS = new Set(R.MARCAS), PECAS = new Set(R.PECAS);
const normalizar = t => t.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
const palavras = t => normalizar(t).replace(/\b([a-z]{3,})(\d+)/g, '$1 $2').replace(/\b(\d+)([a-z]{3,})\b/g, '$1 $2').replace(/\b([asmjgk]) (\d{1,3})\b/g, '$1$2').split(' ').map(p => Object.hasOwn(SIN, p) ? SIN[p] : p).join(' ').split(' ').filter(Boolean);
const ehModelo = p => VARIANTES.has(p) || /\d/.test(p);
function termosDe(t) {
  const s = [];
  for (const p of palavras(t)) if ((p === 'pro' && s.length && /\d/.test(s.at(-1))) || (p === 'se' && s.at(-1) === 'iphone') || !VAZIAS.has(p)) s.push(p);
  return s;
}
function indice(p) {
  const geral = palavras(`${p.nome} ${p.categoria} ${p.marca} ${p.qualidade}`), cod = normalizar(p.codigo).split(' '), ms = p.modelos.split(/[,;/\n]/).filter(m => m.trim());
  return ms.length ? ms.map(m => new Set([...geral.filter(x => !ehModelo(x)), ...cod, ...palavras(m)])) : [new Set([...geral, ...cod])];
}
function distancia(a, b) { let l = [...Array(b.length + 1).keys()]; for (let i = 1; i <= a.length; i++) { const n = [i]; for (let j = 1; j <= b.length; j++) n[j] = Math.min(n[j - 1] + 1, l[j] + 1, l[j - 1] + (a[i - 1] !== b[j - 1])); l = n; } return l[b.length]; }
function buscar(texto) {
  let termos = termosDe(texto); if (!termos.length) return [[], []];
  const ps = ativos(), ex = ps.filter(p => normalizar(p.codigo) === normalizar(texto)); if (ex.length) return [ex, termos];
  const ind = ps.map(p => [p, indice(p)]), voc = new Set(ind.flatMap(([, ms]) => ms.flatMap(m => [...m]))), cats = new Set(ps.flatMap(p => palavras(p.categoria)));
  if (termos.length > 1 && /^\d+$/.test(termos[0]) && cats.has(termos[1])) termos = termos.slice(1);
  const limpos = [];
  for (const t of termos) {
    if (voc.has(t)) limpos.push(t);
    else if (ehModelo(t) || MARCAS.has(t) || PECAS.has(t)) return [[], termos];
    else if (t.length > 4) { const perto = [...voc].filter(v => !ehModelo(v) && distancia(t, v) <= (t.length > 6 ? 2 : 1)).sort((a, b) => distancia(t, a) - distancia(t, b))[0]; if (perto) limpos.push(perto); }
  }
  const r = [];
  for (const [p, ms] of ind) { const s = ms.filter(m => limpos.length && limpos.every(l => m.has(l))).map(m => m.size); if (s.length) r.push([p.estoque === 0 ? 1 : 0, Math.min(...s), p.preco, p.id, p]); }
  r.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2] || a[3] - b[3]);
  return [r.map(x => x[4]), termos];
}
const fala = (texto, foto = '') => ({texto, foto});
const vivo = id => D.produtos.find(p => p.id == id && p.ativo);
function ficha(p, n) {
  let t = (n ? n + ') ' : '') + p.nome; if (p.qualidade && !normalizar(p.nome).includes(normalizar(p.qualidade))) t += ' - ' + p.qualidade;
  return `${t}\n${dinheiro(p.preco)}${p.preco_atacado ? `\nAtacado: ${dinheiro(p.preco_atacado)} a partir de ${p.qtd_atacado} un.` : ''}\n${!p.estoque ? 'Sem estoque no momento' : p.estoque <= 3 ? 'Últimas unidades' : 'Disponível'}`;
}
function mostrarLote(e) {
  const {resultados: ids, pagina: ini} = e, lote = ids.slice(ini, ini + POR_VEZ).map(vivo).filter(Boolean);
  if (!lote.length) return [fala('Esses produtos não estão mais disponíveis. Qual peça você procura?')];
  const fs = lote.map((p, i) => fala(ficha(p, ids.length > 1 && ini + i + 1), p.foto)); let fim;
  if (ids.length === 1) { if (lote[0].estoque) { e.escolhido = ids[0]; fim = 'Quantas unidades você quer?'; } else fim = 'Anotei o seu interesse. Digite ATENDENTE se quiser saber quando chega.'; }
  else { fim = 'Digite o número da opção que você quer.'; const r = ids.length - ini - POR_VEZ; if (r > 0) fim += ` Há mais ${r}: digite MAIS, ou me diga o modelo exato.`; }
  fs.at(-1).texto += '\n\n' + fim; return fs;
}
function carrinho(e) {
  let total = 0; const l = [];
  for (const [id, q] of Object.entries(e.carrinho || {})) { const p = vivo(id); if (!p) { delete e.carrinho[id]; continue; } const v = precoDe(p, q) * q; total += v; l.push(`${q} x ${p.nome} = ${dinheiro(v)}`); }
  return l.length ? [...l, `Total: ${dinheiro(total)}`].join('\n') : '';
}
function adicionar(e, id, q) {
  const p = vivo(id); if (!p) { delete e.escolhido; return [fala('Esse produto não está mais disponível. Qual peça você procura?')]; }
  const c = e.carrinho ||= {}, ja = c[id] || 0;
  if (q < 1) return [fala('Informe uma quantidade a partir de 1.')];
  if (q + ja > p.estoque) return [fala(`No momento temos ${p.estoque} unidade(s) de ${p.nome}${ja ? ` (já há ${ja} no seu pedido)` : ''}. Quantas você quer?`)];
  c[id] = ja + q; delete e.escolhido;
  return [fala(`Adicionado ao pedido:\n${carrinho(e)}\n\nDigite FINALIZAR para enviar o pedido ou escreva outra peça.`)];
}
function fechar(conv, e) {
  const r = carrinho(e); if (!r) return [fala('Seu pedido está vazio. Qual peça e modelo você procura?')];
  const o = criarPedido(e.carrinho, conv.cliente_id, conv.id); conv.estado = {};
  return [fala(`Pedido ${o.id} enviado.\n${r}\n\nNossa equipe vai conferir o estoque e combinar o pagamento e a entrega com você.`)];
}
function humano(conv, t = 'Certo. Vou chamar um atendente. Ele responde por aqui.') { conv.modo = 'humano'; return [fala(t)]; }
function pensar(conv, texto) {
  const t = normalizar(texto), e = conv.estado;
  if (/\b(atendente|humano|vendedor|vendedora|falar com (alguem|uma pessoa))\b/.test(t)) { delete e.aguardando; return humano(conv); }
  if (/^(cancelar|cancela|limpar|esvaziar)( (o |meu )?(pedido|carrinho))?$/.test(t)) { conv.estado = {}; return [fala('Pronto, limpei o pedido em aberto. Para cancelar um pedido já enviado, digite ATENDENTE.')]; }
  if (e.aguardando === 'nome') { if (t.length < 2) return [fala('Não entendi o nome. Pode escrever de novo?')]; e.nome = texto.trim().slice(0, 80); e.aguardando = 'telefone'; return [fala('Qual é o seu WhatsApp, com DDD?')]; }
  if (e.aguardando === 'telefone') {
    const f = foneDe(texto); if (!/^55\d{10,11}$/.test(f)) return [fala('Esse número parece incompleto. Escreva com DDD, por exemplo: 11 91234-5678.')];
    let c = D.clientes.find(c => c.telefone && c.telefone.slice(0, 4) === f.slice(0, 4) && c.telefone.slice(-8) === f.slice(-8));
    if (!c) D.clientes.push(c = {id: novoId('clientes'), nome: e.nome, telefone: f, cidade: '', tipo: '', origem: 'Chat do site', etapa: 'novo', proximo_contato: '', notas: '', virou_cliente_em: null, criado: agora()});
    conv.cliente_id = c.id; conv.nome = e.nome; return fechar(conv, e);
  }
  if (!t || /^(oi+|ola|opa|e ai|bom dia|boa tarde|boa noite|menu|inicio|comecar|tudo bem| )+$/.test(t)) return [fala(`Olá! Aqui é o atendimento automático da ${D.config.empresa}.\nEscreva a peça e o modelo, por exemplo: tela iPhone 11.\nPara falar com uma pessoa, digite ATENDENTE.`)];
  if (/^(quero )?(finalizar|finaliza|fechar|fecha|concluir)( (o |meu )?pedido)?$/.test(t)) {
    if (!carrinho(e)) return [fala('Seu pedido está vazio. Qual peça e modelo você procura?')];
    if (conv.cliente_id) return fechar(conv, e);
    e.aguardando = e.nome ? 'telefone' : 'nome'; return [fala(e.nome ? 'Qual é o seu WhatsApp, com DDD?' : 'Para enviar o pedido, qual é o seu nome ou o da sua loja?')];
  }
  if (/^(ver )?(o |meu )?(carrinho|pedido)$/.test(t)) { const r = carrinho(e); return [fala(r ? `${r}\n\nDigite FINALIZAR para enviar.` : 'Seu pedido está vazio.')]; }
  if (/^(muito )?(obrigad[oa]|valeu|ok|certo|beleza|blz|tchau)( (muito )?obrigad[oa])?$/.test(t)) return [fala('Eu que agradeço. Se precisar de outra peça, é só escrever.')];
  const res = e.resultados || [], n = t.match(/^(?:quero |me ve |pode ser |opcao |manda )?(?:o |a |as |os )?(?:opcao |numero )?(\d{1,4})(?: x| un| unid| unidades?| pecas?)?$/);
  if (n) {
    if (e.escolhido) return adicionar(e, e.escolhido, +n[1]);
    if (+n[1] >= 1 && +n[1] <= res.length) { const p = vivo(res[n[1] - 1]); if (p?.estoque) { e.escolhido = p.id; return [fala(`${p.nome}, ${dinheiro(p.preco)} cada. Quantas unidades?`)]; } return [fala('Essa opção está sem estoque. Escolha outra ou digite ATENDENTE.')]; }
  }
  if (['mais', 'ver mais', 'mostrar mais'].includes(t) && res.length) { if (e.pagina + POR_VEZ >= res.length) return [fala('Essas são todas as opções. Digite o número da que você quer ou escreva outra peça.')]; e.pagina += POR_VEZ; return mostrarLote(e); }
  const [ps, termos] = buscar(texto), assunto = Object.keys(R.ASSUNTOS).find(a => new RegExp(R.ASSUNTOS[a]).test(t));
  if (assunto && (!ps.length || !termos.some(ehModelo))) return D.config[assunto] ? [fala(D.config[assunto])] : humano(conv, 'Vou pedir para um atendente responder essa. Ele fala com você por aqui.');
  delete e.escolhido;
  if (!ps.length) { delete e.resultados; if (termos.length) D.procuras.push({termo: termos.join(' ').slice(0, 80), motivo: 'não encontrado', criado: agora()}); return [fala('Não encontrei essa peça no cadastro. Escreva só a peça e o modelo, um por vez, por exemplo: bateria A12. Se preferir, digite ATENDENTE.')]; }
  if (!ps[0].estoque) D.procuras.push({termo: ps[0].nome, motivo: 'sem estoque', criado: agora()});
  e.resultados = ps.slice(0, 30).map(p => p.id); e.pagina = 0; return mostrarLote(e);
}

// ---------------------------------------------------------------- números
const somarMes = (m, n) => { const t = m.slice(0, 4) * 12 + +m.slice(5) - 1 + n; return `${Math.floor(t / 12)}-${p2(t % 12 + 1)}`; };
function projetar() {
  const atual = agora().slice(0, 7), por = {}, et = {};
  for (const c of D.clientes) { et[c.etapa] = (et[c.etapa] || 0) + 1; if (c.virou_cliente_em) { const m = c.virou_cliente_em.slice(0, 7); por[m] = (por[m] || 0) + 1; } }
  const h = []; for (let m = Object.keys(por).sort()[0] || atual; m < atual; m = somarMes(m, 1)) h.push({mes: m, novos: por[m] || 0});
  let proj = null;
  if (h.length >= 3) {
    const v = h.slice(-6).map(x => x.novos), n = v.length, mx = (n - 1) / 2, my = v.reduce((a, b) => a + b) / n, k = v.reduce((s, y, x) => s + (x - mx) * (y - my), 0) / v.reduce((s, _, x) => s + (x - mx) ** 2, 0), mg = Math.sqrt(v.reduce((s, y, x) => s + (y - my - k * (x - mx)) ** 2, 0) / Math.max(n - 2, 1));
    proj = [0, 1, 2].map(i => { const c = Math.max(0, my + k * (n + i - mx)); return {mes: somarMes(atual, i), esperado: Math.round(c), minimo: Math.max(0, Math.round(c - mg)), maximo: Math.round(c + mg)}; });
  }
  const g = et.cliente || 0, pd = et.perdido || 0, ab = (et.novo || 0) + (et.contato || 0) + (et.proposta || 0), taxa = g + pd >= 10 && pd ? g / (g + pd) : null;
  return {historico: h.slice(-12), mes_atual: atual, atual: por[atual] || 0, projecao: proj, etapas: et, abertos: ab, taxa, do_funil: taxa === null ? null : Math.round(ab * taxa)};
}
function resumir() {
  const mes = agora().slice(0, 7), ok = D.pedidos.filter(o => o.status === 'confirmado'), doMes = ok.filter(o => o.confirmado_em >= mes), v30 = {}, pr = {}, mv = {}, ct = {}, dias = [], passado = somarMes(mes, -1);
  for (let n = 29; n >= 0; n--) { const dia = diasAtras(n).slice(0, 10); dias.push({dia, total: ok.filter(o => o.confirmado_em.startsWith(dia)).reduce((s, o) => s + o.total, 0)}); }
  ok.filter(o => o.confirmado_em >= diasAtras(30)).forEach(o => o.itens.forEach(i => { const p = achar('produtos', i.produto_id); for (const [m, k] of [[mv, p.nome], [ct, p.categoria || 'Outros']]) { const x = m[k] ||= {nome: k, qtd: 0, total: 0, foto: p.foto}; x.qtd += i.qtd; x.total += i.qtd * i.preco; } }));
  const rank = m => Object.values(m).sort((a, b) => b.total - a.total).slice(0, 6);
  ok.filter(o => o.confirmado_em >= diasAtras(30)).forEach(o => o.itens.forEach(i => v30[i.produto_id] = (v30[i.produto_id] || 0) + i.qtd));
  for (const x of D.procuras) { const k = x.termo + x.motivo; (pr[k] ||= {termo: x.termo, motivo: x.motivo, vezes: 0}).vezes++; }
  return {dias, mais_vendidos: rank(mv), categorias: rank(ct), meta: +D.config.meta, mes_anterior: ok.filter(o => o.confirmado_em >= passado && o.confirmado_em <= passado + agora().slice(7)).reduce((s, o) => s + o.total, 0),
    vendas: doMes.length, faturado: doMes.reduce((s, o) => s + o.total, 0), margem: doMes.reduce((s, o) => s + o.itens.reduce((a, i) => a + i.qtd * (i.preco - achar('produtos', i.produto_id).custo), 0), 0),
    pendentes: D.pedidos.filter(o => o.status === 'pendente').length, aguardando: D.conversas.filter(c => c.modo === 'humano' && c.nao_lidas).length, novos: D.clientes.filter(c => c.virou_cliente_em >= mes).length, estoque_custo: ativos().reduce((s, p) => s + p.estoque * p.custo, 0),
    reposicao: ativos().map(p => ({...p, vendidos30: v30[p.id] || 0, sugestao: Math.max(0, (v30[p.id] || 0) + p.minimo - p.estoque)})).filter(p => p.estoque <= p.minimo || p.estoque < p.vendidos30).sort((a, b) => !b.estoque - !a.estoque || b.sugestao - a.sugestao),
    procuras: Object.values(pr).sort((a, b) => b.vezes - a.vezes).slice(0, 10), whatsapp: {ativo: false, enviadas: 0, limite: '1000'}};
}

// ---------------------------------------------------------------- rotas
const novaConversa = () => ({id: novoId('conversas'), canal: 'site', chave: 'demo-' + Date.now(), cliente_id: null, nome: '', modo: 'robo', estado: {}, nao_lidas: 0, atualizado: agora()});
const paraCliente = (c, depois) => D.mensagens.filter(m => m.conversa_id === c.id && m.id > depois);
const ROTAS = [
  ['loja', () => ({empresa: D.config.empresa, logo: !!D.logo})],
  ['loja/produtos(?:\\?busca=(.*))?', (d, q) => (q ? buscar(decodeURIComponent(q))[0] : ativos().sort((a, b) => !a.estoque - !b.estoque || a.categoria.localeCompare(b.categoria) || a.nome.localeCompare(b.nome))).map(p => ({...p, situacao: !p.estoque ? 'zerado' : p.estoque <= 3 ? 'ultimas' : 'disponivel'}))],
  ['loja/pedido', d => {
    const nome = d.nome.trim(), f = foneDe(d.telefone); if (nome.length < 2) falha('Informe o seu nome ou o da loja.'); if (!/^55\d{10,11}$/.test(f)) falha('Informe o WhatsApp com DDD.');
    for (const i of d.itens) { const p = achar('produtos', i.id); if (i.qtd > p.estoque) falha(`${p.nome}: no momento temos ${p.estoque} unidade(s).`); }
    let c = D.conversas.find(c => c.chave === d.token), k = D.clientes.find(k => k.telefone === f);
    if (!c) D.conversas.push(c = novaConversa());
    if (!k) D.clientes.push(k = {id: novoId('clientes'), nome, telefone: f, cidade: '', tipo: '', origem: 'Loja online', etapa: 'novo', proximo_contato: '', notas: '', virou_cliente_em: null, criado: agora()});
    c.cliente_id = k.id; const o = criarPedido(Object.fromEntries(d.itens.map(i => [i.id, i.qtd])), k.id, c.id);
    guardar(c, 'robo', `Recebemos o pedido ${o.id}. Vamos conferir o estoque e combinar o pagamento e a entrega com você por aqui ou pelo WhatsApp.`); return {id: o.id, token: c.chave};
  }],
  ['loja/novas', d => { const c = D.conversas.find(c => c.chave === d.token); return c ? paraCliente(c, d.depois) : []; }],
  ['loja/mensagem', d => {
    let c = D.conversas.find(c => c.chave === d.token);
    if (!c) D.conversas.push(c = novaConversa());
    guardar(c, 'cliente', d.texto.trim().slice(0, 500)); if (c.modo === 'robo') pensar(c, d.texto).forEach(f => guardar(c, 'robo', f.texto, f.foto));
    return {token: c.chave, mensagens: paraCliente(c, d.depois)};
  }],
  ['resumo', resumir], ['projecao', projetar],
  ['avisos', () => ({mensagens: D.conversas.reduce((s, c) => s + c.nao_lidas, 0), pedidos: D.pedidos.filter(o => o.status === 'pendente').length})],
  ['produtos', d => d ? salvarProduto(d) : ativos().sort((a, b) => a.nome.localeCompare(b.nome))],
  ['produtos/importar', () => falha('A importação funciona no sistema instalado. Esta página é só uma demonstração.')],
  ['produtos/(\\d+)', (d, id) => salvarProduto(d, achar('produtos', id))],
  ['produtos/(\\d+)/movimentos', (d, id) => D.movimentos.filter(m => m.produto_id == id).reverse()],
  ['produtos/(\\d+)/movimento', (d, id) => movimentar(id, d.tipo, inteiro(d.qtd, d.tipo === 'ajuste' ? 0 : 1), d.motivo)],
  ['produtos/(\\d+)/excluir', (d, id) => { achar('produtos', id).ativo = 0; }],
  ['clientes', d => d ? salvarCliente(d) : D.clientes.map(c => { const o = D.pedidos.filter(o => o.cliente_id === c.id && o.status === 'confirmado'); return {...c, compras: o.length, total: o.reduce((s, x) => s + x.total, 0), ultima: o.map(x => x.confirmado_em).sort().at(-1)}; }).reverse()],
  ['clientes/(\\d+)', (d, id) => salvarCliente(d, achar('clientes', id))],
  ['clientes/(\\d+)/etapa', (d, id) => mudarEtapa(achar('clientes', id), d.etapa)],
  ['clientes/(\\d+)/excluir', (d, id) => { D.clientes = D.clientes.filter(c => c.id != id); D.conversas = D.conversas.filter(c => c.cliente_id != id); D.pedidos.forEach(o => { if (o.cliente_id == id) o.cliente_id = null; }); }],
  ['pedidos', d => {
    if (!d) return D.pedidos.map(o => { const c = D.clientes.find(c => c.id === o.cliente_id); return {...o, cliente: c?.nome, telefone: c?.telefone}; }).reverse();
    const it = {}; d.itens.forEach(i => it[i.produto_id] = (it[i.produto_id] || 0) + inteiro(i.qtd, 1)); const o = criarPedido(it, d.cliente_id);
    if (d.confirmar) try { confirmarPedido(o); } catch (e) { D.pedidos.pop(); throw e; }
  }],
  ['pedidos/(\\d+)/confirmar', (d, id) => confirmarPedido(achar('pedidos', id))],
  ['pedidos/(\\d+)/cancelar', (d, id) => { const o = achar('pedidos', id); if (o.status === 'confirmado') o.itens.forEach(i => movimentar(i.produto_id, 'entrada', i.qtd, `Cancelamento do pedido ${id}`)); o.status = 'cancelado'; }],
  ['conversas', () => D.conversas.map(c => { const k = D.clientes.find(k => k.id === c.cliente_id); return {...c, nome: k?.nome || c.nome || 'Visitante ' + c.id, telefone: k?.telefone, ultima: D.mensagens.filter(m => m.conversa_id === c.id).at(-1)?.texto}; }).sort((a, b) => (b.modo === 'humano' && b.nao_lidas > 0) - (a.modo === 'humano' && a.nao_lidas > 0) || b.atualizado.localeCompare(a.atualizado))],
  ['conversas/(\\d+)', (d, id) => { achar('conversas', id).nao_lidas = 0; return D.mensagens.filter(m => m.conversa_id == id); }],
  ['conversas/(\\d+)/modo', (d, id) => { achar('conversas', id).modo = d.modo; }],
  ['conversas/(\\d+)/responder', (d, id) => { const c = achar('conversas', id), p = d.produto_id && achar('produtos', d.produto_id); let t = d.texto.trim(); if (p) t = ficha(p) + (t ? '\n\n' + t : ''); if (!t) falha('Escreva uma mensagem.'); c.modo = 'humano'; guardar(c, 'humano', t, p ? p.foto : ''); }],
  ['gestaoclick/.*', () => falha('A leitura funciona só no sistema instalado.')],
  ['ajustes', d => { if (d?.gc_token) falha('Esta é a demonstração. A leitura do GestãoClick funciona só no sistema instalado.'); if (!d) return {...D.config, exemplo: true, logo: !!D.logo}; if ('meta' in d) d.meta = centavos(d.meta); for (const k in D.config) if (k in d && !k.startsWith('wa_')) D.config[k] = d[k]; }],
  ['logo', d => { D.logo = d.imagem; $loja('#l-logo').src = d.imagem; $loja('#l-logo').hidden = false; }],
  ['senha', () => falha('A troca de senha funciona no sistema instalado.')],
].map(([r, f]) => [new RegExp(`^/api/${r}$`), f]);
function salvarProduto(d, p) {
  if (!d.codigo?.trim() || !d.nome?.trim()) falha('Código e nome são obrigatórios.');
  if (D.produtos.some(x => x !== p && x.codigo.toLowerCase() === d.codigo.trim().toLowerCase())) falha(`Já existe um produto com o código ${d.codigo}.`);
  const preco = centavos(d.preco), custo = centavos(d.custo), minimo = inteiro(d.minimo); if (!preco) falha('Informe o preço de venda.');
  const preco_atacado = centavos(d.preco_atacado), qtd_atacado = inteiro(d.qtd_atacado);
  if (!preco_atacado !== !qtd_atacado || preco_atacado > preco || qtd_atacado === 1) falha('Atacado: informe o preço (menor que o normal) e a quantidade mínima (2 ou mais), ou deixe os dois vazios.');
  const novo = !p; if (novo) D.produtos.push(p = {id: novoId('produtos'), estoque: 0, foto: '', ativo: 1});
  for (const k of ['codigo', 'nome', 'categoria', 'marca', 'modelos', 'qualidade', 'local']) p[k] = (d[k] || '').trim();
  Object.assign(p, {preco, custo, minimo, preco_atacado, qtd_atacado}); if (d.foto_nova) p.foto = d.foto_nova; if (novo && +d.estoque) movimentar(p.id, 'entrada', inteiro(d.estoque), 'Estoque inicial');
}
function salvarCliente(d, c) {
  if (!d.nome?.trim()) falha('Informe o nome.'); if (!c) D.clientes.push(c = {id: novoId('clientes'), virou_cliente_em: null, criado: agora()});
  for (const k of ['nome', 'cidade', 'tipo', 'origem', 'proximo_contato', 'notas']) c[k] = (d[k] || '').trim(); c.telefone = foneDe(d.telefone); mudarEtapa(c, d.etapa || 'novo');
}
async function demoFetch(caminho, o) {
  try {
    const [r, f] = ROTAS.find(([r]) => r.test(caminho)) || falha('Não encontrado.');
    const s = structuredClone(f(o?.body && JSON.parse(o.body), ...caminho.match(r).slice(1)) ?? {ok: true});
    return {ok: true, status: 200, json: async () => s};
  } catch (e) { return {ok: false, status: 400, json: async () => ({erro: e.message})}; }
}
function luz(c) { return [1, 3, 5].reduce((s, i, n) => { const v = parseInt(c.slice(i, i + 2), 16) / 255; return s + [.2126, .7152, .0722][n] * (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); }, 0); }
function demoMarca() {
  const c = D.config.cor, r = document.documentElement.style; let t = c;
  while (1.05 / (luz(t) + .05) < 5.5) t = '#' + [1, 3, 5].map(i => Math.floor(parseInt(t.slice(i, i + 2), 16) * .92).toString(16).padStart(2, '0')).join('');
  r.setProperty('--marca', c); r.setProperty('--sobre-marca', 1.05 / (luz(c) + .05) >= 4.5 ? '#fff' : '#111'); r.setProperty('--marca-texto', t); $loja('#l-empresa').textContent = D.config.empresa;
}
function $loja(s) { return document.querySelector('#cliente').querySelector(s); }
function demoVer(v) {
  document.querySelector('#painel').hidden = v !== 'painel'; document.querySelector('#cliente').hidden = v === 'painel';
  document.querySelectorAll('.barra button').forEach(b => b.toggleAttribute('aria-current', b.dataset.ver === v));
  scrollTo(0, 0); if (v === 'painel') ir(tela); else lojaAtualizar();
}
