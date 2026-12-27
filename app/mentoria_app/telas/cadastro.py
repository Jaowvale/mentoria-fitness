"""Tela 1b: Criar conta, com o termo de consentimento (LGPD)."""

import asyncio

import flet as ft

from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

TEXTO_DO_CONSENTIMENTO = (
    "Li e aceito o termo de consentimento e a política de privacidade. "
    "Entendo que meus dados de treino e saúde serão usados só para o meu acompanhamento."
)


def tela(app) -> ft.View:
    nome = ft.TextField(label="Nome", autofocus=True)
    email = ft.TextField(label="E-mail", keyboard_type=ft.KeyboardType.EMAIL)
    telefone = ft.TextField(label="Telefone (opcional)", keyboard_type=ft.KeyboardType.PHONE)
    senha = ft.TextField(
        label="Senha",
        password=True,
        can_reveal_password=True,
        helper="Pelo menos 8 caracteres, sem ser só números.",
    )
    aceite = ft.Checkbox(value=False)
    # Texto ao lado, com expand=True, para quebrar a linha em vez de sair da tela.
    linha_do_aceite = ft.Row(
        [aceite, ft.Text(TEXTO_DO_CONSENTIMENTO, size=13, expand=True)],
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    erro = c.texto_de_erro()
    rodando = c.carregando()

    async def ao_criar(_=None):
        if not aceite.value:
            # O backend também recusa; aqui é só para avisar mais rápido.
            c.mostrar_erro(erro, "Para criar a conta, aceite o termo de consentimento.")
            app.page.update()
            return
        botao.disabled, rodando.visible = True, True
        c.mostrar_erro(erro, "")
        app.page.update()
        try:
            resposta = await asyncio.to_thread(
                app.cliente.cadastrar,
                nome=(nome.value or "").strip(),
                email=(email.value or "").strip(),
                senha=senha.value or "",
                telefone=(telefone.value or "").strip(),
                aceita_termos=True,
            )
            await app.entrou(resposta["token"])
        except ErroApi as falha:
            c.mostrar_erro(erro, str(falha))
            botao.disabled, rodando.visible = False, False
            app.page.update()

    botao = ft.FilledButton("Criar conta", on_click=ao_criar)

    async def voltar(_=None):
        await app.ir("/")

    return c.tela(
        "/cadastro",
        "Criar conta",
        [
            nome,
            email,
            telefone,
            senha,
            linha_do_aceite,
            erro,
            ft.Row([botao, rodando]),
            ft.TextButton("Já tenho conta: entrar", on_click=voltar),
        ],
    )
