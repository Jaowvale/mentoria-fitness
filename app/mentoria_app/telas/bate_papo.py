"""A parte igual do chat privado e das salas: lista de balões, campo de texto e histórico.

Enviar vai pela API; o que os outros escrevem chega sozinho (veja tempo_real.py).
Cada tela concreta (conversa.py e sala.py) diz de onde vêm as mensagens e como é o balão.
"""

from itertools import groupby

import flet as ft

from mentoria_app import formatacao, historico, tema
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c


class BatePapo:
    """Guarda as mensagens da tela aberta e redesenha quando algo muda."""

    sem_mensagens = "Nenhuma mensagem ainda."

    def __init__(self, app, rota: str, titulo: str, menu=None, acoes=(), topo=()):
        self.app = app
        self.mensagens: list[dict] = []
        self.tem_mais = False
        self.baloes: dict[int, tuple] = {}  # id -> (mensagem, balão já desenhado)

        self.titulo = ft.Text(titulo)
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
        self.acima_do_campo = ft.Column(spacing=0)  # ex.: a foto que vai junto
        self.view = self._montar(menu, acoes, topo)

        app.ligar_ao_vivo()  # quem acabou de assinar ainda não estava ouvindo
        app.acompanhar(rota, self.ao_receber)
        app.page.run_task(self.carregar)

    def _montar(self, menu, acoes, topo) -> ft.View:
        return ft.View(
            navigation_bar=menu,
            appbar=ft.AppBar(title=self.titulo, actions=list(acoes)),
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            padding=0,
            controls=[
                ft.Container(
                    width=tema.LARGURA_MAXIMA,
                    expand=True,
                    padding=8,
                    content=ft.Column(
                        [*topo, self.lista, self.erro, self.acima_do_campo, self.escrever],
                        spacing=8,
                    ),
                )
            ],
        )

    # O que cada tela concreta define

    async def buscar(self, antes_de: int | None = None) -> dict:
        """Uma página: {"mensagens": [...], "tem_mais": bool, ...}."""
        raise NotImplementedError

    async def publicar(self, texto: str) -> dict:
        """Envia e devolve a mensagem criada."""
        raise NotImplementedError

    def balao(self, mensagem: dict) -> ft.Container:
        raise NotImplementedError

    async def ao_receber_daqui(self, aviso: dict) -> None:
        """Aviso ao vivo que não é "conectado". Ignore os que forem de outra tela."""
        raise NotImplementedError

    def ao_abrir(self, pagina: dict) -> None:
        """Preenche o que vem junto das mensagens (título, avisos...)."""

    async def depois_de_ver(self) -> None:
        """Roda depois de mostrar mensagens recebidas."""

    def tem_o_que_enviar(self, texto: str) -> bool:
        return bool(texto)

    def depois_de_enviar(self) -> None:
        """Limpa o que a tela concreta acrescentou ao envio."""

    # Dados

    async def carregar(self) -> None:
        try:
            pagina = await self.buscar()
        except ErroApi as falha:
            if self.mensagens:
                self._falhou(falha)
            else:
                self.lista.controls = [c.aviso_de_falha(self.app, falha)]
                self.app.page.update()
            return
        self.escrever.visible = True
        self.ao_abrir(pagina)
        c.mostrar_erro(self.erro, "")
        mensagens, self.tem_mais = historico.atualizar(self.mensagens, self.tem_mais, pagina)
        self.mostrar(mensagens)
        await self.depois_de_ver()

    async def ao_receber(self, aviso: dict) -> None:
        """ "conectado" recarrega: pode ter chegado algo enquanto a ligação estava fora."""
        if aviso["tipo"] == "conectado":
            await self.carregar()
        else:
            await self.ao_receber_daqui(aviso)

    # Botões

    async def ao_enviar(self, _=None) -> None:
        texto = (self.campo.value or "").strip()
        if self.enviar.disabled or not self.escrever.visible or not self.tem_o_que_enviar(texto):
            return
        self.enviar.disabled = True
        self.app.page.update()
        try:
            nova = await self.publicar(texto)
        except ErroApi as falha:
            c.mostrar_erro(self.erro, str(falha))  # o texto fica no campo para tentar de novo
        else:
            self.campo.value = ""
            self.depois_de_enviar()
            c.mostrar_erro(self.erro, "")
            self.mostrar(historico.juntar(self.mensagens, [nova]))
        self.enviar.disabled = False
        self.app.page.update()

    async def ao_ver_antigas(self, _=None) -> None:
        try:
            pagina = await self.buscar(antes_de=self.mensagens[0]["id"])
        except ErroApi as falha:
            self._falhou(falha)
            return
        self.tem_mais = pagina["tem_mais"]
        self.mostrar(historico.juntar(pagina["mensagens"], self.mensagens))

    def _falhou(self, falha: ErroApi) -> None:
        c.mostrar_erro(self.erro, str(falha))
        self.app.page.update()

    # Desenho

    def mostrar(self, mensagens: list[dict]) -> None:
        self.mensagens = mensagens
        de_cima_para_baixo = []
        if self.tem_mais:
            botao = ft.TextButton("Ver mensagens antigas", on_click=self.ao_ver_antigas)
            de_cima_para_baixo.append(_no_meio(botao))
        for dia, do_dia in groupby(mensagens, key=lambda m: formatacao.dia(m["criada_em"])):
            de_cima_para_baixo.append(_no_meio(c.selo(dia)))
            de_cima_para_baixo.extend(self._balao_pronto(m) for m in do_dia)
        if not mensagens:
            de_cima_para_baixo = [c.vazio(ft.Icons.FORUM, self.sem_mensagens)]
        self.lista.controls = de_cima_para_baixo[::-1]  # reverse=True começa por baixo
        self.app.page.update()

    def _balao_pronto(self, mensagem: dict) -> ft.Container:
        """Reaproveita o balão se nada mudou. Sem isto, cada mensagem nova faria o
        Flet reenviar para a tela a conversa inteira, com todas as fotos."""
        anterior, pronto = self.baloes.get(mensagem["id"], (None, None))
        if anterior != mensagem:
            pronto = self.balao(mensagem)
            self.baloes[mensagem["id"]] = (mensagem, pronto)
        return pronto


def _no_meio(controle) -> ft.Row:
    return ft.Row([controle], alignment=ft.MainAxisAlignment.CENTER)


def balao(mensagem: dict, minha: bool, topo=(), rodape=()) -> ft.Container:
    """Minhas à direita; as dos outros à esquerda. `topo` e `rodape` são extras."""
    hora = ft.Text(formatacao.hora(mensagem["criada_em"]), size=11, color=ft.Colors.OUTLINE)
    return ft.Container(
        alignment=ft.Alignment.CENTER_RIGHT if minha else ft.Alignment.CENTER_LEFT,
        padding=ft.Padding.only(left=48) if minha else ft.Padding.only(right=48),
        content=ft.Container(
            bgcolor=(ft.Colors.PRIMARY_CONTAINER if minha else ft.Colors.SURFACE_CONTAINER_HIGHEST),
            border_radius=16,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            content=ft.Column(
                [
                    *topo,
                    *([ft.Text(mensagem["texto"], selectable=True)] if mensagem["texto"] else []),
                    ft.Row([hora, *rodape], spacing=4, tight=True),
                ],
                spacing=2,
                tight=True,
            ),
        ),
    )
