"""Conteúdo inicial: catálogo de indicadores, dicionário de dados e regras de qualidade. Tudo editável depois pelas telas."""

INDICADORES = [
    # codigo, nome, area, definicao, formula, unidade, sentido, fonte, responsavel
    ("RECEITA", "Receita do mês", "Financeiro", "Valor faturado no mês, pelo regime de competência (data do lançamento).", "soma(valor) dos lançamentos tipo=receita no período", "R$", "maior", "calculado", "gestor_financeiro"),
    ("DESPESA", "Despesa do mês", "Financeiro", "Valor das despesas do mês, pelo regime de competência.", "soma(valor) dos lançamentos tipo=despesa no período", "R$", "menor", "calculado", "gestor_financeiro"),
    ("RESULTADO", "Resultado do mês", "Financeiro", "Receita menos despesa do mês.", "RECEITA - DESPESA", "R$", "maior", "calculado", "gestor_financeiro"),
    ("MARGEM", "Margem do mês", "Financeiro", "Quanto da receita sobra depois das despesas.", "RESULTADO / RECEITA", "%", "maior", "calculado", "gestor_financeiro"),
    ("INADIMPLENCIA", "Inadimplência", "Financeiro", "Dos títulos que venceram no mês e já estão vencidos, a parte (em valor) que continua sem pagamento.", "valor vencido e não pago / valor vencido no mês", "%", "menor", "calculado", "gestor_financeiro"),
    ("PMR", "Prazo médio de recebimento", "Financeiro", "Dias entre a emissão e o pagamento, ponderado pelo valor, dos títulos do mês já pagos.", "soma(valor x dias) / soma(valor)", "dias", "menor", "calculado", "gestor_financeiro"),
    ("CLIENTES_ATIVOS", "Clientes ativos", "BI", "Clientes com pelo menos uma receita no mês.", "contagem distinta de cliente_id nas receitas do mês", "un", "maior", "calculado", "gerente_bi"),
    ("TICKET_MEDIO", "Ticket médio", "BI", "Receita média por cliente ativo no mês.", "RECEITA / CLIENTES_ATIVOS", "R$", "maior", "calculado", "gerente_bi"),
    ("NPS", "Satisfação (NPS)", "BI", "Net Promoter Score da pesquisa mensal: % de promotores menos % de detratores.", "informado em medicoes pela área de relacionamento", "pts", "maior", "medicao", "gerente_bi"),
    ("CHURN", "Perda de clientes (churn)", "Planejamento", "Parte dos clientes que deixou de comprar no mês.", "clientes perdidos / clientes no início do mês", "%", "menor", "medicao", "gestor_planejamento"),
    ("CONVERSAO", "Conversão comercial", "Planejamento", "Das propostas feitas no mês, a parte que virou venda.", "vendas fechadas / propostas", "%", "maior", "medicao", "gestor_planejamento"),
    ("SLA_DADOS", "Entrega de dados no prazo", "Dados", "Parte das cargas de dados do mês que chegou dentro do prazo combinado.", "cargas no prazo / cargas previstas", "%", "maior", "medicao", "gestor_dados"),
    ("ERRO_PREVISAO", "Erro da previsão de receita", "Ciência de Dados", "Erro percentual médio (MAPE) da previsão de receita no mês.", "média(|real - previsto| / real)", "%", "menor", "medicao", "cientista_dados"),
]

DICIONARIO = [
    # tabela, coluna, descricao, classificacao, base_legal, responsavel
    ("clientes", "nome", "Razão social ou nome do cliente.", "pessoal", "Execução de contrato", "gestor_dados"),
    ("clientes", "documento", "CPF ou CNPJ, guardado apenas MASCARADO (o número inteiro não é gravado).", "pessoal", "Execução de contrato", "gestor_dados"),
    ("clientes", "documento_hash", "Impressão digital do documento (HMAC), usada só para achar duplicidade.", "pessoal", "Execução de contrato", "gestor_dados"),
    ("clientes", "email", "E-mail de contato.", "pessoal", "", "gestor_dados"),
    ("clientes", "consentimento", "Se o cliente consentiu receber comunicações de marketing (sim ou nao).", "interno", "", "gestor_dados"),
    ("clientes", "cidade", "Cidade do cliente.", "interno", "", "gestor_dados"),
    ("lancamentos", "valor", "Valor em reais.", "interno", "", "gestor_financeiro"),
    ("lancamentos", "data", "Data de competência (emissão).", "interno", "", "gestor_financeiro"),
    ("lancamentos", "vencimento", "Data de vencimento do título.", "interno", "", "gestor_financeiro"),
    ("lancamentos", "pagamento", "Data do pagamento. Vazio = em aberto.", "interno", "", "gestor_financeiro"),
    ("lancamentos", "cliente_id", "Cliente da receita.", "interno", "", "gestor_financeiro"),
    ("orcamento", "valor", "Valor orçado do período e categoria.", "interno", "", "gestor_planejamento"),
]

REGRAS_QUALIDADE = [
    # nome, tabela, coluna, tipo, parametro, limite_minimo, peso
    ("Cliente com nome", "clientes", "nome", "completude", "", 100, 2),
    ("Cliente com documento", "clientes", "documento_hash", "completude", "", 98, 2),
    ("Cliente com e-mail", "clientes", "email", "completude", "", 95, 1),
    ("E-mail em formato válido", "clientes", "email", "email", "", 98, 1),
    ("E-mail sem repetição", "clientes", "email", "unicidade", "", 99, 1),
    ("Consentimento informado", "clientes", "consentimento", "completude", "", 100, 2),
    ("Lançamento com valor positivo", "lancamentos", "valor", "positivo", "", 100, 3),
    ("Pagamento não antes da emissão", "lancamentos", "data", "ordem", "data<=pagamento", 100, 3),
    ("Lançamento com descrição", "lancamentos", "descricao", "completude", "", 95, 1),
    ("Lançamento com categoria", "lancamentos", "categoria", "completude", "", 100, 2),
    ("Lançamentos recentes (até 35 dias)", "lancamentos", "data", "atualidade", "35", 100, 2),
    ("Metas com responsável", "metas", "responsavel", "completude", "", 100, 1),
    ("Indicador com responsável", "indicadores", "responsavel", "completude", "", 100, 2),
    ("Indicador com definição", "indicadores", "definicao", "completude", "", 100, 2),
]
