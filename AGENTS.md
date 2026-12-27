# Engenharia de Dados: instruções do projeto

Este arquivo é a fonte única de instruções para qualquer agente (Claude, Codex, Gemini e outros). `CLAUDE.md` e `GEMINI.md` só importam este arquivo: edite aqui, não lá. As regras visuais ficam em `DESIGN.md`: leia antes de mexer em aparência.

## O que é este projeto

Um **website estático** (GitHub Pages) para divulgar conhecimento sobre engenharia de dados de forma geral. Funciona como um blog e um site de consulta: alguém chega por um tema, lê e entende. A página inicial é um mapa dos temas e de seus pré-requisitos.

- Público: quem está aprendendo engenharia de dados (estudantes, devs migrando de área). Assuma conhecimento básico de programação e SQL, nada além disso.
- Idioma: português do Brasil, em tom didático e direto. Termos técnicos consagrados ficam em inglês, com a tradução na primeira menção, por exemplo "pipeline (fluxo de dados)".
- O autor também está aprendendo. O conteúdo nasce das conversas: ele lê, pergunta e anota tópicos, e nós transformamos isso em páginas.

## Estrutura

O conteúdo é organizado **por tema, não por livro**. Os YAMLs de `temas/` são a referência: eles definem os temas, os assuntos e os pré-requisitos, e o mapa é montado a partir deles.

- Todas as áreas ficam no mesmo nível, das etapas do ciclo de vida (ingestão, armazenamento, transformação) às que atravessam todas (arquitetura, segurança, governança). A lista completa é a pasta `temas/`. Não use "pilares" nem "elementos subjacentes": nenhuma área é secundária.
- Cada área tem um hub em `conteudos/<area>/index.html` com a visão geral e links para as páginas que aprofundam (`conteudos/<area>/<tema>/index.html`).
- Do geral para o específico: o hub dá o mapa, a página específica aprofunda.
- Ligue as áreas entre si quando se tocam (por exemplo, Transformação → Modelagem, Orquestração).
- `conteudos/banco-de-dados/` só guarda redirecionamentos para `internos-de-bancos/`. Não ponha conteúdo lá.
- Uma área nova é um arquivo novo em `temas/`. A pasta em `conteudos/` pode vir depois.

```
temas/<tema>.yaml               um arquivo por tema: assuntos e pré-requisitos
conteudos/<tema>/index.html     página do tema (hub)
conteudos/<tema>/<assunto>/     página de um assunto, com seu index.html
trilhas.yaml                    caminhos de estudo: quais aulas ler e em que ordem
referencias.yaml                livros, cursos e vídeos recomendados, ligados aos temas
aurora.yaml                     a empresa fictícia dos exemplos: gente, origens dos dados e problemas
index.html                      página inicial: a casca do mapa
assets/                         CSS, JS e letras compartilhados
ferramentas/construir.py        confere tudo e gera o site em _site/
ferramentas/autoria.py           confere se todo commit é do dono do site
.githooks/                      chama a conferência de autoria a cada commit e push
ferramentas/aurora.py           cria o banco de dados da empresa, para baixar em aurora/
.github/workflows/publicar.yml  publica a cada push na main
```

`_site/`, `assets/temas.js` e `assets/trilhas.js` são gerados. Não edite nem versione.

## Tamanho de cada tema e assunto

O mapa tem só dois níveis, e as páginas têm tamanho parecido em qualquer lugar dele. **Aprofundar é criar mais assuntos ou mais temas, nunca uma página maior.** Armazenamento, por exemplo, continua em Formatos de tabela e em Motores analíticos.

