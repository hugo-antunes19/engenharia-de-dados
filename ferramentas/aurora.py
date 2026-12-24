"""Cria o banco de dados da Distribuidora Aurora, a empresa fictícia dos exemplos do site.

Tudo aqui é inventado. O sorteio é sempre o mesmo, então os dados saem iguais em qualquer computador e as aulas podem
citar os números. Cada parte tem o próprio sorteio: dá para acrescentar uma tabela sem mudar as outras.

O gerador do site chama arquivos() e publica o resultado em aurora/.
"""
import csv
import datetime
import functools
import io
import json
import random
import re
import sqlite3
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from types import SimpleNamespace as Registro

# As explicações ficam dentro do CREATE TABLE porque o SQLite as guarda no arquivo: quem baixa o banco também as recebe.
# A página aurora/ lê daqui. Uma coluna por linha, sempre com a explicação depois de "--".
ESQUEMA = """
CREATE TABLE erp_representantes (
  -- Um representante comercial por linha.
  representante_id INTEGER PRIMARY KEY, -- Código do representante.
  nome TEXT NOT NULL, -- Nome de quem vende.
  entrou_em TEXT NOT NULL, -- Dia em que começou na Aurora.
  saiu_em TEXT, -- Dia em que saiu. Vazio para quem continua.
  comissao REAL NOT NULL -- Parte da venda que vira comissão: 0.03 é 3%.
);
CREATE TABLE erp_clientes (
  -- Um cadastro por linha. Alguns clientes têm dois.
  cliente_id INTEGER PRIMARY KEY, -- Código do cliente no ERP.
  nome TEXT NOT NULL, -- Nome em maiúsculas e sem acento, como o ERP grava.
  cnpj TEXT NOT NULL, -- Só os números. É o que revela um cadastro repetido.
  tipo TEXT NOT NULL, -- mercado ou restaurante.
  cidade TEXT NOT NULL, -- Cidade da entrega.
  representante_id INTEGER NOT NULL REFERENCES erp_representantes, -- Quem atende o cliente hoje. O ERP não guarda quem atendia antes.
  cadastrado_em TEXT NOT NULL -- Dia do cadastro.
);
CREATE TABLE erp_produtos (
  -- Um produto por linha.
  produto_id INTEGER PRIMARY KEY, -- Código do produto.
  nome TEXT NOT NULL, -- Nome do produto.
  categoria TEXT NOT NULL, -- Mercearia, Frios e laticínios, Congelados ou Bebidas.
  embalagem TEXT NOT NULL, -- O que a Aurora vende: a caixa, o fardo ou a peça.
  preco_tabela REAL NOT NULL, -- Preço de hoje da embalagem, em reais. O ERP não guarda os preços antigos.
  refrigerado INTEGER NOT NULL, -- 1 se viaja no caminhão refrigerado, 0 se não.
  validade_dias INTEGER NOT NULL -- Quantos dias o produto dura no estoque.
);
CREATE TABLE erp_pedidos (
  -- Um pedido por linha.
  pedido_id INTEGER PRIMARY KEY, -- Número do pedido.
  cliente_id INTEGER NOT NULL REFERENCES erp_clientes, -- Quem comprou.
  representante_id INTEGER REFERENCES erp_representantes, -- Quem vendeu. Vazio nos pedidos da loja online.
  canal TEXT NOT NULL, -- representante ou loja online.
  pedido_loja TEXT REFERENCES loja_pedidos (numero), -- Número do pedido na loja online, copiado à mão.
  feito_em TEXT NOT NULL, -- Dia em que o pedido entrou no ERP. É a data que o comercial usa.
  situacao TEXT NOT NULL, -- faturado (já tem nota), cancelado ou aberto (ainda sem nota).
  valor REAL NOT NULL -- Total do pedido, em reais.
);
CREATE TABLE erp_notas_fiscais (
  -- Uma nota fiscal por linha. Um pedido pode sair em duas notas.
  nota_id INTEGER PRIMARY KEY, -- Número da nota.
  pedido_id INTEGER NOT NULL REFERENCES erp_pedidos, -- Pedido que deu origem à nota.
  emitida_em TEXT NOT NULL, -- Dia da emissão. É a data que o financeiro usa.
  situacao TEXT NOT NULL, -- emitida ou cancelada. A cancelada não conta como venda.
  valor REAL NOT NULL -- Total da nota, em reais.
);
CREATE TABLE erp_itens_pedido (
  -- Um produto de um pedido por linha.
  pedido_id INTEGER NOT NULL REFERENCES erp_pedidos, -- Pedido a que o item pertence.
  item INTEGER NOT NULL, -- Posição do item no pedido: 1, 2, 3.
  produto_id INTEGER NOT NULL REFERENCES erp_produtos, -- Produto vendido.
  quantidade INTEGER NOT NULL, -- Quantas embalagens.
  preco_unitario REAL NOT NULL, -- Preço de cada embalagem no dia do pedido, já com desconto.
  nota_id INTEGER REFERENCES erp_notas_fiscais, -- Nota em que o item saiu. Vazio se o pedido não foi faturado.
  PRIMARY KEY (pedido_id, item)
);
CREATE TABLE loja_pedidos (
  -- Um pedido da loja online por linha, como a agência guarda no PostgreSQL.
  numero TEXT PRIMARY KEY, -- Número do pedido na loja, como W2041.
  criado_em TEXT NOT NULL, -- Dia e hora da compra em UTC, três horas à frente do horário de Brasília.
  cnpj TEXT NOT NULL, -- CNPJ de quem comprou, só os números.
  total REAL NOT NULL, -- Total da compra, em reais.
  itens TEXT NOT NULL, -- JSON com a lista de produtos, quantidades e preços.
  metadata TEXT NOT NULL -- JSON com o cupom e o aparelho usado. O formato muda quando a agência muda a loja.
);
CREATE TABLE crm_clientes (
  -- Um cliente ou possível cliente por linha, como o comercial digitou.
  crm_id TEXT PRIMARY KEY, -- Código no CRM. Não existe em nenhum outro sistema.
  nome TEXT NOT NULL, -- Nome escrito por uma pessoa, com acento.
  cnpj TEXT, -- Com pontos e barra. Às vezes vazio.
  cidade TEXT NOT NULL, -- Cidade, às vezes abreviada.
  status TEXT NOT NULL, -- ativo, inativo ou prospecto (ainda não comprou). O comercial atualiza quando lembra.
  contato TEXT NOT NULL, -- Pessoa que faz as compras. É dado pessoal.
  email TEXT NOT NULL, -- E-mail dessa pessoa. É dado pessoal.
  telefone TEXT NOT NULL, -- Telefone dessa pessoa. É dado pessoal.
  atualizado_em TEXT NOT NULL -- Última vez que alguém mexeu no cadastro.
);
CREATE TABLE planilha_devolucoes (
  -- Uma linha da planilha de devoluções por linha, do jeito que foi digitada.
  linha INTEGER PRIMARY KEY, -- Posição na planilha.
  data TEXT NOT NULL, -- Dia da devolução, escrito de três jeitos.
  nota TEXT NOT NULL, -- Número da nota, às vezes com NF na frente, às vezes errado.
  cliente TEXT NOT NULL, -- Nome do cliente, sem o código.
  valor TEXT NOT NULL, -- Valor em texto, com vírgula, com R$ ou com ponto.
  motivo TEXT -- Motivo escrito à mão, às vezes vazio.
);
CREATE TABLE devolucoes (
  -- A planilha depois de conferida linha por linha. É o gabarito de quem for limpar a original.
  devolucao_id INTEGER PRIMARY KEY, -- Número da devolução.
  nota_id INTEGER NOT NULL REFERENCES erp_notas_fiscais, -- Nota do produto devolvido.
  devolvida_em TEXT NOT NULL, -- Dia em que o produto voltou.
  lancada_em TEXT NOT NULL, -- Segunda-feira em que a devolução foi digitada na planilha.
  motivo TEXT NOT NULL, -- avaria, pedido errado, temperatura, validade curta ou recusa.
  valor REAL NOT NULL -- Valor devolvido, em reais.
);
CREATE TABLE cargas (
  -- Uma execução da carga das 2h por linha. Aqui é a empresa inteira, não só a região Serra.
  dia TEXT PRIMARY KEY, -- Madrugada em que a carga rodou.
  comecou_em TEXT NOT NULL, -- Quando começou.
  terminou_em TEXT, -- Quando terminou. Vazio se falhou.
  situacao TEXT NOT NULL, -- ok ou falhou.
  linhas INTEGER, -- Linhas copiadas do ERP. Vazio se falhou.
  percebida_em TEXT, -- Só nas falhas: quando alguém percebeu.
  percebida_por TEXT -- Só nas falhas: quem percebeu.
);
CREATE TABLE caminhao_leituras (
  -- Uma leitura do sensor de temperatura por linha, de dois caminhões refrigerados, em 13 de novembro de 2025.
  caminhao TEXT NOT NULL, -- C1 ou C2.
  lida_em TEXT NOT NULL, -- Quando o sensor mediu.
  recebida_em TEXT NOT NULL, -- Quando a leitura chegou à Aurora.
  temperatura REAL NOT NULL -- Graus Celsius dentro do baú. -999 é defeito do sensor.
);
"""

