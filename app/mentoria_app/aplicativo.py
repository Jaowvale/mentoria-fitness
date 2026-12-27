"""O "maestro" do app: guarda quem está logado e decide qual tela mostrar.

Rotas (como endereços de páginas):
    /           Entrar
    /cadastro   Criar conta
    /planos     Planos e pagamento
    /inicio     Início

Quem não entrou só vê /, /cadastro. Qualquer outra rota volta para /.
"""

import asyncio

import flet as ft

from mentoria_app.api import ClienteApi
from mentoria_app.config import API_URL
from mentoria_app.telas import cadastro, entrar, inicio, planos

ROTAS_PUBLICAS = {"/": entrar.tela, "/cadastro": cadastro.tela}
ROTAS_DO_ALUNO = {"/planos": planos.tela, "/inicio": inicio.tela}


class Aplicativo:
    def __init__(self, page: ft.Page):
        self.page = page
        self.cliente = ClienteApi(API_URL)  # sem token até o aluno entrar
        self.aluno: dict | None = None

    @property
    def logado(self) -> bool:
        return self.aluno is not None

    def mostrar_rota(self, *_) -> None:
        """Roda a cada troca de rota: monta a tela certa e mostra."""
        rota = self.page.route or "/"
        if self.logado:
            fabrica = ROTAS_DO_ALUNO.get(rota, inicio.tela)
        else:
            fabrica = ROTAS_PUBLICAS.get(rota, entrar.tela)
        self.page.views.clear()
        self.page.views.append(fabrica(self))
        self.page.update()

    async def ir(self, rota: str) -> None:
        await self.page.push_route(rota)

    async def entrou(self, token: str) -> None:
        """Depois do login ou cadastro: guarda o token e busca os dados do aluno."""
        self.cliente = self.cliente.autenticado(token)
        self.aluno = await asyncio.to_thread(self.cliente.eu)
        assinatura = await asyncio.to_thread(self.cliente.minha_assinatura)
        # Sem assinatura ativa, o primeiro lugar útil é a tela de planos.
        ativa = assinatura is not None and assinatura["status"] == "ativa"
        await self.ir("/inicio" if ativa else "/planos")

    async def sair(self) -> None:
        try:
            await asyncio.to_thread(self.cliente.sair)
        finally:
            # Mesmo se o servidor falhar, o app esquece o token.
            self.cliente = ClienteApi(API_URL)
            self.aluno = None
            await self.ir("/")
