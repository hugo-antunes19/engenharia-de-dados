"""Monta o site a partir dos YAMLs (temas/, trilhas.yaml, referencias.yaml, glossario.yaml e aurora.yaml) e das páginas de conteudos/.

    python ferramentas/construir.py            confere tudo e gera _site/
    python ferramentas/construir.py --servir   gera e abre em http://localhost:8000

Se algo estiver errado, lista todos os problemas e não gera nada.
"""
import difflib
import functools
import hashlib
import html
import http.server
import itertools
import json
import math
import os
import random
import re
import shutil
import sqlite3
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

import yaml

import aurora

RAIZ = Path(__file__).resolve().parent.parent
CAMPOS_TEMA = {"nome", "descricao", "central", "precisa", "ajuda", "posicao", "assuntos"}
CAMPOS_ASSUNTO = {"id", "nome", "descricao", "precisa", "pagina"}
CAMPOS_REFERENCIA = {"tipo", "titulo", "autor", "essencial", "nivel", "gratis", "idioma", "link", "tambem", "nota", "temas"}
CAMPOS_GLOSSARIO = {"id", "termo", "nome", "categoria", "resumo", "onde"}
CAMPOS_TRILHA = {"id", "nome", "descricao", "sabe", "partes"}
CAMPOS_PARTE = {"nome", "texto", "aulas"}
CAMPOS_AURORA = {"gente": ("id", "nome", "papel", "texto"), "origens": ("nome", "guarda", "dono", "saida"),
                 "problemas": ("id", "nome", "texto", "quem", "onde")}
CATEGORIAS_GLOSSARIO = ("Papel", "Conceito", "Arquitetura", "Armazenamento", "Processamento", "Gestão")
ID_VALIDO = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

# Seções da página de referências: tipo no YAML -> título da seção.
SECOES = {"Livro": "Livros", "Curso": "Cursos e aulas em vídeo", "Vídeos": "Cursos e aulas em vídeo",
          "Prática": "Sites, artigos e prática", "Site": "Sites, artigos e prática", "Artigo": "Sites, artigos e prática"}
NIVEIS = ("introdutório", "intermediário", "avançado")

# Medidas do mapa. CABECALHO e LINHA são as alturas usadas em assets/mapa.js.
CABECALHO, LINHA, COLUNA = 52, 34, 860
FOLGA, CORREDOR = 80, 44  # espaço entre dois cartões e entre duas linhas que passam por uma coluna
TENTATIVAS = 60
ATRACAO = .8  # puxa tudo de leve para o meio, para o mapa não ficar alto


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


def confere_campos(dados, validos, onde, erros, com_texto=("nome", "descricao")):
    for campo in dados:
        if campo not in validos:
            erros.append(f"{onde}: o campo '{campo}' não existe.{sugestao(campo, validos)}")
    for campo in com_texto:
        if not isinstance(dados.get(campo), str) or not dados[campo].strip():
            erros.append(f"{onde}: falta o texto do campo '{campo}'.")


def confere_id(dados, onde, erros, vistos):
    """Aponta o id repetido ou com letra que não pode. Quem aponta a falta dele é confere_campos."""
    i = dados.get("id")
    if not isinstance(i, str):
        return
    if not ID_VALIDO.fullmatch(i):
        erros.append(f"{onde}: o id '{i}' deve usar só letras minúsculas, números e hífen.")
    if i in vistos:
        erros.append(f"{onde}: o id '{i}' aparece duas vezes.")
    vistos.add(i)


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


def le_yaml(arquivo, vazio, formato):
    """O conteúdo de um YAML da raiz, que tem o mesmo tipo de vazio. Sem o arquivo, devolve o próprio vazio."""
    if not arquivo.exists():
        return vazio
    try:
        dados = yaml.load(arquivo.read_text(encoding="utf-8"), LeitorYaml)
    except yaml.YAMLError as erro:
        raise Problemas([f"{arquivo.name}: o YAML está com erro de escrita. {erro}"]) from None
    if not isinstance(dados, type(vazio)):
        raise Problemas([f"{arquivo.name}: o arquivo {formato}."])
    return dados


def le_referencias(arquivo, temas):
    """Lê referencias.yaml, a lista de livros, cursos e vídeos. Sem o arquivo, a lista fica vazia."""
    lista = le_yaml(arquivo, [], "deve ser uma lista, com um '- tipo:' para cada item")
    erros, vistos = [], set()

    def endereco(valor):
        return isinstance(valor, str) and re.match(r"https?://\S+$", valor)

    for n, r in enumerate(lista, 1):
        if not isinstance(r, dict):
            erros.append(f"{arquivo.name}, item {n}: deve ter campos, como tipo e titulo.")
            continue
        onde = f"{arquivo.name}, '{r.get('titulo', f'item {n}')}'"
        confere_campos(r, CAMPOS_REFERENCIA, onde, erros, ("titulo", "nota"))
        for campo, validos in (("tipo", SECOES), ("nivel", NIVEIS), ("idioma", ("pt", "en"))):
            if r.get(campo, "en" if campo == "idioma" else None) not in list(validos):
                erros.append(f"{onde}: o campo '{campo}' deve ser um destes: {', '.join(validos)}.")
        if r.get("titulo") in vistos:
            erros.append(f"{onde}: o título aparece duas vezes.")
        vistos.add(r.get("titulo"))
        if "link" in r and not endereco(r["link"]):
            erros.append(f"{onde}: o 'link' deve começar com http:// ou https://.")
        r["tambem"] = r.get("tambem") or {}
        if not isinstance(r["tambem"], dict) or not all(map(endereco, r["tambem"].values())):
            erros.append(f"{onde}: 'tambem' deve ter o formato {{\"Texto\": \"https://...\"}}.")
        r["temas"] = lista_de_ids(r, "temas", onde, erros)
        if not r["temas"]:
            erros.append(f"{onde}: diga em 'temas' a que temas a referência serve.")
        erros += [f"{onde}: o tema '{t}' não existe.{sugestao(t, temas)}" for t in r["temas"] if t not in temas]
    if erros:
        raise Problemas(erros)
    return lista


