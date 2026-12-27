"""Tela 7: Minha mentoria. O chat privado, igual para o aluno e para a instrutora.

Enviar vai pela API; as mensagens do outro lado chegam sozinhas (veja tempo_real.py).
"""

import asyncio
from itertools import groupby

import flet as ft

from mentoria_app import formatacao, historico, tema
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c

ROTA_DO_ALUNO = "/mentoria"
SEM_MENSAGENS = {
    False: "Escreva sua dúvida. A instrutora responde por aqui.",
    True: "Nenhuma mensagem ainda.",
}


def do_aluno(app) -> ft.View:
    """O aluno tem uma conversa só: o número dela vem da API."""

    async def descobrir() -> int:
        return (await asyncio.to_thread(app.cliente.minha_conversa))["id"]

    menu = c.menu(app, ROTA_DO_ALUNO)
    return _Conversa(app, ROTA_DO_ALUNO, descobrir, "Chat com a instrutora", menu).view


def da_instrutora(app, conversa_id: int) -> ft.View:
    async def descobrir() -> int:
        return conversa_id

    return _Conversa(app, f"/conversas/{conversa_id}", descobrir, "Conversa").view


class _Conversa:
    """Guarda as mensagens da tela aberta e redesenha quando algo muda."""

    def __init__(self, app, rota: str, descobrir_id, titulo: str, menu=None):
        self.app, self.rota, self.descobrir_id = app, rota, descobrir_id
        self.conversa_id: int | None = None
        self.mensagens: list[dict] = []
        self.tem_mais = False

        self.titulo = ft.Text(titulo)
        self.resolver = ft.TextButton("Resolver", on_click=self.ao_resolver, visible=False)
        # reverse: a lista cresce de baixo para cima, como em todo app de conversa.
        self.lista = ft.ListView([c.esperando()], reverse=True, expand=True, spacing=8, padding=12)
        self.erro = c.texto_de_erro()
        self.campo = ft.TextField(
            hint_text="Escreva uma mensagem",
            multiline=True,
            min_lines=1,
            max_lines=4,
            shift_enter=True,  # Enter envia; Shift+Enter pula linha
            on_submit=self.ao_enviar,
            border_radius=24,
            expand=True,
        )
        self.enviar = ft.IconButton(ft.Icons.SEND, tooltip="Enviar", on_click=self.ao_enviar)
        # Só aparece com a conversa aberta: sem plano, seria um campo que não envia nada.
        self.escrever = ft.Row(
            [self.campo, self.enviar],
            vertical_alignment=ft.CrossAxisAlignment.END,
            visible=False,
        )
        self.view = self._montar(menu)

        app.ligar_ao_vivo()  # quem acabou de assinar o Premium ainda não estava ouvindo
        app.acompanhar(rota, self.ao_receber)
        app.page.run_task(self.carregar)

    def _montar(self, menu) -> ft.View:
        return ft.View(
            navigation_bar=menu,
            appbar=ft.AppBar(title=self.titulo, actions=[self.resolver]),
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            padding=0,
            controls=[
                ft.Container(
                    width=tema.LARGURA_MAXIMA,
                    expand=True,
                    padding=8,
                    content=ft.Column([self.lista, self.erro, self.escrever], spacing=8),
                )
            ],
        )

    # Dados

    async def carregar(self) -> None:
        try:
            if self.conversa_id is None:
                self.conversa_id = await self.descobrir_id()
            pagina = await asyncio.to_thread(self.app.cliente.mensagens, self.conversa_id)
        except ErroApi as falha:
            if not self.mensagens:
                self.lista.controls = [c.aviso_de_falha(self.app, falha)]
            else:
                c.mostrar_erro(self.erro, str(falha))
            self.app.page.update()
            return
        if not self.mensagens:
            self.tem_mais = pagina["tem_mais"]
        self.escrever.visible = True
        if self.app.instrutora:
            self.titulo.value = pagina["aluno"]
            self.resolver.visible = pagina["status"] == "aberta"
        c.mostrar_erro(self.erro, "")
        self._mostrar(historico.juntar(self.mensagens, pagina["mensagens"]))
        await self._marcar_como_lida()

    async def ao_receber(self, aviso: dict) -> None:
        """Aviso ao vivo. "conectado" também recarrega: pode ter chegado algo na queda."""
        if aviso["tipo"] == "conectado":
            await self.carregar()
        elif aviso["conversa_id"] != self.conversa_id:
            return
        elif aviso["tipo"] == "mensagem":
            if self.app.instrutora and not aviso["mensagem"]["da_instrutora"]:
                self.resolver.visible = True  # mensagem do aluno reabre a conversa
            self._mostrar(historico.juntar(self.mensagens, [aviso["mensagem"]]))
            await self._marcar_como_lida()
        elif aviso["tipo"] == "lida":
            self._mostrar(historico.marcar_lidas(self.mensagens, aviso["da_instrutora"]))

    async def _marcar_como_lida(self) -> None:
        if not historico.tem_nova_para(self.mensagens, self.app.instrutora):
            return
        try:
            await asyncio.to_thread(self.app.cliente.marcar_como_lida, self.conversa_id)
        except ErroApi:
            return  # continua como não lida e tenta de novo na próxima mensagem

    # Botões

    async def ao_enviar(self, _=None) -> None:
        texto = (self.campo.value or "").strip()
        if not texto or self.conversa_id is None or self.enviar.disabled:
            return
        self.enviar.disabled = True
        self.app.page.update()
        try:
            nova = await asyncio.to_thread(
                self.app.cliente.enviar_mensagem, self.conversa_id, texto
            )
        except ErroApi as falha:
            c.mostrar_erro(self.erro, str(falha))  # o texto fica no campo para tentar de novo
        else:
            self.campo.value = ""
            c.mostrar_erro(self.erro, "")
            self._mostrar(historico.juntar(self.mensagens, [nova]))
        self.enviar.disabled = False
        self.app.page.update()

    async def ao_ver_antigas(self, _=None) -> None:
        try:
            pagina = await asyncio.to_thread(
                self.app.cliente.mensagens, self.conversa_id, self.mensagens[0]["id"]
            )
        except ErroApi as falha:
            c.mostrar_erro(self.erro, str(falha))
            self.app.page.update()
            return
        self.tem_mais = pagina["tem_mais"]
        self._mostrar(historico.juntar(pagina["mensagens"], self.mensagens))

    async def ao_resolver(self, _=None) -> None:
        try:
            await asyncio.to_thread(self.app.cliente.resolver_conversa, self.conversa_id)
        except ErroApi as falha:
            c.mostrar_erro(self.erro, str(falha))
        else:
            self.resolver.visible = False
        self.app.page.update()

    # Desenho

    def _mostrar(self, mensagens: list[dict]) -> None:
        self.mensagens = mensagens
        de_cima_para_baixo = []
        if self.tem_mais:
            botao = ft.TextButton("Ver mensagens antigas", on_click=self.ao_ver_antigas)
            de_cima_para_baixo.append(_no_meio(botao))
        for dia, do_dia in groupby(mensagens, key=lambda m: formatacao.dia(m["criada_em"])):
            de_cima_para_baixo.append(_no_meio(c.selo(dia)))
            de_cima_para_baixo.extend(_balao(m, self.app.instrutora) for m in do_dia)
        if not mensagens:
            de_cima_para_baixo = [c.vazio(ft.Icons.FORUM, SEM_MENSAGENS[self.app.instrutora])]
        self.lista.controls = de_cima_para_baixo[::-1]  # reverse=True começa por baixo
        self.app.page.update()


