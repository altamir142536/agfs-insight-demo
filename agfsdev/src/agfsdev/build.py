"""Construção de executáveis a partir do código Python (empacotamento, compilação e instaladores).

Uso:  agfs-build --entrada main.py --nome MeuApp --versao 1.0.0 [--modo pyinstaller|nuitka|deploy] [--icone icone.ico]

Em Python, a 'compilação e linkedição' é feita por ferramentas de empacotamento:
  - pyinstaller: junta o interpretador e as bibliotecas em um executável (rápido, o mais usado);
  - nuitka:      traduz o código para C e compila e liga (linka) com um compilador C: mais rápido e mais difícil de copiar;
  - deploy:      pyside6-deploy, a ferramenta oficial do Qt (usa o Nuitka por baixo).
O executável é feito para o sistema em que você roda o comando: compile no Windows para ter .exe, no Linux para Linux, no macOS para macOS."""
from __future__ import annotations
import argparse
import hashlib
import platform
import subprocess
import sys
import zipfile
from pathlib import Path


def sistema() -> str:
    """'windows', 'linux' ou 'macos'."""
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")


def compilar_recursos(pasta: str = ".") -> list[str]:
    """Converte arquivos do Qt Designer (.ui) e de recursos (.qrc) em módulos Python (pyside6-uic e pyside6-rcc)."""
    gerados = []
    for ui in Path(pasta).rglob("*.ui"):
        saida = ui.with_name(f"ui_{ui.stem}.py")
        subprocess.run(["pyside6-uic", str(ui), "-o", str(saida)], check=True)
        gerados.append(str(saida))
    for qrc in Path(pasta).rglob("*.qrc"):
        saida = qrc.with_name(f"rc_{qrc.stem}.py")
        subprocess.run(["pyside6-rcc", str(qrc), "-o", str(saida)], check=True)
        gerados.append(str(saida))
    return gerados


def comando_pyinstaller(entrada: str, nome: str, icone: str | None = None, uma_pasta: bool = False, console: bool = False,
                        dados: list[str] | None = None, saida: str = "dist", excluir: list[str] | None = None) -> list[str]:
    """Monta a linha de comando do PyInstaller."""
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--name", nome, "--distpath", saida, "--workpath", "build/pyi",
           "--specpath", "build"]
    for outro in ("PyQt5", "PyQt6", "PySide2", *(excluir or [])):          # o PyInstaller não aceita dois pacotes Qt no mesmo programa
        cmd += ["--exclude-module", outro]
    cmd.append("--onedir" if uma_pasta else "--onefile")
    cmd.append("--console" if console else "--windowed")
    if icone:
        cmd += ["--icon", str(Path(icone).resolve())]
    sep = ";" if sistema() == "windows" else ":"
    for d in dados or []:
        origem, _, destino = d.partition("=")
        cmd += ["--add-data", f"{Path(origem).resolve()}{sep}{destino or origem}"]
    return cmd + [str(Path(entrada).resolve())]


def comando_nuitka(entrada: str, nome: str, versao: str = "1.0.0", icone: str | None = None, console: bool = False,
                   dados: list[str] | None = None, saida: str = "dist", uma_pasta: bool = False) -> list[str]:
    """Monta a linha de comando do Nuitka (precisa de um compilador C: MSVC ou MinGW no Windows, gcc no Linux, Xcode no macOS)."""
    cmd = [sys.executable, "-m", "nuitka", "--standalone" if uma_pasta else "--onefile", "--enable-plugin=pyside6", f"--output-dir={saida}",
           f"--output-filename={nome}", f"--product-name={nome}", f"--product-version={versao}", "--assume-yes-for-downloads"]
    if not console:
        cmd.append("--windows-console-mode=disable" if sistema() == "windows" else "--disable-console") if sistema() == "windows" else None
    if icone and sistema() == "windows":
        cmd.append(f"--windows-icon-from-ico={icone}")
    for d in dados or []:
        origem, _, destino = d.partition("=")
        cmd.append(f"--include-data-dir={origem}={destino or origem}" if Path(origem).is_dir() else f"--include-data-files={origem}={destino or origem}")
    return cmd + [str(entrada)]


