"""Tela de uma sala de grupo e a lista de salas, com um backend falso."""

import asyncio

import httpx

from mentoria_app.telas import componentes, comunidade, inicio, sala
from tests.test_sessao import app_com

EU, COLEGA, INSTRUTORA = 10, 11, 12


def mensagem(numero, autor_id=COLEGA, autor="Beto L.", da_instrutora=False, texto="Bora?"):
    return {
        "id": numero,
        "autor_id": autor_id,
        "autor": autor,
        "da_instrutora": da_instrutora,
        "texto": texto,
        "criada_em": "2026-12-27T08:05:00-03:00",
    }


AVISO = mensagem(1, INSTRUTORA, "Carla L.", True, "Fecha às 18h")
PAGINA = {
    "sala": "Turma geral",
    "fixadas": [AVISO],
    "mensagens": [AVISO, mensagem(2)],
    "tem_mais": False,
}


def textos(controle) -> list[str]:
    """Todos os textos visíveis dentro de um controle."""
    achados = [controle.value] if hasattr(controle, "value") and controle.value else []
    filhos = [getattr(controle, nome, None) for nome in ("content", "title", "subtitle")]
    filhos += getattr(controle, "controls", None) or []
    for filho in filhos:
        if filho is not None and not isinstance(filho, str):
            achados += textos(filho)
    return achados


def app_do_aluno(responder):
    app = app_com(responder)
    app.aluno = {"id": EU, "nome": "Ana Souza"}
    app.page.run_task = lambda *_: None
    return app


def abrir(responder):
    tela = sala._Sala(app_do_aluno(responder), 3)
    asyncio.run(tela.carregar())
    return tela


def turma(_):
    return httpx.Response(200, json=PAGINA)


def test_mostra_o_nome_da_sala_os_autores_e_o_aviso_fixado():
    tela = abrir(turma)

    assert tela.titulo.value == "Turma geral"
    na_lista = textos(tela.lista)
    assert "Beto L." in na_lista and "Carla L. · Instrutora" in na_lista
    assert any("Fecha às 18h" in t for t in textos(tela.fixadas))


def test_mensagem_nova_da_sala_aparece_na_hora():
    tela = abrir(turma)

    aviso = {"tipo": "mensagem_sala", "sala_id": 3, "mensagem": mensagem(5, texto="Cheguei")}
    asyncio.run(tela.ao_receber(aviso))

    assert tela.mensagens[-1]["texto"] == "Cheguei"


def test_ignora_outra_sala_e_o_chat_privado():
    tela = abrir(turma)

    asyncio.run(tela.ao_receber({"tipo": "mensagem_sala", "sala_id": 99, "mensagem": mensagem(5)}))
    asyncio.run(tela.ao_receber({"tipo": "mensagem", "conversa_id": 3, "mensagem": {"id": 9}}))

    assert [m["id"] for m in tela.mensagens] == [1, 2]


def test_a_minha_mensagem_nao_mostra_o_meu_nome():
    def responder(requisicao):
        if requisicao.method == "POST":
            return httpx.Response(201, json=mensagem(3, EU, "Ana S.", texto="Vamos!"))
        return httpx.Response(200, json=PAGINA)

    tela = abrir(responder)
    tela.campo.value = "Vamos!"
    asyncio.run(tela.ao_enviar())

    assert "Vamos!" in textos(tela.lista)
    assert "Ana S." not in textos(tela.lista)


def test_perdeu_o_plano_ve_o_motivo_e_nao_o_campo():
    motivo = "Seu plano não inclui a comunidade."
    tela = abrir(lambda _: httpx.Response(403, json={"detail": motivo}))

    assert motivo in textos(tela.lista)
    assert tela.escrever.visible is False


def _montar(modulo, responder):
    """Monta uma tela e roda as cargas que ela pediu."""
    app = app_do_aluno(responder)
    cargas = []
    # Com argumentos é a escuta ao vivo, que ficaria esperando um servidor.
    app.page.run_task = lambda funcao, *args: None if args else cargas.append(funcao)
    view = modulo.tela(app)
    for carga in cargas:
        asyncio.run(carga())
    return app, view


def test_lista_de_salas():
    salas = [
        {"id": 3, "nome": "Turma geral", "previa": "Beto L.: Bora?", "ultima_mensagem": None},
        {"id": 4, "nome": "Turma nova", "previa": "", "ultima_mensagem": None},
    ]
    _, view = _montar(comunidade, lambda _: httpx.Response(200, json=salas))

    na_tela = textos(view)
    assert "Turma geral" in na_tela and "Beto L.: Bora?" in na_tela
    assert "Nenhuma mensagem ainda." in na_tela


def test_inicio_mostra_os_avisos_de_verdade():
    respostas = {
        "/api/comunidade/avisos": [
            {"id": 1, "sala_id": 3, "sala": "Turma geral", "texto": "Fecha às 18h"}
        ],
        "/api/mentoria/conversa": {"id": 4, "status": "aberta", "nao_lidas": 0},
        "/api/mentoria/checkin": {"semana": "2026-12-21", "feito": True, "conversa_id": 4},
        "/api/conteudo/treinos": [],
        "/api/mentorias": {"proximas": [], "gravacoes": []},
    }
    app, view = _montar(inicio, lambda r: httpx.Response(200, json=respostas.get(r.url.path)))

    assert "📌 Fecha às 18h" in textos(view)


def test_menu_cabe_no_celular():
    """Mais de 5 abas aperta os nomes na tela."""
    app = app_do_aluno(turma)
    do_aluno = [d.label for d in componentes.menu(app, "/inicio").destinations]
    app.aluno = {"id": INSTRUTORA, "nome": "Carla", "instrutora": True}
    da_instrutora = [d.label for d in componentes.menu(app, "/conversas").destinations]

    assert do_aluno == ["Início", "Biblioteca", "Treinos", "Comunidade", "Chat"]
    assert da_instrutora == ["Conversas", "Comunidade", "Biblioteca", "Treinos"]


def test_aviso_novo_da_instrutora_sobe_para_o_topo_sem_reabrir():
    pagina = {**PAGINA, "fixadas": []}
    tela = abrir(lambda _: httpx.Response(200, json=pagina))
    novo = mensagem(8, INSTRUTORA, "Carla L.", True, "Treino extra no sábado")
    pagina.update(fixadas=[novo], mensagens=[*PAGINA["mensagens"], novo])

    asyncio.run(tela.ao_receber({"tipo": "mensagem_sala", "sala_id": 3, "mensagem": novo}))

    assert textos(tela.fixadas) == ["📌 Treino extra no sábado"]
    assert [m["id"] for m in tela.mensagens] == [1, 2, 8]
