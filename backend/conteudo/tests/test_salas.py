"""Salas de grupo pela API: quem entra, o que vê e o que pode escrever."""

import pytest

from cobranca.models import Assinatura
from contas.models import Aluno, Token
from conteudo.models import Mensagem, Sala

pytestmark = pytest.mark.django_db

SALAS = "/api/comunidade/salas"
AVISOS = "/api/comunidade/avisos"


def mensagens_de(sala):
    return f"{SALAS}/{sala.pk}/mensagens"


@pytest.fixture
def geral(db):
    return Sala.objects.create(nome="Turma geral", nivel_minimo="basico")


@pytest.fixture
def sala_premium(db):
    return Sala.objects.create(nome="Turma Premium", nivel_minimo="premium")


@pytest.fixture
def colega(plano_basico):
    beto = Aluno.objects.create_user(
        email="beto@exemplo.com", password="x", nome="Beto Alves Lima", telefone="11999990000"
    )
    Assinatura.objects.create(
        aluno=beto, plano=plano_basico, status=Assinatura.Status.ATIVA, asaas_id="sub_beto"
    )
    return beto


def enviar(client, sala, texto, auth):
    return client.post(mensagens_de(sala), {"texto": texto}, "application/json", **auth)


# Quem entra


def test_sem_login_nao_ve_nada(client, geral):
    assert client.get(SALAS).status_code == 401
    assert client.get(mensagens_de(geral)).status_code == 401
    assert client.get(AVISOS).status_code == 401


def test_sem_plano_recebe_o_motivo(client, aluno, auth, geral):
    for caminho in (SALAS, mensagens_de(geral), AVISOS):
        resposta = client.get(caminho, **auth)
        assert resposta.status_code == 403
        assert resposta.json()["detail"] == "Seu plano não inclui a comunidade."


def test_basico_ve_so_as_salas_do_plano(client, aluno_basico, auth, geral, sala_premium):
    assert [s["nome"] for s in client.get(SALAS, **auth).json()] == ["Turma geral"]


def test_premium_e_instrutora_veem_todas(
    client, aluno_premium, auth, auth_instrutora, geral, sala_premium
):
    for quem in (auth, auth_instrutora):
        nomes = [s["nome"] for s in client.get(SALAS, **quem).json()]
        assert nomes == ["Turma geral", "Turma Premium"]


def test_sala_de_outro_plano_responde_404_ao_ler_e_ao_escrever(
    client, aluno_basico, auth, sala_premium
):
    assert client.get(mensagens_de(sala_premium), **auth).status_code == 404
    assert enviar(client, sala_premium, "Oi", auth).status_code == 404
    assert not Mensagem.objects.exists()


def test_cancelou_a_assinatura_sai_das_salas(client, aluno_premium, auth, geral):
    aluno_premium.assinaturas.update(status=Assinatura.Status.CANCELADA)

    assert client.get(mensagens_de(geral), **auth).status_code == 403
    assert enviar(client, geral, "Ainda estou aqui?", auth).status_code == 403


# O que vê


def test_lista_mostra_a_ultima_mensagem(client, aluno_basico, auth, geral, colega):
    vazia = client.get(SALAS, **auth).json()[0]
    assert (vazia["previa"], vazia["ultima_mensagem"]) == ("", None)

    Mensagem.objects.create(sala=geral, aluno=aluno_basico, texto="Primeira")
    Mensagem.objects.create(sala=geral, aluno=colega, texto="b" * 2000)

    sala = client.get(SALAS, **auth).json()[0]
    assert sala["previa"] == "Beto L.: " + "b" * 100
    assert sala["ultima_mensagem"]


def test_colega_aparece_so_com_o_primeiro_nome_e_a_inicial(
    client, aluno_basico, auth, geral, colega
):
    """LGPD: a turma não precisa do nome completo, do e-mail nem do telefone."""
    Mensagem.objects.create(sala=geral, aluno=colega, texto="Bom treino!")

    resposta = client.get(mensagens_de(geral), **auth)

    (mensagem,) = resposta.json()["mensagens"]
    assert mensagem["autor"] == "Beto L."
    assert mensagem["autor_id"] == colega.pk
    assert mensagem["da_instrutora"] is False
    corpo = resposta.content.decode()
    assert "Alves" not in corpo and "beto@" not in corpo and "99999" not in corpo


def test_historico_vem_em_paginas(client, aluno_basico, auth, geral):
    for numero in range(35):
        Mensagem.objects.create(sala=geral, aluno=aluno_basico, texto=f"m{numero}")

    recente = client.get(mensagens_de(geral), **auth).json()
    antiga = client.get(
        mensagens_de(geral), {"antes_de": recente["mensagens"][0]["id"]}, **auth
    ).json()

    assert recente["sala"] == "Turma geral"
    assert [m["texto"] for m in recente["mensagens"]] == [f"m{n}" for n in range(5, 35)]
    assert recente["tem_mais"] is True
    assert [m["texto"] for m in antiga["mensagens"]] == [f"m{n}" for n in range(5)]
    assert antiga["tem_mais"] is False


def test_historico_nao_mistura_salas(client, aluno_premium, auth, geral, sala_premium):
    Mensagem.objects.create(sala=sala_premium, aluno=aluno_premium, texto="Só Premium")

    assert client.get(mensagens_de(geral), **auth).json()["mensagens"] == []


