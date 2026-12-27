"""Tela 8: Comunidade. As salas de grupo que o plano inclui."""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ROTA = "/comunidade"
AVISOS_QUE_MUDAM_A_LISTA = {"conectado", "mensagem_sala"}


def tela(app) -> ft.View:
    lista = ft.Column([c.esperando()], spacing=8)

    async def carregar():
        try:
            salas = await asyncio.to_thread(app.cliente.salas)
        except ErroApi as falha:
            lista.controls = [c.aviso_de_falha(app, falha)]
        else:
            lista.controls = [_item(app, sala) for sala in salas] or [
                c.vazio(ft.Icons.GROUPS, "As salas da turma aparecem aqui.")
            ]
        app.page.update()

    async def ao_receber(aviso):
        if aviso["tipo"] in AVISOS_QUE_MUDAM_A_LISTA:
            await carregar()

    app.ligar_ao_vivo()  # quem acabou de assinar ainda não estava ouvindo
    app.acompanhar(ROTA, ao_receber)
    app.page.run_task(carregar)
    return c.tela(ROTA, "Comunidade", [lista], menu=c.menu(app, ROTA))


def _item(app, sala: dict) -> ft.Card:
    async def abrir(_=None):
        await app.ir(f"{ROTA}/{sala['id']}")

    ultima = sala["ultima_mensagem"]
    return c.item_de_conversa(
        ft.Icons.GROUPS,
        sala["nome"],
        sala["previa"] or "Nenhuma mensagem ainda.",
        [ft.Text(formatacao.dia_ou_hora(ultima), size=11)] if ultima else [],
        abrir,
    )
