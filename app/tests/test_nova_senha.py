"""Esqueci minha senha: pede o e-mail, depois o código e a senha nova."""

import asyncio
import json

import flet as ft
import httpx

from mentoria_app.aplicativo import ROTAS_PUBLICAS
from mentoria_app.telas import entrar, nova_senha
from tests.test_mentorias import botoes
from tests.test_sala import textos
from tests.test_sessao import app_com


class Backend:
    def __init__(self, **respostas):
        self.respostas = {
            "/contas/senha/codigo": httpx.Response(202, json={"detail": "Se tiver conta, chega."}),
            "/contas/senha": httpx.Response(200, json={"token": "token-novo"}),
            **respostas,
        }
        self.pedidos = []

    def __call__(self, requisicao):
        caminho = requisicao.url.path.removeprefix("/api")
        self.pedidos.append((caminho, json.loads(requisicao.content)))
        return self.respostas[caminho]


def abrir(backend, email=""):
    app = app_com(backend)
    app.aluno = None
    app.email_informado = email
    app.entrou_com = []

    async def entrou(token):
        app.entrou_com.append(token)

    app.entrou = entrou
    return app, nova_senha.tela(app)


def campos(controle) -> dict:
    achados = {controle.label: controle} if isinstance(controle, ft.TextField) else {}
    for filho in [getattr(controle, "content", None), *(getattr(controle, "controls", None) or [])]:
        if isinstance(filho, ft.Control) and filho.visible:
            achados |= campos(filho)
    return achados


def tocar(view, nome) -> None:
    asyncio.run(botoes(view)[nome].on_click())


def test_a_entrada_leva_para_a_tela_com_o_email_ja_digitado():
    app = app_com(Backend())
    view = entrar.tela(app)
    campos(view)["E-mail"].value = "ana@exemplo.com"

    tocar(view, "Esqueci minha senha")

    assert app.page.route == nova_senha.ROTA
    assert ROTAS_PUBLICAS[nova_senha.ROTA] is nova_senha.tela
    assert campos(nova_senha.tela(app))["E-mail"].value == "ana@exemplo.com"


def test_pede_o_codigo_troca_a_senha_e_ja_entra():
    backend = Backend()
    app, view = abrir(backend, "ana@exemplo.com")
    assert list(campos(view)) == ["E-mail"]

    tocar(view, "Enviar código")
    assert "Se tiver conta, chega." in textos(view)
    campos(view)["Código de 6 números"].value = " 123456 "
    campos(view)["Senha nova"].value = "Agachamento#2027"
    tocar(view, "Salvar e entrar")

    assert backend.pedidos == [
        ("/contas/senha/codigo", {"email": "ana@exemplo.com"}),
        (
            "/contas/senha",
            {"email": "ana@exemplo.com", "codigo": "123456", "senha": "Agachamento#2027"},
        ),
    ]
    assert app.entrou_com == ["token-novo"]


def test_quem_ja_tem_o_codigo_nao_precisa_pedir_outro():
    """No celular, abrir o e-mail pode recarregar o app."""
    backend = Backend()
    _, view = abrir(backend, "ana@exemplo.com")

    tocar(view, "Já tenho um código")

    assert backend.pedidos == []
    assert "Código de 6 números" in campos(view)


def test_sem_email_nao_pede_nada():
    backend = Backend()
    _, view = abrir(backend)

    tocar(view, "Enviar código")

    assert backend.pedidos == []
    assert "Preencha o e-mail." in textos(view)


def test_codigo_errado_mostra_o_motivo_e_deixa_tentar_de_novo():
    recusa = httpx.Response(400, json={"detail": "Código errado ou vencido."})
    app, view = abrir(Backend(**{"/contas/senha": recusa}), "ana@exemplo.com")
    tocar(view, "Já tenho um código")

    tocar(view, "Salvar e entrar")

    assert "Código errado ou vencido." in textos(view)
    assert botoes(view)["Salvar e entrar"].disabled is False
    assert app.entrou_com == []
