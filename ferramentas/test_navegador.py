"""Abre cada página do site no Chrome, em tamanho de computador, de tablet e de celular, e confere o que só se vê com ela desenhada.

    python -m unittest discover ferramentas

Sem Chrome no computador, estes testes são pulados. No GitHub Actions, a falta dele é um erro.
"""
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import construir as c

CHROME = next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"))), None)

# No celular e no tablet, esta página abre pela lista de seções, antes do título. Tire daqui quando ela for dividida em aulas.
LISTA_ANTES_DO_TITULO = "conteudos/internos-de-bancos/indexacao-e-consultas/"

# Entra no começo de cada página, para guardar os erros desde a primeira linha de JavaScript.
ANOTA_ERROS = """<script>
window.erros = [];
addEventListener('error', e => erros.push(e.message || `não carregou ${e.target.src || e.target.href}`), true);
addEventListener('unhandledrejection', e => erros.push(String(e.reason)));
</script>"""

# Abre as páginas em quadros do tamanho de cada tela, seis de cada vez, e devolve as medidas ao teste.
MEDIDOR = """<!DOCTYPE html><meta charset="utf-8"><body><script>
const TELAS = { computador: [1440, 900], tablet: [800, 1100], celular: [390, 844] };
async function mede(pagina, tela) {
  const [largura, altura] = TELAS[tela], quadro = document.createElement('iframe');
  quadro.style.cssText = `width: ${largura}px; height: ${altura}px; border: 0`;
  quadro.src = `/${pagina}`;
  await new Promise(pronto => { quadro.onload = pronto; document.body.append(quadro); });
  const { document: doc, erros } = quadro.contentWindow;
  await doc.fonts.ready;
  const titulo = doc.querySelector('h1')?.getBoundingClientRect(), atalhos = doc.querySelector('#atalhos')?.getBoundingClientRect();
  const medida = { pagina, tela, erros, largura, altura, fimDoTitulo: titulo?.bottom ?? null, larguraDoConteudo: doc.documentElement.scrollWidth,
    atalhosRuins: !!atalhos && (atalhos.left < 0 || (atalhos.left < titulo.right && atalhos.top < titulo.bottom && atalhos.bottom > titulo.top)) };
  quadro.remove();
  return medida;
}
(async () => {
  const fila = PAGINAS.flatMap(pagina => Object.keys(TELAS).map(tela => [pagina, tela])), medidas = [];
  await Promise.all(Array.from({ length: 6 }, async () => { while (fila.length) medidas.push(await mede(...fila.shift())); }));
  await fetch('/medidas', { method: 'POST', body: JSON.stringify(medidas) });
})();
</script>"""


class Servidor(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/medidor":
            texto = MEDIDOR.replace("PAGINAS", json.dumps(self.server.paginas))
        elif self.path.endswith("/"):
            arquivo = Path(self.directory, self.path.strip("/"), "index.html")
            texto = arquivo.read_text(encoding="utf-8").replace("<head>", "<head>" + ANOTA_ERROS, 1)
        else:
            return super().do_GET()
        corpo = texto.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        self.server.medidas = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(204)
        self.end_headers()
        self.server.chegaram.set()

    def log_message(self, *_):
        pass


class PaginasDesenhadas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CHROME:
            if os.environ.get("GITHUB_ACTIONS"):
                raise AssertionError("O Chrome não está instalado, e sem ele as páginas não são conferidas.")
            raise unittest.SkipTest("o Chrome não está instalado")
        pasta = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, pasta, ignore_errors=True)
        site = pasta / "site"
        c.constroi(destino=site)

        servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Servidor, directory=str(site)))
        servidor.paginas = [p.parent.relative_to(site).as_posix().strip(".") + "/" * (p.parent != site) for p in sorted(site.rglob("index.html"))
                            if not c.eh_redirecionamento(p.read_text(encoding="utf-8"))]
        servidor.chegaram = threading.Event()
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        cls.addClassCleanup(servidor.server_close)
        cls.addClassCleanup(servidor.shutdown)

        chrome = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0",
                                   f"--user-data-dir={pasta / 'perfil'}", f"http://127.0.0.1:{servidor.server_port}/medidor"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(chrome.wait)
        cls.addClassCleanup(chrome.terminate)
        if not servidor.chegaram.wait(60):
            raise AssertionError("O Chrome não terminou de medir as páginas em 60 segundos.")
        cls.medidas = servidor.medidas
        cls.paginas = servidor.paginas

    def confere(self, problema):
        """Falha com a lista de todas as páginas em que problema(medida) devolve um texto."""
        achados = [f"{m['pagina'] or 'mapa'} ({m['tela']}): {texto}" for m in self.medidas if (texto := problema(m))]
        if achados:
            self.fail("\n" + "\n".join(sorted(achados)))

    def test_todas_as_paginas_foram_medidas_nas_tres_telas(self):
        self.assertEqual(sorted((m["pagina"], m["tela"]) for m in self.medidas),
                         sorted((p, t) for p in self.paginas for t in ("computador", "tablet", "celular")))

    def test_titulo_aparece_na_primeira_tela(self):
        def problema(m):
            if m["pagina"] == LISTA_ANTES_DO_TITULO and m["tela"] != "computador":
                return None
            if m["fimDoTitulo"] is None:
                return "não tem título"
            if m["fimDoTitulo"] > m["altura"]:
                return f"o título termina em {m['fimDoTitulo']:.0f} px, e a tela tem {m['altura']} px de altura"
        self.confere(problema)

    def test_conteudo_cabe_na_largura_da_tela(self):
        self.confere(lambda m: m["larguraDoConteudo"] > m["largura"] and f"o conteúdo tem {m['larguraDoConteudo']} px, e a tela tem {m['largura']} px de largura")

    def test_atalhos_do_mapa_cabem_ao_lado_do_titulo(self):
        self.confere(lambda m: m["atalhosRuins"] and "os botões do alto cobrem o título ou passam da borda")

    def test_nenhum_erro_de_javascript(self):
        self.confere(lambda m: "; ".join(m["erros"]))


if __name__ == "__main__":
    unittest.main()
