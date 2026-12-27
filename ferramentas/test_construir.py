"""Testes do gerador: python -m unittest discover ferramentas"""
import itertools
import random
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import construir as c

PAGINA = '<html><body><!-- topo --><h1>x</h1><!-- prerequisitos --><h2 id="parte">y</h2><!-- depois --></body></html>'


class Base(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.raiz)
        for pasta in ("temas", "conteudos", "ferramentas"):
            (self.raiz / pasta).mkdir()
        shutil.copytree(c.RAIZ / "assets", self.raiz / "assets")
        shutil.copy(c.RAIZ / "index.html", self.raiz)
        for modelo in (c.RAIZ / "ferramentas").glob("modelo-*.html"):
            shutil.copy(modelo, self.raiz / "ferramentas")

    def tema(self, tid, extra="", nome="Nome"):
        (self.raiz / "temas" / f"{tid}.yaml").write_text(f"nome: {nome}\ndescricao: Texto\n{extra}", encoding="utf-8")

    def pagina(self, caminho, texto=PAGINA):
        arquivo = self.raiz / "conteudos" / caminho / "index.html"
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")

    def erros(self):
        with self.assertRaises(c.Problemas) as pego:
            c.constroi(self.raiz)
        self.assertFalse((self.raiz / "_site").exists(), "com erro, nada deve ser gerado")
        return str(pego.exception)

    def lido(self, caminho):
        return (self.raiz / "_site" / caminho).read_text(encoding="utf-8")


class Conferencia(Base):
    def test_prerequisito_inexistente_sugere_o_nome_certo(self):
        self.tema("ciclo-de-vida")
        self.tema("modelagem", "precisa: [ciclo-de-vidas]\n")
        self.assertIn("Você quis dizer 'ciclo-de-vida'?", self.erros())

    def test_circulo_entre_temas(self):
        self.tema("a", "precisa: [b]\n")
        self.tema("b", "precisa: [a]\n")
        self.assertIn("a precisa de b precisa de a", self.erros())

    def test_circulo_entre_assuntos_de_temas_diferentes(self):
        self.tema("a", "assuntos: [{id: x, nome: X, descricao: d, precisa: [b/y]}]\n")
        self.tema("b", "assuntos: [{id: y, nome: Y, descricao: d, precisa: [a/x]}]\n")
        self.assertIn("a/x precisa de b/y precisa de a/x", self.erros())

    def test_campo_desconhecido_e_campo_repetido(self):
        self.tema("a", "precissa: [b]\n")
        self.tema("b", "central: true\ncentral: false\n")
        erros = self.erros()
        self.assertIn("Você quis dizer 'precisa'?", erros)
        self.assertIn("'central' aparece duas vezes", erros)

    def test_yaml_quebrado_diz_a_linha(self):
        self.tema("a", "precisa: [b\n")
        self.assertRegex(self.erros(), r"temas/a\.yaml, linha \d+: YAML inválido")

    def test_pagina_fora_do_mapa(self):
        self.tema("a")
        self.pagina("a/perdida")
        self.assertIn("conteudos/a/perdida/index.html: a página não está no mapa", self.erros())

    def test_pagina_sem_marcador(self):
        self.tema("a")
        self.pagina("a", "<html></html>")
        self.assertIn("<!-- prerequisitos -->", self.erros())

    def test_pagina_apontada_precisa_existir_com_o_trecho(self):
        self.tema("a", "assuntos: [{id: x, nome: X, descricao: d, pagina: nada/}, {id: y, nome: Y, descricao: d, pagina: 'z/#some'}]\n")
        self.pagina("a/z")
        erros = self.erros()
        self.assertIn("a página 'nada/' não existe", erros)
        self.assertIn("não tem o trecho '#some'", erros)

    def test_link_quebrado(self):
        self.tema("a")
        self.pagina("a", PAGINA.replace("y</h2>", '<a href="../b/">y</a></h2>'))
        self.assertIn("o link '../b/' não leva a lugar nenhum", self.erros())

    def test_posicao_em_cima_de_outro_tema(self):
        self.tema("a", "posicao: {x: 0, y: 0}\n")
        self.tema("b", "posicao: {x: 10, y: 10}\n")
        self.assertIn("em cima de", self.erros())


