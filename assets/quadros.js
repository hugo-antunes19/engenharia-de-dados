// Passo a passo (.quadros): mostra um quadro por vez e toca sozinho. Sem JavaScript, os quadros aparecem todos, um embaixo do outro.
addEventListener('DOMContentLoaded', () => document.querySelectorAll('.quadros').forEach(figura => {
  const palco = figura.querySelector('.palco'), quadros = [...palco.children], barra = document.createElement('div'), onde = document.createElement('span');
  let atual = 0, relogio = 0;
  const mostra = n => {
    atual = (n + quadros.length) % quadros.length;
    quadros.forEach((quadro, i) => quadro.classList.toggle('atual', i === atual));
    onde.textContent = `Quadro ${atual + 1} de ${quadros.length}`;
  };
  const para = () => { clearTimeout(relogio); relogio = 0; tocar.textContent = 'Tocar'; };
  // Cada quadro fica na tela o tempo de ler o texto dele.
  const segue = () => { relogio = setTimeout(() => { mostra(atual + 1); atual < quadros.length - 1 ? segue() : para(); }, 1500 + 50 * quadros[atual].textContent.trim().length); };
  const botao = (texto, clique) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = texto; b.onclick = clique; barra.append(b); return b; };
  botao('Voltar', () => { para(); mostra(atual - 1); });
  const tocar = botao('Tocar', () => {
    if (relogio) return para();
    if (atual === quadros.length - 1) mostra(0);
    tocar.textContent = 'Pausar';
    segue();
  });
  botao('Avançar', () => { para(); mostra(atual + 1); });
  tocar.className = 'tocar';
  barra.className = 'controles';
  onde.setAttribute('aria-live', 'polite');
  barra.append(onde);
  palco.after(barra);
  figura.classList.add('ativo');
  mostra(0);
}));
