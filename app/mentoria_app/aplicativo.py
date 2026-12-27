"""O "maestro" do app: guarda quem está logado e decide qual tela mostrar.

Rotas (como endereços de páginas):
    /                       Entrar
    /cadastro               Criar conta
    /inicio                 Início
    /biblioteca             Biblioteca      -> /biblioteca/7           exercício 7
    /treinos                Meus treinos    -> /treinos/5              ficha 5
                                            -> /treinos/5/exercicio/7  exercício 7
    /planos                 Planos e pagamento

Quem não entrou só vê / e /cadastro. Qualquer outra rota volta para /.
"""

import asyncio

import flet as ft

from mentoria_app import rotas
from mentoria_app.api import ClienteApi, ErroApi
from mentoria_app.config import API_URL
from mentoria_app.telas import (
    biblioteca,
    cadastro,
    entrar,
    exercicio,
    ficha,
    inicio,
    planos,
    treinos,
)

ROTAS_PUBLICAS = {"/": entrar.tela, "/cadastro": cadastro.tela}
TELAS_DO_ALUNO = {
    "/inicio": inicio.tela,
    "/planos": planos.tela,
    "/biblioteca": biblioteca.tela,
    "/biblioteca/{exercicio_id}": exercicio.tela,
    "/treinos": treinos.tela,
    "/treinos/{treino_id}": ficha.tela,
    "/treinos/{treino_id}/exercicio/{exercicio_id}": exercicio.tela,
}


class Aplicativo:
    def __init__(self, page: ft.Page):
        self.page = page
        self.cliente = ClienteApi(API_URL)  # sem token até o aluno entrar
        self.aluno: dict | None = None

    @property
    def logado(self) -> bool:
        return self.aluno is not None

    def mostrar_rota(self, *_) -> None:
        """Roda a cada troca de rota: monta a pilha de telas e mostra a de cima."""
        rota = self.page.route or "/"
        if self.logado:
            self.page.views = self._pilha(rotas.cadeia(rota) or ["/inicio"])
        else:
            self.page.views = [ROTAS_PUBLICAS.get(rota, entrar.tela)(self)]
        self.page.update()

    def _pilha(self, cadeia: list[str]) -> list[ft.View]:
        """As telas de trás são reaproveitadas: ao voltar, a busca continua como estava."""
        abertas = {view.route: view for view in self.page.views}
        voltando = len(self.page.views) > len(cadeia)
        *anteriores, atual = cadeia
        pilha = [abertas.get(rota) or self._montar(rota) for rota in anteriores]
        reaproveitada = abertas.get(atual) if voltando else None
        return [*pilha, reaproveitada or self._montar(atual)]

    def _montar(self, rota: str) -> ft.View:
        modelo, parametros = rotas.encontrar(rota)
        view = TELAS_DO_ALUNO[modelo](self, **parametros)
        view.route = rota
        return view

    async def ir(self, rota: str) -> None:
        await self.page.push_route(rota)

    async def voltar(self, *_) -> None:
        """Seta do topo ou botão "voltar" do Android."""
        cadeia = rotas.cadeia(self.page.route or "/")
        if len(cadeia) > 1:
            await self.ir(cadeia[-2])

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
        except ErroApi:
            pass  # sem internet ou sessão já vencida: o aluno sai do app do mesmo jeito
        self.cliente = ClienteApi(API_URL)
        self.aluno = None
        await self.ir("/")
