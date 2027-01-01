"""Rede: testes simples de conectividade. Use SOMENTE em máquinas e redes que são suas ou que você tem autorização para testar."""
from __future__ import annotations
import ipaddress
import platform
import socket
import subprocess
import time
import urllib.request
from pathlib import Path


def ip_local() -> str:
    """IP da máquina na rede local (o que sai para a rede, sem enviar dados)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def nome_da_maquina() -> str:
    """Nome (hostname) deste computador."""
    return socket.gethostname()


def resolver_dns(nome: str) -> list[str]:
    """Endereços IP de um nome (ex.: 'exemplo.com.br'). Lista vazia se não resolver."""
    try:
        return sorted({i[4][0] for i in socket.getaddrinfo(nome, None)})
    except socket.gaierror:
        return []


def porta_aberta(host: str, porta: int, timeout: float = 1.5) -> bool:
    """True se a porta TCP aceitar conexão."""
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            return True
    except OSError:
        return False


def portas_abertas(host: str, portas: list[int], timeout: float = 0.5) -> list[int]:
    """Testa uma lista de portas e devolve as abertas. Use só em hosts seus ou autorizados."""
    return [p for p in portas if porta_aberta(host, p, timeout)]


def ping(host: str, tentativas: int = 1, timeout_s: int = 2) -> bool:
    """True se o host responder ao ping (usa o comando do sistema, no Windows, Linux e macOS)."""
    flag = "-n" if platform.system().lower() == "windows" else "-c"
    cmd = ["ping", flag, str(tentativas), host]
    if platform.system().lower() == "windows":
        cmd += ["-w", str(timeout_s * 1000)]
    elif platform.system().lower() == "linux":
        cmd += ["-W", str(timeout_s)]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout_s * tentativas + 5).returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def info_rede_cidr(cidr: str) -> dict:
    """Dados de uma rede, ex.: '192.168.1.0/24' -> máscara, primeiro e último host, quantidade de hosts."""
    r = ipaddress.ip_network(cidr, strict=False)
    hosts = list(r.hosts()) if r.num_addresses <= 1 << 16 else []
    return {"rede": str(r.network_address), "mascara": str(r.netmask), "broadcast": str(r.broadcast_address),
            "total_hosts": max(r.num_addresses - 2, 0), "primeiro": str(hosts[0]) if hosts else None,
            "ultimo": str(hosts[-1]) if hosts else None}


def ip_na_rede(ip: str, cidr: str) -> bool:
    """True se o IP pertencer à rede (ex.: '192.168.1.10', '192.168.1.0/24')."""
    return ipaddress.ip_address(ip) in ipaddress.ip_network(cidr, strict=False)


def ip_privado(ip: str) -> bool:
    """True se for endereço de rede privada (10.x, 172.16-31.x, 192.168.x)."""
    return ipaddress.ip_address(ip).is_private


def site_no_ar(url: str, timeout: float = 5.0) -> dict:
    """Verifica um site: {'ok', 'status', 'ms'}. Não levanta exceção."""
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AGFSDev/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"ok": 200 <= r.status < 400, "status": r.status, "ms": round((time.perf_counter() - t0) * 1000)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "ms": round((time.perf_counter() - t0) * 1000)}
    except Exception:
        return {"ok": False, "status": None, "ms": round((time.perf_counter() - t0) * 1000)}


def baixar_arquivo(url: str, destino: str, tentativas: int = 3, espera_s: float = 1.5, timeout: float = 20.0) -> str:
    """Baixa um arquivo, tentando de novo (com espera crescente) se falhar. Devolve o caminho."""
    ultimo = None
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AGFSDev/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r, open(destino, "wb") as f:
                while chunk := r.read(65536):
                    f.write(chunk)
            return destino
        except Exception as e:
            ultimo = e
            time.sleep(espera_s * (n + 1))
    Path(destino).unlink(missing_ok=True)
    raise ConnectionError(f"Não foi possível baixar {url}: {ultimo}")


def ler_json_url(url: str, timeout: float = 15.0):
    """Faz GET e devolve o JSON já convertido."""
    import json
    req = urllib.request.Request(url, headers={"User-Agent": "AGFSDev/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def consultar_cep(cep: str, timeout: float = 8.0) -> dict:
    """Busca endereço pelo CEP na API pública ViaCEP (precisa de internet). Levanta ValueError se não existir."""
    from .validacao import apenas_digitos, cep_valido
    if not cep_valido(cep):
        raise ValueError("CEP inválido.")
    d = ler_json_url(f"https://viacep.com.br/ws/{apenas_digitos(cep)}/json/", timeout)
    if d.get("erro"):
        raise ValueError("CEP não encontrado.")
    return {"cep": d["cep"], "logradouro": d["logradouro"], "bairro": d["bairro"], "cidade": d["localidade"], "uf": d["uf"]}
