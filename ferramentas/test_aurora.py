"""Testes do banco de dados da Aurora, a empresa dos exemplos: python -m unittest discover ferramentas"""
import datetime
import hashlib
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
AULA = "conteudos/{}/index.html".format
PAPEL, MATURIDADE, ETL, STREAMING = (AULA(f"ciclo-de-vida/{aula}") for aula in ("papel", "maturidade", "etl-e-elt", "batch-e-streaming"))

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
    (AULA("armazenamento"), "nota de R$ {}", "SELECT valor FROM erp_notas_fiscais WHERE nota_id = 51342"),
    (AULA("armazenamento"), "num total de R$ {}", "SELECT total FROM loja_pedidos WHERE numero = 'W2320'"),
    (AULA("armazenamento"), "18 caixas a mais, R$ {}", "SELECT 18 * preco_unitario FROM erp_itens_pedido WHERE nota_id = 51342 AND produto_id = 117"),
    (AULA("armazenamento/disco-e-memoria"), "tem {} linhas para cada nota", "SELECT round(1.0 * (SELECT count(*) FROM erp_itens_pedido) / count(*), 2) FROM erp_notas_fiscais"),
    (AULA("armazenamento/disco-e-memoria"), "São {} páginas de 4.096 bytes", "SELECT page_count FROM pragma_page_count"),
    (AULA("armazenamento/disco-e-memoria"), "o resultado é {} bytes", "SELECT page_count * page_size FROM pragma_page_count, pragma_page_size"),
    (AULA("armazenamento/linha-e-coluna"), "tem {} linhas e 6 colunas", "SELECT count(*) FROM erp_itens_pedido"),
    (AULA("armazenamento/linha-e-coluna"), "-- {}", "SELECT CAST(sum(quantidade) AS TEXT) FROM erp_itens_pedido"),
    (AULA("armazenamento/linha-e-coluna"), "só existem {} quantidades diferentes", "SELECT count(DISTINCT quantidade) FROM erp_itens_pedido"),
    (AULA("armazenamento/formatos-de-arquivo"), "{} dos 120 clientes", "SELECT count(*) FROM erp_clientes WHERE cnpj LIKE '0%'"),
    (AULA("armazenamento/formatos-de-arquivo"), "no lugar de {}", "SELECT count(*) FROM erp_notas_fiscais"),
    (AULA("armazenamento/compressao"), "tem {} leituras de dois caminhões", "SELECT count(*) FROM caminhao_leituras"),
    (AULA("armazenamento/compressao"), "C1 × {} e C2", "SELECT count(*) FROM caminhao_leituras WHERE caminhao = 'C1'"),
    (AULA("armazenamento/compressao"), "e C2 × {}", "SELECT count(*) FROM caminhao_leituras WHERE caminhao = 'C2'"),
    (AULA("armazenamento/compressao"), "{} temperaturas diferentes", "SELECT count(DISTINCT temperatura) FROM caminhao_leituras"),
    (AULA("armazenamento/compressao"), "{} trazem -999", "SELECT count(*) FROM caminhao_leituras WHERE temperatura = -999"),
    (AULA("armazenamento/particoes-e-ordenacao"), "as mesmas {} notas", f"SELECT count(*) FROM erp_notas_fiscais WHERE emitida_em {MARCO}"),
    (AULA("armazenamento/particoes-e-ordenacao"), "devolvem R$ {}", f"SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE emitida_em {MARCO}"),
    (AULA("armazenamento/particoes-e-ordenacao"), "Gravamos os {} pedidos", "SELECT count(*) FROM erp_pedidos"),
    (AULA("armazenamento/particoes-e-ordenacao"), "Só {} das 2.900 notas passam de R$ 4.000", "SELECT count(*) FROM erp_notas_fiscais WHERE valor > 4000"),
    (AULA("armazenamento/quente-e-frio"), "as {} devoluções", "SELECT count(*) FROM devolucoes"),
    (AULA("armazenamento/quente-e-frio"), "em até {} dias depois da nota", "SELECT CAST(max(julianday(devolvida_em) - julianday(emitida_em)) AS INTEGER) FROM devolucoes JOIN erp_notas_fiscais USING (nota_id)"),
    (AULA("armazenamento/escolha-do-armazenamento"), "tem as {} notas", "SELECT count(*) FROM erp_notas_fiscais"),
    (AULA("ciclo-de-vida"), "num pedido de R$ {}", "SELECT total FROM loja_pedidos WHERE numero = 'W2038'"),
    (AULA("ciclo-de-vida"), "A nota sai com R$ {}", "SELECT valor FROM erp_notas_fiscais WHERE nota_id = 50172"),
    (AULA("ciclo-de-vida"), "Voltam 27 caixas, no valor de R$ {}", "SELECT valor FROM devolucoes WHERE nota_id = 50172"),
    (AULA("ciclo-de-vida/batch-e-streaming"), "Plataforma {} leituras no mesmo minuto", "SELECT count(*) FROM caminhao_leituras WHERE caminhao = 'C2' AND recebida_em LIKE '2025-11-13 14:38%'"),
    (AULA("ciclo-de-vida/big-data"), "em 3 das {} leituras", "SELECT count(*) FROM caminhao_leituras WHERE caminhao = 'C1'"),
    (AULA("ciclo-de-vida/big-data"), "caminhão C1 dá −{} °C", "SELECT -round(avg(temperatura), 2) FROM caminhao_leituras WHERE caminhao = 'C1'"),
    (AULA("ciclo-de-vida/big-data"), "a média sobe para {} °C", "SELECT round(avg(temperatura), 2) FROM caminhao_leituras WHERE caminhao = 'C1' AND temperatura > -999"),
    (AULA("ciclo-de-vida/etl-e-elt"), "Dos {} pedidos, 124 mudam de dia", "SELECT count(*) FROM loja_pedidos"),
    (AULA("ciclo-de-vida/etl-e-elt"), "Dos 686 pedidos, {} mudam de dia", "SELECT count(*) FROM loja_pedidos WHERE date(criado_em) <> date(criado_em, '-3 hours')"),
    (AULA("ciclo-de-vida/etl-e-elt"), "dos dois lados: são {}, entre eles", "SELECT count(*) FROM loja_pedidos WHERE strftime('%Y-%m', criado_em) <> strftime('%Y-%m', criado_em, '-3 hours')"),
    (AULA("ciclo-de-vida/etl-e-elt"), "os {} pedidos de setembro a dezembro", "SELECT count(*) FROM loja_pedidos WHERE metadata LIKE '%aparelho%'"),
    (AULA("ciclo-de-vida/maturidade"), "Foram {} falhas", "SELECT count(*) FROM cargas WHERE situacao = 'falhou'"),
    (AULA("ciclo-de-vida/maturidade"), "Em {} delas", "SELECT count(*) FROM cargas WHERE situacao = 'falhou' AND percebida_por <> 'Nelson'"),
    (AULA("ciclo-de-vida/maturidade"), "a média geral: {} horas", "SELECT replace(round(avg(julianday(percebida_em) - julianday(comecou_em)) * 24, 1), '.', ',') FROM cargas WHERE situacao = 'falhou'"),
    (PAPEL, "A diferença é de R$ {}", f"SELECT round(comercial - financeiro, 2) FROM ({aurora.CONTA}) WHERE mes = '2025-03'"),
    (PAPEL, "R$ {} vêm de pedidos cuja nota saiu em outro mês", f"SELECT round(nota_depois - nota_de_antes, 2) FROM ({aurora.CONTA}) WHERE mes = '2025-03'"),
    (PAPEL, "R$ {} são devoluções", f"SELECT devolucoes FROM ({aurora.CONTA}) WHERE mes = '2025-03'"),
    (AULA("arquitetura"), "São R$ {} sem resposta", "SELECT round(sum(p.valor), 2) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.representante_id <> c.representante_id AND p.situacao = 'faturado'"),
    (AULA("arquitetura"), "Ivone Prado {} R$ 220.541,54", "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.representante_id <> c.representante_id AND p.situacao = 'faturado' AND c.representante_id = 21"),
    (AULA("arquitetura/diagnostico"), "Divida os R$ {} em causas", f"SELECT round(comercial - financeiro, 2) FROM ({aurora.CONTA}) WHERE mes = '2025-06'"),
    (AULA("arquitetura/diagnostico"), "Nota emitida só em julho − R$ {}", f"SELECT nota_depois FROM ({aurora.CONTA}) WHERE mes = '2025-06'"),
    (AULA("arquitetura/diagnostico"), "Pedido de maio com nota em junho + R$ {}", f"SELECT nota_de_antes FROM ({aurora.CONTA}) WHERE mes = '2025-06'"),
    (AULA("arquitetura/diagnostico"), "Devoluções de junho − R$ {}", f"SELECT devolucoes FROM ({aurora.CONTA}) WHERE mes = '2025-06'"),
    (AULA("arquitetura/diagnostico"), "responde por R$ {}", "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-06%' AND motivo = 'pedido errado'"),
    (AULA("sql"), 'Faturados de março {} linhas', "SELECT count(*) FROM erp_pedidos WHERE situacao = 'faturado' AND feito_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("sql"), 'Santa Lívia {} 72.860,62', "SELECT round(sum(valor), 2) FROM erp_pedidos JOIN erp_clientes USING (cliente_id) WHERE situacao = 'faturado' AND cidade = 'Santa Lívia' AND feito_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("sql"), 'Total 187.946,16 {}', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("sql"), 'São {} linhas para 2.822 pedidos', 'SELECT count(*) FROM erp_pedidos LEFT JOIN erp_notas_fiscais USING (pedido_id)'),
    (AULA("sql/juncoes"), 'somaram R$ {}', "SELECT round(sum(valor), 2) FROM erp_pedidos WHERE situacao = 'faturado'"),
    (AULA("sql/juncoes"), 'a soma virou R$ {}', "SELECT round(sum(p.valor), 2) FROM erp_pedidos p JOIN erp_itens_pedido USING (pedido_id) WHERE situacao = 'faturado'"),
    (AULA("sql/juncoes"), 'São R$ {} em pedidos', 'SELECT round(sum(total), 2) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("sql/juncoes"), 'total mostrado é R$ {}', 'SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) JOIN erp_itens_pedido i ON i.pedido_id = n.pedido_id AND i.nota_id = n.nota_id'),
    (AULA("sql/agregacoes"), 'obtém {} clientes', "SELECT sum(n) FROM (SELECT count(DISTINCT cliente_id) AS n FROM erp_pedidos WHERE situacao = 'faturado' GROUP BY substr(feito_em, 1, 7))"),
    (AULA("sql/agregacoes"), 'a região emitiu {} notas', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'emitida'"),
    (AULA("sql/agregacoes"), 'Subtotal Congelados NULL {}', "SELECT sum(quantidade * preco_unitario) FROM erp_itens_pedido JOIN erp_pedidos USING (pedido_id) JOIN erp_produtos USING (produto_id) WHERE situacao = 'faturado' AND categoria = 'Congelados'"),
    (AULA("sql/funcoes-de-janela"), 'suco de uva (R$ {})', "SELECT round(sum(quantidade * preco_unitario), 2) FROM erp_itens_pedido JOIN erp_pedidos USING (pedido_id) JOIN erp_produtos USING (produto_id) WHERE situacao = 'faturado' AND nome LIKE 'Suco de uva%'"),
    (AULA("sql/funcoes-de-janela"), 'digitadas em dobro, com R$ {}', 'SELECT round(sum(valor), 2) FROM (SELECT valor, row_number() OVER (PARTITION BY pedido_loja ORDER BY pedido_id) AS n FROM erp_pedidos WHERE pedido_loja IS NOT NULL) WHERE n > 1'),
    (AULA("sql/funcoes-de-janela"), 'em 28 de abril, com R$ {}', "WITH dia AS (SELECT feito_em, sum(valor) AS v FROM erp_pedidos WHERE situacao = 'faturado' GROUP BY 1) SELECT round(sum(v), 2) FROM dia WHERE feito_em BETWEEN date('2025-04-28', '-6 days') AND '2025-04-28'"),
    (AULA("sql/ctes"), '(R$ {} contra R$ 188', "SELECT round(sum(valor), 2) FROM erp_pedidos WHERE situacao = 'faturado' AND feito_em LIKE '2025-11%'"),
    (AULA("sql/ctes"), 'o 10170, de R$ {}', 'SELECT valor FROM erp_pedidos WHERE pedido_id = 10170'),
    (AULA("sql/nulos-e-tipos"), 'recebe R$ {}, sem nenhum aviso', 'SELECT round(sum(valor), 2) FROM planilha_devolucoes'),
    (AULA("sql/nulos-e-tipos"), 'são R$ {}, que é o valor da tabela', 'SELECT round(sum(valor), 2) FROM devolucoes'),
    (AULA("sql/nulos-e-tipos"), '688 de {}', 'SELECT count(*) FROM erp_pedidos'),
    (AULA("sql/nulos-e-tipos"), '{} das 87 linhas acham par', 'SELECT count(*) FROM planilha_devolucoes JOIN erp_notas_fiscais ON nota = CAST(nota_id AS TEXT)'),
    (AULA("sql/datas-e-fusos"), 'Das 686 compras da loja em 2025, {} mudam de dia', "SELECT sum(date(criado_em) <> date(criado_em, '-3 hours')) FROM loja_pedidos"),
    (AULA("sql/datas-e-fusos"), 'Cortando em UTC {}', "SELECT round(sum(total), 2) FROM loja_pedidos WHERE criado_em LIKE '2025-03%'"),
    (AULA("sql/datas-e-fusos"), 'Convertendo antes {}', "SELECT round(sum(total), 2) FROM loja_pedidos WHERE datetime(criado_em, '-3 hours') LIKE '2025-03%'"),
    (AULA("sql/datas-e-fusos"), 'só {} dos 688 entram no mesmo dia', "SELECT count(*) FROM loja_pedidos JOIN erp_pedidos ON pedido_loja = numero WHERE feito_em = date(criado_em, '-3 hours')"),
    (AULA("sql/merge"), 'isso aconteceu {} vezes no ano', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'cancelada'"),
    (AULA("sql/merge"), 'soma R$ {} que não existem', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE situacao = 'cancelada'"),
    (AULA("sql/merge"), 'A diferença, de R$ {}', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE situacao = 'cancelada' AND emitida_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("sql/json"), 'dá R$ {}, quatro vezes o valor certo', 'SELECT round(sum(total), 2) FROM loja_pedidos, json_each(itens)'),
    (AULA("sql/json"), 'que é R$ {}. Depois de abrir', 'SELECT round(sum(total), 2) FROM loja_pedidos'),
    (AULA("sql/json"), '{} pedidos pelo celular', "SELECT count(*) FROM loja_pedidos WHERE coalesce(metadata ->> 'dispositivo', metadata ->> 'aparelho') = 'celular'"),
    (AULA("sql/json"), 'A sobra soma R$ {}', "SELECT round(sum((i.quantidade - (e.value ->> 'quantidade')) * i.preco_unitario), 2) FROM loja_pedidos l, json_each(l.itens) e JOIN erp_pedidos p ON p.pedido_loja = l.numero JOIN erp_itens_pedido i ON i.pedido_id = p.pedido_id AND i.produto_id = e.value ->> 'produto_id'"),
    (AULA("engenharia-de-software/versionamento"), 'Somava todas as notas R$ {}', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE emitida_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("engenharia-de-software/versionamento"), 'Tirava as notas canceladas R$ {}', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("engenharia-de-software/versionamento"), 'Descontava as devoluções do mês R$ {}', "SELECT round((SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em BETWEEN '2025-03-01' AND '2025-03-31') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em BETWEEN '2025-03-01' AND '2025-03-31'), 2)"),
    (AULA("engenharia-de-software/revisao-de-codigo"), 'Somando o ano, são {} dias assim', 'SELECT sum(d) FROM (SELECT CAST(substr(min(devolvida_em), 9, 2) AS INTEGER) - 1 AS d FROM devolucoes GROUP BY substr(devolvida_em, 1, 7))'),
    (AULA("engenharia-de-software/revisao-de-codigo"), '2025-01 174.052,71 {}', "SELECT round((SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em LIKE '2025-01%') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-01%'), 2)"),
    (AULA("engenharia-de-software/revisao-de-codigo"), '2025-02 145.310,24 {}', "SELECT round((SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em LIKE '2025-02%') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-02%'), 2)"),
    (AULA("engenharia-de-software/revisao-de-codigo"), 'Pelo mês em que voltou R$ {}', "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-03%'"),
    (AULA("engenharia-de-software/revisao-de-codigo"), 'Pelo mês da nota R$ {}', "SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE n.emitida_em LIKE '2025-03%'"),
    (AULA("engenharia-de-software/revisao-de-codigo"), 'Foram {} das 84 no ano', 'SELECT count(*) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE substr(d.devolvida_em, 1, 7) <> substr(n.emitida_em, 1, 7)'),
    (AULA("engenharia-de-software/revisao-de-codigo"), 'a consulta devolve {}, e só 97', "SELECT count(cliente_id) FROM erp_pedidos WHERE feito_em LIKE '2025-01%'"),
    (AULA("engenharia-de-software/revisao-de-codigo"), 'só {} cadastros diferentes fizeram pedido', "SELECT count(DISTINCT cliente_id) FROM erp_pedidos WHERE feito_em LIKE '2025-01%'"),
    (AULA("engenharia-de-software/python-para-dados"), 'e {} deles perderam o zero da esquerda', "SELECT count(*) FROM erp_clientes WHERE cnpj LIKE '0%'"),
    (AULA("engenharia-de-software/python-para-dados"), 'A coluna nota_id tem {} linhas sem valor', 'SELECT count(*) FROM erp_itens_pedido WHERE nota_id IS NULL'),
    (AULA("engenharia-de-software/ambientes-e-dependencias"), '2.3.3 {} °C', "SELECT round(avg(temperatura), 2) FROM caminhao_leituras WHERE caminhao = 'C1' AND temperatura > -999"),
    (AULA("engenharia-de-software/ambientes-e-dependencias"), 'São 3 de {}.', "SELECT count(*) FROM caminhao_leituras WHERE caminhao = 'C1'"),
    (AULA("engenharia-de-software/testes"), '{} das 87 linhas foram digitadas no formato americano', "SELECT count(*) FROM planilha_devolucoes WHERE valor NOT LIKE '%,%'"),
    (AULA("engenharia-de-software/testes"), 'A soma das {} devoluções do ano', 'SELECT count(*) FROM planilha_devolucoes'),
    (AULA("engenharia-de-software/testes"), 'O certo é R$ {}.', "SELECT round(sum(CAST(CASE WHEN valor LIKE '%,%' THEN replace(replace(replace(replace(valor, 'R$', ''), ' ', ''), '.', ''), ',', '.') ELSE valor END AS REAL)), 2) FROM planilha_devolucoes"),
    (AULA("engenharia-de-software/testes"), 'deu R$ {}. O certo', "SELECT round(sum(CAST(replace(replace(replace(replace(valor, 'R$', ''), ' ', ''), '.', ''), ',', '.') AS REAL)), 2) FROM planilha_devolucoes"),
    (AULA("engenharia-de-software/codigo-de-pipeline"), 'A carga das 2h da Aurora falhou {} vezes em 2025', "SELECT count(*) FROM cargas WHERE situacao = 'falhou'"),
    (AULA("engenharia-de-software/linha-de-comando"), '{} Otávio 13 Sônia', "SELECT count(*) FROM cargas WHERE situacao = 'falhou' AND percebida_por = 'Otávio'"),
    (AULA("engenharia-de-software/linha-de-comando"), 'São {} pedidos. O cabeçalho', 'SELECT count(*) FROM erp_pedidos'),
    (AULA("engenharia-de-software/linha-de-comando"), 'São {}. Em SQL, a mesma pergunta', "SELECT count(*) FROM erp_pedidos WHERE canal = 'loja online' AND feito_em LIKE '2025-03%'"),
    (AULA("engenharia-de-software/linha-de-comando"), 'São {} linhas, com o cabeçalho', 'SELECT count(*) + 1 FROM erp_itens_pedido'),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'são {} itens em 2.900 notas', 'SELECT count(*) FROM erp_itens_pedido'),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'rodou bem em {} noites', "SELECT count(*) FROM cargas WHERE situacao = 'ok'"),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'falharia em {} dessas noites', 'SELECT count(*) FROM cargas WHERE (julianday(terminou_em) - julianday(comecou_em)) * 1440 > (SELECT avg((julianday(terminou_em) - julianday(comecou_em)) * 1440) FROM cargas)'),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'tem {} pedidos em média', 'SELECT CAST(count(*) / count(DISTINCT feito_em) AS INTEGER) FROM erp_pedidos'),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'movimentado de 2025 teve {}', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos GROUP BY feito_em)'),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'falhou em {} dos 261 dias úteis', "SELECT count(*) FROM cargas WHERE situacao = 'falhou' AND strftime('%w', dia) BETWEEN '1' AND '5'"),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'foram {} de 261 dias úteis', "SELECT count(*) FROM cargas WHERE situacao = 'ok' AND strftime('%w', dia) BETWEEN '1' AND '5'"),
    (AULA("arquitetura/requisitos-nao-funcionais"), 'de 261 dias úteis, ou {}%', "SELECT replace(printf('%.1f', 100.0 * sum(situacao = 'ok') / count(*)), '.', ',') FROM cargas WHERE strftime('%w', dia) BETWEEN '1' AND '5'"),
    (AULA("arquitetura/acoplamento"), 'volta a dar {} sem', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em LIKE '2025-03%'"),
    (AULA("arquitetura/registro-de-decisoes"), 'Pelo mês da volta R$ {}', "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-03%'"),
    (AULA("arquitetura/registro-de-decisoes"), 'Pelo mês da nota R$ {}', "SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE n.emitida_em LIKE '2025-03%'"),
    (AULA("arquitetura/registro-de-decisoes"), '{} das 84 devoluções voltaram', 'SELECT count(*) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE substr(devolvida_em, 1, 7) <> substr(emitida_em, 1, 7)'),
    (AULA("arquitetura/registro-de-decisoes"), 'Fevereiro Janeiro 1 R$ {}', "SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE devolvida_em LIKE '2025-02%' AND substr(emitida_em, 1, 7) < '2025-02'"),
    (AULA("arquitetura/registro-de-decisoes"), 'Abril Março 1 R$ {}', "SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE devolvida_em LIKE '2025-04%' AND substr(emitida_em, 1, 7) < '2025-04'"),
    (AULA("arquitetura/registro-de-decisoes"), 'Novembro Outubro 1 R$ {}', "SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE devolvida_em LIKE '2025-11%' AND substr(emitida_em, 1, 7) < '2025-11'"),
    (AULA("arquitetura/registro-de-decisoes"), 'Dezembro Novembro 1 R$ {}', "SELECT round(sum(d.valor), 2) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) WHERE devolvida_em LIKE '2025-12%' AND substr(emitida_em, 1, 7) < '2025-12'"),
    (AULA("arquitetura/migracoes"), 'Março R$ {}', "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-03%'"),
    (AULA("arquitetura/migracoes"), 'Junho R$ {}', "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-06%'"),
    (AULA("arquitetura/migracoes"), 'Julho R$ {}', "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-07%'"),
    (AULA("arquitetura/migracoes"), 'Outubro R$ {}', "SELECT round(sum(valor), 2) FROM devolucoes WHERE devolvida_em LIKE '2025-10%'"),
    (AULA("arquitetura/migracoes"), 'Março R$ 6.069,80 R$ {}', "SELECT round(sum(CASE WHEN valor LIKE '%,%' THEN replace(replace(replace(valor, 'R$', ''), '.', ''), ',', '.') ELSE valor END + 0.0), 2) FROM planilha_devolucoes WHERE CASE WHEN data LIKE '____-%' THEN substr(data, 1, 7) WHEN length(data) = 10 THEN substr(data, 7) || '-' || substr(data, 4, 2) ELSE '20' || substr(data, 7) || '-' || substr(data, 4, 2) END = '2025-03'"),
    (AULA("arquitetura/migracoes"), 'Junho R$ 8.876,31 R$ {}', "SELECT round(sum(CASE WHEN valor LIKE '%,%' THEN replace(replace(replace(valor, 'R$', ''), '.', ''), ',', '.') ELSE valor END + 0.0), 2) FROM planilha_devolucoes WHERE CASE WHEN data LIKE '____-%' THEN substr(data, 1, 7) WHEN length(data) = 10 THEN substr(data, 7) || '-' || substr(data, 4, 2) ELSE '20' || substr(data, 7) || '-' || substr(data, 4, 2) END = '2025-06'"),
    (AULA("arquitetura/migracoes"), 'Julho R$ 5.220,92 R$ {}', "SELECT round(sum(CASE WHEN valor LIKE '%,%' THEN replace(replace(replace(valor, 'R$', ''), '.', ''), ',', '.') ELSE valor END + 0.0), 2) FROM planilha_devolucoes WHERE CASE WHEN data LIKE '____-%' THEN substr(data, 1, 7) WHEN length(data) = 10 THEN substr(data, 7) || '-' || substr(data, 4, 2) ELSE '20' || substr(data, 7) || '-' || substr(data, 4, 2) END = '2025-07'"),
    (AULA("arquitetura/migracoes"), 'Outubro R$ 567,37 R$ {}', "SELECT round(sum(CASE WHEN valor LIKE '%,%' THEN replace(replace(replace(valor, 'R$', ''), '.', ''), ',', '.') ELSE valor END + 0.0), 2) FROM planilha_devolucoes WHERE CASE WHEN data LIKE '____-%' THEN substr(data, 1, 7) WHEN length(data) = 10 THEN substr(data, 7) || '-' || substr(data, 4, 2) ELSE '20' || substr(data, 7) || '-' || substr(data, 4, 2) END = '2025-10'"),
    (AULA("sistemas-distribuidos/particionamento"), 'tem {} pedidos da região Serra em 2025', 'SELECT count(*) FROM erp_pedidos'),
    (AULA("sistemas-distribuidos/particionamento"), 'Número do pedido, por hash {} pedidos', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos GROUP BY maquina(pedido_id, 4))'),
    (AULA("sistemas-distribuidos/particionamento"), 'Trimestre do pedido {} pedidos', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos GROUP BY (substr(feito_em, 6, 2) - 1) / 3)'),
    (AULA("sistemas-distribuidos/particionamento"), 'Código do cliente, por hash {} pedidos', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos GROUP BY maquina(cliente_id, 4))'),
    (AULA("sistemas-distribuidos/particionamento"), 'Cidade, com a maior sozinha numa máquina {} pedidos', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos JOIN erp_clientes USING (cliente_id) GROUP BY cidade)'),
    (AULA("sistemas-distribuidos/particionamento"), 'o que mais comprou fez {} dos', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos GROUP BY cliente_id)'),
    (AULA("sistemas-distribuidos/particionamento"), 'com {} pedidos na máquina mais cheia', 'SELECT max(n) FROM (SELECT count(*) AS n FROM erp_pedidos JOIN erp_clientes USING (cliente_id) GROUP BY maquina(cnpj, 4))'),
    (AULA("sistemas-distribuidos/particionamento"), 'a divisão fica em {}', "SELECT sum(m = 0) || ', ' || sum(m = 1) || ', ' || sum(m = 2) || ' e ' || sum(m = 3) FROM (SELECT maquina(cliente_id, 4) AS m FROM erp_pedidos)"),
    (AULA("sistemas-distribuidos/particionamento"), 'Por CNPJ, em {}', "SELECT sum(m = 0) || ', ' || sum(m = 1) || ', ' || sum(m = 2) || ' e ' || sum(m = 3) FROM (SELECT maquina(cnpj, 4) AS m FROM erp_pedidos JOIN erp_clientes USING (cliente_id))"),
    (AULA("sistemas-distribuidos/particionamento"), '# {} 6', 'SELECT sum(maquina(a, 4) <> maquina(z, 4)) FROM (SELECT min(cliente_id) AS a, max(cliente_id) AS z FROM erp_clientes GROUP BY cnpj HAVING count(*) > 1)'),
    (AULA("sistemas-distribuidos/consistencia"), 'Só a tabela de notas {}', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em <= '2025-04-23'"),
    (AULA("sistemas-distribuidos/consistencia"), 'Só a tabela de notas 838 R$ {}', "SELECT round(sum(valor), 2) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em <= '2025-04-23'"),
    (AULA("sistemas-distribuidos/consistencia"), 'Juntando com os pedidos do dia 21 {}', "SELECT count(*) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE n.situacao = 'emitida' AND n.emitida_em <= '2025-04-23' AND p.feito_em <= '2025-04-21'"),
    (AULA("sistemas-distribuidos/consistencia"), 'Juntando com os pedidos do dia 21 811 R$ {}', "SELECT round(sum(n.valor), 2) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE n.situacao = 'emitida' AND n.emitida_em <= '2025-04-23' AND p.feito_em <= '2025-04-21'"),
    (AULA("sistemas-distribuidos/consistencia"), 'Diferença {}', "SELECT count(*) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE n.situacao = 'emitida' AND n.emitida_em <= '2025-04-23' AND p.feito_em > '2025-04-21'"),
    (AULA("sistemas-distribuidos/consistencia"), 'Diferença 27 R$ {}', "SELECT round(sum(n.valor), 2) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE n.situacao = 'emitida' AND n.emitida_em <= '2025-04-23' AND p.feito_em > '2025-04-21'"),
    (AULA("sistemas-distribuidos/falhas-e-relogios"), 'Das {} leituras do dia', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("sistemas-distribuidos/falhas-e-relogios"), '{} são repetidas', 'SELECT count(*) - count(DISTINCT caminhao || lida_em) FROM caminhao_leituras'),
    (AULA("sistemas-distribuidos/falhas-e-relogios"), '13:56:10 13:56:12 {} °C', "SELECT replace(printf('%.1f', temperatura), '.', ',') FROM caminhao_leituras WHERE caminhao = 'C2' AND lida_em = '2025-11-13 13:56:10' AND recebida_em = '2025-11-13 13:56:12'"),
    (AULA("sistemas-distribuidos/falhas-e-relogios"), '13:58:10 14:38:00 {} °C', "SELECT replace(printf('%.1f', temperatura), '.', ',') FROM caminhao_leituras WHERE caminhao = 'C2' AND lida_em = '2025-11-13 13:58:10' AND recebida_em = '2025-11-13 14:38:00'"),
    (AULA("sistemas-distribuidos/falhas-e-relogios"), '14:16:10 14:38:00 {} °C', "SELECT replace(printf('%.1f', temperatura), '.', ',') FROM caminhao_leituras WHERE caminhao = 'C2' AND lida_em = '2025-11-13 14:16:10' AND recebida_em = '2025-11-13 14:38:00'"),
    (AULA("sistemas-distribuidos/transacoes-distribuidas"), 'Dos {} pedidos da loja', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("sistemas-distribuidos/transacoes-distribuidas"), '{} nunca entraram no ERP', 'SELECT count(*) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("sistemas-distribuidos/transacoes-distribuidas"), 'nunca entraram no ERP: R$ {}', 'SELECT round(sum(total), 2) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("sistemas-distribuidos/transacoes-distribuidas"), 'Outros {} entraram duas vezes', 'SELECT count(*) FROM (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*) = 2)'),
    (AULA("sistemas-distribuidos/transacoes-distribuidas"), 'as cópias somam R$ {}', 'SELECT round(sum(valor), 2) FROM erp_pedidos p WHERE pedido_loja IS NOT NULL AND pedido_id > (SELECT min(pedido_id) FROM erp_pedidos o WHERE o.pedido_loja = p.pedido_loja)'),
    (AULA("sistemas-distribuidos/consenso"), 'falhou {} vezes em 2025', "SELECT count(*) FROM cargas WHERE situacao = 'falhou'"),
    (AULA("sistemas-distribuidos"), '{} pedidos ficaram só na loja', 'SELECT count(*) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("internos-de-bancos/otimizador"), 'com {} linhas, ocupa 40 páginas', 'SELECT count(*) FROM erp_pedidos'),
    (AULA("internos-de-bancos/otimizador"), 'Cliente 1027 50 {}', 'SELECT count(*) FROM erp_pedidos WHERE cliente_id = 1027'),
    (AULA("internos-de-bancos/otimizador"), 'Data entre 1º e 31 de março 241 {}', "SELECT count(*) FROM erp_pedidos WHERE feito_em BETWEEN '2025-03-01' AND '2025-03-31'"),
    (AULA("internos-de-bancos/otimizador"), 'Canal "loja online" e sem representante 168 {}', "SELECT count(*) FROM erp_pedidos WHERE canal = 'loja online' AND representante_id IS NULL"),
    (AULA("internos-de-bancos/otimizador"), 'Canal "representante" e sem representante 520 {}', "SELECT count(*) FROM erp_pedidos WHERE canal = 'representante' AND representante_id IS NULL"),
    (AULA("internos-de-bancos/otimizador"), '"representante" em {}% das linhas', "SELECT replace(printf('%.1f', 100.0 * sum(canal = 'representante') / count(*)), '.', ',') FROM erp_pedidos"),
    (AULA("internos-de-bancos/otimizador"), '"loja online" em {}%.', "SELECT replace(printf('%.1f', 100.0 * sum(canal = 'loja online') / count(*)), '.', ',') FROM erp_pedidos"),
    (AULA("internos-de-bancos/otimizador"), 'lê os {} clientes e busca os pedidos', 'SELECT count(*) FROM erp_clientes'),
    (AULA("internos-de-bancos/otimizador"), 'linhas, com {} por cliente em média', 'SELECT CAST(round(1.0 * count(*) / count(DISTINCT cliente_id)) AS INT) FROM erp_pedidos'),
    (AULA("geracao/apis"), 'recebeu {} pedidos num ano', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("geracao/apis"), 'na região Serra, {} pedidos nunca foram digitados', 'SELECT count(*) FROM loja_pedidos l LEFT JOIN erp_pedidos e ON e.pedido_loja = l.numero WHERE e.pedido_id IS NULL'),
    (AULA("geracao/apis"), 'nunca foram digitados e {} entraram duas vezes', 'SELECT count(*) FROM (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*) > 1)'),
    (AULA("geracao/bancos-transacionais"), 'leia os {} itens de pedido', 'SELECT count(*) FROM erp_itens_pedido'),
    (AULA("geracao/arquivos-e-planilhas"), '{} dos 120 CNPJs começam com zero', "SELECT count(*) FROM erp_clientes WHERE cnpj LIKE '0%'"),
    (AULA("geracao/arquivos-e-planilhas"), 'São {} linhas em 2025', 'SELECT count(*) FROM planilha_devolucoes'),
    (AULA("geracao/arquivos-e-planilhas"), 'Datas como 13/03/2025 {} linhas', "SELECT count(*) FROM planilha_devolucoes WHERE data LIKE '__/__/____'"),
    (AULA("geracao/arquivos-e-planilhas"), 'Datas como 2025-03-13 {} linhas', "SELECT count(*) FROM planilha_devolucoes WHERE data LIKE '____-__-__'"),
    (AULA("geracao/arquivos-e-planilhas"), 'Datas como 13/03/25 {} linhas', "SELECT count(*) FROM planilha_devolucoes WHERE data LIKE '__/__/__'"),
    (AULA("geracao/arquivos-e-planilhas"), 'do jeito que ela chega dá R$ {}', 'SELECT sum(valor) FROM planilha_devolucoes'),
    (AULA("geracao/arquivos-e-planilhas"), 'O total certo é R$ {}', 'SELECT sum(valor) FROM devolucoes'),
    (AULA("geracao/arquivos-e-planilhas"), 'em junho, as devoluções somaram R$ {}', "SELECT sum(valor) FROM devolucoes WHERE devolvida_em BETWEEN '2025-06-01' AND '2025-06-30'"),
    (AULA("geracao/eventos-e-logs"), 'total de R$ {} Loja online', "SELECT total FROM loja_pedidos WHERE numero = 'W2038'"),
    (AULA("geracao/eventos-e-logs"), 'A nota saiu, com R$ {}', "SELECT n.valor FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE p.pedido_loja = 'W2038'"),
    (AULA("geracao/eventos-e-logs"), '27 caixas voltaram, R$ {}', "SELECT d.valor FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id) JOIN erp_pedidos p USING (pedido_id) WHERE p.pedido_loja = 'W2038'"),
    (AULA("geracao/sistemas-de-terceiros"), 'o CRM tem {} cadastros', 'SELECT count(*) FROM crm_clientes'),
    (AULA("geracao/sistemas-de-terceiros"), 'cadastros, e {} estão sem CNPJ', 'SELECT count(*) FROM crm_clientes WHERE cnpj IS NULL'),
    (AULA("geracao/sistemas-de-terceiros"), 'O CRM diz {} clientes ativos', "SELECT count(*) FROM crm_clientes WHERE status = 'ativo'"),
    (AULA("geracao/sensores"), 'das {} linhas do dia', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("geracao/sensores"), 'linhas do dia, {} são cópias', 'SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT caminhao, lida_em FROM caminhao_leituras)) FROM caminhao_leituras'),
    (AULA("geracao/sensores"), 'naquele dia vai de {} para', "SELECT replace(printf('%.2f', avg(temperatura)), '.', ',') FROM caminhao_leituras WHERE caminhao = 'C1' AND temperatura > -90"),
    (AULA("geracao/sensores"), 'chegou a {}.', "SELECT cast(max(temperatura) AS int) FROM caminhao_leituras WHERE caminhao = 'C2'"),
    (AULA("geracao/sensores"), 'O dia inteiro {} graus', "SELECT replace(printf('%.2f', avg(t)), '.', ',') FROM (SELECT DISTINCT lida_em, temperatura AS t FROM caminhao_leituras WHERE caminhao = 'C2')"),
    (AULA("geracao/sensores"), 'Das 14h às 15h {} graus', "SELECT replace(printf('%.2f', avg(t)), '.', ',') FROM (SELECT DISTINCT lida_em, temperatura AS t FROM caminhao_leituras WHERE caminhao = 'C2' AND lida_em >= '2025-11-13 14:00' AND lida_em < '2025-11-13 15:00')"),
    (AULA("ingestao/completa-e-incremental"), 'na região Serra, {} das 2.900 notas foram canceladas', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'cancelada'"),
    (AULA("ingestao/completa-e-incremental"), 'O maior intervalo é de {} dias, em 84 devoluções', 'SELECT CAST(max(julianday(d.devolvida_em) - julianday(n.emitida_em)) AS INTEGER) FROM devolucoes d JOIN erp_notas_fiscais n USING (nota_id)'),
    (AULA("ingestao/extracao-de-apis"), 'As simulações usam os {} pedidos da loja', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("ingestao/extracao-de-apis"), 'na região Serra, {} nunca foram digitados', 'SELECT count(*) FROM loja_pedidos l LEFT JOIN erp_pedidos e ON e.pedido_loja = l.numero WHERE e.pedido_id IS NULL'),
    (AULA("ingestao/ingestao-de-eventos"), 'há {} leituras recebidas', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("ingestao/ingestao-de-eventos"), 'recebidas e {} diferentes', 'SELECT count(*) FROM (SELECT DISTINCT caminhao, lida_em FROM caminhao_leituras)'),
    (AULA("ingestao"), 'Em 2025, falhou {} vezes', "SELECT count(*) FROM cargas WHERE situacao = 'falhou'"),
    (AULA("formatos-de-tabela/tabela-sobre-arquivos"), 'São {} notas canceladas, espalhadas por dez meses', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'cancelada'"),
    (AULA("formatos-de-tabela/versoes-da-tabela"), 'a versão 11 soma R$ {}, e a 12', "SELECT sum(valor) FROM erp_notas_fiscais"),
    (AULA("formatos-de-tabela/versoes-da-tabela"), 'sem as canceladas, R$ {}. A diferença', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida'"),
    (AULA("formatos-de-tabela/versoes-da-tabela"), 'A diferença, R$ {}, é exatamente', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'cancelada'"),
    (AULA("formatos-de-tabela/versoes-da-tabela"), 'R$ {} antes e R$ 179.317,24 agora', "SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%'"),
    (AULA("formatos-de-tabela/versoes-da-tabela"), 'com R$ {} em cancelamentos no meio', "SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%' AND situacao = 'cancelada'"),
    (AULA("formatos-de-tabela/evolucao-da-tabela"), 'mas é o do semestre inteiro, com {} notas', "SELECT replace(printf('%,d', count(*)), ',', '.') FROM erp_notas_fiscais WHERE emitida_em < '2025-07'"),
    (AULA("formatos-de-tabela/evolucao-da-tabela"), 'notas para achar {}. A regra nova', "SELECT count(*) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%'"),
    (AULA("padroes-de-arquitetura/data-warehouse"), 'Ivone R$ {} R$ 586.932,83', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.canal = 'representante' AND p.situacao = 'faturado' AND c.representante_id = 21"),
    (AULA("padroes-de-arquitetura/data-warehouse"), '807.474,37 R$ {} Cícero', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.canal = 'representante' AND p.situacao = 'faturado' AND p.representante_id = 21"),
    (AULA("padroes-de-arquitetura/data-warehouse"), 'São 245 pedidos e R$ {} com Ivone', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.canal = 'representante' AND p.situacao = 'faturado' AND p.representante_id = 23 AND c.representante_id = 21"),
    (AULA("padroes-de-arquitetura/data-warehouse"), '129 pedidos e R$ {} com Lúcia', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.canal = 'representante' AND p.situacao = 'faturado' AND p.representante_id = 23 AND c.representante_id = 24"),
    (AULA("padroes-de-arquitetura/lambda-e-kappa"), 'No ano, {} dos 686 pedidos caem em dias diferentes', "SELECT count(*) FROM loja_pedidos WHERE substr(criado_em, 1, 10) <> date(replace(criado_em, 'Z', ''), '-3 hours')"),
    (AULA("padroes-de-arquitetura/lambda-e-kappa"), '3 pedidos, R$ {} 24/04', "SELECT sum(total) FROM loja_pedidos WHERE date(replace(criado_em, 'Z', ''), '-3 hours') = '2025-04-23'"),
    (AULA("padroes-de-arquitetura/lambda-e-kappa"), 'v1 {} -7,18', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("padroes-de-arquitetura/lambda-e-kappa"), 'v2 {} -7,28', 'SELECT count(*) FROM (SELECT DISTINCT caminhao, lida_em FROM caminhao_leituras)'),
    (AULA("padroes-de-arquitetura/orientada-a-eventos"), 'foram {} pedidos na loja', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("padroes-de-arquitetura/orientada-a-eventos"), '{} pedidos, R$ 14.475,74', 'SELECT count(*) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("padroes-de-arquitetura/orientada-a-eventos"), 'Digitados no mesmo dia {} lançamentos', "SELECT count(*) FROM erp_pedidos p JOIN loja_pedidos l ON l.numero = p.pedido_loja WHERE date(p.feito_em) = date(replace(l.criado_em, 'Z', ''), '-3 hours')"),
    (AULA("padroes-de-arquitetura/data-mesh"), 'São {} linhas e 84 códigos', 'SELECT count(*) FROM devolucoes'),
    (AULA("modelagem/niveis"), 'Uma {} Duas 170', 'SELECT count(*) FROM (SELECT pedido_id FROM erp_notas_fiscais GROUP BY pedido_id HAVING count(*) = 1)'),
    (AULA("modelagem/niveis"), 'Nenhuma {} Uma', 'SELECT count(*) FROM erp_pedidos WHERE pedido_id NOT IN (SELECT pedido_id FROM erp_notas_fiscais)'),
    (AULA("modelagem/niveis"), 'Duas {} Três 1', 'SELECT count(*) FROM (SELECT pedido_id FROM erp_notas_fiscais GROUP BY pedido_id HAVING count(*) = 2)'),
    (AULA("modelagem/niveis"), 'os {} pedidos de clientes com cadastro duplo', 'SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE c.cnpj IN (SELECT cnpj FROM erp_clientes GROUP BY cnpj HAVING count(*) > 1)'),
    (AULA("modelagem/niveis"), '{} dos 120 cadastros começam com zero', "SELECT count(*) FROM erp_clientes WHERE cnpj LIKE '0%'"),
    (AULA("modelagem/niveis"), 'aparece como 1077, com {} pedidos', 'SELECT count(*) FROM erp_pedidos WHERE cliente_id = 1077'),
    (AULA("modelagem/normalizacao"), 'seriam {} linhas e 14 colunas', 'SELECT count(*) FROM erp_itens_pedido'),
    (AULA("modelagem/normalizacao"), 'apareceria {} vezes', "SELECT count(*) FROM erp_itens_pedido JOIN erp_produtos USING (produto_id) WHERE nome = 'Arroz branco 5 kg'"),
    (AULA("modelagem/normalizacao"), 'Minimercado Araucária, {} vezes', 'SELECT count(*) FROM erp_itens_pedido JOIN erp_pedidos USING (pedido_id) WHERE cliente_id = 1066'),
    (AULA("modelagem/normalizacao"), 'Dos 10.530 itens, {} têm preço diferente', 'SELECT count(*) FROM erp_itens_pedido i JOIN erp_produtos p USING (produto_id) WHERE abs(i.preco_unitario - p.preco_tabela) > 0.005'),
    (AULA("modelagem/normalizacao"), 'Em {} pedidos, os dois são diferentes', "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.canal = 'representante' AND p.representante_id <> c.representante_id"),
    (AULA("modelagem/normalizacao"), 'entre R$ {} e R$ 272,12', "SELECT min(i.preco_unitario) FROM erp_itens_pedido i JOIN erp_produtos p USING (produto_id) WHERE p.nome = 'Café torrado 500 g'"),
    (AULA("modelagem/estrela"), 'Santa Lívia R$ {} Alto Cedro', "SELECT sum(i.quantidade * i.preco_unitario) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id JOIN erp_produtos pr ON pr.produto_id = i.produto_id WHERE n.situacao = 'emitida' AND substr(n.emitida_em, 1, 7) = '2025-03' AND c.cidade = 'Santa Lívia' AND pr.categoria = 'Congelados'"),
    (AULA("modelagem/estrela"), 'As devoluções saem R$ {}, e o valor real', "SELECT sum(d.valor) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id JOIN devolucoes d ON d.nota_id = n.nota_id WHERE n.situacao = 'emitida'"),
    (AULA("modelagem/estrela"), '{} linhas no fato', "SELECT count(*) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id WHERE n.situacao = 'emitida'"),
    (AULA("modelagem/estrela"), 'e o valor real do ano é R$ {}.', 'SELECT sum(valor) FROM devolucoes'),
    (AULA("modelagem/inmon"), 'Saem R$ {} de notas emitidas depois', "SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE n.situacao = 'emitida' AND substr(p.feito_em, 1, 7) = '2025-04' AND substr(n.emitida_em, 1, 7) > '2025-04'"),
    (AULA("modelagem/inmon"), 'O comercial tem R$ {}.', "SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) WHERE n.situacao = 'emitida' AND substr(p.feito_em, 1, 7) = '2025-04'"),
    (AULA("modelagem/inmon"), 'As devoluções somam R$ {}.', "SELECT sum(valor) FROM devolucoes WHERE substr(devolvida_em, 1, 7) = '2025-04'"),
    (AULA("modelagem/data-vault"), 'O CRM traz {} CNPJs preenchidos', "SELECT count(DISTINCT cnpj) FROM crm_clientes WHERE cnpj <> ''"),
    (AULA("modelagem/data-vault"), 'Outras {} linhas do CRM não têm CNPJ', "SELECT count(*) FROM crm_clientes WHERE coalesce(cnpj, '') = ''"),
    (AULA("modelagem/data-vault"), 'Carregar o ERP {} 114', 'SELECT count(DISTINCT cnpj) FROM erp_clientes'),
    (AULA("modelagem/data-vault"), 'Desses, {} já estavam no hub', "SELECT count(*) FROM crm_clientes WHERE replace(replace(replace(cnpj, '.', ''), '/', ''), '-', '') IN (SELECT cnpj FROM erp_clientes)"),
    (AULA("modelagem/one-big-table"), 'Soma do valor da nota R$ {}', "SELECT sum(n.valor) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id WHERE n.situacao = 'emitida'"),
    (AULA("modelagem/one-big-table"), 'Soma do valor do item R$ {}', "SELECT sum(i.quantidade * i.preco_unitario) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id WHERE n.situacao = 'emitida'"),
    (AULA("modelagem/one-big-table"), 'São 10.191 linhas e {} notas', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'emitida'"),
    (AULA("modelagem-dimensional/grao"), 'Um item de nota {}', "SELECT count(*) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id WHERE n.situacao = 'emitida'"),
    (AULA("modelagem-dimensional/grao"), 'Um cliente e um produto em um dia {}', "SELECT count(*) FROM (SELECT DISTINCT c.cnpj, i.produto_id, n.emitida_em FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida')"),
    (AULA("modelagem-dimensional/grao"), 'Um cliente em um dia {}', "SELECT count(*) FROM (SELECT DISTINCT c.cnpj, n.emitida_em FROM erp_notas_fiscais n JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida')"),
    (AULA("modelagem-dimensional/grao"), 'Uma cidade e uma categoria em um mês {}', "SELECT count(*) FROM (SELECT DISTINCT c.cidade, pr.categoria, substr(n.emitida_em, 1, 7) FROM erp_itens_pedido i JOIN erp_produtos pr ON pr.produto_id = i.produto_id JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida')"),
    (AULA("modelagem-dimensional/grao"), 'O resultado é 611 e {}', "SELECT count(DISTINCT caminhao || ' ' || lida_em) FROM caminhao_leituras"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'Em abril, {} dos 114 clientes', "SELECT count(DISTINCT c.cnpj) FROM erp_notas_fiscais n JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida' AND n.emitida_em LIKE '2025-04%'"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'mesmo que só {} delas', "SELECT count(*) FROM (SELECT DISTINCT c.cnpj, substr(n.emitida_em, 1, 7) FROM erp_notas_fiscais n JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida')"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'Em {} deles, saiu no dia seguinte', "SELECT count(*) FROM (SELECT julianday(min(n.emitida_em)) - julianday(p.feito_em) AS d FROM erp_pedidos p JOIN erp_notas_fiscais n ON n.pedido_id = p.pedido_id WHERE n.situacao = 'emitida' GROUP BY p.pedido_id) WHERE d = 1"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'Em {}, levou mais de três dias', "SELECT count(*) FROM (SELECT julianday(min(n.emitida_em)) - julianday(p.feito_em) AS d FROM erp_pedidos p JOIN erp_notas_fiscais n ON n.pedido_id = p.pedido_id WHERE n.situacao = 'emitida' GROUP BY p.pedido_id) WHERE d > 3"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'Em 2025, {} pedidos da região Serra', "SELECT count(*) FROM (SELECT pedido_id FROM erp_notas_fiscais WHERE situacao = 'emitida' GROUP BY pedido_id HAVING count(*) > 1)"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'Janeiro {}', "SELECT (SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em LIKE '2025-01%') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-01%' AND lancada_em LIKE '2025-01%')"),
    (AULA("modelagem-dimensional/tipos-de-fato"), 'Novembro {}', "SELECT (SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em LIKE '2025-11%') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-11%' AND lancada_em LIKE '2025-11%')"),
    (AULA("modelagem-dimensional/dimensoes"), 'Na região Serra, {} dos 2.822 pedidos', 'SELECT count(*) FROM erp_pedidos WHERE representante_id IS NULL'),
    (AULA("modelagem-dimensional/dimensoes"), 'com eles R$ {} faturados', "SELECT sum(valor) FROM erp_pedidos WHERE representante_id IS NULL AND situacao = 'faturado'"),
    (AULA("modelagem-dimensional/dimensoes"), 'houve nota em {} dos 365 dias', "SELECT count(DISTINCT emitida_em) FROM erp_notas_fiscais WHERE situacao = 'emitida'"),
    (AULA("modelagem-dimensional/chaves-substitutas"), 'Volta uma linha só, com {} notas', "SELECT count(*) FROM erp_notas_fiscais n JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida' AND c.cnpj = '03741875000133'"),
    (AULA("modelagem-dimensional/historico-de-mudancas"), 'clientes dele na região Serra, {} cadastros', 'SELECT count(DISTINCT cliente_id) FROM erp_pedidos WHERE representante_id = 23'),
    (AULA("modelagem-dimensional/historico-de-mudancas"), 'Jonas R$ {}', "SELECT sum(valor) FROM erp_pedidos WHERE representante_id = 23 AND situacao = 'faturado'"),
    (AULA("modelagem-dimensional/historico-de-mudancas"), 'os 2.822 pedidos viram {}', 'SELECT count(*) + (SELECT count(*) FROM erp_pedidos WHERE cliente_id IN (SELECT cliente_id FROM erp_pedidos WHERE representante_id = 23)) FROM erp_pedidos'),
    (AULA("modelagem-dimensional/historico-de-mudancas"), 'para R$ {}. É 29%', "SELECT sum(valor) + (SELECT sum(valor) FROM erp_pedidos WHERE situacao = 'faturado' AND cliente_id IN (SELECT cliente_id FROM erp_pedidos WHERE representante_id = 23)) FROM erp_pedidos WHERE situacao = 'faturado'"),
    (AULA("modelagem-dimensional/dimensoes-conformadas"), 'Santa Lívia R$ {}', "SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_pedidos p ON p.pedido_id = n.pedido_id JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE n.situacao = 'emitida' AND n.emitida_em LIKE '2025-03%' AND c.cidade = 'Santa Lívia'"),
    (AULA("modelagem-dimensional/dimensoes-conformadas"), '5 cidades com {} grafias', 'SELECT count(DISTINCT cidade) FROM crm_clientes'),
    (AULA("modelagem-dimensional/dimensoes-conformadas"), 'Santa Lívia com {}, Alto Cedro', "SELECT count(*) FROM crm_clientes WHERE cidade IN ('Santa Lívia', 'Sta. Lívia')"),
    (AULA("modelagem-dimensional/dimensoes-especiais"), 'Na linha de março, R$ {}', "SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_pedidos p ON p.pedido_id = n.pedido_id WHERE n.situacao = 'emitida' AND n.emitida_em LIKE '2025-03%' AND p.feito_em LIKE '2025-03%'"),
    (AULA("modelagem-dimensional/hierarquias-e-pontes"), 'Congelados {} 41 2,8%', "SELECT count(DISTINCT i.nota_id) FROM erp_itens_pedido i JOIN erp_produtos pr ON pr.produto_id = i.produto_id JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id WHERE n.situacao = 'emitida' AND pr.categoria = 'Congelados'"),
    (AULA("modelagem-dimensional/hierarquias-e-pontes"), 'Mercearia 77 R$ {}', "SELECT sum(valor) FROM devolucoes WHERE nota_id IN (SELECT i.nota_id FROM erp_itens_pedido i JOIN erp_produtos pr ON pr.produto_id = i.produto_id WHERE pr.categoria = 'Mercearia')"),
    (AULA("modelagem-dimensional/hierarquias-e-pontes"), 'A coluna de notas soma {}', 'SELECT count(*) FROM (SELECT DISTINCT i.nota_id, pr.categoria FROM erp_itens_pedido i JOIN erp_produtos pr ON pr.produto_id = i.produto_id JOIN devolucoes d ON d.nota_id = i.nota_id)'),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'A média das cinco médias é R$ {}', 'SELECT avg(m) FROM (SELECT avg(p.valor) m FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id = p.cliente_id GROUP BY c.cidade)'),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'dos 2.822 pedidos, é R$ {}', 'SELECT avg(valor) FROM erp_pedidos'),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'Santa Lívia {} R$ 787,38', "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE c.cidade = 'Santa Lívia'"),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'São Brás da Serra 202 R$ {}', "SELECT avg(p.valor) FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE c.cidade = 'São Brás da Serra'"),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'elas contam {}, 114, 116 e 119', "SELECT count(DISTINCT cliente_id) FROM erp_pedidos WHERE situacao <> 'cancelado' AND pedido_id % 4 = 0"),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'A soma dá {}', "SELECT sum(n) FROM (SELECT count(DISTINCT cliente_id) n FROM erp_pedidos WHERE situacao <> 'cancelado' GROUP BY pedido_id % 4)"),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'As doze contagens somam {}', "SELECT sum(n) FROM (SELECT count(DISTINCT c.cnpj) n FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE p.situacao <> 'cancelado' GROUP BY substr(p.feito_em, 1, 7))"),
    (AULA("motores-analiticos/consulta-em-paralelo"), 'A região tem {} clientes', "SELECT count(DISTINCT c.cnpj) FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id = p.cliente_id WHERE p.situacao <> 'cancelado'"),
    (AULA("motores-analiticos/visoes-materializadas"), 'Saem {} notas e R$ 259.646,61', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND substr(emitida_em, 1, 7) = '2025-12'"),
    (AULA("motores-analiticos/visoes-materializadas"), 'Saem 294 notas e R$ {}', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND substr(emitida_em, 1, 7) = '2025-12'"),
    (AULA("motores-analiticos/visoes-materializadas"), 'O dia 31 trouxe {} notas', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em >= '2025-12-31'"),
    (AULA("motores-analiticos/visoes-materializadas"), '18 notas e R$ {}', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em >= '2025-12-31'"),
    (AULA("motores-analiticos/visoes-materializadas"), 'foram {} dias de venda em 2025', 'SELECT count(DISTINCT substr(emitida_em, 1, 10)) FROM erp_notas_fiscais'),
    (AULA("motores-analiticos/consulta-federada"), 'pelo CNPJ, saem {} linhas', 'SELECT count(*) FROM loja_pedidos l JOIN erp_clientes c ON c.cnpj = l.cnpj'),
    (AULA("motores-analiticos/consulta-federada"), 'O total passa de R$ {} para', 'SELECT sum(total) FROM loja_pedidos'),
    (AULA("motores-analiticos/consulta-federada"), 'para R$ {}. Os dois sistemas', 'SELECT sum(l.total) FROM loja_pedidos l JOIN erp_clientes c ON c.cnpj = l.cnpj'),
    (AULA("motores-analiticos/consulta-federada"), 'a loja registrou {} pedidos em dezembro', "SELECT count(*) FROM loja_pedidos WHERE criado_em >= '2025-12-01' AND criado_em < '2026-01-01'"),
    (AULA("motores-analiticos/consulta-federada"), 'no valor de R$ {}, contando', "SELECT sum(total) FROM loja_pedidos WHERE criado_em >= '2025-12-01' AND criado_em < '2026-01-01'"),
    (AULA("motores-analiticos/consulta-federada"), 'Cruzariam a rede {} linhas', 'SELECT count(DISTINCT cnpj) FROM loja_pedidos'),
    (AULA("motores-analiticos/consulta-federada"), 'Santa Lívia 282 {}', "SELECT sum(total) FROM loja_pedidos WHERE cnpj IN (SELECT cnpj FROM erp_clientes WHERE cidade = 'Santa Lívia')"),
    (AULA("motores-analiticos/motores-locais"), 'Mercearia {}', "SELECT sum(i.quantidade * i.preco_unitario) FROM erp_itens_pedido i JOIN erp_produtos p ON p.produto_id = i.produto_id JOIN erp_notas_fiscais n ON n.nota_id = i.nota_id WHERE n.situacao = 'emitida' AND p.categoria = 'Mercearia'"),
    (AULA("motores-analiticos/motores-locais"), 'O total é R$ {}, igual', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida'"),
    (AULA("orquestracao"), 'falhou {} vezes em 2025', "SELECT count(*) FROM cargas WHERE situacao = 'falhou'"),
    (AULA("orquestracao/dags"), 'Janeiro a março {} 3', "SELECT count(*) FROM cargas WHERE situacao = 'ok' AND substr(dia, 6, 2) BETWEEN '01' AND '03'"),
    (AULA("orquestracao/dags"), 'Abril a junho 78 {}', "SELECT sum(julianday(terminou_em) > julianday(dia || ' 02:30:00')) FROM cargas WHERE situacao = 'ok' AND substr(dia, 6, 2) BETWEEN '04' AND '06'"),
    (AULA("orquestracao/dags"), 'Julho a setembro 80 {}', "SELECT sum(julianday(terminou_em) > julianday(dia || ' 02:30:00')) FROM cargas WHERE situacao = 'ok' AND substr(dia, 6, 2) BETWEEN '07' AND '09'"),
    (AULA("orquestracao/dags"), 'Outubro a dezembro 75 {}', "SELECT sum(julianday(terminou_em) > julianday(dia || ' 02:30:00')) FROM cargas WHERE situacao = 'ok' AND substr(dia, 6, 2) >= '10'"),
    (AULA("orquestracao/agendamento"), 'Em janeiro, a carga levou {} minutos em média', "SELECT replace(round(avg(julianday(terminou_em) - julianday(comecou_em)) * 1440, 1), '.', ',') FROM cargas WHERE situacao = 'ok' AND dia LIKE '2025-01%'"),
    (AULA("orquestracao/agendamento"), 'Em dezembro, {}.', "SELECT replace(round(avg(julianday(terminou_em) - julianday(comecou_em)) * 1440, 1), '.', ',') FROM cargas WHERE situacao = 'ok' AND dia LIKE '2025-12%'"),
    (AULA("orquestracao/idempotencia"), 'a região Serra teve {} notas válidas', "SELECT count(*) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em = '2025-12-09'"),
    (AULA("orquestracao/idempotencia"), 'notas válidas, que somam R$ {}', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em = '2025-12-09'"),
    (AULA("orquestracao/idempotencia"), 'uma nota de R$ {} tenha sido cancelada', 'SELECT valor FROM erp_notas_fiscais WHERE nota_id = 52663'),
    (AULA("orquestracao/falhas-e-tentativas"), 'a seguinte falhou em {} de 310 casos', "SELECT count(*) FROM (SELECT situacao, lag(situacao) OVER (ORDER BY dia) AS antes FROM cargas) WHERE antes = 'ok' AND situacao = 'falhou'"),
    (AULA("orquestracao/falhas-e-tentativas"), 'Depois de uma noite ruim, em {} de 54', "SELECT count(*) FROM (SELECT situacao, lag(situacao) OVER (ORDER BY dia) AS antes FROM cargas) WHERE antes = 'falhou' AND situacao = 'falhou'"),
    (AULA("orquestracao/falhas-e-tentativas"), 'falhou 54 vezes, e em {} delas quem percebeu', "SELECT count(*) FROM cargas WHERE situacao = 'falhou' AND percebida_por <> 'Nelson'"),
    (AULA("orquestracao/falhas-e-tentativas"), 'a descoberta foi de {} horas', "SELECT replace(round(avg(julianday(percebida_em) - julianday(comecou_em)) * 24, 1), '.', ',') FROM cargas WHERE situacao = 'falhou'"),
    (AULA("orquestracao/falhas-e-tentativas"), 'levou em média {} minutos', "SELECT replace(round(avg(julianday(terminou_em) - julianday(comecou_em)) * 1440, 1), '.', ',') FROM cargas WHERE situacao = 'ok'"),
    (AULA("transformacao"), '{} cadastros viram 114 clientes', 'SELECT count(*) FROM erp_clientes'),
    (AULA("transformacao"), 'cadastros viram {} clientes', 'SELECT count(DISTINCT cnpj) FROM erp_clientes'),
    (AULA("transformacao/camadas"), 'A limpa soma R$ {}.', 'SELECT sum(valor) FROM devolucoes'),
    (AULA("transformacao/deduplicacao"), 'São {} linhas, o mesmo número', 'SELECT count(*) FROM erp_pedidos'),
    (AULA("transformacao/deduplicacao"), 'o resultado cai de 2.822 linhas para {}', 'SELECT 1 + count(DISTINCT pedido_loja) FROM erp_pedidos'),
    (AULA("transformacao/deduplicacao"), 'O resultado é 688, {} e 16.', 'SELECT count(DISTINCT pedido_loja) FROM erp_pedidos'),
    (AULA("transformacao/deduplicacao"), 'Os 16 pedidos em dobro somam R$ {}', 'SELECT sum(valor) FROM erp_pedidos WHERE pedido_id IN (SELECT max(pedido_id) FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*) > 1)'),
    (AULA("transformacao/limpeza"), 'encontra {} clientes, e são 50', "SELECT count(*) FROM crm_clientes WHERE cidade = 'Santa Lívia'"),
    (AULA("transformacao/limpeza"), 'São {} textos diferentes para cinco motivos', 'SELECT count(DISTINCT motivo) FROM planilha_devolucoes'),
    (AULA("transformacao/combinar-fontes"), 'a mesma junção encontra {} linhas', "SELECT count(*) FROM erp_clientes e JOIN crm_clientes c ON replace(replace(replace(c.cnpj, '.', ''), '/', ''), '-', '') = e.cnpj"),
    (AULA("transformacao/combinar-fontes"), 'formam {} pares', 'SELECT (SELECT count(*) FROM erp_clientes) * (SELECT count(*) FROM crm_clientes)'),
    (AULA("transformacao/regras-de-negocio"), 'Todos os pedidos feitos no mês {}', "SELECT sum(valor) FROM erp_pedidos WHERE feito_em LIKE '2025-03%'"),
    (AULA("transformacao/regras-de-negocio"), 'Pedidos, sem os cancelados {}', "SELECT sum(valor) FROM erp_pedidos WHERE feito_em LIKE '2025-03%' AND situacao <> 'cancelado'"),
    (AULA("transformacao/regras-de-negocio"), 'Notas emitidas no mês {}', "SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%' AND situacao = 'emitida'"),
    (AULA("transformacao/regras-de-negocio"), 'somam R$ {} quando se arredonda no fim', "SELECT sum(n.valor * r.comissao) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id) JOIN erp_representantes r USING (representante_id) WHERE n.situacao = 'emitida'"),
    (AULA("transformacao/modelos-incrementais"), 'versão completa, que soma R$ {}:', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao = 'emitida'"),
    (AULA("transformacao/modelos-incrementais"), 'O maior intervalo entre pedido e nota é de {} dias', 'SELECT CAST(max(julianday(n.emitida_em) - julianday(p.feito_em)) AS INTEGER) FROM erp_notas_fiscais n JOIN erp_pedidos p USING (pedido_id)'),
    (AULA("transformacao/modelos-incrementais"), 'Das {} leituras do dia', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("disponibilizacao/paineis"), 'As três somam os mesmos R$ {}.', "SELECT sum(i.quantidade*i.preco_unitario) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id WHERE n.situacao='emitida'"),
    (AULA("disponibilizacao/paineis"), 'a Serra tinha R$ {} em notas no mês', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao='emitida' AND date(emitida_em) BETWEEN '2025-12-01' AND '2025-12-15'"),
    (AULA("disponibilizacao/paineis"), 'Novembro inteiro teve R$ {}.', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao='emitida' AND substr(emitida_em,1,7)='2025-11'"),
    (AULA("disponibilizacao/paineis"), 'Até o dia 15, novembro tinha R$ {}.', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao='emitida' AND date(emitida_em) BETWEEN '2025-11-01' AND '2025-11-15'"),
    (AULA("disponibilizacao/camada-semantica"), 'O ticket médio da região é R$ {}.', "SELECT round(avg(valor),2) FROM erp_notas_fiscais WHERE situacao='emitida'"),
    (AULA("disponibilizacao/camada-semantica"), 'A média dos tickets das cinco cidades dá R$ {}.', "SELECT round(avg(t),2) FROM (SELECT avg(n.valor) t FROM erp_notas_fiscais n JOIN erp_pedidos p USING(pedido_id) JOIN erp_clientes c ON c.cliente_id=p.cliente_id WHERE n.situacao='emitida' GROUP BY c.cidade)"),
    (AULA("disponibilizacao/camada-semantica"), 'as 84 devoluções somam R$ {}.', 'SELECT sum(valor) FROM devolucoes'),
    (AULA("disponibilizacao/camada-semantica"), 'Juntadas aos itens, viram R$ {},', 'SELECT sum(d.valor) FROM devolucoes d JOIN erp_itens_pedido i ON i.nota_id=d.nota_id'),
    (AULA("disponibilizacao/autosservico"), 'A consulta devolve {} e', "SELECT count(DISTINCT cliente_id) FROM erp_pedidos WHERE situacao='faturado' AND julianday('2025-12-31')-julianday(feito_em)<=90"),
    (AULA("disponibilizacao/autosservico"), 'A consulta devolve 96 e {}.', "SELECT count(DISTINCT c.cnpj) FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id=p.cliente_id WHERE p.situacao='faturado' AND julianday('2025-12-31')-julianday(p.feito_em)<=90"),
    (AULA("disponibilizacao/apis-de-dados"), 'só {} dos 2.822 pedidos vieram da loja', "SELECT count(*) FROM erp_pedidos WHERE canal='loja online'"),
    (AULA("disponibilizacao/reverse-etl"), 'o CRM tem {} contatos', 'SELECT count(*) FROM crm_clientes'),
    (AULA("disponibilizacao/reverse-etl"), 'CNPJ encontrado no ERP {}', "SELECT count(*) FROM crm_clientes k WHERE k.cnpj<>'' AND replace(replace(replace(k.cnpj,'.',''),'/',''),'-','') IN (SELECT cnpj FROM erp_clientes)"),
    (AULA("disponibilizacao/reverse-etl"), 'que têm CNPJ, {} não compram há mais de 90 dias', "WITH u AS (SELECT c.cnpj, max(p.feito_em) f FROM erp_pedidos p JOIN erp_clientes c ON c.cliente_id=p.cliente_id WHERE p.situacao<>'cancelado' GROUP BY 1) SELECT count(*) FROM crm_clientes k JOIN u ON u.cnpj=replace(replace(replace(k.cnpj,'.',''),'/',''),'-','') WHERE k.status='ativo' AND julianday('2025-12-31')-julianday(u.f)>90"),
    (AULA("disponibilizacao/compartilhamento"), 'Produto, mês e cidade {}', "SELECT count(*) FROM (SELECT DISTINCT i.produto_id, substr(n.emitida_em,1,7), c.cidade FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=n.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id WHERE n.situacao='emitida')"),
    (AULA("disponibilizacao/compartilhamento"), 'Com a cidade na tabela, {} linhas revelam', "SELECT count(*) FROM (SELECT 1 FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=n.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id WHERE n.situacao='emitida' GROUP BY i.produto_id, substr(n.emitida_em,1,7), c.cidade HAVING count(DISTINCT c.cnpj)=1)"),
    (AULA("disponibilizacao/compartilhamento"), 'a linha com menos gente tem {} clientes', "SELECT min(k) FROM (SELECT count(DISTINCT c.cnpj) k FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=n.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id WHERE n.situacao='emitida' GROUP BY i.produto_id, substr(n.emitida_em,1,7))"),
    (AULA("disponibilizacao/produto-de-dados"), 'Em {} dias úteis, a carga', "SELECT count(*) FROM cargas WHERE strftime('%w',dia) BETWEEN '1' AND '5'"),
    (AULA("disponibilizacao/produto-de-dados"), 'a carga terminou bem em {}:', "SELECT count(*) FROM cargas WHERE situacao='ok' AND strftime('%w',dia) BETWEEN '1' AND '5'"),
    (AULA("qualidade/dimensoes-da-qualidade"), 'Completude do CNPJ, {}%.', "SELECT replace(printf('%.1f',100.0*count(cnpj)/count(*)),'.',',') FROM crm_clientes"),
    (AULA("qualidade/dimensoes-da-qualidade"), 'Validade da cidade, {}%.', "SELECT replace(printf('%.1f',100.0*sum(cidade IN (SELECT cidade FROM erp_clientes))/count(*)),'.',',') FROM crm_clientes"),
    (AULA("qualidade/dimensoes-da-qualidade"), 'Atualidade, {}%.', "SELECT replace(printf('%.1f',100.0*sum(atualizado_em>='2025-01-01')/count(*)),'.',',') FROM crm_clientes"),
    (AULA("qualidade/dimensoes-da-qualidade"), 'Dos 94 contatos ativos com CNPJ, {} compraram', "SELECT count(*) FROM crm_clientes c WHERE status='ativo' AND cnpj IS NOT NULL AND EXISTS (SELECT 1 FROM erp_pedidos p JOIN erp_clientes e USING(cliente_id) WHERE e.cnpj=replace(replace(replace(c.cnpj,'.',''),'/',''),'-','') AND p.situacao='faturado' AND julianday('2025-12-31')-julianday(p.feito_em)<=90)"),
    (AULA("qualidade/perfil-dos-dados"), 'a média do C1 é {}.', "SELECT round(avg(temperatura),2) FROM caminhao_leituras WHERE caminhao='C1' AND temperatura>-900"),
    (AULA("qualidade/perfil-dos-dados"), 'ele se chama dispositivo em {} pedidos', "SELECT sum(json_extract(metadata,'$.dispositivo') IS NOT NULL) FROM loja_pedidos"),
    (AULA("qualidade/perfil-dos-dados"), 'A média de caixas mal se mexe com {} itens', 'SELECT count(*) FROM erp_itens_pedido WHERE quantidade>4'),
    (AULA("qualidade/testes-de-dados"), 'o terceiro falha com {}.', 'SELECT count(*) FROM (SELECT 1 FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*)>1)'),
    (AULA("qualidade/testes-de-dados"), 'Tire o filtro situacao e aparecem {} notas sem itens.', 'SELECT count(*) FROM erp_notas_fiscais WHERE nota_id NOT IN (SELECT nota_id FROM erp_itens_pedido WHERE nota_id IS NOT NULL)'),
    (AULA("qualidade/quarentena"), 'As linhas separadas somam R$ {},', "SELECT sum(CASE WHEN valor LIKE '%,%' THEN replace(replace(replace(replace(valor,'R$',''),' ',''),'.',''),',','.') ELSE replace(replace(valor,'R$',''),' ','') END) FROM planilha_devolucoes p WHERE data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9]' OR motivo IS NULL OR CAST(trim(replace(replace(upper(nota),'NF',''),'-','')) AS INTEGER) NOT IN (SELECT nota_id FROM erp_notas_fiscais) OR EXISTS (SELECT 1 FROM planilha_devolucoes q WHERE q.linha<p.linha AND q.data=p.data AND q.valor=p.valor AND CAST(trim(replace(replace(upper(q.nota),'NF',''),'-','')) AS INTEGER)=CAST(trim(replace(replace(upper(p.nota),'NF',''),'-','')) AS INTEGER))"),
    (AULA("qualidade/reconciliacao"), 'a loja online vendeu R$ {}.', "SELECT sum(total) FROM loja_pedidos WHERE date(criado_em,'-3 hours') BETWEEN '2025-11-01' AND '2025-11-30'"),
    (AULA("qualidade/reconciliacao"), 'o sistema de vendas registrou R$ {} em pedidos da loja', "SELECT sum(valor) FROM erp_pedidos WHERE canal='loja online' AND substr(feito_em,1,7)='2025-11'"),
    (AULA("qualidade/reconciliacao"), 'Pedidos não digitados −{}', 'SELECT sum(total) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("qualidade/reconciliacao"), 'Segunda digitação de 16 pedidos +{}', 'SELECT sum(valor) FROM (SELECT valor FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*)>1)'),
    (AULA("qualidade/reconciliacao"), 'No sistema de vendas {}', "SELECT sum(valor) FROM erp_pedidos WHERE canal='loja online'"),
    (AULA("qualidade/reconciliacao"), 'nos seis pedidos com problema, é de R$ {},', "SELECT sum(abs(coalesce(v,0)-total)) FROM loja_pedidos LEFT JOIN (SELECT pedido_loja, sum(valor) v FROM erp_pedidos GROUP BY 1) ON pedido_loja=numero WHERE date(criado_em,'-3 hours') BETWEEN '2025-11-01' AND '2025-11-30'"),
    (AULA("qualidade/qualidade-em-producao"), 'ela emitiu notas em {} dias', 'SELECT count(DISTINCT emitida_em) FROM erp_notas_fiscais'),
    (AULA("qualidade/qualidade-em-producao"), 'ela cresce entre {} e 1.691 linhas', "SELECT min(b.linhas-a.linhas) FROM cargas a JOIN cargas b ON b.dia=date(a.dia,'+1 day') WHERE a.situacao='ok' AND b.situacao='ok'"),
    (AULA("qualidade"), '24 itens, R$ {}', 'SELECT sum((i.quantidade-i.quantidade/10)*i.preco_unitario) FROM erp_itens_pedido i WHERE quantidade>4'),
    (AULA("mensageria/filas-e-logs"), '{} leituras chegaram juntas, às 14:38', "SELECT count(*) FROM caminhao_leituras WHERE caminhao='C2' AND recebida_em='2025-11-13 14:38:00'"),
    (AULA("mensageria/topicos-e-particoes"), 'recebeu {} pedidos da região Serra em 2025', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("mensageria/topicos-e-particoes"), 'São só {} clientes, e eles', 'SELECT count(DISTINCT cnpj) FROM loja_pedidos'),
    (AULA("mensageria/topicos-e-particoes"), 'o maior fez {} pedidos', 'SELECT max(n) FROM (SELECT count(*) n FROM loja_pedidos GROUP BY cnpj)'),
    (AULA("mensageria/topicos-e-particoes"), 'O dia mais cheio de 2025 na Serra teve {} pedidos', "SELECT max(n) FROM (SELECT count(*) n FROM loja_pedidos GROUP BY date(criado_em,'-3 hours'))"),
    (AULA("mensageria/topicos-e-particoes"), 'O CNPJ dá 147, {}, 105 e 156', 'SELECT count(*) FROM loja_pedidos WHERE substr(cnpj,-4)%4=1'),
    (AULA("mensageria/consumidores"), 'na região Serra teve {} pedidos na loja', "SELECT max(n) FROM (SELECT count(*) n FROM loja_pedidos GROUP BY date(criado_em,'-3 hours'))"),
    (AULA("mensageria/garantias-de-entrega"), 'O resultado é {} com zero', 'SELECT count(*) FROM loja_pedidos WHERE numero NOT IN (SELECT pedido_loja FROM erp_pedidos WHERE pedido_loja IS NOT NULL)'),
    (AULA("mensageria/garantias-de-entrega"), '{} com uma e', 'SELECT count(*) FROM (SELECT 1 FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*)=1)'),
    (AULA("mensageria/garantias-de-entrega"), 'com uma e {} com duas', 'SELECT count(*) FROM (SELECT 1 FROM erp_pedidos WHERE pedido_loja IS NOT NULL GROUP BY pedido_loja HAVING count(*)=2)'),
    (AULA("mensageria/esquemas-de-eventos"), 'os {} pedidos até 31 de agosto', "SELECT count(*) FROM loja_pedidos WHERE json_extract(metadata,'$.dispositivo') IS NOT NULL"),
    (AULA("mensageria/esquemas-de-eventos"), 'Os {} a partir de 2 de setembro', "SELECT count(*) FROM loja_pedidos WHERE json_extract(metadata,'$.aparelho') IS NOT NULL"),
    (AULA("mensageria/esquemas-de-eventos"), 'São {} pedidos pelo celular', "SELECT count(*) FROM loja_pedidos WHERE coalesce(json_extract(metadata,'$.dispositivo'),json_extract(metadata,'$.aparelho'))='celular'"),
    (AULA("mensageria/retencao-e-releitura"), 'O teste usou as {} leituras', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("mensageria/retencao-e-releitura"), 'com {} pedidos até o fim do ano', "SELECT count(*) FROM loja_pedidos WHERE date(criado_em,'-3 hours')>='2025-12-01'"),
    (AULA("mensageria/mensagens-com-erro"), '{} pedidos são deles', 'SELECT count(*) FROM loja_pedidos WHERE cnpj IN (SELECT cnpj FROM erp_clientes GROUP BY cnpj HAVING count(*)>1)'),
    (AULA("mensageria/mensagens-com-erro"), 'São {} com um código', 'SELECT count(*) FROM loja_pedidos WHERE cnpj IN (SELECT cnpj FROM erp_clientes GROUP BY cnpj HAVING count(*)=1)'),
    (AULA("streaming/tempo-do-evento"), 'Dos {} pedidos de 2025 na região Serra', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("streaming/tempo-do-evento"), '{} mudam de dia quando se esquece', "SELECT count(*) FROM loja_pedidos WHERE date(criado_em)<>date(criado_em,'-3 hours')"),
    (AULA("streaming/tempo-do-evento"), 'conversão, e {} mudam de mês', "SELECT count(*) FROM loja_pedidos WHERE strftime('%m',criado_em)<>strftime('%m',criado_em,'-3 hours')"),
    (AULA("streaming/tempo-do-evento"), '{} das 611 leituras do dia 13 chegaram em até 32 segundos', 'SELECT sum(round(86400*(julianday(recebida_em)-julianday(lida_em)))<=32) FROM caminhao_leituras'),
    (AULA("streaming/tempo-do-evento"), 'é a média de {} leituras feitas', "SELECT count(*) FROM (SELECT DISTINCT lida_em FROM caminhao_leituras WHERE caminhao='C2' AND recebida_em>='2025-11-13 14:30' AND recebida_em<'2025-11-13 14:40')"),
    (AULA("streaming/janelas"), '{} leituras, 16,3 graus', "SELECT count(DISTINCT lida_em) FROM caminhao_leituras WHERE caminhao='C2' AND temperatura>8"),
    (AULA("streaming/janelas"), '14:20 a 14:50 Só na deslizante {}', "SELECT replace(printf('%.1f',avg(t)),'.',',') FROM (SELECT DISTINCT lida_em, temperatura t FROM caminhao_leituras WHERE caminhao='C2' AND lida_em>='2025-11-13 14:20' AND lida_em<'2025-11-13 14:50')"),
    (AULA("streaming/dados-atrasados"), 'São {} leituras diferentes no dia', 'SELECT count(*) FROM (SELECT DISTINCT caminhao, lida_em FROM caminhao_leituras WHERE temperatura>-900)'),
    (AULA("streaming/dados-atrasados"), 'Com o relógio único, são {}.', 'WITH v AS (SELECT lida_em, max(lida_em) OVER (ORDER BY recebida_em, rowid ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS t FROM caminhao_leituras) SELECT sum(1440*(julianday(t)-julianday(lida_em))>10) FROM v'),
    (AULA("streaming/juncao-de-fluxos"), 'e {} foram digitados no ERP ao menos uma vez', 'SELECT count(*) FROM loja_pedidos WHERE numero IN (SELECT pedido_loja FROM erp_pedidos)'),
    (AULA("streaming/juncao-de-fluxos"), 'O fluxo tem {} digitações', 'SELECT count(*) FROM erp_pedidos WHERE pedido_loja IS NOT NULL'),
    (AULA("streaming/juncao-de-fluxos"), 'Saem {}, 62 e 6', "WITH e AS (SELECT l.numero, min(julianday(p.feito_em)-julianday(date(l.criado_em,'-3 hours'))) d FROM loja_pedidos l JOIN erp_pedidos p ON p.pedido_loja=l.numero GROUP BY l.numero) SELECT sum(d>1) FROM e"),
    (AULA("streaming/juncao-de-fluxos"), 'Saem 156, {} e 6', "WITH e AS (SELECT l.numero, min(julianday(p.feito_em)-julianday(date(l.criado_em,'-3 hours'))) d FROM loja_pedidos l JOIN erp_pedidos p ON p.pedido_loja=l.numero GROUP BY l.numero) SELECT sum(d>2) FROM e"),
    (AULA("streaming/juncao-de-fluxos"), 'Saem 156, 62 e {}.', "WITH e AS (SELECT l.numero, min(julianday(p.feito_em)-julianday(date(l.criado_em,'-3 hours'))) d FROM loja_pedidos l JOIN erp_pedidos p ON p.pedido_loja=l.numero GROUP BY l.numero) SELECT sum(d>3) FROM e"),
    (AULA("processamento-distribuido/do-mapreduce-ao-spark"), 'na frente, com {} pedidos', "SELECT count(*) FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE cidade='Santa Lívia'"),
    (AULA("processamento-distribuido/do-mapreduce-ao-spark"), '{} pares atravessaram a rede, um por pedido', 'SELECT count(*) FROM erp_pedidos'),
    (AULA("processamento-distribuido/do-mapreduce-ao-spark"), 'viajam {} pares no lugar', 'SELECT count(*) FROM (SELECT DISTINCT pedido_id%4, cidade FROM erp_pedidos JOIN erp_clientes USING(cliente_id))'),
    (AULA("processamento-distribuido/do-mapreduce-ao-spark"), 'cada pedido tem em média {} itens', "SELECT replace(printf('%.1f',1.0*count(*)/count(DISTINCT pedido_id)),'.',',') FROM erp_itens_pedido"),
    (AULA("processamento-distribuido/shuffle"), 'têm entre {} e 103 clientes', "SELECT min(n) FROM (SELECT count(DISTINCT cnpj) n FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE situacao<>'cancelado' GROUP BY strftime('%m',feito_em))"),
    (AULA("processamento-distribuido/shuffle"), 'têm entre 90 e {} clientes', "SELECT max(n) FROM (SELECT count(DISTINCT cnpj) n FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE situacao<>'cancelado' GROUP BY strftime('%m',feito_em))"),
    (AULA("processamento-distribuido/shuffle"), 'Somados, dão {}.', "SELECT count(*) FROM (SELECT DISTINCT cnpj, strftime('%m',feito_em) FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE situacao<>'cancelado')"),
    (AULA("processamento-distribuido/shuffle"), 'O número certo do ano é {}.', "SELECT count(DISTINCT cnpj) FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE situacao<>'cancelado'"),
    (AULA("processamento-distribuido/shuffle"), 'linhas, contra {} pedidos', "SELECT count(*) FROM erp_pedidos WHERE situacao<>'cancelado'"),
    (AULA("processamento-distribuido/shuffle"), 'O resultado é 88, {} e 2.822', 'SELECT count(*) FROM (SELECT DISTINCT pedido_id%4, cliente_id FROM erp_pedidos)'),
    (AULA("processamento-distribuido/juncoes-distribuidas"), 'A consulta devolve {} linhas', 'SELECT count(*) FROM erp_pedidos JOIN erp_clientes c USING(cliente_id) JOIN erp_clientes k ON k.cnpj=c.cnpj'),
    (AULA("processamento-distribuido/juncoes-distribuidas"), 'linhas e R$ {}. São 148', 'SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING(cliente_id) JOIN erp_clientes k ON k.cnpj=c.cnpj'),
    (AULA("processamento-distribuido/juncoes-distribuidas"), 'que somam R$ {}.', 'SELECT sum(valor) FROM erp_pedidos'),
    (AULA("processamento-distribuido/juncoes-distribuidas"), 'São {} pedidos contados duas vezes', 'SELECT count(*) FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE cnpj IN (SELECT cnpj FROM erp_clientes GROUP BY cnpj HAVING count(*)>1)'),
    (AULA("processamento-distribuido/juncoes-distribuidas"), 'duas vezes, e R$ {} que ninguém', 'SELECT sum(valor) FROM erp_pedidos JOIN erp_clientes USING(cliente_id) WHERE cnpj IN (SELECT cnpj FROM erp_clientes GROUP BY cnpj HAVING count(*)>1)'),
    (AULA("processamento-distribuido/juncoes-distribuidas"), '{} no lugar de 120, e uma', 'SELECT count(DISTINCT cnpj) FROM erp_clientes'),
    (AULA("processamento-distribuido/dados-desbalanceados"), '{} pedidos sem representante', 'SELECT count(*) FROM erp_pedidos WHERE representante_id IS NULL'),
    (AULA("processamento-distribuido/dados-desbalanceados"), 'Voltam {} pedidos', 'SELECT count(*) FROM erp_pedidos WHERE representante_id IS NOT NULL'),
    (AULA("processamento-distribuido/dados-desbalanceados"), 'pedidos e R$ {}, de um total', 'SELECT sum(valor) FROM erp_pedidos WHERE representante_id IS NOT NULL'),
    (AULA("processamento-distribuido/dados-desbalanceados"), 'Faltam R$ {}, que são', "SELECT sum(valor) FROM erp_pedidos WHERE canal='loja online'"),
    (AULA("processamento-distribuido/dados-desbalanceados"), 'O mês fica entre {} e 305', "SELECT min(n) FROM (SELECT count(*) n FROM erp_pedidos GROUP BY strftime('%m',feito_em))"),
    (AULA("processamento-distribuido/dados-desbalanceados"), 'O mês fica entre 187 e {}.', "SELECT max(n) FROM (SELECT count(*) n FROM erp_pedidos GROUP BY strftime('%m',feito_em))"),
    (AULA("processamento-distribuido/memoria-e-cache"), 'Somamos os {} itens do banco', 'SELECT count(*) FROM erp_itens_pedido'),
    (AULA("bancos-nosql/chave-valor"), 'Passamos por ela as {} leituras', 'SELECT count(*) FROM caminhao_leituras'),
    (AULA("bancos-nosql/chave-valor"), 'Elas viraram {} gravações', 'SELECT count(*) FROM (SELECT DISTINCT caminhao, lida_em FROM caminhao_leituras)'),
    (AULA("bancos-nosql/chave-valor"), 'porque {} eram repetidas', 'SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT caminhao, lida_em FROM caminhao_leituras)) FROM caminhao_leituras'),
    (AULA("bancos-nosql/documentos"), 'são {} pedidos com', 'SELECT count(*) FROM loja_pedidos'),
    (AULA("bancos-nosql/documentos"), 'pedidos com {} itens', "SELECT replace(printf('%,d',count(*)),',','.') FROM loja_pedidos, json_each(itens)"),
    (AULA("bancos-nosql/documentos"), 'O maior tem {} itens', 'SELECT max(json_array_length(itens)) FROM loja_pedidos'),
    (AULA("bancos-nosql/documentos"), 'itens e {} letras', 'SELECT max(length(itens)) FROM loja_pedidos'),
    (AULA("bancos-nosql/documentos"), 'Voltam {} celulares', "SELECT count(*) FROM loja_pedidos WHERE metadata->>'dispositivo'='celular'"),
    (AULA("bancos-nosql/documentos"), 'celulares, {} computadores e', "SELECT count(*) FROM loja_pedidos WHERE metadata->>'dispositivo'='computador'"),
    (AULA("bancos-nosql/documentos"), 'computadores e {} vazios', "SELECT count(*) FROM loja_pedidos WHERE metadata->>'dispositivo' IS NULL"),
    (AULA("bancos-nosql/documentos"), 'são {} celulares e', "SELECT count(*) FROM loja_pedidos WHERE coalesce(metadata->>'dispositivo',metadata->>'aparelho')='celular'"),
    (AULA("bancos-nosql/documentos"), 'celulares e {} computadores', "SELECT count(*) FROM loja_pedidos WHERE coalesce(metadata->>'dispositivo',metadata->>'aparelho')='computador'"),
    (AULA("bancos-nosql/documentos"), 'Os três são 120 ({} unidades)', "SELECT sum(value->>'quantidade') FROM loja_pedidos, json_each(itens) WHERE value->>'produto_id'=120"),
    (AULA("bancos-nosql/documentos"), '101 ({}) e 102', "SELECT sum(value->>'quantidade') FROM loja_pedidos, json_each(itens) WHERE value->>'produto_id'=101"),
    (AULA("bancos-nosql/documentos"), 'e 102 ({})', "SELECT sum(value->>'quantidade') FROM loja_pedidos, json_each(itens) WHERE value->>'produto_id'=102"),
    (AULA("bancos-nosql/documentos"), 'São {} pedidos. O distinct', "SELECT count(DISTINCT numero) FROM loja_pedidos, json_each(itens) WHERE value->>'produto_id'=116"),
    (AULA("bancos-nosql/colunas-largas"), 'Cada partição tem {} linhas', "SELECT count(DISTINCT lida_em) FROM caminhao_leituras WHERE caminhao='C1'"),
    (AULA("bancos-nosql/colunas-largas"), 'o banco traga {} leituras do C1', "SELECT count(*) FROM caminhao_leituras WHERE caminhao='C1'"),
    (AULA("bancos-nosql/colunas-largas"), 'leituras do C1 e {} do C2', "SELECT count(*) FROM caminhao_leituras WHERE caminhao='C2'"),
    (AULA("bancos-nosql/grafos"), 'São {} cadastros, e', 'SELECT (SELECT count(*) FROM erp_clientes) + count(*) FROM crm_clientes'),
    (AULA("bancos-nosql/grafos"), 'cadastros, e {} do CRM não têm CNPJ', "SELECT count(*) FROM crm_clientes WHERE coalesce(cnpj,'')=''"),
    (AULA("bancos-nosql/grafos"), 'outros 229 formam {} grupos', "SELECT count(*) FROM (SELECT cnpj FROM erp_clientes UNION SELECT replace(replace(replace(cnpj,'.',''),'/',''),'-','') FROM crm_clientes WHERE coalesce(cnpj,'')<>'')"),
    (AULA("bancos-nosql/series-temporais"), 'sobe de {} graus às 14h', "SELECT replace(max(temperatura),'.',',') FROM caminhao_leituras WHERE caminhao='C2' AND lida_em>='2025-11-13 14:00' AND lida_em<'2025-11-13 14:10'"),
    (AULA("bancos-nosql/series-temporais"), 'graus às 14h para {} na janela', "SELECT replace(max(temperatura),'.',',') FROM caminhao_leituras WHERE caminhao='C2' AND lida_em>='2025-11-13 14:40' AND lida_em<'2025-11-13 14:50'"),
    (AULA("bancos-nosql/series-temporais"), 'já estava em {} às 14h50', "SELECT replace(max(temperatura),'.',',') FROM caminhao_leituras WHERE caminhao='C2' AND lida_em>='2025-11-13 14:50' AND lida_em<'2025-11-13 15:00'"),
    (AULA("bancos-nosql/busca-textual"), 'Procure "congelado" nos {} produtos', 'SELECT count(*) FROM erp_produtos'),
    (AULA("bancos-nosql/grafos"), '1 cadastro {}', "SELECT count(*) FROM (SELECT count(*) n FROM (SELECT cnpj FROM erp_clientes UNION ALL SELECT replace(replace(replace(cnpj,'.',''),'/',''),'-','') FROM crm_clientes WHERE coalesce(cnpj,'')<>'') GROUP BY cnpj) WHERE n=1"),
    (AULA("bancos-nosql/grafos"), '2 cadastros {}', "SELECT count(*) FROM (SELECT count(*) n FROM (SELECT cnpj FROM erp_clientes UNION ALL SELECT replace(replace(replace(cnpj,'.',''),'/',''),'-','') FROM crm_clientes WHERE coalesce(cnpj,'')<>'') GROUP BY cnpj) WHERE n=2"),
    (AULA("bancos-nosql/grafos"), '3 cadastros {}', "SELECT count(*) FROM (SELECT count(*) n FROM (SELECT cnpj FROM erp_clientes UNION ALL SELECT replace(replace(replace(cnpj,'.',''),'/',''),'-','') FROM crm_clientes WHERE coalesce(cnpj,'')<>'') GROUP BY cnpj) WHERE n=3"),
    (AULA("infraestrutura/redes"), 'grava os {} itens de pedido do', "SELECT replace(printf('%,d',count(*)),',','.') FROM erp_itens_pedido"),
    (AULA("infraestrutura/kubernetes"), 'registra as {} cargas do ano', 'SELECT count(*) FROM cargas'),
    (AULA("infraestrutura/kubernetes"), 'cargas do ano: {} deram certo', "SELECT count(*) FROM cargas WHERE situacao='ok'"),
    (AULA("infraestrutura/kubernetes"), 'deram certo e {} falharam', "SELECT count(*) FROM cargas WHERE situacao<>'ok'"),
    (AULA("dataops/ambientes"), 'Foram {} clientes, com', 'SELECT count(*) FROM erp_clientes WHERE cliente_id%10=3'),
    (AULA("dataops/ambientes"), 'clientes, com {} pedidos inteiros', 'SELECT count(*) FROM erp_pedidos WHERE cliente_id%10=3'),
    (AULA("dataops/ambientes"), 'Havia {} notas canceladas', "SELECT count(*) FROM erp_notas_fiscais n JOIN erp_pedidos p USING(pedido_id) WHERE p.cliente_id%10=3 AND n.situacao='cancelada'"),
    (AULA("dataops/ambientes"), 'A primeira devolve {} pedidos', 'SELECT count(*) FROM erp_pedidos WHERE cliente_id%10=7'),
    (AULA("dataops/ci-cd"), 'Sumiram {} notas, da loja', "SELECT count(*) FROM erp_notas_fiscais n JOIN erp_pedidos p USING(pedido_id) WHERE n.situacao='emitida' AND p.representante_id IS NULL"),
    (AULA("dataops/ci-cd"), 'Apareceram {} notas.', "SELECT (SELECT count(*) FROM erp_notas_fiscais n JOIN erp_pedidos p USING(pedido_id) JOIN erp_clientes c USING(cliente_id) JOIN erp_clientes x ON x.cnpj=c.cnpj WHERE n.situacao='emitida')-(SELECT count(*) FROM erp_notas_fiscais WHERE situacao='emitida')"),
    (AULA("dataops/observabilidade"), 'Só as {} noites que deram certo', "SELECT count(*) FROM cargas WHERE situacao='ok'"),
    (AULA("dataops/observabilidade"), 'O alarme tocaria {} vezes', "SELECT count(*) FROM cargas WHERE situacao='ok' AND (julianday(terminou_em)-julianday(comecou_em))*1440>30"),
    (AULA("dataops/alertas"), 'São {} avisos em 311 noites', "SELECT count(*) FROM cargas WHERE situacao='ok' AND (julianday(terminou_em)-julianday(comecou_em))*1440>30"),
    (AULA("dataops/alertas"), 'São 46 falhas, e {} foram percebidas antes das 8h', "SELECT count(*) FROM cargas WHERE situacao='falhou' AND strftime('%w',dia) BETWEEN '1' AND '5' AND strftime('%H',percebida_em)<'08' AND date(percebida_em)=dia"),
    (AULA("dataops/niveis-de-servico"), 'A carga funcionou em {} dos 261 dias úteis', "SELECT count(*) FROM cargas WHERE situacao='ok' AND strftime('%w',dia) BETWEEN '1' AND '5'"),
    (AULA("dataops/incidentes"), 'São {}, de um total de 54', "WITH c AS (SELECT situacao s,lag(situacao) OVER (ORDER BY dia) a FROM cargas) SELECT count(*) FROM c WHERE s='falhou' AND a='falhou'"),
    (AULA("dataops/incidentes"), 'foi de {} horas. A mediana', "SELECT replace(round(avg((julianday(percebida_em)-julianday(comecou_em))*24),1),'.',',') FROM cargas WHERE situacao='falhou'"),
    (AULA("dataops"), 'foi ele quem descobriu {} das 54 falhas', "SELECT count(*) FROM cargas WHERE situacao='falhou' AND percebida_por LIKE 'Ot%'"),
    (AULA("desempenho-e-custo/plano-de-consulta"), 'Foram {} horas de carga no ano', "SELECT CAST(round(sum((julianday(terminou_em)-julianday(comecou_em))*24)) AS INTEGER) FROM cargas WHERE situacao='ok'"),
    (AULA("desempenho-e-custo/plano-de-consulta"), 'carga que falhou {} vezes em 2025', "SELECT count(*) FROM cargas WHERE situacao='falhou'"),
    (AULA("desempenho-e-custo/ler-menos-dados"), 'As duas devolvem {} notas', "SELECT count(*) FROM erp_notas_fiscais WHERE emitida_em>='2025-03-01' AND emitida_em<'2025-04-01'"),
    (AULA("desempenho-e-custo/ler-menos-dados"), 'notas e R$ {}, com as canceladas', "SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em>='2025-03-01' AND emitida_em<'2025-04-01'"),
    (AULA("desempenho-e-custo/reuso-de-resultados"), 'Os totais são R$ {} para a representante 21', "SELECT sum(valor) FROM erp_pedidos WHERE representante_id=21 AND substr(feito_em,1,7)='2025-03' AND situacao<>'cancelado'"),
    (AULA("desempenho-e-custo/reuso-de-resultados"), 'representante 21 e R$ {} para o 22', "SELECT sum(valor) FROM erp_pedidos WHERE representante_id=22 AND substr(feito_em,1,7)='2025-03' AND situacao<>'cancelado'"),
    (AULA("desempenho-e-custo/tamanho-das-maquinas"), 'procedimento noturno trabalhou {} horas', "SELECT CAST(round(sum((julianday(terminou_em)-julianday(comecou_em))*24)) AS INTEGER) FROM cargas WHERE situacao='ok'"),
    (AULA("desempenho-e-custo/custo-na-nuvem"), 'Foram {} em 2025', "SELECT count(*) FROM cargas WHERE situacao='falhou'"),
    (AULA("governanca/dono-do-dado"), 'Compraram em 90 dias {}', "SELECT count(*) FROM (SELECT DISTINCT c.cnpj FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-12-31','-90 day'))"),
    (AULA("governanca/dono-do-dado"), 'marcadas como ativas no CRM {}', "SELECT count(*) FROM crm_clientes WHERE status='ativo' AND replace(replace(replace(cnpj,'.',''),'/',''),'-','') IN (SELECT DISTINCT c.cnpj FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-12-31','-90 day'))"),
    (AULA("governanca/dono-do-dado"), 'sem par pelo CNPJ no CRM {}', "SELECT count(*) FROM (SELECT DISTINCT c.cnpj FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-12-31','-90 day')) WHERE cnpj NOT IN (SELECT replace(replace(replace(cnpj,'.',''),'/',''),'-','') FROM crm_clientes WHERE cnpj IS NOT NULL)"),
    (AULA("governanca/dono-do-dado"), 'Ativas no CRM, com CNPJ, sem compra {}', "SELECT count(*) FROM crm_clientes WHERE status='ativo' AND cnpj IS NOT NULL AND replace(replace(replace(cnpj,'.',''),'/',''),'-','') NOT IN (SELECT DISTINCT c.cnpj FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-12-31','-90 day'))"),
    (AULA("governanca/dono-do-dado"), 'marcadas como ativas, {} não eram', "SELECT count(*) FROM crm_clientes WHERE status='ativo' AND atualizado_em<'2025-01-01'"),
    (AULA("governanca/dono-do-dado"), 'Otávio notou {} falhas', "SELECT count(*) FROM cargas WHERE situacao='falhou' AND percebida_por='Otávio'"),
    (AULA("governanca/central-ou-federada"), 'são R$ {} e R$', "SELECT (SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao='emitida' AND substr(emitida_em,1,7)='2025-03')-(SELECT sum(valor) FROM devolucoes WHERE substr(lancada_em,1,7)='2025-03')"),
    (AULA("governanca/politicas"), 'Ele tem {} colunas, e 16', "SELECT count(*) FROM sqlite_master m, pragma_table_info(m.name) p WHERE m.type='table'"),
    (AULA("governanca/politicas"), 'No CRM, nenhum: {} têm 18', 'SELECT count(*) FROM crm_clientes WHERE length(cnpj)=18'),
    (AULA("governanca/metadados"), 'tem {} linhas e que nunca está vazia', 'SELECT count(situacao) FROM erp_pedidos'),
    (AULA("governanca/metadados"), 'Na lista da Aurora, {} das 76', "SELECT count(*) FROM sqlite_master m, pragma_table_info(m.name) p WHERE m.type='table' AND p.type='TEXT'"),
    (AULA("governanca/metadados"), 'São {} nomes.', "SELECT count(*) FROM (SELECT p.name FROM sqlite_master m, pragma_table_info(m.name) p WHERE m.type='table' GROUP BY 1 HAVING count(*)>1)"),
    (AULA("governanca/metadados"), '8 colunas e {} vazios', 'SELECT count(*) FROM erp_pedidos WHERE pedido_loja IS NULL'),
    (AULA("governanca/linhagem"), 'Dos R$ 14.698,72, R$ {} são as devoluções', "SELECT sum(valor) FROM devolucoes WHERE substr(lancada_em,1,7)='2025-03'"),
    (AULA("governanca/linhagem"), 'Notas: R$ {}.', "SELECT sum(valor) FROM erp_notas_fiscais WHERE situacao='emitida' AND substr(emitida_em,1,7)='2025-03'"),
    (AULA("governanca/linhagem"), 'e o segundo, R$ {}', "SELECT sum(valor) FROM erp_pedidos WHERE situacao<>'cancelado' AND substr(feito_em,1,7)='2025-03'"),
    (AULA("governanca/catalogo"), 'no lugar, voltam {} linhas', "SELECT count(*) FROM sqlite_master m, pragma_table_info(m.name) p WHERE m.type='table' AND (m.name LIKE '%client%' OR p.name LIKE '%client%')"),
    (AULA("governanca/glossario"), 'Com 120 dias, sobe para {}', "SELECT count(DISTINCT c.cnpj) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-12-31','-120 day')"),
    (AULA("governanca/glossario"), 'responder 90, 96, 104, {} ou', "SELECT count(DISTINCT c.cnpj) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-12-31','-180 day')"),
    (AULA("governanca/glossario"), '60 dá 97, 90 dá {}', "SELECT count(DISTINCT c.cnpj) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao<>'cancelado' AND p.feito_em>date('2025-10-31','-90 day') AND p.feito_em<='2025-10-31'"),
    (AULA("governanca/dados-mestres"), 'Empresas no ERP, pelo CNPJ {}', 'SELECT count(DISTINCT cnpj) FROM erp_clientes'),
    (AULA("governanca/dados-mestres"), 'Com par no CRM, pelo CNPJ {}', "SELECT count(*) FROM crm_clientes WHERE replace(replace(replace(cnpj,'.',''),'/',''),'-','') IN (SELECT cnpj FROM erp_clientes)"),
    (AULA("governanca/dados-mestres"), 'A cidade diverge em {}', "SELECT count(*) FROM crm_clientes k WHERE cidade <> (SELECT cidade FROM erp_clientes e WHERE e.cnpj=replace(replace(replace(k.cnpj,'.',''),'/',''),'-','') LIMIT 1)"),
    (AULA("seguranca/linhas-e-colunas"), 'Vendas que ela fez {}, R$', "SELECT count(*) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id = 21"),
    (AULA("seguranca/linhas-e-colunas"), '719, R$ {} Mais', "SELECT sum(valor) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id = 21"),
    (AULA("seguranca/linhas-e-colunas"), 'hoje são dela {}, R$', "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.representante_id = 21 AND p.representante_id IN (21, 23)"),
    (AULA("seguranca/linhas-e-colunas"), '964, R$ {} Todos', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.representante_id = 21 AND p.representante_id IN (21, 23)"),
    (AULA("seguranca/linhas-e-colunas"), 'pedidos dos clientes dela {}, R$', "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.representante_id = 21"),
    (AULA("seguranca/linhas-e-colunas"), '1.266, R$ {} A segunda', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.representante_id = 21"),
    (AULA("seguranca/linhas-e-colunas"), 'O que custa: {} pedidos da loja', "SELECT count(*) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id IS NULL"),
    (AULA("seguranca/linhas-e-colunas"), 'loja online, R$ {}, não têm', "SELECT sum(valor) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id IS NULL"),
    (AULA("seguranca/linhas-e-colunas"), 'Jonas passa de {} para zero', "SELECT count(*) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id = 23"),
    (AULA("seguranca/auditoria"), 'A Serra tem {} códigos', 'SELECT count(*) FROM erp_clientes'),
    (AULA("privacidade/dados-pessoais"), 'cada um dos {} clientes.', 'SELECT count(*) FROM (SELECT 1 FROM erp_clientes GROUP BY cidade, tipo, cadastrado_em HAVING count(*) = 1)'),
    (AULA("privacidade/dados-pessoais"), 'os {} contatos têm 106', 'SELECT count(*) FROM crm_clientes'),
    (AULA("privacidade/dados-pessoais"), '121 contatos têm {} nomes diferentes', 'SELECT count(DISTINCT contato) FROM crm_clientes'),
    (AULA("privacidade/dados-pessoais"), 'Com o ano, é {}', 'SELECT count(*) FROM (SELECT 1 FROM erp_clientes GROUP BY cidade, tipo, substr(cadastrado_em, 1, 4) HAVING count(*) = 1)'),
    (AULA("privacidade/dados-pessoais"), 'A menor delas tem {} clientes', 'SELECT min(n) FROM (SELECT count(*) AS n FROM erp_clientes GROUP BY cidade, tipo)'),
    (AULA("privacidade/mascaramento"), '{} cadastros não têm CNPJ', 'SELECT count(*) FROM crm_clientes WHERE cnpj IS NULL'),
    (AULA("privacidade/mascaramento"), 'A saída é {} 99', "SELECT count(*) FROM crm_clientes WHERE replace(replace(replace(cnpj,'.',''),'/',''),'-','') IN (SELECT cnpj FROM erp_clientes)"),
    (AULA("privacidade/anonimizacao"), 'A resposta é {}. São', "SELECT count(*) FROM (SELECT 1 FROM erp_pedidos WHERE situacao <> 'cancelado' GROUP BY date(feito_em), valor HAVING count(DISTINCT cliente_id) = 1)"),
    (AULA("privacidade/anonimizacao"), 'São {} pedidos ao todo', "SELECT count(*) FROM erp_pedidos WHERE situacao <> 'cancelado'"),
    (AULA("privacidade/anonimizacao"), 'pedidos cabem em {} combinações', "SELECT count(*) FROM (SELECT 1 FROM erp_pedidos WHERE situacao <> 'cancelado' GROUP BY substr(feito_em, 1, 7), round(valor / 100))"),
    (AULA("privacidade/anonimizacao"), 'combinações, e {} delas são de um cliente só', "SELECT count(*) FROM (SELECT 1 FROM erp_pedidos WHERE situacao <> 'cancelado' GROUP BY substr(feito_em, 1, 7), round(valor / 100) HAVING count(DISTINCT cliente_id) = 1)"),
    (AULA("privacidade/anonimizacao"), 'perdem-se {} clientes de 120', 'SELECT sum(n) FROM (SELECT count(*) AS n FROM erp_clientes GROUP BY cidade, tipo HAVING n < 5)'),
    (AULA("privacidade/anonimizacao"), 'ano de cadastro custaria {}.', 'SELECT sum(n) FROM (SELECT count(*) AS n FROM erp_clientes GROUP BY cidade, tipo, substr(cadastrado_em, 1, 4) HAVING n < 5)'),
    (AULA("privacidade/anonimizacao"), 'Jonas vendeu R$ {}.', "SELECT sum(valor) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id = 23"),
    (AULA("privacidade/anonimizacao"), 'O número verdadeiro é {}, os restaurantes', "SELECT count(*) FROM erp_clientes WHERE cidade = 'Santa Lívia' AND tipo = 'restaurante'"),
    (AULA("privacidade/anonimizacao"), 'Somam {} clientes de 120', "SELECT sum(n) FROM (SELECT count(*) AS n FROM erp_clientes GROUP BY cidade, tipo, cadastrado_em >= '2020' HAVING n < 5)"),
    (AULA("privacidade/retencao-e-descarte"), 'Compraram em 2025 {} Sem compra', "SELECT count(*) FROM crm_clientes WHERE replace(replace(replace(cnpj,'.',''),'/',''),'-','') IN (SELECT c.cnpj FROM erp_clientes c JOIN erp_pedidos p USING (cliente_id) WHERE p.situacao <> 'cancelado')"),
    (AULA("privacidade/retencao-e-descarte"), 'ficha mudada desde 2024 {} Sem CNPJ', "SELECT count(*) FROM crm_clientes WHERE atualizado_em >= '2024' AND cnpj IS NOT NULL AND replace(replace(replace(cnpj,'.',''),'/',''),'-','') NOT IN (SELECT c.cnpj FROM erp_clientes c JOIN erp_pedidos p USING (cliente_id) WHERE p.situacao <> 'cancelado')"),
    (AULA("privacidade/retencao-e-descarte"), 'São {} linhas, todas de 2024', "SELECT count(*) FROM crm_clientes WHERE status = 'prospecto' AND atualizado_em < date('2025-12-31', '-12 months')"),
    (AULA("dados-para-ml/ciclo-de-ml"), 'repetir a semana passada erra {} embalagens', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, avg(q) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 1 PRECEDING AND 1 PRECEDING) AS m FROM g) SELECT round(avg(abs(q - m)), 2) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/desvio-de-dados"), 'a média de quatro semanas errou {}, e', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, avg(q) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS m FROM g) SELECT round(avg(abs(q - m)), 2) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/ciclo-de-ml"), 'A média do ano erra {}, cerca', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, avg(q) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 99 PRECEDING AND 1 PRECEDING) AS m FROM g) SELECT round(avg(abs(q - m)), 2) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/ciclo-de-ml"), 'a média até ali {} casos', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, round(avg(q) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 99 PRECEDING AND 1 PRECEDING)) AS m FROM g) SELECT sum(q > m) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/ciclo-de-ml"), 'com a média, faltaram {} e', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, round(avg(q) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 99 PRECEDING AND 1 PRECEDING)) AS m FROM g) SELECT CAST(sum(max(q - m, 0)) AS INTEGER) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/ciclo-de-ml"), 'e sobraram {}. Com', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, round(avg(q) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 99 PRECEDING AND 1 PRECEDING)) AS m FROM g) SELECT CAST(sum(max(m - q, 0)) AS INTEGER) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/atributos"), 'A consulta agrupada devolve {} . Na', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id) SELECT count(*) FROM v WHERE s <= 50"),
    (AULA("dados-para-ml/atributos"), 'um mercado leva em média {} embalagens', "SELECT round(avg(i.quantidade), 2) FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.tipo = 'mercado'"),
    (AULA("dados-para-ml/atributos"), 'e um restaurante, {}. O', "SELECT round(avg(i.quantidade), 2) FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.tipo = 'restaurante'"),
    (AULA("dados-para-ml/rotulos"), '30 dias {} 60 dias', "SELECT count(*) FROM (SELECT DISTINCT cliente_id FROM erp_pedidos WHERE situacao <> 'cancelado' AND feito_em <= '2025-09-30' AND feito_em > date('2025-09-30', '-90 days')) b WHERE NOT EXISTS (SELECT 1 FROM erp_pedidos d WHERE d.cliente_id = b.cliente_id AND d.situacao <> 'cancelado' AND d.feito_em > '2025-09-30' AND d.feito_em <= date('2025-09-30', '+30 days'))"),
    (AULA("dados-para-ml/rotulos"), '60 dias {} 90 dias', "SELECT count(*) FROM (SELECT DISTINCT cliente_id FROM erp_pedidos WHERE situacao <> 'cancelado' AND feito_em <= '2025-09-30' AND feito_em > date('2025-09-30', '-90 days')) b WHERE NOT EXISTS (SELECT 1 FROM erp_pedidos d WHERE d.cliente_id = b.cliente_id AND d.situacao <> 'cancelado' AND d.feito_em > '2025-09-30' AND d.feito_em <= date('2025-09-30', '+60 days'))"),
    (AULA("dados-para-ml/rotulos"), 'São {} clientes que compraram entre julho', "SELECT count(DISTINCT cliente_id) FROM erp_pedidos WHERE situacao <> 'cancelado' AND feito_em <= '2025-09-30' AND feito_em > date('2025-09-30', '-90 days')"),
    (AULA("dados-para-ml/rotulos"), 'da região em 2025, {} foram cancelados', "SELECT count(*) FROM erp_pedidos WHERE situacao = 'cancelado'"),
    (AULA("dados-para-ml/rotulos"), 'de um total de {}.', "SELECT sum(i.quantidade) FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06'"),
    (AULA("dados-para-ml/conjuntos-de-treino"), 'mesma semana {} semana antes', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, lag(c, 0) OVER (PARTITION BY d ORDER BY s) AS c FROM g) SELECT printf('%.1f', avg(abs(q - c * 2.2))) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/conjuntos-de-treino"), 'semana antes {} A primeira', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), k AS (SELECT s, q, lag(c, 1) OVER (PARTITION BY d ORDER BY s) AS c FROM g) SELECT printf('%.2f', avg(abs(q - c * 2.2))) FROM k WHERE s BETWEEN 39 AND 50"),
    (AULA("dados-para-ml/conjuntos-de-treino"), 'com o cadastro de hoje, {} recebem', "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND p.representante_id <> c.representante_id"),
    (AULA("dados-para-ml/conjuntos-de-treino"), '21, Ivone {} 22', "SELECT count(*) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND p.representante_id <> c.representante_id AND c.representante_id = 21"),
    (AULA("dados-para-ml/feature-store"), 'Contar os pedidos cancelados {} Rodar', "WITH t AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(CASE WHEN p.situacao <> 'cancelado' THEN i.quantidade ELSE 0 END) AS a, sum(i.quantidade) AS b FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.feito_em >= '2025-01-06' GROUP BY 1, 2), g AS (SELECT x.s, e.produto_id AS d, coalesce(a, 0) AS a, coalesce(b, 0) AS b FROM (SELECT DISTINCT s FROM t) x CROSS JOIN erp_produtos e LEFT JOIN t ON t.s = x.s AND t.d = e.produto_id), k AS (SELECT s, avg(a) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS a, avg(b) OVER (PARTITION BY d ORDER BY s ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS b FROM g) SELECT count(*) FROM k WHERE s BETWEEN 4 AND 50 AND abs(a - b) > 0.0001"),
    (AULA("dados-para-ml/feature-store"), 'Mudam {} dos 22', "SELECT sum(a <> b) FROM (SELECT sum(i.quantidade) AS a, sum(CASE WHEN p.situacao <> 'cancelado' THEN i.quantidade ELSE 0 END) AS b FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.feito_em BETWEEN '2025-09-01' AND '2025-09-28' GROUP BY i.produto_id)"),
    (AULA("dados-para-ml/previsao-em-producao"), 'Média de {} , com', "SELECT replace(printf('%.1f', avg(n)), '.', ',') FROM (SELECT count(DISTINCT p.cliente_id * 1000 + i.produto_id) AS n FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em BETWEEN '2025-01-06' AND '2025-12-28' GROUP BY CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER))"),
    (AULA("dados-para-ml/desvio-de-dados"), '22 de dezembro +{}, +7,9', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), m AS (SELECT d, avg(q) AS m FROM g WHERE s < 39 GROUP BY d) SELECT replace(printf('%.1f', avg(q - m)), '.', ',') FROM g JOIN m USING (d) WHERE s = 48"),
    (AULA("dados-para-ml/desvio-de-dados"), '+5,8, +{} e +4,3', "WITH v AS (SELECT CAST((julianday(p.feito_em)-julianday('2025-01-06'))/7 AS INTEGER) AS s, i.produto_id AS d, sum(i.quantidade) AS q, count(DISTINCT p.cliente_id) AS c FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' AND p.feito_em >= '2025-01-06' GROUP BY 1, 2), sem AS (SELECT DISTINCT s FROM v), g AS (SELECT sem.s, e.produto_id AS d, coalesce(v.q, 0) AS q, coalesce(v.c, 0) AS c FROM sem CROSS JOIN erp_produtos e LEFT JOIN v ON v.s = sem.s AND v.d = e.produto_id), m AS (SELECT d, avg(q) AS m FROM g WHERE s < 39 GROUP BY d) SELECT replace(printf('%.1f', avg(q - m)), '.', ',') FROM g JOIN m USING (d) WHERE s = 49"),
    (AULA("dados-para-ml/desvio-de-dados"), 'Dezembro vendeu {} embalagens', "SELECT v FROM (SELECT substr(p.feito_em, 1, 7) AS mes, sum(i.quantidade) AS v FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' GROUP BY 1) WHERE mes = '2025-12'"),
    (AULA("dados-para-ml/desvio-de-dados"), 'contra uma média de {} : 39%', "SELECT CAST(round(avg(v)) AS INTEGER) FROM (SELECT substr(p.feito_em, 1, 7) AS mes, sum(i.quantidade) AS v FROM erp_pedidos p JOIN erp_itens_pedido i USING (pedido_id) WHERE p.situacao <> 'cancelado' GROUP BY 1) WHERE mes < '2025-12'"),
    (AULA("dados-para-ia/agentes-e-dados"), 'Todos os pedidos R$ {}', "SELECT sum(valor) FROM erp_pedidos WHERE feito_em LIKE '2025-03%'"),
    (AULA("dados-para-ia/agentes-e-dados"), 'Pedidos sem os cancelados R$ {}', "SELECT sum(valor) FROM erp_pedidos WHERE feito_em LIKE '2025-03%' AND situacao <> 'cancelado'"),
    (AULA("dados-para-ia/agentes-e-dados"), 'Notas emitidas R$ {}', "SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%' AND situacao = 'emitida'"),
    (AULA("dados-para-ia/agentes-e-dados"), 'Notas menos devoluções do mês R$ {}', "SELECT (SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%' AND situacao = 'emitida') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-03%')"),
    (AULA("dados-para-ia/agentes-e-dados"), 'Notas ligadas aos itens R$ {}', "SELECT sum(n.valor) FROM erp_notas_fiscais n JOIN erp_itens_pedido i USING (nota_id) WHERE n.emitida_em LIKE '2025-03%' AND n.situacao = 'emitida'"),
    (AULA("dados-para-ia/agentes-e-dados"), 'no pedido , dá R$ {}.', "SELECT sum(valor) FROM erp_pedidos WHERE situacao <> 'cancelado' AND representante_id = 21"),
    (AULA("dados-para-ia/agentes-e-dados"), 'do cliente , R$ {}, porque', "SELECT sum(p.valor) FROM erp_pedidos p JOIN erp_clientes c USING (cliente_id) WHERE p.situacao <> 'cancelado' AND c.representante_id = 21"),
    (AULA("dados-para-ia/agentes-e-dados"), 'confira: março de 2025 dá {}', "SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-03%'"),
    (AULA("dados-para-ia/agentes-e-dados"), 'digitadas em dezembro: R$ {}', "SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-11%' AND lancada_em LIKE '2025-12%'"),
    (AULA("dados-para-ia/ia-no-pipeline"), 'São {} linhas e', 'SELECT count(*) FROM planilha_devolucoes'),
    (AULA("dados-para-ia/ia-no-pipeline"), '{} jeitos de escrever , como', 'SELECT count(DISTINCT motivo) FROM planilha_devolucoes'),
    (AULA("dados-para-ia"), 'para o mesmo mês, de R$ {} a', "SELECT (SELECT sum(valor) FROM erp_notas_fiscais WHERE emitida_em LIKE '2025-03%' AND situacao = 'emitida') - (SELECT sum(valor) FROM devolucoes WHERE devolvida_em LIKE '2025-03%')"),
    (AULA("dados-para-ia"), 'a R$ {}.', "SELECT sum(valor) FROM erp_pedidos WHERE feito_em LIKE '2025-03%'"),
    (AULA("disponibilizacao/paineis"), '{} linhas', "SELECT count(*) FROM (SELECT DISTINCT n.emitida_em, c.cidade, pr.categoria, p.representante_id FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=n.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id JOIN erp_produtos pr ON pr.produto_id=i.produto_id WHERE n.situacao='emitida')"),
    (AULA("disponibilizacao/compartilhamento"), '{} linhas de congelados teriam um cliente só', "SELECT sum(n=1) FROM (SELECT count(DISTINCT p.cliente_id) n FROM erp_itens_pedido i JOIN erp_notas_fiscais nf ON nf.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=nf.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id JOIN erp_produtos pr ON pr.produto_id=i.produto_id WHERE nf.situacao='emitida' AND pr.categoria='Congelados' GROUP BY strftime('%Y-%m',nf.emitida_em), c.cidade, pr.produto_id)"),
    (AULA("qualidade/reconciliacao"), 'o ERP tem R$ {},', "SELECT sum(p.valor) FROM erp_pedidos p JOIN loja_pedidos l ON l.numero=p.pedido_loja WHERE strftime('%Y-%m',datetime(l.criado_em,'-3 hours'))='2025-11'"),
    (AULA("disponibilizacao/paineis"), 'Item de nota {}', "SELECT count(*) FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id WHERE n.situacao='emitida'"),
    (AULA("disponibilizacao/paineis"), 'Dia, cidade e categoria {}', "SELECT count(*) FROM (SELECT DISTINCT date(n.emitida_em), c.cidade, pr.categoria FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=n.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id JOIN erp_produtos pr ON pr.produto_id=i.produto_id WHERE n.situacao='emitida')"),
    (AULA("disponibilizacao/paineis"), 'Mês, cidade e categoria {}', "SELECT count(*) FROM (SELECT DISTINCT substr(n.emitida_em,1,7), c.cidade, pr.categoria FROM erp_itens_pedido i JOIN erp_notas_fiscais n ON n.nota_id=i.nota_id JOIN erp_pedidos p ON p.pedido_id=n.pedido_id JOIN erp_clientes c ON c.cliente_id=p.cliente_id JOIN erp_produtos pr ON pr.produto_id=i.produto_id WHERE n.situacao='emitida')"),
]


def em_portugues(numero):
    """1234 vira 1.234, e 1234.5 vira 1.234,50. Texto fica como está."""
    return numero if isinstance(numero, str) else (f"{numero:_.2f}" if isinstance(numero, float) else f"{numero:_}").replace(".", ",").replace("_", ".")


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


def maquina(chave, quantas):
    """A função da aula de particionamento. As consultas de NUMEROS_CITADOS podem usar maquina(chave, quantas)."""
    return int(hashlib.md5(str(chave).encode()).hexdigest(), 16) % quantas


class ComBanco(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.pasta)
        cls.arquivos = aurora.arquivos()
        (cls.pasta / "aurora.db").write_bytes(cls.arquivos["aurora.db"])
        cls.banco = sqlite3.connect(cls.pasta / "aurora.db")
        cls.banco.create_function("maquina", 2, maquina)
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

    def test_contas_do_frete_saem_dos_arquivos_da_transportadora(self):
        entregas = {}
        with zipfile.ZipFile(io.BytesIO(self.arquivos["aurora-csv.zip"])) as pacote:
            nomes = [n for n in pacote.namelist() if n.startswith("frete/")]
            for nome in nomes:
                cabecalho, *linhas = pacote.read(nome).decode("utf-8").splitlines()
                for linha in linhas:  # o valor é sempre a última coluna, com ponto na primeira versão e vírgula nas outras
                    entregas.setdefault(cabecalho, []).append(linha.replace(";", ",", linha.count(";") - 1).split(";" if ";" in linha else ","))
        versoes = [[float(e[-1].replace(",", ".")) for e in lista] for lista in entregas.values()]
        primeira, *_ = versoes
        com_barra = [e for lista in list(entregas.values())[1:] for e in lista]
        dias = [next(p for campo in e[:-1] for p in campo.split(",") if "/" in p) for e in com_barra]
        self.assertEqual([len(v) for v in versoes], [277, 168, 146])
        self.assertEqual(sum(d[:2] != d[3:5] and int(d[:2]) <= 12 for d in dias), 98)
        texto = so_texto(AULA("armazenamento/formatos-de-arquivo"))
        for trecho in (f"São {sum(map(len, versoes))} entregas e R$ {em_portugues(round(sum(map(sum, versoes)), 2))}", f"soma R$ {em_portugues(round(sum(primeira), 2))}",
                       f"aproveitou {len(primeira)} das 591 entregas", f"Das {len(dias)} entregas", "98 viram outro dia se lidas como mês/dia", f"Foram {len(nomes)} arquivos em 2025"):
            self.assertIn(trecho, texto)
        total, depois = sum(map(sum, versoes)), [v for versao in versoes[1:] for v in versao]
        with zipfile.ZipFile(io.BytesIO(self.arquivos["aurora-csv.zip"])) as pacote:  # os quatro arquivos que chegaram em julho
            julho = [float(l.split(";")[-1].replace(",", ".")) for n in nomes if n.startswith("frete/2025-07") for l in pacote.read(n).decode("utf-8").splitlines()[1:]]
        for aula, trecho in (("erros-e-logs", f"Na tabela {len(primeira)} R$ {em_portugues(round(sum(primeira), 2))}"),
                             ("erros-e-logs", f"Perdido sem aviso {len(depois)} R$ {em_portugues(round(sum(depois), 2))}"),
                             ("erros-e-logs", f"{len(julho)} entregas e R$ {em_portugues(round(sum(julho), 2))}"),
                             ("codigo-de-pipeline", f"São {len(nomes)} arquivos, {sum(map(len, versoes))} entregas e R$ {em_portugues(round(total, 2))}"),
                             ("python-para-dados", f"R$ {em_portugues(round(total, 2))} em {sum(map(len, versoes))} entregas")):
            self.assertIn(trecho, so_texto(AULA(f"engenharia-de-software/{aula}")))

    def test_numeros_citados_saem_do_banco(self):
        for arquivo, trecho, consulta in NUMEROS_CITADOS:
            with self.subTest(arquivo=arquivo, trecho=trecho):
                self.assertIn(trecho.format(em_portugues(self.um(consulta))), so_texto(arquivo))

    def test_cenas_usam_os_dados_do_banco(self):
        def lista(pagina, nome):
            texto = (construir.RAIZ / "conteudos" / pagina / "index.html").read_text(encoding="utf-8")
            return json.loads(re.search(rf"const {nome} = (\[.*?\]);", texto)[1])

        def minuto(t):
            return round(int(t[11:13]) * 60 + int(t[14:16]) + int(t[17:19]) / 60, 3)

        dia = "caminhao_leituras WHERE lida_em LIKE '2025-11-13%' AND temperatura > -900"
        graus = self.linhas(f"SELECT DISTINCT lida_em, temperatura FROM {dia} AND caminhao = 'C2' AND lida_em >= '2025-11-13 13:30' AND lida_em < '2025-11-13 15:00' ORDER BY 1")
        self.assertEqual(lista("streaming/janelas", "GRAUS"), [g for _, g in graus])
        leituras = self.linhas(f"SELECT caminhao, lida_em, min(recebida_em), temperatura FROM {dia} AND lida_em >= '2025-11-13 13:50' AND lida_em < '2025-11-13 15:29' GROUP BY caminhao, lida_em")
        self.assertEqual(sorted(lista("streaming/dados-atrasados", "LEITURAS")), sorted([c, minuto(l), minuto(r), g] for c, l, r, g in leituras))
        notas = self.linhas("SELECT nota_id, valor FROM erp_notas_fiscais WHERE situacao = 'emitida' AND emitida_em = '2025-12-09' ORDER BY 1")
        self.assertEqual(lista("orquestracao/idempotencia", "NOTAS"), [[n, round(v * 100)] for n, v in notas])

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
