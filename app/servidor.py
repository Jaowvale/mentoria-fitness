"""App no navegador (web/PWA), com o vídeo tocando dentro dele.

    cd app
    ..\\.venv\\Scripts\\python -m uvicorn servidor:app --port 8550 --reload

Use este no lugar de `flet run --web`: veja o porquê em mentoria_app/servidor_web.py.
"""

import os
import secrets

import flet as ft

from main import main
from mentoria_app.config import PASTA_DE_ENVIOS, TAMANHO_MAXIMO_DA_FOTO
from mentoria_app.servidor_web import permitir_player_externo

# Envio de fotos: o Flet assina cada link com esta chave. Os links valem 2 minutos,
# então uma chave nova a cada partida basta. Com mais de um processo no deploy, todos
# precisam da mesma: defina FLET_SECRET_KEY no ambiente.
os.environ.setdefault("FLET_SECRET_KEY", secrets.token_urlsafe(32))
os.environ.setdefault("FLET_MAX_UPLOAD_SIZE", str(TAMANHO_MAXIMO_DA_FOTO))

app = permitir_player_externo(ft.run(main, export_asgi_app=True, upload_dir=str(PASTA_DE_ENVIOS)))
