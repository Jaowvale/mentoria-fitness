"""O "maestro" do app: guarda quem está logado e decide qual tela mostrar.

Rotas (como endereços de páginas):
    /                       Entrar
    /cadastro               Criar conta
    /esqueci-a-senha        Criar senha nova com o código do e-mail
    /inicio                 Início
    /biblioteca             Biblioteca      -> /biblioteca/7           exercício 7
    /treinos                Meus treinos    -> /treinos/5              ficha 5
                                            -> /treinos/5/exercicio/7  exercício 7
    /mentoria               Chat            -> /mentoria/checkin       check-in da semana
    /comunidade             Salas de grupo  -> /comunidade/3           sala 3
    /planos                 Planos e pagamento (aberta pelo Início)
    /mentorias              Mentorias ao vivo (aberta pelo Início)
    /conta                  Minha conta (aberta pelo Início)

A instrutora tem outras telas principais:
    /conversas              Conversas       -> /conversas/4            conversa 4
                                            -> /conversas/4/checkins   check-ins do aluno

Quem não entrou só vê as três primeiras. Qualquer outra rota volta para /.
"""

import asyncio

import flet as ft

from mentoria_app import rotas, tempo_real
from mentoria_app.api import ClienteApi, ErroApi
from mentoria_app.config import API_URL
from mentoria_app.telas import (
    biblioteca,
    cadastro,
    checkin,
    comunidade,
    conta,
    conversa,
    conversas,
    entrar,
    exercicio,
    ficha,
    inicio,
    mentorias,
    nova_senha,
    planos,
    sala,
    treinos,
)

ROTAS_PUBLICAS = {
    "/": entrar.tela,
    "/cadastro": cadastro.tela,
    nova_senha.ROTA: nova_senha.tela,
}
TELAS = {
    "/inicio": inicio.tela,
    "/planos": planos.tela,
    "/mentorias": mentorias.tela,
    conta.ROTA: conta.tela,
    "/biblioteca": biblioteca.tela,
    "/biblioteca/{exercicio_id}": exercicio.tela,
    "/treinos": treinos.tela,
    "/treinos/{treino_id}": ficha.tela,
    "/treinos/{treino_id}/exercicio/{exercicio_id}": exercicio.tela,
    "/mentoria": conversa.do_aluno,
    "/mentoria/checkin": checkin.do_aluno,
    "/comunidade": comunidade.tela,
    "/comunidade/{sala_id}": sala.tela,
    "/conversas": conversas.tela,
    "/conversas/{conversa_id}": conversa.da_instrutora,
    "/conversas/{conversa_id}/checkins": checkin.da_instrutora,
}


class Aplicativo:
    def __init__(self, page: ft.Page):
        self.page = page
        self.cliente = ClienteApi(API_URL)  # sem token até o aluno entrar
        self.aluno: dict | None = None
        self.email_informado = ""  # digitado na entrada, reaproveitado em "esqueci a senha"
        # ID da assinatura com cancelamento pedido, enquanto o Asaas não confirma.
        self.cancelamento_pedido: int | None = None
        self._escuta = None  # tarefa que ouve os avisos ao vivo
        self._interessados = {}  # rota da tela -> função que recebe os avisos

    @property
    def logado(self) -> bool:
        return self.aluno is not None

    @property
    def instrutora(self) -> bool:
        return bool(self.aluno and self.aluno.get("instrutora"))

    def mostrar_rota(self, *_) -> None:
        """Roda a cada troca de rota: monta a pilha de telas e mostra a de cima."""
        rota = self.page.route or "/"
        if self.logado:
            self.page.views = self._pilha(rotas.telas_para(rota, self.instrutora))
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
        view = TELAS[modelo](self, **parametros)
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
        self.ligar_ao_vivo()
        if self.instrutora:
            await self.ir(rotas.inicial(instrutora=True))
            return
        assinatura = await asyncio.to_thread(self.cliente.minha_assinatura)
        # Sem assinatura ativa, o primeiro lugar útil é a tela de planos.
        ativa = assinatura is not None and assinatura["status"] == "ativa"
        await self.ir("/inicio" if ativa else "/planos")

    # Avisos ao vivo

    def ligar_ao_vivo(self) -> None:
        """Começa a ouvir, se já não estiver ouvindo."""
        if self.logado and (self._escuta is None or self._escuta.done()):
            url = tempo_real.endereco(self.cliente.base_url)
            self._escuta = self.page.run_task(
                tempo_real.ouvir, url, self.cliente.token, self.receber
            )

    def desligar_ao_vivo(self) -> None:
        if self._escuta is not None:
            self._escuta.cancel()
            self._escuta = None

    def ao_desconectar(self, *_) -> None:
        """Fechou a aba ou bloqueou o celular: não faz sentido continuar ouvindo."""
        self.desligar_ao_vivo()

    def ao_reconectar(self, *_) -> None:
        self.ligar_ao_vivo()

    def acompanhar(self, rota: str, funcao) -> None:
        """A tela da `rota` quer receber os avisos enquanto estiver aberta."""
        self._interessados = {**self._interessados, rota: funcao}

    async def receber(self, aviso: dict) -> None:
        abertas = {view.route for view in self.page.views}
        self._interessados = {r: f for r, f in self._interessados.items() if r in abertas}
        for funcao in self._interessados.values():
            await funcao(aviso)

    async def sair(self) -> None:
        self.desligar_ao_vivo()
        try:
            await asyncio.to_thread(self.cliente.sair)
        except ErroApi:
            pass  # sem internet ou sessão já vencida: o aluno sai do app do mesmo jeito
        await self._esquecer_sessao()

    async def conta_apagada(self) -> None:
        """Como sair, mas sem avisar o backend: o token foi apagado junto com a conta."""
        self.desligar_ao_vivo()
        await self._esquecer_sessao()
        self.page.show_dialog(ft.SnackBar(ft.Text("Sua conta foi apagada.")))

    async def _esquecer_sessao(self) -> None:
        self.cliente = ClienteApi(API_URL)
        self.aluno = None
        self.cancelamento_pedido = None
        await self.ir("/")
