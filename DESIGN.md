# Design do site

Fonte única das regras visuais. Os valores ficam em `assets/base.css`; aqui está como e quando usar cada um.

## A ideia

A página inicial é **só um mapa**: temas ligados por pré-requisitos, que se explora com arraste, zoom, busca e clique. Ao abrir um tema, a leitura tem **visual de terminal**. As duas partes usam as mesmas cores e letras.

O texto vem primeiro. O site precisa ser limpo, fácil de ler e bem estruturado. Efeito só entra quando responde a uma ação da pessoa ou mostra uma ligação.

**Não use:** neon, brilho, pixel art, gradiente decorativo, várias cores na mesma tela, sombra em cartões, rótulos em maiúsculas.

## Cores

Fundo escuro por padrão, com opção de fundo claro. Cada cor tem as duas versões em `light-dark(claro, escuro)`. Use sempre a variável, nunca o valor.

| Variável | Uso |
|---|---|
| `--fundo` | fundo da página e texto sobre botão verde |
| `--painel` | cartões, tabelas, figuras e botões |
| `--realce` | trecho destacado dentro de um painel, cabeçalho de tabela |
| `--linha` | bordas e divisões |
| `--texto` | texto principal e títulos |
| `--suave` | texto de apoio: legendas, notas, índice |
| `--verde` | links, ação principal, tema escolhido e **o caminho que vem antes** |
| `--ambar` | **o que vem depois** no mapa; nas páginas, atenção |
| `--vermelho` | só erro, risco ou passo manual em diagrama |

Cor nunca é o único sinal: no mapa, obrigatório é linha cheia e "só ajuda" é tracejada; publicado é bolinha cheia, "em breve" é vazia e já lido é um ✓.

## Letras

- `--mono` (IBM Plex Mono): títulos, caminhos, comandos, árvore de pré-requisitos e código.
- `--letra` (IBM Plex Sans): todo o resto, incluindo os nomes no mapa.
- Texto corrido com 18 px no computador e 17 px no celular, linhas de até 72 caracteres. Nada de leitura abaixo de 14 px, nem dentro de diagrama na largura do celular.
- Os arquivos ficam em `assets/fontes/` (pesos 400, 600 e 700; o Mono não tem 700). O site não carrega nada de fora.

## Mapa

- De longe, cada tema é uma pílula com o nome e a quantidade de assuntos. De perto ou escolhido, vira uma tabela com os assuntos, como num diagrama de entidades.
- Ao passar o mouse ou escolher, o caminho acende da base para cima em verde, o que o tema abre aparece em âmbar e o resto apaga.
- Com o mouse parado sobre um tema por 1,5 segundo (`ESPERA` em `assets/mapa.js`), ele abre e mostra os assuntos, sem clique. Ao sair, fecha.
- O botão embaixo do título leva às trilhas de estudo. Para quem já segue uma, ele continua na próxima aula. Cada tema mostra quantos assuntos foram lidos, como `2/7`, e ganha o ✓ quando a visão geral foi lida.
- No celular cabem poucos temas de cada vez, e "Ver tudo" abre no painel a lista de todos.
- Para andar: arrastar, setas do teclado ou o botão do scroll. Segurar e arrastar com ele move o mapa; um clique faz o mapa andar para o lado do mouse, até outro clique ou Esc.
- A posição é calculada por `ferramentas/construir.py`: o que é obrigatório fica à esquerda de quem precisa dele. Uma ligação que pula colunas passa por um corredor entre os cartões, nunca por trás de um tema, e cada linha entra e sai em uma altura só dela. O campo `posicao` do YAML é exceção, para quando o resultado automático ficar ruim.
- As medidas do cartão se repetem em `assets/mapa.css`, `assets/mapa.js` e `ferramentas/construir.py`. Mudou uma, mude as três.

## Páginas

Ordem fixa: topo (voltar ao mapa, caminho, fundo), título, resumo (`.lead`), pré-requisitos, texto e "Para onde ir depois". Topo, pré-requisitos e próximos passos são gerados do YAML.

Detalhes de terminal, e só estes: `##` verde antes dos títulos de seção, `$` antes de comandos e simuladores, caminho no estilo `~/conteudos/...`.

Peças prontas em `assets/pagina.css`:

