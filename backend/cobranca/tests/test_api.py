"""API de planos e assinatura que o app usa (com o Asaas falso)."""

import pytest

from cobranca.models import Assinatura

pytestmark = pytest.mark.django_db

PLANOS = "/api/cobranca/planos"
ASSINAR = "/api/cobranca/assinar"
MINHA = "/api/cobranca/minha-assinatura"
CANCELAR = "/api/cobranca/cancelar"
CPF_VALIDO = "529.982.247-25"


def assinar(client, auth, plano, cpf=CPF_VALIDO):
    return client.post(
        ASSINAR, {"plano_id": plano.id, "cpf": cpf}, content_type="application/json", **auth
    )


# Planos


def test_lista_planos_sem_precisar_de_login(client, plano_basico, plano_premium):
    resposta = client.get(PLANOS)

    assert resposta.status_code == 200
    assert [p["nivel"] for p in resposta.json()] == ["basico", "premium"]
    assert resposta.json()[0]["preco_mensal"] == "49.90"


# Assinar


def test_assinar_cria_cliente_e_assinatura_no_asaas(client, auth, aluno, plano_basico, asaas_falso):
    resposta = assinar(client, auth, plano_basico)

    assert resposta.status_code == 201
    assert resposta.json()["link_pagamento"] == "https://sandbox.asaas.com/i/pay_1"

    cliente = asaas_falso.chamadas_de("POST", "/customers")[0]
    assert cliente["corpo"]["cpfCnpj"] == "52998224725"
    assert cliente["corpo"]["email"] == "ana@exemplo.com"
    assert cliente["chave"] == "chave-de-teste"

    pedido = asaas_falso.chamadas_de("POST", "/subscriptions")[0]["corpo"]
    assert pedido["customer"] == "cus_novo"
    assert pedido["value"] == 49.9
    assert pedido["cycle"] == "MONTHLY"
    assert pedido["billingType"] == "UNDEFINED"


def test_assinar_guarda_assinatura_pendente(client, auth, aluno, plano_basico, asaas_falso):
    assinar(client, auth, plano_basico)

    assinatura = Assinatura.objects.get(aluno=aluno)
    assert assinatura.status == Assinatura.Status.PENDENTE
    assert assinatura.asaas_id == "sub_novo"
    aluno.refresh_from_db()
    assert aluno.asaas_cliente_id == "cus_novo"


def test_cpf_nao_e_guardado_no_nosso_banco(client, auth, aluno, plano_basico, asaas_falso):
    assinar(client, auth, plano_basico)

    aluno.refresh_from_db()
    campos = {f.name: getattr(aluno, f.name) for f in aluno._meta.concrete_fields}
    assert "52998224725" not in str(campos)


def test_segunda_assinatura_reaproveita_cliente_do_asaas(
    client, auth, aluno, plano_basico, asaas_falso
):
    aluno.asaas_cliente_id = "cus_antigo"
    aluno.save()

    assinar(client, auth, plano_basico)

    assert asaas_falso.chamadas_de("POST", "/customers") == []
    pedido = asaas_falso.chamadas_de("POST", "/subscriptions")[0]["corpo"]
    assert pedido["customer"] == "cus_antigo"


def test_assinar_sem_link_ainda_gerado_funciona(client, auth, plano_basico, asaas_falso):
    asaas_falso.cobrancas = []

    resposta = assinar(client, auth, plano_basico)

    assert resposta.status_code == 201
    assert resposta.json()["link_pagamento"] is None


def test_cpf_invalido_e_recusado(client, auth, plano_basico, asaas_falso):
    resposta = assinar(client, auth, plano_basico, cpf="111.111.111-11")

    assert resposta.status_code == 422
    assert asaas_falso.chamadas == []


def test_plano_inexistente(client, auth, asaas_falso):
    resposta = client.post(
        ASSINAR, {"plano_id": 999, "cpf": CPF_VALIDO}, content_type="application/json", **auth
    )

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Plano não encontrado."


@pytest.mark.parametrize(
    "status",
    [Assinatura.Status.PENDENTE, Assinatura.Status.ATIVA, Assinatura.Status.VENCIDA],
)
def test_nao_assina_duas_vezes(client, auth, plano_basico, criar_assinatura, asaas_falso, status):
    criar_assinatura(plano_basico, status=status)

    resposta = assinar(client, auth, plano_basico)

    assert resposta.status_code == 409
    assert asaas_falso.chamadas == []


def test_pode_assinar_de_novo_depois_de_cancelar(
    client, auth, plano_basico, criar_assinatura, asaas_falso
):
    criar_assinatura(plano_basico, status=Assinatura.Status.CANCELADA)

    assert assinar(client, auth, plano_basico).status_code == 201


def test_asaas_fora_do_ar_nao_cria_nada(client, auth, plano_basico, asaas_falso):
    asaas_falso.falhar = True

    resposta = assinar(client, auth, plano_basico)

    assert resposta.status_code == 502
    assert not Assinatura.objects.exists()


def test_assinar_exige_login(client, plano_basico):
    resposta = client.post(
        ASSINAR,
        {"plano_id": plano_basico.id, "cpf": CPF_VALIDO},
        content_type="application/json",
    )

    assert resposta.status_code == 401


# Minha assinatura


def test_minha_assinatura(client, auth, plano_premium, criar_assinatura):
    criar_assinatura(plano_premium)

    resposta = client.get(MINHA, **auth)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["plano"]["nivel"] == "premium"
    assert corpo["status"] == "ativa"


def test_minha_assinatura_quando_nao_tem(client, auth):
    assert client.get(MINHA, **auth).status_code == 404


# Cancelar


def test_cancelar_pede_ao_asaas_e_espera_o_webhook(
    client, auth, plano_basico, criar_assinatura, asaas_falso
):
    assinatura = criar_assinatura(plano_basico, asaas_id="sub_123")

    resposta = client.post(CANCELAR, **auth)

    assert resposta.status_code == 202
    assert asaas_falso.chamadas_de("DELETE", "/subscriptions/sub_123")
    # Quem muda o status é o webhook SUBSCRIPTION_DELETED, não o app.
    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA


def test_cancelar_sem_assinatura(client, auth, asaas_falso):
    assert client.post(CANCELAR, **auth).status_code == 404


def test_cancelar_com_asaas_fora_do_ar(client, auth, plano_basico, criar_assinatura, asaas_falso):
    criar_assinatura(plano_basico)
    asaas_falso.falhar = True

    assert client.post(CANCELAR, **auth).status_code == 502