def le_glossario(arquivo, temas):
    """Lê glossario.yaml, o dicionário de termos e papéis. Sem o arquivo, a lista fica vazia."""
    lista = le_yaml(arquivo, [], "deve ser uma lista, com um '- id:' para cada termo")
    erros, vistos, alvos = [], set(), {**temas, **todos_os_assuntos(temas)}
    for n, g in enumerate(lista, 1):
        if not isinstance(g, dict):
            erros.append(f"{arquivo.name}, item {n}: deve ter campos, como id, termo e resumo.")
            continue
        onde = f"{arquivo.name}, '{g.get('termo', g.get('id', f'item {n}'))}'"
        confere_campos(g, CAMPOS_GLOSSARIO, onde, erros, ("id", "termo", "categoria", "resumo"))
        confere_id(g, onde, erros, vistos)
        if g.get("categoria") not in CATEGORIAS_GLOSSARIO:
            erros.append(f"{onde}: o campo 'categoria' deve ser um destes: {', '.join(CATEGORIAS_GLOSSARIO)}.")
        g["onde"] = lista_de_ids(g, "onde", onde, erros)
        if not g["onde"]:
            erros.append(f"{onde}: diga em 'onde' em quais temas ou assuntos o termo é aprofundado.")
        erros += [f"{onde}: o destino '{t}' não existe.{sugestao(t, alvos)}" for t in g["onde"] if t not in alvos]
    if erros:
        raise Problemas(erros)
    return lista


def le_aurora(arquivo, temas):
    """Lê aurora.yaml, a empresa dos exemplos: gente, origens dos dados e problemas. Sem o arquivo, as listas ficam vazias."""
    dados = le_yaml(arquivo, {}, "deve ter três partes: gente, origens e problemas")
    empresa = {parte: dados.get(parte) or [] for parte in CAMPOS_AURORA}
    erros = [f"{arquivo.name}: '{parte}' deve ser uma lista, com um '- nome:' para cada item." for parte, itens in empresa.items()
             if not isinstance(itens, list) or not all(isinstance(item, dict) for item in itens)]
    if erros:
        raise Problemas(erros)
    vistos, assuntos = set(), todos_os_assuntos(temas)
    erros += [f"{arquivo.name}: a parte '{p}' não existe.{sugestao(p, CAMPOS_AURORA)}" for p in dados if p not in CAMPOS_AURORA]
    for parte, campos in CAMPOS_AURORA.items():
        for item in empresa[parte]:
            onde = f"{arquivo.name}, {parte}, '{item.get('nome')}'"
            confere_campos(item, campos, onde, erros, [c for c in campos if c not in ("quem", "onde")])
            confere_id(item, onde, erros, vistos)
    pessoas = {g["id"] for g in empresa["gente"] if isinstance(g.get("id"), str)}
    for item in empresa["problemas"]:
        onde = f"{arquivo.name}, problemas, '{item.get('nome')}'"
        item["quem"], item["onde"] = lista_de_ids(item, "quem", onde, erros), lista_de_ids(item, "onde", onde, erros)
        erros += [f"{onde}: a pessoa '{q}' não existe.{sugestao(q, pessoas)}" for q in item["quem"] if q not in pessoas]
        erros += [f"{onde}: o assunto '{a}' não existe.{sugestao(a, assuntos)}" for a in item["onde"] if a not in assuntos]
    if erros:
        raise Problemas(erros)
    return empresa


# ---------- posição dos temas no mapa ----------

def altura(tema):
    return CABECALHO + LINHA * len(tema["assuntos"])


def quem_vem_antes(temas):
    """O que fica à esquerda de cada tema: o obrigatório e também o que só ajuda, se não criar uma volta."""
    antes = {t: list(temas[t]["precisa"]) for t in temas}

    def alcanca(de, ate):
        return de == ate or any(alcanca(p, ate) for p in antes[de])

    for t in temas:
        for a in temas[t]["ajuda"]:
            if not alcanca(a, t):
                antes[t].append(a)
    return antes


def escolhe_colunas(antes, sorteio):
    """Coluna de cada tema: à direita do que vem antes, perto do que se liga a ele e sem encher demais nenhuma."""
    depois = {t: [o for o in antes if t in antes[o]] for t in antes}

    @functools.cache
    def cedo(t):
        return max((cedo(p) + 1 for p in antes[t]), default=0)

    limite = max(4, math.isqrt(len(antes)) - 1)
    ultima = max(max(map(cedo, antes)), math.ceil(len(antes) / limite))

    def custo(coluna):
        cheias = [0] * (ultima + 1)
        for c in coluna.values():
            cheias[c] += 1
        return (sum(coluna[t] - coluna[p] for t in antes for p in antes[t])
                + sum(12 * max(0, n - limite) ** 2 for n in cheias))

    melhor = None
    for _ in range(12):
        coluna, mudou = {t: cedo(t) for t in antes}, True
        while mudou:
            mudou = False
            for t in sorteio.sample(list(antes), len(antes)):
                de = max((coluna[p] + 1 for p in antes[t]), default=0)
                ate = min((coluna[o] - 1 for o in depois[t]), default=ultima)
                nova = min(range(de, ate + 1), key=lambda c: (custo(coluna | {t: c}), c))
                if custo(coluna | {t: nova}) < custo(coluna):
                    coluna[t], mudou = nova, True
        if melhor is None or custo(coluna) < custo(melhor):
            melhor = coluna
    usadas = sorted(set(melhor.values()))
    return {t: usadas.index(c) for t, c in melhor.items()}


