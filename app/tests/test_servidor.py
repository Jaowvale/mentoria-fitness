"""O servidor web do app tira o cabeçalho que deixaria o vídeo do Bunny em branco."""

import asyncio

from mentoria_app.servidor_web import permitir_player_externo


async def app_falso(scope, receive, send):
    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": [
                (b"cross-origin-embedder-policy", b"require-corp"),
                (b"content-type", b"text/html"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": b"ok"})


def test_tira_so_o_cabecalho_que_bloqueia_o_video():
    enviados = []

    async def send(mensagem):
        enviados.append(mensagem)

    asyncio.run(permitir_player_externo(app_falso)({"type": "http"}, None, send))

    assert enviados[0]["headers"] == [(b"content-type", b"text/html")]
    assert enviados[0]["status"] == 200
    assert enviados[1]["body"] == b"ok"
