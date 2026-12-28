"""Minha conta: os dados do aluno, o caminho para o plano e o "apagar minha conta" (LGPD)."""

import asyncio

import flet as ft

from mentoria_app.telas import componentes as c

ROTA = "/conta"
O_QUE_SE_PERDE = (
    "Isto cancela o seu plano e apaga para sempre seus dados, treinos, conversas, fotos e "
    "check-ins. Não dá para desfazer."
)


def tela(app) -> ft.View:
    async def ver_plano(_=None):
        await app.ir("/planos")

    async def sair(_=None):
        await app.sair()

    def apagar(_=None):
        _perguntar_se_apaga(app)

    aluno = app.aluno
    return c.tela(
        ROTA,
        "Minha conta",
        [
            c.cartao(
                "Seus dados",
                [
                    ft.Text(dado)
                    for dado in (aluno["nome"], aluno["email"], aluno["telefone"])
                    if dado
                ],
            ),
            c.cartao(
                "Seu plano",
                [
                    ft.Text("Veja a situação, pague ou cancele."),
                    ft.FilledButton("Ver meu plano", on_click=ver_plano),
                ],
            ),
            c.cartao(
                "Apagar a conta",
                [
                    ft.Text("Cancela o plano e apaga todos os seus dados."),
                    c.botao_de_perigo("Apagar minha conta", apagar),
                ],
            ),
        ],
        acoes=[ft.TextButton("Sair", on_click=sair)],
    )


def _perguntar_se_apaga(app) -> None:
    senha = ft.TextField(label="Sua senha", password=True, can_reveal_password=True)

    async def apagar():
        await asyncio.to_thread(app.cliente.apagar_conta, senha.value or "")

    c.confirmar(
        app,
        titulo="Apagar a conta?",
        conteudo=[ft.Text(O_QUE_SE_PERDE), senha],
        botao="Apagar para sempre",
        acao=apagar,
        depois=app.conta_apagada,
    )