class Site(Base):
    def test_publicado_depende_de_a_pagina_existir(self):
        self.tema("a", "assuntos: [{id: x, nome: X, descricao: d}, {id: y, nome: Y, descricao: d}]\n")
        self.pagina("a/x")
        a = c.constroi(self.raiz)["a"]
        self.assertTrue(a["pub"])
        self.assertEqual([s["pub"] for s in a["assuntos"].values()], [True, False])
        self.assertEqual(a["assuntos"]["a/y"]["url"], "conteudos/a/#y")

    def test_tema_sem_pagina_ganha_uma_automatica_com_os_prerequisitos(self):
        self.tema("a", nome="Primeiro")
        self.tema("b", "precisa: [a]\n")
        self.tema("d", "precisa: [b]\n")
        c.constroi(self.raiz)
        texto = self.lido("conteudos/d/index.html")
        self.assertIn('<a href="../../conteudos/a/">Primeiro</a>', texto)
        self.assertNotIn("{{", texto)
        self.assertIn("Para onde ir depois", self.lido("conteudos/a/index.html"))

    def test_pagina_com_varios_assuntos_nao_lista_a_si_mesma(self):
        self.tema("a", "assuntos:\n  - {id: x, nome: X, descricao: d, pagina: junto/}\n"
                       "  - {id: y, nome: Y, descricao: d, precisa: [x], pagina: 'junto/#parte'}\n")
        self.pagina("a/junto")
        c.constroi(self.raiz)
        self.assertIn("Nada obrigatório", self.lido("conteudos/a/junto/index.html"))

    def test_navegacao_sequencial_entre_paginas_do_tema(self):
        self.tema("a", "assuntos:\n  - {id: x, nome: Primeiro, descricao: d}\n"
                       "  - {id: y, nome: Segundo, descricao: d}\n"
                       "  - {id: z, nome: Em breve, descricao: d}\n", nome="Tema A")
        com_leitura = PAGINA.replace("<!-- depois -->", '<h2 id="pensar">Para pensar</h2><h2 id="alem">Para ir além</h2><h2 id="fontes">Fontes</h2><!-- depois -->')
        com_fontes = PAGINA.replace("<!-- depois -->", '<h2 id="pensar">Para pensar</h2><h2 id="fontes">Fontes</h2><!-- depois -->')
        self.pagina("a", com_leitura)
        self.pagina("a/x", com_fontes)
        self.pagina("a/y")
        c.constroi(self.raiz)
        hub = self.lido("conteudos/a/index.html")
        self.assertNotIn('rel="prev"', hub)
        self.assertIn('rel="next" href="../../conteudos/a/x/"', hub)
        self.assertLess(hub.index('id="pensar"'), hub.index('class="seq"'))
        self.assertLess(hub.index('class="seq"'), hub.index('id="alem"'))
        p1 = self.lido("conteudos/a/x/index.html")
        self.assertIn('rel="prev" href="../../../conteudos/a/"', p1)
        self.assertIn('rel="next" href="../../../conteudos/a/y/"', p1)
        self.assertIn('class="nav-topo ant" rel="prev" href="../../../conteudos/a/"', p1)
        self.assertIn('class="nav-topo prox" rel="next" href="../../../conteudos/a/y/"', p1)
        self.assertLess(p1.index('id="pensar"'), p1.index('class="seq"'))
        self.assertLess(p1.index('class="seq"'), p1.index('id="fontes"'))
        p2 = self.lido("conteudos/a/y/index.html")
        self.assertIn('rel="prev" href="../../../conteudos/a/x/"', p2)
        self.assertNotIn('rel="next"', p2)

    def test_tabela_larga_leva_o_nome_da_coluna_em_cada_celula(self):
        larga = ('<table><tr><th>Item</th><th>Quem <b>usa</b></th><th>Custo<br><small>por mês</small></th></tr>'
                 '<tr><td>Painel</td><td class="alto">Diretoria e gerentes de cada região</td><td>R$ 10</td></tr></table>')
        curta = "<table><tr><th>Mês</th><th>Pedidos</th><th>Total</th><th>Situação</th></tr><tr><td>Março</td><td>225</td><td>187.946,16</td><td>em dia</td></tr></table>"
        estreita = "<table><tr><th>Item</th><th>Custo</th></tr><tr><td>Painel</td><td>R$ 10</td></tr></table>"
        com_classe = larga.replace("<table>", '<table class="desenho">')
        no_script = f"<script>const h = `{larga}`;</script>"
        aspas = '<table><tr><th>A</th><th>O "certo"</th><th>Cabe?</th></tr><tr><td>1</td><td>Um texto que não cabe numa linha do celular</td><td>3</td></tr></table>'
        self.tema("a")
        self.pagina("a", PAGINA.replace("<h2", no_script + larga + curta + estreita + com_classe + aspas + "<h2"))
        c.constroi(self.raiz)
        pagina = self.lido("conteudos/a/index.html")
        self.assertEqual(pagina.count('<table class="empilha">'), 2)
        self.assertIn('<tr><td data-coluna="Item">Painel</td><td data-coluna="Quem usa" class="alto">Diretoria e gerentes de cada região</td><td data-coluna="Custo">R$ 10</td></tr>', pagina)
        self.assertIn(estreita, pagina, "duas colunas cabem no celular")
        self.assertIn(curta.replace("<table>", '<table class="curta">'), pagina, "colunas curtas também cabem")
        self.assertIn(com_classe, pagina, "tabela com classe própria cuida de si")
        self.assertIn(no_script, pagina, "o texto de um script não é HTML da página")
        self.assertIn('<td data-coluna="O &quot;certo&quot;">Um texto', pagina)
        self.assertIn('<td data-coluna="Cabe">3</td>', pagina, "o CSS põe dois-pontos depois do nome")

    def test_indice_do_lado_tambem_vem_recolhido_antes_da_primeira_secao(self):
        lista = '<ol><li><a href="#parte">y</a></li></ol>'
        self.tema("a")
        self.pagina("a", PAGINA.replace("<h1>", f'<aside><div class="t">Nesta página</div>{lista}</aside><h1>'))
        self.tema("b")
        self.pagina("b")
        c.constroi(self.raiz)
        self.assertIn(f'<details class="indice"><summary>Nesta página</summary>{lista}</details>\n<h2 id="parte">', self.lido("conteudos/a/index.html"))
        self.assertNotIn("<details", self.lido("conteudos/b/index.html"), "página sem índice do lado")

    def test_texto_do_yaml_nao_vira_html(self):
        self.tema("a", nome="'<b>E&R</b>'")
        c.constroi(self.raiz)
        self.assertIn("&lt;b&gt;E&amp;R&lt;/b&gt;", self.lido("conteudos/a/index.html"))

    def referencia(self, extra):
        (self.raiz / "referencias.yaml").write_text(
            f"- {{tipo: Livro, titulo: Um Livro, nivel: introdutório, nota: Bom., {extra}}}\n", encoding="utf-8")

    def test_referencia_aparece_na_lista_e_no_tema(self):
        self.tema("a", nome="Primeiro")
        self.tema("b")
        self.referencia("temas: [a], link: 'https://exemplo.com/', essencial: true")
        c.constroi(self.raiz)
        lista = self.lido("referencias/index.html")
        self.assertIn('<a href="https://exemplo.com/"><em>Um Livro</em></a>', lista)
        self.assertIn('<a href="../conteudos/a/">Primeiro</a>', lista)
        self.assertNotIn("{{", lista)
        self.assertIn("Um Livro", self.lido("conteudos/a/index.html"))
        self.assertNotIn("Onde estudar", self.lido("conteudos/b/index.html"))

    def test_referencia_errada_impede_a_geracao(self):
        self.tema("modelagem")
        self.referencia("temas: [modelagen], link: exemplo.com, idade: 3")
        erros = self.erros()
        for trecho in ("Você quis dizer 'modelagem'?", "deve começar com http", "idade"):
            self.assertIn(trecho, erros)

    def trilhas(self, texto):
        self.tema("a", "assuntos: [{id: x, nome: Xis, descricao: d}, {id: y, nome: Y, descricao: d, precisa: [x]}, {id: z, nome: Z, descricao: d}]\n")
        for pagina in ("a", "a/x", "a/y"):
            self.pagina(pagina)
        (self.raiz / "trilhas.yaml").write_text(texto, encoding="utf-8")

    def test_trilha_gera_pagina_com_as_aulas_em_ordem(self):
        self.trilhas("- {id: t, nome: Trilha, descricao: d, partes: [{nome: P, aulas: [a, a/x, a/y]}]}\n")
        c.constroi(self.raiz)
        texto = self.lido("trilhas/t/index.html")
        self.assertEqual(re.findall('data-marca="([^"]+)"', texto), ["a", "a/x", "a/y"])
        self.assertNotIn("{{", texto)
        self.assertIn('href="../conteudos/a/">Começar: Nome (visão geral)</a>', self.lido("trilhas/index.html"))
        self.assertIn('data-aulas="a/x"', self.lido("conteudos/a/x/index.html"))
        self.assertIn('"url": "conteudos/a/y/"', self.lido("assets/trilhas.js"))

    def test_trilha_cobra_o_prerequisito_antes_ou_em_sabe(self):
        self.trilhas("- {id: t, nome: Trilha, descricao: d, partes: [{nome: P, aulas: [a/y]}]}\n")
        self.assertIn("'a/y' precisa de 'a/x'. Ponha essa aula antes ou em 'sabe'", self.erros())
        self.trilhas("- {id: t, nome: Trilha, descricao: d, sabe: [a/x], partes: [{nome: P, aulas: [a/y]}]}\n")
        c.constroi(self.raiz)
        self.assertIn('Supõe que você já conhece: <a href="../../conteudos/a/x/">Xis</a>', self.lido("trilhas/t/index.html"))

    def test_trilha_errada_impede_a_geracao(self):
        self.trilhas("- {id: t, nome: Trilha, descricao: d, partes: [{nome: P, aulas: [a/xx, a/z]}, {nome: Q, aulas: [a, a/x]}, {nome: R, aulas: [a]}]}\n")
        erros = self.erros()
        self.assertIn("a aula 'a/xx' não existe. Você quis dizer 'a/x'?", erros)
        self.assertIn("a aula 'a/z' ainda não tem página", erros)
        self.assertIn("a aula 'a' aparece duas vezes", erros)
        self.trilhas("- {id: t, nome: Trilha, descricao: d, partes: [{nome: P, texto: 5, aulas: [a]}]}\n")
        self.assertIn("parte 'P': 'texto' deve ser um texto", self.erros())

    def test_glossario_gera_pagina_e_valida_destinos(self):
        self.tema("a", "assuntos: [{id: x, nome: Assunto X, descricao: d}]\n", nome="Tema A")
        self.pagina("a/x")
        (self.raiz / "glossario.yaml").write_text(
            "- {id: mpp, termo: MPP, nome: Processamento paralelo, categoria: Processamento, resumo: Divide consultas., onde: [a/x]}\n",
            encoding="utf-8",
        )
        c.constroi(self.raiz)
        pagina = self.lido("glossario/index.html")
        self.assertIn('id="mpp"', pagina)
        self.assertIn('<a href="../conteudos/a/x/">Tema A · Assunto X</a>', pagina)
        self.assertNotIn("em breve", pagina)

    def test_glossario_com_destino_inexistente_falha(self):
        self.tema("a")
        (self.raiz / "glossario.yaml").write_text(
            "- {id: mpp, termo: MPP, categoria: Processamento, resumo: Divide consultas., onde: [a/nada]}\n",
            encoding="utf-8",
        )
        self.assertIn("o destino 'a/nada' não existe", self.erros())

    def aurora(self, onde, quem="ana"):
        (self.raiz / "aurora.yaml").write_text(
            "gente: [{id: ana, nome: Ana, papel: Diretora, texto: Quer um número só.}]\n"
            "origens: [{nome: ERP, guarda: Pedidos, dono: Ana, saida: Consulta direta}]\n"
            f"problemas: [{{id: em-dobro, nome: Cliente em dobro, texto: Dois cadastros., quem: [{quem}], onde: [{onde}]}}]\n", encoding="utf-8")

    def test_aurora_liga_cada_problema_a_pessoas_e_aulas(self):
        self.tema("a", "assuntos: [{id: x, nome: Assunto X, descricao: d}, {id: y, nome: Assunto Y, descricao: d}]\n")
        self.pagina("a/x", PAGINA.replace("<h1>", '<a href="../../../aurora/#em-dobro">Aurora</a><h1>'))
        self.aurora("a/y, a/x")
        c.constroi(self.raiz)
        pagina = self.lido("aurora/index.html")
        self.assertIn('id="em-dobro"', pagina)
        self.assertIn('<a href="#ana">Ana</a>', pagina)
        self.assertIn('Nas aulas: <a href="../conteudos/a/x/">Assunto X</a>. Em breve: <a href="../conteudos/a/#y">Assunto Y</a>.', pagina)
        self.assertNotIn("{{", pagina)

    def test_aula_citada_na_aurora_precisa_usar_o_problema(self):
        self.tema("a", "assuntos: [{id: x, nome: Assunto X, descricao: d}, {id: y, nome: Assunto Y, descricao: d}]\n")
        self.pagina("a/x")
        self.aurora("a/y, a/x")
        self.assertEqual(self.erros(), "aurora.yaml, problemas, 'Cliente em dobro': a página de 'a/x' não tem link para aurora/#em-dobro. "
                                       "Use o problema na aula ou tire o assunto de 'onde'.")

    def test_aurora_publica_o_banco_e_explica_cada_tabela(self):
        self.tema("a")
        c.constroi(self.raiz)
        pagina = self.lido("aurora/index.html")
        for nome in ("aurora.db", "aurora-csv.zip"):
            self.assertIn(f'href="{nome}"', pagina)
            self.assertGreater((self.raiz / "_site" / "aurora" / nome).stat().st_size, 100_000)
        for tabela in ("erp_pedidos", "planilha_devolucoes", "caminhao_leituras"):
            self.assertIn(f'id="{tabela}"', pagina)
        self.assertIn("Dia em que o pedido entrou no ERP.", pagina)

    def test_aurora_errada_impede_a_geracao(self):
        self.tema("sql", "assuntos: [{id: juncoes, nome: X, descricao: d}]\n")
        self.aurora("sql/junções", quem="anna")
        erros = self.erros()
        self.assertIn("Você quis dizer 'sql/juncoes'?", erros)
        self.assertIn("a pessoa 'anna' não existe. Você quis dizer 'ana'?", erros)
        (self.raiz / "aurora.yaml").write_text("gente: [{id: ana, nome: Ana, papel: Diretora, texto: Oi., idade: 40}]\npessoas: []\n", encoding="utf-8")
        erros = self.erros()
        self.assertIn("o campo 'idade' não existe", erros)
        self.assertIn("a parte 'pessoas' não existe", erros)
        for texto in ("gente: Ana\n", "gente: [Ana]\n"):
            (self.raiz / "aurora.yaml").write_text(texto, encoding="utf-8")
            self.assertIn("'gente' deve ser uma lista, com um '- nome:' para cada item", self.erros())

    def test_item_da_aurora_sem_id_diz_o_que_falta(self):
        self.tema("a", "assuntos: [{id: x, nome: X, descricao: d}]\n")
        (self.raiz / "aurora.yaml").write_text(
            "gente: [{nome: Ana, papel: Diretora, texto: Oi.}, {id: bia, nome: Bia, papel: Analista, texto: Oi.}]\n"
            "problemas: [{nome: Em dobro, texto: Dois cadastros., quem: [ana], onde: [a/x]}]\n", encoding="utf-8")
        self.assertEqual(self.erros().splitlines(), [
            "aurora.yaml, gente, 'Ana': falta o texto do campo 'id'.",
            "aurora.yaml, problemas, 'Em dobro': falta o texto do campo 'id'.",
            "aurora.yaml, problemas, 'Em dobro': a pessoa 'ana' não existe."])

    def test_mudar_um_arquivo_muda_o_endereco_dele(self):
        self.tema("a")
        def endereco():
            c.constroi(self.raiz)
            return re.search(r'href="(assets/mapa\.css\?v=\w+)"', self.lido("index.html"))[1]
        antes = endereco()
        self.assertEqual(antes, endereco())
        with (self.raiz / "assets" / "mapa.css").open("a", encoding="utf-8") as arquivo:
            arquivo.write("\n/* mudou */")
        self.assertNotEqual(antes, endereco())
        self.assertRegex(self.lido("conteudos/a/index.html"), r'\.\./\.\./assets/pagina\.css\?v=\w+')

    def test_erro_mantem_o_site_anterior(self):
        self.tema("a")
        c.constroi(self.raiz)
        self.tema("b", "precisa: [nada]\n")
        with self.assertRaises(c.Problemas):
            c.constroi(self.raiz)
        self.assertTrue((self.raiz / "_site" / "index.html").exists())