def distribui(temas):
    """Escolhe o lugar de cada tema e o caminho de cada ligação.

    Devolve ({tema: (x, y)}, {(de, ate): [(x, y), ...]}). Uma ligação que pula colunas ganha um ponto de passagem em
    cada uma delas, num corredor entre os cartões, para nunca correr por trás de um tema que não faz parte dela.
    O sorteio é sempre o mesmo e nenhuma conta usa sum() com decimais (o resultado muda entre versões do Python),
    então o mesmo YAML dá sempre o mesmo mapa.
    """
    sorteio = random.Random(7)
    coluna = escolhe_colunas(quem_vem_antes(temas), sorteio)
    camadas = [[] for _ in range(max(coluna.values()) + 1)]
    for t in temas:
        camadas[coluna[t]].append(t)

    # Cada ligação vira trechos entre colunas vizinhas. Um item é um tema ou um ponto de passagem (de, ate, coluna).
    trechos, passagens = [], {}
    for t in temas:
        for campo, peso in (("precisa", 3), ("ajuda", 1)):
            for p in temas[t][campo]:
                a, b = sorted((p, t), key=coluna.get)
                meio = [(p, t, c) for c in range(coluna[a] + 1, coluna[b])]
                for item in meio:
                    camadas[item[2]].append(item)
                passagens[p, t] = meio if a == p else meio[::-1]
                trechos += [(u, v, peso) for u, v in itertools.pairwise([a, *meio, b])]
    vizinhos = {i: [] for camada in camadas for i in camada}
    for a, b, peso in trechos:
        vizinhos[a].append((b, peso))
        vizinhos[b].append((a, peso))
    camada_de = {i: n for n, camada in enumerate(camadas) for i in camada}
    por_camada = [[(a, b, p) for a, b, p in trechos if camada_de[a] == n] for n in range(len(camadas) - 1)]

    def cruzamentos(lugar, n):
        total = 0
        for (a, b, p), (c, d, q) in itertools.combinations(por_camada[n], 2):
            if (lugar[a] - lugar[c]) * (lugar[b] - lugar[d]) < 0:
                total += p + q
        return total

    def media(item, lugar, lado):
        soma = pesos = 0
        for v, peso in vizinhos[item]:
            if not lado or camada_de[v] - camada_de[item] == lado:
                soma += lugar[v] * peso
                pesos += peso
        return soma / pesos if pesos else lugar[item]

    def ordena():
        """Uma tentativa de ordem em cada coluna: vai e volta aproximando vizinhos, depois troca pares que se cruzam."""
        ordem = [sorteio.sample(c, len(c)) for c in camadas]
        lugar = {i: n for c in ordem for n, i in enumerate(c)}
        for volta in range(10):
            lado = 1 if volta % 2 else -1
            for n in range(len(ordem))[::-lado]:
                ordem[n].sort(key=lambda i: media(i, lugar, lado))
                lugar.update((i, k) for k, i in enumerate(ordem[n]))
        mudou = True
        while mudou:
            mudou = False
            for n, c in enumerate(ordem):
                perto = [m for m in (n - 1, n) if 0 <= m < len(por_camada)]
                for k in range(len(c) - 1):
                    antes = sum(cruzamentos(lugar, m) for m in perto)
                    lugar[c[k]], lugar[c[k + 1]] = k + 1, k
                    if sum(cruzamentos(lugar, m) for m in perto) < antes:
                        c[k], c[k + 1], mudou = c[k + 1], c[k], True
                    else:
                        lugar[c[k]], lugar[c[k + 1]] = k, k + 1
        return sum(cruzamentos(lugar, n) for n in range(len(por_camada))), ordem

    def distancia(a, b):
        cartoes = [i for i in (a, b) if i in temas]
        return sum(altura(temas[i]) for i in cartoes) // 2 + (CORREDOR, CORREDOR + 14, FOLGA)[len(cartoes)]

    def empilha(camada, desejo):
        """Coloca cada item o mais perto possível do desejado, na ordem dada e com a distância mínima entre eles."""
        blocos, recuo = [], 0  # bloco: [soma dos desejos, quantidade, itens]
        recuos = {}
        for n, i in enumerate(camada):
            recuo += distancia(camada[n - 1], i) if n else 0
            recuos[i] = recuo
            blocos.append([desejo[i] - recuo, 1, [i]])
            while len(blocos) > 1 and blocos[-2][0] / blocos[-2][1] > blocos[-1][0] / blocos[-1][1]:
                soma, quantos, itens = blocos.pop()
                blocos[-1][0] += soma
                blocos[-1][1] += quantos
                blocos[-1][2] += itens
        return {i: soma / quantos + recuos[i] for soma, quantos, itens in blocos for i in itens}

    def alturas(ordem):
        y = {}
        for camada in ordem:
            y |= empilha(camada, dict.fromkeys(camada, 0))
        for volta in range(60):
            for camada in ordem if volta % 2 else ordem[::-1]:
                y |= empilha(camada, {i: media(i, y, 0) * ATRACAO for i in camada})
        return {i: round(v) for i, v in y.items()}

    def custo(y):
        """Quanto menor, melhor: linhas retas e mapa baixo."""
        return sum(p * abs(y[a] - y[b]) for a, b, p in trechos) + 12 * (max(y.values()) - min(y.values()))

    tentativas = sorted((ordena() for _ in range(TENTATIVAS)), key=lambda t: t[0])
    y = min((alturas(ordem) for cruz, ordem in tentativas[:8]), key=custo)
    centro = (max(y.values()) + min(y.values())) // 2
    lugar = {t: (coluna[t] * COLUNA, y[t] - centro) for t in temas}
    vias = {par: [(i[2] * COLUNA, y[i] - centro) for i in meio] for par, meio in passagens.items()}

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
    return lugar, vias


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


def confere_aulas_da_aurora(empresa, temas, raiz):
    """A página aurora/ diz que aulas usam cada problema. Então cada aula publicada precisa ter um link para ele."""
    erros, assuntos = [], todos_os_assuntos(temas)
    for p in empresa["problemas"]:
        for a in p["onde"]:
            if not assuntos[a]["pub"]:
                continue
            aula = raiz / assuntos[a]["url"].split("#")[0] / "index.html"
            if not any(link.endswith(f"aurora/#{p['id']}") for link in Html(aula.read_text(encoding="utf-8")).enderecos):
                erros.append(f"aurora.yaml, problemas, '{p['nome']}': a página de '{a}' não tem link para aurora/#{p['id']}. "
                             "Use o problema na aula ou tire o assunto de 'onde'.")
    if erros:
        raise Problemas(erros)


