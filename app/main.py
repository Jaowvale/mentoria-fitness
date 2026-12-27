"""Ponto de partida do app do aluno.

Para rodar no navegador (com o backend ligado em 127.0.0.1:8000):
    cd app
    ..\\.venv\\Scripts\\python -m uvicorn servidor:app --port 8550 --reload
(o servidor.py existe para o vídeo tocar dentro do app; veja lá o porquê)
"""

import flet as ft

from mentoria_app import tema
from mentoria_app.aplicativo import Aplicativo


def main(page: ft.Page) -> None:
    tema.aplicar(page)
    app = Aplicativo(page)
    page.on_route_change = app.mostrar_rota
    page.on_view_pop = app.voltar
    page.on_disconnect = app.ao_desconectar
    page.on_connect = app.ao_reconectar
    app.mostrar_rota()


if __name__ == "__main__":
    ft.run(main)
