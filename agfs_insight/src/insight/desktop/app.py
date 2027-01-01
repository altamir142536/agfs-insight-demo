"""AGFS Insight Desktop: janela Qt Quick (QML) que consome a API do Insight. Os controles continuam no servidor.

  insight desktop --url http://127.0.0.1:8000

Mostra lançamentos, indicadores e metas, com login por usuário. O que cada perfil vê e pode fazer é decidido pelo servidor;
a janela só mostra a resposta. Requer PySide6 (pip install PySide6) e a AGFSDev 1.9+.
"""
from __future__ import annotations
from pathlib import Path

PASTA_QML = str(Path(__file__).parent)
MODULO = "InsightDesktop"


def executar(url: str = "http://127.0.0.1:8000") -> int:
    """Abre a janela. Devolve o código de saída."""
    try:
        from agfsdev.qt import qml
        from agfsdev.qt.qml import ModeloAPI, ModeloLista  # noqa: F401  (registra os tipos no QML)
    except ImportError as erro:
        raise SystemExit("O aplicativo desktop precisa do PySide6 e da AGFSDev 1.9+: pip install PySide6") from erro
    if not url.startswith(("http://", "https://")):
        raise SystemExit("A URL deve começar com http:// ou https://")
    if url.startswith("http://") and not any(h in url for h in ("127.0.0.1", "localhost", "[::1]")):
        print("ATENÇÃO: http sem criptografia fora da sua máquina expõe a senha. Use HTTPS.")
    return qml.executar_qml(PASTA_QML, MODULO, "Main", nome_app="AGFS Insight", organizacao="AGFS Desenvolvimento", propriedades={"urlApi": url})
