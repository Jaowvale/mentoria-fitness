"""Tela 8: uma sala da Comunidade, com os avisos fixados no topo."""

import asyncio

import flet as ft

from mentoria_app import historico
from mentoria_app.telas.bate_papo import BatePapo, balao


def tela(app, sala_id: int) -> ft.View:
    return _Sala(app, sala_id).view


class _Sala(BatePapo):
    sem_mensagens = "Ninguém escreveu ainda. Que tal dar um oi para a turma?"

    def __init__(self, app, sala_id: int):
        self.sala_id = sala_id
        self.fixadas = ft.Column(spacing=4)
        super().__init__(app, f"/comunidade/{sala_id}", "Sala", topo=[self.fixadas])

    async def buscar(self, antes_de: int | None = None) -> dict:
        return await asyncio.to_thread(self.app.cliente.mensagens_da_sala, self.sala_id, antes_de)

    async def publicar(self, texto: str) -> dict:
        return await asyncio.to_thread(self.app.cliente.enviar_na_sala, self.sala_id, texto)

    def ao_abrir(self, pagina: dict) -> None:
        self.titulo.value = pagina["sala"]
        self.fixadas.controls = [_aviso(mensagem) for mensagem in pagina["fixadas"]]

    async def ao_receber_daqui(self, aviso: dict) -> None:
        if aviso["tipo"] != "mensagem_sala" or aviso["sala_id"] != self.sala_id:
            return
        self.mostrar(historico.juntar(self.mensagens, [aviso["mensagem"]]))
        if aviso["mensagem"]["da_instrutora"]:
            await self.carregar()  # pode ser um aviso fixado, que vai para o topo

    def balao(self, mensagem: dict) -> ft.Container:
        """As dos colegas levam o nome; as minhas não precisam."""
        minha = mensagem["autor_id"] == self.app.aluno["id"]
        return balao(mensagem, minha, topo=[] if minha else [_nome(mensagem)])


def _nome(mensagem: dict) -> ft.Text:
    da_instrutora = mensagem["da_instrutora"]
    return ft.Text(
        f"{mensagem['autor']} · Instrutora" if da_instrutora else mensagem["autor"],
        size=12,
        weight=ft.FontWeight.BOLD,
        color=ft.Colors.PRIMARY if da_instrutora else ft.Colors.ON_SURFACE_VARIANT,
    )


def _aviso(mensagem: dict) -> ft.Container:
    return ft.Container(
        content=ft.Text(f"📌 {mensagem['texto']}", max_lines=3, overflow=ft.TextOverflow.ELLIPSIS),
        bgcolor=ft.Colors.SECONDARY_CONTAINER,
        border_radius=12,
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
    )
