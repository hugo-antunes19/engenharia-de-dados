# Engenharia de Dados: instruções do projeto

Este arquivo é a fonte única de instruções para qualquer agente (Claude, Codex, Gemini e outros). `CLAUDE.md` e `GEMINI.md` só importam este arquivo: edite aqui, não lá.

## O que é este projeto

Um **website estático** (GitHub Pages) para divulgar conhecimento sobre engenharia de dados de forma geral. Funciona como um blog e um site de consulta: alguém chega por um tema, lê e entende.

- Público: quem está aprendendo engenharia de dados (estudantes, devs migrando de área). Assuma conhecimento básico de programação e SQL, nada além disso.
- Idioma: português do Brasil, em tom didático e direto. Termos técnicos consagrados ficam em inglês, com a tradução na primeira menção, por exemplo "pipeline (fluxo de dados)".
- O autor também está aprendendo. O conteúdo nasce das conversas: ele lê, pergunta e anota tópicos, e nós transformamos isso em páginas.

## Estrutura

O conteúdo é organizado **por tema, não por livro**. A árvore de áreas está no `README.md` e é a referência.

- Todas as áreas ficam no mesmo nível (ciclo de vida, arquitetura, modelagem, DataOps, orquestração, segurança, governança, engenharia de software, internos de bancos). Não use "pilares" nem "elementos subjacentes": nenhuma área é secundária.
- Cada área tem um hub em `conteudos/<area>/index.html` com a visão geral e links para as páginas que aprofundam (`conteudos/<area>/<tema>/index.html`).
- Do geral para o específico: o hub dá o mapa, a página específica aprofunda.
- Ligue as áreas entre si quando se tocam (por exemplo, Transformação → Modelagem, Orquestração).
- `conteudos/banco-de-dados/` só guarda redirecionamentos para `internos-de-bancos/`. Não ponha conteúdo lá.
- Uma área nova ganha uma pasta em `conteudos/`, uma seção `<h2>` em `index.html` e uma entrada na árvore do `README.md`.

```
index.html                      página inicial (índice dos conteúdos, agrupado por área)
conteudos/<area>/index.html     hub da área
conteudos/<area>/<tema>/        cada conteúdo numa pasta própria, com seu index.html
.nojekyll                       serve os arquivos como estão, sem processamento Jekyll
```

## Como adicionar ou atualizar um conteúdo

1. Crie ou edite `conteudos/<area>/<tema>/index.html`. A página é autocontida, com HTML, CSS e JS inline e sem build. Não adicione frameworks, bundlers nem dependências externas.
2. Reaproveite a identidade visual de `index.html`: variáveis CSS `--navy`, `--orange`, `--bg` etc., títulos em serifa e texto em Lato/system-ui.
3. Toda página tem um link "← Início" para a página inicial (caminho relativo: `../../` num hub, `../../../` numa página de tema). Páginas de tema também linkam para o hub da área.
4. Acrescente ou atualize o card em `index.html` com uma tag do tipo (`Visão geral`, `Aula interativa`, `Guia prático`, `Análise crítica`, `Perguntas e respostas`…).
5. Atualize a tabela de conteúdos do `README.md`.

## Fontes e fluxo de escrita

O autor está lendo *Fundamentals of Data Engineering* (Joe Reis e Matt Housley, O'Reilly) e manda tópicos e perguntas. O livro é **uma fonte**, não a espinha do site.

- Cada tópico vai para a página da área e do tema a que pertence, não para uma "página do capítulo". Uma página cresce aos poucos com novas seções, sem criar uma página por pergunta.
- Organize por conceitos, não na ordem das perguntas. Termine com "Em resumo" e "Para pensar" (perguntas de fixação).
- Seja crítico: traga outras visões (outros autores, DAMA-DMBOK, prática de mercado) e diga onde o livro simplifica ou discorda delas.
- Explique com **palavras próprias**, com exemplos concretos, analogias e, quando ajudar, diagramas em SVG/HTML. **Não copie trechos do livro.** Citação literal só se for curta e rara, sempre atribuída. Liste as fontes usadas (livro e capítulo, outros autores) numa seção "Fontes" no fim da página.
- Quando o autor perguntar algo, responda na conversa primeiro. Leve a resposta para a página quando ele pedir ou quando o tópico estiver claramente anotado para o site.
- Se uma explicação for além do livro (opinião, ferramenta atual, complemento), marque isso no texto.

## Verificação antes de entregar

- Sirva localmente (`python -m http.server 8000`) e abra a página alterada e a página inicial.
- Confira que os links relativos ("← Início", hub da área, cards do `index.html`) resolvem.
- Se a página tem JS (simuladores, quizzes), confira que o console do navegador não mostra erros.
- A página precisa funcionar em tela estreita (celular), sem rolagem horizontal no texto.

## Trabalho com vários agentes

Este repositório é usado no Orca, com vários agentes (Claude, Codex, Gemini) em paralelo.

- Cada agente trabalha em sua própria worktree/branch. Não edite a `main` diretamente quando houver outros agentes ativos.
- Mantenha cada tarefa restrita às páginas da área em questão. `index.html` e `README.md` são compartilhados: altere só o card ou a linha da sua página para reduzir conflitos.
- Ao terminar, descreva o que mudou (páginas, seções, cards) para que o autor revise antes do merge.

## Git, rodar e publicar

- Localmente: `python -m http.server 8000` e abra http://localhost:8000.
- Publicação: GitHub Pages a partir da branch `main`, pasta raiz. Repo: `hugo-antunes19/engenharia-de-dados`. **Um push para `main` publica o site.**
- Commit, push e PR só quando o autor pedir.
- Commits e PRs saem só em nome do usuário do Git configurado: sem `Co-Authored-By`, sem menção a IA/Claude/Codex/Gemini, sem "gerado com". Nunca altere `user.name`/`user.email` nem use `--author`.