def sha256(caminho: str) -> str:
    """Hash SHA-256 de um arquivo, para conferir a integridade da entrega."""
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def empacotar_zip(caminho_exec: str, nome: str, versao: str, saida: str = "dist") -> str:
    """Cria NOME-VERSAO-SISTEMA.zip com o executável (ou pasta) e um arquivo .sha256 para conferência."""
    p = Path(caminho_exec)
    alvo = Path(saida) / f"{nome}-{versao}-{sistema()}.zip"
    with zipfile.ZipFile(alvo, "w", zipfile.ZIP_DEFLATED) as z:
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_file():
                    z.write(f, Path(nome) / f.relative_to(p))
        else:
            z.write(p, p.name)
    Path(str(alvo) + ".sha256").write_text(f"{sha256(str(alvo))}  {alvo.name}\n", encoding="utf-8")
    return str(alvo)


def localizar_saida(nome: str, saida: str = "dist") -> str | None:
    """Acha o executável gerado (nome, nome.exe ou nome.app/pasta)."""
    for c in (f"{nome}.exe", nome, f"{nome}.app", f"{nome}.bin"):
        if (Path(saida) / c).exists():
            return str(Path(saida) / c)
    return None


def construir(entrada: str, nome: str, versao: str = "1.0.0", modo: str = "pyinstaller", icone: str | None = None, uma_pasta: bool = False,
              console: bool = False, dados: list[str] | None = None, saida: str = "dist", so_mostrar: bool = False,
              excluir: list[str] | None = None) -> str | None:
    """Executa o ciclo completo: recursos Qt, empacotamento, zip e hash. Com so_mostrar=True apenas imprime o comando."""
    if modo == "pyinstaller":
        cmd = comando_pyinstaller(entrada, nome, icone, uma_pasta, console, dados, saida, excluir)
    elif modo == "nuitka":
        cmd = comando_nuitka(entrada, nome, versao, icone, console, dados, saida, uma_pasta)
    elif modo == "deploy":
        cmd = ["pyside6-deploy", str(entrada), "--name", nome, "-f"]
    else:
        raise ValueError("Modo desconhecido: use pyinstaller, nuitka ou deploy.")
    print("Comando:", " ".join(cmd))
    if so_mostrar:
        return None
    compilar_recursos(str(Path(entrada).parent))
    Path(saida).mkdir(exist_ok=True)
    subprocess.run(cmd, check=True)
    exe = localizar_saida(nome, saida)
    if not exe:
        raise FileNotFoundError("O executável não foi encontrado na pasta de saída.")
    z = empacotar_zip(exe, nome, versao, saida)
    print(f"Pronto: {exe}\nZip: {z}")
    return z


def main(argv=None):
    """Linha de comando do agfs-build."""
    ap = argparse.ArgumentParser(description="Constrói o executável do seu programa (Windows, Linux ou macOS).")
    ap.add_argument("--entrada", default="main.py"); ap.add_argument("--nome", required=True); ap.add_argument("--versao", default="1.0.0")
    ap.add_argument("--modo", default="pyinstaller", choices=["pyinstaller", "nuitka", "deploy"]); ap.add_argument("--icone")
    ap.add_argument("--uma-pasta", action="store_true", help="gera uma pasta em vez de um arquivo único (abre mais rápido)")
    ap.add_argument("--console", action="store_true"); ap.add_argument("--dados", action="append", default=[], help="origem=destino, repetível")
    ap.add_argument("--excluir", action="append", default=[], help="módulo que não deve entrar no executável (reduz o tamanho), repetível")
    ap.add_argument("--saida", default="dist"); ap.add_argument("--so-mostrar", action="store_true", help="mostra o comando sem executar")
    a = ap.parse_args(argv)
    construir(a.entrada, a.nome, a.versao, a.modo, a.icone, a.uma_pasta, a.console, a.dados, a.saida, a.so_mostrar, a.excluir)


if __name__ == "__main__":
    main()
