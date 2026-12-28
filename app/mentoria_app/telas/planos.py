"""Tela 2: Planos (Básico x Premium) e o botão que abre o pagamento no Asaas.

O pagamento acontece FORA do app, na página do Asaas (regra do projeto:
nada de compra dentro do app). O app só mostra o link.
"""

import asyncio

import flet as ft

from mentoria_app import formatacao, tema
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c


def tela(app) -> ft.View:
    conteudo = ft.Column([ft.ProgressRing()], spacing=16)

    async def carregar():
        try:
            assinatura = await asyncio.to_thread(app.cliente.minha_assinatura)
            planos = [] if assinatura else await asyncio.to_thread(app.cliente.planos)
        except ErroApi as falha:
            conteudo.controls = [ft.Text(str(falha), color=tema.COR_ERRO)]
        else:
            if assinatura:
                conteudo.controls = _minha_assinatura(app, assinatura)
            else:
                conteudo.controls = [_cartao_do_plano(app, plano) for plano in planos]
        app.page.update()

    app.page.run_task(carregar)  # busca os dados depois de a tela aparecer

    async def sair(_=None):
        await app.sair()

    return c.tela(
        "/planos",
        "Planos",
        [ft.Text("Escolha seu plano", size=22, weight=ft.FontWeight.BOLD), conteudo],
        acoes=[ft.TextButton("Sair", on_click=sair)],
    )


O_QUE_ACONTECE_AO_CANCELAR = (
    "Você perde o acesso assim que o Asaas confirmar, mesmo que o mês já esteja pago. "
    "Não haverá novas cobranças. Para voltar, é só assinar de novo."
)


def _cartao_do_plano(app, plano: dict) -> ft.Card:
    beneficios = tema.BENEFICIOS_POR_NIVEL.get(plano["nivel"], [])
    cpf = ft.TextField(
        label="CPF de quem paga",
        hint_text="000.000.000-00",
        keyboard_type=ft.KeyboardType.NUMBER,
        helper="Só o Asaas usa o CPF. O app não guarda.",
    )
    erro = c.texto_de_erro()

    async def ao_assinar(_=None):
        if not (cpf.value or "").strip():
            c.mostrar_erro(erro, "Informe o CPF de quem vai pagar.")
            app.page.update()
            return
        botao.disabled = True
        c.mostrar_erro(erro, "")
        app.page.update()
        try:
            await asyncio.to_thread(app.cliente.assinar, plano["id"], cpf.value or "")
        except ErroApi as falha:
            c.mostrar_erro(erro, str(falha))
            botao.disabled = False
            app.page.update()
            return
        app.mostrar_rota()  # recarrega a tela, agora com a assinatura

    botao = ft.FilledButton(f"Assinar o {plano['nome']}", on_click=ao_assinar)
    return c.cartao(
        plano["nome"],
        [
            ft.Text(f"{formatacao.preco(plano['preco_mensal'])} por mês", size=18),
            *[ft.Text(f"✓ {item}") for item in beneficios],
            cpf,
            erro,
            botao,
        ],
    )


def _minha_assinatura(app, assinatura: dict) -> list:
    plano = assinatura["plano"]
    linhas = [
        ft.Text(f"Plano {plano['nome']} · {formatacao.preco(plano['preco_mensal'])}/mês"),
        ft.Text(f"Situação: {formatacao.status_da_assinatura(assinatura['status'])}"),
        ft.Text(f"Próximo vencimento: {formatacao.data_curta(assinatura['proximo_vencimento'])}"),
    ]
    if assinatura["status"] != "ativa" and assinatura.get("link_pagamento"):
        # `url` abre a página de pagamento do Asaas no navegador.
        linhas.append(ft.FilledButton("Pagar no Asaas", url=assinatura["link_pagamento"]))
        linhas.append(
            ft.Text("Depois de pagar, a liberação é automática em alguns minutos.", size=12)
        )

    if app.cancelamento_pedido == assinatura["id"]:
        linhas.append(
            ft.Text("Cancelamento pedido. A situação muda aqui quando o Asaas confirmar.")
        )
    else:
        linhas.append(
            c.botao_de_perigo("Cancelar plano", lambda _=None: _cancelar(app, assinatura))
        )

    async def ir_para_inicio(_=None):
        await app.ir("/inicio")

    async def atualizar(_=None):
        app.mostrar_rota()

    return [
        c.cartao("Minha assinatura", linhas),
        ft.Row(
            [
                ft.OutlinedButton("Atualizar situação", on_click=atualizar),
                ft.FilledButton("Ir para o início", on_click=ir_para_inicio),
            ]
        ),
    ]


def _cancelar(app, assinatura: dict) -> None:
    async def pedir():
        await asyncio.to_thread(app.cliente.cancelar_plano)

    async def mostrar_pedido():
        app.cancelamento_pedido = assinatura["id"]
        app.mostrar_rota()

    c.confirmar(
        app,
        titulo="Cancelar o plano?",
        conteudo=[ft.Text(O_QUE_ACONTECE_AO_CANCELAR)],
        botao="Cancelar plano",
        acao=pedir,
        depois=mostrar_pedido,
    )