def le_trilhas(arquivo, temas):
    """Lê trilhas.yaml, os caminhos de estudo. Roda depois de liga_paginas, porque uma trilha só leva a páginas publicadas."""
    lista = le_yaml(arquivo, [], "deve ser uma lista, com um '- id:' para cada trilha")
    erros, vistos, alvos = [], set(), {**temas, **todos_os_assuntos(temas)}
    for n, trilha in enumerate(lista, 1):
        if not isinstance(trilha, dict):
            erros.append(f"{arquivo.name}, item {n}: deve ter campos, como id, nome e partes.")
            continue
        onde = f"{arquivo.name}, '{trilha.get('id', f'item {n}')}'"
        confere_campos(trilha, CAMPOS_TRILHA, onde, erros, ("id", "nome", "descricao"))
        confere_id(trilha, onde, erros, vistos)
        trilha["sabe"] = lista_de_ids(trilha, "sabe", onde, erros)
        partes = trilha.get("partes")
        if not isinstance(partes, list) or not partes or not all(isinstance(p, dict) for p in partes):
            erros.append(f"{onde}: 'partes' deve ser uma lista, com nome e aulas em cada item.")
            continue
        antes = set()
        for parte in partes:
            confere_campos(parte, CAMPOS_PARTE, f"{onde}, parte '{parte.get('nome')}'", erros, ("nome",))
            if not isinstance(parte.get("texto", ""), str):
                erros.append(f"{onde}, parte '{parte.get('nome')}': 'texto' deve ser um texto.")
            parte["aulas"] = lista_de_ids(parte, "aulas", onde, erros)
            if not parte["aulas"]:
                erros.append(f"{onde}, parte '{parte.get('nome')}': diga em 'aulas' o que ler.")
        for a in trilha["sabe"] + [a for parte in partes for a in parte["aulas"]]:
            if a not in alvos:
                erros.append(f"{onde}: a aula '{a}' não existe.{sugestao(a, alvos)}")
                continue
            if a in antes:
                erros.append(f"{onde}: a aula '{a}' aparece duas vezes.")
            if not (alvos[a]["hub"] if a in temas else alvos[a]["pub"]):
                erros.append(f"{onde}: a aula '{a}' ainda não tem página.")
            # A visão geral de um tema pode ser lida antes dos pré-requisitos dele. Uma aula, não.
            faltam = [p for p in alvos[a]["precisa"] if p not in antes] if "/" in a and a not in trilha["sabe"] else []
            erros += [f"{onde}: '{a}' precisa de '{p}'. Ponha essa aula antes ou em 'sabe'." for p in faltam]
            antes.add(a)
    if erros:
        raise Problemas(erros)
    return lista


def aulas_da_trilha(trilha, temas):
    """As aulas de uma trilha, em ordem, com o nome e o endereço que aparecem nela."""
    assuntos = todos_os_assuntos(temas)
    return [{"id": a, "nome": f'{temas[a]["nome"]} (visão geral)' if a in temas else assuntos[a]["nome"], "url": (temas.get(a) or assuntos[a])["url"]}
            for parte in trilha["partes"] for a in parte["aulas"]]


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

    tema = temas[tid]
    trilha = []
    if tema.get("hub"):
        trilha.append((tema["url"], f'{tema["nome"]} (visão geral)'))
    vistos_url = {url for url, _ in trilha}
    for a in tema["assuntos"].values():
        url_base = a["url"].split("#")[0]
        if a.get("pub") and url_base not in vistos_url:
            vistos_url.add(url_base)
            trilha.append((url_base, a["nome"]))
    url_atual = (tema["url"] if ids == [tid] else grupo[ids[0]]["url"]).split("#")[0]
    pos = next((n for n, (u, _) in enumerate(trilha) if u == url_atual), None)
    seq_el, topo_seq = [], []
    if pos is not None and len(trilha) > 1:
        if pos > 0:
            u, n = trilha[pos - 1]
            seq_el.append(f'<a class="ant" rel="prev" href="{base}{u}"><span>← Anterior</span><strong>{e(n)}</strong></a>')
            topo_seq.append(f'<a class="nav-topo ant" rel="prev" href="{base}{u}" title="Anterior: {e(n)}" aria-label="Anterior: {e(n)}">← Anterior</a>')
        if pos + 1 < len(trilha):
            u, n = trilha[pos + 1]
            seq_el.append(f'<a class="prox" rel="next" href="{base}{u}"><span>Próximo →</span><strong>{e(n)}</strong></a>')
            topo_seq.append(f'<a class="nav-topo prox" rel="next" href="{base}{u}" title="Próximo: {e(n)}" aria-label="Próximo: {e(n)}">Próximo →</a>')
    seq = f'<nav class="seq" aria-label="Sequência deste tema">{"".join(seq_el)}</nav>' if seq_el else ""

    # Aparece com assets/progresso.js: o botão de aula lida e a próxima da trilha que a pessoa segue.
    leitura = (f'<div class="leitura" data-aulas="{" ".join(ids)}" data-base="{base}" hidden><button type="button" aria-pressed="false">Marcar como lida</button>'
               f'<p class="na-trilha" hidden></p>{NAO_GUARDA}</div>\n{scripts_de_progresso(base)}')

    proximos = [i for i in grupo if i not in ids and set(grupo[i]["precisa"]) & set(ids)]
    depois = f'<div class="depois"><h2>Para onde ir depois</h2><div class="fichas">{"".join(map(elo, proximos))}</div></div>' if proximos else ""

    if ids == [tid]:
        caminho = f"~/conteudos/{tid}"
    else:
        pasta = grupo[ids[0]]["url"].split("#")[0].removeprefix(f"conteudos/{tid}/").strip("/")
        caminho = f'~/conteudos/<a href="{base}conteudos/{tid}/">{tid}</a>/{pasta}'
    nav_topo = f'<nav class="topo-seq" aria-label="Navegação no tema">{"".join(topo_seq)}</nav>' if topo_seq else ""
    topo = (f'<div class="topo"><a class="volta" href="{base}#{ids[0]}">Voltar ao mapa</a>'
            f'<span class="caminho">{caminho}</span>'
            f'<div class="topo-acoes">{nav_topo}<button type="button" class="troca-fundo">Fundo claro</button></div></div>')
    return {"topo": topo, "prerequisitos": bloco, "depois": depois, "seq": f"{leitura}\n{seq}"}


