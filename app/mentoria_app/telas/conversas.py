"""Lista de conversas da instrutora: a mais recente primeiro, com as não lidas marcadas."""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ROTA = "/conversas"


def tela(app) -> ft.View:
    lista = ft.Column([c.esperando()], spacing=8)

    async def carregar():
        try:
            conversas = await asyncio.to_thread(app.cliente.conversas)
        except ErroApi as falha:
            lista.controls = [c.aviso_de_falha(app, falha)]
        else:
            lista.controls = [_item(app, conversa) for conversa in conversas] or [
                c.vazio(ft.Icons.FORUM, "Quando um aluno escrever, a conversa aparece aqui.")
            ]
        app.page.update()

    async def sair(_=None):
        await app.sair()

    async def ao_receber(aviso):
        if aviso["tipo"] != "mensagem_sala":  # os outros mudam a ordem, a prévia ou o contador
            await carregar()

    app.acompanhar(ROTA, ao_receber)
    app.page.run_task(carregar)
    return c.tela(
        ROTA,
        "Conversas",
        [lista],
        acoes=[ft.TextButton("Sair", on_click=sair)],
        menu=c.menu(app, ROTA),
    )


def _item(app, conversa: dict) -> ft.Card:
    async def abrir(_=None):
        await app.ir(f"{ROTA}/{conversa['id']}")

    nao_lidas = conversa["nao_lidas"]
    quando = formatacao.dia_ou_hora(conversa["ultima_mensagem"])
    situacao = " · resolvida" if conversa["status"] == "resolvida" else ""
    ao_lado = [ft.Text(f"{quando}{situacao}", size=11)]
    if nao_lidas:
        ao_lado.append(c.selo(f"{nao_lidas} nova{'s' if nao_lidas > 1 else ''}"))
    return c.item_de_conversa(
        ft.Icons.MARK_CHAT_UNREAD if nao_lidas else ft.Icons.CHAT_OUTLINED,
        conversa["aluno"],
        conversa["previa"],
        ao_lado,
        abrir,
        destaque=bool(nao_lidas),
    )
