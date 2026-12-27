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

# Entra no começo de cada página, para guardar os erros desde a primeira linha de JavaScript.
ANOTA_ERROS = """<script>
window.erros = [];
addEventListener('error', e => erros.push(e.message || `não carregou ${e.target.src || e.target.href}`), true);
addEventListener('unhandledrejection', e => erros.push(String(e.reason)));
</script>"""

TELAS = {"computador": (1440, 900), "tablet": (800, 1100), "celular": (390, 844), "celular pequeno": (360, 740)}
LETRA_MINIMA = 14  # px, de DESIGN.md
TOQUE_MINIMO = 40  # px, de DESIGN.md

# Abre as páginas em quadros do tamanho de cada tela, seis de cada vez, e devolve as medidas ao teste.
MEDIDOR = """<!DOCTYPE html><meta charset="utf-8"><body><script>
const { PAGINAS, TELAS, TOQUE_MINIMO } = DADOS;
const aparece = el => el.getClientRects().length > 0;
// A letra de um SVG encolhe junto com o desenho.
function letra(el) {
  const svg = el.closest('svg'), escala = svg?.viewBox.baseVal?.width ? svg.getBoundingClientRect().width / svg.viewBox.baseVal.width : 1;
  return parseFloat(el.ownerDocument.defaultView.getComputedStyle(el).fontSize) * escala;
}
async function mede(pagina, tela) {
  const [largura, altura] = TELAS[tela], quadro = document.createElement('iframe');
  quadro.style.cssText = `width: ${largura}px; height: ${altura}px; border: 0`;
  quadro.src = `/${pagina}`;
  await new Promise(pronto => { quadro.onload = pronto; document.body.append(quadro); });
  const { document: doc, erros } = quadro.contentWindow;
  await doc.fonts.ready;
  const titulo = doc.querySelector('h1')?.getBoundingClientRect(), atalhos = doc.querySelector('#atalhos')?.getBoundingClientRect();
  const acha = seletor => [...doc.querySelectorAll(seletor)].filter(aparece);
  // Ficam de fora o índice e o expoente (sub, sup) e os temas do mapa, que mudam de tamanho com o zoom.
  const letras = acha('body *').filter(el => !el.closest('sub, sup, #nos') && [...el.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(el => [letra(el), el.textContent.trim().slice(0, 40)]);
  const alvos = acha('.topo :is(a, button), .tambem a, .arvore a, .fichas a, .seq a, .indice :is(a, summary), .questao label, .resposta > summary, .controles button, .leitura :is(button, .prox-trilha), .continua, .aulas :is(a, label), #comeco a, .opcoes label, .maquina, .relogio input');
  const medida = { pagina, tela, erros, largura, altura, menorLetra: letras.sort((a, b) => a[0] - b[0])[0],
    rolam: acha('.fig:not(.larga), table').filter(el => el.scrollWidth > el.clientWidth + 1).map(el => el.tagName === 'TABLE' ? 'tabela' : 'diagrama'),
    alvosBaixos: alvos.filter(el => el.getBoundingClientRect().height < TOQUE_MINIMO - .5).map(el => el.textContent.trim()),
    fimDoTitulo: titulo?.bottom ?? null, larguraDoConteudo: doc.documentElement.scrollWidth,
    atalhosRuins: !!atalhos && (atalhos.left < 0 || (atalhos.left < titulo.right && atalhos.top < titulo.bottom && atalhos.bottom > titulo.top)) };
  // Marcar uma alternativa mostra a explicação dela e só a dela. O passo a passo mostra um quadro por vez.
  const explica = alternativa => aparece(alternativa.querySelector('small'));
  medida.questoesRuins = acha('.questao').filter(questao => {
    const [marcada, ...outras] = questao.querySelectorAll('label'), jaExplicava = explica(marcada) || outras.some(explica);
    marcada.click();
    return jaExplicava || !explica(marcada) || outras.some(explica);
  }).map(questao => questao.querySelector('legend').textContent.slice(0, 40));
  medida.passosRuins = acha('.quadros').filter(figura => {
    const visiveis = () => [...figura.querySelectorAll('.palco > *')].flatMap((q, i) => quadro.contentWindow.getComputedStyle(q).visibility === 'visible' ? i : []).join();
    const antes = visiveis();
    [...figura.querySelectorAll('.controles button')].at(-1)?.click();
    return antes !== '0' || visiveis() !== '1';
  }).length;
  doc.querySelector('#ver-tudo')?.click();
  medida.temasNaLista = acha('#painel .fichas button').length;
  quadro.remove();
  return medida;
}
// Segue uma trilha como uma pessoa: abre a primeira aula, marca como lida e confere a próxima, a página da trilha e o mapa.
async function percorreTrilha() {
  localStorage.clear();
  const quadro = document.createElement('iframe');
  quadro.style.cssText = 'width: 390px; height: 844px; border: 0';
  document.body.append(quadro);
  const abre = async (faz) => { const pronto = new Promise(ok => { quadro.onload = ok; }); faz(); await pronto; return quadro.contentDocument; };
  const trilha = PAGINAS.find(p => p.startsWith('trilhas/') && p !== 'trilhas/'), visto = {};
  let doc = await abre(() => { quadro.src = `/${trilha}`; });
  const aulas = [...doc.querySelectorAll('.aulas a')].map(a => a.textContent);
  visto.comeca = doc.querySelector('.continua').textContent === `Começar: ${aulas[0]}`;
  doc = await abre(() => doc.querySelector('.continua').click());
  const botao = doc.querySelector('.leitura button');
  botao.click();
  visto.marca = botao.getAttribute('aria-pressed') === 'true';
  visto.aponta = doc.querySelector('.prox-trilha').textContent === `Próxima da trilha: ${aulas[1]}`;
  doc = await abre(() => doc.querySelector('.prox-trilha').click());
  visto.leva = doc.querySelector('.leitura button').getAttribute('aria-pressed') === 'false';
  doc.querySelector('.leitura button').click();
  doc = await abre(() => { quadro.src = `/${trilha}`; });
  visto.conta = doc.querySelector('.conta').textContent.startsWith(`2 de ${aulas.length} `) && doc.querySelectorAll('.aulas input:checked').length === 2;
  doc = await abre(() => { quadro.src = '/'; });
  visto.mapa = doc.querySelectorAll('.no.lido, .no li button.lido').length === 2 && doc.querySelector('#comeco .continua').textContent === `Continuar: ${aulas[2]}`;
  doc = await abre(() => { quadro.src = `/${trilha}`; });
  doc.querySelector('.aulas input').click();
  visto.desmarca = doc.querySelector('.conta').textContent.startsWith('1 de ');
  // Quem pula para a quinta aula continua dali, e o progresso apagado leva a trilha junto.
  localStorage.clear();
  doc = await abre(() => { quadro.src = `/${trilha}`; });
  doc = await abre(() => doc.querySelectorAll('.aulas a')[4].click());
  doc.querySelector('.leitura button').click();
  const seguinte = doc.querySelector('.prox-trilha').textContent;
  doc = await abre(() => { quadro.src = '/'; });
  visto.pula = seguinte === `Próxima da trilha: ${aulas[5]}` && doc.querySelector('#comeco .continua').textContent === `Continuar: ${aulas[5]}`;
  // O mapa aberto acompanha o que muda em outra aba. Esta página faz o papel da outra aba.
  const assuntos = [...doc.querySelectorAll('.no li button')].map(b => b.dataset.id), temas = [...doc.querySelectorAll('.no > button')].map(b => b.dataset.id);
  localStorage.setItem('lidas', JSON.stringify([...temas, ...assuntos]));
  await new Promise(ok => setTimeout(ok, 300));
  visto.outraAba = doc.querySelectorAll('.no li button.lido').length === assuntos.length;
  visto.contagemCabe = [...doc.querySelectorAll('.no > button')].every(b => b.querySelector('small').offsetLeft + b.querySelector('small').offsetWidth <= b.clientWidth - 8);
  doc.querySelector('.no > button').click();
  await new Promise(ok => setTimeout(ok, 600));
  const cor = quadro.contentWindow.getComputedStyle(doc.querySelector('.no.escolhido > button'), '::before');
  visto.sinalNoEscolhido = cor.content.includes('✓') && cor.backgroundColor === 'rgba(0, 0, 0, 0)';
  doc = await abre(() => { quadro.src = '/trilhas/'; });
  quadro.contentWindow.confirm = () => true;
  doc.querySelector('.apaga-progresso').click();
  visto.apaga = JSON.parse(localStorage.getItem('lidas')).length === 0 && !JSON.parse(localStorage.getItem('trilha')) && doc.activeElement.matches('.continua');
  // Conteúdo estranho não quebra, e navegador que não guarda avisa.
  localStorage.setItem('lidas', '{"a":'); localStorage.setItem('trilha', '7');
  doc = await abre(() => { quadro.src = `/${trilha}`; });
  visto.estranho = doc.querySelector('.conta').textContent.startsWith('0 de ');
  doc = await abre(() => doc.querySelector('.continua').click());
  quadro.contentWindow.Storage.prototype.setItem = () => { throw new Error('bloqueado'); };
  doc.querySelector('.leitura button').click();
  visto.bloqueado = doc.querySelector('.leitura button').getAttribute('aria-pressed') === 'true' && !doc.querySelector('.nao-guarda').hidden;
  localStorage.clear();
  return visto;
}
// Mexe em cada cena como uma pessoa, no menor celular, e devolve o que ela concluiu.
async function mexeNasCenas() {
  const visto = {};
  for (const [pagina, faz] of Object.entries({
    'conteudos/streaming/dados-atrasados/': c => {
      for (const espera of [0, 5, 10, 20, 30, 40]) { c.escolhe('espera', espera); c.ateOFim(); }
      c.escolhe('relogio', 'c2'); c.escolhe('espera', 0); c.ateOFim();
      return c.tentativas().map(t => +t.match(/: (\d+) perdida/)[1]);
    },
    'conteudos/streaming/janelas/': c => {
      const falas = [];
      for (const [tamanho, passo] of [[30, 30], [30, 10], [10, 30]]) { c.escolhe('tamanho', tamanho); c.escolhe('passo', passo); c.ateOFim(); falas.push(c.fala()); }
      return falas;
    },
    'conteudos/sistemas-distribuidos/consenso/': c => {
      const falhas = {}, lideres = () => c.doc.querySelectorAll('.maquina.lider').length;
      for (const n of [2, 3, 4, 5]) {
        c.escolhe('grupo', n);
        for (falhas[n] = 0; lideres(); falhas[n]++) c.doc.querySelectorAll('.maquina')[falhas[n]].click();
      }
      c.escolhe('grupo', 4); c.escolhe('corte', 2); const empate = lideres();
      c.escolhe('regra', 'todos'); c.escolhe('corte', 2); const divididas = lideres();
      c.escolhe('corte', 0);
      return [falhas, empate, divididas, lideres()];
    },
    'conteudos/orquestracao/idempotencia/': c => ['acrescenta', 'ignora', 'atualiza', 'troca'].map(forma => {
      const tabela = () => c.doc.querySelectorAll('.lugar p')[1].textContent.replace(/\u00a0/g, ' ');
      c.escolhe('forma', forma); c.aperta('Rodar a carga'); c.aperta('Rodar a carga'); const duas = tabela();
      c.aperta('Do começo'); c.aperta('Rodar a carga'); c.aperta('Mudar a origem'); c.aperta('Rodar a carga'); const mudada = tabela();
      c.aperta('Do começo'); c.aperta('Rodar e cair no meio'); c.aperta('Rodar a carga');
      return [duas, mudada, tabela()];
    }),
  })) {
    if (!PAGINAS.includes(pagina)) continue;
    const quadro = document.createElement('iframe');
    quadro.style.cssText = 'width: 360px; height: 740px; border: 0';
    quadro.src = `/${pagina}`;
    await new Promise(pronto => { quadro.onload = pronto; document.body.append(quadro); });
    const doc = quadro.contentDocument, figura = doc.querySelector('.cena'), larguras = [];
    const mediu = () => larguras.push(doc.documentElement.scrollWidth, figura.scrollWidth - figura.clientWidth + 360);
    const resultado = faz({ doc,
      escolhe(nome, valor) { figura.querySelector(`[name=${nome}][value="${valor}"]`).click(); mediu(); },
      aperta(texto) { [...figura.querySelectorAll('.controles button')].find(b => b.textContent === texto).click(); mediu(); },
      ateOFim() { const r = figura.querySelector('.relogio input'); r.value = r.max; r.dispatchEvent(new Event('input')); mediu(); },
      fala: () => figura.querySelector('.fala').textContent,
      tentativas: () => [...figura.querySelectorAll('.tentativas li')].map(l => l.textContent) });
    visto[pagina.split('/').at(-2)] = { resultado, largura: Math.max(...larguras), erros: quadro.contentWindow.erros };
    quadro.remove();
  }
  return visto;
}
(async () => {
  const fila = PAGINAS.flatMap(pagina => Object.keys(TELAS).map(tela => [pagina, tela])), medidas = [];
  await Promise.all(Array.from({ length: 6 }, async () => { while (fila.length) medidas.push(await mede(...fila.shift())); }));
  await fetch('/medidas', { method: 'POST', body: JSON.stringify({ medidas, progresso: await percorreTrilha(), cenas: await mexeNasCenas() }) });
})();
</script>"""