NAO_GUARDA = '<p class="nao-guarda" role="status" hidden>Este navegador não deixa guardar o progresso. A marca some quando você sair da página.</p>'


def scripts_de_progresso(base):
    return f'<script src="{base}assets/trilhas.js" defer></script>\n<script src="{base}assets/progresso.js" defer></script>'


def topo_da_raiz(pasta, base="../"):
    """O topo das páginas que não são de um tema: trilhas/, referencias/, glossario/ e aurora/."""
    return (f'<div class="topo"><a class="volta" href="{base}">Voltar ao mapa</a><span class="caminho">~/{pasta}</span>'
            '<button type="button" class="troca-fundo">Fundo claro</button></div>')


def situacao_da_trilha(trilha, base):
    """O quanto já foi lido e o botão de começar ou continuar, preenchidos por assets/progresso.js."""
    primeira = trilha["aulas"][0]
    return (f'<div class="situacao" hidden><progress aria-label="Aulas lidas"></progress><span class="conta"></span></div>'
            f'<a class="continua" data-base="{base}" data-segue="{trilha["id"]}" href="{base}{primeira["url"]}">Começar: {html.escape(primeira["nome"])}</a>')


def paginas_de_trilhas(trilhas, temas, modelo):
    """A página trilhas/, para escolher, e uma página para cada trilha. Devolve {pasta: texto}."""
    e, assuntos, paginas = html.escape, todos_os_assuntos(temas), {}

    def monta(pasta, base, **trocas):
        texto = modelo.replace("../../assets", f"{base}assets").replace("<!-- topo -->", topo_da_raiz(pasta, base))
        texto = re.sub(r"\{\{(\w+)\}\}", lambda m: trocas[m[1]], texto)
        paginas[pasta] = texto.replace("<!-- prerequisitos -->", "").replace("<!-- depois -->", scripts_de_progresso(base))

    apaga = '<button type="button" class="apaga-progresso" hidden>Apagar meu progresso</button>'
    cartoes = [f'<section class="trilha" data-trilha="{t["id"]}"><h2 id="{t["id"]}"><a href="{t["id"]}/">{e(t["nome"])}</a></h2><p>{e(t["descricao"])}</p>'
               f'<p class="tambem">{len(t["aulas"])} aulas em {len(t["partes"])} partes.</p>{situacao_da_trilha(t, "../")}</section>' for t in trilhas]
    como = ('<h2 id="como-funciona">Como funciona</h2>\n<p>Escolha a trilha mais parecida com você e abra a primeira aula. No fim de cada uma há um botão para marcar como lida '
            'e o link para a próxima da trilha. O que você já leu aparece também no mapa.</p>\n'
            '<p>As marcas ficam guardadas só neste navegador. Em outro aparelho, ou depois de limpar os dados do navegador, a contagem recomeça.</p>')
    monta("trilhas", "../", titulo="Trilhas de estudo", assuntos="\n\n".join([*cartoes, como, apaga]),
          descricao=f"Caminhos curtos pelas {len(assuntos)} aulas do site, para quem não sabe por onde começar.",
          indice="\n".join([f'<li><a href="#{t["id"]}">{e(t["nome"])}</a></li>' for t in trilhas] + ['<li><a href="#como-funciona">Como funciona</a></li>']))

    for t in trilhas:
        aulas, partes = iter(t["aulas"]), []
        for n, parte in enumerate(t["partes"], 1):
            linhas = []
            for _ in parte["aulas"]:
                a = next(aulas)
                tema = temas[a["id"].split("/")[0]]
                desc, de = (tema["desc"], "") if a["id"] in temas else (assuntos[a["id"]]["desc"], f'<span class="dados">{e(tema["nome"])}</span>')
                linhas.append(f'<li><label><input type="checkbox" data-marca="{a["id"]}" data-da="{t["id"]}" aria-label="Já li: {e(a["nome"])}" hidden></label>'
                              f'<div><a data-segue="{t["id"]}" href="../../{a["url"]}">{e(a["nome"])}</a>{de}<p>{e(desc)}</p></div></li>')
            texto = f'<p>{e(parte["texto"])}</p>\n' if parte.get("texto") else ""
            partes.append(f'<h2 id="parte-{n}">{e(parte["nome"])}</h2>\n{texto}<ul class="aulas">{"".join(linhas)}</ul>')
        sabe = ", ".join(f'<a href="../../{assuntos[a]["url"] if a in assuntos else temas[a]["url"]}">{e((assuntos.get(a) or temas[a])["nome"])}</a>' for a in t["sabe"])
        inicio = f'<div class="trilha" data-trilha="{t["id"]}">{situacao_da_trilha(t, "../../")}</div>{NAO_GUARDA}'
        if sabe:
            inicio += f'\n<p class="tambem">Supõe que você já conhece: {sabe}.</p>'
        monta(f'trilhas/{t["id"]}', "../../", titulo=e(t["nome"]), descricao=e(t["descricao"]),
              indice="\n".join(f'<li><a href="#parte-{n}">{e(p["nome"])}</a></li>' for n, p in enumerate(t["partes"], 1)),
              assuntos="\n\n".join([inicio, *partes, '<p class="tambem"><a href="../">Ver as outras trilhas</a></p>']))
    return paginas


def item_de_referencia(r, temas=None, base=""):
    """Uma linha da lista de referências. Com temas, mostra também a que temas ela serve."""
    e = html.escape
    titulo = f"<em>{e(r['titulo'])}</em>" if r["tipo"] == "Livro" else e(r["titulo"])
    if r.get("link"):
        titulo = f'<a href="{e(r["link"])}">{titulo}</a>'
    autor = f', {e(str(r["autor"]))}' if r.get("autor") else ""
    dados = [r["nivel"].capitalize(), "em português" if r.get("idioma") == "pt" else "em inglês"] + ["grátis"] * bool(r.get("gratis"))
    extras = "".join(f' <a href="{e(u)}">{e(t)}</a>.' for t, u in r["tambem"].items())
    serve = f' Serve para {", ".join(f"""<a href="{base}{temas[t]["url"]}">{e(temas[t]["nome"])}</a>""" for t in r["temas"])}.' if temas else ""
    return (f'<li><span class="tp">{e(r["tipo"])}</span>{titulo}{autor}. {e(r["nota"])}{extras}'
            f'<span class="dados">{", ".join(dados)}.{serve}</span></li>')


