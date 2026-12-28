"""No painel, assinatura e pagamento são só para consulta: quem manda é o Asaas."""

import pytest
from django.urls import reverse

from cobranca.models import Assinatura, Pagamento
from contas.models import Aluno

pytestmark = pytest.mark.django_db


@pytest.fixture
def painel(client):
    dona = Aluno.objects.create_superuser(email="dona@exemplo.com", password="x", nome="Dona")
    client.force_login(dona)
    return client


@pytest.fixture
def assinatura(plano_basico, criar_assinatura):
    return criar_assinatura(plano_basico)


@pytest.fixture
def pagamento(assinatura):
    return Pagamento.objects.create(
        assinatura=assinatura, valor="49.90", data="2026-12-01", asaas_id="pay_1"
    )


def test_trocar_o_plano_pelo_painel_e_recusado(painel, assinatura, pagamento, plano_premium):
    """Trocar aqui liberaria o Premium com o Asaas ainda cobrando o Básico."""
    dados = {
        "aluno": assinatura.aluno_id,
        "plano": plano_premium.pk,
        "pagamentos-TOTAL_FORMS": 1,
        "pagamentos-INITIAL_FORMS": 1,
        "pagamentos-0-id": pagamento.pk,
        "pagamentos-0-assinatura": assinatura.pk,
    }

    painel.post(reverse("admin:cobranca_assinatura_change", args=[assinatura.pk]), dados)

    assinatura.refresh_from_db()
    assert assinatura.plano.nivel == "basico"


@pytest.mark.parametrize("modelo", ["assinatura", "pagamento"])
def test_nao_da_para_criar_pelo_painel(painel, modelo):
    assert painel.get(reverse(f"admin:cobranca_{modelo}_add")).status_code == 403


def test_nao_da_para_apagar_assinatura_nem_pagamento(painel, assinatura, pagamento):
    """Apagar aqui não cancelaria nada no Asaas: o aluno seguiria pagando."""
    for modelo, objeto in (("assinatura", assinatura), ("pagamento", pagamento)):
        endereco = reverse(f"admin:cobranca_{modelo}_delete", args=[objeto.pk])
        assert painel.post(endereco, {"post": "yes"}).status_code == 403

    assert Assinatura.objects.filter(pk=assinatura.pk).exists()
    assert Pagamento.objects.filter(pk=pagamento.pk).exists()


def test_a_instrutora_continua_vendo_a_assinatura_e_os_pagamentos(painel, assinatura, pagamento):
    resposta = painel.get(reverse("admin:cobranca_assinatura_change", args=[assinatura.pk]))

    assert resposta.status_code == 200
    assert "pay_1" in resposta.content.decode()
