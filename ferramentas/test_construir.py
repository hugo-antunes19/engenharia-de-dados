"""Testes do gerador: python -m unittest discover ferramentas"""
import itertools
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
        shutil.copy(c.RAIZ / "ferramentas" / "modelo-tema.html", self.raiz / "ferramentas")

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

    def test_texto_do_yaml_nao_vira_html(self):
        self.tema("a", nome="'<b>E&R</b>'")
        c.constroi(self.raiz)
        self.assertIn("&lt;b&gt;E&amp;R&lt;/b&gt;", self.lido("conteudos/a/index.html"))

    def test_erro_mantem_o_site_anterior(self):
        self.tema("a")
        c.constroi(self.raiz)
        self.tema("b", "precisa: [nada]\n")
        with self.assertRaises(c.Problemas):
            c.constroi(self.raiz)
        self.assertTrue((self.raiz / "_site" / "index.html").exists())


class Posicoes(unittest.TestCase):
    def confere(self, temas):
        lugar = c.distribui(temas)
        for a, b in itertools.combinations(temas, 2):
            longe = abs(lugar[a][0] - lugar[b][0]) >= 250 or \
                abs(lugar[a][1] - lugar[b][1]) >= (c.altura(temas[a]) + c.altura(temas[b])) / 2
            self.assertTrue(longe, f"{a} e {b} se sobrepõem")
        for t in temas:
            for p in temas[t]["precisa"]:
                self.assertLess(lugar[p][0], lugar[t][0], f"{p} deve ficar à esquerda de {t}")
        return lugar

    def test_temas_do_site(self):
        temas = c.le_temas(c.RAIZ / "temas")
        self.assertEqual(self.confere(temas), c.distribui(temas), "o mapa deve sair igual a cada geração")

    def test_quarenta_temas(self):
        self.confere({f"t{i}": {"nome": "", "precisa": [f"t{i // 3}"] if i > 4 else [], "ajuda": [f"t{i // 2}"] if i > 8 else [],
                                "posicao": None, "assuntos": dict.fromkeys(range(i % 7))} for i in range(40)})

    def test_ajuda_mutua_nao_trava(self):
        base = {"precisa": [], "posicao": None, "assuntos": {}}
        self.confere({"a": base | {"ajuda": ["b"]}, "b": base | {"ajuda": ["a"]}})


if __name__ == "__main__":
    unittest.main()
