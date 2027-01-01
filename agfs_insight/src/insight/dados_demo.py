"""Dados SIMULADOS para demonstração. Tudo aqui é fictício: empresas, valores, pessoas e documentos (os CPFs/CNPJs são gerados e válidos só no dígito verificador).
Determinístico: a mesma semente dá sempre os mesmos dados. Alguns defeitos de qualidade são plantados DE PROPÓSITO para o painel de Dados mostrar algo."""
from __future__ import annotations
import random
from datetime import date, timedelta

from . import catalogo, kpis
from .financeiro import meses, somar_meses
from .lgpd import hash_documento, mascarar

HOJE_PADRAO = date(2026, 12, 12)
INICIO = "2024-01"
CATEGORIAS = ["Alfa", "Beta", "Gama", "Delta", "Ômega", "Sigma", "Atlas", "Nova", "Prisma", "Vértice", "Aurora", "Pioneira"]
TIPOS_NOME = ["Mercearia", "Distribuidora", "Empório", "Consultoria", "Armazém", "Serviços", "Comercial", "Logística"]
CIDADES = [("São Paulo", "SP"), ("Campinas", "SP"), ("Santos", "SP"), ("Rio de Janeiro", "RJ"), ("Belo Horizonte", "MG"), ("Curitiba", "PR"), ("Porto Alegre", "RS")]
SEGMENTOS = {"Varejo": (2500, 24), "Atacado": (9000, 12), "Serviços": (4500, 24)}
SAZONALIDADE = [0.92, 0.95, 1.0, 1.0, 1.02, 0.98, 1.0, 1.03, 1.05, 1.08, 1.12, 1.2]      # jan..dez


def _cpf(rng: random.Random) -> str:
    n = [rng.randint(0, 9) for _ in range(9)]
    for _ in range(2):
        n.append((sum(v * w for v, w in zip(n, range(len(n) + 1, 1, -1))) * 10 % 11) % 10)
    return "".join(map(str, n))


