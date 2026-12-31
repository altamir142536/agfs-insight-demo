"""Senhas: avaliar a força, aplicar uma política, gerar frases fáceis de lembrar e saber quando refazer o hash.

    from agfsdev.senhas import avaliar_senha, politica_senha, gerar_frase_senha
    avaliar_senha("Abacate#2026x", login="ana")     # {'pontuacao': 3, 'rotulo': 'boa', 'problemas': [], 'sugestoes': [...]}
    politica_senha("123456", login="ana")           # lista de problemas (vazia = aceita)
    gerar_frase_senha()                             # 'sino-tigre-farol-nuvem-ouro-vento-48'

Honestidade: a pontuação é uma ESTIMATIVA por regras (tamanho, variedade, lista de senhas comuns, repetição, sequência, dados pessoais).
Não substitui um verificador de vazamentos (como o Have I Been Pwned) e não adivinha tudo o que um atacante tentaria.
Uma frase de 6 palavras sorteadas desta lista tem cerca de 48 bits de aleatoriedade (mais 6,6 bits do número): boa contra adivinhação
online, razoável contra ataque offline com hash lento. Para contas de alto valor, use também o segundo fator (TOTP).
"""
from __future__ import annotations

import re
import secrets
import unicodedata

PALAVRAS = tuple("""
abacate abelha aberto abrigo acordo adubo agulha aipim alegre aluno amarelo amigo andar anel animal anjo
antena aprender areia armario arroz arvore asa assado atlas aurora aviao azeite azul bacia balao banana barco
barro batata beijo bicho bola bolo bonito borboleta brisa bule burro cabana cacau cadeira cafe caixa calor
camelo caneta canto capim carro casa castelo cebola cenoura cerca chave chuva cidade cinema circo claro
coelho colher coluna coral coroa corpo costa cravo cupim dado dedo deserto dia doce dragao ecos elefante
encanto energia escada escola espelho estrela fada faixa farol feijao feliz festa figo fio flauta flor fogo
folha fonte forno fruta fumaca gaita galo garfo gato gelo girafa globo goiaba gota grama guarda harpa horta
hotel ilha imagem inverno iogurte janela jardim jarro jipe joia jornal jovem lago lamina lapis laranja leao
leite lenha leque lima linha livro lobo lua luva macaco madeira mala mamao manga mapa mare mel mesa metal
milho moeda montanha morango mosaico nariz navio neve ninho noite novelo nuvem oceano olho onda opala
orquidea ouro ovelha pacote padaria pao papel parque pato pedra peixe pente pera pipa planeta plumas poema
ponte porta pote prado praia queijo quintal rabo radio raio rede relogio remo rio roda rosa roupa sabao sala
salto sapo selva sereia sino sol sombra sonho sopa tambor tapete tartaruga teatro tecido tenda terra tigre
tinta tomate torre trem trigo tucano turma uva vaca vale vela vento verde viagem vidro viola vizinho vulcao
xadrez zebra zumbido cometa fazenda gaiola helice iglu jangada kiwi lanterna mochila nectar oasis pirata
""".split())

COMUNS = frozenset("""
123456 1234567 12345678 123456789 1234567890 12345678910 111111 000000 123123 654321 987654321 qwerty qwerty123 qwertyuiop
senha senha123 senha1234 password password1 password123 admin admin123 administrador abc123 abcd1234 iloveyou letmein
welcome brasil brasil123 flamengo corinthians palmeiras saopaulo santos gremio vasco futebol mudar123 mudar@123 teste teste123
usuario usuario123 root toor master 1q2w3e4r 1qaz2wsx qazwsx 123qwe 12341234 11111111 00000000 99999999 meusenha minhasenha
""".split())

_SEQUENCIAS = ("0123456789", "9876543210", "abcdefghijklmnopqrstuvwxyz", "zyxwvutsrqponmlkjihgfedcba", "qwertyuiop", "asdfghjkl", "zxcvbnm")
_LEET = str.maketrans({"@": "a", "4": "a", "3": "e", "1": "i", "!": "i", "0": "o", "$": "s", "5": "s", "7": "t"})
ROTULOS = ("muito fraca", "fraca", "razoável", "boa", "forte")


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _normalizar(texto: str) -> str:
    return _sem_acento(texto).lower()


def _tem_sequencia(s: str, tamanho: int = 4) -> bool:
    s = _normalizar(s)
    for seq in _SEQUENCIAS:
        for i in range(len(seq) - tamanho + 1):
            if seq[i:i + tamanho] in s:
                return True
    return False


def _pessoais(login: str, email: str, nome: str) -> list[str]:
    termos = set()
    for texto in (login, (email or "").split("@")[0], *(nome or "").split()):
        t = re.sub(r"[^a-z0-9]", "", _normalizar(texto or ""))
        if len(t) >= 4:
            termos.add(t)
    return sorted(termos)


