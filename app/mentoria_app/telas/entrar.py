"""Tela 1a: Entrar com e-mail e senha."""

import asyncio

import flet as ft

from mentoria_app import tema
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c
from mentoria_app.telas import nova_senha


def tela(app) -> ft.View:
    email = ft.TextField(label="E-mail", keyboard_type=ft.KeyboardType.EMAIL, autofocus=True)
    senha = ft.TextField(label="Senha", password=True, can_reveal_password=True)
    erro = c.texto_de_erro()
    rodando = c.carregando()

    async def ao_entrar(_=None):
        if not email.value or not senha.value:
            c.mostrar_erro(erro, "Preencha e-mail e senha.")
            app.page.update()
            return
        botao.disabled, rodando.visible = True, True
        c.mostrar_erro(erro, "")
        app.page.update()
        try:
            # to_thread: a requisição roda "ao lado", sem travar a tela.
            token = await asyncio.to_thread(app.cliente.entrar, email.value.strip(), senha.value)
            await app.entrou(token)
        except ErroApi as falha:
            c.mostrar_erro(erro, str(falha))
            botao.disabled, rodando.visible = False, False
            app.page.update()

    senha.on_submit = ao_entrar  # Enter no campo de senha também entra
    botao = ft.FilledButton("Entrar", on_click=ao_entrar)

    async def ir_para_cadastro(_=None):
        await app.ir("/cadastro")

    async def esqueci(_=None):
        app.email_informado = (email.value or "").strip()
        await app.ir(nova_senha.ROTA)

    return c.tela(
        "/",
        tema.NOME_DO_APP,
        [
            ft.Text("Bem-vindo(a) de volta!", size=24, weight=ft.FontWeight.BOLD),
            ft.Text("Entre para ver seus treinos e falar com a instrutora."),
            email,
            senha,
            erro,
            ft.Row([botao, rodando]),
            ft.TextButton("Esqueci minha senha", on_click=esqueci),
            ft.TextButton("Ainda não tenho conta: criar agora", on_click=ir_para_cadastro),
        ],
    )
