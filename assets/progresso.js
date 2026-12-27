// O que a pessoa já leu e a trilha que ela segue. Fica só neste navegador. As trilhas vêm de trilhas.js, gerado de trilhas.yaml.
const Progresso = (() => {
  const memoria = {}; // quando o navegador não deixa guardar, a marca vale só enquanto a página está aberta
  let perde = false;
  const le = (chave, vazio) => { try { return JSON.parse(perde ? memoria[chave] ?? null : localStorage.getItem(chave)) ?? vazio; } catch { return vazio; } };
  function guarda(chave, valor) {
    if (!perde) {
      try { localStorage.setItem(chave, JSON.stringify(valor)); return; } catch { /* bloqueado ou cheio: segue na memória */ }
      ['lidas', 'trilha', 'passo'].forEach(c => { memoria[c] = JSON.stringify(le(c, null)); });
      perde = true;
    }
    memoria[chave] = JSON.stringify(valor);
  }
  const avisa = () => dispatchEvent(new Event('progresso'));

  const lidas = () => { const v = le('lidas', []); return new Set(Array.isArray(v) ? v : []); };
  function marca(ids, leu) {
    const todas = lidas();
    ids.forEach(i => leu ? todas.add(i) : todas.delete(i));
    guarda('lidas', [...todas]); avisa();
  }
  const trilha = () => TRILHAS.find(t => t.id === le('trilha', '')) || null;
  function segue(id) {
    if (le('trilha', '') === id) return;
    guarda('trilha', id); guarda('passo', ''); avisa();
  }
  // Marca pela própria aula. O passo é a última lida assim: quem pula aulas da trilha continua dali, e não do começo.
  function conclui(ids, leu) {
    const t = trilha(), daTrilha = t && t.aulas.find(a => ids.includes(a.id));
    if (daTrilha && leu) guarda('passo', daTrilha.id);
    else if (ids.includes(le('passo', ''))) guarda('passo', '');
    marca(ids, leu);
  }
  function apaga() { guarda('lidas', []); guarda('trilha', ''); guarda('passo', ''); avisa(); }

  // A próxima que falta ler, a partir do lugar em que a pessoa está. Sem nenhuma à frente, volta às que ficaram para trás.
  function proxima(t, ids = t === trilha() ? [le('passo', '')] : []) {
    const aqui = t.aulas.findIndex(a => ids.includes(a.id)), feitas = lidas();
    return [...t.aulas.slice(aqui + 1), ...t.aulas.slice(0, aqui + 1)].find(a => !feitas.has(a.id) && !ids.includes(a.id)) || null;
  }
  const quantas = t => { const feitas = lidas(); return t.aulas.filter(a => feitas.has(a.id)).length; };

  addEventListener('storage', e => { if (e.key === 'lidas' || e.key === 'trilha' || e.key === 'passo' || e.key === null) avisa(); }); // mudou em outra aba
  addEventListener('pageshow', e => { if (e.persisted) avisa(); }); // voltou pelo botão do navegador
  return { perde: () => perde, lidas, marca, conclui, trilha, segue, apaga, proxima, quantas };
})();

addEventListener('DOMContentLoaded', () => {
  const todos = seletor => [...document.querySelectorAll(seletor)], conta = t => `${Progresso.quantas(t)} de ${t.aulas.length} aulas lidas`;
  const fim = document.querySelector('.leitura'), ids = fim ? fim.dataset.aulas.split(' ') : [];

  function mostra() {
    const lidas = Progresso.lidas();
    if (fim) {
      const leu = ids.every(i => lidas.has(i)), t = Progresso.trilha(), lugar = t ? t.aulas.findIndex(a => ids.includes(a.id)) : -1;
      const botao = fim.querySelector('button'), passo = fim.querySelector('.na-trilha'), base = fim.dataset.base;
      fim.hidden = false;
      botao.setAttribute('aria-pressed', leu);
      botao.textContent = leu ? '✓ Aula lida' : 'Marcar como lida';
      passo.hidden = lugar < 0;
      if (lugar >= 0) {
        const p = Progresso.proxima(t, ids), elo = (texto, url) => Object.assign(document.createElement('a'), { textContent: texto, href: base + url });
        const linha = document.createElement('span');
        linha.append('Trilha ', elo(t.nome, `trilhas/${t.id}/`), `, aula ${lugar + 1} de ${t.aulas.length}`);
        passo.replaceChildren(linha, p ? Object.assign(elo(`Próxima da trilha: ${p.nome}`, p.url), { className: 'prox-trilha' }) : leu ? 'Você leu todas as aulas desta trilha.' : 'Esta é a última que falta.');
      }
    }
    todos('[data-marca]').forEach(c => { c.hidden = false; c.checked = lidas.has(c.dataset.marca); });
    todos('[data-trilha]').forEach(el => {
      const t = TRILHAS.find(x => x.id === el.dataset.trilha), feitas = Progresso.quantas(t), barra = el.querySelector('progress'), continua = el.querySelector('.continua');
      barra.max = t.aulas.length; barra.value = feitas;
      el.querySelector('.conta').textContent = feitas === t.aulas.length ? `Trilha completa: ${conta(t)}` : conta(t);
      const p = Progresso.proxima(t) || t.aulas[0];
      continua.href = continua.dataset.base + p.url;
      continua.textContent = !feitas ? `Começar: ${p.nome}` : feitas === t.aulas.length ? `Rever: ${p.nome}` : `Continuar: ${p.nome}`;
      el.querySelector('.situacao').hidden = false;
    });
    todos('.apaga-progresso').forEach(b => { b.hidden = !lidas.size; });
    todos('.nao-guarda').forEach(p => { p.hidden = !Progresso.perde(); });
  }

  // Abrir uma aula pela página de uma trilha passa a segui-la, também quando a aula abre em outra aba.
  const veio = fim && document.referrer.startsWith(location.origin) && document.referrer.match(/\/trilhas\/([\w-]+)\/$/);
  if (veio && TRILHAS.some(t => t.id === veio[1] && t.aulas.some(a => ids.includes(a.id)))) Progresso.segue(veio[1]);

  if (fim) fim.querySelector('button').addEventListener('click', e => Progresso.conclui(ids, e.target.getAttribute('aria-pressed') !== 'true'));
  document.addEventListener('change', e => {
    if (!e.target.dataset.marca) return;
    Progresso.segue(e.target.dataset.da);
    Progresso.marca([e.target.dataset.marca], e.target.checked);
  });
  const abriu = e => { const elo = e.target.closest('[data-segue]'); if (elo) Progresso.segue(elo.dataset.segue); };
  document.addEventListener('auxclick', abriu);
  document.addEventListener('click', e => {
    abriu(e);
    if (!e.target.closest('.apaga-progresso') || !confirm('Apagar todas as aulas marcadas como lidas neste navegador?')) return;
    Progresso.apaga();
    document.querySelector('.continua').focus(); // o botão some, e o foco do teclado não pode sumir junto
  });
  addEventListener('progresso', mostra);
  mostra();
});
