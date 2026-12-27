"""Tela 3: Início. Seu treino, próxima mentoria, avisos e mensagens novas.

Mentoria e avisos ainda usam dados de EXEMPLO (veja exemplos.py) e mostram o selo
"exemplo". Saudação, assinatura, treino e mensagens já vêm do backend.
"""

import asyncio

import flet as ft

from mentoria_app import exemplos, formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c
from mentoria_app.telas import treinos

EXEMPLO = "exemplo"


def tela(app) -> ft.View:
    primeiro_nome = app.aluno["nome"].split()[0]
    situacao = ft.Text("Carregando sua assinatura...", size=12)

    async def carregar_assinatura():
        try:
            assinatura = await asyncio.to_thread(app.cliente.minha_assinatura)
        except ErroApi as falha:
            situacao.value = str(falha)
        else:
            situacao.value = _resumo_da_assinatura(assinatura)
        app.page.update()

    treino_do_aluno = ft.Column([c.esperando()], spacing=8)

    async def carregar_treino():
        try:
            encontrados = await asyncio.to_thread(app.cliente.treinos)
        except ErroApi as falha:
            treino_do_aluno.controls = [c.aviso_de_falha(app, falha)]
        else:
            # A API manda as fichas do aluno primeiro: a primeira é a mais útil.
            treino_do_aluno.controls = [treinos.item(app, t) for t in encontrados[:1]] or [
                ft.Text(treinos.SEM_TREINOS)
            ]
        app.page.update()

    mensagens = ft.Text("Carregando...")

    async def carregar_mensagens(_=None):
        try:
            conversa = await asyncio.to_thread(app.cliente.minha_conversa)
        except ErroApi as falha:
            mensagens.value = str(falha)
        else:
            mensagens.value = formatacao.mensagens_novas(conversa["nao_lidas"])
        app.page.update()

    async def abrir_chat(_=None):
        await app.ir("/mentoria")

    app.acompanhar("/inicio", carregar_mensagens)
    app.page.run_task(carregar_mensagens)
    app.page.run_task(carregar_assinatura)
    app.page.run_task(carregar_treino)

    async def ir_para_planos(_=None):
        await app.ir("/planos")

    async def sair(_=None):
        await app.sair()

    mentoria = exemplos.PROXIMA_MENTORIA
    return c.tela(
        "/inicio",
        "Início",
        [
            ft.Text(f"Olá, {primeiro_nome}!", size=24, weight=ft.FontWeight.BOLD),
            ft.Row([situacao, ft.TextButton("Ver plano", on_click=ir_para_planos)]),
            ft.Text("Seu treino", size=16, weight=ft.FontWeight.BOLD),
            treino_do_aluno,
            c.cartao(
                "Próxima mentoria",
                [ft.Text(f"{mentoria['titulo']} · {mentoria['quando']}")],
                etiqueta=EXEMPLO,
            ),
            c.cartao(
                "Avisos da instrutora",
                [ft.Text(f"📌 {aviso}") for aviso in exemplos.AVISOS_FIXADOS],
                etiqueta=EXEMPLO,
            ),
            c.cartao(
                "Mensagens",
                [mensagens, ft.TextButton("Abrir o chat", on_click=abrir_chat)],
            ),
        ],
        acoes=[ft.TextButton("Sair", on_click=sair)],
        menu=c.menu(app, "/inicio"),
    )


def _resumo_da_assinatura(assinatura: dict | None) -> str:
    if assinatura is None:
        return "Você ainda não tem plano."
    plano = assinatura["plano"]["nome"]
    return f"Plano {plano}: {formatacao.status_da_assinatura(assinatura['status'])}"