def pagina_de_referencias(referencias, temas, modelo):
    """A página referencias/: primeiro o essencial, depois cada tipo, do introdutório ao avançado."""
    grupos = {"Por onde começar": [r for r in referencias if r.get("essencial")]}
    for r in referencias:
        if not r.get("essencial"):
            grupos.setdefault(SECOES[r["tipo"]], []).append(r)
    partes, indice = [], []
    for n, (nome, itens) in enumerate(grupos.items()):
        if not itens:
            continue
        ancora = f"parte-{n + 1}"
        indice.append(f'<li><a href="#{ancora}">{nome}</a></li>')
        partes.append(f'<h2 id="{ancora}">{nome}</h2>')
        if n == 0:
            partes.append("<p>Se for ler e assistir a pouca coisa, comece por estes, nesta ordem.</p>")
            partes.append(f'<ol class="rec">{"".join(item_de_referencia(r, temas, "../") for r in itens)}</ol>')
            continue
        for nivel in NIVEIS:
            do_nivel = [r for r in itens if r["nivel"] == nivel]
            if do_nivel:
                partes.append(f'<h3>{nivel.capitalize()}</h3>\n<ul class="rec">{"".join(item_de_referencia(r, temas, "../") for r in do_nivel)}</ul>')
    trocas = {"titulo": "Livros, cursos e vídeos", "indice": "\n".join(indice), "assuntos": "\n\n".join(partes),
              "descricao": "O que recomendamos para estudar engenharia de dados, do introdutório ao avançado. São também as fontes que usamos para escrever este site."}
    texto = re.sub(r"\{\{(\w+)\}\}", lambda m: trocas[m[1]], modelo.replace("../../assets", "../assets").replace("<!-- topo -->", topo_da_raiz("referencias")))
    return texto.replace("<!-- prerequisitos -->", "").replace("<!-- depois -->", "")


def chave_alfabetica(texto):
    sem_acento = "".join(ch for ch in unicodedata.normalize("NFD", texto) if unicodedata.category(ch) != "Mn")
    return sem_acento.casefold()


def pagina_de_glossario(glossario, temas, modelo):
    """A página glossario/: dicionário em ordem alfabética, com resumo e links para as aulas."""
    e, assuntos = html.escape, todos_os_assuntos(temas)
    grupos = {}
    for g in sorted(glossario, key=lambda item: chave_alfabetica(item["termo"])):
        letra = chave_alfabetica(g["termo"])[0].upper()
        grupos.setdefault(letra, []).append(g)

    def link_alvo(alvo):
        if "/" in alvo:
            tid = alvo.split("/")[0]
            a = assuntos[alvo]
            selo = "" if a["pub"] else ' <span class="soon">em breve</span>'
            return f'<a href="../{a["url"]}">{e(temas[tid]["nome"])} · {e(a["nome"])}</a>{selo}'
        t = temas[alvo]
        selo = "" if t["pub"] else ' <span class="soon">em breve</span>'
        return f'<a href="../{t["url"]}">{e(t["nome"])}</a>{selo}'

    partes, indice = [], []
    for letra, itens in grupos.items():
        ancora = f"letra-{letra.lower()}"
        indice.append(f'<li><a href="#{ancora}">{letra}</a></li>')
        linhas = []
        for g in itens:
            nome = f' <span class="exp">({e(g["nome"])})</span>' if g.get("nome") else ""
            onde = ", ".join(link_alvo(a) for a in g["onde"])
            linhas.append(
                f'<li id="{e(g["id"])}"><span class="tp">{e(g["categoria"])}</span>'
                f'<strong>{e(g["termo"])}</strong>{nome}. {e(g["resumo"])}'
                f'<span class="dados">Aprofunde em: {onde}.</span></li>'
            )
        partes.append(f'<h2 id="{ancora}">{letra}</h2>\n<ul class="rec glossario">{"".join(linhas)}</ul>')

    trocas = {"titulo": "Glossário", "indice": "\n".join(indice), "assuntos": "\n\n".join(partes),
              "descricao": "Dicionário curto dos termos, siglas e papéis que aparecem nas páginas do site, sempre com o link para onde cada assunto é aprofundado."}
    texto = re.sub(r"\{\{(\w+)\}\}", lambda m: trocas[m[1]], modelo.replace("../../assets", "../assets").replace("<!-- topo -->", topo_da_raiz("glossario")))
    return texto.replace("<!-- prerequisitos -->", "").replace("<!-- depois -->", "")