# As duas contas de faturamento, mês a mês, e o que explica a diferença entre elas.
CONTA = """
WITH vendas AS (
  SELECT substr(p.feito_em, 1, 7) AS mes_do_pedido, substr(n.emitida_em, 1, 7) AS mes_da_nota, n.valor
  FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id)
  WHERE n.situacao = 'emitida'
), meses AS (
  SELECT mes_da_nota AS mes, sum(valor) AS das_notas,
         sum(CASE WHEN mes_do_pedido < mes_da_nota THEN valor ELSE 0 END) AS nota_de_antes
  FROM vendas GROUP BY 1
), devolvido AS (
  SELECT substr(devolvida_em, 1, 7) AS mes, sum(valor) AS valor FROM devolucoes GROUP BY 1
)
SELECT mes,
       (SELECT round(sum(p.valor), 2) FROM erp_pedidos p WHERE p.situacao = 'faturado' AND substr(p.feito_em, 1, 7) = mes) AS comercial,
       (SELECT round(coalesce(sum(v.valor), 0), 2) FROM vendas v WHERE v.mes_do_pedido = mes AND v.mes_da_nota > mes) AS nota_depois,
       round(nota_de_antes, 2) AS nota_de_antes,
       round(d.valor, 2) AS devolucoes,
       round(das_notas - d.valor, 2) AS financeiro
FROM meses JOIN devolvido d USING (mes) ORDER BY mes
"""

