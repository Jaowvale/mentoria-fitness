"""Faz o papel do celular nos testes de tempo real: conecta, espera e confere.

O pacote de testes do Channels faria isso, mas exige instalar outro servidor, o Daphne.
"""

import json

from asgiref.testing import ApplicationCommunicator

from config.asgi import application

ENDERECO = "/ws/mentoria/"


class Aparelho(ApplicationCommunicator):
    def __init__(self, token=None, na_url=""):
        cabecalhos = [(b"authorization", f"Bearer {token}".encode())] if token else []
        super().__init__(
            application,
            {
                "type": "websocket",
                "path": ENDERECO,
                "query_string": na_url.encode(),
                "headers": cabecalhos,
                "subprotocols": [],
            },
        )

    async def conectar(self) -> bool:
        await self.send_input({"type": "websocket.connect"})
        return (await self.receive_output())["type"] == "websocket.accept"

    async def proximo_aviso(self) -> dict:
        saida = await self.receive_output()
        assert saida["type"] == "websocket.send", saida
        return json.loads(saida["text"])

    async def desconectar(self):
        await self.send_input({"type": "websocket.disconnect", "code": 1000})
        await self.wait()
