"""Telas de abertura (splash) e letras grandes, no estilo dos programas dos anos 90: nome do sistema em letras enormes,
barra de carregamento, créditos e cores de monitor antigo. Funciona no terminal, no HTML e (com PySide6) numa janela.

    from agfsdev.telas_abertura import letras_grandes, quadro_splash, splash_console
    print(letras_grandes("Cesta Boa"))                               # letras de bloco, 5x7 pontos
    splash_console("Cesta Boa", versao="2.0", empresa="AGFS Desenvolvimento", passos=["Abrindo banco", "Carregando menus"])

Estilos: "blocos" (cheio), "sombra" (com sombra, o clássico), "pontos" (matriz de pontos), "ascii" (só caracteres simples, para terminais sem Unicode).
Paletas de cor: "arco-iris", "fogo", "oceano", "fosforo" (verde de monitor), "ambar", "classico" (azul e amarelo), "sem" (sem cor).
Letras maiúsculas, números e alguns sinais; acentos são removidos (Ç vira C). Texto muito largo quebra em linhas por palavra.
Limites: o terminal precisa suportar UTF-8 e (para cor) códigos ANSI; no Windows antigo use o Windows Terminal ou o estilo "ascii" com "sem" cor.
"""
from __future__ import annotations

import html
import shutil
import sys
import time
import unicodedata
from typing import Callable

FONTE: dict[str, tuple[str, ...]] = {
    'A': ('01110', '10001', '10001', '11111', '10001', '10001', '10001'),
    'B': ('11110', '10001', '10001', '11110', '10001', '10001', '11110'),
    'C': ('01110', '10001', '10000', '10000', '10000', '10001', '01110'),
    'D': ('11110', '10001', '10001', '10001', '10001', '10001', '11110'),
    'E': ('11111', '10000', '10000', '11110', '10000', '10000', '11111'),
    'F': ('11111', '10000', '10000', '11110', '10000', '10000', '10000'),
    'G': ('01110', '10001', '10000', '10111', '10001', '10001', '01111'),
    'H': ('10001', '10001', '10001', '11111', '10001', '10001', '10001'),
    'I': ('01110', '00100', '00100', '00100', '00100', '00100', '01110'),
    'J': ('00111', '00010', '00010', '00010', '00010', '10010', '01100'),
    'K': ('10001', '10010', '10100', '11000', '10100', '10010', '10001'),
    'L': ('10000', '10000', '10000', '10000', '10000', '10000', '11111'),
    'M': ('10001', '11011', '10101', '10101', '10001', '10001', '10001'),
    'N': ('10001', '11001', '10101', '10011', '10001', '10001', '10001'),
    'O': ('01110', '10001', '10001', '10001', '10001', '10001', '01110'),
    'P': ('11110', '10001', '10001', '11110', '10000', '10000', '10000'),
    'Q': ('01110', '10001', '10001', '10001', '10101', '10010', '01101'),
    'R': ('11110', '10001', '10001', '11110', '10100', '10010', '10001'),
    'S': ('01111', '10000', '10000', '01110', '00001', '00001', '11110'),
    'T': ('11111', '00100', '00100', '00100', '00100', '00100', '00100'),
    'U': ('10001', '10001', '10001', '10001', '10001', '10001', '01110'),
    'V': ('10001', '10001', '10001', '10001', '10001', '01010', '00100'),
    'W': ('10001', '10001', '10001', '10101', '10101', '11011', '10001'),
    'X': ('10001', '10001', '01010', '00100', '01010', '10001', '10001'),
    'Y': ('10001', '10001', '01010', '00100', '00100', '00100', '00100'),
    'Z': ('11111', '00001', '00010', '00100', '01000', '10000', '11111'),
    '0': ('01110', '10001', '10011', '10101', '11001', '10001', '01110'),
    '1': ('00100', '01100', '00100', '00100', '00100', '00100', '01110'),
    '2': ('01110', '10001', '00001', '00010', '00100', '01000', '11111'),
    '3': ('11110', '00001', '00001', '01110', '00001', '00001', '11110'),
    '4': ('00010', '00110', '01010', '10010', '11111', '00010', '00010'),
    '5': ('11111', '10000', '11110', '00001', '00001', '10001', '01110'),
    '6': ('00110', '01000', '10000', '11110', '10001', '10001', '01110'),
    '7': ('11111', '00001', '00010', '00100', '01000', '01000', '01000'),
    '8': ('01110', '10001', '10001', '01110', '10001', '10001', '01110'),
    '9': ('01110', '10001', '10001', '01111', '00001', '00010', '01100'),
    ' ': ('00000', '00000', '00000', '00000', '00000', '00000', '00000'),
    '-': ('00000', '00000', '00000', '11111', '00000', '00000', '00000'),
    '.': ('00000', '00000', '00000', '00000', '00000', '01100', '01100'),
    '!': ('00100', '00100', '00100', '00100', '00100', '00000', '00100'),
    '&': ('01100', '10010', '10100', '01000', '10101', '10010', '01101'),
    '+': ('00000', '00100', '00100', '11111', '00100', '00100', '00000'),
    ':': ('00000', '01100', '01100', '00000', '01100', '01100', '00000'),
    "'": ('00100', '00100', '01000', '00000', '00000', '00000', '00000'),
    '_': ('00000', '00000', '00000', '00000', '00000', '00000', '11111'),
    '/': ('00001', '00001', '00010', '00100', '01000', '10000', '10000'),
    '?': ('01110', '10001', '00001', '00010', '00100', '00000', '00100'),
    '@': ('01110', '10001', '10111', '10101', '10111', '10000', '01110'),
    '#': ('01010', '01010', '11111', '01010', '11111', '01010', '01010'),
}
ESTILOS = ("blocos", "sombra", "pontos", "ascii")
PALETAS = {
    "arco-iris": (196, 202, 208, 214, 220, 226, 118, 46, 49, 51, 39, 21, 93, 129, 165, 201),
    "fogo": (52, 88, 124, 160, 196, 202, 208, 214, 220, 226, 227),
    "oceano": (17, 18, 19, 20, 21, 27, 33, 39, 45, 51, 87),
    "fosforo": (22, 28, 34, 40, 46, 82, 118),
    "ambar": (94, 130, 166, 172, 208, 214, 220),
    "classico": (21, 27, 33, 39, 45, 51, 226),
}
CORES_HTML = {"arco-iris": ("#ff3b30", "#ffcc00", "#34c759", "#0a84ff", "#bf5af2"), "fogo": ("#7a0000", "#ff3b00", "#ffd000"),
              "oceano": ("#001a66", "#0066ff", "#00e5ff"), "fosforo": ("#006600", "#00ff41"), "ambar": ("#7a4a00", "#ffb000"),
              "classico": ("#1c3dff", "#00d5ff", "#ffee00")}


