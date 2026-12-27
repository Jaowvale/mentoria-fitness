"""Webhooks do Asaas: é assim que o status da assinatura muda.

Webhook = o Asaas chamando o NOSSO servidor para avisar que algo aconteceu
(ex.: "o pagamento pay_1 foi confirmado"). Os testes simulam essas chamadas.
"""

import pytest

from cobranca.models import Assinatura, EventoWebhook, Pagamento

pytestmark = pytest.mark.django_db

WEBHOOK = "/api/cobranca/webhook/asaas"


def evento_pagamento(tipo, evento_id="evt_1", pagamento_id="pay_1", assinatura="sub_teste"):
    return {
        "id": evento_id,
        "event": tipo,
        "dateCreated": "2026-12-15 10:00:00",
        "payment": {
            "object": "payment",
            "id": pagamento_id,
            "subscription": assinatura,
            "status": "PENDING",
            "value": 49.9,
            "dueDate": "2026-12-20",
            "invoiceUrl": f"https://sandbox.asaas.com/i/{pagamento_id}",
        },
    }


def evento_assinatura(tipo, evento_id="evt_sub", assinatura="sub_teste"):
    return {
        "id": evento_id,
        "event": tipo,
        "dateCreated": "2026-12-15 10:00:00",
        "subscription": {"object": "subscription", "id": assinatura, "status": "INACTIVE"},
    }


@pytest.fixture
def enviar(client, webhook_configurado):
    """Envia um evento como o Asaas enviaria, com o token certo."""

    def _enviar(evento):
        return client.post(WEBHOOK, evento, content_type="application/json", **webhook_configurado)

    return _enviar


@pytest.fixture
def assinatura(plano_basico, criar_assinatura):
    return criar_assinatura(plano_basico, status=Assinatura.Status.PENDENTE)


# Segurança


def test_token_errado_e_recusado(client, webhook_configurado, assinatura):
    resposta = client.post(
        WEBHOOK,
        evento_pagamento("PAYMENT_CONFIRMED"),
        content_type="application/json",
        HTTP_ASAAS_ACCESS_TOKEN="token-falso",
    )

    assert resposta.status_code == 401
    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.PENDENTE


def test_sem_token_e_recusado(client, webhook_configurado, assinatura):
    resposta = client.post(
        WEBHOOK, evento_pagamento("PAYMENT_CONFIRMED"), content_type="application/json"
    )

    assert resposta.status_code == 401


def test_recusa_tudo_se_o_token_nao_estiver_configurado(client, settings, assinatura):
    settings.ASAAS_WEBHOOK_TOKEN = ""

    resposta = client.post(
        WEBHOOK,
        evento_pagamento("PAYMENT_CONFIRMED"),
        content_type="application/json",
        HTTP_ASAAS_ACCESS_TOKEN="",
    )

    assert resposta.status_code == 401


# Pagamentos


def test_cobranca_criada_registra_pagamento_e_link(enviar, assinatura):
    resposta = enviar(evento_pagamento("PAYMENT_CREATED"))

    assert resposta.status_code == 200
    pagamento = Pagamento.objects.get(asaas_id="pay_1")
    assert pagamento.status == Pagamento.Status.PENDENTE
    assert str(pagamento.valor) == "49.90"
    assinatura.refresh_from_db()
    assert assinatura.link_pagamento == "https://sandbox.asaas.com/i/pay_1"
    assert str(assinatura.proximo_vencimento) == "2026-12-20"


@pytest.mark.parametrize("tipo", ["PAYMENT_CONFIRMED", "PAYMENT_RECEIVED"])
def test_pagamento_confirmado_ativa_assinatura(enviar, assinatura, tipo):
    enviar(evento_pagamento(tipo))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA
    assert Pagamento.objects.get(asaas_id="pay_1").status == Pagamento.Status.CONFIRMADO


