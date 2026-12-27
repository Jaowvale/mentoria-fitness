"""Avisos em tempo real: o envio, igual para o chat privado e para as salas.

Quem recebe e entrega ao app é o mentoria/tempo_real.py.
"""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction


def avisar_ao_confirmar(grupos: list[str], evento: dict) -> None:
    """Manda o evento aos grupos do Channels, depois que o banco confirmar.

    `robust=True`: se o Redis estiver fora do ar, o Django registra o erro e
    segue. A mensagem já foi salva, então quem enviou não pode ver uma falha.
    """

    def entregar():
        canais = get_channel_layer()
        for grupo in grupos:
            async_to_sync(canais.group_send)(grupo, evento)

    transaction.on_commit(entregar, robust=True)