def pagina_da_aurora(empresa, temas, modelo, pasta):
    """A página aurora/: a empresa dos exemplos, com links para as aulas e a explicação do banco que está na pasta."""
    e, assuntos = html.escape, todos_os_assuntos(temas)
    nomes = {g["id"]: g["nome"] for g in empresa["gente"]}

    def problema(p):
        aulas = {pub: ", ".join(f'<a href="../{assuntos[a]["url"]}">{e(assuntos[a]["nome"])}</a>' for a in p["onde"] if assuntos[a]["pub"] is pub)
                 for pub in (True, False)}
        com = " e ".join(f'<a href="#{q}">{e(nomes[q])}</a>' for q in p["quem"])
        dados = [f"Com {com}."] * bool(com) + [f"{titulo}: {aulas[pub]}." for titulo, pub in (("Nas aulas", True), ("Em breve", False)) if aulas[pub]]
        return f'<li id="{e(p["id"])}"><h3>{e(p["nome"])}</h3>{e(p["texto"])}<span class="dados">{" ".join(dados)}</span></li>'

    def tamanho(nome):
        return f"{(pasta / nome).stat().st_size / 1e6:.1f} MB".replace(".", ",")

    banco = sqlite3.connect(pasta / "aurora.db")
    tabelas = []
    for tabela, (explicacao, colunas) in aurora.dicionario().items():
        linhas = f'{banco.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]:_}'.replace("_", ".")
        tabelas.append(f'<details id="{tabela}"><summary><code>{tabela}</code> {e(explicacao)} <span class="dados">{linhas} linhas</span></summary>'
                       f'<table><tr><th>Coluna</th><th>O que guarda</th></tr>'
                       + "".join(f"<tr><td><code>{c}</code></td><td>{e(texto)}</td></tr>" for c, texto in colunas.items()) + "</table></details>")
    banco.close()
    trocas = {"gente": "\n".join(f'<div id="{e(g["id"])}"><b>{e(g["nome"])}</b>{e(g["papel"])}. {e(g["texto"])}</div>' for g in empresa["gente"]),
              "origens": "\n".join("<tr>" + "".join(f"<td>{e(o[c])}</td>" for c in CAMPOS_AURORA["origens"]) + "</tr>" for o in empresa["origens"]),
              "problemas": "\n".join(map(problema, empresa["problemas"])), "tabelas": "\n".join(tabelas),
              "tamanho_do_banco": tamanho("aurora.db"), "tamanho_do_zip": tamanho("aurora-csv.zip")}
    return re.sub(r"\{\{(\w+)\}\}", lambda m: trocas[m[1]], modelo.replace("<!-- topo -->", topo_da_raiz("aurora")))


def pagina_em_breve(tema, temas, modelo, referencias=()):
    """Página automática de um tema que ainda não tem conteudos/<tema>/index.html."""
    e, base, assuntos = html.escape, "../../", todos_os_assuntos(temas)
    partes, indice = [], []
    for aid, a in tema["assuntos"].items():
        curto = aid.split("/")[1]
        indice.append(f'<li><a href="#{curto}">{e(a["nome"])}</a></li>')
        antes = ", ".join(f'<a href="{base}{assuntos[p]["url"]}">{e(assuntos[p]["nome"])}</a>' for p in a["precisa"])
        fim = f'<a href="{base}{a["url"]}">Abrir a página</a>' if a["pub"] else "Texto completo em breve."
        partes.append(f'<h2 id="{curto}">{e(a["nome"])}</h2>\n<p>{e(a["desc"])}</p>\n<p class="tambem">{f"Antes, veja: {antes}. " if antes else ""}{fim}</p>')
    estudar = sorted((r for r in referencias if tema["id"] in r["temas"]), key=lambda r: NIVEIS.index(r["nivel"]))
    if estudar:
        indice.append('<li><a href="#onde-estudar">Onde estudar</a></li>')
        partes.append(f'<h2 id="onde-estudar">Onde estudar</h2>\n<ul class="rec">{"".join(map(item_de_referencia, estudar))}</ul>\n'
                      f'<p class="tambem"><a href="{base}referencias/">Ver todos os livros, cursos e vídeos</a></p>')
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


def cabe_no_celular(linhas):
    """Diz se a tabela cabe em 360 px (324, sem as margens da página) com letra de 15 px, sem rolar para o lado.

    Cada letra ocupa perto de 8,3 px, e cada coluna, mais 13 px de margem e borda. Conta a maior palavra, porque o nome de
    uma linha e o de uma coluna podem quebrar. Uma célula com mais de 24 letras já é frase, e conta inteira: em coluna
    estreita ela viraria uma tira, e o cartão se lê melhor.
    """
    def letras(celula):  # a letra de código é mais larga e tem margem
        texto = html.unescape(re.sub(r"<[^>]+>", "", celula)).strip()
        return (len(texto) if len(texto) > 24 else max(map(len, re.split(r"[ \n]+", texto)))) + (2 if "<code" in celula else 0)
    titulos = [max(map(letras, re.split(r"\s+(?![^<]*>)|<br>", c))) for c in re.findall(r"<th[^>]*>(.*?)</th>", linhas[0], re.S)]
    celulas = [[letras(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, re.S)] for linha in linhas[1:]]
    return 8.3 * sum(max(coluna) for coluna in zip(titulos, *celulas)) + 13 * len(titulos) <= 324


def rotula_tabela(tabela):
    """Escreve em cada célula o nome da coluna. No celular, cada linha vira um cartão, e o CSS mostra esse nome antes do valor.

    Fica como está a tabela de duas colunas e a que tem células juntas ou linhas de outro tamanho. A de colunas curtas, como
    as de números, cabe numa tela de 360 px com letra e margem um pouco menores: continua tabela, com a classe curta.
    """
    linhas = re.findall(r"<tr.*?</tr>", tabela, re.S)
    if not linhas or "<td" in linhas[0] or "span=" in tabela:
        return tabela
    celulas = re.findall(r"<th[^>]*>(.*?)</th>", linhas[0], re.S)
    colunas = [" ".join(re.sub(r"<small>.*?</small>|<[^>]+>", " ", c, flags=re.S).split()).rstrip("?").replace('"', "&quot;") for c in celulas]
    if len(colunas) < 3 or any(len(re.findall(r"<td\b", linha)) != len(colunas) for linha in linhas[1:]):
        return tabela
    if cabe_no_celular(linhas):
        return tabela.replace("<table>", '<table class="curta">', 1)
    nome = itertools.cycle(colunas)
    return re.sub(r"<td\b", lambda _: f'<td data-coluna="{next(nome)}"', tabela).replace("<table>", '<table class="empilha">', 1)


def prepara_celular(site):
    """Tabelas largas ganham rótulos, e o índice do lado, que não cabe em tela estreita, ganha uma cópia recolhida antes da primeira seção."""
    for pagina in site.rglob("*.html"):
        texto = pagina.read_text(encoding="utf-8")
        texto = re.sub(r"<script\b.*?</script>|<table>.*?</table>", lambda m: m[0] if m[0].startswith("<script") else rotula_tabela(m[0]), texto, flags=re.S)
        lado = re.search(r"<aside>.*?(<ol>.*?</ol>)\s*</aside>", texto, re.S)
        if lado and (secao := texto.find("<h2", lado.end())) > 0:
            texto = f'{texto[:secao]}<details class="indice"><summary>Nesta página</summary>{lado[1]}</details>\n{texto[secao:]}'
        pagina.write_text(texto, encoding="utf-8", newline="\n")