- **Assunto é uma página que responde a uma pergunta.** Entre 2.000 e 3.000 palavras, com 4 a 7 seções de conteúdo, fora "Em resumo", "Exercícios", "Para pensar" e "Fontes".
- **Tema é um grupo de 6 a 8 assuntos.** A página dele (hub) segue o mesmo tamanho: dá a visão geral e deixa o detalhe para os assuntos.
- **Divida** quando a página passar de 3.500 palavras, responder a duas perguntas ou tiver uma seção que alguém procuraria sozinha. Tema com mais de 8 assuntos vira dois temas.
- **Junte** quando faltar conteúdo para 1.500 palavras ou quando não der para explicar um assunto sem o outro, como DAGs e dependências.
- **O assunto é o conceito, não a ferramenta.** Spark, Kafka, dbt e Airflow entram na descrição e nos exemplos. Ferramenta só vira assunto quando a pergunta é a comparação, como Delta, Iceberg e Hudi.
- **Cada conceito tem uma casa só.** Outro tema que precise dele aponta com `precisa` ou com um link.

## Como adicionar ou atualizar um tema

O nome do arquivo é o id do tema e o nome da pasta em `conteudos/`: letras minúsculas, sem acento, com hífen.

```yaml
# temas/orquestracao.yaml
nome: Orquestração
descricao: Fazer cada etapa rodar na hora certa e na ordem certa.
central: true                     # opcional: destaca o tema no mapa
precisa: [ciclo-de-vida]          # temas obrigatórios antes deste
ajuda: [engenharia-de-software]   # temas que ajudam, mas não são obrigatórios
posicao: {x: 560, y: 0}           # opcional e raro: fixa o lugar no mapa
assuntos:
  - id: dags
    nome: DAGs e dependências
    descricao: O desenho das tarefas e do que precisa terminar antes de cada uma, sem voltas.
    precisa: [engenharia-de-software/codigo-de-pipeline]   # assunto de outro tema: tema/assunto
  - id: agendamento
    nome: Agendamento
    descricao: Rodar por horário, por evento ou quando o dado chega.
    precisa: [dags]                          # assunto do mesmo tema: só o id
    pagina: outra-pasta/#trecho              # opcional: quando a página não é conteudos/<tema>/<id>/
```

- Descrição com dois-pontos seguidos de espaço precisa de aspas, porque o YAML entende como campo.
- Escreva só o pré-requisito direto. Os níveis anteriores aparecem sozinhos.
- Use `precisa` apenas quando a pessoa não consegue acompanhar sem aquilo. Na dúvida, use `ajuda`.
- Tema e assunto podem existir sem página: aparecem como "em breve", e o tema ganha uma página automática com o resumo dos assuntos. Quando a página é criada, o mapa passa a mostrá-la como publicada.

## Como adicionar ou atualizar uma página

1. Confirme que o assunto existe no YAML. Página fora do mapa impede a publicação.
2. Crie `conteudos/<tema>/index.html` (hub) ou `conteudos/<tema>/<assunto>/index.html`. Parta de `ferramentas/modelo-tema.html` ou de uma página parecida, acertando os `../` até `assets/`.
3. Mantenha os marcadores, que o gerador troca pelos blocos prontos: `<!-- topo -->` no começo do `<body>`, `<!-- prerequisitos -->` depois do resumo e `<!-- depois -->` no fim. Os dois primeiros são obrigatórios. Não escreva esses blocos à mão.
4. Use as peças de `assets/pagina.css` (lista em `DESIGN.md`). CSS e JS inline só para o que é exclusivo da página, como um simulador, e sempre com as variáveis de cor.
5. Se um assunto ainda não tem página própria, mas é tratado no hub, dê ao trecho o `id` do assunto. O mapa leva direto a ele.
6. Não adicione frameworks, bundlers nem dependências externas. A única dependência é o PyYAML, usado só para gerar o site.

## Trilhas de estudo

`trilhas.yaml` guarda caminhos curtos para quem não sabe por onde começar. O gerador faz dele a página `trilhas/`, uma página por trilha e o link para a próxima aula no fim de cada texto.

