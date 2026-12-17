# Engenharia de Dados: instruções do projeto

## O que é este projeto

Um **website estático** (GitHub Pages) para divulgar conhecimento sobre engenharia de dados de forma geral. Funciona como um blog e um site de consulta: alguém chega por um tema, lê e entende.

- Público: quem está aprendendo engenharia de dados (estudantes, devs migrando de área). Assuma conhecimento básico de programação e SQL, nada além disso.
- Idioma: português do Brasil, em tom didático e direto. Termos técnicos consagrados ficam em inglês, com a tradução na primeira menção, por exemplo "pipeline (fluxo de dados)".
- O autor também está aprendendo. O conteúdo nasce das conversas: ele lê, pergunta e anota tópicos, e nós transformamos isso em páginas.

## Estrutura

```
index.html                         página inicial: um card por conteúdo, agrupado por área
conteudos/<area>/<tema>/index.html cada conteúdo numa pasta própria, página autocontida
.nojekyll                          serve os arquivos como estão
```

Áreas atuais:

| Área (pasta) | Assunto |
|---|---|
| `banco-de-dados/` | Internos de SGBD: indexação, consultas, transações. Será aprofundada depois. |
| `fundamentos/` | Fundamentos de engenharia de dados, seguindo a leitura de *Fundamentals of Data Engineering* (Joe Reis e Matt Housley, O'Reilly). Uma página por capítulo: `fundamentos/cap-01-.../`, `fundamentos/cap-02-.../`. |

Uma área nova (pipelines, modelagem, formatos de arquivo, processamento distribuído…) ganha uma pasta própria em `conteudos/` e uma seção `<h2>` em `index.html`.

## Como adicionar ou atualizar um conteúdo

1. Crie ou edite `conteudos/<area>/<tema>/index.html`. A página é autocontida, com HTML e CSS inline e sem build.
2. Reaproveite a identidade visual de `index.html`: variáveis CSS `--navy`, `--orange`, `--bg` etc., títulos em serifa e texto em Lato/system-ui.
3. Toda página tem um link "← Início" para `/` (caminho relativo `../../../`).
4. Acrescente ou atualize o card em `index.html` com uma tag do tipo (`Notas de leitura`, `Aula interativa`, `Perguntas e respostas`…).
5. Atualize a tabela de conteúdos do `README.md`.

## Notas de leitura do livro (fluxo principal agora)

O autor está lendo o livro e vai mandando tópicos e perguntas, capítulo a capítulo.

- Cada capítulo vira **uma página que cresce aos poucos**. Novos tópicos entram como novas seções da página do capítulo, sem criar uma página por pergunta.
- Organize cada página por conceitos, não na ordem das perguntas: uma introdução do capítulo, seções por conceito e, ao final, "Em resumo" e "Para pensar" (perguntas de fixação).
- Explique com **palavras próprias**, com exemplos concretos, analogias e, quando ajudar, diagramas em SVG/HTML. **Não copie trechos do livro.** Citação literal só se for curta e rara, sempre atribuída. Cite o livro e o capítulo como fonte no topo da página.
- Quando o autor perguntar algo, responda na conversa primeiro. Leve a resposta para a página quando ele pedir ou quando o tópico estiver claramente anotado para o site.
- Se uma explicação for além do livro (opinião, ferramenta atual, complemento), marque isso no texto.

## Rodar e publicar

- Localmente: `python -m http.server 8000` e abra http://localhost:8000.
- Publicação: GitHub Pages a partir da branch `main`, pasta raiz. Repo: `hugo-antunes19/engenharia-de-dados`. Um push para `main` publica.
- Commit e push só quando o autor pedir.
