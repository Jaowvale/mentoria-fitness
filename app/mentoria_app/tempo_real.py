"""Escuta ao vivo: mantém uma ligação aberta com o backend e entrega os avisos.

Avisos que chegam a `ao_receber`:
    {"tipo": "conectado"}  a ligação abriu (ou voltou): recarregue o que perdeu
    {"tipo": "mensagem", "conversa_id": 1, "mensagem": {...}}
    {"tipo": "lida", "conversa_id": 1, "da_instrutora": true}
"""

import asyncio
import json
from http import HTTPStatus

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

CAMINHO = "/ws/mentoria/"
PAUSA_MAXIMA = 30  # segundos


def endereco(api_url: str) -> str:
    """'https://site/api' -> 'wss://site/ws/mentoria/'."""
    base = api_url.rstrip("/").removesuffix("/api")
    return base.replace("http", "ws", 1) + CAMINHO


def pausa_antes_da_tentativa(tentativa: int) -> int:
    """1, 2, 4, 8... Dobrar evita que todos os celulares voltem juntos e derrubem o servidor."""
    return min(2 ** (tentativa - 1), PAUSA_MAXIMA)


async def ouvir(url: str, token: str, ao_receber, pausar=asyncio.sleep) -> None:
    """Fica ouvindo até ser cancelada. Se a ligação cair, tenta de novo.

    Só desiste se o servidor negar o acesso (plano sem chat ou sessão vencida):
    insistir não mudaria a resposta.
    """
    tentativa = 0
    while True:
        try:
            async with connect(url, additional_headers={"Authorization": f"Bearer {token}"}) as ws:
                tentativa = 0
                await ao_receber({"tipo": "conectado"})
                async for texto in ws:
                    await ao_receber(json.loads(texto))
        except InvalidStatus as erro:
            if erro.response.status_code == HTTPStatus.FORBIDDEN:
                return
        except (OSError, WebSocketException):
            pass  # sem internet ou servidor reiniciando: tenta de novo abaixo
        tentativa += 1
        await pausar(pausa_antes_da_tentativa(tentativa))