def test_pagamento_vencido_vence_assinatura(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_CONFIRMED", evento_id="evt_1", pagamento_id="pay_1"))
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_2", pagamento_id="pay_2"))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.VENCIDA
    assert Pagamento.objects.get(asaas_id="pay_2").status == Pagamento.Status.VENCIDO


def test_pagar_o_atrasado_reativa_assinatura(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_1", pagamento_id="pay_2"))
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_2", pagamento_id="pay_2"))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA


def test_continua_vencida_se_ainda_houver_outro_atrasado(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_1", pagamento_id="pay_1"))
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_2", pagamento_id="pay_2"))
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_3", pagamento_id="pay_2"))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.VENCIDA


def test_estorno_marca_pagamento(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_1"))
    enviar(evento_pagamento("PAYMENT_REFUNDED", evento_id="evt_2"))

    assert Pagamento.objects.get(asaas_id="pay_1").status == Pagamento.Status.ESTORNADO


# Assinatura


@pytest.mark.parametrize("tipo", ["SUBSCRIPTION_DELETED", "SUBSCRIPTION_INACTIVATED"])
def test_assinatura_removida_no_asaas_e_cancelada(enviar, assinatura, tipo):
    enviar(evento_assinatura(tipo))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.CANCELADA


def test_pagamento_depois_de_cancelar_nao_reativa(enviar, assinatura):
    enviar(evento_assinatura("SUBSCRIPTION_DELETED", evento_id="evt_1"))
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_2"))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.CANCELADA


# Robustez


def test_evento_repetido_e_processado_uma_vez_so(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_1", pagamento_id="pay_1"))
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_2", pagamento_id="pay_1"))

    # O Asaas reenvia o evento antigo de atraso: não pode vencer de novo.
    resposta = enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_1", pagamento_id="pay_1"))

    assert resposta.status_code == 200
    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA
    assert EventoWebhook.objects.count() == 2


def test_assinatura_desconhecida_e_ignorada_sem_erro(enviar, assinatura):
    resposta = enviar(evento_pagamento("PAYMENT_CONFIRMED", assinatura="sub_de_outro_sistema"))

    assert resposta.status_code == 200
    assert not Pagamento.objects.exists()


def test_cobranca_avulsa_sem_assinatura_e_ignorada(enviar, assinatura):
    evento = evento_pagamento("PAYMENT_CONFIRMED")
    del evento["payment"]["subscription"]

    assert enviar(evento).status_code == 200
    assert not Pagamento.objects.exists()


def test_evento_que_nao_usamos_e_aceito_e_ignorado(enviar, assinatura):
    resposta = enviar(evento_pagamento("PAYMENT_BANK_SLIP_VIEWED"))

    assert resposta.status_code == 200
    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.PENDENTE


def test_pagamento_com_dados_quebrados_nao_trava_a_fila(enviar, assinatura):
    # Responder erro sempre faria o Asaas reenviar até pausar a fila inteira.
    evento = evento_pagamento("PAYMENT_CONFIRMED", evento_id="evt_ruim")
    del evento["payment"]["dueDate"]

    resposta = enviar(evento)

    assert resposta.status_code == 200
    assert resposta.json()["resultado"].startswith("erro")
    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.PENDENTE
    # O próximo evento válido continua funcionando normalmente.
    enviar(evento_pagamento("PAYMENT_CONFIRMED", evento_id="evt_bom"))
    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA


def test_evento_sem_id_e_recusado(enviar, assinatura):
    evento = evento_pagamento("PAYMENT_CONFIRMED")
    del evento["id"]

    assert enviar(evento).status_code == 422


# Avisos fora de ordem (achado 3 da revisão de 15/12)
# O Asaas pode reenviar avisos antigos depois de avisos novos. Um pagamento
# confirmado não pode "voltar" para vencido ou pendente; um estornado não muda mais.


def test_vencido_atrasado_nao_desfaz_pagamento_confirmado(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_pago"))
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_atrasado"))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA
    assert Pagamento.objects.get(asaas_id="pay_1").status == Pagamento.Status.CONFIRMADO


def test_atualizacao_atrasada_nao_volta_pagamento_para_pendente(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_pago"))
    enviar(evento_pagamento("PAYMENT_UPDATED", evento_id="evt_atualizado"))

    assert Pagamento.objects.get(asaas_id="pay_1").status == Pagamento.Status.CONFIRMADO


def test_confirmacao_atrasada_nao_desfaz_estorno(enviar, assinatura):
    enviar(evento_pagamento("PAYMENT_REFUNDED", evento_id="evt_estorno"))
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_pago"))

    assert Pagamento.objects.get(asaas_id="pay_1").status == Pagamento.Status.ESTORNADO


def test_vencido_de_outra_cobranca_continua_vencendo(enviar, assinatura):
    # A proteção vale só para a MESMA cobrança: mês novo atrasado vence normalmente.
    enviar(evento_pagamento("PAYMENT_RECEIVED", evento_id="evt_pago", pagamento_id="pay_1"))
    enviar(evento_pagamento("PAYMENT_OVERDUE", evento_id="evt_mes2", pagamento_id="pay_2"))

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.VENCIDA
