"""Ponto de partida do app do aluno.

Para rodar no navegador (com o backend ligado em 127.0.0.1:8000):
    cd app
    ..\\.venv\\Scripts\\flet run --web --port 8550 main.py
"""

import flet as ft

from mentoria_app import tema
from mentoria_app.aplicativo import Aplicativo


def main(page: ft.Page) -> None:
    tema.aplicar(page)
    app = Aplicativo(page)
    page.on_route_change = app.mostrar_rota
    app.mostrar_rota()


if __name__ == "__main__":
    ft.run(main)
