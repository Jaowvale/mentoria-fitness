"""Minha conta: cancelar o plano e apagar a conta, sempre com confirmação."""

import asyncio
import json

import flet as ft
import httpx

from mentoria_app.telas import conta, planos
from tests.test_mentorias import botoes
from tests.test_sala import textos
from tests.test_sessao import app_com

ASSINATURA = {
    "id": 9,
    "plano": {"id": 1, "nome": "Básico", "nivel": "basico", "preco_mensal": "49.90"},
    "status": "ativa",
    "proximo_vencimento": "2030-01-15",
    "link_pagamento": None,
}


class Backend:
    """`recusa` = resposta para cancelar ou apagar; sem ela, dá tudo certo."""

    def __init__(self, recusa=None):
        self.recusa = recusa
        self.assinatura = ASSINATURA
        self.pedidos = []

    def __call__(self, requisicao):
        caminho = requisicao.url.path.removeprefix("/api")
        corpo = json.loads(requisicao.content) if requisicao.content else None
        if requisicao.method == "GET" and caminho == "/cobranca/minha-assinatura":
            if self.assinatura is None:
                return httpx.Response(404, json={"detail": "sem assinatura"})
            return httpx.Response(200, json=self.assinatura)
        if requisicao.method == "GET":
            return httpx.Response(200, json=[ASSINATURA["plano"]])
        self.pedidos.append((requisicao.method, caminho, corpo))
        if self.recusa:
            return self.recusa
        if requisicao.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(202, json={"detail": "Cancelamento solicitado."})


def abrir(tela, backend):
    """Monta a tela e guarda as janelas que ela abrir em `app.page.janelas`."""
    app = app_com(backend)
    app.aluno = {"nome": "Ana Souza", "email": "ana@exemplo.com", "telefone": ""}
    app.page.janelas = []
    app.page.show_dialog = app.page.janelas.append
    app.page.pop_dialog = app.page.janelas.pop
    app.page.tarefas = []
    app.page.run_task = lambda funcao, *dados: app.page.tarefas.append(funcao(*dados))
    app.mostrar_rota = lambda *_: setattr(app.page, "views", [tela(app)])
    app.mostrar_rota()
    terminar_tarefas(app)
    return app


def terminar_tarefas(app) -> None:
    """O que a tela deixou carregando ao lado."""
    while app.page.tarefas:
        asyncio.run(app.page.tarefas.pop(0))


def na_tela(app) -> str:
    return " ".join(textos(app.page.views[0]))


def tocar(app, nome) -> None:
    _apertar(app, botoes(app.page.views[0])[nome])


def na_janela(app, nome) -> None:
    _apertar(app, {acao.content: acao for acao in app.page.janelas[-1].actions}[nome])


def _apertar(app, botao) -> None:
    resultado = botao.on_click()
    if asyncio.iscoroutine(resultado):
        asyncio.run(resultado)
    terminar_tarefas(app)


# Cancelar o plano


def test_cancelar_pede_confirmacao_e_avisa_que_o_acesso_acaba():
    backend = Backend()
    app = abrir(planos.tela, backend)

    tocar(app, "Cancelar plano")

    assert backend.pedidos == []  # ainda não cancelou nada
    assert "perde o acesso" in " ".join(textos(app.page.janelas[-1]))
    na_janela(app, "Voltar")
    assert (backend.pedidos, app.page.janelas) == ([], [])


def test_cancelamento_confirmado_mostra_que_esta_a_caminho():
    """O status só muda quando o Asaas avisar; até lá, o botão não volta."""
    backend = Backend()
    app = abrir(planos.tela, backend)

    tocar(app, "Cancelar plano")
    na_janela(app, "Cancelar plano")

    assert backend.pedidos == [("POST", "/cobranca/cancelar", None)]
    assert app.page.janelas == []
    assert "Cancelamento pedido" in na_tela(app)
    assert "Cancelar plano" not in botoes(app.page.views[0])

    backend.assinatura = None  # o Asaas confirmou
    tocar(app, "Atualizar situação")
    assert "Assinar o Básico" in botoes(app.page.views[0])


def test_falha_ao_cancelar_aparece_na_janela():
    falha = "Não foi possível falar com o sistema de pagamento."
    app = abrir(planos.tela, Backend(recusa=httpx.Response(502, json={"detail": falha})))

    tocar(app, "Cancelar plano")
    na_janela(app, "Cancelar plano")

    assert falha in textos(app.page.janelas[-1])
    assert app.page.janelas[-1].actions[-1].disabled is False  # dá para tentar de novo


# Apagar a conta


def test_conta_mostra_os_dados_do_aluno():
    app = abrir(conta.tela, Backend())

    assert "ana@exemplo.com" in na_tela(app)


def digitar_senha(app, senha) -> None:
    campo = next(x for x in app.page.janelas[-1].content.controls if isinstance(x, ft.TextField))
    campo.value = senha


def test_apagar_a_conta_pede_a_senha_e_volta_para_a_entrada():
    backend = Backend()
    app = abrir(conta.tela, backend)

    tocar(app, "Apagar minha conta")
    assert backend.pedidos == []
    digitar_senha(app, "Treino#Forte2026")
    na_janela(app, "Apagar para sempre")

    # Uma chamada só: depois de apagar, o token já não vale para pedir "sair".
    assert backend.pedidos == [("DELETE", "/contas/eu", {"senha": "Treino#Forte2026"})]
    assert (app.logado, app.cliente.token, app.page.route) == (False, None, "/")
    assert isinstance(app.page.janelas[-1], ft.SnackBar)


def test_senha_errada_nao_apaga_nem_desloga():
    app = abrir(conta.tela, Backend(httpx.Response(401, json={"detail": "Senha incorreta."})))

    tocar(app, "Apagar minha conta")
    digitar_senha(app, "errada")
    na_janela(app, "Apagar para sempre")

    assert "Senha incorreta." in textos(app.page.janelas[-1])
    assert app.logado
