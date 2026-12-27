// O que a pessoa já leu e a trilha que ela segue. Fica só neste navegador. As trilhas vêm de trilhas.js, gerado de trilhas.yaml.
const Progresso = (() => {
  const le = (chave, vazio) => { try { return JSON.parse(localStorage.getItem(chave)) ?? vazio; } catch { return vazio; } };
  const guarda = (chave, valor) => { try { localStorage.setItem(chave, JSON.stringify(valor)); } catch { /* navegação privada: não guarda */ } };
  const avisa = () => dispatchEvent(new Event('progresso'));

  const lidas = () => { const v = le('lidas', []); return new Set(Array.isArray(v) ? v : []); };
  function marca(ids, leu) {
    const todas = lidas();
    ids.forEach(i => leu ? todas.add(i) : todas.delete(i));
    guarda('lidas', [...todas]); avisa();
  }
  const trilha = () => TRILHAS.find(t => t.id === le('trilha', '')) || null;
  const segue = id => { guarda('trilha', id); avisa(); };
  function apaga() { guarda('lidas', []); guarda('trilha', ''); avisa(); }

  // A próxima que falta ler, a partir do lugar em que a pessoa está. Sem nenhuma à frente, volta às que ficaram para trás.
  function proxima(t, ids = []) {
    const aqui = t.aulas.findIndex(a => ids.includes(a.id)), feitas = lidas();
    return [...t.aulas.slice(aqui + 1), ...t.aulas.slice(0, aqui + 1)].find(a => !feitas.has(a.id) && !ids.includes(a.id)) || null;
  }
  const quantas = t => { const feitas = lidas(); return t.aulas.filter(a => feitas.has(a.id)).length; };

  addEventListener('storage', e => { if (e.key === 'lidas' || e.key === 'trilha' || e.key === null) avisa(); }); // mudou em outra aba
  addEventListener('pageshow', e => { if (e.persisted) avisa(); }); // voltou pelo botão do navegador
  return { lidas, marca, trilha, segue, apaga, proxima, quantas };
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
  }

  if (fim) fim.querySelector('button').addEventListener('click', e => Progresso.marca(ids, e.target.getAttribute('aria-pressed') !== 'true'));
  document.addEventListener('change', e => { if (e.target.dataset.marca) Progresso.marca([e.target.dataset.marca], e.target.checked); });
  document.addEventListener('click', e => {
    const elo = e.target.closest('[data-segue]');
    if (elo) Progresso.segue(elo.dataset.segue); // abrir uma aula pela trilha passa a segui-la
    if (e.target.closest('.apaga-progresso') && confirm('Apagar todas as aulas marcadas como lidas neste navegador?')) Progresso.apaga();
  });
  addEventListener('progresso', mostra);
  mostra();
});