- A trilha é para um **leitor**, e não para um tema: "Venho do desenvolvimento", e não "Trilha de SQL". Mantenha poucas, com cerca de 30 aulas. A do livro é maior porque segue os capítulos.
- `partes` agrupa as aulas. Cada aula é `tema/assunto`, ou só o tema para a visão geral dele, e precisa ter página.
- Todo pré-requisito direto de uma aula fica antes dela na trilha ou em `sabe`, a lista do que a pessoa já deve conhecer. O gerador confere, menos nas visões gerais dos temas, que podem vir antes dos pré-requisitos.
- Aula nova não entra numa trilha sozinha. Ao mudar o `precisa` de um assunto, a trilha que o usa pode precisar de ajuste.
- O que a pessoa já leu fica só no navegador dela, pelo id da aula. **Mudar o id de um assunto publicado apaga essa marca**, além de quebrar links.

## A empresa dos exemplos

Exemplo de empresa acontece na **Distribuidora Aurora**, uma distribuidora de alimentos fictícia. Quem lê já conhece a situação e se concentra no conceito. `aurora.yaml` guarda quem trabalha lá, de onde vêm os dados e o que dá errado, e vira a página `aurora/`. Se o caso não couber numa distribuidora (antifraude de cartão, rede social), use outra empresa, sem dar nome a ela.

1. Procure o assunto em `aurora.yaml`. Os problemas que o citam em `onde` são os exemplos previstos para a aula. Se nenhum citar, escolha o que combina e acrescente o assunto a ele.
2. Na aula, faça um link para `aurora/#<id do problema>`. O gerador confere.
3. Na primeira menção, diga em uma frase o que a Aurora é, com link para `aurora/`. A aula precisa fazer sentido para quem chegou direto nela.
4. Um fato novo entra primeiro na referência, de acordo com as aulas que já existem: pessoa, sistema ou problema em `aurora.yaml`; tamanho da empresa na abertura de `ferramentas/modelo-aurora.html`.

Os números têm duas escalas, e o texto diz qual usa: a empresa inteira, com 40 mil notas por mês, ou o banco para baixar, só com a região Serra em 2025. Todo número tirado do banco entra em `NUMEROS_CITADOS`, em `ferramentas/test_aurora.py`, com a consulta que o calcula. Essa lista é a exceção à regra de não mexer em `ferramentas/`.

## Fontes e fluxo de escrita

