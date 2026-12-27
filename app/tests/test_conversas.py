"""Lista de conversas da instrutora, com um backend falso."""

import asyncio

import flet as ft
import httpx
import pytest

from mentoria_app.telas import conversas
from tests.test_sala import textos
from tests.test_sessao import app_com

CONVERSA = {
    "id": 4,
    "aluno": "Ana Souza",
    "previa": "Posso trocar o agachamento?",
    "status": "aberta",
    "nao_lidas": 2,
    "ultima_mensagem": "2020-01-05T08:05:00-03:00",
}


def abrir(respostas):
    """Monta a tela e devolve (app, view, pedidos). `respostas` muda a cada pedido."""
    pedidos = []

    def responder(requisicao):
        pedidos.append(requisicao.url.path)
        return httpx.Response(200, json=respostas[min(len(pedidos), len(respostas)) - 1])

    app = app_com(responder)
    app.aluno = {"id": 1, "nome": "Carla", "instrutora": True}
    cargas = []
    app.page.run_task = cargas.append
    view = conversas.tela(app)
    view.route = conversas.ROTA
    app.page.views = [view]
    asyncio.run(cargas[0]())
    return app, view, pedidos


def test_mostra_quem_escreveu_e_quantas_faltam_ler():
    _, view, _ = abrir([[CONVERSA]])

    assert {"Ana Souza", "Posso trocar o agachamento?"} <= set(textos(view))
    linha = view.controls[0].content.controls[0].controls[0].content
    assert [t for c in linha.trailing.controls for t in textos(c)] == ["05/01/2020", "2 novas"]


def test_tocar_abre_a_conversa():
    app, view, _ = abrir([[CONVERSA]])
    linha = view.controls[0].content.controls[0].controls[0].content
    assert isinstance(linha, ft.ListTile)

    asyncio.run(linha.on_click())

    assert app.page.route == "/conversas/4"


def test_sem_conversas_explica_o_que_vai_aparecer():
    _, view, _ = abrir([[]])

    assert "Quando um aluno escrever, a conversa aparece aqui." in textos(view)


@pytest.mark.parametrize(("tipo", "pedidos_ao_todo"), [("mensagem", 2), ("mensagem_sala", 1)])
def test_recarrega_so_quando_o_aviso_muda_a_lista(tipo, pedidos_ao_todo):
    app, _, pedidos = abrir([[], [CONVERSA]])

    asyncio.run(app.receber({"tipo": tipo}))

    assert len(pedidos) == pedidos_ao_todo
