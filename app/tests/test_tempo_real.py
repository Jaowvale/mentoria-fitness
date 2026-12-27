"""Escuta ao vivo: um servidor WebSocket de verdade, só para o teste, faz o papel do backend."""

import asyncio
import json
from http import HTTPStatus

import pytest
from websockets.asyncio.server import serve

from mentoria_app import tempo_real


@pytest.mark.parametrize(
    ("api", "esperado"),
    [
        ("http://127.0.0.1:8000/api", "ws://127.0.0.1:8000/ws/mentoria/"),
        ("https://app.exemplo.com/api/", "wss://app.exemplo.com/ws/mentoria/"),
    ],
)
def test_endereco_sai_do_endereco_da_api(api, esperado):
    """Site com cadeado (https) exige WebSocket com cadeado (wss)."""
    assert tempo_real.endereco(api) == esperado


async def _ouvir_ate(servidor, quantos, atender_pedido=None):
    """Liga a escuta e espera `quantos` avisos. Devolve os avisos e as pausas feitas."""
    avisos, pausas, chegou = [], [], asyncio.Event()

    async def ao_receber(aviso):
        avisos.append(aviso)
        if len(avisos) == quantos:
            chegou.set()

    async def pausa(segundos):
        pausas.append(segundos)

    async with serve(servidor, "127.0.0.1", 0, process_request=atender_pedido) as porta:
        url = f"ws://127.0.0.1:{porta.sockets[0].getsockname()[1]}/"
        escuta = asyncio.create_task(tempo_real.ouvir(url, "abc", ao_receber, pausa))
        espera = asyncio.create_task(chegou.wait())
        await asyncio.wait({escuta, espera}, timeout=5, return_when=asyncio.FIRST_COMPLETED)
        terminou_sozinha = escuta.done()
        escuta.cancel()
        espera.cancel()
    return avisos, pausas, terminou_sozinha


def test_manda_o_token_no_cabecalho_e_entrega_os_avisos():
    cabecalhos = []

    async def servidor(ligacao):
        cabecalhos.append((ligacao.request.headers["Authorization"], ligacao.request.path))
        await ligacao.send(json.dumps({"tipo": "mensagem", "conversa_id": 1}))
        await ligacao.wait_closed()

    avisos, _, _ = asyncio.run(_ouvir_ate(servidor, 2))

    assert avisos == [{"tipo": "conectado"}, {"tipo": "mensagem", "conversa_id": 1}]
    assert cabecalhos == [("Bearer abc", "/")]


def test_se_a_ligacao_cair_tenta_de_novo():
    ligacoes = []

    async def servidor(ligacao):
        ligacoes.append(ligacao)
        if len(ligacoes) == 1:
            await ligacao.close(1011)
        else:
            await ligacao.wait_closed()

    avisos, pausas, _ = asyncio.run(_ouvir_ate(servidor, 2))

    assert avisos == [{"tipo": "conectado"}] * 2
    assert pausas == [1]


def test_sem_acesso_desiste_em_vez_de_insistir():
    """Plano sem chat ou sessão vencida: o servidor responde 403 antes de abrir."""

    async def servidor(ligacao):
        raise AssertionError("não devia abrir")

    def recusar(ligacao, _):
        return ligacao.respond(HTTPStatus.FORBIDDEN, "")

    avisos, pausas, terminou = asyncio.run(_ouvir_ate(servidor, 1, recusar))

    assert (avisos, pausas, terminou) == ([], [], True)


def test_a_espera_entre_tentativas_cresce_ate_um_teto():
    assert [tempo_real.pausa_antes_da_tentativa(n) for n in range(1, 8)] == [1, 2, 4, 8, 16, 30, 30]
