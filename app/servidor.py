"""App no navegador (web/PWA), com o vídeo tocando dentro dele.

    cd app
    ..\\.venv\\Scripts\\python -m uvicorn servidor:app --port 8550 --reload

Use este no lugar de `flet run --web`: veja o porquê em mentoria_app/servidor_web.py.
"""

import flet as ft

from main import main
from mentoria_app.servidor_web import permitir_player_externo

app = permitir_player_externo(ft.run(main, export_asgi_app=True))
