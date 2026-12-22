"""Monta o site a partir dos YAMLs de temas/ e das páginas de conteudos/.

    python ferramentas/construir.py            confere tudo e gera _site/
    python ferramentas/construir.py --servir   gera e abre em http://localhost:8000

Se algo estiver errado, lista todos os problemas e não gera nada.
"""
import difflib
import functools
import html
import http.server
import itertools
import json
import math
import os
import random
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CAMPOS_TEMA = {"nome", "descricao", "central", "precisa", "ajuda", "posicao", "assuntos"}
CAMPOS_ASSUNTO = {"id", "nome", "descricao", "precisa", "pagina"}
ID_VALIDO = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

# Medidas do mapa. CABECALHO e LINHA são as alturas usadas em assets/mapa.js.
CABECALHO, LINHA, COLUNA, FOLGA, DESVIO = 52, 34, 560, 150, 24


class Problemas(Exception):
    """Lista de erros para mostrar de uma vez a quem escreveu o YAML."""

    def __init__(self, lista):
        super().__init__("\n".join(lista))
        self.lista = lista


class LeitorYaml(yaml.SafeLoader):
    """SafeLoader que recusa campo repetido (o padrão descarta o primeiro em silêncio)."""

    def construct_mapping(self, node, deep=False):
        vistos = set()
        for chave, _ in node.value:
            nome = self.construct_object(chave, deep=True)
            if nome in vistos:
                raise yaml.constructor.ConstructorError(
                    None, None, f"o campo '{nome}' aparece duas vezes", chave.start_mark)
            vistos.add(nome)
        return super().construct_mapping(node, deep)


# ---------- leitura e conferência ----------

def sugestao(errado, validos):
    perto = difflib.get_close_matches(str(errado), sorted(validos), 1)
    return f" Você quis dizer '{perto[0]}'?" if perto else ""


def confere_campos(dados, validos, onde, erros):
    for campo in dados:
        if campo not in validos:
            erros.append(f"{onde}: o campo '{campo}' não existe.{sugestao(campo, validos)}")
    for campo in ("nome", "descricao"):
        if not isinstance(dados.get(campo), str) or not dados[campo].strip():
            erros.append(f"{onde}: falta o texto do campo '{campo}'.")


def lista_de_ids(dados, campo, onde, erros):
    valor = dados.get(campo) or []
    if not isinstance(valor, list) or not all(isinstance(v, str) for v in valor):
        erros.append(f"{onde}: '{campo}' deve ser uma lista, como [ciclo-de-vida].")
        return []
    for repetido in sorted({v for v in valor if valor.count(v) > 1}):
        erros.append(f"{onde}: '{repetido}' aparece duas vezes em '{campo}'.")
    return list(dict.fromkeys(valor))