def sem_acento(texto: str) -> str:
    """Tira os acentos (a fonte de pontos não os tem). Ex.: 'Ação' -> 'Acao'."""
    return "".join(c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn")


def _normalizar(texto: str) -> str:
    t = sem_acento(texto).upper()
    return "".join(c if c in FONTE else ("-" if c in "–—" else " ") for c in t)


def _largura_de(texto: str, espaco: int) -> int:
    return len(texto) * 5 + max(0, len(texto) - 1) * espaco


def quebrar_em_linhas(texto: str, largura: int = 80, espaco: int = 1, escala: int = 1) -> list[str]:
    """Divide o texto em linhas que cabem na largura (em colunas do terminal), quebrando entre palavras."""
    texto = _normalizar(texto).strip()
    maxc = max(1, (largura + espaco) // ((5 + espaco) * escala))
    linhas, atual = [], ""
    for palavra in texto.split():
        while len(palavra) > maxc:                     # palavra maior que a tela: corta
            if atual:
                linhas.append(atual)
                atual = ""
            linhas.append(palavra[:maxc])
            palavra = palavra[maxc:]
        candidata = f"{atual} {palavra}".strip()
        if len(candidata) <= maxc:
            atual = candidata
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas or [""]


def _matriz(linha: str, espaco: int) -> list[str]:
    """7 linhas de '0' e '1' para um texto de uma linha."""
    saida = ["" for _ in range(7)]
    for i, ch in enumerate(linha):
        for r in range(7):
            saida[r] += FONTE[ch][r] + ("0" * espaco if i < len(linha) - 1 else "")
    return saida


def letras_grandes(texto: str, estilo: str = "blocos", espaco: int = 1, largura: int = 80, escala: int = 1) -> str:
    """Desenha o texto com letras grandes (7 linhas de altura por linha de texto). `escala` 2 dobra a largura de cada ponto."""
    if estilo not in ESTILOS:
        raise ValueError(f"Estilo desconhecido: {estilo}. Use um de {ESTILOS}.")
    cheio, vazio = {"blocos": ("█", " "), "sombra": ("█", " "), "pontos": ("●", "·"), "ascii": ("#", " ")}[estilo]
    escala = max(1, min(int(escala), 3))
    blocos = []
    for linha in quebrar_em_linhas(texto, largura, espaco, escala):
        m = _matriz(linha, espaco)
        grade = []
        for r in range(7):
            grade.append("".join((cheio if b == "1" else vazio) * escala for b in m[r]))
        if estilo == "sombra":
            sombra = []
            for r in range(8):
                fonte_r = grade[r] if r < 7 else " " * len(grade[0])
                acima = grade[r - 1] if r > 0 else " " * len(grade[0])
                sombra.append("".join(f if f == cheio else ("░" if a == cheio else " ") for f, a in zip((fonte_r + " "), (" " + acima))))
            grade = sombra
        blocos.append("\n".join(l.rstrip() for l in grade))
    return "\n\n".join(blocos)


def colorir(texto: str, paleta: str = "arco-iris", direcao: str = "horizontal") -> str:
    """Pinta com códigos ANSI de 256 cores, em degradê. Paleta "sem" devolve o texto como está."""
    if paleta == "sem":
        return texto
    if paleta not in PALETAS:
        raise ValueError(f"Paleta desconhecida: {paleta}. Use uma de {tuple(PALETAS) + ('sem',)}.")
    cores = PALETAS[paleta]
    linhas = texto.split("\n")
    largura = max((len(l) for l in linhas), default=1) or 1
    saida = []
    for i, linha in enumerate(linhas):
        partes = []
        for j, c in enumerate(linha):
            if c == " ":
                partes.append(c)
                continue
            idx = int((j / largura if direcao == "horizontal" else i / max(1, len(linhas) - 1)) * (len(cores) - 1))
            partes.append(f"\033[38;5;{cores[idx]}m{c}")
        saida.append("".join(partes) + "\033[0m")
    return "\n".join(saida)


def _centro(linha: str, largura: int) -> str:
    return linha.center(largura) if len(linha) < largura else linha


def barra_progresso(percentual: float, largura: int = 40, cheio: str = "█", vazio: str = "░") -> str:
    """Barra de carregamento: [█████░░░░░]  50%"""
    p = max(0.0, min(100.0, float(percentual)))
    n = round(largura * p / 100)
    return f"[{cheio * n}{vazio * (largura - n)}] {p:3.0f}%"


def quadro_splash(nome: str, versao: str = "", subtitulo: str = "", empresa: str = "", rodape: str = "", percentual: float | None = None,
                  mensagem: str = "", estilo: str = "sombra", paleta: str = "sem", largura: int = 80, moldura: bool = True) -> str:
    """Monta UM quadro da tela de abertura (texto puro, com cor se pedida). `splash_console` mostra vários quadros em sequência."""
    ascii_ = estilo == "ascii"
    interno = max(20, largura - 4)
    corpo = letras_grandes(nome, estilo, largura=interno).split("\n")
    corpo = [_centro(l, interno) for l in corpo]
    if paleta != "sem":
        corpo = colorir("\n".join(corpo), paleta, "horizontal").split("\n")
        # as linhas coloridas têm tamanho visível igual ao original: a moldura é calculada sobre o texto sem cor
    extras = []
    if subtitulo:
        extras += ["", _centro(subtitulo, interno)]
    if versao:
        extras += [_centro(f"Versão {versao}", interno)]
    if percentual is not None:
        extras += ["", _centro(barra_progresso(percentual, min(40, interno - 10), "#" if ascii_ else "█", "-" if ascii_ else "░"), interno),
                   _centro(mensagem, interno)]
    if empresa or rodape:
        extras += [""] + [_centro(t, interno) for t in (empresa, rodape) if t]
    linhas = [""] + corpo + extras + [""]
    if not moldura:
        return "\n".join(linhas)
    h, v, tl, tr, bl, br = ("-", "|", "+", "+", "+", "+") if ascii_ else ("═", "║", "╔", "╗", "╚", "╝")
    saida = [tl + h * (interno + 2) + tr]
    for l in linhas:
        visivel = len(_sem_ansi(l))
        saida.append(f"{v} {l}{' ' * (interno - visivel)} {v}")
    saida.append(bl + h * (interno + 2) + br)
    return "\n".join(saida)


def _sem_ansi(texto: str) -> str:
    import re
    return re.sub(r"\033\[[0-9;]*m", "", texto)


def splash_console(nome: str, versao: str = "", subtitulo: str = "", empresa: str = "", rodape: str = "", passos: list[str] | None = None,
                   estilo: str = "sombra", paleta: str = "classico", atraso_s: float = 0.25, largura: int | None = None,
                   saida: Callable[[str], None] | None = None, dormir: Callable[[float], None] = time.sleep, limpar: bool = True) -> str:
    """Mostra a abertura no terminal: o nome grande e a barra de carregamento avançando por `passos`.

    Devolve o último quadro. Se a saída não for um terminal (ou `atraso_s` = 0), mostra só o quadro final, sem animação nem limpeza de tela.
    `passos` são mensagens como "Abrindo o banco de dados"; o programa de verdade deve fazer o trabalho entre uma mensagem e outra
    (use `splash_console` só para a parte visual, ou chame sua função dentro de `passos` usando `tarefas=`)."""
    largura = largura or max(60, min(100, shutil.get_terminal_size((80, 24)).columns))
    interativo = sys.stdout.isatty() and saida is None and atraso_s > 0
    escrever = saida or print
    passos = passos or []
    quadro = ""
    total = max(1, len(passos))
    sequencia = [(100.0 * i / total, p) for i, p in enumerate(passos, start=0)] + [(100.0, "Pronto!")] if passos else [(100.0, "Pronto!")]
    for pct, msg in (sequencia if interativo else sequencia[-1:]):
        quadro = quadro_splash(nome, versao, subtitulo, empresa, rodape, pct, msg, estilo, paleta if interativo or saida is None else "sem", largura)
        if interativo:
            if limpar:
                sys.stdout.write("\033[H\033[2J")
            escrever(quadro)
            dormir(atraso_s)
    if not interativo:
        escrever(quadro)
    return quadro


def pagina_splash(nome: str, subtitulo: str = "", versao: str = "", empresa: str = "", destino: str = "", segundos: int = 4, paleta: str = "classico") -> str:
    """Página HTML completa de abertura, com letras de pixel, fundo de monitor antigo e barra animada. Redireciona para `destino` depois de `segundos`.

    É uma página INDEPENDENTE (tem <style> próprio); não serve onde há política de segurança (CSP) que proíbe estilo embutido, como nas
    telas web do criar_app. Todo texto é escapado. `destino` deve ser um caminho do próprio site (começando com /) ou vazio."""
    if paleta not in CORES_HTML:
        raise ValueError(f"Paleta desconhecida: {paleta}.")
    if destino and not (destino.startswith("/") and not destino.startswith("//") and "\\" not in destino):
        raise ValueError("O destino deve ser um caminho do próprio site, como /app/.")
    cores = CORES_HTML[paleta]
    linhas = quebrar_em_linhas(nome, 40)
    pixels = []
    for linha in linhas:
        m = _matriz(linha, 1)
        celulas = []
        for r in range(7):
            for b in m[r]:
                celulas.append('<i class="p"></i>' if b == "1" else "<i></i>")
        pixels.append(f'<div class="grade" style="grid-template-columns:repeat({len(m[0])},1fr)">{"".join(celulas)}</div>')
    gradiente = ",".join(cores)
    refresh = f'<meta http-equiv="refresh" content="{int(segundos)};url={html.escape(destino)}">' if destino else ""
    e = html.escape
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh}
<title>{e(nome)}</title><style>
html,body{{margin:0;height:100%;background:#02020a;color:#d8e6ff;font-family:"Courier New",monospace}}
body{{display:flex;align-items:center;justify-content:center;background:radial-gradient(ellipse at center,#0b1030 0%,#02020a 75%)}}
.tela{{text-align:center;padding:24px;max-width:96vw;position:relative}}
.tela:after{{content:"";position:fixed;inset:0;pointer-events:none;background:repeating-linear-gradient(0deg,rgba(255,255,255,.04) 0 1px,transparent 1px 3px)}}
.grade{{display:grid;gap:2px;margin:0 auto 18px;width:min(90vw,900px)}}
.grade i{{display:block;aspect-ratio:1;background:transparent}}
.grade i.p{{background:linear-gradient(90deg,{gradiente});background-size:100vw 100%;box-shadow:0 0 6px rgba(120,200,255,.6)}}
h2{{font-weight:normal;letter-spacing:.3em;margin:6px 0}}
.barra{{width:min(80vw,420px);height:16px;margin:22px auto 8px;border:2px solid #7fa8ff;padding:2px;box-sizing:border-box}}
.barra b{{display:block;height:100%;width:0;background:repeating-linear-gradient(90deg,#00d5ff 0 10px,#02020a 10px 12px);animation:c {int(segundos)}s steps(20) forwards}}
@keyframes c{{to{{width:100%}}}}
small{{opacity:.7}}
</style></head><body><main class="tela">{"".join(pixels)}
<h2>{e(subtitulo)}</h2><div class="barra"><b></b></div><small>{e(("Versão " + versao + " · ") if versao else "")}{e(empresa)}</small>
{f'<p><small><a style="color:#7fa8ff" href="{e(destino)}">Pular</a></small></p>' if destino else ""}</main></body></html>"""
