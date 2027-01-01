"""Ajuda do AGFS Insight, montada com o módulo `agfsdev.ajuda` (AGFSDev 1.10). Os textos resumem os documentos da pasta docs/."""
from __future__ import annotations

from agfsdev.ajuda import Ajuda, Assistente, Topico

from . import __version__


def criar_ajuda() -> Ajuda:
    a = Ajuda([
        Topico("entrar", "Como entrar no sistema", "Abra o endereço do Insight, informe usuário e senha e toque em Entrar. Após 5 erros a conta é bloqueada por 15 minutos.", ["login", "acesso", "senha"], "Começando"),
        Topico("perfis", "Perfis e permissões", "Cada perfil vê só o que precisa: Gerente de BI, Gestor de Planejamento, Gestor de Dados, Gestor Financeiro e Cientista de Dados. Peça mudança de perfil ao administrador.", ["permissao", "perfil", "acesso negado"], "Começando"),
        Topico("importar", "Importar lançamentos de CSV, Excel ou OFX", "Use `insight importar arquivo --como USUARIO`. Por padrão é só uma simulação: nada é gravado até você usar --gravar. Linhas recusadas vão para um arquivo .recusadas.csv.", ["importacao", "extrato", "ofx", "csv"], "Dados"),
        Topico("kpis", "Indicadores e painéis", "Os painéis mostram os indicadores do seu perfil. Passe o mouse (ou toque) para ver a fórmula e a data dos dados.", ["kpi", "painel", "dashboard"], "Indicadores"),
        Topico("lgpd", "Dados pessoais (LGPD)", "O sistema oculta dados pessoais para quem não precisa deles e registra os acessos na auditoria. Isto é orientação técnica; consulte um profissional sobre a LGPD na sua empresa.", ["privacidade", "dados pessoais"], "Segurança"),
    ])
    a.adicionar_faq("Posso usar sem internet?", "Sim. O Insight roda no seu computador ou servidor; a internet só é necessária para acessá-lo de fora.")
    return a


def criar_assistente() -> Assistente:
    s = Assistente("Não consigo entrar", "p1")
    s.pergunta("p1", "O que aparece na tela?", [("Usuário ou senha incorretos", "p2"), ("Conta bloqueada", "s_bloq"), ("Outra coisa", "s_chamado")])
    s.pergunta("p2", "Você lembra da senha?", [("Sim, digitei certo", "s_bloq"), ("Não lembro", "s_admin")])
    s.solucao("s_bloq", "Aguarde ou peça desbloqueio", "Depois de 5 erros a conta fica bloqueada por 15 minutos. Se for urgente, o administrador pode desbloquear.")
    s.solucao("s_admin", "Peça uma nova senha", "Peça ao administrador para redefinir a sua senha.")
    s.solucao("s_chamado", "Fale com o suporte", "Mande uma mensagem ao suporte com o resumo abaixo.", chamado=True)
    return s


def texto_boas_vindas() -> str:
    return f"AGFS Insight {__version__}"
