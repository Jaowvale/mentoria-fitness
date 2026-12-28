"""Limites contados por e-mail: senha, código de "esqueci minha senha" e pedidos de código.

O limite por endereço de rede não basta: quem usa vários computadores passa por ele.
Contando por e-mail, uma conta aceita no máximo 10 senhas a cada 15 minutos, venham
de onde vierem.

O outro lado: alguém pode errar de propósito para bloquear a conta dos outros por
alguns minutos. É o preço de não deixar adivinhar a senha.
"""

import hashlib
import time
from dataclasses import dataclass

from django.core.cache import cache

MUITAS_TENTATIVAS = "Muitas tentativas seguidas. Espere 15 minutos e tente de novo."
MUITOS_CODIGOS = "Você já pediu 3 códigos. Espere uma hora para pedir outro."


@dataclass(frozen=True)
class LimitePorEmail:
    nome: str
    maximo: int
    janela_segundos: int

    def _chave(self, email: str) -> str:
        """Uma chave por e-mail e por período; o e-mail vira hash (LGPD)."""
        pessoa = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        periodo = int(time.time() // self.janela_segundos)
        return f"{self.nome}:{pessoa}:{periodo}"

    def pode(self, email: str) -> bool:
        """Conta mais uma tentativa e diz se ela ainda está dentro do limite.

        Conta ANTES de conferir: assim, cem pedidos ao mesmo tempo não passam juntos.
        """
        chave = self._chave(email)
        cache.add(chave, 0, self.janela_segundos)
        try:
            return cache.incr(chave) <= self.maximo
        except ValueError:
            # A contagem sumiu entre as duas linhas (outro login acertou, ou o Redis caiu).
            return True

    def esquecer(self, email: str) -> None:
        """Acertou: a contagem volta a zero."""
        cache.delete(self._chave(email))


SENHA = LimitePorEmail("tentativas_de_senha", maximo=10, janela_segundos=15 * 60)
CODIGO = LimitePorEmail("tentativas_de_codigo", maximo=5, janela_segundos=15 * 60)
PEDIDO_DE_CODIGO = LimitePorEmail("pedidos_de_codigo", maximo=3, janela_segundos=60 * 60)
