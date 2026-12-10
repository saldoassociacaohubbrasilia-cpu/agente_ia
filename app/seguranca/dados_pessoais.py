"""
Filtro de dados pessoais (LGPD).

Mascara dados pessoais no texto ANTES de ele ir para a OpenAI. Não substitui
o aviso no widget ("não digite dados pessoais"): regex não pega nomes nem
números de matrícula, por exemplo. É uma segunda camada.

A ordem das regras importa: e-mail e cartão vêm antes de telefone, porque
um número de cartão contém trechos que também parecem telefone.
"""
import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_CNPJ = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b|\b\d{14}\b")
_CPF_FORMATADO = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_ONZE_DIGITOS = re.compile(r"\b\d{11}\b")
_CARTAO = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
_TELEFONE = re.compile(r"(?:\+?55[\s-]?)?(?:\(\d{2}\)|\b\d{2})[\s-]?9?\d{4}[\s-]?\d{4}\b")
_CEP = re.compile(r"\b\d{5}-\d{3}\b")
_RG = re.compile(r"\bRG\b[\s:.ºo°n]*[\dXx][\dXx.\-]{4,13}", re.IGNORECASE)
_SENHA = re.compile(r"(\bsenha\b\s*(?:é|eh|era|seria|:|=)\s*)(\S+)", re.IGNORECASE)


def _cpf_valido(digitos: str) -> bool:
    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(d) * (tamanho + 1 - i) for i, d in enumerate(digitos[:tamanho]))
        if (soma * 10 % 11) % 10 != int(digitos[tamanho]):
            return False
    return True


def _luhn_valido(digitos: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digitos)):
        n = int(d)
        if i % 2 == 1:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _trocar_cartao(m: re.Match) -> str:
    digitos = re.sub(r"\D", "", m.group(0))
    return "[CARTAO]" if _luhn_valido(digitos) else m.group(0)


def _trocar_onze_digitos(m: re.Match) -> str:
    # 11 dígitos sem pontuação: só é CPF se os dígitos verificadores batem;
    # se não, deixa para a regra de telefone (celular com DDD também tem 11).
    return "[CPF]" if _cpf_valido(m.group(0)) else m.group(0)


def mascarar_dados_pessoais(texto: str) -> str:
    texto = _EMAIL.sub("[EMAIL]", texto)
    texto = _SENHA.sub(r"\1[SENHA]", texto)
    texto = _RG.sub("[RG]", texto)
    texto = _CNPJ.sub("[CNPJ]", texto)
    texto = _CPF_FORMATADO.sub("[CPF]", texto)
    texto = _ONZE_DIGITOS.sub(_trocar_onze_digitos, texto)
    texto = _CARTAO.sub(_trocar_cartao, texto)
    texto = _TELEFONE.sub("[TELEFONE]", texto)
    texto = _CEP.sub("[CEP]", texto)
    return texto
