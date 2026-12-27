"""Tela 7: Minha mentoria. O chat privado, igual para o aluno e para a instrutora."""

import asyncio

import flet as ft

from mentoria_app import historico
from mentoria_app.api import ErroApi
from mentoria_app.telas import componentes as c
from mentoria_app.telas.bate_papo import BatePapo, balao

ROTA_DO_ALUNO = "/mentoria"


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
        super().__init__(app, rota, titulo, menu, acoes=[self.resolver])

    async def buscar(self, antes_de: int | None = None) -> dict:
        if self.conversa_id is None:
            self.conversa_id = await self.descobrir_id()
        return await asyncio.to_thread(self.app.cliente.mensagens, self.conversa_id, antes_de)

    async def publicar(self, texto: str) -> dict:
        return await asyncio.to_thread(self.app.cliente.enviar_mensagem, self.conversa_id, texto)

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
        if not minha:
            return balao(mensagem, minha)
        icone = ft.Icons.DONE_ALL if mensagem["lida"] else ft.Icons.DONE
        dica = "Lida" if mensagem["lida"] else "Enviada"
        return balao(mensagem, minha, rodape=[ft.Icon(icone, size=14, tooltip=dica)])