def test_numero_de_consultas_nao_cresce_com_as_mensagens(
    client, aluno_basico, auth, geral, django_assert_max_num_queries
):
    for _ in range(20):
        Mensagem.objects.create(sala=geral, aluno=aluno_basico, texto="Oi")

    with django_assert_max_num_queries(8):
        client.get(mensagens_de(geral), **auth)


# Avisos fixados


def test_fixadas_aparecem_na_sala_e_no_inicio(
    client, aluno_basico, auth, geral, sala_premium, instrutora
):
    Mensagem.objects.create(sala=geral, aluno=instrutora, texto="Fecha às 18h", fixada=True)
    Mensagem.objects.create(sala=geral, aluno=instrutora, texto="Não fixada")
    Mensagem.objects.create(sala=sala_premium, aluno=instrutora, texto="Segredo", fixada=True)

    na_sala = client.get(mensagens_de(geral), **auth).json()["fixadas"]
    no_inicio = client.get(AVISOS, **auth).json()

    assert [m["texto"] for m in na_sala] == ["Fecha às 18h"]
    assert [(a["sala_id"], a["sala"], a["texto"]) for a in no_inicio] == [
        (geral.pk, "Turma geral", "Fecha às 18h")
    ]


def test_mostra_so_os_avisos_mais_novos(client, aluno_basico, auth, geral, instrutora):
    for numero in range(5):
        Mensagem.objects.create(sala=geral, aluno=instrutora, texto=f"a{numero}", fixada=True)

    assert [a["texto"] for a in client.get(AVISOS, **auth).json()] == ["a4", "a3", "a2"]


# Escrever


def test_enviar_guarda_e_devolve_a_mensagem(client, aluno_basico, auth, geral):
    resposta = enviar(client, geral, "  Bora treinar?  ", auth)

    assert resposta.status_code == 201
    assert resposta.json()["texto"] == "Bora treinar?"
    assert resposta.json()["autor"] == "Ana S."
    assert geral.mensagens.get().aluno == aluno_basico


def test_mensagem_da_instrutora_vem_marcada(client, auth_instrutora, geral):
    corpo = enviar(client, geral, "Bom dia, turma!", auth_instrutora).json()

    assert (corpo["da_instrutora"], corpo["autor"]) == (True, "Carla L.")


@pytest.mark.parametrize("texto", ["", "   ", "a" * 2001, "a\x00b"])
def test_texto_invalido_e_recusado(client, aluno_basico, auth, geral, texto):
    assert enviar(client, geral, texto, auth).status_code == 422


def test_aluno_nao_consegue_fixar_pela_api(client, aluno_basico, auth, geral):
    client.post(mensagens_de(geral), {"texto": "Oi", "fixada": True}, "application/json", **auth)

    assert geral.mensagens.get().fixada is False


def test_limite_de_envio_e_por_pessoa(client, aluno_basico, auth, geral, colega):
    do_colega = {"HTTP_AUTHORIZATION": f"Bearer {Token.objects.emitir(colega)}"}
    respostas = [enviar(client, geral, "spam", auth).status_code for _ in range(31)]

    assert respostas == [201] * 30 + [429]
    assert enviar(client, geral, "Oi", do_colega).status_code == 201


# Painel


def test_no_painel_a_instrutora_publica_em_nome_dela(admin_client, admin_user, geral):
    admin_client.post(
        "/admin/conteudo/mensagem/add/",
        {"sala": geral.pk, "texto": "Aviso do painel", "fixada": "on"},
    )

    mensagem = geral.mensagens.get()
    assert (mensagem.aluno, mensagem.fixada) == (admin_user, True)


def test_no_painel_ninguem_muda_o_que_o_aluno_escreveu(admin_client, aluno_basico, geral):
    mensagem = Mensagem.objects.create(sala=geral, aluno=aluno_basico, texto="Original")

    admin_client.post(
        f"/admin/conteudo/mensagem/{mensagem.pk}/change/", {"texto": "Trocado", "fixada": "on"}
    )

    mensagem.refresh_from_db()
    assert (mensagem.texto, mensagem.fixada) == ("Original", True)


def test_aviso_do_painel_chega_na_hora(admin_client, geral, monkeypatch):
    enviados = []
    monkeypatch.setattr("conteudo.salas.avisar_ao_confirmar", lambda *dados: enviados.append(dados))

    admin_client.post("/admin/conteudo/mensagem/add/", {"sala": geral.pk, "texto": "Bom dia"})

    ((grupos, evento),) = enviados
    assert grupos == ["comunidade"]
    assert evento["aviso"]["mensagem"]["texto"] == "Bom dia"


def test_apagar_a_conta_apaga_as_mensagens_nas_salas(aluno_basico, geral):
    """LGPD: ninguém sai do app deixando o que escreveu para trás."""
    Mensagem.objects.create(sala=geral, aluno=aluno_basico, texto="Meu joelho dói")

    aluno_basico.delete()

    assert not Mensagem.objects.exists()


@pytest.mark.parametrize(
    ("nome", "curto"),
    [
        ("Ana Paula Souza", "Ana S."),
        ("Ana", "Ana"),
        ("Paula Lima (Paulinha)", "Paula L."),
        ("  ", "Aluno"),
    ],
)
def test_nome_curto(nome, curto):
    assert Aluno(nome=nome).nome_curto == curto
