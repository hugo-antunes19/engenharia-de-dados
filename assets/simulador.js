// Funções comuns dos simuladores e do quiz das páginas. O visual fica em pagina.css.
const $ = seletor => document.querySelector(seletor);
const fmt = (numero, casas = 0) => numero.toLocaleString('pt-BR', { maximumFractionDigits: casas });

/* Refaz a conta a cada mudança nos campos e escreve o texto dela na saída.
   Os limites são os do HTML (required, min, max): fora deles, mostra o intervalo aceito em vez de calcular.
   Devolve uma função que preenche os campos, para os botões de exemplo. */
function calculadora(saida, campos, conta) {
  const entradas = campos.map($);
  const refaz = () => {
    const fora = entradas.find(e => !e.checkValidity());
    $(saida).textContent = fora ? `Use um número inteiro de ${fmt(+fora.min)} a ${fmt(+fora.max)}.` : conta(...entradas.map(e => +e.value));
  };
  entradas.forEach(e => e.addEventListener('input', refaz));
  refaz();
  return (...valores) => { valores.forEach((v, i) => { entradas[i].value = v; }); refaz(); };
}

// Cada pergunta é [enunciado, [opções], posição da certa, explicação]. Vale a primeira resposta.
function quiz(alvo, perguntas) {
  const caixa = $(alvo);
  caixa.innerHTML = perguntas.map(([enunciado, opcoes], i) => `<fieldset><legend>${i + 1}. ${enunciado}</legend>${
    opcoes.map((o, j) => `<label><input type="radio" name="quiz-${i}" value="${j}"> ${o}</label>`).join('')}<p class="porque" role="status"></p></fieldset>`).join('');
  caixa.addEventListener('change', e => {
    const grupo = e.target.closest('fieldset'), [, , certa, porque] = perguntas[[...caixa.children].indexOf(grupo)];
    grupo.querySelectorAll('label').forEach((opcao, j) => {
      if (j === certa) opcao.classList.add('certa');
      else if (j === +e.target.value) opcao.classList.add('errada');
    });
    grupo.querySelector('.porque').textContent = porque;
    grupo.disabled = true;
  });
}
