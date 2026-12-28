"""O cache guarda as contagens dos limites: dividido entre processos e sem derrubar a API."""

import pytest

from config import settings as configuracao
from config.cache import CacheComReserva

REDIS_DESLIGADO = "redis://127.0.0.1:1/0"
OPCOES = {"OPTIONS": {"socket_connect_timeout": 0.2}}


@pytest.fixture(autouse=True)
def sem_pausa_de_outro_teste(monkeypatch):
    monkeypatch.setattr(CacheComReserva, "_pausado_ate", 0)


def test_contagem_e_dividida_entre_os_processos():
    padrao = configuracao.CACHES["default"]

    assert padrao["BACKEND"] == "config.cache.CacheComReserva"
    assert padrao["LOCATION"] == configuracao.REDIS_URL


def test_sem_o_redis_a_contagem_continua_na_memoria(caplog):
    cache = CacheComReserva(REDIS_DESLIGADO, OPCOES)

    cache.add("tentativas", 0, 60)
    assert cache.incr("tentativas") == 1
    assert cache.incr("tentativas") == 2
    cache.set("lista", [1], 60)
    assert cache.get("lista") == [1]
    cache.delete("tentativas")

    assert cache.get("tentativas") is None
    assert "Redis" in caplog.text


def test_sem_o_redis_so_o_primeiro_pedido_espera(caplog, monkeypatch):
    """Depois de falhar, para de tentar por um tempo: senão todo pedido ficaria lento."""
    monkeypatch.setattr("config.cache.time.monotonic", lambda: 1000)
    CacheComReserva(REDIS_DESLIGADO, OPCOES).set("a", 1, 60)
    CacheComReserva(REDIS_DESLIGADO, OPCOES).set("b", 1, 60)
    assert len(caplog.records) == 1

    monkeypatch.setattr("config.cache.time.monotonic", lambda: 1031)
    CacheComReserva(REDIS_DESLIGADO, OPCOES).set("c", 1, 60)
    assert len(caplog.records) == 2


def test_pedidos_diferentes_usam_as_mesmas_conexoes():
    """O Django cria um cache por pedido; sem dividir, cada um abriria uma conexão nova."""
    um, outro = (CacheComReserva(REDIS_DESLIGADO, OPCOES) for _ in range(2))

    assert um._cache is outro._cache
