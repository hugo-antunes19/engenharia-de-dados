# Engenharia de Dados

Site de consulta sobre engenharia de dados, publicado com GitHub Pages. Os conteúdos são organizados por tema: cada área começa por uma página-hub com a visão geral e se aprofunda em páginas específicas.

## Áreas

Todas as áreas estão no mesmo nível. Nenhuma é "subjacente" a outra: o ciclo de vida descreve o caminho do dado, e as demais áreas atravessam esse caminho.

```
conteudos/
  ciclo-de-vida/            hub: o caminho do dado da origem ao uso, e visões alternativas
    geracao/                sistemas de origem
    ingestao/               trazer o dado para a plataforma
    armazenamento/          onde e como o dado fica guardado
    transformacao/          limpar, combinar e modelar
    disponibilizacao/       entregar para análise, ML e aplicações
  arquitetura/              warehouse, lake, lakehouse, batch vs streaming, Lambda/Kappa
  modelagem/                conceitual/lógico/físico, estrela, Inmon, Data Vault, OBT
  dataops/                  CI/CD de dados, testes, observabilidade, qualidade em produção
  orquestracao/             DAGs, agendamento, dependências
  seguranca/                acesso, criptografia, mascaramento, LGPD
  governanca/               catálogo, linhagem, metadados, qualidade, dono do dado
  engenharia-de-software/   versionamento, testes, código de pipeline
  internos-de-bancos/       como um SGBD funciona por dentro
```

As pastas só passam a existir quando a primeira página da área é escrita.

## Conteúdos publicados

| Área | Conteúdo | Caminho |
|---|---|---|
| Ciclo de vida | Ciclo de vida da engenharia de dados (hub) | `conteudos/ciclo-de-vida/` |
| Arquitetura | Arquitetura de dados: definição, camadas e diagnóstico de cliente (hub) | `conteudos/arquitetura/` |
| Arquitetura | Como descobrir a arquitetura de dados de um cliente (guia com exemplo) | `conteudos/arquitetura/diagnostico/` |
| Arquitetura | Princípios na prática: conflitos e contexto | `conteudos/arquitetura/principios/` |
| Internos de bancos | Indexação e processamento de consultas (aula interativa) | `conteudos/internos-de-bancos/indexacao-e-consultas/` |
| Internos de bancos | Transações, concorrência e recuperação (perguntas e respostas) | `conteudos/internos-de-bancos/transacoes-concorrencia-recuperacao/` |

`conteudos/banco-de-dados/` só guarda redirecionamentos dos endereços antigos.

## Estrutura de arquivos

```
index.html                      página inicial (índice dos conteúdos, agrupado por área)
conteudos/<area>/index.html     hub da área
conteudos/<area>/<tema>/        cada conteúdo numa pasta própria, com seu index.html
.nojekyll                       serve os arquivos como estão, sem processamento Jekyll
```

Para adicionar um conteúdo: crie a página, acrescente um card em `index.html` e uma linha na tabela acima.

## Rodar localmente

```
python -m http.server 8000
```

Depois abra http://localhost:8000.

## Publicar

Em **Settings → Pages**, escolha *Deploy from a branch*, branch `main`, pasta `/ (root)`.
