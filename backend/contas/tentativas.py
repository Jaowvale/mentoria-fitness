"""Limite de tentativas de senha por e-mail, usado no login do app, no painel e no apagar conta.

O limite por endereço de rede não basta: quem usa vários computadores passa por ele.
Contando por e-mail, uma conta aceita no máximo 10 senhas a cada 15 minutos, venham
de onde vierem.

O outro lado: alguém pode errar de propósito para bloquear a conta dos outros por
alguns minutos. É o preço de não deixar adivinhar a senha.
"""

import hashlib
import time

from django.core.cache import cache

MAXIMO_DE_TENTATIVAS = 10
JANELA_SEGUNDOS = 15 * 60
MUITAS_TENTATIVAS = "Muitas tentativas seguidas. Espere 15 minutos e tente de novo."


def _chave(email: str) -> str:
    """Uma chave por e-mail e por período de 15 minutos; o e-mail vira hash (LGPD)."""
    pessoa = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    periodo = int(time.time() // JANELA_SEGUNDOS)
    return f"tentativas_de_senha:{pessoa}:{periodo}"


def pode_tentar(email: str) -> bool:
    """Conta mais uma tentativa e diz se ela ainda está dentro do limite.

    Conta ANTES de conferir a senha: assim, cem pedidos ao mesmo tempo não passam juntos.
    """
    chave = _chave(email)
    cache.add(chave, 0, JANELA_SEGUNDOS)
    try:
        return cache.incr(chave) <= MAXIMO_DE_TENTATIVAS
    except ValueError:
        # A contagem sumiu entre as duas linhas (outro login acertou, ou o Redis caiu).
        return True


def esquecer_tentativas(email: str) -> None:
    """Acertou a senha: a contagem volta a zero."""
    cache.delete(_chave(email))
