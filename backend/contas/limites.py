"""Limites de uso contados por pessoa logada."""

from ninja.throttling import AuthRateThrottle


class LimitePorPessoa(AuthRateThrottle):
    """Cada pessoa tem a própria contagem. `scope` separa um limite do outro."""

    def __init__(self, rate: str, scope: str):
        self.scope = scope
        super().__init__(rate)

    def get_cache_key(self, request) -> str:
        return self.cache_format % {"scope": self.scope, "ident": request.auth.pk}
