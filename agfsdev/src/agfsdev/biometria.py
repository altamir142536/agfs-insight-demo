"""Biometria por meio do sistema operacional (impressão digital, rosto, Windows Hello, Touch ID).

Princípio de segurança e LGPD: a biometria é dado pessoal SENSÍVEL. O AGFSDev nunca lê, guarda ou compara a digital:
quem faz isso é o sistema operacional, que devolve apenas "autenticou" ou "não autenticou". Seu sistema guarda só esse resultado.

Suporte (a verificação com leitor real depende do equipamento e NÃO foi testada em hardware neste kit):
  - Linux:   fprintd (comando `fprintd-verify`), com leitor cadastrado no sistema.
  - Windows: Windows Hello, pelo pacote opcional `winsdk` (UserConsentVerifier).
  - macOS:   Touch ID, pelo pacote opcional `pyobjc-framework-LocalAuthentication`.
Leitores de digital de fabricantes (Suprema, Digital Persona, Nitgen) exigem o SDK do fabricante e não estão incluídos.
"""
from __future__ import annotations
import shutil
import subprocess
import sys
from dataclasses import dataclass


@dataclass
class ResultadoBiometria:
    """Resultado de uma verificação: ok, motivo (texto), e o método usado."""
    ok: bool
    motivo: str
    metodo: str = ""


def metodo_disponivel() -> str:
    """Diz qual método existe nesta máquina: 'fprintd', 'windows_hello', 'touch_id' ou '' (nenhum)."""
    if sys.platform.startswith("linux") and shutil.which("fprintd-verify"):
        return "fprintd"
    if sys.platform == "win32":
        try:
            import winsdk.windows.security.credentials.ui as ui  # noqa: F401
            return "windows_hello"
        except ImportError:
            return ""
    if sys.platform == "darwin":
        try:
            import LocalAuthentication  # noqa: F401
            return "touch_id"
        except ImportError:
            return ""
    return ""


def _linux(timeout: int) -> ResultadoBiometria:
    try:
        r = subprocess.run(["fprintd-verify"], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ResultadoBiometria(False, "Tempo esgotado.", "fprintd")
    texto = (r.stdout + r.stderr).lower()
    if "verify-match" in texto:
        return ResultadoBiometria(True, "Digital reconhecida.", "fprintd")
    if "no enrolled" in texto or "no devices" in texto or "no device" in texto:
        return ResultadoBiometria(False, "Nenhum leitor ou nenhuma digital cadastrada no sistema.", "fprintd")
    return ResultadoBiometria(False, "Digital não reconhecida.", "fprintd")


def _windows(motivo: str) -> ResultadoBiometria:
    import asyncio
    from winsdk.windows.security.credentials.ui import UserConsentVerifier, UserConsentVerificationResult
    async def _go():
        if await UserConsentVerifier.check_availability_async() != 0:
            return ResultadoBiometria(False, "Windows Hello não está configurado.", "windows_hello")
        res = await UserConsentVerifier.request_verification_async(motivo)
        return ResultadoBiometria(res == UserConsentVerificationResult.VERIFIED, "Verificado." if res == 0 else "Não verificado.", "windows_hello")
    return asyncio.run(_go())


def _mac(motivo: str, timeout: int) -> ResultadoBiometria:
    import threading
    from LocalAuthentication import LAContext, LAPolicyDeviceOwnerAuthenticationWithBiometrics
    ctx, fim, saida = LAContext.alloc().init(), threading.Event(), {}
    ok, _ = ctx.canEvaluatePolicy_error_(LAPolicyDeviceOwnerAuthenticationWithBiometrics, None)
    if not ok:
        return ResultadoBiometria(False, "Touch ID não disponível.", "touch_id")
    def cb(sucesso, erro):
        saida["ok"] = bool(sucesso)
        fim.set()
    ctx.evaluatePolicy_localizedReason_reply_(LAPolicyDeviceOwnerAuthenticationWithBiometrics, motivo, cb)
    fim.wait(timeout)
    return ResultadoBiometria(saida.get("ok", False), "Verificado." if saida.get("ok") else "Não verificado.", "touch_id")


def verificar_biometria(motivo: str = "Confirme sua identidade", timeout: int = 30) -> ResultadoBiometria:
    """Pede ao sistema operacional a verificação biométrica. Nunca levanta erro: devolve ok=False com o motivo."""
    m = metodo_disponivel()
    try:
        if m == "fprintd":
            return _linux(timeout)
        if m == "windows_hello":
            return _windows(motivo)
        if m == "touch_id":
            return _mac(motivo, timeout)
    except Exception as e:  # noqa: BLE001  (qualquer falha do sistema vira "não autenticou")
        return ResultadoBiometria(False, f"Falha ao acessar a biometria: {e}", m)
    return ResultadoBiometria(False, "Biometria não disponível neste computador.", "")


def autenticar(motivo: str, pedir_senha, timeout: int = 30) -> ResultadoBiometria:
    """Tenta a biometria; se não houver ou falhar, cai para a senha. `pedir_senha` é uma função sua que devolve True/False.

    Sempre ofereça a senha como alternativa: nem todo computador tem leitor, e o usuário pode ter dificuldade com a digital."""
    r = verificar_biometria(motivo, timeout)
    if r.ok:
        return r
    ok = bool(pedir_senha())
    return ResultadoBiometria(ok, "Senha confirmada." if ok else "Senha não confirmada.", "senha")
