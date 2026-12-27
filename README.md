# Engenharia de Dados

Site de consulta sobre engenharia de dados: https://hugo-antunes19.github.io/engenharia-de-dados/

A página inicial é um mapa navegável dos temas. Ao escolher um, você vê o que saber antes, em todos os níveis, e para onde ir depois. Cada tema abre uma página de leitura.

## Como o mapa funciona

Cada tema é um arquivo em [`temas/`](temas/), com seus assuntos e pré-requisitos:

```yaml
nome: Orquestração
descricao: Fazer cada etapa rodar na hora certa e na ordem certa.
precisa: [ciclo-de-vida]
ajuda: [engenharia-de-software]
assuntos:
  - id: dags
    nome: DAGs
    descricao: O desenho das tarefas, sem voltas.
    precisa: [engenharia-de-software/codigo-de-pipeline]
```

A cada push na `main`, o GitHub Actions lê esses arquivos, confere tudo e publica o site. O lugar de cada tema no mapa, as ligações, a marca de "já publicado" e o bloco de pré-requisitos das páginas são gerados.

Se um pré-requisito não existe, se dois temas dependem um do outro ou se um link está quebrado, a publicação para com uma mensagem que explica o problema, e o site no ar continua como estava.

Dá para desenhar o mapa primeiro e escrever depois: um assunto sem página aparece como "em breve".

## Trilhas de estudo

[`trilhas.yaml`](trilhas.yaml) define caminhos curtos pelo mapa, para quem está começando, vem de outra área ou lê o *Fundamentals of Data Engineering*. No fim de cada aula dá para marcar como lida, e o mapa mostra o progresso. Ele fica guardado só no navegador de quem lê.

## A empresa dos exemplos

As aulas usam a [Distribuidora Aurora](https://hugo-antunes19.github.io/engenharia-de-dados/aurora/), uma empresa fictícia com pessoas, sistemas e problemas que voltam de uma aula para outra. Ela tem um banco de dados SQLite para baixar. `ferramentas/aurora.py` cria esse banco a cada publicação, sempre com os mesmos dados.

## Rodar localmente

Precisa de Python 3.10 ou mais novo.

```
pip install -r ferramentas/requirements.txt
python ferramentas/construir.py --servir
```

Antes do primeiro commit, ligue a conferência de autoria com `git config core.hooksPath .githooks`. Ela recusa commit que não seja do dono do site.

Depois abra http://localhost:8000.

## Onde fica cada coisa

```
temas/          os temas, assuntos e pré-requisitos (YAML)
trilhas.yaml    os caminhos de estudo
aurora.yaml     a empresa fictícia dos exemplos
conteudos/      as páginas de leitura, uma pasta por tema
assets/         CSS, JS e letras
ferramentas/    o gerador do site e seus testes
```

- [`AGENTS.md`](AGENTS.md): como criar temas e páginas, e como o conteúdo é escrito.
- [`DESIGN.md`](DESIGN.md): cores, letras e peças visuais.

`conteudos/banco-de-dados/` só guarda redirecionamentos de endereços antigos.

## Publicar

Em **Settings → Pages**, a origem deve ser **GitHub Actions**. Depois disso, todo push na `main` publica.