# As duas contagens de "cliente ativo" no fim de 2025: a do painel (comprou nos últimos 90 dias) e a do CRM (o status).
CLIENTES_ATIVOS = """
SELECT (SELECT count(DISTINCT p.cliente_id) FROM erp_pedidos p JOIN erp_notas_fiscais n USING (pedido_id)
        WHERE n.situacao = 'emitida' AND n.emitida_em > date('2025-12-31', '-90 days')) AS painel,
       (SELECT count(*) FROM crm_clientes WHERE status = 'ativo') AS crm
"""


def dicionario():
    """O que cada tabela e cada coluna guarda: {tabela: (explicação, {coluna: explicação})}."""
    return {tabela: (corpo.split("--", 1)[1].split("\n")[0].strip(), dict(re.findall(r"^  ([a-z_]+) .*?-- (.+)$", corpo, re.M)))
            for tabela, corpo in re.findall(r"CREATE TABLE (\w+) \((.*?)\n\);", ESQUEMA, re.S)}


# ---------- o que não é sorteado ----------

# Escolhida porque nela cada problema aparece com clareza em março, o mês que as aulas mais usam. Trocar muda todos os números.
SEMENTE = 755

# O banco é uma foto da noite de 31 de dezembro de 2025.
INICIO, FIM = datetime.date(2025, 1, 1), datetime.date(2025, 12, 31)
FERIADOS = {datetime.date(2025, mes, dia) for mes, dia in ((1, 1), (3, 3), (3, 4), (4, 18), (4, 21), (5, 1), (6, 19), (11, 20), (12, 25))}
MOVIMENTO = (94, 90, 98, 102, 100, 103, 101, 97, 99, 103, 108, 126)  # vendas de cada mês, contra 100 de um mês comum

SEDE = "Santa Lívia"
CIDADES = {SEDE: 40, "Alto Cedro": 24, "Vale do Sino": 16, "Pedra Miúda": 12, "São Brás da Serra": 8}  # com o peso de cada uma
ABREVIADAS = {"Santa Lívia": "Sta. Lívia", "Alto Cedro": "Alto Cedro - Centro", "Vale do Sino": "V. do Sino",
              "Pedra Miúda": "Pedra Miuda", "São Brás da Serra": "S. Brás da Serra"}

IVONE, CICERO, JONAS, LUCIA = 21, 22, 23, 24
JONAS_SAIU = datetime.date(2025, 8, 15)  # a carteira dele passou para Ivone e Lúcia
REPRESENTANTES = [(IVONE, "Ivone Prado", "2014-03-10", None, 0.03), (CICERO, "Cícero Lemos", "2018-08-01", None, 0.03),
                  (JONAS, "Jonas Teles", "2020-02-03", JONAS_SAIU.isoformat(), 0.03), (LUCIA, "Lúcia Barreto", "2022-05-16", None, 0.025)]

# nome, categoria, embalagem, preço em centavos no começo do ano, refrigerado, validade em dias, procura do mercado, procura do restaurante
PRODUTOS = [Registro(produto_id=n, **dict(zip(("nome", "categoria", "embalagem", "preco", "refrigerado", "validade", "mercado", "restaurante"), dados)))
            for n, dados in enumerate((
                ("Arroz branco 5 kg", "Mercearia", "fardo com 6", 14800, 0, 360, 9, 7),
                ("Feijão carioca 1 kg", "Mercearia", "fardo com 10", 7600, 0, 240, 8, 6),
                ("Açúcar cristal 5 kg", "Mercearia", "fardo com 6", 11200, 0, 720, 6, 3),
                ("Farinha de trigo 5 kg", "Mercearia", "fardo com 5", 9250, 0, 180, 4, 5),
                ("Macarrão espaguete 500 g", "Mercearia", "caixa com 20", 7900, 0, 540, 6, 3),
                ("Óleo de soja 900 ml", "Mercearia", "caixa com 20", 15200, 0, 300, 8, 8),
                ("Molho de tomate 2 kg", "Mercearia", "caixa com 6", 8800, 0, 360, 3, 6),
                ("Café torrado 500 g", "Mercearia", "caixa com 10", 21900, 0, 300, 7, 3),
                ("Sal refinado 1 kg", "Mercearia", "fardo com 10", 2100, 0, 720, 2, 2),
                ("Leite integral 1 L", "Frios e laticínios", "caixa com 12", 6200, 0, 120, 8, 4),
                ("Queijo muçarela 4 kg", "Frios e laticínios", "peça", 14600, 1, 60, 5, 9),
                ("Presunto cozido 3,5 kg", "Frios e laticínios", "peça", 9600, 1, 45, 4, 6),
                ("Manteiga 200 g", "Frios e laticínios", "caixa com 12", 11800, 1, 120, 4, 3),
                ("Requeijão 1,5 kg", "Frios e laticínios", "balde", 3400, 1, 60, 1, 6),
                ("Iogurte natural 170 g", "Frios e laticínios", "bandeja com 24", 5200, 1, 40, 6, 1),
                ("Peito de frango congelado 1 kg", "Congelados", "caixa com 12", 16800, 1, 270, 5, 8),
                ("Batata pré-frita congelada 2 kg", "Congelados", "caixa com 6", 12400, 1, 360, 3, 8),
                ("Hambúrguer congelado 56 g", "Congelados", "caixa com 36", 9800, 1, 180, 4, 4),
                ("Pão de queijo congelado 1 kg", "Congelados", "caixa com 8", 13200, 1, 180, 5, 4),
                ("Refrigerante de cola 2 L", "Bebidas", "fardo com 6", 4800, 0, 180, 9, 6),
                ("Água mineral 500 ml", "Bebidas", "fardo com 12", 1450, 0, 360, 6, 5),
                ("Suco de uva 1 L", "Bebidas", "caixa com 12", 9900, 0, 360, 4, 3),
            ), 101)]
