// Mapa de temas da página inicial. Os dados vêm de temas.js, gerado a partir dos YAMLs de temas/.
// Coordenadas "do mapa" são as de TEMAS; coordenadas "de tela" são pixels. A câmera liga as duas.
(() => {
  const $ = id => document.getElementById(id);
  const mapa = $('mapa'), nos = $('nos'), malha = $('malha'), painel = $('painel'), comando = $('comando');
  const cx = malha.getContext('2d'), corpo = document.body;
  const semMovimento = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const LARGURA = 230, CABECALHO = 52, LINHA = 34; // iguais em mapa.css e construir.py
  const FECHADO = 190; // largura do cartão quando mostra só o nome
  const ZOOM_ABRE = .8, ZOOM_MAX = 1.8, PAINEL = 390;
  const ESPERA = 1500; // tempo com o mouse em cima de um tema até ele mostrar os assuntos, em milissegundos

  const limita = (v, min, max) => Math.max(min, Math.min(max, v));
  const mistura = (a, b, t) => a + (b - a) * t;
  const escapa = s => s.replace(/[&<>"]/g, c => `&#${c.charCodeAt(0)};`);
  const semAcento = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

  /* ---------- índice de temas e assuntos ---------- */

  const itens = {};
  for (const t of TEMAS) {
    itens[t.id] = { ...t, tema: t.id, assunto: false };
    t.assuntos.forEach((a, ordem) => { itens[a.id] = { ...a, ajuda: [], tema: t.id, assunto: true, ordem }; });
  }
  const abertosPor = id => Object.values(itens).filter(i => i.precisa.includes(id)).map(i => i.id);
  const ajudadosPor = id => Object.values(itens).filter(i => i.ajuda.includes(id)).map(i => i.id);

  // Pré-requisitos de todos os níveis: Map de id para a distância até o tema escolhido.
  function cadeia(id) {
    const niveis = new Map([[id, 0]]);
    const sobe = (atual, n) => itens[atual].precisa.forEach(p => {
      if (niveis.has(p) && niveis.get(p) >= n) return;
      niveis.set(p, n);
      sobe(p, n + 1);
    });
    sobe(id, 1);
    return niveis;
  }

  /* ---------- cartões ---------- */

  const cartoes = TEMAS.map(t => {
    const el = document.createElement('div');
    el.className = `no${t.pub ? ' publicado' : ''}${t.central ? ' central' : ''}`;
    el.innerHTML = `<button type="button" data-id="${t.id}">${escapa(t.nome)}<small>${t.assuntos.length}</small></button><ul>${
      t.assuntos.map(a => `<li><button type="button" data-id="${a.id}" class="${a.pub ? 'publicado' : ''}" tabindex="-1">${escapa(a.nome)}</button></li>`).join('')}</ul>`;
    nos.append(el);
    // abre: 0 (só o nome) a 1 (com os assuntos). sx, sy e escala são recalculados a cada quadro.
    return { id: t.id, el, lista: el.lastChild, x: t.x, y: t.y, vias: t.vias, linhas: t.assuntos.length, abre: 0, dx: 0, dy: 0, fase: Math.random() * 6 };
  });
  const cartao = Object.fromEntries(cartoes.map(c => [c.id, c]));
  const botao = Object.fromEntries([...nos.querySelectorAll('[data-id]')].map(b => [b.dataset.id, b]));

  /* ---------- câmera ---------- */

  const xs = TEMAS.map(t => t.x), ys = TEMAS.flatMap(t => [t.y, ...Object.values(t.vias).flat().map(p => p[1])]);
  const borda = { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
  let L = 0, A = 0; // largura e altura da tela
  let camera = { x: 0, y: 0, k: .7 }, destino = { ...camera }, ancora = null, vx = 0, vy = 0;
  const estreito = () => L < 760;
  const comPainel = () => corpo.classList.contains('com-painel');

  function mapaInteiro() {
    if (estreito()) {
      const centrais = TEMAS.filter(t => t.central), inicio = (centrais.length ? centrais : TEMAS).reduce((a, b) => b.x < a.x ? b : a);
      return { x: inicio.x + 190, y: inicio.y, k: .4 };
    }
    let k = Math.min((L - 90) / (borda.x1 - borda.x0 + 290), (A - 215) / (borda.y1 - borda.y0 + 90), .93);
    const titulo = $('titulo').getBoundingClientRect(), x = (borda.x0 + borda.x1) / 2, meioY = (borda.y0 + borda.y1) / 2;
    // Afasta um pouco até nenhum tema ficar embaixo do título. Os 115 e os 25 são metade de um cartão, e os 20 são o balanço dele e a borda do título.
    const coberto = () => TEMAS.some(t => (t.x - 115 - x) * k + L / 2 < titulo.right && (t.y - 25 - meioY) * k + 22 + A / 2 < titulo.bottom + 20);
    for (const menor = k * .8; coberto() && k > menor;) k *= .98;
    return { x, y: meioY - 22 / k, k };
  }
  const zoomMin = () => estreito() ? .1 : mapaInteiro().k * .4; // bem mais longe que o mapa inteiro na tela

  function mede() {
    const primeira = !L, densidade = Math.min(2, devicePixelRatio || 1);
    L = innerWidth; A = innerHeight;
    malha.width = L * densidade; malha.height = A * densidade;
    cx.setTransform(densidade, 0, 0, densidade, 0, 0);
    if (escolhido) enquadra(escolhido); else { destino = mapaInteiro(); ancora = null; }
    if (primeira) camera = { ...destino };
  }
  function prende(c) {
    c.x = limita(c.x, borda.x0 - 80, borda.x1 + 80 + (comPainel() ? 400 : 0));
    c.y = limita(c.y, borda.y0 - 60, borda.y1 + 60 + (estreito() ? 300 : 0));
  }
  function voa(x, y, k) {
    vx = vy = 0; ancora = null;
    const lateral = comPainel() && !estreito(), embaixo = comPainel() && estreito();
    destino = { k, x: x + (lateral ? PAINEL / 2 / k : 0), y: y + (embaixo ? A * .24 / k : 0) };
  }
  // Zoom que mantém parado o ponto sob o cursor.
  function zoom(fator, sx = L / 2, sy = A / 2) {
    ancora = { sx, sy, x: camera.x + (sx - L / 2) / camera.k, y: camera.y + (sy - A / 2) / camera.k };
    destino.k = limita(destino.k * fator, zoomMin(), ZOOM_MAX);
    vx = vy = 0;
  }
  // Mostra de uma vez o tema, tudo o que vem antes e o que ele abre.
  function enquadra(id) {
    if (estreito()) { const c = cartao[itens[id].tema]; voa(c.x, c.y, .8); return; }
    const grupo = [...cadeia(id).keys(), ...abertosPor(id), ...itens[id].ajuda].map(i => cartao[itens[i].tema]);
    const gx = grupo.map(c => c.x), gy = grupo.map(c => c.y);
    const x0 = Math.min(...gx), x1 = Math.max(...gx), y0 = Math.min(...gy), y1 = Math.max(...gy);
    const minimo = Math.min(.42, (L - PAINEL - 195) / (borda.x1 - borda.x0 || 1)); // a trilha mais longa cabe ao lado do painel
    const k = limita(Math.min((L - PAINEL - 195) / (x1 - x0 || 1), (A - 380) / (y1 - y0 || 1)), minimo, 1.1);
    voa((x0 + x1) / 2, (y0 + y1) / 2, k);
  }

  /* ---------- destaque dos caminhos ---------- */

  let escolhido = null, sobre = null, foco = null;

  function destaca() {
    const id = sobre || escolhido;
    if (id === (foco && foco.id)) return;
    nos.querySelectorAll('.caminho, .depois, .escolhido, .ajuda').forEach(el => {
      el.classList.remove('caminho', 'depois', 'escolhido', 'ajuda');
      el.style.removeProperty('--espera');
    });
    nos.classList.toggle('em-foco', !!id);
    if (!id) { foco = null; return; }

    const niveis = cadeia(id), maior = Math.max(...niveis.values()), ehAssunto = itens[id].assunto, depois = abertosPor(id);
    foco = { id, niveis, maior, ehAssunto, depois, inicio: performance.now() };
    const marca = (el, classe, espera) => { el.classList.add(classe); el.style.setProperty('--espera', espera); };
    niveis.forEach((n, i) => {
      const espera = `${(maior - n) * .16}s`, el = cartao[itens[i].tema].el;
      if (ehAssunto) marca(botao[i], n ? 'caminho' : 'escolhido', espera);
      if (!el.classList.contains('caminho')) marca(el, 'caminho', espera);
    });
    if (!ehAssunto) {
      cartao[id].el.classList.add('escolhido');
      itens[id].ajuda.forEach(i => cartao[i].el.classList.add('ajuda'));
    }
    depois.forEach(i => {
      const el = cartao[itens[i].tema].el;
      if (ehAssunto) botao[i].classList.add('depois');
      if (!el.classList.contains('caminho')) el.classList.add('depois');
    });
  }

  /* ---------- painel ---------- */

  // O que a pessoa já leu, guardado por progresso.js.
  function marcaLidas() {
    const lidas = Progresso.lidas(), t = Progresso.trilha(), p = t && Progresso.proxima(t);
    for (const tema of TEMAS) {
      const feitas = tema.assuntos.filter(a => lidas.has(a.id)).length, todos = tema.assuntos.length;
      tema.assuntos.forEach(a => {
        botao[a.id].classList.toggle('lido', lidas.has(a.id));
        if (lidas.has(a.id)) botao[a.id].setAttribute('aria-label', `${a.nome}, já li`); else botao[a.id].removeAttribute('aria-label');
      });
      // O ✓ do tema é o da visão geral, como o de cada assunto é o da aula dele. A contagem é a dos assuntos.
      cartao[tema.id].el.classList.toggle('lido', lidas.has(tema.id));
      cartao[tema.id].el.classList.toggle('comecado', feitas > 0);
      botao[tema.id].querySelector('small').textContent = feitas ? `${feitas}/${todos}` : todos;
      const falado = [tema.nome, lidas.has(tema.id) && 'já li a visão geral', feitas && `${feitas} de ${todos} aulas lidas`].filter(Boolean);
      if (falado.length > 1) botao[tema.id].setAttribute('aria-label', falado.join(', ')); else botao[tema.id].removeAttribute('aria-label');
    }
    document.querySelector('#legenda .lido').hidden = !Object.keys(itens).some(i => lidas.has(i));
    const [continua, trilhas] = $('comeco').children;
    continua.hidden = !p; trilhas.textContent = t ? 'Trilhas' : 'Por onde começar';
    if (p) { continua.textContent = `Continuar: ${p.nome}`; continua.href = p.url; }
  }
  function leitura(i) {
    const lidas = Progresso.lidas(), feitas = itens[i.tema].assuntos.filter(a => lidas.has(a.id)).length;
    if (i.assunto) return lidas.has(i.id) ? ' Você já leu.' : '';
    return (lidas.has(i.id) ? ' Você já leu a visão geral.' : '') + (feitas ? ` Você leu ${feitas} de ${i.assuntos.length} aulas.` : '');
  }

  const irPara = id => `<button type="button" data-ir="${id}">${escapa(itens[id].nome)}</button>`;
  const secao = (titulo, ids, classe = '') => ids.length ? `<h3>${titulo}</h3><div class="fichas ${classe}">${ids.map(irPara).join('')}</div>` : '';

  function arvore(id) {
    const vistos = new Set(), linhas = [];
    const ramo = (atual, recuo) => itens[atual].precisa.forEach((p, i, todos) => {
      const fim = i === todos.length - 1;
      linhas.push(`<li><span aria-hidden="true">${recuo}${fim ? '└─ ' : '├─ '}</span>${irPara(p)}</li>`);
      if (vistos.has(p)) return;
      vistos.add(p);
      ramo(p, recuo + (fim ? '   ' : '│  '));
    });
    ramo(id, '');
    return linhas.length
      ? `<ul class="arvore"><li class="raiz">${escapa(itens[id].nome)}</li>${linhas.join('')}</ul>`
      : '<p class="livre">Nada obrigatório. Dá para começar por aqui.</p>';
  }

  function mostraPainel(id) {
    const i = itens[id], tema = itens[i.tema];
    painel.innerHTML = `<button type="button" class="fecha">Fechar</button>
      <h2>${escapa(i.nome)}</h2>
      <p class="situacao">${i.assunto ? `Assunto de ${escapa(tema.nome)}. ` : ''}${i.pub ? 'Já publicado.' : 'Em breve.'}${leitura(i)}</p>
      <p>${escapa(i.desc)}</p>
      <h3>O que saber antes</h3>${arvore(id)}
      ${secao('Ajuda, mas não é obrigatório', i.ajuda)}
      ${secao('Depois dele, você pode ir para', abertosPor(id), 'depois')}
      ${secao('Também ajuda a entender', ajudadosPor(id))}
      <a class="abrir" href="${i.url}">${i.assunto && !i.pub ? `Ver em ${escapa(tema.nome)}` : 'Abrir a página'}</a>`;
    painel.scrollTop = 0;
  }

  // Na tela do celular cabem poucos temas de cada vez: a lista mostra todos, na ordem do mapa.
  function mostraLista() {
    const ordem = [...TEMAS].sort((a, b) => a.x - b.x || a.y - b.y), temPagina = t => t.pub || t.assuntos.some(a => a.pub);
    painel.innerHTML = `<button type="button" class="fecha">Fechar</button>
      <h2 class="todos">Todos os temas</h2>
      ${secao('Com páginas publicadas', ordem.filter(temPagina).map(t => t.id))}
      ${secao('Em breve', ordem.filter(t => !temPagina(t)).map(t => t.id))}`;
    painel.scrollTop = 0;
    corpo.classList.add('com-painel');
  }

  /* ---------- desenho ---------- */

  let cores = {};
  function leCores() {
    const amostra = document.createElement('i'), tela = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    corpo.append(amostra);
    for (const nome of ['linha', 'suave', 'verde', 'ambar']) {
      amostra.style.color = `var(--${nome})`;
      tela.fillStyle = getComputedStyle(amostra).color;
      tela.fillRect(0, 0, 1, 1);
      cores[nome] = [...tela.getImageData(0, 0, 1, 1).data].slice(0, 3).join(',');
    }
    amostra.remove();
  }
  const cor = (nome, alfa) => `rgba(${cores[nome]},${alfa})`;

  // Retângulo de um item na tela. y é a altura em que a ligação encosta: a linha do assunto ou o cabeçalho.
  function caixa(id) {
    const i = itens[id], c = cartao[i.tema], e = c.escala;
    const y = i.assunto ? CABECALHO / 2 + c.abre * (CABECALHO / 2 + (i.ordem + .5) * LINHA) : CABECALHO / 2;
    return { c, e, esq: c.sx, dir: c.sx + c.largura * e, topo: c.sy, base: c.sy + c.altura * e, y: c.sy + y * e };
  }

  // Cada ligação entre temas sai e chega em uma altura só dela, para duas linhas não virarem uma.
  const porta = {};
  for (const t of TEMAS) {
    const lados = { esq: [], dir: [] };
    const anota = (outro, vias, chave) => { const [x, y] = vias || [outro.x, outro.y]; lados[outro.x < t.x ? 'esq' : 'dir'].push({ chave, inclina: (y - t.y) / Math.abs(x - t.x) }); };
    for (const de of [...t.precisa, ...t.ajuda]) anota(cartao[de], t.vias[de] && t.vias[de].at(-1), `${de}>${t.id}:fim`);
    for (const o of TEMAS) if ([...o.precisa, ...o.ajuda].includes(t.id)) anota(o, o.vias[t.id] && o.vias[t.id][0], `${t.id}>${o.id}:inicio`);
    for (const lado of Object.values(lados)) {
      const passo = Math.min(11, 36 / lado.length);
      lado.sort((a, b) => a.inclina - b.inclina).forEach((l, i) => { porta[l.chave] = (i - (lado.length - 1) / 2) * passo; });
    }
  }

  // Caminho entre dois itens: uma lista de curvas de Bézier [x0, y0, cx0, cy0, cx1, cy1, x1, y1], uma depois da outra.
  function curva(de, ate) {
    const a = caixa(de), b = caixa(ate), deTema = itens[de].tema, ateTema = itens[ate].tema;
    if (a.c === b.c) { const f = 34 * a.e; return [[a.esq, a.y, a.esq - f, a.y, b.esq - f, b.y, b.esq - 2, b.y]]; }
    const direita = b.c.x > a.c.x, sinal = direita ? 1 : -1;
    if (a.c.x === b.c.x) {
      const x = Math.max(a.dir, b.dir), f = 60 * a.e;
      return [[a.dir, a.y, x + f, a.y, x + f, b.y, b.dir + 3, b.y]];
    }
    const desvia = (chave, e) => itens[ate].assunto ? 0 : (porta[`${de}>${ate}:${chave}`] || 0) * e;
    const paradas = [[direita ? a.dir : a.esq, a.y + desvia('inicio', a.e)]], meia = Math.max(FECHADO / 2 * tamanhoFechado(camera.k), LARGURA / 2 * camera.k);
    for (const [vx, vy] of cartao[ateTema].vias[deTema] || []) {
      const x = L / 2 + (vx - camera.x) * camera.k, y = A / 2 + (vy - camera.y) * camera.k;
      paradas.push([x - meia * sinal, y], [x + meia * sinal, y]);
    }
    paradas.push([direita ? b.esq - 3 : b.dir + 3, b.y + desvia('fim', b.e)]);
    return paradas.slice(1).map(([x1, y1], i) => {
      const [x0, y0] = paradas[i], f = (x1 - x0) * .5;
      return [x0, y0, x0 + f, y0, x1 - f, y1, x1, y1];
    });
  }
  function pontoDaCurva(p, t) {
    const u = 1 - t, a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t, d = t * t * t;
    return [a * p[0] + b * p[2] + c * p[4] + d * p[6], a * p[1] + b * p[3] + c * p[5] + d * p[7]];
  }
  // Ponto do caminho inteiro, com t de 0 a 1 proporcional ao tamanho de cada curva.
  function ponto(caminho, t) {
    const tamanhos = caminho.map(p => Math.hypot(p[6] - p[0], p[7] - p[1]));
    let resta = t * tamanhos.reduce((a, b) => a + b, 0), i = 0;
    while (i < caminho.length - 1 && resta > tamanhos[i]) resta -= tamanhos[i++];
    return pontoDaCurva(caminho[i], Math.min(1, resta / (tamanhos[i] || 1)));
  }
  function traco(caminho, estilo, espessura, { ate = 1, tracejado = false } = {}) {
    cx.strokeStyle = estilo; cx.lineWidth = espessura; cx.setLineDash(tracejado ? [7, 7] : []);
    const pontos = 26 * caminho.length;
    cx.beginPath(); cx.moveTo(caminho[0][0], caminho[0][1]);
    if (ate >= 1) for (const p of caminho) cx.bezierCurveTo(...p.slice(2));
    else for (let i = 1; i <= pontos; i++) cx.lineTo(...ponto(caminho, i / pontos * ate));
    cx.stroke(); cx.setLineDash([]);
  }
  function seta(caminho, estilo, tamanho) {
    const p = caminho.at(-1), x = p[6], y = p[7], [a, b] = pontoDaCurva(p, .94), angulo = Math.atan2(y - b, x - a);
    cx.fillStyle = estilo; cx.beginPath(); cx.moveTo(x, y);
    for (const abre of [-.45, .45]) cx.lineTo(x - tamanho * Math.cos(angulo + abre), y - tamanho * Math.sin(angulo + abre));
    cx.fill();
  }
  function bolinha(x, y, raio, estilo) { cx.fillStyle = estilo; cx.beginPath(); cx.arc(x, y, raio, 0, 7); cx.fill(); }

  const ligacoes = TEMAS.flatMap(t => [...t.precisa.map(de => ({ de, ate: t.id })), ...t.ajuda.map(de => ({ de, ate: t.id, tracejado: true }))]);
  const rato = { x: -999, y: -999, forca: 0, dentro: false };
  let anterior = 0;

  function moveCamera(dt, f) {
    if (!arrasto && Math.abs(vx) + Math.abs(vy) > .01) { // inércia depois de soltar
      destino.x -= vx * dt / camera.k; destino.y -= vy * dt / camera.k;
      camera.x = destino.x; camera.y = destino.y;
      const freio = Math.exp(-dt / 260); vx *= freio; vy *= freio;
    }
    if (piloto && rato.dentro) { // anda para o lado em que o mouse está, mais rápido quanto mais longe do ponto
      const anda = d => Math.sign(d) * Math.min(2.4, Math.max(0, Math.abs(d) - 14) * .005) * dt / camera.k;
      destino.x += anda(rato.x - piloto.x); destino.y += anda(rato.y - piloto.y);
    }
    prende(destino);
    camera.k = Math.exp(mistura(Math.log(camera.k), Math.log(destino.k), f));
    if (ancora) {
      camera.x = ancora.x - (ancora.sx - L / 2) / camera.k; camera.y = ancora.y - (ancora.sy - A / 2) / camera.k;
      prende(camera); destino.x = camera.x; destino.y = camera.y;
      if (Math.abs(destino.k - camera.k) < .001) ancora = null;
    } else { camera.x = mistura(camera.x, destino.x, f); camera.y = mistura(camera.y, destino.y, f); }
  }

  const tamanhoFechado = k => limita(k / .3, .3, 1);

  // De longe, dois cartões abertos na mesma coluna não cabem nos seus lugares: cada um cede metade do espaço que falta.
  const colunas = [...new Set(TEMAS.map(t => t.x))].map(x => cartoes.filter(c => c.x === x).sort((a, b) => a.y - b.y));
  function afasta(abertos) {
    let fim = -Infinity, desceu = 0;
    for (const c of abertos) {
      const desce = Math.max(0, fim + 10 - c.sy);
      c.sy += desce; desceu = Math.max(desceu, desce);
      fim = c.sy + c.altura * c.escala;
    }
    for (const c of abertos) c.sy -= desceu / 2;
  }

  function moveCartoes(agora, f) {
    const abertos = new Set(!escolhido ? [] : itens[escolhido].assunto ? [...cadeia(escolhido).keys()].map(i => itens[i].tema) : [escolhido]);
    if (espiado) abertos.add(espiado);
    const k = camera.k;
    for (const c of cartoes) {
      const quer = c.linhas && (k > ZOOM_ABRE || abertos.has(c.id)) ? 1 : 0, antes = c.abre;
      c.abre = Math.abs(quer - c.abre) < .004 ? quer : mistura(c.abre, quer, f);
      if (c.abre !== antes || c.altura === undefined) {
        c.altura = CABECALHO + c.linhas * LINHA * c.abre;
        c.largura = mistura(FECHADO, LARGURA, c.abre);
        c.el.style.width = `${c.largura}px`;
        c.lista.style.height = `${c.linhas * LINHA * c.abre}px`;
        const visivel = c.abre > .5;
        if (visivel !== c.visivel) { c.visivel = visivel; c.lista.querySelectorAll('button').forEach(b => { b.tabIndex = visivel ? 0 : -1; }); }
      }
      const fechado = tamanhoFechado(k), aberto = Math.min(1.7, Math.max(k, limita(k * 1.6, .7, .95), c.id === espiado || c.espia ? 1 : 0));
      c.escala = mistura(fechado, aberto, c.abre);
      let x = L / 2 + (c.x - camera.x) * k, y = A / 2 + (c.y - camera.y) * k;
      if (!semMovimento) { // atração pelo mouse e um leve flutuar
        const mx = rato.x - x, my = rato.y - y, puxa = Math.max(0, 1 - Math.hypot(mx, my) / 320) * rato.forca * (1 - c.abre * .85) * .09;
        c.dx = mistura(c.dx, mx * puxa, f); c.dy = mistura(c.dy, my * puxa, f);
        const flutua = 3 * (1 - c.abre);
        x += c.dx + Math.sin(agora / 1700 + c.fase) * flutua; y += c.dy + Math.cos(agora / 2100 + c.fase) * flutua;
      }
      c.sx = x - c.largura * c.escala / 2; c.sy = y - c.altura * c.escala / 2;
    }
    for (const coluna of colunas) afasta(coluna.filter(c => c.abre > .01));
    for (const c of cartoes) { // o tema aberto só pelo mouse fica por cima dos outros e inteiro dentro da tela
      const espia = c.id === espiado || !!c.espia && c.abre > 0;
      if (espia !== !!c.espia) { c.espia = espia; c.el.classList.toggle('espiado', espia); }
      if (!espia) continue;
      c.sx = mistura(c.sx, limita(c.sx, 12, Math.max(12, L - (comPainel() ? PAINEL : 0) - c.largura * c.escala - 12)), c.abre);
      c.sy = mistura(c.sy, limita(c.sy, 12, Math.max(12, A - c.altura * c.escala - 84)), c.abre);
    }
    for (const c of cartoes) c.el.style.transform = `translate(${c.sx.toFixed(2)}px,${c.sy.toFixed(2)}px) scale(${c.escala.toFixed(4)})`;
  }

  // Malha de pontos que se abre em volta do mouse.
  function desenhaMalha() {
    const passo = 34, alcance = 220, resto = v => (v % passo + passo) % passo;
    const x0 = resto(-camera.x * camera.k * .55) - passo, y0 = resto(-camera.y * camera.k * .55) - passo, perto = [];
    cx.fillStyle = cor('linha', .75);
    for (let x = x0; x < L + passo; x += passo) for (let y = y0; y < A + passo; y += passo) {
      const dx = x - rato.x, dy = y - rato.y, d = Math.hypot(dx, dy);
      if (d < alcance && rato.forca > .02) perto.push([x, y, dx, dy, d]); else cx.fillRect(x - 1, y - 1, 2, 2);
    }
    for (const [x, y, dx, dy, d] of perto) {
      const g = (1 - d / alcance) * rato.forca, empurra = semMovimento ? 0 : g * g * 26 / (d || 1);
      bolinha(x + dx * empurra, y + dy * empurra, 1 + g * 1.5, cor('verde', .25 + g * .55));
    }
  }

  function desenhaLigacoes(agora) {
    const luz = cx.createRadialGradient(rato.x, rato.y, 0, rato.x, rato.y, 330);
    luz.addColorStop(0, cor('verde', .85 * rato.forca)); luz.addColorStop(1, cor('verde', 0));
    ligacoes.forEach(({ de, ate, tracejado }, i) => {
      const p = curva(de, ate), forca = foco ? .22 : .62;
      traco(p, cor('suave', forca * (tracejado ? .6 : 1)), 1.6, { tracejado }); seta(p, cor('suave', forca + .1), 9);
      if (foco) return;
      traco(p, luz, 2.2, { tracejado });
      if (!tracejado && !semMovimento) bolinha(...ponto(p, (agora / 5200 + i * .37) % 1), 3, cor('verde', .9));
    });
    if (!foco) return;

    // Caminho em foco: acende da base para cima, depois mostra em âmbar o que o tema abre.
    const { id, niveis, maior, ehAssunto, depois, inicio } = foco, passou = agora - inicio;
    const avanco = (espera, dura) => semMovimento ? 1 : limita((passou - espera) / dura, 0, 1);
    if (!ehAssunto) for (const a of itens[id].ajuda) { const p = curva(a, id); traco(p, cor('verde', .8), 2, { tracejado: true }); seta(p, cor('verde', .8), 10); }
    for (const b of depois) {
      const p = curva(id, b), ate = avanco(maior * 160 + 80, 380);
      if (ate) traco(p, cor('ambar', .95), 2.2, { ate });
      if (ate === 1) seta(p, cor('ambar', 1), 10);
    }
    niveis.forEach((n, i) => itens[i].precisa.forEach((a, j) => {
      const p = curva(a, i), ate = avanco((maior - n - 1) * 160, 340);
      if (ate) traco(p, cor('verde', 1), 2.8, { ate });
      if (ate < 1) return;
      seta(p, cor('verde', 1), 11);
      if (!semMovimento) for (const m of [0, .5]) bolinha(...ponto(p, (agora / 2300 + m + j * .2) % 1), 3.6, cor('verde', 1));
    }));
  }

  function quadro(agora) {
    const dt = Math.min(50, agora - anterior || 16), f = semMovimento ? 1 : 1 - Math.exp(-dt / 110);
    anterior = agora;
    rato.forca = mistura(rato.forca, rato.dentro ? 1 : 0, f);
    moveCamera(dt, f);
    moveCartoes(agora, f);
    cx.clearRect(0, 0, L, A);
    desenhaMalha();
    desenhaLigacoes(agora);
    requestAnimationFrame(quadro);
  }

  /* ---------- mouse, toque e teclado ---------- */

  let arrasto = null, foiClique = true, pinca = 0;
  const dedos = new Map(), dica = $('dica');
  const entreDedos = () => { const [a, b] = [...dedos.values()]; return { d: Math.hypot(a[0] - b[0], a[1] - b[1]), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 }; };

  // Botão do scroll: segurar e arrastar move o mapa; um clique liga o piloto, que anda para onde o mouse for.
  let piloto = null;
  const marco = document.createElement('div');
  marco.id = 'piloto'; marco.hidden = true; corpo.append(marco);
  function pilota(ponto) {
    piloto = ponto; marco.hidden = !ponto; mapa.classList.toggle('pilota', !!ponto);
    if (!ponto) return;
    marco.style.left = `${ponto.x}px`; marco.style.top = `${ponto.y}px`;
    vx = vy = 0; ancora = null; destino = { ...camera }; sobre = null; destaca(); espera(null); dica.classList.add('some');
  }

  // Mouse parado sobre um tema: depois de ESPERA, ele abre e mostra os assuntos. Saindo, fecha.
  let espiado = null, esperado = null, vaiAbrir = 0, vaiFechar = 0;
  function espera(tema) {
    if (tema === esperado) return;
    esperado = tema; clearTimeout(vaiAbrir); clearTimeout(vaiFechar);
    if (tema === espiado) return;
    vaiFechar = setTimeout(() => { espiado = null; }, 250);
    if (tema) vaiAbrir = setTimeout(() => { espiado = tema; }, ESPERA);
  }

  mapa.addEventListener('mousedown', e => { if (e.button === 1) e.preventDefault(); }); // sem a rolagem do navegador
  mapa.addEventListener('pointerdown', e => {
    if (piloto) { pilota(null); foiClique = false; return; } // qualquer clique só desliga o piloto
    if (e.button > 1) return;
    dedos.set(e.pointerId, [e.clientX, e.clientY]);
    foiClique = dedos.size === 1; vx = vy = 0; ancora = null;
    if (dedos.size === 2) { pinca = entreDedos().d; arrasto = null; }
    else { destino = { ...camera }; arrasto = { x: e.clientX, y: e.clientY, t: e.timeStamp, andou: 0, meio: e.button === 1 }; }
  });
  addEventListener('pointermove', e => {
    if (e.pointerType === 'mouse') { rato.x = e.clientX; rato.y = e.clientY; rato.dentro = !!e.target.closest?.('#mapa'); }
    if (!dedos.has(e.pointerId)) return;
    dedos.set(e.pointerId, [e.clientX, e.clientY]);
    if (dedos.size === 2) {
      const { d, x, y } = entreDedos();
      if (pinca) { zoom(d / pinca, x, y); camera.k = destino.k; }
      pinca = d; return;
    }
    if (!arrasto) return;
    const dx = e.clientX - arrasto.x, dy = e.clientY - arrasto.y;
    arrasto.andou += Math.abs(dx) + Math.abs(dy);
    if (arrasto.andou < 6) return;
    if (foiClique) { foiClique = false; mapa.classList.add('arrasta'); dica.classList.add('some'); sobre = null; destaca(); espera(null); }
    const dt = Math.max(8, e.timeStamp - arrasto.t);
    vx = limita(mistura(vx, dx / dt, .5), -2.2, 2.2); vy = limita(mistura(vy, dy / dt, .5), -2.2, 2.2);
    destino.x -= dx / camera.k; destino.y -= dy / camera.k; prende(destino);
    camera.x = destino.x; camera.y = destino.y;
    arrasto.x = e.clientX; arrasto.y = e.clientY; arrasto.t = e.timeStamp;
  });
  const solta = e => {
    dedos.delete(e.pointerId);
    if (arrasto && e.timeStamp - arrasto.t > 80) vx = vy = 0;
    if (arrasto?.meio && arrasto.andou < 6 && e.type === 'pointerup') pilota({ x: e.clientX, y: e.clientY });
    arrasto = null; pinca = 0; mapa.classList.remove('arrasta');
  };
  addEventListener('pointerup', solta); addEventListener('pointercancel', solta);
  document.documentElement.addEventListener('pointerleave', () => { rato.dentro = false; });
  addEventListener('blur', () => pilota(null));
  addEventListener('pointerdown', e => { if (piloto && !mapa.contains(e.target)) pilota(null); });
  mapa.addEventListener('wheel', e => {
    e.preventDefault(); dica.classList.add('some');
    const giro = limita(e.deltaY * (e.deltaMode ? 30 : 1), -160, 160);
    zoom(Math.exp(-giro * (e.ctrlKey ? .01 : .0024)), e.clientX, e.clientY);
  }, { passive: false });
  mapa.addEventListener('scroll', () => mapa.scrollTo(0, 0)); // o foco do teclado não pode rolar o mapa

  nos.addEventListener('pointerover', e => { if (e.pointerType !== 'mouse' || arrasto || piloto) return; sobre = e.target.closest('[data-id]')?.dataset.id || null; destaca(); espera(sobre && itens[sobre].tema); });
  nos.addEventListener('pointerleave', () => { sobre = null; destaca(); espera(null); });
  nos.addEventListener('focusin', e => {
    if (!e.target.matches(':focus-visible')) return;
    sobre = e.target.dataset.id; destaca();
    const c = cartao[itens[sobre].tema];
    if (c.sx < 0 || c.sy < 0 || c.sx > L - 200 || c.sy > A - 100) voa(c.x, c.y, destino.k);
  });
  nos.addEventListener('focusout', () => { sobre = null; destaca(); });

  const vai = id => { location.hash = id; };
  const fecha = () => { if (escolhido) vai(''); else escolhe(null); };
  mapa.addEventListener('click', e => {
    if (!foiClique) return;
    const id = e.target.closest('[data-id]')?.dataset.id;
    if (id) vai(id); else if (comPainel()) fecha();
  });
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && piloto) { pilota(null); return; }
    if (e.target === comando || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape' && comPainel()) { const volta = botao[escolhido] || $('ver-tudo'); fecha(); volta.focus({ preventScroll: true }); }
    if (e.key === '+' || e.key === '=') zoom(1.35);
    if (e.key === '-') zoom(.74);
    const seta = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (seta && !e.target.closest?.('#painel')) { ancora = null; destino.x += seta[0] * 110 / camera.k; destino.y += seta[1] * 110 / camera.k; e.preventDefault(); }
  });
  $('zoom').addEventListener('click', e => { const fator = e.target.dataset.zoom; if (fator) { zoom(+fator); dica.classList.add('some'); } });
  $('ver-tudo').addEventListener('click', () => {
    if (escolhido) { history.replaceState(null, '', location.pathname + location.search); escolhe(null); }
    ancora = null; vx = vy = 0; destino = mapaInteiro(); dica.classList.remove('some');
    if (estreito()) mostraLista();
  });
  painel.addEventListener('click', e => {
    if (e.target.closest('.fecha')) fecha();
    const ir = e.target.dataset.ir; if (ir) vai(ir);
    const abrir = e.target.closest('.abrir');
    if (!abrir || semMovimento || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault(); // mergulha no cartão antes de trocar de página
    const c = cartao[itens[escolhido].tema];
    corpo.classList.remove('com-painel'); voa(c.x, c.y, ZOOM_MAX);
    setTimeout(() => { location.href = abrir.href; }, 320);
  });

  /* ---------- busca ---------- */

  let opcao = 0, achados = [];
  function sugere() {
    const q = semAcento(comando.value.trim().replace(/^(ir para|cd)\s+/i, '')), noNome = i => semAcento(i.nome).includes(q);
    achados = q ? Object.values(itens).filter(i => semAcento(`${i.nome} ${i.desc}`).includes(q)).sort((a, b) => noNome(b) - noNome(a)).slice(0, 5) : [];
    opcao = limita(opcao, 0, Math.max(0, achados.length - 1));
    $('sugestoes').innerHTML = achados.map((i, n) => `<button type="button" role="option" id="opcao-${n}" tabindex="-1" aria-selected="${n === opcao}" data-ir="${i.id}">${escapa(i.nome)}<small>${i.assunto ? escapa(itens[i.tema].nome) : 'tema'}</small></button>`).join('');
    comando.setAttribute('aria-expanded', String(!!achados.length));
    if (achados.length) comando.setAttribute('aria-activedescendant', `opcao-${opcao}`); else comando.removeAttribute('aria-activedescendant');
  }
  const acha = id => { comando.value = ''; sugere(); comando.blur(); vai(id); };
  comando.addEventListener('input', () => { opcao = 0; sugere(); });
  comando.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { opcao += e.key === 'ArrowDown' ? 1 : -1; sugere(); e.preventDefault(); }
    if (e.key === 'Escape') { comando.value = ''; sugere(); }
  });
  $('busca').addEventListener('submit', e => { e.preventDefault(); if (achados[opcao]) acha(achados[opcao].id); });
  $('sugestoes').addEventListener('pointerdown', e => { e.preventDefault(); const b = e.target.closest('[data-ir]'); if (b) acha(b.dataset.ir); });

  /* ---------- endereço: index.html#tema ou #tema/assunto ---------- */

  function escolhe(id) {
    escolhido = id; sobre = null; pilota(null);
    corpo.classList.toggle('com-painel', !!id);
    if (id) { mostraPainel(id); enquadra(id); }
    destaca();
  }
  const rota = () => { const id = decodeURIComponent(location.hash.slice(1)); escolhe(Object.hasOwn(itens, id) ? id : null); };

  marcaLidas(); leCores(); mede(); rota();
  if (matchMedia('(pointer: coarse)').matches) dica.textContent = `Toque em um tema para ver o que saber antes dele. Arraste para andar e use dois dedos para dar zoom.${estreito() ? ' A lista de temas está em "Ver tudo".' : ''}`;
  addEventListener('resize', mede);
  addEventListener('hashchange', rota);
  addEventListener('trocafundo', leCores);
  addEventListener('progresso', () => { marcaLidas(); if (escolhido) mostraPainel(escolhido); });
  addEventListener('pageshow', e => { if (e.persisted) rota(); }); // voltou pelo botão do navegador
  requestAnimationFrame(quadro);
})();
