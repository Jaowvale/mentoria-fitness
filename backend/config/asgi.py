"""Porta de entrada do servidor (ASGI): separa pedidos comuns de ligações ao vivo.

    http       -> Django (API e painel)
    websocket  -> Channels (chat e salas em tempo real)

Para rodar no PC:  python -m uvicorn config.asgi:application --port 8000 --reload
O `runserver` também liga a API e o painel, mas sem o chat ao vivo.
"""

import os

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from django.urls import path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

django = get_asgi_application()  # precisa vir antes de importar qualquer modelo

from mentoria.tempo_real import ChatAoVivo  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django,
        "websocket": URLRouter([path("ws/mentoria/", ChatAoVivo.as_asgi())]),
    }
)
