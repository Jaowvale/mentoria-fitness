"""Limites de uso: por pessoa logada e por endereço de rede (IP)."""

from ninja.throttling import AuthRateThrottle, SimpleRateThrottle

# Folgado de propósito: na versão web, todos os alunos chegam pelo endereço do servidor
# do app. Quem protege cada conta é o limite por e-mail (tentativas.py).
LIMITE_DE_LOGIN = "30/m"
LIMITE_DE_CADASTRO = "30/m"


class LimitePorEndereco(SimpleRateThrottle):
    """Conta por IP. `scope` separa um limite do outro.

    O cabeçalho X-Forwarded-For só vale se vier do nosso proxy: veja
    NINJA_NUM_PROXIES em settings.py.
    """

    def __init__(self, rate: str, scope: str):
        self.scope = scope
        super().__init__(rate)

    def get_cache_key(self, request) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LimitePorPessoa(AuthRateThrottle):
    """Cada pessoa tem a própria contagem. `scope` separa um limite do outro."""

    def __init__(self, rate: str, scope: str):
        self.scope = scope
        super().__init__(rate)

    def get_cache_key(self, request) -> str:
        return self.cache_format % {"scope": self.scope, "ident": request.auth.pk}
