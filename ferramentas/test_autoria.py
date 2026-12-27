import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import autoria

PASTA = Path(__file__).resolve().parent
EU = ("Hugo Antunes", "eu@exemplo.com")


class Autoria(unittest.TestCase):
    def test_commit_do_dono_passa(self):
        self.assertEqual(autoria.problemas(*EU, *EU, "feat: cria a aula de índices\n\nO site é gerado de novo."), [])
        self.assertEqual(autoria.problemas(*EU, "GitHub", "noreply@github.com", "fix: importa AGENTS.md em CLAUDE.md"), [])

    def test_outra_pessoa_ou_ferramenta_e_recusada(self):
        ia = ("Claude", "noreply@anthropic.com")
        self.assertIn("o autor é", autoria.problemas(*ia, *EU, "feat: x")[0])
        self.assertIn("quem gravou", autoria.problemas(*EU, *ia, "feat: x")[0])
        self.assertEqual(len(autoria.problemas("Hugo Antunes", "noreply@anthropic.com", *EU, "feat: x")), 1)

    def test_mensagem_com_coautoria_ou_mencao_e_recusada(self):
        for texto in ("Co-Authored-By: Fulano <f@exemplo.com>", "Claude-Session: https://exemplo", "Generated with uma ferramenta",
                      "revisado pelo Codex", "sugestão do Gemini", "Gerado com ChatGPT"):
            self.assertEqual(len(autoria.problemas(*EU, *EU, f"feat: x\n\n{texto}")), 1, texto)

    def test_o_gancho_impede_o_commit_e_o_intervalo_acha_o_que_passou(self):
        with tempfile.TemporaryDirectory() as pasta:
            limpo = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            limpo |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

            def roda(*partes):
                return subprocess.run(partes, cwd=pasta, env=limpo, capture_output=True, text=True, encoding="utf-8")

            def commit(nome, mensagem, *extra):
                return roda("git", "-c", f"user.name={nome}", "-c", "user.email=eu@exemplo.com", "commit", "--allow-empty", "-m", mensagem, *extra)

            roda("git", "init", "-q")
            (Path(pasta) / "ferramentas").mkdir()
            (Path(pasta) / "ferramentas" / "autoria.py").write_bytes((PASTA / "autoria.py").read_bytes())
            roda("git", "config", "core.hooksPath", str(PASTA.parent / ".githooks"))
            self.assertEqual(commit("Hugo Antunes", "feat: certo").returncode, 0)
            self.assertNotEqual(commit("Claude", "feat: x").returncode, 0)
            self.assertNotEqual(commit("Hugo Antunes", "feat: x\n\nCo-Authored-By: Y <y@exemplo.com>").returncode, 0)
            self.assertEqual(roda("git", "rev-list", "--count", "HEAD").stdout.strip(), "1")

            confere = (sys.executable, "ferramentas/autoria.py", "HEAD")
            self.assertEqual(roda(*confere).returncode, 0)
            commit("Claude", "feat: x", "--no-verify")
            self.assertIn("o autor é 'Claude", roda(*confere).stderr)


if __name__ == "__main__":
    unittest.main()