class Servidor(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/medidor":
            texto = MEDIDOR.replace("DADOS", json.dumps({"PAGINAS": self.server.paginas, "TELAS": TELAS, "TOQUE_MINIMO": TOQUE_MINIMO}))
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

        # Sem barra de rolagem, como no celular: aqui ela tomaria 15 px da largura.
        chrome = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", "--hide-scrollbars",
                                   f"--user-data-dir={pasta / 'perfil'}", f"http://127.0.0.1:{servidor.server_port}/medidor"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(chrome.wait)
        cls.addClassCleanup(chrome.terminate)
        if not servidor.chegaram.wait(60):
            raise AssertionError("O Chrome não terminou de medir as páginas em 60 segundos.")
        cls.medidas, cls.progresso, cls.cenas = (servidor.medidas[k] for k in ("medidas", "progresso", "cenas"))
        cls.paginas = servidor.paginas

    def confere(self, problema):
        """Falha com a lista de todas as páginas em que problema(medida) devolve um texto."""
        achados = [f"{m['pagina'] or 'mapa'} ({m['tela']}): {texto}" for m in self.medidas if (texto := problema(m))]
        if achados:
            self.fail("\n" + "\n".join(sorted(achados)))

    def test_todas_as_paginas_foram_medidas_em_todas_as_telas(self):
        self.assertEqual(sorted((m["pagina"], m["tela"]) for m in self.medidas), sorted((p, t) for p in self.paginas for t in TELAS))

    def test_titulo_aparece_na_primeira_tela(self):
        def problema(m):
            if m["fimDoTitulo"] is None:
                return "não tem título"
            if m["fimDoTitulo"] > m["altura"]:
                return f"o título termina em {m['fimDoTitulo']:.0f} px, e a tela tem {m['altura']} px de altura"
        self.confere(problema)

    def test_conteudo_cabe_na_largura_da_tela(self):
        self.confere(lambda m: m["larguraDoConteudo"] > m["largura"] and f"o conteúdo tem {m['larguraDoConteudo']} px, e a tela tem {m['largura']} px de largura")

    def test_nenhuma_letra_fica_pequena_demais(self):
        def problema(m):
            tamanho, texto = m["menorLetra"]
            return tamanho < LETRA_MINIMA - .05 and f"letra de {tamanho:.1f} px em \"{texto}\", e o mínimo é {LETRA_MINIMA} px"
        self.confere(problema)

    def test_diagrama_e_tabela_nao_rolam_para_o_lado(self):
        self.confere(lambda m: m["rolam"] and f"{', '.join(m['rolam'])}: não cabe na largura da tela")

    def test_da_para_tocar_nos_links_de_navegacao(self):
        self.confere(lambda m: m["tela"] != "computador" and m["alvosBaixos"] and f"menos de {TOQUE_MINIMO} px de altura em {', '.join(m['alvosBaixos'][:4])}")

    def test_marcar_uma_alternativa_mostra_a_explicacao_dela(self):
        self.confere(lambda m: m["questoesRuins"] and f"a explicação não aparece como devia em {m['questoesRuins']}")

    def test_passo_a_passo_mostra_um_quadro_por_vez(self):
        self.confere(lambda m: m["passosRuins"] and f"{m['passosRuins']} passo a passo que não mostra um quadro por vez")

    def test_no_celular_ver_tudo_abre_a_lista_dos_temas(self):
        temas = len(list((c.RAIZ / "temas").glob("*.yaml")))
        self.confere(lambda m: not m["pagina"] and m["tela"].startswith("celular") and m["temasNaLista"] != temas and f"a lista mostra {m['temasNaLista']} temas de {temas}")

    def test_atalhos_do_mapa_cabem_ao_lado_do_titulo(self):
        self.confere(lambda m: m["atalhosRuins"] and "os botões do alto cobrem o título ou passam da borda")

    def test_da_para_seguir_uma_trilha_e_ver_o_que_ja_foi_lido(self):
        self.assertEqual([passo for passo, certo in self.progresso.items() if not certo], [])
        self.assertEqual(len(self.progresso), 14)

    def test_cenas_chegam_aos_numeros_da_aula(self):
        self.assertEqual({nome: (c["largura"], c["erros"]) for nome, c in self.cenas.items()}, dict.fromkeys(self.cenas, (360, [])))
        cena = {nome: c["resultado"] for nome, c in self.cenas.items()}
        self.assertEqual(cena["dados-atrasados"], [16, 16, 11, 6, 1, 0, 0])
        for fala, trecho in zip(cena["janelas"], ("13,1 graus, das 14:30 a 15:00. As 3 janelas somam 45", "13,5 graus, das 14:20 a 14:50. As 7 janelas somam 105", "somam 15 leituras de 45")):
            self.assertIn(trecho, fala)
        self.assertEqual(cena["consenso"], [{"2": 1, "3": 2, "4": 2, "5": 3}, 0, 2, 1])
        certo, mudou = "24 notas, R$ 18.746,61. Bate", "23 notas, R$ 17.576,97. Bate"
        esperado = [("48 notas, R$ 37.493,22. Não bate", "47 notas, R$ 36.323,58. Não bate", "36 notas"), (certo, "24 notas, R$ 18.746,61. Não bate", certo),
                    (certo, "24 notas, R$ 18.646,61. Não bate", certo), (certo, mudou, certo)]
        for tabelas, trechos in zip(cena["idempotencia"], esperado):
            for tabela, trecho in zip(tabelas, trechos):
                self.assertIn(trecho, tabela)

    def test_nenhum_erro_de_javascript(self):
        self.confere(lambda m: "; ".join(m["erros"]))


if __name__ == "__main__":
    unittest.main()
