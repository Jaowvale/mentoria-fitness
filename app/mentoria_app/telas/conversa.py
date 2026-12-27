"""Tela 7: Minha mentoria. O chat privado, igual para o aluno e para a instrutora."""

import asyncio
from functools import partial

import flet as ft

from mentoria_app import historico
from mentoria_app.api import ErroApi
from mentoria_app.telas import checkin
from mentoria_app.telas import componentes as c
from mentoria_app.telas.bate_papo import BatePapo, balao
from mentoria_app.telas.seletor_de_foto import SeletorDeFoto

ROTA_DO_ALUNO = "/mentoria"
LADO_DA_FOTO = 220
LADO_DA_PREVIA = 64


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


class _Conversa(BatePapo):
    def __init__(self, app, rota: str, descobrir_id, titulo: str, menu=None):
        self.descobrir_id = descobrir_id
        self.conversa_id: int | None = None
        if not app.instrutora:
            self.sem_mensagens = "Escreva sua dúvida. A instrutora responde por aqui."
        self.resolver = ft.TextButton("Resolver", on_click=self.ao_resolver, visible=False)
        self.foto: bytes | None = None  # escolhida, esperando o "Enviar"
        self.fotos: dict[int, ft.Container] = {}  # id da mensagem -> quadro da foto
        self.previa_da_foto = ft.Container(visible=False)
        super().__init__(
            app, rota, titulo, menu, acoes=[self._botao_do_checkin(app, rota), self.resolver]
        )
        self.seletor = SeletorDeFoto(app, self.ao_escolher_foto, self.ao_falhar_foto)
        self.escrever.controls = [self.seletor.botao, *self.escrever.controls]
        self.acima_do_campo.controls = [self.previa_da_foto]

    @staticmethod
    def _botao_do_checkin(app, rota: str) -> ft.IconButton:
        destino = f"{rota}/checkins" if app.instrutora else checkin.ROTA

        async def abrir(_=None):
            await app.ir(destino)

        return ft.IconButton(ft.Icons.EVENT_NOTE, tooltip="Check-ins da semana", on_click=abrir)

    async def buscar(self, antes_de: int | None = None) -> dict:
        if self.conversa_id is None:
            self.conversa_id = await self.descobrir_id()
        return await asyncio.to_thread(self.app.cliente.mensagens, self.conversa_id, antes_de)

    async def publicar(self, texto: str) -> dict:
        cliente, foto = self.app.cliente, self.foto
        if foto is None:
            return await asyncio.to_thread(cliente.enviar_mensagem, self.conversa_id, texto)
        nova = await asyncio.to_thread(cliente.enviar_foto, self.conversa_id, texto, foto)
        if self.foto is foto:  # senão, a pessoa já escolheu outra enquanto esta ia
            self._trocar_foto(None)
        return nova

    def ao_abrir(self, pagina: dict) -> None:
        if self.app.instrutora:
            self.titulo.value = pagina["aluno"]
            self.resolver.visible = pagina["status"] == "aberta"

    async def ao_receber_daqui(self, aviso: dict) -> None:
        if aviso.get("conversa_id") != self.conversa_id:
            return
        if aviso["tipo"] == "mensagem":
            if self.app.instrutora and not aviso["mensagem"]["da_instrutora"]:
                self.resolver.visible = True  # mensagem do aluno reabre a conversa
            self.mostrar(historico.juntar(self.mensagens, [aviso["mensagem"]]))
            await self.depois_de_ver()
        elif aviso["tipo"] == "lida":
            self.mostrar(historico.marcar_lidas(self.mensagens, aviso["da_instrutora"]))

    async def depois_de_ver(self) -> None:
        if not historico.tem_nova_para(self.mensagens, self.app.instrutora):
            return
        try:
            await asyncio.to_thread(self.app.cliente.marcar_como_lida, self.conversa_id)
        except ErroApi:
            return  # continua como não lida e tenta de novo na próxima mensagem

    # Foto

    def tem_o_que_enviar(self, texto: str) -> bool:
        return bool(texto or self.foto)

    async def ao_escolher_foto(self, foto: bytes) -> None:
        """Mostra antes de enviar: foto errada, aqui, pode ser uma foto íntima."""
        c.mostrar_erro(self.erro, "")
        self._trocar_foto(foto)
        self.app.page.update()

    async def ao_descartar_foto(self, _=None) -> None:
        self._trocar_foto(None)
        self.app.page.update()

    def ao_falhar_foto(self, mensagem: str) -> None:
        c.mostrar_erro(self.erro, mensagem)
        self.app.page.update()

    def _trocar_foto(self, foto: bytes | None) -> None:
        self.foto = foto
        self.previa_da_foto.visible = foto is not None
        self.previa_da_foto.content = foto and ft.Row(
            [
                _imagem(foto, LADO_DA_PREVIA),
                ft.Text("Foto pronta para enviar", expand=True),
                ft.IconButton(
                    ft.Icons.CLOSE, tooltip="Tirar a foto", on_click=self.ao_descartar_foto
                ),
            ]
        )

    def _quadro_da_foto(self, mensagem_id: int) -> ft.Container:
        """O quadro aparece logo; a foto entra nele quando terminar de baixar."""
        if mensagem_id not in self.fotos:
            self.fotos[mensagem_id] = ft.Container(
                width=LADO_DA_FOTO,
                height=LADO_DA_FOTO,
                alignment=ft.Alignment.CENTER,
                content=ft.ProgressRing(),
            )
            self.app.page.run_task(self._baixar_foto, mensagem_id)
        return self.fotos[mensagem_id]

    async def _baixar_foto(self, mensagem_id: int, _=None) -> None:
        quadro = self.fotos[mensagem_id]
        try:
            foto = await asyncio.to_thread(self.app.cliente.foto, mensagem_id)
        except ErroApi as falha:
            quadro.content = ft.Column(
                [ft.Icon(ft.Icons.REFRESH), ft.Text(str(falha), text_align=ft.TextAlign.CENTER)],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
            quadro.on_click = partial(self._baixar_foto, mensagem_id)
        else:
            quadro.content = _imagem(foto, LADO_DA_FOTO)
            quadro.on_click = partial(self._ampliar, foto)
        self.app.page.update()

    async def _ampliar(self, foto: bytes, _=None) -> None:
        """Tela cheia, com zoom de pinça."""

        def fechar(_=None):
            self.app.page.pop_dialog()

        self.app.page.show_dialog(
            ft.AlertDialog(
                content=ft.InteractiveViewer(ft.Image(src=foto, fit=ft.BoxFit.CONTAIN)),
                content_padding=8,
                inset_padding=8,
                actions=[ft.TextButton("Fechar", on_click=fechar)],
            )
        )

    # Resolver

    async def ao_resolver(self, _=None) -> None:
        try:
            await asyncio.to_thread(self.app.cliente.resolver_conversa, self.conversa_id)
        except ErroApi as falha:
            c.mostrar_erro(self.erro, str(falha))
        else:
            self.resolver.visible = False
        self.app.page.update()

    def balao(self, mensagem: dict) -> ft.Container:
        """As minhas levam ✓ (enviada) ou ✓✓ (lida)."""
        minha = mensagem["da_instrutora"] == self.app.instrutora
        topo = [self._quadro_da_foto(mensagem["id"])] if mensagem["tem_foto"] else []
        if not minha:
            return balao(mensagem, minha, topo)
        icone = ft.Icons.DONE_ALL if mensagem["lida"] else ft.Icons.DONE
        dica = "Lida" if mensagem["lida"] else "Enviada"
        return balao(mensagem, minha, topo, [ft.Icon(icone, size=14, tooltip=dica)])


def _imagem(foto: bytes, lado: int) -> ft.Image:
    return ft.Image(
        src=foto,
        width=lado,
        height=lado,
        fit=ft.BoxFit.COVER,
        border_radius=12,
        semantics_label="Foto enviada no chat",
    )
