"""Tela 4: Biblioteca. Busca por nome e filtros por grupo muscular e nível."""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ESPERA_DA_DIGITACAO = 0.4  # segundos sem digitar antes de buscar


def tela(app) -> ft.View:
    escolhas = {"grupo": None, "nivel": None}
    pedido = {"numero": 0}  # para ignorar respostas de buscas antigas
    busca = ft.TextField(
        hint_text="Buscar exercício", prefix_icon=ft.Icons.SEARCH, border_radius=28
    )
    filtros = ft.Column(spacing=8)
    lista = ft.Column([c.esperando()], spacing=8)

    async def carregar(espera: float = 0):
        pedido["numero"] += 1
        meu_numero = pedido["numero"]
        await asyncio.sleep(espera)
        if meu_numero != pedido["numero"]:
            return  # o aluno continuou digitando
        try:
            exercicios = await asyncio.to_thread(
                app.cliente.exercicios, busca=busca.value or "", **escolhas
            )
        except ErroApi as falha:
            controles = [c.aviso_de_falha(app, falha)]
        else:
            controles = [_item(app, exercicio) for exercicio in exercicios] or [
                c.vazio(ft.Icons.SEARCH_OFF, "Nenhum exercício encontrado.")
            ]
        if meu_numero == pedido["numero"]:
            lista.controls = controles
            app.page.update()

    async def carregar_filtros():
        try:
            opcoes = await asyncio.to_thread(app.cliente.filtros_da_biblioteca)
        except ErroApi:
            return  # a lista já mostra o motivo; sem filtros, a busca ainda funciona
        filtros.controls = [
            _linha_de_filtros(opcoes["grupos"], "grupo", escolhas, carregar),
            _linha_de_filtros(opcoes["niveis"], "nivel", escolhas, carregar),
        ]
        app.page.update()

    async def ao_digitar(_=None):
        await carregar(ESPERA_DA_DIGITACAO)

    busca.on_change = ao_digitar
    app.page.run_task(carregar)
    app.page.run_task(carregar_filtros)
    return c.tela(
        "/biblioteca", "Biblioteca", [busca, filtros, lista], menu=c.menu(app, "/biblioteca")
    )


def _linha_de_filtros(opcoes: list[dict], nome: str, escolhas: dict, recarregar) -> ft.Row:
    """Botõezinhos que rolam para o lado. Tocar de novo no escolhido tira o filtro."""
    linha = ft.Row(spacing=8, scroll=ft.ScrollMode.HIDDEN)

    async def ao_escolher(evento):
        valor = evento.control.data
        escolhas[nome] = None if escolhas[nome] == valor else valor
        for chip in linha.controls:
            chip.selected = chip.data == escolhas[nome]
        linha.update()
        await recarregar()

    linha.controls = [
        ft.Chip(label=opcao["nome"], data=opcao["valor"], on_select=ao_escolher) for opcao in opcoes
    ]
    return linha


def _item(app, exercicio: dict) -> ft.Card:
    async def abrir(_=None):
        await app.ir(f"/biblioteca/{exercicio['id']}")

    return c.item_de_lista(
        icone=ft.Icons.PLAY_CIRCLE_FILL,
        titulo=exercicio["nome"],
        detalhe=" · ".join(
            [
                exercicio["grupo_muscular"],
                exercicio["nivel"],
                formatacao.duracao(exercicio["duracao"]),
            ]
        ),
        ao_tocar=abrir,
    )
