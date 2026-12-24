"""Testes do banco de dados da Aurora, a empresa dos exemplos: python -m unittest discover ferramentas"""
import datetime
import html
import io
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aurora
import construir

MARCO = "BETWEEN '2025-03-01' AND '2025-03-31'"
PAGINA, YAML = "ferramentas/modelo-aurora.html", "aurora.yaml"
PAPEL, MATURIDADE, ETL, STREAMING = (f"conteudos/ciclo-de-vida/{aula}/index.html" for aula in ("papel", "maturidade", "etl-e-elt", "batch-e-streaming"))

# Todo número tirado do banco e citado num texto entra aqui, com {} no lugar dele e a consulta que o calcula.
# Se os dados mudarem, o teste diz que página precisa de correção.
NUMEROS_CITADOS = [
    (PAGINA, "faturados R$ {}", f"SELECT sum(valor) FROM erp_pedidos WHERE situacao = 'faturado' AND feito_em {MARCO}"),
    (PAGINA, "em abril − R$ {}", f"SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) "
                                 f"WHERE n.situacao = 'emitida' AND p.feito_em {MARCO} AND n.emitida_em > '2025-03-31'"),
    (PAGINA, "em março + R$ {}", f"SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) "
                                 f"WHERE n.situacao = 'emitida' AND p.feito_em < '2025-03-01' AND n.emitida_em {MARCO}"),
    (PAGINA, "devoluções de março − R$ {}", f"SELECT sum(valor) FROM devolucoes WHERE devolvida_em {MARCO}"),
    (PAGINA, "A diferença é de R$ {}", f"SELECT round(comercial - financeiro, 2) FROM ({aurora.CONTA}) WHERE mes = '2025-03'"),
    (PAGINA, "{} pedidos", "SELECT count(*) FROM erp_pedidos"),
    (PAGINA, "{} cadastros de cliente", "SELECT count(*) FROM erp_clientes"),
    (PAGINA, "Junho, com R$ {}", f"SELECT round(max(abs(comercial - financeiro)), 2) FROM ({aurora.CONTA})"),
    (PAGINA, "São {} clientes", "SELECT count(*) - count(DISTINCT cnpj) FROM erp_clientes"),
    (PAGINA, "São {} pedidos", "SELECT count(*) FROM loja_pedidos WHERE numero NOT IN "
                               "(SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)"),
    (PAGINA, "Pelo pedido, R$ {}", "SELECT round(sum(valor), 2) FROM erp_pedidos JOIN erp_representantes USING (representante_id) "
                                   "WHERE situacao = 'faturado' AND nome = 'Jonas Teles'"),
    (YAML, "um conta {}", f"SELECT painel FROM ({aurora.CLIENTES_ATIVOS})"),
    (YAML, "o outro conta {}", f"SELECT crm FROM ({aurora.CLIENTES_ATIVOS})"),
    (YAML, "falhou {} vezes em 2025", "SELECT count(*) FROM cargas WHERE situacao = 'falhou'"),
    (YAML, "Em {} delas", "SELECT count(*) FROM cargas WHERE situacao = 'falhou' AND percebida_por <> 'Nelson'"),
    (PAPEL, "R$ {} para o comercial", f"SELECT comercial FROM ({aurora.CONTA}) WHERE mes = '2025-03'"),
    (PAPEL, "R$ {} para o financeiro", f"SELECT financeiro FROM ({aurora.CONTA}) WHERE mes = '2025-03'"),
    (MATURIDADE, "o painel conta {} clientes ativos", f"SELECT painel FROM ({aurora.CLIENTES_ATIVOS})"),
    (MATURIDADE, "conta {}", f"SELECT crm FROM ({aurora.CLIENTES_ATIVOS})"),
]


def em_portugues(numero):
    """1234 vira 1.234, e 1234.5 vira 1.234,50."""
    return (f"{numero:_.2f}" if isinstance(numero, float) else f"{numero:_}").replace(".", ",").replace("_", ".")


