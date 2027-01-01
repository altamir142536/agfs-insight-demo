"""Cria a pasta de um projeto novo, já com a estrutura padrão da empresa (janela, testes, build e CI).

Uso:  agfs-novo MeuApp --empresa "Minha Software House" --destino C:\\projetos"""
from __future__ import annotations
import argparse
import re
import shutil
from datetime import date
from pathlib import Path

MODELO = Path(__file__).parent / "modelos" / "projeto_modelo"
MODELO_MOVEL = Path(__file__).parent / "modelos" / "app_movel_flet"


def nome_pasta(nome: str) -> str:
    """Transforma o nome do projeto em nome de pasta/pacote seguro (minúsculas, sem acento)."""
    return re.sub(r"[^a-z0-9_]+", "_", nome.lower()).strip("_")


def criar_projeto(nome: str, destino: str = ".", empresa: str = "Minha Software House", descricao: str = "") -> str:
    """Copia o modelo para destino/<nome>, trocando os marcadores {{NOME}}, {{EMPRESA}}, {{PACOTE}}, {{ANO}} e {{DESCRICAO}}."""
    pasta = Path(destino) / nome_pasta(nome)
    if pasta.exists():
        raise FileExistsError(f"A pasta {pasta} já existe.")
    troca = {"{{NOME}}": nome, "{{EMPRESA}}": empresa, "{{PACOTE}}": nome_pasta(nome), "{{ANO}}": str(date.today().year),
             "{{DESCRICAO}}": descricao or f"Sistema {nome}"}
    for origem in MODELO.rglob("*"):
        rel = origem.relative_to(MODELO)
        alvo = pasta / str(rel).replace("{{PACOTE}}", nome_pasta(nome))
        if origem.is_dir():
            alvo.mkdir(parents=True, exist_ok=True)
            continue
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if origem.suffix == ".tpl":
            alvo = alvo.with_suffix("")
        if origem.suffix in (".tpl", ".md", ".txt", ".yml", ".toml", ".ini", ".iss", ".sh", ".bat", ".gitignore"):
            t = origem.read_text(encoding="utf-8")
            for k, v in troca.items():
                t = t.replace(k, v)
            alvo.write_text(t, encoding="utf-8")
        else:
            shutil.copy2(origem, alvo)
    if (pasta / "scripts" / "build_linux.sh").exists():
        (pasta / "scripts" / "build_linux.sh").chmod(0o755)
        (pasta / "scripts" / "build_macos.sh").chmod(0o755)
    return str(pasta)


def criar_app_movel(nome: str, destino: str = ".", empresa: str = "Minha Software House", tabela: str = "clientes", campos: tuple | list = ("nome",)) -> str:
    """Cria um aplicativo móvel em Flet (Android, iPhone, web) que consome a API criada com agfsdev.api.criar_app.

    O projeto leva uma cópia só do cliente REST (rest_agfsdev.py, sem dependências), não a biblioteca inteira.
    As telas do modelo NÃO foram testadas em aparelho: veja o README gerado.
    """
    if not re.fullmatch(r"[\w .&-]{1,60}", nome):
        raise ValueError("Nome do app: use letras, números, espaço, ponto, & e hífen (até 60 caracteres).")
    ident = re.compile(r"[a-z_][a-z0-9_]{0,62}")
    if not ident.fullmatch(tabela) or not campos or not all(ident.fullmatch(c) for c in campos):
        raise ValueError("Tabela e campos devem ser nomes em minúsculas, números e _ (começando por letra).")
    pasta = Path(destino) / nome_pasta(nome)
    if pasta.exists():
        raise FileExistsError(f"A pasta {pasta} já existe.")
    troca = {"{{NOME}}": nome, "{{EMPRESA}}": empresa, "{{ANO}}": str(date.today().year), "{{TABELA}}": tabela, "{{CAMPOS}}": repr(list(campos))}
    pasta.mkdir(parents=True)
    for origem in MODELO_MOVEL.iterdir():
        texto = origem.read_text(encoding="utf-8")
        for k, v in troca.items():
            texto = texto.replace(k, v)
        (pasta / (origem.stem if origem.suffix == ".tpl" else origem.name)).write_text(texto, encoding="utf-8")
    cliente = (Path(__file__).parent / "rest.py").read_text(encoding="utf-8")
    (pasta / "rest_agfsdev.py").write_text("# Cópia de agfsdev/rest.py (AGFSDev, licença MIT). Só biblioteca padrão.\n" + cliente, encoding="utf-8")
    return str(pasta)


def main(argv=None):
    """Linha de comando do agfs-novo."""
    ap = argparse.ArgumentParser(description="Cria um projeto novo no padrão da empresa.")
    ap.add_argument("nome"); ap.add_argument("--empresa", default="Minha Software House"); ap.add_argument("--destino", default=".")
    ap.add_argument("--descricao", default="")
    ap.add_argument("--movel", action="store_true", help="cria um app Flet para Android/web que consome a API (use com --tabela e --campos)")
    ap.add_argument("--qml", action="store_true", help="cria um projeto Qt Quick (QML) com Frontend e Backend (use com --tabela e --campos)")
    ap.add_argument("--tabela", default="clientes"); ap.add_argument("--campos", default="nome", help="campos separados por vírgula")
    a = ap.parse_args(argv)
    if a.qml:
        from agfsdev.projeto_qml import criar_projeto_qml
        print("Projeto QML criado em:", criar_projeto_qml(a.nome, a.destino, a.empresa, a.tabela, [c.strip() for c in a.campos.split(",") if c.strip()]))
    elif a.movel:
        print("App móvel criado em:", criar_app_movel(a.nome, a.destino, a.empresa, a.tabela, [c.strip() for c in a.campos.split(",") if c.strip()]))
    else:
        print("Projeto criado em:", criar_projeto(a.nome, a.destino, a.empresa, a.descricao))


if __name__ == "__main__":
    main()