CAFE, OLEO = 108, 106
REAJUSTES = {datetime.date(2025, 4, 1): {CAFE: 14, OLEO: 4}, datetime.date(2025, 9, 1): {CAFE: 9, OLEO: 3}}  # em porcento

COMECOS = {"mercado": ("Mercado", "Supermercado", "Mercearia", "Empório", "Minimercado"),
           "restaurante": ("Restaurante", "Lanchonete", "Pizzaria", "Churrascaria", "Cantina")}
NOMES = {"mercado": ("Bom Preço", "Três Irmãos", "Sol Nascente", "Primavera", "Boa Vista", "Central", "da Praça", "Estrela", "Avenida", "Paraíso",
                     "Popular", "Econômico", "Nova Era", "Horizonte", "Ipê Amarelo", "Jatobá", "Araucária", "Beija-Flor", "Mirante", "Vale Verde",
                     "Colina", "Girassol", "Alvorada", "Esperança", "União", "Dois Amigos"),
         "restaurante": ("Dona Cida", "Seu Juca", "do Tropeiro", "Fogão a Lenha", "Sabor Caseiro", "Panela de Barro", "Brasa Viva", "Massa Fina",
                         "Forno de Pedra", "Bom Apetite", "Colher de Pau", "Recanto", "Estação", "Boa Mesa", "Rancho Alegre", "Sabiá", "Mesa Farta",
                         "Casa Velha", "Ponto Certo", "Varanda")}
PESSOAS = (("Adriana", "Aline", "Antônio", "Beatriz", "Carlos", "Célia", "Daniel", "Elaine", "Fábio", "Gustavo", "Helena", "Joana", "João", "Júlio",
            "Laura", "Luciana", "Marina", "Marta", "Paulo", "Pedro", "Rafael", "Rita", "Sérgio", "Teresa", "Vítor"),
           ("Alves", "Amaral", "Barros", "Campos", "Cunha", "Dias", "Farias", "Freitas", "Lopes", "Moraes", "Nunes", "Pires", "Ramos", "Rocha", "Vieira"))
MOTIVOS = {"avaria": ("avaria", "Avaria", "avariado", "caixa amassada"), "pedido errado": ("pedido errado", "Pedido errado", "veio a mais", "qtd errada"),
           "temperatura": ("temperatura", "Temperatura", "chegou quente"), "validade curta": ("validade", "validade curta", "vence logo"),
           "recusa": ("recusa", "cliente recusou")}  # o motivo certo e os jeitos de escrever na planilha

DIA_DO_CAMINHAO = datetime.date(2025, 11, 13)


# ---------- peças ----------

class Sorteio:
    """Sorteios sempre iguais. Usa só random(), a função que o Python promete não mudar de uma versão para outra."""

    def __init__(self, semente):
        self.numero = random.Random(f"{semente} {SEMENTE}").random  # de 0 a 1

    def chance(self, porcento):
        return self.numero() * 100 < porcento

    def inteiro(self, de, ate):
        return de + int(self.numero() * (ate - de + 1))

    def um(self, opcoes):
        return opcoes[self.inteiro(0, len(opcoes) - 1)]

    def com_peso(self, pesos):
        """Uma das chaves de {opção: peso}."""
        sobra = self.inteiro(1, sum(pesos.values()))
        for opcao, peso in pesos.items():
            sobra -= peso
            if sobra <= 0:
                return opcao

    def dia(self, de, ate):
        return de + datetime.timedelta(self.inteiro(0, (ate - de).days))


