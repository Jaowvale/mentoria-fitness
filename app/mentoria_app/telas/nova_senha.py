"""Esqueci minha senha: o código chega por e-mail e a senha nova é criada aqui mesmo."""

import asyncio

import flet as ft

from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ROTA = "/esqueci-a-senha"


def tela(app) -> ft.View:
    email = ft.TextField(
        label="E-mail", value=app.email_informado, keyboard_type=ft.KeyboardType.EMAIL
    )
    codigo = ft.TextField(label="Código de 6 números", keyboard_type=ft.KeyboardType.NUMBER)
    senha = ft.TextField(
        label="Senha nova",
        password=True,
        can_reveal_password=True,
        helper="Pelo menos 8 caracteres, com letras.",
    )
    aviso = ft.Text("", visible=False)
    erro = c.texto_de_erro()
    rodando = c.carregando()

    def mostrar_segundo_passo(mensagem: str = "") -> None:
        aviso.value, aviso.visible = mensagem, bool(mensagem)
        segundo_passo.visible = True
        ja_tenho.visible = False
        enviar.content = "Enviar outro código"

    async def fazer(pedido) -> None:
        """Roda o pedido com os botões travados; se falhar, mostra o motivo."""
        if not (email.value or "").strip():
            c.mostrar_erro(erro, "Preencha o e-mail.")
            app.page.update()
            return
        enviar.disabled = salvar.disabled = rodando.visible = True
        c.mostrar_erro(erro, "")
        app.page.update()
        try:
            await pedido(email.value.strip())
        except ErroApi as falha:
            c.mostrar_erro(erro, str(falha))
        enviar.disabled = salvar.disabled = rodando.visible = False
        app.page.update()

    async def pedir(endereco: str) -> None:
        mostrar_segundo_passo(await asyncio.to_thread(app.cliente.pedir_codigo, endereco))

    async def trocar(endereco: str) -> None:
        token = await asyncio.to_thread(
            app.cliente.trocar_senha, endereco, (codigo.value or "").strip(), senha.value or ""
        )
        await app.entrou(token)

    async def ao_enviar(_=None):
        await fazer(pedir)

    async def ao_salvar(_=None):
        await fazer(trocar)

    async def ao_ter_codigo(_=None):
        mostrar_segundo_passo()
        app.page.update()

    async def voltar(_=None):
        await app.ir("/")

    enviar = ft.OutlinedButton("Enviar código", on_click=ao_enviar)
    ja_tenho = ft.TextButton("Já tenho um código", on_click=ao_ter_codigo)
    salvar = ft.FilledButton("Salvar e entrar", on_click=ao_salvar)
    senha.on_submit = ao_salvar
    segundo_passo = ft.Column(
        [codigo, senha, salvar],
        spacing=16,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        visible=False,
    )
    return c.tela(
        ROTA,
        "Criar senha nova",
        [
            ft.Text("Vamos enviar um código para o e-mail da sua conta."),
            email,
            ft.Row([enviar, ja_tenho, rodando], wrap=True),
            aviso,
            erro,
            segundo_passo,
            ft.TextButton("Voltar para a entrada", on_click=voltar),
        ],
    )
