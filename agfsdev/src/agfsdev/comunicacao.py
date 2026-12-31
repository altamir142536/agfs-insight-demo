"""E-mail (SMTP) e verificação de atualização do programa."""
from __future__ import annotations
import json
import mimetypes
import re
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
from pathlib import Path


def montar_email(de: str, para: str | list[str], assunto: str, texto: str, html: str | None = None, anexos: list[str] | None = None) -> EmailMessage:
    """Monta a mensagem (texto, HTML opcional e anexos) sem enviar."""
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = de, ", ".join([para] if isinstance(para, str) else para), assunto
    m.set_content(texto)
    if html:
        m.add_alternative(html, subtype="html")
    for a in anexos or []:
        p = Path(a)
        tipo = (mimetypes.guess_type(p.name)[0] or "application/octet-stream").split("/")
        m.add_attachment(p.read_bytes(), maintype=tipo[0], subtype=tipo[1], filename=p.name)
    return m


def enviar_email(servidor: str, porta: int, usuario: str, senha: str, mensagem: EmailMessage, seguranca: str = "starttls", timeout: int = 30) -> None:
    """Envia pelo servidor SMTP. seguranca: 'starttls' (porta 587), 'ssl' (porta 465) ou 'nenhuma' (só rede interna)."""
    ctx = ssl.create_default_context()
    if seguranca == "ssl":
        s = smtplib.SMTP_SSL(servidor, porta, timeout=timeout, context=ctx)
    else:
        s = smtplib.SMTP(servidor, porta, timeout=timeout)
    with s:
        if seguranca == "starttls":
            s.starttls(context=ctx)
        if usuario:
            s.login(usuario, senha)
        s.send_message(mensagem)


def versao_maior(nova: str, atual: str) -> bool:
    """Compara versões do tipo 1.2.3 (ignora sufixos como -beta)."""
    t = lambda v: tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0])[:4])  # noqa: E731
    return t(nova) > t(atual)


def verificar_atualizacao(url_json: str, versao_atual: str, timeout: int = 10) -> dict:
    """Lê um JSON publicado por você ({"versao": "1.2.0", "url": "...", "sha256": "...", "notas": "..."}) e diz se há versão nova.

    Devolve {'ha_nova': bool, ...dados do JSON}. Sem rede ou JSON inválido: {'ha_nova': False, 'erro': '...'}. Só aceite https em produção."""
    try:
        with urllib.request.urlopen(url_json, timeout=timeout) as r:  # noqa: S310
            d = json.loads(r.read().decode("utf-8"))
        return {"ha_nova": versao_maior(str(d["versao"]), versao_atual), **d}
    except Exception as e:  # noqa: BLE001
        return {"ha_nova": False, "erro": str(e)}
