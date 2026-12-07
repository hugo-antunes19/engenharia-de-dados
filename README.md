# Engenharia de Dados

Arcabouço de conteúdo sobre engenharia de dados, publicado com GitHub Pages.

## Conteúdos

| Área | Conteúdo | Caminho |
|---|---|---|
| Bancos de dados | Indexação e processamento de consultas (aula interativa) | `conteudos/banco-de-dados/indexacao-e-consultas/` |
| Bancos de dados | Transações, concorrência e recuperação (perguntas e respostas) | `conteudos/banco-de-dados/transacoes-concorrencia-recuperacao/` |

## Estrutura

```
index.html                      página inicial (índice dos conteúdos)
conteudos/<area>/<tema>/        cada conteúdo numa pasta própria, com seu index.html
.nojekyll                       serve os arquivos como estão, sem processamento Jekyll
```

Para adicionar um conteúdo: crie `conteudos/<area>/<tema>/index.html` e acrescente um card em `index.html`.

## Rodar localmente

```
python -m http.server 8000
```

Depois abra http://localhost:8000.

## Publicar

Em **Settings → Pages**, escolha *Deploy from a branch*, branch `main`, pasta `/ (root)`.
