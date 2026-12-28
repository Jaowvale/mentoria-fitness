"""Tela 3: Início. Seu treino, próxima mentoria, avisos e mensagens novas."""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import checkin, conta, mentorias, treinos
from mentoria_app.telas import componentes as c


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

    async def carregar_mensagens():
        try:
            conversa = await asyncio.to_thread(app.cliente.minha_conversa)
        except ErroApi as falha:
            mensagens.value = str(falha)
        else:
            mensagens.value = formatacao.mensagens_novas(conversa["nao_lidas"])
        app.page.update()

    async def abrir_chat(_=None):
        await app.ir("/mentoria")

    avisos = ft.Column([ft.Text("Carregando...")], spacing=8)

    async def carregar_avisos():
        try:
            fixados = await asyncio.to_thread(app.cliente.avisos)
        except ErroApi as falha:
            avisos.controls = [ft.Text(str(falha))]
        else:
            avisos.controls = [ft.Text(f"📌 {aviso['texto']}") for aviso in fixados] or [
                ft.Text("Nenhum aviso por enquanto.")
            ]
        app.page.update()

    async def ao_receber(aviso):
        da_sala = aviso["tipo"] == "mensagem_sala"
        if not da_sala:
            await carregar_mensagens()
        # Só a instrutora publica aviso; conversa de colega não precisa recarregar nada.
        if aviso["tipo"] == "conectado" or (da_sala and aviso["mensagem"]["da_instrutora"]):
            await carregar_avisos()

    app.acompanhar("/inicio", ao_receber)
    app.page.run_task(carregar_avisos)
    app.page.run_task(carregar_mensagens)
    app.page.run_task(carregar_assinatura)
    app.page.run_task(carregar_treino)

    lembrete, carregar_lembrete = _lembrete_do_checkin(app)
    app.page.run_task(carregar_lembrete)
    proxima_mentoria, carregar_mentoria = _proxima_mentoria(app)
    app.page.run_task(carregar_mentoria)

    async def ir_para_planos(_=None):
        await app.ir("/planos")

    async def ir_para_conta(_=None):
        await app.ir(conta.ROTA)

    async def sair(_=None):
        await app.sair()

    return c.tela(
        "/inicio",
        "Início",
        [
            ft.Text(f"Olá, {primeiro_nome}!", size=24, weight=ft.FontWeight.BOLD),
            ft.Row([situacao, ft.TextButton("Ver plano", on_click=ir_para_planos)]),
            lembrete,
            ft.Text("Seu treino", size=16, weight=ft.FontWeight.BOLD),
            treino_do_aluno,
            proxima_mentoria,
            c.cartao(
                "Avisos da instrutora",
                [avisos],
            ),
            c.cartao(
                "Mensagens",
                [mensagens, ft.TextButton("Abrir o chat", on_click=abrir_chat)],
            ),
        ],
        acoes=[
            ft.IconButton(
                ft.Icons.ACCOUNT_CIRCLE_OUTLINED, tooltip="Minha conta", on_click=ir_para_conta
            ),
            ft.TextButton("Sair", on_click=sair),
        ],
        menu=c.menu(app, "/inicio"),
    )


def _lembrete_do_checkin(app) -> tuple:
    """(cartão, função que carrega). Só aparece se o check-in da semana estiver faltando."""

    async def abrir(_=None):
        await app.ir(checkin.ROTA)

    cartao = c.cartao(
        checkin.TITULO,
        [
            ft.Text("Conte para a instrutora como foi a sua semana."),
            ft.FilledButton("Fazer o check-in", on_click=abrir),
        ],
    )
    cartao.visible = False

    async def carregar():
        try:
            situacao = await asyncio.to_thread(app.cliente.checkin_da_semana)
        except ErroApi:
            return  # sem o chat no plano, ou sem internet: é só um lembrete
        cartao.visible = not situacao["feito"]
        app.page.update()

    return cartao, carregar


def _proxima_mentoria(app) -> tuple:
    """(cartão, função que carrega) da mentoria ao vivo mais perto."""
    linhas = ft.Column([ft.Text("Carregando...")], spacing=4)

    async def abrir(_=None):
        await app.ir(mentorias.ROTA)

    async def carregar():
        try:
            proximas = (await asyncio.to_thread(app.cliente.mentorias))["proximas"]
        except ErroApi as falha:
            linhas.controls = [ft.Text(str(falha))]
        else:
            linhas.controls = (
                mentorias.resumo(proximas[0]) if proximas else [ft.Text(mentorias.SEM_MENTORIAS)]
            )
        app.page.update()

    botao = ft.TextButton("Ver a agenda", on_click=abrir)
    return c.cartao("Próxima mentoria ao vivo", [linhas, botao]), carregar


def _resumo_da_assinatura(assinatura: dict | None) -> str:
    if assinatura is None:
        return "Você ainda não tem plano."
    plano = assinatura["plano"]["nome"]
    return f"Plano {plano}: {formatacao.status_da_assinatura(assinatura['status'])}"