def le_temas(pasta):
    """Lê os YAMLs e devolve {id: tema}. Os assuntos ganham id completo, 'tema/assunto'."""
    temas, erros = {}, []
    for arquivo in sorted(pasta.glob("*.y*ml")):
        onde, tid = f"temas/{arquivo.name}", arquivo.stem
        if arquivo.suffix != ".yaml":
            erros.append(f"{onde}: use a extensão .yaml.")
            continue
        try:
            dados = yaml.load(arquivo.read_text(encoding="utf-8"), LeitorYaml)
        except yaml.YAMLError as erro:
            marca = getattr(erro, "problem_mark", None)
            linha = f", linha {marca.line + 1}" if marca else ""
            erros.append(f"{onde}{linha}: YAML inválido ({getattr(erro, 'problem', erro)}).")
            continue
        if not isinstance(dados, dict):
            erros.append(f"{onde}: o arquivo está vazio ou não segue o formato de um tema.")
            continue
        if not ID_VALIDO.fullmatch(tid):
            erros.append(f"{onde}: o nome do arquivo só pode ter letras minúsculas sem acento, números e hífen.")
        confere_campos(dados, CAMPOS_TEMA, onde, erros)
        if not isinstance(dados.get("central", False), bool):
            erros.append(f"{onde}: 'central' deve ser true ou false.")
        posicao = dados.get("posicao")
        if posicao is not None and not (
                isinstance(posicao, dict) and set(posicao) == {"x", "y"}
                and all(type(v) in (int, float) for v in posicao.values())):
            erros.append(f"{onde}: 'posicao' deve ser como {{x: 480, y: -100}}.")
            posicao = None
        tema = {"id": tid, "nome": str(dados.get("nome", tid)), "desc": str(dados.get("descricao", "")),
                "central": dados.get("central") is True, "posicao": posicao, "assuntos": {},
                "precisa": lista_de_ids(dados, "precisa", onde, erros),
                "ajuda": lista_de_ids(dados, "ajuda", onde, erros)}
        assuntos = dados.get("assuntos") or []
        if not isinstance(assuntos, list):
            erros.append(f"{onde}: 'assuntos' deve ser uma lista.")
            assuntos = []
        for n, item in enumerate(assuntos, 1):
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not ID_VALIDO.fullmatch(item["id"]):
                erros.append(f"{onde}, assunto {n}: falta um 'id' com letras minúsculas sem acento, números e hífen.")
                continue
            local, aid = f"{onde}, assunto '{item['id']}'", f"{tid}/{item['id']}"
            if aid in tema["assuntos"]:
                erros.append(f"{local}: já existe outro assunto com esse id neste tema.")
                continue
            confere_campos(item, CAMPOS_ASSUNTO, local, erros)
            pagina = item.get("pagina")
            if pagina is not None and not isinstance(pagina, str):
                erros.append(f"{local}: 'pagina' deve ser um caminho, como nome-da-pasta/.")
                pagina = None
            precisa = [p if "/" in p else f"{tid}/{p}" for p in lista_de_ids(item, "precisa", local, erros)]
            tema["assuntos"][aid] = {"id": aid, "nome": str(item.get("nome", aid)), "desc": str(item.get("descricao", "")),
                                     "precisa": precisa, "pagina": pagina}
        temas[tid] = tema
    if not temas and not erros:
        erros.append("temas/: nenhum tema encontrado.")
    erros += confere_ligacoes(temas)
    if erros:
        raise Problemas(erros)
    return temas


def confere_ligacoes(temas):
    erros = []
    assuntos = todos_os_assuntos(temas)
    for tid, tema in temas.items():
        for campo in ("precisa", "ajuda"):
            for alvo in tema[campo]:
                if alvo not in temas:
                    erros.append(f"temas/{tid}.yaml: '{campo}' cita o tema '{alvo}', que não existe.{sugestao(alvo, temas)}")
                elif alvo == tid:
                    erros.append(f"temas/{tid}.yaml: o tema cita a si mesmo em '{campo}'.")
        for alvo in set(tema["precisa"]) & set(tema["ajuda"]):
            erros.append(f"temas/{tid}.yaml: '{alvo}' está em 'precisa' e em 'ajuda'. Deixe só em um.")
        for aid, assunto in tema["assuntos"].items():
            for alvo in assunto["precisa"]:
                if alvo not in assuntos:
                    curto = alvo.removeprefix(tid + "/")
                    erros.append(f"temas/{tid}.yaml, assunto '{aid.split('/')[1]}': 'precisa' cita o assunto '{curto}', "
                                 f"que não existe.{sugestao(alvo, assuntos)}")
    for grupo in (temas, assuntos):
        volta = acha_volta(grupo)
        if volta:
            erros.append("Pré-requisitos em círculo: " + " precisa de ".join(volta) + ". Tire uma das ligações.")
    return erros


def todos_os_assuntos(temas):
    return {aid: a for t in temas.values() for aid, a in t["assuntos"].items()}


def acha_volta(grupo):
    """Devolve um ciclo de pré-requisitos, como [a, b, a], ou None."""
    estado = {}

    def visita(no, caminho):
        estado[no] = "aberto"
        for p in grupo[no]["precisa"]:
            if p not in grupo:
                continue
            if estado.get(p) == "aberto":
                return (caminho + [no, p])[(caminho + [no]).index(p):]
            if p not in estado:
                achou = visita(p, caminho + [no])
                if achou:
                    return achou
        estado[no] = "pronto"
        return None

    for no in grupo:
        if no not in estado:
            achou = visita(no, [])
            if achou:
                return achou
    return None


# ---------- posição dos temas no mapa ----------

def altura(tema):
    return CABECALHO + LINHA * len(tema["assuntos"])


