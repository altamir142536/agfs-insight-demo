"""Acesso à API do servidor ({{NOME}}). Sem tela: pode ser testado no computador, sem celular.

Usa só a biblioteca padrão do Python (via rest_agfsdev.py), para o aplicativo ficar leve.
"""
from rest_agfsdev import ClienteREST, ErroDeRede, ErroHTTP

TABELA = "{{TABELA}}"
CAMPOS = {{CAMPOS}}          # nomes dos campos do formulário; devem existir na tabela do servidor


class ApiErro(Exception):
    """Erro já em português, pronto para mostrar ao usuário."""


class ApiTabela:
    def __init__(self, url_servidor: str, chave: str = "", tabela: str = TABELA, usuario: str = "", senha: str = ""):
        """Use `chave` (acesso de sistema) OU `usuario` + `senha` (login por usuário, com perfil)."""
        # No Android, use HTTPS. O Android recente bloqueia http:// sem criptografia por padrão.
        self.tabela = tabela
        self.usuario = usuario.strip().lower()
        if self.usuario:
            self._api = ClienteREST(url_servidor, timeout=15)
            resp = self._chamar(self._api.post, "/auth/login", {"login": self.usuario, "senha": senha})
            self._api = ClienteREST(url_servidor, token=resp.dados["token"], timeout=15)   # a senha não é guardada
        else:
            self._api = ClienteREST(url_servidor, cabecalhos={"X-API-Key": chave}, timeout=15)

    def _chamar(self, funcao, *args, **kw):
        try:
            return funcao(*args, **kw)
        except ErroHTTP as erro:
            status = erro.resposta.status
            detalhe = (erro.resposta.dados or {}).get("detail", "") if isinstance(erro.resposta.dados, dict) else ""
            if status == 401:
                raise ApiErro("Usuário, senha ou chave incorretos (ou sessão vencida).") from erro
            if status == 403:
                raise ApiErro("Seu perfil não tem permissão para esta ação.") from erro
            if status == 429:
                raise ApiErro("Muitas tentativas. Aguarde um minuto.") from erro
            if status == 404:
                raise ApiErro("Registro não encontrado.") from erro
            if status in (409, 422):
                raise ApiErro(str(detalhe) or "Dados recusados pelo servidor.") from erro
            raise ApiErro(f"O servidor respondeu com erro {status}.") from erro
        except ErroDeRede as erro:
            raise ApiErro("Sem conexão com o servidor. Verifique a internet e o endereço.") from erro

    def testar(self) -> bool:
        """Confere endereço e credenciais. Devolve True se estiver tudo certo."""
        self._chamar(self._api.get, f"/{self.tabela}", {"limite": 1})
        return True

    def sair(self) -> None:
        """Encerra a sessão no servidor (só vale para login por usuário)."""
        if self.usuario:
            try:
                self._chamar(self._api.post, "/auth/sair")
            except ApiErro:
                pass

    def listar(self, limite: int = 50, deslocamento: int = 0) -> dict:
        return self._chamar(self._api.get, f"/{self.tabela}", {"limite": limite, "deslocamento": deslocamento}).dados

    def criar(self, dados: dict) -> dict:
        return self._chamar(self._api.post, f"/{self.tabela}", dados).dados

    def atualizar(self, id_: int, dados: dict) -> dict:
        return self._chamar(self._api.put, f"/{self.tabela}/{int(id_)}", dados).dados

    def apagar(self, id_: int) -> None:
        self._chamar(self._api.delete, f"/{self.tabela}/{int(id_)}")
