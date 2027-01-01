"""Pix: geração e leitura do código 'copia e cola' (BR Code estático, padrão do Banco Central) e QR Code."""
from __future__ import annotations
import re
import uuid
from decimal import Decimal
from .validacao import cpf_valido, cnpj_valido, email_valido, apenas_digitos


def crc16_ccitt(texto: str) -> str:
    """CRC-16/CCITT-FALSE em hexadecimal maiúsculo (4 caracteres), exigido no fim do código Pix."""
    crc = 0xFFFF
    for b in texto.encode("utf-8"):
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def tipo_chave_pix(chave) -> str | None:
    """Devolve 'cpf', 'cnpj', 'email', 'telefone', 'aleatoria' ou None se não for chave válida."""
    c = str(chave or "").strip()
    if re.fullmatch(r"\+55\d{10,11}", c):
        return "telefone"
    if email_valido(c):
        return "email"
    if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", c):
        return "aleatoria"
    d = apenas_digitos(c)
    if len(d) == 11 and cpf_valido(d) and re.fullmatch(r"[\d.\-]+", c):
        return "cpf"
    if cnpj_valido(c) and len(re.sub(r"[^0-9A-Za-z]", "", c)) == 14:
        return "cnpj"
    return None


def gerar_chave_aleatoria() -> str:
    """Gera um UUID no formato de chave aleatória (apenas para testes: a chave real nasce no seu banco)."""
    return str(uuid.uuid4())


def _campo(id_: str, valor: str) -> str:
    return f"{id_}{len(valor):02d}{valor}"


def _sem_acento(t: str) -> str:
    from .formatacao import remover_acentos
    return remover_acentos(t)


def gerar_pix_copia_cola(chave: str, nome: str, cidade: str, valor=None, txid: str = "***", descricao: str = "") -> str:
    """Monta o Pix 'copia e cola' estático. valor=None deixa o pagador digitar. Nome até 25 e cidade até 15 caracteres."""
    if tipo_chave_pix(chave) is None:
        raise ValueError("Chave Pix inválida.")
    conta = _campo("00", "br.gov.bcb.pix") + _campo("01", chave.strip())
    if descricao:
        conta += _campo("02", _sem_acento(descricao)[:40])
    partes = [_campo("00", "01"), _campo("26", conta), _campo("52", "0000"), _campo("53", "986")]
    if valor is not None:
        v = Decimal(str(valor))
        if v <= 0:
            raise ValueError("O valor do Pix deve ser maior que zero.")
        partes.append(_campo("54", f"{v:.2f}"))
    partes += [_campo("58", "BR"), _campo("59", _sem_acento(nome).upper()[:25]),
               _campo("60", _sem_acento(cidade).upper()[:15]),
               _campo("62", _campo("05", re.sub(r"[^A-Za-z0-9]", "", txid)[:25] or "***"))]
    corpo = "".join(partes) + "6304"
    return corpo + crc16_ccitt(corpo)


def ler_tlv(texto: str) -> dict:
    """Lê campos no formato id(2)+tamanho(2)+valor e devolve {id: valor}."""
    saida, i = {}, 0
    while i + 4 <= len(texto):
        id_, tam = texto[i:i + 2], int(texto[i + 2:i + 4])
        saida[id_] = texto[i + 4:i + 4 + tam]
        i += 4 + tam
    return saida


def pix_copia_cola_valido(codigo: str) -> bool:
    """Confere o CRC16 do código Pix."""
    c = str(codigo or "").strip()
    return len(c) > 8 and c[-8:-4] == "6304" and crc16_ccitt(c[:-4]) == c[-4:].upper()


def ler_pix_copia_cola(codigo: str) -> dict:
    """Extrai chave, nome, cidade, valor e txid de um Pix 'copia e cola'. Levanta ValueError se o CRC não bater."""
    if not pix_copia_cola_valido(codigo):
        raise ValueError("Código Pix inválido (CRC não confere).")
    campos = ler_tlv(codigo.strip())
    conta = ler_tlv(campos.get("26", ""))
    return {"chave": conta.get("01"), "descricao": conta.get("02", ""), "nome": campos.get("59"), "cidade": campos.get("60"),
            "valor": Decimal(campos["54"]) if "54" in campos else None,
            "txid": ler_tlv(campos.get("62", "")).get("05")}


def gerar_qrcode_png(texto: str, caminho: str, tamanho_caixa: int = 8) -> str:
    """Grava um QR Code PNG com o texto (use com o Pix 'copia e cola'). Devolve o caminho."""
    import qrcode
    qrcode.make(texto, box_size=tamanho_caixa, border=2).save(caminho)
    return caminho
