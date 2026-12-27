"""Chat privado pela API: quem vê o quê, enviar, ler e resolver."""

import pytest
from django.db import IntegrityError

from cobranca.models import Assinatura
from contas.models import Aluno, Token
from mentoria.models import Conversa, MensagemPrivada

pytestmark = pytest.mark.django_db

MINHA = "/api/mentoria/conversa"
LISTA = "/api/mentoria/conversas"


@pytest.fixture
def conversa(aluno_premium):
    return Conversa.objects.create(aluno=aluno_premium)


@pytest.fixture
def conversa_de_outro(db):
    outro = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto Reis")
    return Conversa.objects.create(aluno=outro)


def mensagens(conversa):
    return f"{LISTA}/{conversa.pk}/mensagens"


def enviar(client, conversa, texto, auth):
    return client.post(mensagens(conversa), {"texto": texto}, "application/json", **auth)


# Quem pode entrar


def test_sem_login_nada_aparece(client, conversa):
    for url in (MINHA, LISTA, mensagens(conversa)):
        assert client.get(url).status_code == 401
    assert client.post(mensagens(conversa), {"texto": "Oi"}, "application/json").status_code == 401


def test_plano_basico_nao_tem_chat(client, aluno_basico, auth):
    conversa = Conversa.objects.create(aluno=aluno_basico)

    assert client.get(MINHA, **auth).status_code == 403
    assert client.get(mensagens(conversa), **auth).status_code == 403
    assert enviar(client, conversa, "Oi", auth).status_code == 403


def test_quem_cancelou_perde_o_chat(client, conversa, aluno_premium, auth):
    aluno_premium.assinaturas.update(status=Assinatura.Status.CANCELADA)

    assert client.get(mensagens(conversa), **auth).status_code == 403


def test_conversa_de_outro_aluno_parece_nao_existir(client, aluno_premium, conversa_de_outro, auth):
    assert client.get(mensagens(conversa_de_outro), **auth).status_code == 404
    assert enviar(client, conversa_de_outro, "Oi", auth).status_code == 404
    assert client.post(f"{LISTA}/{conversa_de_outro.pk}/lida", **auth).status_code == 404
    assert not MensagemPrivada.objects.exists()


def test_so_a_instrutora_ve_a_lista_e_resolve(client, conversa, auth):
    assert client.get(LISTA, **auth).status_code == 403
    assert client.post(f"{LISTA}/{conversa.pk}/resolver", **auth).status_code == 403


# Minha conversa


def test_a_conversa_nasce_no_primeiro_acesso_e_e_sempre_a_mesma(client, aluno_premium, auth):
    primeira = client.get(MINHA, **auth)
    segunda = client.get(MINHA, **auth)

    assert primeira.status_code == 200, primeira.content
    assert primeira.json() == segunda.json()
    assert primeira.json()["nao_lidas"] == 0
    assert Conversa.objects.filter(aluno=aluno_premium).count() == 1


def test_o_banco_nao_aceita_duas_conversas_do_mesmo_aluno(conversa):
    with pytest.raises(IntegrityError):
        Conversa.objects.create(aluno=conversa.aluno)


def test_instrutora_nao_tem_conversa_propria(client, instrutora, auth_instrutora):
    assert client.get(MINHA, **auth_instrutora).status_code == 403
    assert not Conversa.objects.exists()


# Enviar e ler


def test_aluno_e_instrutora_conversam(client, conversa, auth, auth_instrutora):
    ida = enviar(client, conversa, "  Posso trocar o agachamento?  ", auth)
    volta = enviar(client, conversa, "Pode sim!", auth_instrutora)

    assert (ida.status_code, volta.status_code) == (201, 201)
    pagina = client.get(mensagens(conversa), **auth).json()
    assert [(m["texto"], m["da_instrutora"]) for m in pagina["mensagens"]] == [
        ("Posso trocar o agachamento?", False),
        ("Pode sim!", True),
    ]
    assert pagina["tem_mais"] is False


@pytest.mark.parametrize("texto", ["", "   ", "a" * 2001, "oi\x00"])
def test_mensagem_vazia_enorme_ou_invalida_e_recusada(client, conversa, auth, texto):
    assert enviar(client, conversa, texto, auth).status_code == 422
    assert not MensagemPrivada.objects.exists()


def test_historico_vem_em_paginas(client, conversa, auth):
    MensagemPrivada.objects.bulk_create(
        MensagemPrivada(conversa=conversa, autor=conversa.aluno, texto=f"m{n}") for n in range(35)
    )

    recentes = client.get(mensagens(conversa), **auth).json()
    primeira_da_tela = recentes["mensagens"][0]["id"]
    antigas = client.get(mensagens(conversa), {"antes_de": primeira_da_tela}, **auth).json()

    assert [m["texto"] for m in recentes["mensagens"]] == [f"m{n}" for n in range(5, 35)]
    assert recentes["tem_mais"] is True
    assert [m["texto"] for m in antigas["mensagens"]] == [f"m{n}" for n in range(5)]
    assert antigas["tem_mais"] is False