def so_texto(arquivo):
    """O texto de uma página ou de um YAML, sem marcação e com um espaço só entre as palavras."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", (construir.RAIZ / arquivo).read_text(encoding="utf-8"))).split())


def data_da_planilha(texto):
    """As datas da planilha aparecem como 13/11/2025, 13/11/25 ou 2025-11-13."""
    if "/" not in texto:
        return texto
    dia, mes, ano = texto.split("/")
    return f"{int(ano) % 100 + 2000}-{mes:0>2}-{dia:0>2}"


def valor_da_planilha(texto):
    """Os valores aparecem como 1.234,50, R$ 1.234,50 ou 1234.5."""
    texto = texto.removeprefix("R$").strip()
    return round(float(texto.replace(".", "").replace(",", ".") if "," in texto else texto), 2)


def digitos_do_cnpj(base):
    """Os dois últimos dígitos de um CNPJ verdadeiro, calculados a partir dos doze primeiros."""
    for _ in range(2):
        soma = sum(int(n) * peso for n, peso in zip(reversed(base), [2, 3, 4, 5, 6, 7, 8, 9] * 2))
        base += str(0 if soma % 11 < 2 else 11 - soma % 11)
    return base[12:]


class ComBanco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.pasta)
        cls.arquivos = aurora.arquivos()
        (cls.pasta / "aurora.db").write_bytes(cls.arquivos["aurora.db"])
        cls.banco = sqlite3.connect(cls.pasta / "aurora.db")
        cls.addClassCleanup(cls.banco.close)

    def linhas(self, sql):
        return self.banco.execute(sql).fetchall()

    def um(self, sql):
        return self.linhas(sql)[0][0]

    def coluna(self, sql):
        return [linha[0] for linha in self.linhas(sql)]


class Banco(ComBanco):
    # ---------- o que vale para o banco todo ----------

    def test_os_dados_saem_sempre_iguais(self):
        aurora.arquivos.cache_clear()
        (self.pasta / "outro.db").write_bytes(aurora.arquivos()["aurora.db"])
        outro = sqlite3.connect(self.pasta / "outro.db")
        self.addCleanup(outro.close)
        self.assertEqual(list(self.banco.iterdump()), list(outro.iterdump()))

    def test_toda_ligacao_entre_tabelas_existe(self):
        ligadas = [t for t in self.coluna("SELECT name FROM sqlite_master WHERE type = 'table'") if self.linhas(f"PRAGMA foreign_key_list({t})")]
        self.assertIn("erp_notas_fiscais", ligadas)
        self.assertEqual(self.linhas("PRAGMA foreign_key_check"), [])

    def test_ninguem_e_de_verdade(self):
        cnpjs = self.coluna("SELECT cnpj FROM erp_clientes")
        for cnpj in cnpjs:
            self.assertRegex(cnpj, r"^\d{14}$")
            self.assertNotEqual(cnpj[12:], digitos_do_cnpj(cnpj[:12]), f"{cnpj} pode ser de uma empresa real")
        for email, telefone in self.linhas("SELECT email, telefone FROM crm_clientes"):
            self.assertRegex(email, r"\.example$")
            self.assertRegex(telefone, r"^\(00\) ")

    def test_o_banco_e_leve(self):
        self.assertLess(len(self.arquivos["aurora.db"]), 1_500_000)

    def test_cada_tabela_e_cada_coluna_tem_explicacao(self):
        tabelas = aurora.dicionario()
        self.assertEqual(list(tabelas), self.coluna("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid"))
        for tabela, (explicacao, colunas) in tabelas.items():
            self.assertTrue(explicacao, tabela)
            self.assertEqual(list(colunas), [c[1] for c in self.linhas(f"PRAGMA table_info({tabela})")], tabela)
            self.assertTrue(all(colunas.values()), tabela)

    # ---------- vendas ----------

    def test_valor_do_pedido_e_a_soma_dos_itens(self):
        self.assertEqual(self.linhas("""
            SELECT p.pedido_id FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id)
            GROUP BY p.pedido_id HAVING round(sum(i.quantidade * i.preco_unitario), 2) <> p.valor"""), [])
        self.assertEqual(self.um("SELECT count(*) FROM erp_pedidos WHERE pedido_id NOT IN (SELECT pedido_id FROM erp_itens_pedido)"), 0)

    def test_valor_da_nota_e_a_soma_dos_itens_que_sairam_nela(self):
        self.assertEqual(self.linhas("""
            SELECT n.nota_id FROM erp_notas_fiscais n LEFT JOIN erp_itens_pedido i USING (nota_id)
            WHERE n.situacao = 'emitida' GROUP BY n.nota_id HAVING round(sum(i.quantidade * i.preco_unitario), 2) IS NOT n.valor"""), [])

    def test_a_diferenca_entre_financeiro_e_comercial_fecha_ao_centavo(self):
        meses = self.linhas(aurora.CONTA)
        self.assertEqual([m[0] for m in meses], [f"2025-{mes:02}" for mes in range(1, 13)])
        for mes, comercial, nota_depois, nota_de_antes, devolucoes, financeiro in meses:
            self.assertNotEqual(comercial, financeiro, mes)
            self.assertGreater(devolucoes, 0, mes)
            self.assertAlmostEqual(comercial - nota_depois + nota_de_antes - devolucoes, financeiro, 2, mes)

    def test_ha_pedido_que_sai_em_duas_notas(self):
        """É o caso que duplica valores quando alguém junta pedidos e notas sem pensar no grão."""
        self.assertGreater(self.um("""
            SELECT count(*) FROM (SELECT 1 FROM erp_notas_fiscais WHERE situacao = 'emitida' GROUP BY pedido_id HAVING count(*) = 2)"""), 50)

    def test_situacao_do_pedido_combina_com_as_notas(self):
        self.assertEqual(self.linhas("""
            SELECT p.pedido_id FROM erp_pedidos p
            WHERE (p.situacao = 'faturado') <> EXISTS (SELECT 1 FROM erp_notas_fiscais n WHERE n.pedido_id = p.pedido_id AND n.situacao = 'emitida')"""), [])
        for situacao in ("faturado", "cancelado", "aberto"):
            self.assertGreater(self.um(f"SELECT count(*) FROM erp_pedidos WHERE situacao = '{situacao}'"), 0, situacao)
        self.assertGreater(self.um("SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'cancelada'"), 0)

    def test_a_carteira_de_quem_saiu_mudou_de_mao(self):
        """O cadastro só guarda o representante de hoje. O pedido guarda quem vendeu."""
        vendeu, hoje = (dict(self.linhas(sql)) for sql in (
            "SELECT representante_id, count(*) FROM erp_pedidos GROUP BY 1", "SELECT representante_id, count(*) FROM erp_clientes GROUP BY 1"))
        saiu = self.um("SELECT representante_id FROM erp_representantes WHERE saiu_em IS NOT NULL")
        self.assertGreater(vendeu[saiu], 100)
        self.assertNotIn(saiu, hoje)

    def test_erp_so_guarda_o_preco_de_hoje(self):
        """A loja não dá desconto, então o preço dela é o da tabela no dia da compra."""
        cobrado = """SELECT max(preco_unitario) FROM erp_itens_pedido JOIN erp_pedidos USING (pedido_id)
                     WHERE canal = 'loja online' AND produto_id = {} AND feito_em BETWEEN '{}' AND '{}'"""
        for produto, nome, hoje in self.linhas("SELECT produto_id, nome, preco_tabela FROM erp_produtos"):
            with self.subTest(produto=nome):
                self.assertEqual(self.um(cobrado.format(produto, "2025-09-03", "2025-12-31")), hoje)
                antes = self.um(cobrado.format(produto, "2025-01-01", "2025-03-31"))
                (self.assertLess if nome.startswith(("Café", "Óleo")) else self.assertEqual)(antes, hoje)

    # ---------- cadastro de clientes ----------

    def test_ha_cliente_com_dois_codigos_no_erp(self):
        self.assertGreater(self.um("SELECT count(*) - count(DISTINCT cnpj) FROM erp_clientes"), 3)

    def test_painel_e_crm_contam_clientes_ativos_diferentes(self):
        painel, crm = self.linhas(aurora.CLIENTES_ATIVOS)[0]
        self.assertGreater(crm - painel, 5, "o comercial quase nunca marca como inativo quem parou de comprar")

    def test_crm_escreve_o_mesmo_cliente_de_outro_jeito(self):
        iguais, juntos = self.linhas("""
            SELECT sum(c.nome = e.nome), count(*) FROM crm_clientes c
            JOIN erp_clientes e ON e.cnpj = replace(replace(replace(c.cnpj, '.', ''), '/', ''), '-', '')""")[0]
        self.assertEqual(iguais, 0)
        self.assertGreater(juntos, 90)
        self.assertGreater(self.um("SELECT count(*) FROM crm_clientes WHERE cnpj IS NULL"), 0)

    def test_prospecto_ainda_nao_comprou(self):
        no_erp = {nome.removesuffix(" LTDA") for nome in self.coluna("SELECT nome FROM erp_clientes")}
        prospectos = {aurora.como_no_erp(nome) for nome in self.coluna("SELECT nome FROM crm_clientes WHERE status = 'prospecto'")}
        self.assertGreater(len(prospectos), 5)
        self.assertEqual(prospectos & no_erp, set())
        self.assertFalse([nome for nome in prospectos if re.search(r"\d", nome)])

    # ---------- loja online ----------

    def test_pedidos_da_loja_foram_digitados_de_novo_com_erros(self):
        self.assertGreater(self.um("SELECT count(*) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)"), 0)
        self.assertGreater(self.um("SELECT count(*) - count(DISTINCT pedido_loja) FROM erp_pedidos WHERE pedido_loja IS NOT NULL"), 0)
        diferentes = self.um("SELECT count(*) FROM loja_pedidos l JOIN erp_pedidos p ON p.pedido_loja = l.numero WHERE l.total <> p.valor")
        self.assertGreater(diferentes, 5)
        self.assertLess(diferentes, self.um("SELECT count(*) FROM loja_pedidos") / 10)

    def test_loja_grava_json_e_horario_de_outro_fuso(self):
        for criado_em, total, itens, metadata in self.linhas("SELECT criado_em, total, itens, metadata FROM loja_pedidos"):
            self.assertRegex(criado_em, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            self.assertAlmostEqual(sum(i["quantidade"] * i["preco"] for i in json.loads(itens)), total, 2)
            self.assertIn("cupom", json.loads(metadata))
        # Feitos à noite no Brasil, estes pedidos caem no dia seguinte, e às vezes no mês seguinte, em UTC.
        self.assertGreater(self.um("SELECT count(*) FROM loja_pedidos WHERE substr(criado_em, 1, 7) <> strftime('%Y-%m', criado_em, '-3 hours')"), 0)

    def test_loja_troca_o_nome_de_um_campo_do_json_em_setembro(self):
        campos = {}
        for mes, metadata in self.linhas("SELECT strftime('%m', criado_em, '-3 hours'), metadata FROM loja_pedidos"):
            campos.setdefault("aparelho" in json.loads(metadata), set()).add(mes)
        self.assertEqual((max(campos[False]), min(campos[True])), ("08", "09"))

    # ---------- devoluções ----------

    def test_planilha_tem_cada_sujeira_que_a_explicacao_das_colunas_promete(self):
        linhas = self.linhas("SELECT data, nota, valor, motivo, cliente FROM planilha_devolucoes")
        datas, notas, valores, motivos, _ = map(list, zip(*linhas))
        self.assertEqual({re.sub(r"\d", "9", data) for data in datas}, {"99/99/9999", "99/99/99", "9999-99-99"})
        self.assertEqual({valor[:2] == "R$" or valor[-3] == "," for valor in valores}, {True, False}, "alguns valores usam ponto")
        self.assertIn("R$", {valor[:2] for valor in valores})
        self.assertTrue({"NF", "nf"} <= {nota[:2] for nota in notas})
        self.assertIn(None, motivos)
        self.assertGreater(len(set(motivos)), 2 * self.um("SELECT count(DISTINCT motivo) FROM devolucoes"))
        self.assertGreater(len(linhas), len(set(linhas)), "nenhuma linha foi digitada duas vezes")
        existe = set(self.coluna("SELECT nota_id FROM erp_notas_fiscais"))
        self.assertTrue({int(re.search(r"\d+", nota)[0]) for nota in notas} - existe, "toda nota existe")
        self.assertTrue([data for data in datas if data_da_planilha(data) < "2025-01-01"], "nenhum ano foi digitado errado")

    def test_planilha_limpa_vira_a_tabela_de_devolucoes(self):
        """Quem limpar a planilha chega na tabela pronta, que serve de gabarito."""
        notas = dict(self.linhas("SELECT nota_id, emitida_em FROM erp_notas_fiscais"))
        limpas, sobras = set(), []
        for data, nota, valor in self.linhas("SELECT data, nota, valor FROM planilha_devolucoes"):
            linha = (data_da_planilha(data), int(re.search(r"\d+", nota)[0]), valor_da_planilha(valor))
            if linha in limpas or linha[1] not in notas or linha[0] < notas[linha[1]]:
                sobras.append(linha)
            else:
                limpas.add(linha)
        certas = set(self.linhas("SELECT devolvida_em, nota_id, valor FROM devolucoes"))
        self.assertGreater(len(sobras), 2, "a planilha precisa ter linhas repetidas ou erradas")
        self.assertLessEqual(limpas, certas)
        self.assertLessEqual(len(certas - limpas), 3, "só as linhas com nota ou data errada precisam de conferência à mão")

    def test_devolucao_so_e_digitada_na_segunda_feira(self):
        for devolvida, lancada in self.linhas("SELECT devolvida_em, lancada_em FROM devolucoes"):
            self.assertLess(datetime.date.fromisoformat(devolvida).weekday(), 5, "ninguém recebe mercadoria no fim de semana")
            self.assertEqual(datetime.date.fromisoformat(lancada).weekday(), 0)
            self.assertGreaterEqual(lancada, devolvida)

    def test_pedido_da_loja_volta_mais_do_que_o_do_representante(self):
        taxa = dict(self.linhas("""
            SELECT p.canal, 1.0 * count(DISTINCT d.nota_id) / count(DISTINCT n.nota_id) FROM erp_notas_fiscais n
            JOIN erp_pedidos p USING (pedido_id) LEFT JOIN devolucoes d USING (nota_id) WHERE n.situacao = 'emitida' GROUP BY 1"""))
        self.assertGreater(taxa["loja online"], 1.5 * taxa["representante"])

    # ---------- carga da madrugada e caminhão ----------

    def test_carga_falha_cerca_de_uma_vez_por_semana_e_quase_sempre_quem_percebe_e_o_usuario(self):
        self.assertEqual(self.um("SELECT count(*) FROM cargas"), 365)
        falhas = self.um("SELECT count(*) FROM cargas WHERE situacao = 'falhou'")
        self.assertTrue(40 <= falhas <= 60, falhas)
        self.assertGreater(self.um("SELECT count(*) FROM cargas WHERE situacao = 'falhou' AND percebida_por <> 'Nelson'"), falhas * .6)

    def test_carga_demora_um_pouco_mais_a_cada_mes(self):
        minutos = self.coluna("""SELECT avg(strftime('%s', terminou_em) - strftime('%s', comecou_em)) / 60 FROM cargas
                                 WHERE situacao = 'ok' GROUP BY substr(dia, 1, 7) ORDER BY substr(dia, 1, 7)""")
        self.assertEqual(minutos, sorted(minutos))
        self.assertGreater(minutos[-1], 1.3 * minutos[0])

    def test_caminhao_sem_sinal_entrega_quarenta_minutos_de_uma_vez(self):
        sem_sinal = self.linhas("""
            SELECT min(lida_em), max(lida_em), min(recebida_em), max(recebida_em), count(*) FROM caminhao_leituras
            WHERE caminhao = 'C2' AND strftime('%s', recebida_em) - strftime('%s', lida_em) > 60""")[0]
        self.assertEqual(sem_sinal[0][:16], "2025-11-13 13:58")
        self.assertEqual({sem_sinal[2][:16], sem_sinal[3][:16]}, {"2025-11-13 14:38"})
        self.assertGreaterEqual(sem_sinal[4], 20)
        # A carga passou do limite enquanto ninguém recebia nada.
        self.assertLess(self.um("SELECT min(lida_em) FROM caminhao_leituras WHERE caminhao = 'C2' AND temperatura > 7"), "2025-11-13 14:10")
        self.assertGreater(self.um("SELECT count(*) FROM caminhao_leituras WHERE temperatura = -999"), 0)
        self.assertGreater(self.um("SELECT count(*) - count(DISTINCT caminhao || lida_em) FROM caminhao_leituras"), 0)
        # E o que estava nele, das notas da véspera, voltou no mesmo dia.
        perdidas = self.linhas("SELECT devolvida_em, emitida_em FROM devolucoes JOIN erp_notas_fiscais USING (nota_id) WHERE motivo = 'temperatura'")
        self.assertEqual(set(perdidas), {("2025-11-13", "2025-11-12")})
        self.assertGreater(len(perdidas), 2)

    # ---------- pacote de CSV ----------

    def test_pacote_tem_as_mesmas_tabelas_em_csv(self):
        with zipfile.ZipFile(io.BytesIO(self.arquivos["aurora-csv.zip"])) as pacote:
            for tabela in aurora.dicionario():
                texto = pacote.read(f"{tabela}.csv").decode("utf-8")
                self.assertEqual(texto.splitlines()[0].split(","), [c[1] for c in self.linhas(f"PRAGMA table_info({tabela})")])
                self.assertGreaterEqual(texto.count("\n"), self.um(f"SELECT count(*) FROM {tabela}") + 1)

    def test_transportadora_muda_o_arquivo_duas_vezes_sem_avisar(self):
        with zipfile.ZipFile(io.BytesIO(self.arquivos["aurora-csv.zip"])) as pacote:
            semanas = [pacote.read(n).decode("utf-8").splitlines() for n in sorted(pacote.namelist()) if n.startswith("frete/")]
        self.assertGreaterEqual(len(semanas), 50)
        self.assertEqual(len(dict.fromkeys(linhas[0] for linhas in semanas)), 3)
        for linhas in semanas:
            separador = ";" if ";" in linhas[0] else ","
            self.assertEqual({len(linha.split(separador)) for linha in linhas}, {len(linhas[0].split(separador))}, "o formato muda de um arquivo para outro, não no meio")


class Textos(ComBanco):
    """O que a página e as aulas dizem sobre a Aurora precisa bater com o banco."""

    def test_numeros_citados_saem_do_banco(self):
        for arquivo, trecho, consulta in NUMEROS_CITADOS:
            with self.subTest(arquivo=arquivo, trecho=trecho):
                self.assertIn(trecho.format(em_portugues(self.um(consulta))), so_texto(arquivo))

    def test_consultas_da_pagina_rodam_e_dao_os_faturamentos_de_marco(self):
        pagina = (construir.RAIZ / PAGINA).read_text(encoding="utf-8")
        consultas = [html.unescape(re.sub(r"<[^>]+>", "", c)) for c in re.findall(r'<pre class="trace">(.*?)</pre>', pagina, re.S)]
        resultados = [self.um(consulta) for texto in consultas for consulta in texto.split(";") if consulta.strip()]
        marco = self.linhas(aurora.CONTA)[2]
        self.assertEqual(resultados, [marco[1], marco[5]])
        for resultado in resultados:
            self.assertIn(f"R$ {em_portugues(resultado)}", so_texto(PAGINA))

    def test_pedido_do_exemplo_atravessa_a_virada_do_mes(self):
        self.assertEqual(self.linhas("""
            SELECT p.feito_em, r.nome, c.nome, n.nota_id, n.emitida_em, n.valor, d.devolvida_em, d.lancada_em, d.motivo, d.valor
            FROM erp_pedidos p JOIN erp_representantes r USING (representante_id) JOIN erp_clientes c USING (cliente_id)
            JOIN erp_notas_fiscais n USING (pedido_id) JOIN devolucoes d USING (nota_id) WHERE pedido_id = 10623"""),
            [("2025-03-31", "Cícero Lemos", "PIZZARIA RANCHO ALEGRE", 50649, "2025-04-01", 603.18, "2025-04-03", "2025-04-07", "avaria", 144.54)])
        self.assertEqual(self.linhas("""
            SELECT nome FROM erp_itens_pedido JOIN erp_produtos USING (produto_id)
            WHERE pedido_id = 10623 AND quantidade * preco_unitario = 144.54"""), [("Queijo muçarela 4 kg",)])
        for trecho in ("pedido 10623", "nota 50649", "R$ 603,18", "R$ 144,54", "R$ 458,64"):
            self.assertIn(trecho, so_texto(PAGINA))

    def test_respostas_sobre_cadastros_batem_com_o_banco(self):
        repetidos = self.linhas("SELECT a.nome, b.nome FROM erp_clientes a JOIN erp_clientes b ON a.cnpj = b.cnpj AND a.cliente_id < b.cliente_id")
        self.assertEqual([segundo for _, segundo in repetidos], [f"{primeiro} LTDA" for primeiro, _ in repetidos])
        self.assertEqual(self.coluna("""
            SELECT DISTINCT hoje.nome FROM erp_pedidos p JOIN erp_representantes antes ON antes.representante_id = p.representante_id
            JOIN erp_clientes c USING (cliente_id) JOIN erp_representantes hoje ON hoje.representante_id = c.representante_id
            WHERE antes.nome = 'Jonas Teles' ORDER BY 1"""), ["Ivone Prado", "Lúcia Barreto"])
        for trecho in ("com LTDA no fim", "Pelo cadastro, nada: os clientes de Jonas passaram para Ivone e Lúcia"):
            self.assertIn(trecho, so_texto(PAGINA))

    def test_pedido_da_loja_muda_de_mes_com_o_fuso(self):
        self.assertEqual(self.linhas("""
            SELECT criado_em, strftime('%d/%m %H:%M', criado_em, '-3 hours'), json_extract(metadata, '$.dispositivo')
            FROM loja_pedidos WHERE numero = 'W2153'"""), [("2025-04-01T00:25:55Z", "31/03 21:25", "celular")])
        for trecho in ("pedido W2153", "em 1º de abril, às 0h25", "21h25 de 31 de março"):
            self.assertIn(trecho, so_texto(ETL))

    def test_leitura_do_caminhao_mostra_os_tres_relogios(self):
        self.assertEqual(self.linhas("""
            SELECT temperatura, recebida_em FROM caminhao_leituras WHERE caminhao = 'C2' AND lida_em = '2025-11-13 14:02:10'"""),
            [(5.9, "2025-11-13 14:38:00")])
        self.assertEqual(self.um("SELECT min(lida_em) FROM caminhao_leituras WHERE caminhao = 'C2' AND temperatura > 7"), "2025-11-13 14:08:10")
        for trecho in ("mediu 5,9 °C às 14h02min10s", "só chegou às 14h38min00s", "passou de 7 °C às 14h08"):
            self.assertIn(trecho, so_texto(STREAMING))


if __name__ == "__main__":
    unittest.main()
