"""Tela 9: Mentorias ao vivo. Agenda, inscrição, "entrar ao vivo" e gravações.

O link do Google Meet só chega do backend para quem se inscreveu e a partir de 15
minutos antes. Por isso a tela se atualiza sozinha: o botão de entrar aparece na hora
certa, sem a pessoa precisar sair e voltar.
"""

import asyncio

import flet as ft

from mentoria_app import formatacao
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ROTA = "/mentorias"
SEGUNDOS_ENTRE_ATUALIZACOES = 60

SEM_MENTORIAS = "Nenhuma mentoria marcada por enquanto."
INSCRICAO_FEITA = "inscrição feita"
PARTICIPAR = "Quero participar"
DESISTIR = "Cancelar inscrição"
ENTRAR = "Entrar ao vivo"
QUANDO_ABRE = "O botão para entrar aparece aqui 15 minutos antes. Avisaremos também por e-mail."


def tela(app) -> ft.View:
    return _Agenda(app).view


def resumo(mentoria: dict) -> list[ft.Text]:
    """Título, dia e hora: usado também no Início."""
    quando = formatacao.quando(mentoria["inicio"])
    situacao = f" · {INSCRICAO_FEITA}" if mentoria["inscrito"] else ""
    return [ft.Text(mentoria["titulo"]), ft.Text(f"{quando}{situacao}", size=12)]


class _Agenda:
    def __init__(self, app):
        self.app = app
        self.erro = c.texto_de_erro()
        self.lista = ft.Column([c.esperando()], spacing=8)
        self.carregou = False
        self.view = c.tela(ROTA, "Mentorias ao vivo", [self.erro, self.lista])
        app.page.run_task(self.carregar)
        app.page.run_task(self.manter_atualizada)

    async def carregar(self) -> None:
        try:
            agenda = await asyncio.to_thread(self.app.cliente.mentorias)
        except ErroApi as falha:
            # Sem internet por um instante (sem status), o que já está na tela continua:
            # sumir com o botão de entrar bem na hora da aula seria pior.
            if falha.status is None and self.carregou:
                return
            self.lista.controls = [c.aviso_de_falha(self.app, falha)]
        else:
            self.carregou = True
            self.lista.controls = self._cartoes(agenda)
        self.app.page.update()

    async def manter_atualizada(self) -> None:
        """Enquanto a tela estiver aberta, busca a agenda de novo a cada minuto."""
        await asyncio.sleep(SEGUNDOS_ENTRE_ATUALIZACOES)
        while self.view in self.app.page.views:
            await self.carregar()
            await asyncio.sleep(SEGUNDOS_ENTRE_ATUALIZACOES)

    def _cartoes(self, agenda: dict) -> list[ft.Control]:
        proximas = [self._cartao(mentoria) for mentoria in agenda["proximas"]]
        controles = proximas or [c.vazio(ft.Icons.EVENT, SEM_MENTORIAS)]
        if agenda["gravacoes"]:
            titulo = ft.Text("Gravações", size=16, weight=ft.FontWeight.BOLD)
            return [*controles, titulo, *[_gravacao(g) for g in agenda["gravacoes"]]]
        return controles

    def _cartao(self, mentoria: dict) -> ft.Card:
        quando = formatacao.quando(mentoria["inicio"])
        return c.cartao(
            mentoria["titulo"],
            [ft.Text(f"{quando} · {mentoria['duracao_minutos']} min"), *self._acoes(mentoria)],
            etiqueta=INSCRICAO_FEITA if mentoria["inscrito"] else None,
        )

    def _acoes(self, mentoria: dict) -> list[ft.Control]:
        cliente, numero = self.app.cliente, mentoria["id"]
        if mentoria["link"]:
            # `url` abre o Meet direto do toque: abrir depois de falar com o servidor
            # seria barrado pelo navegador do celular como pop-up.
            return [
                ft.FilledButton(
                    ENTRAR,
                    icon=ft.Icons.VIDEOCAM,
                    url=mentoria["link"],
                    on_click=self._marcar_presenca(numero),
                )
            ]
        if mentoria["inscrito"]:
            desistir = ft.TextButton(DESISTIR, on_click=self._pedir(cliente.desistir, numero))
            return [ft.Text(QUANDO_ABRE, size=12), desistir]
        return [ft.FilledButton(PARTICIPAR, on_click=self._pedir(cliente.participar, numero))]

    def _pedir(self, acao, mentoria_id: int):
        async def ao_tocar(_=None):
            try:
                await asyncio.to_thread(acao, mentoria_id)
            except ErroApi as falha:
                c.mostrar_erro(self.erro, str(falha))
            else:
                c.mostrar_erro(self.erro, "")
            await self.carregar()

        return ao_tocar

    def _marcar_presenca(self, mentoria_id: int):
        async def ao_tocar(_=None):
            try:
                await asyncio.to_thread(self.app.cliente.marcar_presenca, mentoria_id)
            except ErroApi:
                pass  # a pessoa já está entrando no Meet; a instrutora corrige no painel

        return ao_tocar


def _gravacao(gravacao: dict) -> ft.Card:
    return ft.Card(
        content=ft.ListTile(
            leading=ft.Icon(ft.Icons.PLAY_CIRCLE_OUTLINE),
            title=ft.Text(gravacao["titulo"]),
            subtitle=ft.Text(formatacao.dia(gravacao["inicio"])),
            trailing=ft.Icon(ft.Icons.OPEN_IN_NEW),
            url=gravacao["gravacao"],
        )
    )
