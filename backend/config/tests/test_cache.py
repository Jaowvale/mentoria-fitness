"""O cache guarda as contagens dos limites: dividido entre processos e sem derrubar a API."""

from config import settings as configuracao
from config.cache import CacheComReserva

REDIS_DESLIGADO = "redis://127.0.0.1:1/0"


def test_contagem_e_dividida_entre_os_processos():
    padrao = configuracao.CACHES["default"]

    assert padrao["BACKEND"] == "config.cache.CacheComReserva"
    assert padrao["LOCATION"] == configuracao.REDIS_URL


def test_sem_o_redis_a_contagem_continua_na_memoria(caplog):
    cache = CacheComReserva(REDIS_DESLIGADO, {})

    cache.add("tentativas", 0, 60)
    assert cache.incr("tentativas") == 1
    assert cache.incr("tentativas") == 2
    cache.set("lista", [1], 60)
    assert cache.get("lista") == [1]
    cache.delete("tentativas")

    assert cache.get("tentativas") is None
    assert "Redis" in caplog.text
