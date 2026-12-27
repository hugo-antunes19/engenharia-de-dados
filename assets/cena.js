// Cenas (.cena): figuras em que a pessoa escolhe, toca e vê a consequência.
// O desenho, as contas e as frases ficam na página. Aqui ficam as peças comuns.
function cena(seletor) {
  const figura = document.querySelector(seletor), $ = s => figura.querySelector(s), tentativas = new Map();
  figura.hidden = false; // vem escondida no HTML, para não aparecer sem funcionar quando não há JavaScript
  $('.desenho').insertAdjacentHTML('afterend', '<div class="controles"></div><p class="fala" aria-live="polite"></p>');
  figura.querySelector('figcaption').insertAdjacentHTML('beforebegin', '<ul class="tentativas" aria-label="O que você já testou"></ul>');
  return {
    figura, $,
    escolha: nome => $(`[name=${nome}]:checked`).value,
    aoEscolher: faz => figura.addEventListener('change', e => { if (e.target.type === 'radio') faz(e.target.name); }),
    fala: texto => { if ($('.fala').textContent !== texto) $('.fala').textContent = texto; },
    // Uma linha por escolha testada. Repetir a escolha troca a linha dela.
    anota(chave, html) {
      tentativas.set(chave, html);
      $('.tentativas').innerHTML = [...tentativas.values()].map(t => `<li>${t}</li>`).join('');
    },
    botao(texto, clique, classe = '') {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = texto; b.className = classe; b.onclick = clique;
      $('.controles').append(b);
      return b;
    },
  };
}

// Cena que anda no tempo, com Tocar, Próximo passo e uma régua para arrastar.
// momentos() devolve [[minuto, frase, pausa]], em ordem: o primeiro é o começo e o último, o fim.
function cenaNoTempo(c, { nome, ritmo, momentos, desenha, terminou }) {
  const calmo = matchMedia('(prefers-reduced-motion: reduce)'), desenho = c.$('.desenho');
  let agora = 0, tocando = false, espera = 0, antes = 0;
  c.$('.fala').insertAdjacentHTML('afterend', '<label class="relogio">Hora <input type="range" step="0.5"></label>');
  const regua = c.$('.relogio input');

  function mostra(minuto, arrasta) {
    const lista = momentos(), fim = lista.at(-1)[0];
    agora = Math.min(fim, minuto);
    desenho.classList.toggle('arrasta', !!arrasta);
    desenha(agora);
    regua.min = lista[0][0]; regua.max = fim; regua.value = agora;
    regua.setAttribute('aria-valuetext', nome(agora));
    c.fala(lista.findLast(m => m[0] <= agora)[1]);
    if (agora >= fim) { para(); terminou(); }
  }
  function para() { tocando = false; clearTimeout(espera); cancelAnimationFrame(espera); tocar.textContent = 'Tocar'; }
  function anda(ms) {
    const ate = agora + Math.min(100, ms - antes) * ritmo / 1000, parada = momentos().find(m => m[2] && m[0] > agora && m[0] <= ate);
    antes = ms;
    mostra(parada ? parada[0] : ate);
    if (!tocando) return;
    if (parada) espera = setTimeout(() => { antes = performance.now(); espera = requestAnimationFrame(anda); }, 3200);
    else espera = requestAnimationFrame(anda);
  }
  const proximo = () => momentos().find(m => m[0] > agora + .01);
  function aosPulos() { espera = setTimeout(() => { mostra(proximo()[0]); if (tocando) aosPulos(); }, 4000); } // para quem pede menos movimento
  const doComeco = () => { para(); mostra(momentos()[0][0], true); };

  const tocar = c.botao('Tocar', () => {
    if (tocando) return para();
    if (!proximo()) mostra(momentos()[0][0], true);
    tocando = true; tocar.textContent = 'Pausar'; antes = performance.now();
    if (calmo.matches) aosPulos(); else espera = requestAnimationFrame(anda);
  }, 'tocar');
  c.botao('Próximo passo', () => { para(); const m = proximo(); if (m) mostra(m[0]); else doComeco(); });
  c.botao('Do começo', doComeco);
  regua.oninput = () => { para(); mostra(+regua.value, true); };
  c.aoEscolher(doComeco);
  doComeco();
}
