"""Cliente da API: o "telefone" do app para falar com o backend.

Os testes usam um servidor falso (httpx.MockTransport): nada sai do computador,
e dá para simular qualquer resposta, inclusive erros e falta de internet.
"""

import json

import httpx
import pytest

from mentoria_app.api import ClienteApi, ErroApi

BASE = "http://servidor-de-teste/api"


def cliente_com(responder, token=None):
    """Cria um cliente cujo "servidor" é a função `responder`."""
    return ClienteApi(BASE, token=token, transport=httpx.MockTransport(responder))


def responde(status, corpo=None):
    return lambda requisicao: httpx.Response(status, json=corpo)


# Entrar e cadastrar


def test_entrar_envia_email_e_senha_e_devolve_o_token():
    enviados = []

    def responder(requisicao):
        enviados.append((requisicao.url.path, json.loads(requisicao.content)))
        return httpx.Response(200, json={"token": "abc123"})

    token = cliente_com(responder).entrar("ana@exemplo.com", "Treino#Forte2026")

    assert token == "abc123"
    assert enviados == [
        ("/api/contas/login", {"email": "ana@exemplo.com", "senha": "Treino#Forte2026"})
    ]


def test_senha_errada_mostra_a_mensagem_do_servidor():
    cliente = cliente_com(responde(401, {"detail": "E-mail ou senha incorretos."}))

    with pytest.raises(ErroApi, match="E-mail ou senha incorretos."):
        cliente.entrar("ana@exemplo.com", "errada")


def test_cadastrar_envia_o_consentimento_e_devolve_token_e_aluno():
    enviados = []

    def responder(requisicao):
        enviados.append(json.loads(requisicao.content))
        aluno = {"id": 1, "nome": "Ana", "email": "ana@exemplo.com", "telefone": ""}
        return httpx.Response(201, json={"token": "abc123", "aluno": aluno})

    resposta = cliente_com(responder).cadastrar(
        nome="Ana", email="ana@exemplo.com", senha="Treino#Forte2026", aceita_termos=True
    )

    assert resposta["token"] == "abc123"
    assert enviados[0]["aceita_termos"] is True


# Mensagens de erro em português, sem detalhes técnicos


def test_varias_mensagens_do_servidor_viram_uma_por_linha():
    corpo = {"detail": ["Esta senha é muito curta.", "Esta senha é muito comum."]}
    cliente = cliente_com(responde(400, corpo))

    with pytest.raises(ErroApi) as erro:
        cliente.cadastrar(nome="Ana", email="a@b.com", senha="123", aceita_termos=True)

    assert str(erro.value) == "Esta senha é muito curta.\nEsta senha é muito comum."


def test_campo_invalido_vira_mensagem_amigavel():
    # 422 é o erro do Ninja para JSON fora do formato; o corpo é técnico demais para o aluno.
    corpo = {"detail": [{"loc": ["body", "dados", "email"], "msg": "value is not valid"}]}
    cliente = cliente_com(responde(422, corpo))

    with pytest.raises(ErroApi, match="Confira o campo: e-mail."):
        cliente.entrar("nao-e-email", "x")


def test_nome_do_campo_aparece_como_o_aluno_conhece():
    corpo = {"detail": [{"loc": ["body", "dados", "cpf"], "msg": "Value error, CPF inválido"}]}
    cliente = cliente_com(responde(422, corpo), token="abc")

    with pytest.raises(ErroApi, match="Confira o campo: CPF."):
        cliente.assinar(plano_id=1, cpf="111")


def test_muitas_tentativas_pede_para_esperar():
    cliente = cliente_com(responde(429, {"detail": "Too Many Requests"}))

    with pytest.raises(ErroApi, match="Muitas tentativas"):
        cliente.entrar("ana@exemplo.com", "x")


def test_erro_no_servidor_nao_mostra_detalhe_tecnico():
    cliente = cliente_com(lambda requisicao: httpx.Response(500, text="Traceback ..."))

    with pytest.raises(ErroApi) as erro:
        cliente.planos()

    assert "Traceback" not in str(erro.value)
    assert "servidor" in str(erro.value)


@pytest.mark.parametrize("status", [502, 503])
def test_servico_de_fora_com_problema_mostra_o_motivo(status):
    """Asaas ou fila fora do ar: o backend explica, e o aluno precisa saber que não deu certo."""
    cliente = cliente_com(responde(status, {"detail": "Não foi possível cancelar agora."}))

    with pytest.raises(ErroApi, match="Não foi possível cancelar agora."):
        cliente.cancelar_plano()


def test_proxy_fora_do_ar_nao_mostra_a_pagina_dele():
    cliente = cliente_com(lambda _: httpx.Response(502, text="<html>Bad Gateway</html>"))

    with pytest.raises(ErroApi, match="O servidor teve um problema"):
        cliente.cancelar_plano()


def test_sem_internet_vira_mensagem_amigavel():
    def responder(requisicao):
        raise httpx.ConnectError("falhou", request=requisicao)

    with pytest.raises(ErroApi, match="Sem conexão"):
        cliente_com(responder).planos()


# Rotas que exigem login


def test_cliente_autenticado_envia_o_token():
    cabecalhos = []

    def responder(requisicao):
        cabecalhos.append(requisicao.headers.get("authorization"))
        return httpx.Response(200, json={"id": 1, "nome": "Ana", "email": "a@b.com"})

    cliente_com(responder).autenticado("abc123").eu()

    assert cabecalhos == ["Bearer abc123"]


