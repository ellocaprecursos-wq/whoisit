const raiz = document.querySelector('#cliente'), $ = s => raiz.querySelector(s), $$ = s => [...raiz.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
const rs = c => (c / 100).toLocaleString('pt-BR', {style: 'currency', currency: 'BRL'});
const memoria = {ler(k) { try { return localStorage.getItem(k); } catch { return null; } }, gravar(k, v) { try { localStorage.setItem(k, v); } catch {} }};
let token = memoria.ler('conversa') || '', ultimo = 0, ocupado = false;
let todos = [], visiveis = [], categoria = '', sacola = JSON.parse(memoria.ler('sacola') || '{}');

async function api(caminho, corpo) {
  const r = await fetch(caminho, corpo && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.erro);
  return d;
}

// ---------------------------------------------------------------- vitrine
const precoPara = (p, q) => p.preco_atacado && q >= p.qtd_atacado ? p.preco_atacado : p.preco;
const foto = (p, classe) => p.foto ? `<img class="${classe}" src="/fotos/${esc(p.foto)}" alt="${esc(p.nome)}" loading="lazy">` : `<div class="${classe}">Sem foto</div>`;
function pintar() {
  const cats = [...new Set(visiveis.map(p => p.categoria).filter(Boolean))];
  if (!cats.includes(categoria)) categoria = '';
  $('#l-cats').innerHTML = ['', ...cats].map(c => `<button data-cat="${esc(c)}" aria-pressed="${c === categoria}">${esc(c || 'Todas')}</button>`).join('');
  $$('[data-cat]').forEach(b => b.onclick = () => { categoria = b.dataset.cat; pintar(); });
  const v = visiveis.filter(p => !categoria || p.categoria === categoria);
  $('#l-conta').textContent = v.length ? `${v.length} ${v.length === 1 ? 'peça' : 'peças'}` : 'Não encontramos essa peça. Tente só a peça e o modelo, ou fale com a gente pelo chat.';
  $('#l-grade').innerHTML = v.map(p => `<article class="prod">${foto(p, 'foto')}${p.situacao !== 'disponivel' ? `<span class="etq ${p.situacao === 'zerado' ? 'ru' : 'av'}">${p.situacao === 'zerado' ? 'Sem estoque' : 'Últimas unidades'}</span>` : ''}
    <div><strong>${esc(p.nome)}</strong><small>${esc([p.qualidade, p.modelos].filter(Boolean).join(' · '))}</small><span class="preco">${rs(p.preco)}</span>
    ${p.preco_atacado ? `<span class="atac">${rs(p.preco_atacado)} a partir de ${p.qtd_atacado} un.</span>` : ''}
    <div class="acoes"><button class="p" data-por="${p.id}" ${p.situacao === 'zerado' ? 'disabled' : ''}>${sacola[p.id] ? `No pedido: ${sacola[p.id]}` : 'Adicionar'}</button></div></div></article>`).join('');
  $$('[data-por]').forEach(b => b.onclick = () => { mudar(b.dataset.por, 1); });
}
async function buscar(q) {
  try { visiveis = q ? await api('/api/loja/produtos?busca=' + encodeURIComponent(q)) : todos; categoria = ''; pintar(); }
  catch (e) { $('#l-conta').textContent = e.message; }
}
let espera;
$('#l-busca').oninput = e => { clearTimeout(espera); espera = setTimeout(() => buscar(e.target.value.trim()), 300); };
$('#l-busca').onsubmit = async e => { e.preventDefault(); clearTimeout(espera); await buscar(e.target.q.value.trim()); $('#l-cats').scrollIntoView({block: 'start'}); };

// ---------------------------------------------------------------- pedido
function mudar(id, n) {
  sacola[id] = Math.min(9999, (sacola[id] || 0) + n); if (sacola[id] < 1) delete sacola[id];
  memoria.gravar('sacola', JSON.stringify(sacola)); contar(); pintar();
}
function contar() {
  const n = Object.values(sacola).reduce((a, b) => a + b, 0);
  $('#l-qtd').textContent = n; $('#l-qtd').hidden = !n;
}
function verSacola() {
  const j = $('#l-sacola'), itens = Object.entries(sacola).map(([id, q]) => [todos.find(p => p.id == id), q]).filter(([p]) => p);
  const antes = $('#l-pedir') ? new FormData($('#l-pedir')) : null;
  j.innerHTML = `<div class="topo"><h2 style="font-size:24px;margin:0">Meu pedido</h2><button data-x>Fechar</button></div>` + (itens.length ? itens.map(([p, q]) => `<div class="it">${foto(p, 'mini')}<div><strong>${esc(p.nome)}</strong><br><span class="qt"><button data-n="-1" data-id="${p.id}" aria-label="Diminuir">−</button><b>${q}</b><button data-n="1" data-id="${p.id}" aria-label="Aumentar">+</button></span></div>
    <div class="n"><b>${rs(precoPara(p, q) * q)}</b>${precoPara(p, q) < p.preco ? '<br><span class="atac">atacado</span>' : ''}</div></div>`).join('') +
    `<div class="topo" style="margin:18px 0"><span>Total</span><span class="preco">${rs(itens.reduce((s, [p, q]) => s + precoPara(p, q) * q, 0))}</span></div>
    <form id="l-pedir"><label>Seu nome ou da loja<input name="nome" required maxlength="80" autocomplete="organization" value="${esc(antes?.get('nome'))}"></label><label style="margin-top:10px">WhatsApp com DDD<input name="telefone" required inputmode="tel" autocomplete="tel" value="${esc(antes?.get('telefone'))}"></label><p class="erro" role="alert"></p><button class="p" style="width:100%">Enviar pedido</button></form><p class="f">O pagamento e a entrega são combinados depois.</p>`
    : '<p>Seu pedido está vazio. Adicione peças da loja.</p>');
  if (!j.open) j.showModal();
  j.querySelector('[data-x]').onclick = () => j.close();
  j.querySelectorAll('[data-n]').forEach(b => b.onclick = () => { mudar(b.dataset.id, +b.dataset.n); verSacola(); });
  if (itens.length) $('#l-pedir').onsubmit = async e => {
    e.preventDefault(); const f = e.target, b = f.querySelector('button'); b.disabled = true;
    try {
      const r = await api('/api/loja/pedido', {token, nome: f.nome.value, telefone: f.telefone.value, itens: itens.map(([p, q]) => ({id: p.id, qtd: q}))});
      token = r.token; memoria.gravar('conversa', token); sacola = {}; mudar(0, 0);
      j.innerHTML = `<h2 style="font-size:26px">Pedido ${r.id} enviado</h2><p>Vamos conferir o estoque e chamar você para combinar o pagamento e a entrega.</p><button class="p" data-x>Continuar vendo peças</button>`;
      j.querySelector('[data-x]').onclick = () => j.close(); atualizar();
    } catch (x) { f.querySelector('.erro').textContent = x.message; b.disabled = false; }
  };
}
$('#l-abrir').onclick = verSacola;
$('#l-sacola').onclick = e => { if (e.target === e.currentTarget && e.offsetX < 0) e.currentTarget.close(); };

// ---------------------------------------------------------------- chat
const descer = () => $('#l-msgs').scrollTop = 1e9;
function mostrar(de, texto, imagem) {
  const m = document.createElement('div');
  m.className = 'msg' + (de === 'cliente' ? ' eu' : '');
  if (imagem) { const i = new Image(); i.onload = descer; i.src = '/fotos/' + imagem; i.alt = 'Foto: ' + texto.split('\n')[0]; m.append(i); }
  m.append(texto); $('#l-msgs').append(m); descer();
}
function receber(lista) { for (const m of lista) if (m.id > ultimo) { ultimo = m.id; mostrar(m.de, m.texto, m.foto); } }
async function enviar(texto) {
  if (ocupado) return;
  ocupado = true; $('#l-erro').textContent = '';
  try {
    const r = await api('/api/loja/mensagem', {token, texto, depois: ultimo});
    token = r.token; memoria.gravar('conversa', token); receber(r.mensagens); $('#l-texto').value = '';
  } catch (e) { $('#l-erro').textContent = e.message || 'Sem conexão. Tente de novo.'; }
  ocupado = false; $('#l-texto').focus({preventScroll: true});
}
$('#l-f').onsubmit = e => { e.preventDefault(); enviar($('#l-texto').value); };
$$('[data-fala]').forEach(b => b.onclick = () => enviar(b.dataset.fala));
$('#l-chat').onclick = () => { $('#l-papo').hidden = false; $('#l-chat').hidden = true; descer(); $('#l-texto').focus({preventScroll: true}); };
$('#l-fechar').onclick = () => { $('#l-papo').hidden = true; $('#l-chat').hidden = false; $('#l-chat').focus(); };
async function atualizar() {
  if (token && !ocupado && !document.hidden) try { receber(await api('/api/loja/novas', {token, depois: ultimo})); } catch {}
}
(async () => {
  try {
    const {empresa, logo} = await api('/api/loja');
    $('#l-empresa').textContent = document.title = empresa;
    if (logo) { $('#l-logo').src = '/logo.png'; $('#l-logo').hidden = false; }
    visiveis = todos = await api('/api/loja/produtos');
    const vistas = new Set(), capa = todos.filter(p => p.foto && !vistas.has(p.categoria) && vistas.add(p.categoria)), meio = capa.findIndex(p => p.categoria === 'Tela');
    if (meio >= 0) capa.splice(1, 0, ...capa.splice(meio, 1)); capa.splice(3);
    $('#l-leque').innerHTML = capa.map(p => `<img src="/fotos/${esc(p.foto)}" alt="">`).join('');
    for (const id in sacola) if (!todos.some(p => p.id == id && p.situacao !== 'zerado')) delete sacola[id];
    contar(); pintar();
  } catch (e) { $('#l-conta').textContent = 'Não foi possível carregar os produtos. Atualize a página.'; }
  await atualizar();
  if (!ultimo) mostrar('robo', 'Olá! Escreva a peça e o modelo que você procura.\nEu mostro a foto, o preço e se tem em estoque.');
  setInterval(atualizar, 4000);
})();
