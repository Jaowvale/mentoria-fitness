"""Tela 5: Vídeo do exercício. O player abre DENTRO do app, com os erros comuns embaixo.

O link do vídeo é assinado e vale poucos minutos, então só é pedido na hora de
tocar. Quem decide se o aluno pode ver é sempre o backend.
"""

import asyncio

import flet as ft
import flet_webview as fwv

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c


def tela(app, exercicio_id: int, treino_id: int | None = None) -> ft.View:
    """`treino_id` vem na rota quando o vídeo foi aberto pela ficha."""
    conteudo = ft.Column([c.esperando()], spacing=16)

    async def carregar():
        try:
            exercicio = await asyncio.to_thread(app.cliente.exercicio, exercicio_id)
        except ErroApi as falha:
            conteudo.controls = [c.aviso_de_falha(app, falha)]
            app.page.update()
            return
        videos = exercicio["videos"]
        conteudo.controls = [
            ft.Text(exercicio["nome"], size=22, weight=ft.FontWeight.BOLD),
            ft.Row([c.selo(exercicio["grupo_muscular"]), c.selo(exercicio["nivel"])]),
            *[_video(app, video) for video in videos],
        ]
        if not videos:
            conteudo.controls.append(
                c.vazio(ft.Icons.VIDEOCAM_OFF, "O vídeo deste exercício ainda não está pronto.")
            )
        app.page.update()

    app.page.run_task(carregar)
    return c.tela("", "Exercício", [conteudo])


def _video(app, video: dict) -> ft.Column:
    """Capa com botão de tocar. Ao tocar, a capa dá lugar ao player."""
    quadro = ft.Container(
        aspect_ratio=video["proporcao"],
        bgcolor=ft.Colors.BLACK,
        alignment=ft.Alignment.CENTER,
    )

    async def tocar(_=None):
        quadro.content = ft.ProgressRing(color=ft.Colors.WHITE)
        app.page.update()
        try:
            link = await asyncio.to_thread(app.cliente.link_do_video, video["id"])
        except ErroApi as falha:
            quadro.content = ft.Column(
                [ft.Text(str(falha), color=ft.Colors.WHITE), _botao_tocar(tocar)],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            quadro.content = fwv.WebView(url=link["url"], expand=True)
        # A página, e não o quadro: se o aluno já voltou, o quadro saiu da tela e
        # `quadro.update()` daria um erro que derruba o app.
        app.page.update()

    quadro.content = _botao_tocar(tocar)
    partes = [
        quadro,
        ft.Text(f"{video['titulo']} · {formatacao.duracao(video['duracao'])}"),
    ]
    if video["erros_comuns"]:
        partes.append(c.cartao("Erros comuns e dicas", [ft.Text(video["erros_comuns"])]))
    return ft.Column(partes, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def _botao_tocar(ao_tocar) -> ft.IconButton:
    return ft.IconButton(
        icon=ft.Icons.PLAY_CIRCLE_FILL,
        icon_size=72,
        icon_color=ft.Colors.WHITE,
        tooltip="Tocar o vídeo",
        on_click=ao_tocar,
    )
