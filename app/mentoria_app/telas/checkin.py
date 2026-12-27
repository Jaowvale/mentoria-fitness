"""Check-in semanal: o aluno responde uma vez por semana; os dois veem o histórico.

O resumo da resposta também cai no chat (quem faz isso é o backend). Por isso, ao
enviar, o aluno volta para a conversa e já vê o resumo lá.
"""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ROTA = "/mentoria/checkin"
TITULO = "Check-in da semana"
JA_FEITO = "Você já fez o check-in desta semana. O próximo abre na sexta-feira."
FALTOU_ESCOLHER = "Escolha quantos treinos você fez e a sua disposição."
QUEM_VE = "Só você e a instrutora veem as respostas."
SEM_CHECKINS = "Nenhum check-in ainda."


def do_aluno(app) -> ft.View:
    return _Formulario(app).view


def da_instrutora(app, conversa_id: int) -> ft.View:
    lista = ft.Column([c.esperando()], spacing=8)

    async def carregar():
        try:
            feitos = await asyncio.to_thread(app.cliente.checkins, conversa_id)
        except ErroApi as falha:
            lista.controls = [c.aviso_de_falha(app, falha)]
        else:
            lista.controls = _historico(feitos) or [c.vazio(ft.Icons.EVENT_NOTE, SEM_CHECKINS)]
        app.page.update()

    app.page.run_task(carregar)
    return c.tela(f"/conversas/{conversa_id}/checkins", "Check-ins", [lista])


class _Formulario:
    def __init__(self, app):
        self.app = app
        self.topo = ft.Column([c.esperando()])
        self.treinos = _opcoes(range(8))
        self.disposicao = _opcoes(range(1, 6))
        self.dor = ft.TextField(
            label="Sentiu alguma dor? Onde?",
            helper="Se não sentiu, deixe em branco.",
            max_length=300,
        )
        self.comentario = ft.TextField(
            label="Quer contar mais alguma coisa? (opcional)",
            multiline=True,
            min_lines=2,
            max_lines=5,
            max_length=1000,
        )
        self.erro = c.texto_de_erro()
        self.enviar = ft.FilledButton("Enviar para a instrutora", on_click=self.ao_enviar)
        self.perguntas = ft.Column(
            [
                ft.Text("Quantos treinos você fez?"),
                self.treinos,
                ft.Text("Como estava a sua disposição? (1 = sem energia, 5 = ótima)"),
                self.disposicao,
                self.dor,
                self.comentario,
                ft.Text(QUEM_VE, size=12, color=ft.Colors.OUTLINE),
                self.erro,
                self.enviar,
            ],
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            visible=False,
        )
        self.anteriores = ft.Column(spacing=8)
        self.view = c.tela(ROTA, TITULO, [self.topo, self.perguntas, self.anteriores])
        app.page.run_task(self.carregar)

    async def carregar(self) -> None:
        cliente = self.app.cliente
        try:
            situacao = await asyncio.to_thread(cliente.checkin_da_semana)
            feitos = await asyncio.to_thread(cliente.checkins, situacao["conversa_id"])
        except ErroApi as falha:
            self.topo.controls = [c.aviso_de_falha(self.app, falha)]
        else:
            semana = f"Semana de {formatacao.semana(situacao['semana'])}"
            self.topo.controls = [ft.Text(JA_FEITO if situacao["feito"] else semana)]
            self.perguntas.visible = not situacao["feito"]
            if feitos:
                titulo = ft.Text("Seus check-ins", size=16, weight=ft.FontWeight.BOLD)
                self.anteriores.controls = [titulo, *_historico(feitos)]
        self.app.page.update()

    async def ao_enviar(self, _=None) -> None:
        if self.enviar.disabled:
            return
        if not self.treinos.selected or not self.disposicao.selected:
            c.mostrar_erro(self.erro, FALTOU_ESCOLHER)
            self.app.page.update()
            return
        self.enviar.disabled = True
        c.mostrar_erro(self.erro, "")
        self.app.page.update()
        try:
            await asyncio.to_thread(
                self.app.cliente.responder_checkin,
                treinos_feitos=_escolhida(self.treinos),
                disposicao=_escolhida(self.disposicao),
                dor=(self.dor.value or "").strip(),
                comentario=(self.comentario.value or "").strip(),
            )
        except ErroApi as falha:
            c.mostrar_erro(self.erro, str(falha))  # as respostas ficam para tentar de novo
            self.enviar.disabled = False
            self.app.page.update()
        else:
            await self.app.voltar()


def _opcoes(numeros) -> ft.SegmentedButton:
    """Fileira de números para tocar. Começa vazia: um valor já marcado viraria resposta."""
    return ft.SegmentedButton(
        segments=[ft.Segment(value=str(n), label=ft.Text(str(n))) for n in numeros],
        allow_empty_selection=True,
        show_selected_icon=False,
        padding=0,
    )


def _escolhida(opcoes: ft.SegmentedButton) -> int:
    (valor,) = opcoes.selected
    return int(valor)


def _historico(feitos: list[dict]) -> list[ft.Card]:
    return [c.cartao(formatacao.semana(feito["semana"]), _respostas(feito)) for feito in feitos]


def _respostas(feito: dict) -> list[ft.Text]:
    linhas = [
        f"Treinos feitos: {feito['treinos_feitos']} · Disposição: {feito['disposicao']} de 5",
        f"Dor: {feito['dor']}" if feito["dor"] else "Sem dor",
        feito["comentario"],
    ]
    return [ft.Text(linha) for linha in linhas if linha]
