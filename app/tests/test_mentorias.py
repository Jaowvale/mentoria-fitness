"""Mentorias ao vivo: agenda, inscrição, entrar na sala e o cartão do Início."""

import asyncio
from datetime import date

import flet as ft
import httpx
import pytest

from mentoria_app import formatacao
from mentoria_app.telas import inicio, mentorias
from tests.test_sala import textos
from tests.test_sessao import app_com

LINK = "https://meet.google.com/abc"
SEM_PLANO = "Seu plano não inclui as mentorias ao vivo."


def mentoria(**mudancas) -> dict:
    return {
        "id": 7,
        "titulo": "Postura no agachamento",
        "inicio": "2030-01-10T19:00:00-03:00",
        "duracao_minutos": 60,
        "inscrito": False,
        "link": None,
        **mudancas,
    }


GRAVACAO = {
    "id": 2,
    "titulo": "Aquecimento",
    "inicio": "2026-12-20T19:00:00-03:00",
    "gravacao": "https://drive.google.com/x",
}


class Backend:
    def __init__(self, *proximas, gravacoes=(), falha=None):
        self.agenda = {"proximas": list(proximas), "gravacoes": list(gravacoes)}
        self.falha = falha  # resposta de quem não é GET
        self.pedidos = []

    def __call__(self, requisicao):
        caminho = requisicao.url.path.removeprefix("/api/mentorias")
        self.pedidos.append((requisicao.method, caminho))
        if requisicao.method == "GET":
            return httpx.Response(200, json=self.agenda)
        if self.falha:
            return httpx.Response(409, json={"detail": self.falha})
        return httpx.Response(204)


def abrir(responder):
    app = app_com(responder)
    app.page.run_task = lambda *_: None
    tela = mentorias._Agenda(app)
    asyncio.run(tela.carregar())
    return tela


def botoes(controle) -> dict:
    """Todos os botões da tela, pelo texto."""
    achados = {}
    if isinstance(controle, ft.FilledButton | ft.OutlinedButton | ft.TextButton):
        achados[controle.content] = controle
    filhos = [getattr(controle, "content", None), *(getattr(controle, "controls", None) or [])]
    for filho in filhos:
        if isinstance(filho, ft.Control):
            achados |= botoes(filho)
    return achados


@pytest.mark.parametrize(
    ("inicio_da_mentoria", "esperado"),
    [
        ("2026-12-27T19:00:00-03:00", "Hoje às 19:00"),
        ("2026-12-28T08:30:00-03:00", "Amanhã às 08:30"),
        ("2026-12-31T19:00:00-03:00", "Quinta, 31/12 às 19:00"),
        ("2027-01-03T10:00:00-03:00", "Domingo, 03/01 às 10:00"),
    ],
)
def test_quando(inicio_da_mentoria, esperado):
    assert formatacao.quando(inicio_da_mentoria, hoje=date(2026, 12, 27)) == esperado


def test_agenda_mostra_proximas_e_gravacoes():
    tela = abrir(Backend(mentoria(), gravacoes=[GRAVACAO]))

    mostrados = textos(tela.view)
    assert "Postura no agachamento" in mostrados
    assert "Aquecimento" in mostrados


def test_agenda_vazia():
    assert mentorias.SEM_MENTORIAS in textos(abrir(Backend()).view)


def test_participar_e_desistir():
    for inscrito, texto, metodo in (
        (False, mentorias.PARTICIPAR, "POST"),
        (True, mentorias.DESISTIR, "DELETE"),
    ):
        backend = Backend(mentoria(inscrito=inscrito))
        tela = abrir(backend)

        asyncio.run(botoes(tela.view)[texto].on_click(None))

        # Faz o pedido e recarrega a agenda.
        assert backend.pedidos[-2:] == [(metodo, "/7/inscricao"), ("GET", "")]


def test_recusa_do_servidor_aparece_e_a_agenda_continua():
    tela = abrir(Backend(mentoria(), falha="Esta mentoria já acabou."))

    asyncio.run(botoes(tela.view)[mentorias.PARTICIPAR].on_click(None))

    assert tela.erro.value == "Esta mentoria já acabou."
    assert "Postura no agachamento" in textos(tela.view)


def test_na_hora_o_botao_abre_o_link_e_marca_a_presenca():
    backend = Backend(mentoria(inscrito=True, link=LINK))
    tela = abrir(backend)
    entrar = botoes(tela.view)[mentorias.ENTRAR]

    asyncio.run(entrar.on_click(None))

    assert entrar.url == LINK
    assert ("POST", "/7/entrar") in backend.pedidos


def test_sem_link_nao_ha_botao_de_entrar():
    assert mentorias.ENTRAR not in botoes(abrir(Backend(mentoria(inscrito=True))).view)


def test_falha_ao_marcar_presenca_nao_atrapalha_quem_esta_entrando():
    tela = abrir(Backend(mentoria(inscrito=True, link=LINK), falha="Fora de hora"))

    asyncio.run(botoes(tela.view)[mentorias.ENTRAR].on_click(None))

    assert not tela.erro.visible


def test_queda_da_internet_nao_some_com_o_botao_de_entrar():
    tela = abrir(Backend(mentoria(inscrito=True, link=LINK)))

    def sem_rede(requisicao):
        raise httpx.ConnectError("sem rede", request=requisicao)

    tela.app.cliente = app_com(sem_rede).cliente
    asyncio.run(tela.carregar())

    assert mentorias.ENTRAR in botoes(tela.view)


def test_sem_plano_mostra_o_motivo_e_os_planos():
    tela = abrir(lambda _: httpx.Response(403, json={"detail": SEM_PLANO}))

    assert SEM_PLANO in textos(tela.view)
    assert "Ver planos" in botoes(tela.view)


# Início


def cartao_do_inicio(responder) -> list[str]:
    cartao, carregar = inicio._proxima_mentoria(app_com(responder))
    asyncio.run(carregar())
    return textos(cartao)


def test_inicio_mostra_a_mentoria_mais_perto():
    mostrados = cartao_do_inicio(Backend(mentoria(), mentoria(titulo="Outra")))
    assert any("Postura no agachamento" in texto for texto in mostrados)
    assert not any("Outra" in texto for texto in mostrados)


def test_inicio_sem_mentoria_ou_sem_plano():
    assert mentorias.SEM_MENTORIAS in cartao_do_inicio(Backend())
    sem_plano = cartao_do_inicio(lambda _: httpx.Response(403, json={"detail": SEM_PLANO}))
    assert SEM_PLANO in sem_plano