def _no_meio(controle) -> ft.Row:
    return ft.Row([controle], alignment=ft.MainAxisAlignment.CENTER)


def _balao(mensagem: dict, instrutora: bool) -> ft.Container:
    """Minhas à direita, com ✓ (enviada) ou ✓✓ (lida); as do outro lado à esquerda."""
    minha = mensagem["da_instrutora"] == instrutora
    rodape = [ft.Text(formatacao.hora(mensagem["criada_em"]), size=11, color=ft.Colors.OUTLINE)]
    if minha:
        icone = ft.Icons.DONE_ALL if mensagem["lida"] else ft.Icons.DONE
        rodape.append(ft.Icon(icone, size=14, tooltip="Lida" if mensagem["lida"] else "Enviada"))
    return ft.Container(
        alignment=ft.Alignment.CENTER_RIGHT if minha else ft.Alignment.CENTER_LEFT,
        padding=ft.Padding.only(left=48) if minha else ft.Padding.only(right=48),
        content=ft.Container(
            bgcolor=(ft.Colors.PRIMARY_CONTAINER if minha else ft.Colors.SURFACE_CONTAINER_HIGHEST),
            border_radius=16,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            content=ft.Column(
                [
                    ft.Text(mensagem["texto"], selectable=True),
                    ft.Row(rodape, spacing=4, tight=True),
                ],
                spacing=2,
                tight=True,
            ),
        ),
    )