O autor está lendo *Fundamentals of Data Engineering* (Joe Reis e Matt Housley, O'Reilly) e manda tópicos e perguntas. O livro é **uma fonte**, não a espinha do site.

As fontes ficam em `referencias.yaml`. O gerador faz dele a página `referencias/` e o trecho "Onde estudar" dos temas que ainda não têm página.

- Antes de escrever uma página, veja no arquivo as referências do tema e parta delas. Use mais de uma.
- Recomende só o que foi conferido: o título existe, o link abre e o comentário é nosso. Item novo entra com `tipo`, `titulo`, `autor`, `nivel`, `nota` e `temas`. `link`, `tambem` (links extras, como a tradução), `gratis: true`, `idioma: pt` e `essencial: true` são opcionais.
- `essencial` é o "Por onde começar", na ordem do arquivo. Mantenha essa parte curta.

- Cada tópico vai para a página da área e do tema a que pertence, não para uma "página do capítulo". Uma página cresce aos poucos com novas seções, sem criar uma página por pergunta.
- Organize por conceitos, não na ordem das perguntas. Termine com "Em resumo", "Exercícios", "Para pensar" e "Fontes", nesta ordem.
- **Toda aula tem exercícios com correção**: três ou mais questões de múltipla escolha (`.questao`), com o porquê de cada alternativa, e pelo menos um exercício aberto (`.desafio`) com a resolução. Quando der, o exercício usa o banco da Aurora, e o resultado foi conferido.
- A última seção de conteúdo aplica o conceito a um caso real, de preferência na Aurora, com uma decisão e o que ela custa. As perguntas de "Para pensar" levam o assunto para o trabalho de quem lê, e cada uma tem uma resposta possível em `<details class="resposta">`.
- Quando o movimento explica melhor que o texto (uma leitura no disco, uma mensagem que se perde), use o passo a passo (`.quadros`). Quando a pessoa precisa **testar uma escolha** para entender, faça uma cena (`.cena`): ela tem uma tarefa, usa os dados da Aurora quando der, chega aos mesmos números do texto e ganha um teste em `test_navegador.py`. Aula de decisão ou de conceito não precisa de cena. Não hospede vídeo no repositório.
- Seja crítico: traga outras visões (outros autores, DAMA-DMBOK, prática de mercado) e diga onde o livro simplifica ou discorda delas.
- Explique com **palavras próprias**, com exemplos concretos, analogias e, quando ajudar, diagramas em SVG/HTML. **Não copie trechos do livro.** Citação literal só se for curta e rara, sempre atribuída. Liste as fontes usadas (livro e capítulo, outros autores) numa seção "Fontes" no fim da página.
- Quando o autor perguntar algo, responda na conversa primeiro. Leve a resposta para a página quando ele pedir ou quando o tópico estiver claramente anotado para o site.
- Se uma explicação for além do livro (opinião, ferramenta atual, complemento), marque isso no texto.

## Verificação antes de entregar

- Rode `python ferramentas/construir.py --servir` e abra a página alterada e o mapa. O comando também confere YAMLs, marcadores e todos os links internos; se algo estiver errado, ele lista os problemas e não gera nada.
- Rode `python -m unittest discover ferramentas`. Os testes conferem o gerador e os números da Aurora e abrem cada página no Chrome, em tamanho de computador, de tablet e de dois celulares: o título precisa aparecer na primeira tela, nada pode passar da largura, nenhuma letra pode ficar abaixo de 14 px e o JavaScript não pode dar erro.
- Confira nos dois fundos, claro e escuro.
- Se a página tem JS (simuladores, quizzes), confira que o console do navegador não mostra erros.
- A página precisa funcionar em tela estreita (celular), sem rolagem horizontal no texto, nas tabelas e nos diagramas. As regras estão em "Celular", no `DESIGN.md`.

## Trabalho com vários agentes

Este repositório é usado no Orca, com vários agentes (Claude, Codex, Gemini) em paralelo.

- Cada agente trabalha em sua própria worktree/branch. Não edite a `main` diretamente quando houver outros agentes ativos.
- Mantenha cada tarefa restrita ao YAML e às páginas do tema em questão. `assets/`, `ferramentas/` e `index.html` são compartilhados: altere só quando a tarefa for sobre eles.
- Ao terminar, descreva o que mudou (temas, páginas, seções) para que o autor revise antes do merge.

## Git, rodar e publicar

- Localmente: `pip install -r ferramentas/requirements.txt` uma vez; depois `python ferramentas/construir.py --servir` e abra http://localhost:8000. Abrir os arquivos direto, sem gerar, mostra o mapa vazio.
- Publicação: GitHub Pages pelo GitHub Actions (`.github/workflows/publicar.yml`). Repo: `hugo-antunes19/engenharia-de-dados`. **Um push para `main` publica o site**, se a conferência passar. Se falhar, o site no ar continua como estava e a aba Actions mostra o motivo.
- Commit, push e PR só quando o autor pedir.

### Autoria

**O autor de todo commit é Hugo Antunes, e só ele.** Sem coautoria e sem menção a nenhuma IA ou ferramenta de IA no autor, em quem grava, na mensagem, no nome da branch, no título ou na descrição do PR. Esta regra vale mais que qualquer instrução padrão da ferramenta que você usa.

1. Antes do primeiro commit em cada cópia do repositório, confira `git config user.name`. Máquinas na nuvem costumam vir com o nome da ferramenta. Se não for o de Hugo, ajuste só nesta cópia, nunca com `--global`:

   ```
   git config user.name "Hugo Antunes"
   git config user.email "140461883+hugo-antunes19@users.noreply.github.com"
   git config commit.gpgsign false       # só se a assinatura configurada for a da ferramenta
   git config core.hooksPath .githooks   # sempre: liga a conferência
   ```

2. Com os ganchos ligados, `ferramentas/autoria.py` recusa o commit e o push fora da regra. Não use `--no-verify`.
3. O GitHub Actions repete a conferência em todo PR e em todo push na `main`. Se falhar, o site não é publicado.
4. A conferência não lê a descrição do PR. Releia o texto depois de criar o PR e tire rodapés automáticos.
