"""Tela 3: Início. Treino do dia, próxima mentoria, avisos e mensagens novas.

Por enquanto, os cartões usam dados de EXEMPLO (veja exemplos.py) e mostram
o selo "exemplo". A saudação e a assinatura já vêm do backend de verdade.
"""

import asyncio

import flet as ft

from mentoria_app import exemplos, formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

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

    app.page.run_task(carregar_assinatura)

    async def ir_para_planos(_=None):
        await app.ir("/planos")

    async def sair(_=None):
        await app.sair()

    treino = exemplos.TREINO_DO_DIA
    mentoria = exemplos.PROXIMA_MENTORIA
    return c.tela(
        "/inicio",
        "Início",
        [
            ft.Text(f"Olá, {primeiro_nome}!", size=24, weight=ft.FontWeight.BOLD),
            ft.Row([situacao, ft.TextButton("Ver plano", on_click=ir_para_planos)]),
            c.cartao(
                f"Treino do dia: {treino['nome']}",
                [ft.Text(f"• {item}") for item in treino["itens"]],
                etiqueta=EXEMPLO,
            ),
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
                [ft.Text(f"Você tem {exemplos.MENSAGENS_NOVAS} mensagens novas da instrutora.")],
                etiqueta=EXEMPLO,
            ),
        ],
        acoes=[ft.TextButton("Sair", on_click=sair)],
    )


def _resumo_da_assinatura(assinatura: dict | None) -> str:
    if assinatura is None:
        return "Você ainda não tem plano."
    plano = assinatura["plano"]["nome"]
    return f"Plano {plano}: {formatacao.status_da_assinatura(assinatura['status'])}"
