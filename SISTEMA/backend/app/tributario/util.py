"""Utilitarios do modulo Tributario: CNPJ."""
import re


def so_digitos(valor) -> str:
    return re.sub(r'\D', '', str(valor or ''))


def cnpj_valido(valor) -> bool:
    """14 digitos + os dois digitos verificadores (modulo 11)."""
    d = so_digitos(valor)
    if len(d) != 14 or len(set(d)) == 1:
        return False

    def dv(base: str, pesos: list[int]) -> int:
        soma = sum(int(n) * p for n, p in zip(base, pesos))
        resto = soma % 11
        return 0 if resto < 2 else 11 - resto

    d1 = dv(d[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = dv(d[:12] + str(d1), [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return d[12:] == f'{d1}{d2}'


def cnpj_normalizado(valor) -> str | None:
    """Devolve so os 14 digitos se o CNPJ for valido; senao None."""
    d = so_digitos(valor)
    return d if cnpj_valido(d) else None