| Classe | Uso |
|---|---|
| `.fig` | diagrama com legenda (`figcaption`) |
| `.fluxo` | caixas ligadas por setas: lado a lado no computador, uma embaixo da outra no celular |
| `.caixa` | caixa de diagrama: `<b>` com o nome e o texto de apoio. Variações: `verde`, `ambar`, `destaque` |
| `.tw` | em volta de tabela larga: rola para o lado se não couber no computador ou no tablet |
| `.nota` | observação ou opinião do site |
| `.def`, `.resumo` | definição central e "Em resumo" |
| `.etapa`, `.passo`, `.conf`, `.caso` | bloco com título próprio: etapa, passo, conflito, exemplo |
| `.areas`, `.duo`, `.cols`, `.sinais` | itens lado a lado |
| `.rec` com `.tp` | lista de fontes ou recursos com o tipo |
| `.leque` | uma caixa que liga com várias, embaixo dela. Com `.junta`, várias que ligam com a última. `--n` é o número de colunas. No celular, a ligação vira uma linha na lateral |
| `.blocos` | páginas do disco, colunas ou arquivos em fileira. `.lido` marca o que a consulta lê, e `--n` diz quantos por linha |
| `.barras` | comparação de poucas medidas: `<dl>` com o nome em `<dt>` e o valor escrito em `<dd style="--p:0.4">`, de 0 a 1 |
| `.quadros` | passo a passo tocado com botões: `<figure class="fig quadros">` com um `<div class="palco">` e um `<div>` por quadro. Precisa de `assets/quadros.js`; sem ele, os quadros aparecem empilhados |
| `.cena` | figura em que a pessoa escolhe, toca e vê a consequência, com `.tentar` (a tarefa), `.opcoes`, `.desenho` e `.simbolos`. Vem com `hidden` no HTML, e `assets/cena.js` a mostra e cria os botões, a frase e a lista de tentativas. A conta e o desenho ficam na página. Exemplos: `streaming/janelas/` e `sistemas-distribuidos/consenso/` |
| `.questao` | pergunta de múltipla escolha, com `.certa` na alternativa correta e a explicação de cada uma em `<small>` |
| `.desafio` | exercício aberto, com a resolução em `<details class="resposta">` |
| `.simulador` com `.campos` e `.resultado` | simulador ou calculadora; os limites dos campos vão no HTML (`required`, `min`, `max`) e `assets/simulador.js` confere antes de calcular |
| `.quiz` | formato antigo de múltipla escolha, ainda em três aulas de Internos de bancos (nas novas, use `.questao`), montado por `quiz()` em `assets/simulador.js` |
| `.leitura` | gerada no fim de cada aula: marcar como lida e a próxima da trilha. Funciona com `assets/progresso.js` |
| `.trilha`, `.aulas` | páginas de `trilhas/`, geradas de `trilhas.yaml` |
| `.soon` | "em breve" |

Em SVG, use as variáveis nos atributos (`fill="var(--texto)"`) para o desenho acompanhar o fundo claro e o escuro.

## Celular

Toda página é lida também em uma tela de 360 px. O CSS comum e o gerador cuidam de quase tudo, desde que a página siga isto:

- **Diagrama é texto em HTML e desenho em SVG.** Letra dentro de SVG encolhe junto com a tela: 13 px num desenho de 760 viram 6 px no celular. Monte com `.fluxo` e `.caixa`. `data-passo="E"` escreve um rótulo na seta que chega na caixa, `style="--seta: var(--ambar)"` muda a cor das setas e `.em-pe` deixa o fluxo sempre de cima para baixo.
- **Quando as ligações se cruzam** e `.fluxo` não resolve, faça dois SVGs na mesma figura, `class="largo"` e `class="estreito"`. O segundo aparece até 900 px de largura e usa um `viewBox` de no máximo 322, com letra 16. O exemplo está em `conteudos/arquitetura/diagnostico/`.
- **`.fig.larga` rola para o lado.** Fica para o desenho que não tem como empilhar, como o das tabelas do banco da Aurora.
- **Tabela é a comum**, com uma linha de cabeçalho e sem juntar células. A partir de três colunas, o gerador escreve o nome da coluna em cada célula, e no celular cada linha vira um cartão com a primeira célula no título. Quando as colunas são curtas, como as de números, ela continua tabela, com a classe `curta`.
- **Índice.** O `<aside>` some em telas de até 900 px. O gerador põe uma cópia recolhida antes da primeira seção.
- **Estilo de celular dentro da página** começa com `@media screen and (max-width: 760px)`. Sem o `screen`, ele vale também na impressão, porque uma folha A4 tem 718 px de largura útil.

Os testes reprovam qualquer letra abaixo de 14 px, diagrama ou tabela que role para o lado e link de navegação com menos de 40 px de altura.

## Movimento e acesso

- Respeite `prefers-reduced-motion`: sem movimento, tudo continua funcionando.
- Todo elemento clicável funciona pelo teclado, com foco visível, e tem pelo menos 40 px de altura no toque (as linhas de assunto dentro do mapa são a exceção: aproxime o mapa ou use a busca).
- Contraste mínimo de 4,5 para 1 entre texto e fundo, nos dois fundos.
