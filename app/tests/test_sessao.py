"""O app não pode quebrar quando a sessão vence ou quando o aluno sai da tela.

No Flet, um erro que escapa de um botão derruba o app inteiro ("session crashed").
Aqui uma página falsa faz o papel do navegador.
"""

import asyncio

import flet as ft
import httpx

from mentoria_app.api import ClienteApi, ErroApi
from mentoria_app.aplicativo import Aplicativo
from mentoria_app.telas import componentes, exercicio

SESSAO_VENCIDA = "Sua sessão expirou. Entre de novo."
VIDEO = {"id": 3, "titulo": "Postura", "duracao": 95, "erros_comuns": "", "proporcao": 1.77}


class PaginaFalsa:
    def __init__(self):
        self.route = "/inicio"
        self.views = []
        self.web = False

    def update(self):
        pass

    async def push_route(self, rota):
        self.route = rota


def app_com(responder) -> Aplicativo:
    app = Aplicativo(PaginaFalsa())
    app.cliente = ClienteApi("http://teste/api", "token", httpx.MockTransport(responder))
    app.aluno = {"nome": "Ana"}
    return app


def sessao_vencida(_):
    return httpx.Response(401, json={"detail": SESSAO_VENCIDA})


def sem_internet(requisicao):
    raise httpx.ConnectError("sem rede", request=requisicao)


def test_sair_com_a_sessao_vencida_volta_para_a_entrada():
    app = app_com(sessao_vencida)

    asyncio.run(app.sair())

    assert (app.logado, app.cliente.token, app.page.route) == (False, None, "/")


def test_sair_sem_internet_tambem_funciona():
    app = app_com(sem_internet)

    asyncio.run(app.sair())

    assert (app.logado, app.page.route) == (False, "/")


def test_sessao_vencida_oferece_o_botao_de_entrar_de_novo():
    app = app_com(sessao_vencida)

    aviso = componentes.aviso_de_falha(app, ErroApi(SESSAO_VENCIDA, status=401))
    botao = aviso.controls[-1]

    assert isinstance(botao, ft.FilledButton)
    asyncio.run(botao.on_click())
    assert (app.logado, app.page.route) == (False, "/")


def test_sair_da_tela_antes_do_video_abrir_nao_derruba_o_app():
    """O quadro do vídeo já não está na página quando o link chega."""
    app = app_com(lambda _: httpx.Response(200, json={"url": "https://exemplo.test/v"}))
    quadro = exercicio._video(app, VIDEO).controls[0]

    asyncio.run(quadro.content.on_click())

    assert quadro.content.url == "https://exemplo.test/v"


# Avisos ao vivo


class TarefaFalsa:
    def __init__(self):
        self.cancelada = False

    def done(self):
        return self.cancelada

    def cancel(self):
        self.cancelada = True


def app_ouvindo():
    app = app_com(lambda _: httpx.Response(204))
    tarefas = []

    def run_task(*_):
        tarefas.append(TarefaFalsa())
        return tarefas[-1]

    app.page.run_task = run_task
    app.ligar_ao_vivo()
    return app, tarefas


def test_liga_uma_escuta_so_e_desliga_ao_sair():
    app, tarefas = app_ouvindo()
    app.ligar_ao_vivo()
    assert len(tarefas) == 1

    asyncio.run(app.sair())

    assert tarefas[0].cancelada is True


def test_celular_bloqueado_desliga_a_escuta_e_a_volta_liga_outra():
    app, tarefas = app_ouvindo()

    app.ao_desconectar()
    app.ao_reconectar()

    assert [t.cancelada for t in tarefas] == [True, False]


def test_aviso_so_chega_nas_telas_abertas():
    app = app_com(lambda _: httpx.Response(204))
    recebidos = []

    async def anotar(aviso):
        recebidos.append(aviso)

    app.acompanhar("/mentoria", anotar)
    app.page.views = [ft.View(route="/mentoria")]
    asyncio.run(app.receber({"tipo": "conectado"}))
    app.page.views = [ft.View(route="/treinos")]
    asyncio.run(app.receber({"tipo": "conectado"}))

    assert recebidos == [{"tipo": "conectado"}]