def distribui(temas):
    """Escolhe x e y de cada tema: a coluna vem do nível de pré-requisito, a altura vem dos vizinhos."""
    antes = {t: list(temas[t]["precisa"]) for t in temas}

    def alcanca(de, ate):
        return de == ate or any(alcanca(p, ate) for p in antes[de])

    # Só o obrigatório define a coluna. "ajuda" conta apenas para quem não tem nada obrigatório, e se não criar uma volta.
    for t in temas:
        for a in temas[t]["ajuda"] if not temas[t]["precisa"] else []:
            if not alcanca(a, t):
                antes[t].append(a)

    @functools.cache
    def nivel(t):
        return max((nivel(p) + 1 for p in antes[t]), default=0)

    ligacoes = [(*sorted((p, t), key=nivel), peso) for t in temas
                for campo, peso in (("precisa", 10), ("ajuda", 4)) for p in temas[t][campo]]
    colunas = [[] for _ in range(max(map(nivel, temas)) + 1)]
    for t in temas:
        colunas[nivel(t)].append(t)

    def empilha(coluna, desejo):
        ys, y = {}, 0
        for i, t in enumerate(coluna):
            if i:
                y += (altura(temas[coluna[i - 1]]) + altura(temas[t])) // 2 + FOLGA
            ys[t] = y
        ajuste = sum(desejo[t] - ys[t] for t in coluna) // len(coluna)
        return {t: v + ajuste for t, v in ys.items()}

    y = {}
    for coluna in colunas:
        y |= empilha(coluna, dict.fromkeys(coluna, 0))

    # Pares de ligações que podem se cruzar e, para as que pulam colunas, os temas que ficam no caminho.
    pares = [(a, b, c, d) for (a, b, _), (c, d, _) in itertools.combinations(ligacoes, 2)
             if nivel(a) == nivel(c) and nivel(b) == nivel(d) and a != c and b != d]
    rentes = [(a, b, c, peso) for a, b, peso in ligacoes for c in colunas[nivel(a)] if c not in (a, b)]
    passagens = []
    for a, b, _ in ligacoes:
        for coluna in range(nivel(a) + 1, nivel(b)):
            bordas = [((coluna - nivel(a)) * COLUNA + lado - 115) / ((nivel(b) - nivel(a)) * COLUNA - 230) for lado in (-170, 170)]
            entra, sai = (t * t * (3 - 2 * t) for t in bordas)
            passagens += [(a, b, c, entra, sai) for c in colunas[coluna]]

    def custo(y):
        """Quanto menor, melhor: linhas curtas, sem cruzamento, sem passar por trás de outro tema, mapa baixo."""
        total = sum(peso * abs(y[a] - y[b]) for a, b, peso in ligacoes) + 5 * (max(y.values()) - min(y.values()))
        total += sum(4000 for a, b, c, d in pares if (y[a] - y[c]) * (y[b] - y[d]) < 0)
        # A linha que desce ou sobe ao lado de outro tema da mesma coluna fica rente a ele.
        total += sum(300 * peso for a, b, c, peso in rentes if (y[c] - y[a]) * (y[c] - y[b]) < 0)
        for a, b, c, entra, sai in passagens:
            y1, y2 = (round(y[a] + (y[b] - y[a]) * t) for t in (entra, sai))
            perto = 70 - max(0, min(y1, y2) - y[c], y[c] - max(y1, y2))
            if perto > 0:
                total += 3000 + 200 * perto
        return total

    def folgado(t, novo, y):
        return all(abs(novo - y[o]) >= (altura(temas[t]) + altura(temas[o])) / 2 + FOLGA
                   for o in colunas[nivel(t)] if o != t)

    # Têmpera simulada: move um tema por vez e, no começo, aceita pioras para não travar num desenho ruim.
    # O sorteio é sempre o mesmo e as contas são com inteiros (somas de decimais mudam entre versões do Python),
    # então o mesmo YAML dá sempre o mesmo mapa.
    sorteio, nomes, passos = random.Random(7), list(temas), 16000
    valor = custo(y)
    melhor = (valor, y)
    for passo in range(passos):
        calor = 500 * (0.004 ** (passo / passos))
        t = sorteio.choice(nomes)
        coluna = colunas[nivel(t)]
        if len(coluna) > 1 and sorteio.random() < 0.3:
            ordem = sorted(coluna, key=y.get)
            i, j = sorteio.sample(range(len(ordem)), 2)
            ordem[i], ordem[j] = ordem[j], ordem[i]
            novo = y | empilha(ordem, dict.fromkeys(coluna, sum(y[c] for c in coluna) // len(coluna)))
        else:
            destino = y[t] + round(sorteio.gauss(0, 30 + calor))
            if not folgado(t, destino, y):
                continue
            novo = y | {t: destino}
        novo_valor = custo(novo)
        if novo_valor < valor or sorteio.random() < math.exp((valor - novo_valor) / (10 * calor)):
            valor, y = novo_valor, novo
            if valor < melhor[0]:
                melhor = (valor, y)
    y = melhor[1]

    lugar = {}
    for n, coluna in enumerate(colunas):
        for i, t in enumerate(sorted(coluna, key=y.get)):
            desvio = 0 if len(coluna) == 1 else DESVIO * (1 if i % 2 else -1)
            lugar[t] = (round(n * COLUNA + desvio), round(y[t]))

    erros = []
    for t, tema in temas.items():
        if tema["posicao"]:
            lugar[t] = (tema["posicao"]["x"], tema["posicao"]["y"])
    for t in (t for t in temas if temas[t]["posicao"]):
        for o in temas:
            if o != t and abs(lugar[t][0] - lugar[o][0]) < 250 and abs(lugar[t][1] - lugar[o][1]) < (altura(temas[t]) + altura(temas[o])) / 2 + 20:
                erros.append(f"temas/{t}.yaml: a 'posicao' deixa o tema em cima de '{o}'. Afaste ou apague o campo.")
    if erros:
        raise Problemas(erros)
    return lugar


# ---------- páginas ----------

class Html(HTMLParser):
    """Coleta ids e endereços de uma página."""

    def __init__(self, texto):
        super().__init__()
        self.ids, self.enderecos = set(), []
        self.feed(texto)

    def handle_starttag(self, tag, attrs):
        for nome, valor in attrs:
            if nome == "id":
                self.ids.add(valor)
            elif nome in ("href", "src") and valor:
                self.enderecos.append(valor)


def eh_redirecionamento(texto):
    return 'http-equiv="refresh"' in texto


def liga_paginas(temas, conteudos):
    """Decide a página de cada tema e assunto, e se já está publicada. Devolve {arquivo: [ids]}."""
    erros, donos = [], {}
    for tid, tema in temas.items():
        hub = conteudos / tid / "index.html"
        if hub.exists():
            donos[hub] = [tid]
        ids_do_hub = Html(hub.read_text(encoding="utf-8")).ids if hub.exists() else None
        tema["url"] = f"conteudos/{tid}/"
        for aid, assunto in tema["assuntos"].items():
            curto = aid.split("/")[1]
            caminho, _, ancora = (assunto["pagina"] or f"{curto}/").partition("#")
            pasta = (conteudos / tid / caminho).resolve()
            arquivo = pasta / "index.html"
            onde = f"temas/{tid}.yaml, assunto '{curto}'"
            if assunto["pagina"] and not (caminho.endswith("/") and pasta.is_relative_to(conteudos.resolve()) and arquivo.exists()):
                erros.append(f"{onde}: a página '{assunto['pagina']}' não existe em conteudos/{tid}/. O caminho deve terminar com '/'.")
                continue
            assunto["pub"] = arquivo.exists()
            if assunto["pub"]:
                if ancora and ancora not in Html(arquivo.read_text(encoding="utf-8")).ids:
                    erros.append(f"{onde}: a página não tem o trecho '#{ancora}'.")
                donos.setdefault(conteudos / pasta.relative_to(conteudos.resolve()) / "index.html", []).append(aid)
                assunto["url"] = f"conteudos/{pasta.relative_to(conteudos.resolve()).as_posix()}/" + (f"#{ancora}" if ancora else "")
            else:
                tem_trecho = ids_do_hub is None or curto in ids_do_hub
                assunto["url"] = tema["url"] + (f"#{curto}" if tem_trecho else "")
        tema["hub"] = hub.exists()
        tema["pub"] = tema["hub"] or any(a.get("pub") for a in tema["assuntos"].values())
    for arquivo in sorted(conteudos.rglob("*.html")):
        texto, nome = arquivo.read_text(encoding="utf-8"), arquivo.relative_to(conteudos.parent).as_posix()
        if eh_redirecionamento(texto):
            continue
        if arquivo not in donos:
            erros.append(f"{nome}: a página não está no mapa. Crie o assunto num YAML de temas/ com o id da pasta, ou aponte para ela com 'pagina'.")
        for marca in ("topo", "prerequisitos"):
            if texto.count(f"<!-- {marca} -->") != 1:
                erros.append(f"{nome}: a página deve ter um (e só um) marcador <!-- {marca} -->.")
    if erros:
        raise Problemas(erros)
    return donos


def blocos(ids, temas, base):
    """Gera topo, pré-requisitos e próximos passos da página que trata dos ids. base é o caminho até a raiz."""
    grupo = temas if ids[0] in temas else todos_os_assuntos(temas)
    tid = ids[0].split("/")[0]
    e = html.escape

    def elo(i):
        return f'<a href="{base}{grupo[i]["url"]}">{e(grupo[i]["nome"])}</a>'

    linhas, vistos = [], set(ids)

    def ramo(precisa, recuo):
        precisa = [p for p in precisa if p not in ids]
        for n, p in enumerate(precisa):
            fim = n == len(precisa) - 1
            linhas.append(f'<li><span aria-hidden="true">{recuo}{"└─ " if fim else "├─ "}</span>{elo(p)}</li>')
            if p not in vistos:
                vistos.add(p)
                ramo(grupo[p]["precisa"], recuo + ("   " if fim else "│  "))

    ramo(list(dict.fromkeys(p for i in ids for p in grupo[i]["precisa"])), "")
    nomes = " e ".join(filter(None, [", ".join(grupo[i]["nome"] for i in ids[:-1]), grupo[ids[-1]]["nome"]]))
    if linhas:
        corpo = f'<ul class="arvore"><li class="raiz">{e(nomes)}</li>{"".join(linhas)}</ul>'
    else:
        corpo = '<p class="livre">Nada obrigatório. Dá para começar por aqui.</p>'
    bloco = f'<div class="prerequisitos" role="region" aria-label="Pré-requisitos"><div class="linha-de-comando">prerequisitos {e(" ".join(ids))}</div>{corpo}</div>'
    ajuda = temas[tid]["ajuda"] if ids == [tid] else []
    if ajuda:
        bloco += f'\n<p class="tambem">Também ajuda conhecer: {", ".join(map(elo, ajuda))}.</p>'

    proximos = [i for i in grupo if i not in ids and set(grupo[i]["precisa"]) & set(ids)]
    depois = f'<div class="depois"><h2>Para onde ir depois</h2><div class="fichas">{"".join(map(elo, proximos))}</div></div>' if proximos else ""

    if ids == [tid]:
        caminho = f"~/conteudos/{tid}"
    else:
        pasta = grupo[ids[0]]["url"].split("#")[0].removeprefix(f"conteudos/{tid}/").strip("/")
        caminho = f'~/conteudos/<a href="{base}conteudos/{tid}/">{tid}</a>/{pasta}'
    topo = (f'<div class="topo"><a class="volta" href="{base}#{ids[0]}">Voltar ao mapa</a>'
            f'<span class="caminho">{caminho}</span><button type="button" class="troca-fundo">Fundo claro</button></div>')
    return {"topo": topo, "prerequisitos": bloco, "depois": depois}


def pagina_em_breve(tema, temas, modelo):
    """Página automática de um tema que ainda não tem conteudos/<tema>/index.html."""
    e, base, assuntos = html.escape, "../../", todos_os_assuntos(temas)
    partes, indice = [], []
    for aid, a in tema["assuntos"].items():
        curto = aid.split("/")[1]
        indice.append(f'<li><a href="#{curto}">{e(a["nome"])}</a></li>')
        antes = ", ".join(f'<a href="{base}{assuntos[p]["url"]}">{e(assuntos[p]["nome"])}</a>' for p in a["precisa"])
        fim = f'<a href="{base}{a["url"]}">Abrir a página</a>' if a["pub"] else "Texto completo em breve."
        partes.append(f'<h2 id="{curto}">{e(a["nome"])}</h2>\n<p>{e(a["desc"])}</p>\n<p class="tambem">{f"Antes, veja: {antes}. " if antes else ""}{fim}</p>')
    trocas = {"titulo": e(tema["nome"]), "descricao": e(tema["desc"]), "indice": "\n".join(indice), "assuntos": "\n\n".join(partes)}
    return re.sub(r"\{\{(\w+)\}\}", lambda m: trocas[m[1]], modelo)


def confere_enderecos(site):
    """Todo link e arquivo citado dentro do site precisa existir, com o trecho (#) apontado."""
    paginas = {p.resolve(): Html(p.read_text(encoding="utf-8")) for p in site.rglob("*.html")}
    inicio, erros = (site / "index.html").resolve(), []
    for pagina, dados in paginas.items():
        for endereco in dados.enderecos:
            if re.match(r"[a-z][a-z0-9+.-]*:|//", endereco):
                continue
            caminho, _, ancora = endereco.partition("#")
            alvo = (pagina.parent / caminho.split("?")[0]).resolve() if caminho else pagina
            if alvo.is_dir():
                alvo = alvo / "index.html"
            # No mapa, o que vem depois do # é o tema escolhido, não um trecho da página.
            if not alvo.is_file() or (ancora and alvo != inicio and alvo in paginas and ancora not in paginas[alvo].ids):
                erros.append(f"{pagina.relative_to(site.resolve()).as_posix()}: o link '{endereco}' não leva a lugar nenhum.")
    if erros:
        raise Problemas(erros)


def constroi(raiz=RAIZ, destino=None):
    destino = destino or raiz / "_site"
    conteudos = raiz / "conteudos"
    temas = le_temas(raiz / "temas")
    lugar = distribui(temas)
    donos = liga_paginas(temas, conteudos)

    novo = destino.with_name(destino.name + ".novo")
    shutil.rmtree(novo, ignore_errors=True)
    novo.mkdir(parents=True)
    shutil.copytree(raiz / "assets", novo / "assets")
    shutil.copytree(conteudos, novo / "conteudos")

    dados = [{"id": t["id"], "nome": t["nome"], "desc": t["desc"], "x": lugar[t["id"]][0], "y": lugar[t["id"]][1],
              "central": t["central"], "pub": t["pub"], "url": t["url"], "precisa": t["precisa"], "ajuda": t["ajuda"],
              "assuntos": [{k: a[k] for k in ("id", "nome", "desc", "precisa", "pub", "url")} for a in t["assuntos"].values()]}
             for t in temas.values()]
    (novo / "assets" / "temas.js").write_text(
        "// Gerado por ferramentas/construir.py a partir de temas/*.yaml. Não edite.\nconst TEMAS = "
        + json.dumps(dados, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8", newline="\n")

    lista = "".join(f'<li><a href="{t["url"]}">{html.escape(t["nome"])}</a>: {html.escape(t["desc"])}</li>' for t in temas.values())
    inicio = (raiz / "index.html").read_text(encoding="utf-8")
    (novo / "index.html").write_text(inicio.replace("<!-- lista-de-temas -->", lista), encoding="utf-8", newline="\n")

    modelo = (raiz / "ferramentas" / "modelo-tema.html").read_text(encoding="utf-8")
    prontas = [(arquivo.relative_to(raiz), arquivo.read_text(encoding="utf-8"), ids) for arquivo, ids in donos.items()]
    prontas += [(Path("conteudos", t["id"], "index.html"), pagina_em_breve(t, temas, modelo), [t["id"]])
                for t in temas.values() if not t["hub"]]
    for caminho, texto, ids in prontas:
        for marca, bloco in blocos(ids, temas, "../" * (len(caminho.parts) - 1)).items():
            texto = texto.replace(f"<!-- {marca} -->", bloco)
        (novo / caminho).parent.mkdir(parents=True, exist_ok=True)
        (novo / caminho).write_text(texto, encoding="utf-8", newline="\n")

    try:
        confere_enderecos(novo)
    except Problemas:
        shutil.rmtree(novo)
        raise
    # Troca o conteúdo sem apagar a pasta, para não derrubar um servidor que esteja aberto nela.
    destino.mkdir(exist_ok=True)
    for item in destino.iterdir():
        shutil.rmtree(item) if item.is_dir() else item.unlink()
    for item in novo.iterdir():
        shutil.move(item, destino / item.name)
    novo.rmdir()
    return temas


def main():
    try:
        temas = constroi()
    except Problemas as erro:
        print(f"O site não foi gerado. {len(erro.lista)} problema(s):\n", file=sys.stderr)
        for linha in erro.lista:
            # No GitHub Actions, o prefixo ::error:: destaca a mensagem no resumo da execução.
            print(("::error::" if os.environ.get("GITHUB_ACTIONS") else "  - ") + linha, file=sys.stderr)
        return 1
    assuntos = todos_os_assuntos(temas)
    print(f"Site gerado em _site/: {len(temas)} temas, {len(assuntos)} assuntos, {sum(a['pub'] for a in assuntos.values())} já publicados.")
    if "--servir" in sys.argv:
        pedido = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(RAIZ / "_site"))
        print("Abra http://localhost:8000 (Ctrl+C para parar).", flush=True)
        try:
            http.server.ThreadingHTTPServer(("127.0.0.1", 8000), pedido).serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    for saida in (sys.stdout, sys.stderr):
        saida.reconfigure(encoding="utf-8")
    sys.exit(main())
