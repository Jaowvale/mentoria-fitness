"""Tela 6a: Meus treinos. As fichas do aluno e os treinos modelo."""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

SEM_TREINOS = "Sua ficha ainda não está pronta. Quando a instrutora montar, ela aparece aqui."


def tela(app) -> ft.View:
    lista = ft.Column([c.esperando()], spacing=8)

    async def carregar():
        try:
            treinos = await asyncio.to_thread(app.cliente.treinos)
        except ErroApi as falha:
            lista.controls = [c.aviso_de_falha(app, falha)]
        else:
            lista.controls = _secoes(app, treinos)
        app.page.update()

    app.page.run_task(carregar)
    return c.tela("/treinos", "Meus treinos", [lista], menu=c.menu(app, "/treinos"))


def _secoes(app, treinos: list[dict]) -> list:
    if not treinos:
        return [c.vazio(ft.Icons.FITNESS_CENTER, SEM_TREINOS)]
    secoes = [
        ("Feitos para você", [t for t in treinos if t["personalizado"]]),
        ("Treinos para todos", [t for t in treinos if not t["personalizado"]]),
    ]
    controles = []
    for titulo, grupo in secoes:
        if grupo:
            controles.append(ft.Text(titulo, size=16, weight=ft.FontWeight.BOLD))
            controles.extend(item(app, treino) for treino in grupo)
    return controles


def item(app, treino: dict) -> ft.Card:
    """Também usado no Início."""

    async def abrir(_=None):
        await app.ir(f"/treinos/{treino['id']}")

    total = formatacao.total_de_exercicios(treino["total_exercicios"])
    return c.item_de_lista(
        icone=ft.Icons.FITNESS_CENTER,
        titulo=treino["nome"],
        detalhe=" · ".join(texto for texto in (treino["objetivo"], total) if texto),
        ao_tocar=abrir,
    )
