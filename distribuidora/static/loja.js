const $ = s => document.querySelector(s);
let token = localStorage.getItem('conversa') || '', ultimo = 0, ocupado = false;

async function api(caminho, corpo) {
  const r = await fetch(caminho, corpo && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.erro);
  return d;
}
function mostrar(de, texto, foto) {
  const m = document.createElement('div');
  m.className = 'msg' + (de === 'cliente' ? ' eu' : '');
  if (foto) { const i = new Image(); i.onload = descer; i.src = '/fotos/' + foto; i.alt = 'Foto: ' + texto.split('\n')[0]; m.append(i); }
  m.append(texto);
  $('#msgs').append(m);
  descer();
}
const descer = () => $('#msgs').scrollTop = 1e9;
function receber(lista) {
  for (const m of lista) if (m.id > ultimo) { ultimo = m.id; mostrar(m.de, m.texto, m.foto); }
}
async function enviar(texto) {
  if (ocupado) return;
  ocupado = true; $('#erro').textContent = '';
  try {
    const r = await api('/api/loja/mensagem', {token, texto, depois: ultimo});
    token = r.token; localStorage.setItem('conversa', token);
    receber(r.mensagens); $('#texto').value = '';
  } catch (e) { $('#erro').textContent = e.message || 'Sem conexão. Tente de novo.'; }
  ocupado = false; $('#texto').focus();
}
$('#f').onsubmit = e => { e.preventDefault(); enviar($('#texto').value); };
document.querySelectorAll('[data-t]').forEach(b => b.onclick = () => enviar(b.dataset.t));
async function atualizar() {
  if (token && !ocupado && !document.hidden) try { receber(await api('/api/loja/novas', {token, depois: ultimo})); } catch {}
}
(async () => {
  try { const {empresa, logo} = await api('/api/loja'); if (logo) { $('#logo').src = '/logo.png'; $('#logo').hidden = false; } $('#empresa').textContent = document.title = empresa; } catch {}
  await atualizar();
  if (!ultimo) mostrar('robo', 'Olá! Escreva a peça e o modelo que você procura.\nEu mostro a foto, o preço e se tem em estoque.');
  setInterval(atualizar, 4000);
})();
