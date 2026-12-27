"""Check-in semanal: responder, ver o histórico e o lembrete no Início."""

import asyncio
import json

import httpx

from mentoria_app import formatacao
from mentoria_app.telas import checkin, conversa, inicio
from tests.test_sala import textos
from tests.test_sessao import app_com

ANTERIOR = {
    "semana": "2026-12-14",
    "treinos_feitos": 1,
    "disposicao": 2,
    "dor": "ombro",
    "comentario": "",
}


def backend(pedidos=None, feito=False, historico=(), falha=None):
    pedidos = [] if pedidos is None else pedidos

    def responder(requisicao):
        caminho = requisicao.url.path.removeprefix("/api/mentoria")
        pedidos.append((requisicao.method, caminho, requisicao.content))
        if requisicao.method == "POST":
            if falha:
                return httpx.Response(falha[0], json={"detail": falha[1]})
            return httpx.Response(201, json=ANTERIOR)
        if caminho == "/checkin":
            corpo = {"semana": "2026-12-21", "feito": feito, "conversa_id": 4}
            return httpx.Response(200, json=corpo)
        return httpx.Response(200, json=list(historico))

    return responder


def abrir(responder):
    app = app_com(responder)
    app.page.route = "/mentoria/checkin"
    app.page.run_task = lambda *_: None
    tela = checkin._Formulario(app)
    asyncio.run(tela.carregar())
    return tela


def preencher(tela, treinos="3", disposicao="4"):
    tela.treinos.selected, tela.disposicao.selected = {treinos}, {disposicao}


def test_semana_por_extenso():
    assert formatacao.semana("2026-12-28") == "28/12 a 03/01"


def test_quem_ainda_nao_respondeu_ve_as_perguntas():
    tela = abrir(backend(historico=[ANTERIOR]))

    assert tela.perguntas.visible is True
    assert "14/12 a 20/12" in textos(tela.view)
    assert any("ombro" in texto for texto in textos(tela.view))


def test_quem_ja_respondeu_nao_ve_as_perguntas():
    tela = abrir(backend(feito=True))

    assert tela.perguntas.visible is False
    assert checkin.JA_FEITO in textos(tela.view)


def test_enviar_manda_as_respostas_e_volta_para_o_chat():
    pedidos = []
    tela = abrir(backend(pedidos))
    preencher(tela)
    tela.dor.value = "joelho"

    asyncio.run(tela.ao_enviar())

    metodo, caminho, corpo = pedidos[-1]
    assert (metodo, caminho) == ("POST", "/checkin")
    assert json.loads(corpo) == {
        "treinos_feitos": 3,
        "disposicao": 4,
        "dor": "joelho",
        "comentario": "",
    }
    assert tela.app.page.route == "/mentoria"


def test_faltou_escolher_avisa_sem_chamar_o_servidor():
    pedidos = []
    tela = abrir(backend(pedidos))
    preencher(tela)
    tela.disposicao.selected = set()

    asyncio.run(tela.ao_enviar())

    assert tela.erro.value == checkin.FALTOU_ESCOLHER
    assert not any(metodo == "POST" for metodo, *_ in pedidos)


def test_se_falhar_as_respostas_continuam_la():
    tela = abrir(backend(falha=(409, "Você já fez o check-in desta semana.")))
    preencher(tela)
    tela.comentario.value = "Texto que deu trabalho"

    asyncio.run(tela.ao_enviar())

    assert tela.erro.value == "Você já fez o check-in desta semana."
    assert tela.comentario.value == "Texto que deu trabalho"
    assert tela.enviar.disabled is False
    assert tela.app.page.route == "/mentoria/checkin"


def test_sem_plano_mostra_o_motivo():
    motivo = "Seu plano não inclui o chat com a instrutora."
    tela = abrir(lambda _: httpx.Response(403, json={"detail": motivo}))

    assert motivo in textos(tela.view)
    assert tela.perguntas.visible is False


def historico_da_instrutora(responder):
    app = app_com(responder)
    tarefas = []
    app.page.run_task = lambda funcao, *dados: tarefas.append(funcao)
    view = checkin.da_instrutora(app, 4)
    asyncio.run(tarefas[0]())
    return textos(view)


def test_a_instrutora_ve_o_historico_do_aluno():
    pedidos = []

    mostrados = historico_da_instrutora(backend(pedidos, historico=[ANTERIOR]))

    assert pedidos[0][:2] == ("GET", "/conversas/4/checkins")
    assert "14/12 a 20/12" in mostrados


def test_aluno_sem_checkin_ainda():
    assert checkin.SEM_CHECKINS in historico_da_instrutora(backend())


# Atalhos


def test_o_inicio_lembra_so_quem_ainda_nao_fez():
    for feito in (False, True):
        cartao, carregar = inicio._lembrete_do_checkin(app_com(backend(feito=feito)))
        assert cartao.visible is False  # nada pisca na tela antes de saber
        asyncio.run(carregar())
        assert cartao.visible is not feito


def test_o_inicio_nao_lembra_quem_nao_tem_o_chat():
    app = app_com(lambda _: httpx.Response(403, json={"detail": "Seu plano não inclui"}))
    cartao, carregar = inicio._lembrete_do_checkin(app)

    asyncio.run(carregar())

    assert cartao.visible is False


def test_o_chat_leva_ao_checkin_de_cada_perfil():
    for instrutora, destino in ((False, "/mentoria/checkin"), (True, "/conversas/4/checkins")):
        app = app_com(backend())
        app.aluno = {"nome": "Ana", "instrutora": instrutora}
        app.page.run_task = lambda *_: None
        view = conversa.da_instrutora(app, 4) if instrutora else conversa.do_aluno(app)
        (botao,) = [a for a in view.appbar.actions if a.tooltip == "Check-ins da semana"]

        asyncio.run(botao.on_click(None))

        assert app.page.route == destino
