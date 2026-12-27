"""Tela 6b: a ficha aberta. Séries, repetições e descanso; cada item abre o vídeo."""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c


def tela(app, treino_id: int) -> ft.View:
    conteudo = ft.Column([c.esperando()], spacing=8)

    async def carregar():
        try:
            treino = await asyncio.to_thread(app.cliente.treino, treino_id)
        except ErroApi as falha:
            conteudo.controls = [c.aviso_de_falha(app, falha)]
        else:
            conteudo.controls = _ficha(app, treino)
        app.page.update()

    app.page.run_task(carregar)
    return c.tela("", "Treino", [conteudo])


def _ficha(app, treino: dict) -> list:
    cabecalho = [ft.Text(treino["nome"], size=22, weight=ft.FontWeight.BOLD)]
    if treino["objetivo"]:
        cabecalho.append(ft.Text(f"Objetivo: {treino['objetivo']}"))
    itens = [_item(app, treino["id"], item) for item in treino["itens"]]
    return cabecalho + (itens or [c.vazio(ft.Icons.FITNESS_CENTER, "Ficha ainda sem exercícios.")])


def _item(app, treino_id: int, item: dict) -> ft.Card:
    async def abrir(_=None):
        await app.ir(f"/treinos/{treino_id}/exercicio/{item['exercicio_id']}")

    series = formatacao.series(item["series"], item["repeticoes"])
    com_video = item["tem_video"]
    return c.item_de_lista(
        icone=ft.Icons.PLAY_CIRCLE_FILL if com_video else ft.Icons.FITNESS_CENTER,
        titulo=item["exercicio"],
        detalhe=f"{series} · {formatacao.descanso(item['descanso'])}",
        ao_tocar=abrir if com_video else None,
    )
