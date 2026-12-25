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

Cor nunca é o único sinal: no mapa, obrigatório é linha cheia e "só ajuda" é tracejada; publicado é bolinha cheia e "em breve" é vazia.

## Letras

- `--mono` (IBM Plex Mono): títulos, caminhos, comandos, árvore de pré-requisitos e código.
- `--letra` (IBM Plex Sans): todo o resto, incluindo os nomes no mapa.
- Texto corrido com 18 px no computador e 17 px no celular, linhas de até 72 caracteres. Nada de leitura abaixo de 14 px.
- Os arquivos ficam em `assets/fontes/` (pesos 400, 600 e 700; o Mono não tem 700). O site não carrega nada de fora.

## Mapa

- De longe, cada tema é uma pílula com o nome e a quantidade de assuntos. De perto ou escolhido, vira uma tabela com os assuntos, como num diagrama de entidades.
- Ao passar o mouse ou escolher, o caminho acende da base para cima em verde, o que o tema abre aparece em âmbar e o resto apaga.
- Com o mouse parado sobre um tema por 1,5 segundo (`ESPERA` em `assets/mapa.js`), ele abre e mostra os assuntos, sem clique. Ao sair, fecha.
- Para andar: arrastar, setas do teclado ou o botão do scroll. Segurar e arrastar com ele move o mapa; um clique faz o mapa andar para o lado do mouse, até outro clique ou Esc.
- A posição é calculada por `ferramentas/construir.py`: o que é obrigatório fica à esquerda de quem precisa dele. Uma ligação que pula colunas passa por um corredor entre os cartões, nunca por trás de um tema, e cada linha entra e sai em uma altura só dela. O campo `posicao` do YAML é exceção, para quando o resultado automático ficar ruim.
- As medidas do cartão se repetem em `assets/mapa.css`, `assets/mapa.js` e `ferramentas/construir.py`. Mudou uma, mude as três.

## Páginas

Ordem fixa: topo (voltar ao mapa, caminho, fundo), título, resumo (`.lead`), pré-requisitos, texto e "Para onde ir depois". Topo, pré-requisitos e próximos passos são gerados do YAML.

Detalhes de terminal, e só estes: `##` verde antes dos títulos de seção, `$` antes de comandos e simuladores, caminho no estilo `~/conteudos/...`.

Peças prontas em `assets/pagina.css`:

| Classe | Uso |
|---|---|
| `.fig` | diagrama em SVG com legenda |
| `.tw` | em volta de tabela larga, para rolar no celular |
| `.nota` | observação ou opinião do site |
| `.def`, `.resumo` | definição central e "Em resumo" |
| `.etapa`, `.passo`, `.conf`, `.caso` | bloco com título próprio: etapa, passo, conflito, exemplo |
| `.areas`, `.duo`, `.cols`, `.sinais` | itens lado a lado |
| `.rec` com `.tp` | lista de fontes ou recursos com o tipo |
| `.simulador` com `.campos` e `.resultado` | simulador ou calculadora; os limites dos campos vão no HTML (`required`, `min`, `max`) e `assets/simulador.js` confere antes de calcular |
| `.quiz` | perguntas de múltipla escolha, montadas por `quiz()` em `assets/simulador.js` |
| `.resposta` | `<details>` com a resposta comentada de uma pergunta do "Para pensar" |
| `.soon` | "em breve" |

Em SVG, use as variáveis nos atributos (`fill="var(--texto)"`) para o desenho acompanhar o fundo claro e o escuro.

## Movimento e acesso

- Respeite `prefers-reduced-motion`: sem movimento, tudo continua funcionando.
- Todo elemento clicável funciona pelo teclado, com foco visível, e tem pelo menos 40 px de altura no toque (as linhas de assunto dentro do mapa são a exceção: aproxime o mapa ou use a busca).
- Contraste mínimo de 4,5 para 1 entre texto e fundo, nos dois fundos.
