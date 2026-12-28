"""Cache no Redis que não derruba a API quando o Redis cai.

O cache guarda as contagens dos limites (login, mensagens). No Redis, elas valem para
todos os processos do servidor. Se ele sair do ar, a contagem continua na memória de
cada processo: o limite fica mais frouxo, mas não some, e os alunos continuam entrando.
"""

import logging
import time
from functools import cache as lembrar
from functools import cached_property

from django.core.cache.backends.locmem import LocMemCache
from django.core.cache.backends.redis import RedisCache, RedisCacheClient
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

PAUSA_DEPOIS_DE_FALHAR = 30  # segundos


@lembrar
def _conexoes(servidores: tuple, opcoes: tuple) -> RedisCacheClient:
    """Um grupo de conexões por processo. O Django cria um cache a cada pedido, e
    cada um abriria a própria conexão com o Redis."""
    return RedisCacheClient(list(servidores), **dict(opcoes))


class CacheComReserva(RedisCache):
    # Até quando usar só a memória. Fica na classe: vale para o processo inteiro.
    _pausado_ate: float = 0

    def __init__(self, server, params):
        super().__init__(server, params)
        self._reserva = LocMemCache("reserva-do-redis", params)

    @cached_property
    def _cache(self) -> RedisCacheClient:
        return _conexoes(tuple(self._servers), tuple(sorted(self._options.items())))

    def _fazer(self, metodo: str, *args, **opcoes):
        """Tenta no Redis. Se falhar, usa a memória e só volta a tentar depois da pausa:
        esperar o Redis em todo pedido deixaria o app lento para todo mundo."""
        if time.monotonic() < CacheComReserva._pausado_ate:
            return getattr(self._reserva, metodo)(*args, **opcoes)
        try:
            return getattr(super(), metodo)(*args, **opcoes)
        except RedisError as erro:
            CacheComReserva._pausado_ate = time.monotonic() + PAUSA_DEPOIS_DE_FALHAR
            logger.error("Redis fora do ar (%s); usando a memória.", type(erro).__name__)
            return getattr(self._reserva, metodo)(*args, **opcoes)

    def get(self, *args, **opcoes):
        return self._fazer("get", *args, **opcoes)

    def set(self, *args, **opcoes):
        return self._fazer("set", *args, **opcoes)

    def add(self, *args, **opcoes):
        return self._fazer("add", *args, **opcoes)

    def incr(self, *args, **opcoes):
        return self._fazer("incr", *args, **opcoes)

    def delete(self, *args, **opcoes):
        return self._fazer("delete", *args, **opcoes)