def _cnpj(rng: random.Random) -> str:
    n = [rng.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    for pesos in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        r = sum(v * w for v, w in zip(n, pesos)) % 11
        n.append(0 if r < 2 else 11 - r)
    return "".join(map(str, n))


def gerar(repos: dict, segredo: str, semente: int = 42, hoje: date = HOJE_PADRAO) -> dict:
    """Cria clientes, lançamentos, orçamento, indicadores, medições, metas, planos, dicionário, regras e experimentos. Devolve um resumo."""
    rng = random.Random(semente)
    banco = repos["clientes"].banco
    with banco.transacao():
        # ----- clientes -----
        clientes = []
        i = 0
        for seg, (_, qtd) in SEGMENTOS.items():
            for _ in range(qtd):
                i += 1
                cid, uf = rng.choice(CIDADES)
                nome = f"{rng.choice(TIPOS_NOME)} {rng.choice(CATEGORIAS)} {i:02d} (simulado)"
                doc = _cnpj(rng) if seg != "Varejo" or rng.random() < 0.6 else _cpf(rng)
                email = f"contato{i:02d}@exemplo-{i:02d}.test"
                consent = rng.choice(["sim", "sim", "sim", "nao"])
                if i in (7, 19, 33, 41):
                    email = ""                           # defeito proposital: sem e-mail
                elif i in (12, 28, 50):
                    email = f"contato{i:02d}-exemplo.test"   # defeito proposital: e-mail inválido
                elif i in (22, 23):
                    email = "contato01@exemplo-01.test"      # defeito proposital: e-mail repetido
                if i in (5, 31):
                    consent = ""                         # defeito proposital: sem registro de consentimento
                c = repos["clientes"].inserir({"nome": nome, "documento": mascarar(doc), "documento_hash": hash_documento(doc, segredo), "segmento": seg, "cidade": cid, "uf": uf, "email": email, "consentimento": consent})
                clientes.append((c["id"], seg))
        # ----- lançamentos -----
        lanc = repos["lancamentos"]
        periodos = meses(INICIO, hoje.strftime("%Y-%m"))
        receitas_por_mes: dict[str, float] = {}
        for k, p in enumerate(periodos):
            ano, mes = int(p[:4]), int(p[5:7])
            cresc = 1.012 ** k
            sazon = SAZONALIDADE[mes - 1]
            total = 0.0
            for cid, seg in clientes:
                if rng.random() > 0.5:
                    continue
                base = SEGMENTOS[seg][0]
                valor = round(base * cresc * sazon * rng.uniform(0.75, 1.3), 2)
                limite_dia = hoje.day if (ano, mes) == (hoje.year, hoje.month) else 28          # nada de fatura emitida no futuro
                emissao = date(ano, mes, rng.randint(1, max(1, min(28, limite_dia))))
                prazo = 45 if seg == "Atacado" else 30
                venc = emissao + timedelta(days=prazo)
                sorte = rng.random()
                if sorte < 0.70:
                    pag = venc + timedelta(days=rng.randint(-3, 5))
                elif sorte < 0.90:
                    pag = venc + timedelta(days=rng.randint(10, 40))
                elif sorte < 0.95:
                    pag = venc + timedelta(days=rng.randint(60, 100))
                else:
                    pag = None                                           # nunca pagou
                if pag is not None and pag > hoje:
                    pag = None
                lanc.inserir({"data": emissao.isoformat(), "periodo": p, "tipo": "receita", "categoria": "Serviços" if seg == "Serviços" else "Vendas", "centro_custo": "Comercial",
                              "descricao": f"Fatura {p}-{cid:03d}", "valor": valor, "vencimento": venc.isoformat(), "pagamento": pag.isoformat() if pag else None, "cliente_id": cid, "criado_por": "carga_demo"})
                total += valor
            receitas_por_mes[p] = total
            fim_mes = date(ano, mes, 28)

            def despesa(cat, valor, desc, dia_venc=None, pago=True):
                venc = date(ano, mes, min(dia_venc or rng.randint(5, 25), 28))
                pag = venc if pago and venc <= hoje else None
                lanc.inserir({"data": date(ano, mes, 1).isoformat(), "periodo": p, "tipo": "despesa", "categoria": cat, "centro_custo": "Administrativo", "descricao": desc,
                              "valor": round(valor, 2), "vencimento": venc.isoformat(), "pagamento": pag.isoformat() if pag else None, "criado_por": "carga_demo"})
            despesa("Folha", 52000 * (1.005 ** k), f"Folha {p}", 28)
            despesa("Aluguel", 8500 * (1.0 + 0.04 * (k // 12)), f"Aluguel {p}", 10)
            despesa("Marketing", rng.uniform(5500, 11500), f"Campanhas {p}")
            despesa("Software", 4200 * (1.003 ** k), f"Licenças {p}", 15)
            despesa("Fornecedores", total * rng.uniform(0.26, 0.30), f"Fornecedores {p}", 20)
            despesa("Impostos", total * 0.065, f"Impostos {p}", 20)
            if rng.random() < 0.6:
                despesa("Outros", rng.uniform(1800, 5200), "" if rng.random() < 0.08 else f"Despesas diversas {p}")
            _ = fim_mes
        # defeitos propositais em lançamentos
        lanc.atualizar(lanc.listar(filtros={"tipo": "receita"}, limite=1, ordenar_por="id")[0]["id"], {"pagamento": "2023-12-01"})       # pagamento antes da emissão
        extra = lanc.listar(filtros={"tipo": "receita"}, limite=3, ordenar_por="id", deslocamento=5)
        lanc.atualizar(extra[0]["id"], {"valor": 0})
        lanc.atualizar(extra[1]["id"], {"valor": -150.0})
        # ----- fechamentos (meses fechados até out/2026) -----
        for p in meses(INICIO, "2026-10"):
            repos["fechamentos"].inserir({"periodo": p, "fechado_por": "fabio", "observacao": "Fechamento mensal (simulado)"})
        # ----- indicadores -----
        for cod, nome, area, defin, formula, un, sent, fonte, resp in catalogo.INDICADORES:
            repos["indicadores"].inserir({"codigo": cod, "nome": nome, "area": area, "definicao": defin, "formula": formula, "unidade": un, "sentido": sent, "fonte": fonte,
                                          "responsavel": resp, "frequencia": "mensal", "status": "ativo", "versao": 1, "criado_por": "beto", "aprovado_por": "marta", "aprovado_em": "2026-01-05 10:00:00"})
        repos["indicadores"].inserir({"codigo": "LTV", "nome": "Valor do cliente no tempo (LTV)", "area": "BI", "definicao": "", "formula": "", "unidade": "R$", "sentido": "maior", "fonte": "medicao",
                                      "responsavel": "", "frequencia": "mensal", "status": "rascunho", "versao": 1, "criado_por": "beto"})      # rascunho incompleto de propósito
        # ----- medições -----
        nps, churn, conv, sla, err = 54.0, 0.028, 0.19, 0.90, 0.14
        for p in periodos:
            nps = min(80, max(30, nps + rng.uniform(-1.5, 2.2)))
            churn = min(0.05, max(0.012, churn + rng.uniform(-0.002, 0.0015)))
            conv = min(0.3, max(0.12, conv + rng.uniform(-0.01, 0.012)))
            sla = min(0.99, max(0.8, sla + rng.uniform(-0.015, 0.02)))
            err = min(0.2, max(0.03, err + rng.uniform(-0.012, 0.005)))
            for cod, v in (("NPS", nps), ("CHURN", churn), ("CONVERSAO", conv), ("SLA_DADOS", sla), ("ERRO_PREVISAO", err)):
                repos["medicoes"].inserir({"indicador": cod, "periodo": p, "valor": round(v, 4), "fonte_dado": "Pesquisa e sistemas internos (simulado)", "criado_por": "carga_demo"})
        # ----- orçamento 2026 -----
        for p in meses("2026-01", "2026-12"):
            k = periodos.index(p)
            esperado = 138000 * (1.012 ** k) * SAZONALIDADE[int(p[5:7]) - 1]
            itens = [("receita", "Vendas", esperado * 0.7), ("receita", "Serviços", esperado * 0.3), ("despesa", "Folha", 52000 * (1.005 ** k)), ("despesa", "Aluguel", 8800), ("despesa", "Marketing", 8000),
                     ("despesa", "Software", 4300), ("despesa", "Fornecedores", esperado * 0.28), ("despesa", "Impostos", esperado * 0.065), ("despesa", "Outros", 3500)]
            for tipo, cat, v in itens:
                repos["orcamento"].inserir({"periodo": p, "tipo": tipo, "categoria": cat, "valor": round(v * rng.uniform(0.96, 1.04), 2), "versao": 1, "status": "aprovado",
                                            "criado_por": "paula", "aprovado_por": "fabio", "aprovado_em": "2025-12-15 09:00:00"})
        repos["orcamento"].inserir({"periodo": "2026-12", "tipo": "despesa", "categoria": "Marketing", "valor": 12000, "versao": 2, "status": "rascunho", "justificativa": "Campanha de fim de ano (proposta)", "criado_por": "paula"})
        # ----- metas (apenas aprovadas + um rascunho) -----
        ult = periodos[-3:]
        for p in ult:
            k = periodos.index(p)
            alvo_receita = 138000 * (1.012 ** k) * SAZONALIDADE[int(p[5:7]) - 1] * 1.04
            for cod, valor, resp in (("RECEITA", round(alvo_receita, 2), "gestor_financeiro"), ("INADIMPLENCIA", 0.08, "gestor_financeiro"), ("NPS", 65, "gerente_bi"), ("CHURN", 0.02, "gestor_planejamento"), ("CONVERSAO", 0.22, "gestor_planejamento")):
                repos["metas"].inserir({"indicador": cod, "periodo": p, "valor": valor, "responsavel": resp, "status": "aprovada", "criado_por": "paula", "aprovado_por": "marta", "aprovado_em": "2026-09-30 11:00:00"})
        repos["metas"].inserir({"indicador": "MARGEM", "periodo": "2026-12", "valor": 0.22, "responsavel": "gestor_financeiro", "status": "rascunho", "criado_por": "paula"})
        # ----- planos de ação -----
        planos = [("CONVERSAO/2026-11", "Revisar funil comercial com o time", "paula", "2026-12-05", "em_andamento"), ("INADIMPLENCIA/2026-11", "Régua de cobrança para títulos acima de 30 dias", "fabio", "2026-11-20", "aberta"),
                  ("NPS/2026-10", "Entrevistar 10 clientes detratores", "beto", "2026-12-20", "aberta"), ("CHURN/2026-11", "Programa de retenção para clientes de atacado", "paula", "2026-10-31", "em_andamento"),
                  ("RECEITA/2026-12", "Campanha de fim de ano", "paula", "2026-12-01", "concluida"), ("SLA_DADOS/2026-11", "Automatizar carga diária de vendas", "dani", "2027-01-15", "aberta")]
        for ref, acao, resp, prazo, st in planos:
            repos["planos_acao"].inserir({"referencia": ref, "acao": acao, "responsavel": resp, "prazo": prazo, "status": st, "criado_por": "paula"})
        # ----- experimentos (métricas calculadas pelo mesmo backtest que o sistema usa) -----
        from . import previsao, series as ser
        _, y = ser.serie_do_indicador("RECEITA", lanc.banco.consultar("SELECT * FROM lancamentos"), repos["medicoes"].banco.consultar("SELECT * FROM medicoes"), hoje, INICIO)
        for nome, modelo, st, obj in (("Receita: tendência linear", "tendencia_linear", "producao", "Previsão mensal de receita para o planejamento."), ("Receita: Holt", "holt", "validado", "Alternativa com suavização exponencial."),
                                      ("Receita: tendência sazonal", "tendencia_sazonal", "rascunho", "Teste de sazonalidade com poucos anos de histórico.")):
            comp = next(c for c in previsao.comparar(y, [modelo], janelas=6, h=1) if c["modelo"] == modelo)
            extra = {"aprovado_por": "beto", "aprovado_em": "2026-11-20"} if st == "producao" else {}
            repos["experimentos"].inserir({"nome": nome, "objetivo": obj, "serie": "RECEITA", "modelo": modelo, "horizonte": 1, "janelas": 6, "mae": comp["mae"], "rmse": comp["rmse"], "mape": comp["mape"],
                                           "baseline": comp["baseline"], "baseline_mape": comp["baseline_mape"], "status": st, "criado_por": "carla", **extra})
        # ----- dicionário e regras de qualidade -----
        for t, c, d, cl, bl, resp in catalogo.DICIONARIO:
            repos["dicionario"].inserir({"tabela": t, "coluna": c, "descricao": d, "classificacao": cl, "base_legal": bl, "responsavel_dado": resp, "criado_por": "dani"})
        for nome, t, c, tipo, par, lim, peso in catalogo.REGRAS_QUALIDADE:
            repos["regras_qualidade"].inserir({"nome": nome, "tabela": t, "coluna": c, "tipo": tipo, "parametro": par, "limite_minimo": lim, "peso": peso, "ativa": "sim", "criado_por": "dani"})
    return {"clientes": len(clientes), "lancamentos": repos["lancamentos"].contar(), "periodos": len(periodos), "receita_total": round(sum(receitas_por_mes.values()), 2)}


def criar_usuarios(gestor, senha: str) -> list[tuple[str, str, str]]:
    """Contas de demonstração (uma por perfil). A mesma senha para todas: use SOMENTE em demonstração."""
    contas = [("marta", "diretoria", "Marta (Diretoria)"), ("beto", "gerente_bi", "Beto (Gerente de BI)"), ("paula", "gestor_planejamento", "Paula (Gestora de Planejamento)"),
              ("dani", "gestor_dados", "Dani (Gestora de Dados)"), ("fabio", "gestor_financeiro", "Fábio (Gestor Financeiro)"), ("carla", "cientista_dados", "Carla (Cientista de Dados)"), ("admin", "admin", "Administração")]
    for login, perfil, _ in contas:
        gestor.criar(login, senha, perfil)
    return contas


def kpi(codigo, periodo, lancs, medicoes, hoje):      # atalho usado nos painéis
    return kpis.calcular(codigo, periodo, lancs, medicoes, hoje)


def ultimo_periodo_completo(hoje: date) -> str:
    return somar_meses(hoje.strftime("%Y-%m"), -1)
