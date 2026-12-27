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
