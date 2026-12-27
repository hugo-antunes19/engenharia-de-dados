"""Confere se todo commit é do dono do site, sem coautoria nem menção a IA. A regra está no AGENTS.md.

    python ferramentas/autoria.py origin/main..HEAD      confere commits que já existem
    python ferramentas/autoria.py --mensagem <arquivo>   confere o commit que está sendo feito (.githooks/commit-msg)
"""
import re
import subprocess
import sys

AUTORES = {"Hugo Antunes", "hugo-antunes19"}
QUEM_GRAVA = AUTORES | {"GitHub"}  # o GitHub grava o commit quando o merge é feito no site
PROIBIDO = re.compile(r"co-?authored-by|coautor|claude|anthropic|codex|openai|chatgpt|gemini|copilot|generated (?:with|by)|gerado (?:com|por)", re.I)
ARQUIVOS = re.compile(r"\b(?:CLAUDE|GEMINI)\.md\b")  # nomes de arquivos do projeto, que uma mensagem pode citar


def git(*partes):
    return subprocess.run(["git", *partes], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def problemas(autor, email_autor, quem_grava, email_grava, mensagem):
    """Lista o que está errado num commit. Vazia quando está tudo certo."""
    erros = []
    if autor not in AUTORES or PROIBIDO.search(email_autor):
        erros.append(f"o autor é '{autor} <{email_autor}>', e deveria ser Hugo Antunes")
    if quem_grava not in QUEM_GRAVA or PROIBIDO.search(email_grava):
        erros.append(f"quem gravou o commit foi '{quem_grava} <{email_grava}>', e deveria ser Hugo Antunes")
    achado = PROIBIDO.search(ARQUIVOS.sub("", mensagem))
    if achado:
        erros.append(f"a mensagem contém '{achado[0]}'")
    return erros


def confere_intervalo(intervalo):
    erros = []
    for commit in git("rev-list", intervalo).split():
        campos = git("show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", commit).split("\0", 4)
        erros += [f"{commit[:7]}: {e}." for e in problemas(*campos)]
    return erros


def confere_mensagem(arquivo):
    pessoas = [re.match(r"(.*) <(.*)> \d+ ", git("var", v)).groups() for v in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT")]
    with open(arquivo, encoding="utf-8") as f:
        texto = "".join(linha for linha in f if not linha.startswith("#"))
    return [f"{e}." for e in problemas(*pessoas[0], *pessoas[1], texto)]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--mensagem":
        erros = confere_mensagem(sys.argv[2])
    elif len(sys.argv) == 2:
        erros = confere_intervalo(sys.argv[1])
    else:
        sys.exit(__doc__)
    if erros:
        sys.exit("Commit fora da regra de autoria (veja 'Autoria' no AGENTS.md):\n" + "\n".join(f"- {e}" for e in erros))
