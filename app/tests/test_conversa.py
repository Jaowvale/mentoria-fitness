"""Tela do chat, com um backend falso: o que aparece em cada situação."""

import asyncio

import httpx

from mentoria_app.telas import conversa
from tests.test_sessao import app_com

MENSAGEM = {
    "id": 1,
    "texto": "Oi",
    "da_instrutora": True,
    "lida": False,
    "tem_foto": False,
    "criada_em": "2026-12-27T08:05:00-03:00",
}
PAGINA = {"aluno": "Ana", "status": "aberta", "mensagens": [MENSAGEM], "tem_mais": False}


def abrir(responder):
    """Monta a tela do aluno e roda a carga inicial."""
    app = app_com(responder)
    app.page.run_task = lambda *_: None
    tela = conversa._Conversa(app, "/mentoria", None, "Chat")

    async def descobrir():
        return (await asyncio.to_thread(app.cliente.minha_conversa))["id"]

    tela.descobrir_id = descobrir
    asyncio.run(tela.carregar())
    return tela


def backend(pedidos, falhar_ao_enviar=False):
    def responder(requisicao):
        caminho = requisicao.url.path.removeprefix("/api/mentoria")
        pedidos.append((requisicao.method, caminho))
        if caminho == "/conversa":
            return httpx.Response(200, json={"id": 4, "status": "aberta", "nao_lidas": 1})
        if requisicao.method == "GET":
            return httpx.Response(200, json=PAGINA)
        if caminho.endswith("/mensagens"):
            if falhar_ao_enviar:
                return httpx.Response(500)
            nova = {**MENSAGEM, "id": 2, "texto": "Obrigada!", "da_instrutora": False}
            return httpx.Response(201, json=nova)
        return httpx.Response(204)

    return responder


def test_sem_plano_mostra_o_motivo_e_esconde_o_campo():
    """Campo visível sem conversa seria um botão que não faz nada."""
    motivo = "Seu plano não inclui o chat com a instrutora."
    tela = abrir(lambda _: httpx.Response(403, json={"detail": motivo}))

    assert tela.lista.controls[0].controls[0].value == motivo
    assert tela.escrever.visible is False


def test_abrir_a_conversa_marca_as_recebidas_como_lidas():
    pedidos = []
    tela = abrir(backend(pedidos))

    assert tela.escrever.visible is True
    assert pedidos[-1] == ("POST", "/conversas/4/lida")


def test_enviar_limpa_o_campo_e_mostra_a_mensagem():
    tela = abrir(backend([]))
    tela.campo.value = "  Obrigada! "

    asyncio.run(tela.ao_enviar())

    assert tela.campo.value == ""
    assert [m["texto"] for m in tela.mensagens] == ["Oi", "Obrigada!"]


def test_se_o_envio_falhar_o_texto_nao_se_perde():
    tela = abrir(backend([], falhar_ao_enviar=True))
    tela.campo.value = "Texto longo que deu trabalho"

    asyncio.run(tela.ao_enviar())

    assert tela.campo.value == "Texto longo que deu trabalho"
    assert tela.erro.visible is True
    assert tela.enviar.disabled is False


def test_aviso_de_outra_conversa_e_ignorado():
    tela = abrir(backend([]))

    asyncio.run(
        tela.ao_receber({"tipo": "mensagem", "conversa_id": 99, "mensagem": {**MENSAGEM, "id": 7}})
    )

    assert [m["id"] for m in tela.mensagens] == [1]


def test_mensagem_de_sala_nao_atrapalha_o_chat():
    tela = abrir(backend([]))

    asyncio.run(tela.ao_receber({"tipo": "mensagem_sala", "sala_id": 4, "mensagem": {"id": 7}}))

    assert [m["id"] for m in tela.mensagens] == [1]