def problemas_da_senha(senha: str, login: str = "", email: str = "", nome: str = "", minimo: int = 10) -> list[str]:
    """Lista, em português, o que está errado na senha. Vazia = atende à política."""
    ps = []
    if not isinstance(senha, str) or len(senha) < minimo:
        ps.append(f"Use pelo menos {minimo} caracteres.")
    if len(senha or "") > 128:
        ps.append("Use no máximo 128 caracteres.")
    if senha and senha != senha.strip():
        ps.append("Não comece nem termine a senha com espaço.")
    base = _normalizar(senha or "")
    sem_leet = base.translate(_LEET)
    if base in COMUNS or sem_leet in COMUNS or re.sub(r"\d+$", "", sem_leet) in COMUNS:
        ps.append("É uma senha muito comum. Escolha outra.")
    if senha and len(set(senha)) <= max(3, len(senha) // 4):
        ps.append("Há caracteres demais repetidos.")
    if senha and _tem_sequencia(senha):
        ps.append("Evite sequências como 1234 ou abcd.")
    compacto = re.sub(r"[^a-z0-9]", "", base)
    compacto_leet = re.sub(r"[^a-z0-9]", "", sem_leet)
    for termo in _pessoais(login, email, nome):
        if termo in compacto or termo in compacto_leet:
            ps.append("Não use seu nome, usuário ou e-mail dentro da senha.")
            break
    return ps


def politica_senha(senha: str, login: str = "", email: str = "", nome: str = "", minimo: int = 10, exigir_variedade: bool = True) -> list[str]:
    """Política padrão do AGFSDev: tamanho mínimo, nada de senha comum, sequência, repetição ou dados pessoais.

    Com `exigir_variedade`, também pede 3 tipos entre minúscula, maiúscula, número e símbolo, EXCETO para frases longas
    (20 caracteres ou mais), que são fortes pelo tamanho. Devolve a lista de problemas (vazia = aceita)."""
    ps = problemas_da_senha(senha, login, email, nome, minimo)
    if exigir_variedade and isinstance(senha, str) and len(senha) < 20:
        tipos = sum([bool(re.search(r"[a-z]", senha)), bool(re.search(r"[A-Z]", senha)), bool(re.search(r"\d", senha)),
                     bool(re.search(r"[^A-Za-z0-9]", senha))])
        if tipos < 3:
            ps.append("Misture pelo menos 3 tipos: minúsculas, maiúsculas, números e símbolos (ou use uma frase com 20 caracteres ou mais).")
    return ps


def avaliar_senha(senha: str, login: str = "", email: str = "", nome: str = "") -> dict:
    """Estima a força: {'pontuacao': 0-4, 'rotulo', 'problemas', 'sugestoes'}. Serve para o medidor da tela de cadastro."""
    senha = senha or ""
    problemas = problemas_da_senha(senha, login, email, nome)
    tipos = sum([bool(re.search(r"[a-z]", senha)), bool(re.search(r"[A-Z]", senha)), bool(re.search(r"\d", senha)),
                 bool(re.search(r"[^A-Za-z0-9]", senha))])
    n = len(senha)
    pontos = 0
    if n >= 8:
        pontos += 1
    if n >= 12 and tipos >= 2:
        pontos += 1
    if n >= 14 and tipos >= 3:
        pontos += 1
    if n >= 20 or (n >= 16 and tipos == 4):
        pontos += 1
    if problemas:
        pontos = min(pontos, 1 if n >= 8 else 0)
        if any("comum" in p or "pessoais" in p or "nome" in p for p in problemas):
            pontos = 0
    sugestoes = []
    if n < 14:
        sugestoes.append("Aumente o tamanho: 14 caracteres ou mais.")
    if tipos < 3 and n < 20:
        sugestoes.append("Misture maiúsculas, minúsculas, números e símbolos, ou use uma frase longa.")
    if not sugestoes and not problemas:
        sugestoes.append("Guarde em um gerenciador de senhas e ative o segundo fator.")
    return {"pontuacao": pontos, "rotulo": ROTULOS[pontos], "problemas": problemas, "sugestoes": sugestoes}


def gerar_frase_senha(palavras: int = 6, separador: str = "-", com_numero: bool = True) -> str:
    """Frase aleatória fácil de lembrar. Usa `secrets` (aleatoriedade segura). Mínimo de 5 palavras."""
    if palavras < 5:
        raise ValueError("Use pelo menos 5 palavras.")
    partes = [secrets.choice(PALAVRAS) for _ in range(palavras)]
    if com_numero:
        partes.append(str(secrets.randbelow(90) + 10))
    return separador.join(partes)


def precisa_rehash(armazenado: str, iteracoes_minimas: int = 600_000) -> bool:
    """True se o hash guardado usa menos iterações do que o recomendado hoje (ou formato desconhecido).
    Use no login: se a senha confere e precisa_rehash(...), grave hash_senha(senha) de novo."""
    try:
        alg, it, *_ = armazenado.split("$")
        return alg != "pbkdf2_sha256" or int(it) < iteracoes_minimas
    except (ValueError, AttributeError):
        return True