def marca_versoes(site):
    """Põe ?v=<versão> nos arquivos de assets/ que as páginas usam. Sem isso, o navegador mistura página nova com CSS antigo."""
    versao = functools.cache(lambda nome: hashlib.sha256((site / "assets" / nome).read_bytes()).hexdigest()[:8])

    def troca(m):
        return f"{m[0]}?v={versao(m[1])}" if (site / "assets" / m[1]).is_file() else m[0]

    for pagina in site.rglob("*.html"):
        texto = pagina.read_text(encoding="utf-8")
        pagina.write_text(re.sub(r'(?:href|src)="(?:\.\./)*assets/([^"?#]+)(?=")', troca, texto), encoding="utf-8", newline="\n")


def constroi(raiz=RAIZ, destino=None):
    destino = destino or raiz / "_site"
    conteudos = raiz / "conteudos"
    temas = le_temas(raiz / "temas")
    referencias = le_referencias(raiz / "referencias.yaml", temas)
    glossario = le_glossario(raiz / "glossario.yaml", temas)
    empresa = le_aurora(raiz / "aurora.yaml", temas)
    lugar, vias = distribui(temas)
    donos = liga_paginas(temas, conteudos)
    confere_aulas_da_aurora(empresa, temas, raiz)
    trilhas = le_trilhas(raiz / "trilhas.yaml", temas)
    for t in trilhas:
        t["aulas"] = aulas_da_trilha(t, temas)

    novo = destino.with_name(destino.name + ".novo")
    shutil.rmtree(novo, ignore_errors=True)
    novo.mkdir(parents=True)
    shutil.copytree(raiz / "assets", novo / "assets")
    shutil.copytree(conteudos, novo / "conteudos")

    dados = [{"id": t["id"], "nome": t["nome"], "desc": t["desc"], "x": lugar[t["id"]][0], "y": lugar[t["id"]][1],
              "central": t["central"], "pub": t["pub"], "url": t["url"], "precisa": t["precisa"], "ajuda": t["ajuda"],
              "vias": {p: vias[p, t["id"]] for p in t["precisa"] + t["ajuda"] if vias[p, t["id"]]},
              "assuntos": [{k: a[k] for k in ("id", "nome", "desc", "precisa", "pub", "url")} for a in t["assuntos"].values()]}
             for t in temas.values()]
    (novo / "assets" / "temas.js").write_text(
        "// Gerado por ferramentas/construir.py a partir de temas/*.yaml. Não edite.\nconst TEMAS = "
        + json.dumps(dados, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8", newline="\n")

    (novo / "assets" / "trilhas.js").write_text(
        "// Gerado por ferramentas/construir.py a partir de trilhas.yaml. Não edite.\nconst TRILHAS = "
        + json.dumps([{k: t[k] for k in ("id", "nome", "aulas")} for t in trilhas], ensure_ascii=False, indent=1) + ";\n", encoding="utf-8", newline="\n")

    lista = "".join(f'<li><a href="{t["url"]}">{html.escape(t["nome"])}</a>: {html.escape(t["desc"])}</li>' for t in temas.values())
    inicio = (raiz / "index.html").read_text(encoding="utf-8")
    (novo / "index.html").write_text(inicio.replace("<!-- lista-de-temas -->", lista), encoding="utf-8", newline="\n")

    modelo = (raiz / "ferramentas" / "modelo-tema.html").read_text(encoding="utf-8")
    for pasta, texto in paginas_de_trilhas(trilhas, temas, modelo).items():
        (novo / pasta).mkdir()
        (novo / pasta / "index.html").write_text(texto, encoding="utf-8", newline="\n")
    (novo / "referencias").mkdir()
    (novo / "referencias" / "index.html").write_text(pagina_de_referencias(referencias, temas, modelo), encoding="utf-8", newline="\n")
    (novo / "glossario").mkdir()
    (novo / "glossario" / "index.html").write_text(pagina_de_glossario(glossario, temas, modelo), encoding="utf-8", newline="\n")
    (novo / "aurora").mkdir()
    for nome, conteudo in aurora.arquivos().items():
        (novo / "aurora" / nome).write_bytes(conteudo)
    modelo_da_aurora = (raiz / "ferramentas" / "modelo-aurora.html").read_text(encoding="utf-8")
    (novo / "aurora" / "index.html").write_text(pagina_da_aurora(empresa, temas, modelo_da_aurora, novo / "aurora"), encoding="utf-8", newline="\n")
    prontas = [(arquivo.relative_to(raiz), arquivo.read_text(encoding="utf-8"), ids) for arquivo, ids in donos.items()]
    prontas += [(Path("conteudos", t["id"], "index.html"), pagina_em_breve(t, temas, modelo, referencias), [t["id"]])
                for t in temas.values() if not t["hub"]]
    for caminho, texto, ids in prontas:
        partes = blocos(ids, temas, "../" * (len(caminho.parts) - 1))
        seq = partes.pop("seq")
        if (raiz / caminho).exists():  # a página automática de um tema sem texto não tem o que marcar como lido
            if "<!-- sequencia -->" in texto:
                texto = texto.replace("<!-- sequencia -->", seq)
            elif m := re.search(r'<h2\s+id="(?:alem|fontes)">', texto):
                texto = texto[:m.start()] + seq + "\n\n" + texto[m.start():]
            else:
                partes["depois"] = "\n".join(filter(None, [seq, partes["depois"]]))
        for marca, bloco in partes.items():
            texto = texto.replace(f"<!-- {marca} -->", bloco)
        (novo / caminho).parent.mkdir(parents=True, exist_ok=True)
        (novo / caminho).write_text(texto, encoding="utf-8", newline="\n")

    try:
        confere_enderecos(novo)
        prepara_celular(novo)
        marca_versoes(novo)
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