class Posicoes(unittest.TestCase):
    def confere(self, temas):
        lugar, vias = c.distribui(temas)
        for a, b in itertools.combinations(temas, 2):
            longe = abs(lugar[a][0] - lugar[b][0]) >= 250 or \
                abs(lugar[a][1] - lugar[b][1]) >= (c.altura(temas[a]) + c.altura(temas[b])) / 2
            self.assertTrue(longe, f"{a} e {b} se sobrepõem")
        for t in temas:
            for p in temas[t]["precisa"]:
                self.assertLess(lugar[p][0], lugar[t][0], f"{p} deve ficar à esquerda de {t}")
        # Nenhuma ligação corre por trás de um tema que não faz parte dela.
        for (de, ate), pontos in vias.items():
            colunas = {lugar[t][0] for t in temas if min(lugar[de][0], lugar[ate][0]) < lugar[t][0] < max(lugar[de][0], lugar[ate][0])}
            self.assertEqual({x for x, _ in pontos}, colunas, f"{de} e {ate}: falta um ponto de passagem")
            for (x, y), t in itertools.product(pontos, temas):
                if lugar[t][0] == x:
                    self.assertGreater(abs(y - lugar[t][1]), c.altura(temas[t]) / 2, f"a ligação de {de} a {ate} passa por trás de {t}")
        return lugar, vias

    def test_temas_do_site(self):
        temas = c.le_temas(c.RAIZ / "temas")
        self.assertEqual(self.confere(temas), c.distribui(temas), "o mapa deve sair igual a cada geração")

    def test_quarenta_temas(self):
        self.confere({f"t{i}": {"nome": "", "precisa": [f"t{i // 3}"] if i > 4 else [], "ajuda": [f"t{i // 2}"] if i > 8 else [],
                                "posicao": None, "assuntos": dict.fromkeys(range(i % 7))} for i in range(40)})

    def test_nenhuma_coluna_empilha_temas_demais(self):
        base = {"ajuda": [], "posicao": None, "assuntos": {}}
        antes = {"raiz": [], **{f"t{i}": ["raiz"] for i in range(12)}, "fim": ["t11"]}
        colunas = c.escolhe_colunas(antes, random.Random(7))
        self.assertLessEqual(max(map(list(colunas.values()).count, colunas.values())), 5)
        self.confere({t: base | {"precisa": p} for t, p in antes.items()})

    def test_ajuda_mutua_nao_trava(self):
        base = {"precisa": [], "posicao": None, "assuntos": {}}
        self.confere({"a": base | {"ajuda": ["b"]}, "b": base | {"ajuda": ["a"]}})


if __name__ == "__main__":
    unittest.main()
