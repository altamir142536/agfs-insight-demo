"""Conversão de unidades de medida: comprimento, massa, volume, área, velocidade, tempo, energia, dados e temperatura.

Usa Decimal internamente para não acumular erro de ponto flutuante. Não converte moedas (a cotação muda todo dia).
    converter(10, "km", "mi")          -> Decimal('6.21371192...')
    converter(100, "c", "f")           -> Decimal('212')
    converter(1, "gib", "mb")          -> Decimal('1073.741824')   (GiB binário -> MB decimal)
"""
from __future__ import annotations
from decimal import Decimal, getcontext

getcontext().prec = 28
D = Decimal

# grandeza -> {unidade: fator para a unidade-base}. Base: m, kg, l, m2, m/s, s, J, byte.
_TABELAS: dict[str, dict[str, Decimal]] = {
    "comprimento": {"mm": D("0.001"), "cm": D("0.01"), "m": D(1), "km": D(1000), "pol": D("0.0254"), "in": D("0.0254"), "pe": D("0.3048"), "ft": D("0.3048"),
                    "jarda": D("0.9144"), "yd": D("0.9144"), "milha": D("1609.344"), "mi": D("1609.344"), "milha_nautica": D(1852), "nmi": D(1852)},
    "massa": {"mg": D("0.000001"), "g": D("0.001"), "kg": D(1), "t": D(1000), "ton": D(1000), "oz": D("0.028349523125"), "lb": D("0.45359237"), "arroba": D(15)},
    "volume": {"ml": D("0.001"), "cl": D("0.01"), "l": D(1), "m3": D(1000), "galao": D("3.785411784"), "gal": D("3.785411784"), "xicara": D("0.24"), "colher_sopa": D("0.015"), "colher_cha": D("0.005")},
    "area": {"cm2": D("0.0001"), "m2": D(1), "km2": D(1000000), "ha": D(10000), "alqueire_paulista": D("24200"), "acre": D("4046.8564224"), "ft2": D("0.09290304")},
    "velocidade": {"m/s": D(1), "km/h": D(1) / D("3.6"), "mph": D("0.44704"), "nos": D(1852) / D(3600), "kn": D(1852) / D(3600)},
    "tempo": {"ms": D("0.001"), "s": D(1), "min": D(60), "h": D(3600), "dia": D(86400), "semana": D(604800)},
    "energia": {"j": D(1), "kj": D(1000), "cal": D("4.184"), "kcal": D("4184"), "wh": D(3600), "kwh": D(3600000)},
    "dados": {"bit": D(1) / D(8), "byte": D(1), "b": D(1), "kb": D(1000), "mb": D(1000) ** 2, "gb": D(1000) ** 3, "tb": D(1000) ** 4,
              "kib": D(1024), "mib": D(1024) ** 2, "gib": D(1024) ** 3, "tib": D(1024) ** 4},
}
_ALIAS = {"°c": "c", "celsius": "c", "°f": "f", "fahrenheit": "f", "kelvin": "k", "metro": "m", "metros": "m", "quilometro": "km", "quilômetro": "km",
          "litro": "l", "litros": "l", "quilo": "kg", "quilograma": "kg", "grama": "g", "hora": "h", "horas": "h", "minuto": "min", "segundo": "s",
          "polegada": "pol", "pé": "pe", "pés": "pe", "milhas": "milha", "kmh": "km/h", "m2": "m2", "m²": "m2", "km²": "km2", "cm²": "cm2", "m³": "m3",
          "hectare": "ha", "dias": "dia", "semanas": "semana", "nó": "nos", "nós": "nos", "colher de sopa": "colher_sopa", "colher de chá": "colher_cha", "xícara": "xicara",
          "galão": "galao", "milha náutica": "milha_nautica", "alqueire": "alqueire_paulista", "pé²": "ft2"}
_TEMPERATURA = {"c", "f", "k"}


def _norm(u: str) -> str:
    t = u.strip().lower()
    return _ALIAS.get(t, t)


def grandeza_de(unidade: str) -> str:
    """'km' -> 'comprimento'. Levanta ValueError se não existir."""
    u = _norm(unidade)
    if u in _TEMPERATURA:
        return "temperatura"
    achadas = [g for g, tab in _TABELAS.items() if u in tab]
    if not achadas:
        raise ValueError(f"Unidade desconhecida: {unidade!r}. Veja unidades_disponiveis().")
    return achadas[0]


def unidades_disponiveis() -> dict[str, list[str]]:
    """{grandeza: [unidades]} para mostrar em uma tela de ajuda."""
    saida = {g: sorted(t) for g, t in _TABELAS.items()}
    saida["temperatura"] = ["c", "f", "k"]
    return saida


def _temperatura(v: Decimal, de: str, para: str) -> Decimal:
    c = v if de == "c" else (v - 32) * D(5) / D(9) if de == "f" else v - D("273.15")
    return c if para == "c" else c * D(9) / D(5) + 32 if para == "f" else c + D("273.15")


def converter(valor, de: str, para: str, casas: int | None = None) -> Decimal:
    """Converte `valor` de uma unidade para outra da MESMA grandeza. `casas` arredonda o resultado (None = precisão total).
    Unidades de grandezas diferentes (km -> kg) levantam ValueError. Em 'dados', KB/MB/GB são decimais (1000) e KiB/MiB/GiB são binários (1024)."""
    v = valor if isinstance(valor, Decimal) else D(str(valor))
    a, b = _norm(de), _norm(para)
    ga, gb = grandeza_de(a), grandeza_de(b)
    if ga != gb:
        raise ValueError(f"Não é possível converter {ga} ({de}) em {gb} ({para}).")
    if ga == "temperatura":
        zero = {"c": D("-273.15"), "f": D("-459.67"), "k": D(0)}[a]
        if v < zero:
            raise ValueError("Temperatura abaixo do zero absoluto.")
        r = _temperatura(v, a, b)
    else:
        r = v * _TABELAS[ga][a] / _TABELAS[ga][b]
    if casas is not None:
        return r.quantize(D(10) ** -casas)
    return D(int(r)) if r == r.to_integral_value() else r


def tamanho_legivel(bytes_: int | float, binario: bool = False) -> str:
    """1536 -> '1,5 KB' (base 1000) ou '1,5 KiB' (binario=True)."""
    base, nomes = (1024, ["B", "KiB", "MiB", "GiB", "TiB"]) if binario else (1000, ["B", "KB", "MB", "GB", "TB"])
    n, i = float(bytes_), 0
    while abs(n) >= base and i < len(nomes) - 1:
        n, i = n / base, i + 1
    return (f"{int(n)} {nomes[i]}" if i == 0 else f"{n:.1f}".replace(".", ",") + f" {nomes[i]}")


def duracao_legivel(segundos: float) -> str:
    """3725 -> '1h02min05s'; 59 -> '59s'; 90000 -> '1d01h'."""
    s = int(round(segundos))
    sinal, s = ("-" if s < 0 else ""), abs(s)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if d:
        return f"{sinal}{d}d{h:02d}h" + (f"{m:02d}min" if m else "")
    if h:
        return f"{sinal}{h}h{m:02d}min" + (f"{s:02d}s" if s else "")
    return f"{sinal}{m}min{s:02d}s" if m else f"{sinal}{s}s"