def test_autenticado_cria_outro_cliente_sem_mudar_o_original():
    original = cliente_com(responde(200, {}))

    novo = original.autenticado("abc123")

    assert original.token is None
    assert novo.token == "abc123"


def test_sem_assinatura_devolve_none():
    cliente = cliente_com(responde(404, {"detail": "Você ainda não tem assinatura."}), "abc")

    assert cliente.minha_assinatura() is None


def test_assinar_envia_plano_e_cpf():
    enviados = []

    def responder(requisicao):
        enviados.append((requisicao.url.path, json.loads(requisicao.content)))
        return httpx.Response(201, json={"id": 1, "status": "pendente", "link_pagamento": "x"})

    cliente_com(responder, token="abc").assinar(plano_id=2, cpf="529.982.247-25")

    assert enviados == [("/api/cobranca/assinar", {"plano_id": 2, "cpf": "529.982.247-25"})]


def test_planos_devolve_a_lista():
    planos = [{"id": 1, "nome": "Básico", "nivel": "basico", "preco_mensal": "49.90"}]

    assert cliente_com(responde(200, planos)).planos() == planos


# Biblioteca, vídeo e treinos


def cliente_que_anota(corpo):
    """Cliente que responde sempre `corpo` e guarda os pedidos recebidos."""
    pedidos = []

    def responder(requisicao):
        pedidos.append(requisicao)
        return httpx.Response(200, json=corpo)

    return cliente_com(responder, token="abc"), pedidos


def test_biblioteca_manda_so_os_filtros_escolhidos():
    cliente, pedidos = cliente_que_anota([])

    cliente.exercicios(busca="  tríceps ", nivel="iniciante")

    assert pedidos[0].url.path == "/api/conteudo/exercicios"
    assert dict(pedidos[0].url.params) == {"busca": "tríceps", "nivel": "iniciante"}
    assert pedidos[0].headers["Authorization"] == "Bearer abc"


def test_biblioteca_sem_filtro_nao_manda_nada_na_url():
    cliente, pedidos = cliente_que_anota([])

    cliente.exercicios()

    assert dict(pedidos[0].url.params) == {}


@pytest.mark.parametrize(
    ("metodo", "argumentos", "caminho"),
    [
        ("filtros_da_biblioteca", (), "/api/conteudo/exercicios/filtros"),
        ("exercicio", (7,), "/api/conteudo/exercicios/7"),
        ("link_do_video", (3,), "/api/conteudo/videos/3/assistir"),
        ("treinos", (), "/api/conteudo/treinos"),
        ("treino", (5,), "/api/conteudo/treinos/5"),
    ],
)
def test_cada_metodo_chama_a_rota_certa(metodo, argumentos, caminho):
    cliente, pedidos = cliente_que_anota({"ok": True})

    assert getattr(cliente, metodo)(*argumentos) == {"ok": True}
    assert (pedidos[0].method, pedidos[0].url.path) == ("GET", caminho)


def test_sem_plano_o_erro_guarda_o_403_para_a_tela_oferecer_os_planos():
    cliente = cliente_com(responde(403, {"detail": "Seu plano não inclui a biblioteca."}))

    with pytest.raises(ErroApi) as erro:
        cliente.exercicios()

    assert erro.value.status == 403


# Chat


def test_chat_chama_as_rotas_certas():
    pedidos = []

    def responder(requisicao):
        corpo = json.loads(requisicao.content) if requisicao.content else None
        caminho = requisicao.url.raw_path.decode().removeprefix("/api/mentoria")
        pedidos.append((requisicao.method, caminho, corpo))
        return httpx.Response(204) if requisicao.method == "POST" else httpx.Response(200, json=[])

    cliente = cliente_com(responder, token="abc")
    cliente.minha_conversa()
    cliente.conversas()
    cliente.mensagens(4)
    cliente.mensagens(4, antes_de=90)
    cliente.enviar_mensagem(4, "Oi")
    cliente.marcar_como_lida(4)
    cliente.resolver_conversa(4)

    assert pedidos == [
        ("GET", "/conversa", None),
        ("GET", "/conversas", None),
        ("GET", "/conversas/4/mensagens", None),
        ("GET", "/conversas/4/mensagens?antes_de=90", None),
        ("POST", "/conversas/4/mensagens", {"texto": "Oi"}),
        ("POST", "/conversas/4/lida", None),
        ("POST", "/conversas/4/resolver", None),
    ]


# Comunidade


@pytest.mark.parametrize(
    ("chamar", "metodo", "caminho"),
    [
        (lambda c: c.salas(), "GET", "/api/comunidade/salas"),
        (lambda c: c.avisos(), "GET", "/api/comunidade/avisos"),
        (lambda c: c.mensagens_da_sala(3), "GET", "/api/comunidade/salas/3/mensagens"),
        (lambda c: c.enviar_na_sala(3, "Oi"), "POST", "/api/comunidade/salas/3/mensagens"),
    ],
)
def test_rotas_da_comunidade(chamar, metodo, caminho):
    pedidos = []

    def responder(requisicao):
        pedidos.append((requisicao.method, requisicao.url.path))
        return httpx.Response(200, json=[])

    chamar(cliente_com(responder))

    assert pedidos == [(metodo, caminho)]