def dia_util(dia, depois=0):
    """O primeiro dia útil a partir de um dia, ou o que vem tantos dias úteis depois dele."""
    while dia.weekday() > 4 or dia in FERIADOS or depois:
        if dia.weekday() < 5 and dia not in FERIADOS:
            depois -= 1
        dia += datetime.timedelta(1)
    return dia


def como_no_erp(nome):
    return "".join(ch for ch in unicodedata.normalize("NFD", nome) if unicodedata.category(ch) != "Mn").upper()


def cnpj_inventado(s):
    """Quatorze números com o último dígito verificador errado, para nunca ser o CNPJ de uma empresa real."""
    numeros = [s.inteiro(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    for _ in range(2):
        resto = sum(n * (i % 8 + 2) for i, n in enumerate(reversed(numeros))) % 11
        numeros.append(0 if resto < 2 else 11 - resto)
    numeros[-1] = (numeros[-1] + 1) % 10
    return "".join(map(str, numeros))


def com_pontos(cnpj):
    return f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"


def preco_no_dia(produto, dia):
    preco = produto.preco
    for desde, aumentos in REAJUSTES.items():
        if dia >= desde:
            preco += preco * aumentos.get(produto.produto_id, 0) // 100
    return preco


def total(itens):
    """Em centavos. O dinheiro só vira reais na hora de gravar, para a conta fechar."""
    return sum(i.quantidade * i.preco for i in itens)


# ---------- a história da região Serra em 2025 ----------

def cria_clientes():
    """Os clientes de verdade. Cada um tem um ou dois cadastros no ERP."""
    s, clientes, nomes = Sorteio("clientes"), [], set()
    while len(clientes) < 114:
        tipo = "mercado" if s.chance(58) else "restaurante"
        nome = f"{s.um(COMECOS[tipo])} {s.um(NOMES[tipo])}"
        if nome in nomes:
            continue
        nomes.add(nome)
        c = Registro(nome=nome, tipo=tipo, cnpj=cnpj_inventado(s), cidade=s.com_peso(CIDADES), cadastros=[],
                     vendedor=s.com_peso({IVONE: 30, CICERO: 27, JONAS: 25, LUCIA: 18}), desde=INICIO, ate=FIM,
                     ritmo=s.inteiro(8, 16) if tipo == "mercado" else s.inteiro(11, 24),  # dias entre uma compra e outra
                     usa_loja=75 if s.chance(26) else 6)
        c.herdeiro = s.um((IVONE, IVONE, LUCIA)) if c.vendedor == JONAS else c.vendedor
        cadastro = s.dia(datetime.date(2015, 1, 5), datetime.date(2024, 11, 29))
        if s.chance(16):
            c.desde = cadastro = s.dia(datetime.date(2025, 2, 3), datetime.date(2025, 10, 31))
        elif c.vendedor == JONAS and s.chance(35):
            c.ate = s.dia(JONAS_SAIU, datetime.date(2025, 9, 30))  # foi embora depois que o representante saiu
        elif s.chance(19):
            c.ate = s.dia(datetime.date(2025, 3, 1), datetime.date(2025, 11, 30))
        c.cadastros.append(Registro(desde=cadastro, nome=como_no_erp(nome)))
        clientes.append(c)
    # Quem redigita os pedidos da loja nem sempre acha o cliente e cria outro cadastro.
    for c in [c for c in clientes if c.usa_loja == 75 and c.desde == INICIO and c.ate == FIM][:6]:
        c.cadastros.append(Registro(desde=s.dia(datetime.date(2025, 3, 10), datetime.date(2025, 8, 29)), nome=como_no_erp(c.nome) + " LTDA"))
    for n, cadastro in enumerate(sorted((k for c in clientes for k in c.cadastros), key=lambda k: k.desde), 1001):
        cadastro.cliente_id = n
    return clientes


def cria_pedidos(clientes):
    """As compras do ano, em dois sistemas. As da loja são redigitadas no ERP, e às vezes somem, dobram ou saem erradas."""
    s, loja, erp = Sorteio("pedidos"), [], []

    def pedido(c, dia, itens, compra=None):
        cadastros = [k for k in c.cadastros if k.desde <= dia] or c.cadastros
        erp.append(Registro(cliente=c, cadastro=s.um(cadastros) if compra else cadastros[0], loja=compra, feito_em=dia, itens=itens,
                            vendedor=None if compra else c.herdeiro if dia >= JONAS_SAIU else c.vendedor))

    for c in clientes:
        dia = c.desde + datetime.timedelta(s.inteiro(0, c.ritmo))
        while dia <= c.ate:
            pela_loja, itens = s.chance(c.usa_loja), []
            for _ in range(s.inteiro(3, 6) if c.tipo == "mercado" else s.inteiro(2, 5)):
                produto = s.com_peso({n: getattr(p, c.tipo) for n, p in enumerate(PRODUTOS)})
                if any(i.produto is PRODUTOS[produto] for i in itens):
                    continue
                quantidade = s.inteiro(1, 4) if c.tipo == "mercado" else s.inteiro(1, 2)
                desconto = 0 if pela_loja else s.inteiro(0, 5)
                itens.append(Registro(produto=PRODUTOS[produto], quantidade=quantidade, pedida=quantidade, nota=None,
                                      preco=preco_no_dia(PRODUTOS[produto], dia) * (100 - desconto) // 100))
            if pela_loja:
                compra = Registro(cliente=c, hora=datetime.datetime(dia.year, dia.month, dia.day, s.inteiro(6, 23), s.inteiro(0, 59), s.inteiro(0, 59)),
                                  itens=itens, cupom="FRETEGRATIS" if s.chance(18) else None, aparelho=s.um(("celular", "celular", "computador")))
                loja.append(compra)
                entrada = dia_util(dia if compra.hora.hour < 15 else dia + datetime.timedelta(1))
                digitados = [Registro(**vars(i)) for i in itens]
                if s.chance(4):
                    digitados[0].quantidade *= 10  # um zero a mais
                vezes = s.com_peso({1: 96, 0: 2, 2: 2})
                for _ in range(vezes if entrada <= FIM else 0):
                    pedido(c, entrada, [Registro(**vars(i)) for i in digitados], compra)
            elif dia_util(dia) <= FIM:
                pedido(c, dia_util(dia), itens)
            dia += datetime.timedelta(max(3, c.ritmo * 100 // MOVIMENTO[dia.month - 1] + s.inteiro(-3, 3)))
    loja.sort(key=lambda p: p.hora)
    for n, p in enumerate(loja, 2001):
        p.numero = f"W{n}"
    erp.sort(key=lambda p: p.feito_em)
    for n, p in enumerate(erp, 10001):
        p.pedido_id = n
    return loja, erp


def emite_notas(pedidos):
    """A nota sai um ou dois dias úteis depois do pedido. Alguns pedidos saem em duas notas, e algumas notas são refeitas."""
    s, notas = Sorteio("notas"), []

    def nota(p, dia, itens, situacao="emitida"):
        notas.append(Registro(pedido=p, emitida_em=dia, situacao=situacao, valor=total(itens), itens=itens))
        if situacao == "emitida":
            p.situacao = "faturado"
            for i in itens:
                i.nota = notas[-1]

    for p in pedidos:
        p.situacao = "cancelado" if s.chance(3) else "aberto"
        dia = dia_util(p.feito_em, 2 if s.chance(28) else 1)
        if p.situacao == "cancelado" or dia > FIM:
            continue
        if s.chance(1.5):
            nota(p, dia, p.itens, "cancelada")
            if (dia := dia_util(dia, 1)) > FIM:
                continue
        resto, corte = dia_util(dia, s.inteiro(2, 4)), s.inteiro(1, max(1, len(p.itens) - 1))
        if len(p.itens) > 1 and resto <= FIM and s.chance(5):
            nota(p, dia, p.itens[:corte])
            nota(p, resto, p.itens[corte:])
        else:
            nota(p, dia, p.itens)
    notas.sort(key=lambda n: n.emitida_em)
    for n, registro in enumerate(notas, 50001):
        registro.nota_id = n
    return notas


def cria_devolucoes(notas):
    s, devolucoes = Sorteio("devolucoes"), []
    for n in notas:
        a_mais = [i for i in n.itens if i.quantidade > i.pedida]
        frios = [i for i in n.itens if i.produto.refrigerado]
        voltou = dia_util(n.emitida_em, s.inteiro(1, 4))
        if n.situacao == "cancelada":
            continue
        if a_mais and s.chance(90):
            motivo, valor = "pedido errado", sum((i.quantidade - i.pedida) * i.preco for i in a_mais)
        elif frios and n.pedido.cliente.cidade != SEDE and n.emitida_em == DIA_DO_CAMINHAO - datetime.timedelta(1):
            motivo, valor, voltou = "temperatura", total(frios), DIA_DO_CAMINHAO  # estava no caminhão C2
        elif s.chance(2.2):
            item = s.um(n.itens)
            motivo, valor = s.com_peso({"avaria": 45, "validade curta": 25, "recusa": 20, "pedido errado": 10}), s.inteiro(1, item.quantidade) * item.preco
        else:
            continue
        segunda = voltou + datetime.timedelta(-voltou.weekday() % 7)
        if segunda <= FIM:
            devolucoes.append(Registro(nota=n, voltou=voltou, segunda=segunda, motivo=motivo, valor=valor))
    devolucoes.sort(key=lambda d: (d.segunda, d.voltou))
    return devolucoes


def digita_planilha(devolucoes):
    """As mesmas devoluções como uma pessoa digita: três formatos de data, valores em texto, linhas repetidas e erradas."""
    s, linhas = Sorteio("planilha"), []
    for n, d in enumerate(devolucoes):
        data = d.voltou.replace(year=2015) if n == 40 else d.voltou
        nota = d.nota.nota_id + (40000 if n in (17, 62) else 0)
        reais = f"{d.valor / 100:_.2f}".replace(".", ",").replace("_", ".")
        linha = (s.com_peso({f"{data:%d/%m/%Y}": 78, f"{data:%d/%m/%y}": 14, data.isoformat(): 8}),
                 s.com_peso({f"{nota}": 85, f"NF {nota}": 10, f"nf-{nota}": 5}),
                 d.nota.pedido.cliente.nome.split(" ", 1)[1],
                 s.com_peso({reais: 74, f"R$ {reais}": 16, f"{d.valor / 100}": 10}),
                 None if s.chance(4) else s.um(MOTIVOS[d.motivo]))
        linhas += [linha] * (2 if n % 27 == 9 else 1)
    return [(n, *linha) for n, linha in enumerate(linhas, 2)]  # a linha 1 da planilha é o cabeçalho


def preenche_crm(clientes):
    s, linhas = Sorteio("crm"), []

    def pessoa():
        nome = f"{s.um(PESSOAS[0])} {s.um(PESSOAS[1])}"
        return nome, como_no_erp(nome).lower().replace(" ", "."), f"(00) 9{s.inteiro(1000, 9999)}-{s.inteiro(1000, 9999)}"

    def linha(nome, cnpj, cidade, status, mexeu):
        contato, usuario, telefone = pessoa()
        site = re.sub(r"[^a-z]", "", como_no_erp(nome).lower())
        linhas.append((nome, None if s.chance(7) else com_pontos(cnpj), ABREVIADAS[cidade] if s.chance(9) else cidade, status,
                       contato, f"{usuario}@{site}.example", telefone, mexeu.isoformat()))

    for c in clientes:
        if s.chance(5):
            continue  # nunca foi cadastrado no CRM
        status = "inativo" if c.ate < FIM and s.chance(15) else "ativo"
        linha(c.nome, c.cnpj, c.cidade, status, s.dia(datetime.date(2023, 1, 9), FIM))
    livres = sorted({f"{a} {b}" for tipo in COMECOS for a in COMECOS[tipo] for b in NOMES[tipo]} - {c.nome for c in clientes})
    for _ in range(12):
        linha(livres.pop(s.inteiro(0, len(livres) - 1)), cnpj_inventado(s), s.com_peso(CIDADES), "prospecto", s.dia(datetime.date(2024, 6, 3), FIM))
    return [(f"C{n * 37 % 9000 + 1000}", *linha) for n, linha in enumerate(linhas, 1)]


def roda_cargas():
    s, linhas = Sorteio("cargas"), []
    for n in range(365):
        dia = INICIO + datetime.timedelta(n)
        duas_horas = datetime.datetime(dia.year, dia.month, dia.day, 2)
        if s.chance(14):
            quem = s.com_peso({"Otávio": 35, "Sônia": 25, "Renato": 20, "Nelson": 20})
            manha = dia_util(dia)
            quando = datetime.datetime(manha.year, manha.month, manha.day, 7 if quem == "Nelson" else s.inteiro(8, 10), s.inteiro(5, 55))
            linhas.append((f"{dia}", f"{duas_horas}", None, "falhou", None, f"{quando}", quem))
        else:
            fim = duas_horas + datetime.timedelta(seconds=s.inteiro(1400, 1700) + n * 2)
            linhas.append((f"{dia}", f"{duas_horas}", f"{fim}", "ok", 1_900_000 + n * 1_310 + s.inteiro(-200, 200), None, None))
    return linhas


def le_caminhoes():
    """Leituras a cada dois minutos. O C2 fica sem sinal das 13h58 às 14h38, e é nesse trecho que a refrigeração falha."""
    s, linhas = Sorteio("caminhao"), []
    for caminhao in ("C1", "C2"):
        graus = 30  # em décimos de grau
        for n in range(301):
            lida = datetime.datetime(2025, 11, 13, 5, 30, 10) + datetime.timedelta(minutes=2 * n)
            minutos = lida.hour * 60 + lida.minute
            graus += s.inteiro(-3, 3) + (30 - graus) // 8
            if caminhao == "C2" and 13 * 60 + 52 <= minutos <= 14 * 60 + 44:
                graus = 34 + (minutos - 13 * 60 - 52) * 5 // 2 + s.inteiro(-2, 2)
            chegou = lida + datetime.timedelta(seconds=2)
            if caminhao == "C2" and 13 * 60 + 58 <= minutos < 14 * 60 + 38:
                chegou = datetime.datetime(2025, 11, 13, 14, 38)
            defeito = s.chance(.7)
            linhas.append((caminhao, f"{lida}", f"{chegou}", -999 if defeito else graus / 10))
            if s.chance(1):
                linhas.append((*linhas[-1][:2], f"{chegou + datetime.timedelta(seconds=30)}", linhas[-1][3]))  # o aparelho reenviou
    return sorted(linhas, key=lambda linha: linha[2])


def arquivos_de_frete(notas):
    """Um CSV por semana, como a transportadora manda. O formato muda em julho e em outubro, sem aviso."""
    s, semanas = Sorteio("frete"), {}
    for n in notas:
        entrega = dia_util(n.emitida_em, 1)
        if n.situacao == "cancelada" or entrega > FIM or any(i.produto.refrigerado for i in n.itens):
            continue  # o que é refrigerado vai no caminhão da Aurora
        frete, peso = 1800 + n.valor * 12 // 1000, sum(i.quantidade for i in n.itens) * s.inteiro(9, 14)
        sexta = entrega + datetime.timedelta((4 - entrega.weekday()) % 7)
        com_virgula = f"{frete / 100:.2f}".replace(".", ",")
        if sexta < datetime.date(2025, 7, 1):
            cabecalho, linha = "nota,cidade,entregue_em,valor_frete", f"{n.nota_id},{n.pedido.cliente.cidade},{entrega},{frete / 100:.2f}"
        elif sexta < datetime.date(2025, 10, 1):
            cabecalho, linha = "nota;cidade;entregue_em;vl_frete", f"{n.nota_id};{n.pedido.cliente.cidade};{entrega:%d/%m/%Y};{com_virgula}"
        else:
            cabecalho, linha = "nf;cidade;peso_kg;entregue_em;vl_frete", f"{n.nota_id};{n.pedido.cliente.cidade};{peso};{entrega:%d/%m/%Y};{com_virgula}"
        semanas.setdefault(f"frete/{sexta}.csv", [cabecalho]).append(linha)
    return {nome: "\n".join(linhas) + "\n" for nome, linhas in sorted(semanas.items())}


# ---------- arquivos ----------

def preenche(banco):
    """Grava tudo no banco e devolve as notas, de onde saem os arquivos da transportadora."""
    clientes = cria_clientes()
    loja, pedidos = cria_pedidos(clientes)
    notas = emite_notas(pedidos)
    devolucoes = cria_devolucoes(notas)
    tres_horas = datetime.timedelta(hours=3)
    tabelas = {
        "erp_representantes": REPRESENTANTES,
        "erp_clientes": sorted((k.cliente_id, k.nome, c.cnpj, c.tipo, c.cidade, c.herdeiro, f"{k.desde}") for c in clientes for k in c.cadastros),
        "erp_produtos": [(p.produto_id, p.nome, p.categoria, p.embalagem, preco_no_dia(p, FIM) / 100, p.refrigerado, p.validade) for p in PRODUTOS],
        "erp_pedidos": [(p.pedido_id, p.cadastro.cliente_id, p.vendedor, "loja online" if p.loja else "representante", p.loja and p.loja.numero,
                         f"{p.feito_em}", p.situacao, total(p.itens) / 100) for p in pedidos],
        "erp_notas_fiscais": [(n.nota_id, n.pedido.pedido_id, f"{n.emitida_em}", n.situacao, n.valor / 100) for n in notas],
        "erp_itens_pedido": [(p.pedido_id, posicao, i.produto.produto_id, i.quantidade, i.preco / 100, i.nota and i.nota.nota_id)
                             for p in pedidos for posicao, i in enumerate(p.itens, 1)],
        "loja_pedidos": [(p.numero, f"{p.hora + tres_horas:%Y-%m-%dT%H:%M:%SZ}", p.cliente.cnpj, total(p.itens) / 100,
                          json.dumps([{"produto_id": i.produto.produto_id, "quantidade": i.quantidade, "preco": i.preco / 100} for i in p.itens]),
                          json.dumps({"cupom": p.cupom, "dispositivo" if p.hora.month < 9 else "aparelho": p.aparelho})) for p in loja],
        "crm_clientes": preenche_crm(clientes),
        "planilha_devolucoes": digita_planilha(devolucoes),
        "devolucoes": [(n, d.nota.nota_id, f"{d.voltou}", f"{d.segunda}", d.motivo, d.valor / 100) for n, d in enumerate(devolucoes, 1)],
        "cargas": roda_cargas(),
        "caminhao_leituras": le_caminhoes(),
    }
    for tabela, linhas in tabelas.items():
        banco.executemany(f"INSERT INTO {tabela} VALUES ({', '.join('?' * len(linhas[0]))})", linhas)
    return notas


def em_csv(banco, tabela):
    texto, consulta = io.StringIO(), banco.execute(f"SELECT * FROM {tabela}")
    saida = csv.writer(texto, lineterminator="\n")
    saida.writerow([coluna[0] for coluna in consulta.description])
    saida.writerows(consulta)
    return texto.getvalue()


@functools.cache
def arquivos():
    """Os arquivos para baixar, {nome: conteúdo}."""
    with tempfile.TemporaryDirectory() as pasta:
        caminho, pacote = Path(pasta, "aurora.db"), Path(pasta, "aurora-csv.zip")
        banco = sqlite3.connect(caminho)
        with banco:
            banco.executescript(ESQUEMA)
            textos = arquivos_de_frete(preenche(banco))
        textos |= {f"{tabela}.csv": em_csv(banco, tabela) for tabela in dicionario()}
        banco.execute("VACUUM")
        banco.close()
        with zipfile.ZipFile(pacote, "w", zipfile.ZIP_DEFLATED) as zip_:
            for nome, texto in textos.items():
                zip_.writestr(zipfile.ZipInfo(nome, (2026, 1, 1, 0, 0, 0)), texto, zipfile.ZIP_DEFLATED)
        return {arquivo.name: arquivo.read_bytes() for arquivo in (caminho, pacote)}