def test_limite_de_mensagens_por_minuto(client, conversa, auth):
    codigos = [enviar(client, conversa, f"m{n}", auth).status_code for n in range(31)]

    assert codigos == [201] * 30 + [429]
    # O limite é só para enviar: ler continua funcionando.
    assert client.get(mensagens(conversa), **auth).status_code == 200


# Lidas e situação


def test_marcar_como_lida_so_vale_para_as_do_outro(client, conversa, auth, auth_instrutora):
    enviar(client, conversa, "Dúvida", auth)
    enviar(client, conversa, "Resposta 1", auth_instrutora)
    enviar(client, conversa, "Resposta 2", auth_instrutora)
    assert client.get(MINHA, **auth).json()["nao_lidas"] == 2

    resposta = client.post(f"{LISTA}/{conversa.pk}/lida", **auth)

    assert resposta.status_code == 204
    assert client.get(MINHA, **auth).json()["nao_lidas"] == 0
    # A pergunta do aluno continua não lida para a instrutora.
    assert client.get(LISTA, **auth_instrutora).json()[0]["nao_lidas"] == 1


def test_resolvida_reabre_quando_o_aluno_escreve(client, conversa, auth, auth_instrutora):
    enviar(client, conversa, "Dúvida", auth)

    assert client.post(f"{LISTA}/{conversa.pk}/resolver", **auth_instrutora).status_code == 204
    conversa.refresh_from_db()
    assert conversa.status == Conversa.Status.RESOLVIDA

    enviar(client, conversa, "Mais uma dúvida", auth)
    conversa.refresh_from_db()
    assert conversa.status == Conversa.Status.ABERTA


# Lista da instrutora


def test_lista_mostra_a_mais_recente_primeiro_e_esconde_as_vazias(
    client, conversa, conversa_de_outro, auth, auth_instrutora
):
    vazia = Aluno.objects.create_user(email="zeca@exemplo.com", password="x", nome="Zeca")
    Conversa.objects.create(aluno=vazia)
    enviar(client, conversa, "Primeira", auth)
    enviar(client, conversa_de_outro, "Oi, Beto!", auth_instrutora)

    lista = client.get(LISTA, **auth_instrutora).json()

    assert [(c["aluno"], c["previa"], c["nao_lidas"]) for c in lista] == [
        ("Beto Reis", "Oi, Beto!", 0),
        ("Ana Souza", "Primeira", 1),
    ]


def test_lista_nao_faz_uma_consulta_por_conversa(
    client, instrutora, auth_instrutora, django_assert_num_queries
):
    for n in range(5):
        aluno = Aluno.objects.create_user(
            email=f"a{n}@exemplo.com", password="x", nome=f"Aluno {n}"
        )
        enviar(client, Conversa.objects.create(aluno=aluno), "Oi", auth_instrutora)

    with django_assert_num_queries(2):  # token + lista
        client.get(LISTA, **auth_instrutora)


# Perfil


@pytest.mark.parametrize("quem", ["aluno", "instrutora"])
def test_o_app_sabe_se_quem_entrou_e_a_instrutora(client, request, quem):
    pessoa = request.getfixturevalue(quem)
    cabecalho = {"HTTP_AUTHORIZATION": f"Bearer {Token.objects.emitir(pessoa)}"}

    assert client.get("/api/contas/eu", **cabecalho).json()["instrutora"] is (quem == "instrutora")


def test_a_pagina_diz_com_quem_e_a_conversa(client, conversa, auth_instrutora):
    pagina = client.get(mensagens(conversa), **auth_instrutora).json()

    assert (pagina["aluno"], pagina["status"]) == ("Ana Souza", "aberta")


def test_a_lista_manda_so_o_comeco_da_ultima_mensagem(client, conversa, auth, auth_instrutora):
    enviar(client, conversa, "a" * 2000, auth)

    assert len(client.get(LISTA, **auth_instrutora).json()[0]["previa"]) == 100


def test_painel_mostra_a_conversa_sem_deixar_inventar_mensagem(admin_client, conversa, instrutora):
    MensagemPrivada.objects.create(conversa=conversa, autor=instrutora, texto="Oi, Ana!")

    pagina = admin_client.get(f"/admin/mentoria/conversa/{conversa.pk}/change/").content.decode()

    assert "Oi, Ana!" in pagina
    assert 'name="mensagens-MAX_NUM_FORMS" value="0"' in pagina  # sem "Adicionar outra"


def test_apagar_a_conta_apaga_a_conversa(client, conversa, auth):
    """LGPD: a conversa pode ter dados de saúde."""
    enviar(client, conversa, "Tenho hérnia de disco", auth)

    conversa.aluno.delete()

    assert not Conversa.objects.exists()
    assert not MensagemPrivada.objects.exists()
