"""Apagar ou desativar um aluno pelo painel precisa encerrar a cobrança dele no Asaas."""

import pytest
from django.contrib.admin.models import LogEntry
from django.urls import reverse

from cobranca.models import Assinatura, Pagamento
from contas.models import Aluno

pytestmark = pytest.mark.django_db

LISTA = reverse("admin:contas_aluno_changelist")


@pytest.fixture
def painel(client):
    dona = Aluno.objects.create_superuser(email="dona@exemplo.com", password="x", nome="Dona")
    client.force_login(dona)
    return client


def apagar(painel, aluno):
    endereco = reverse("admin:contas_aluno_delete", args=[aluno.pk])
    return painel.post(endereco, {"post": "yes"}, follow=True)


def test_apagar_pelo_painel_cancela_no_asaas(
    painel, aluno, plano_basico, criar_assinatura, asaas_falso
):
    assinatura = criar_assinatura(plano_basico, asaas_id="sub_123")
    Pagamento.objects.create(
        assinatura=assinatura, valor="49.90", data="2026-12-01", asaas_id="pay_1"
    )

    apagar(painel, aluno)

    assert asaas_falso.chamadas_de("DELETE", "/subscriptions/sub_123")
    assert not Aluno.objects.filter(pk=aluno.pk).exists()


def test_se_o_asaas_falhar_o_aluno_nao_e_apagado(
    painel, aluno, plano_basico, criar_assinatura, asaas_falso
):
    criar_assinatura(plano_basico)
    asaas_falso.falhar = True

    resposta = apagar(painel, aluno)

    assert Aluno.objects.filter(pk=aluno.pk).exists()
    assert "não foi apagado" in resposta.content.decode()
    # O histórico do painel não pode dizer que apagou.
    assert not LogEntry.objects.exists()


@pytest.mark.parametrize("status", [None, Assinatura.Status.CANCELADA])
def test_sem_cobranca_em_andamento_apaga_sem_chamar_o_asaas(
    painel, aluno, plano_basico, criar_assinatura, asaas_falso, status
):
    if status:
        criar_assinatura(plano_basico, status=status)

    apagar(painel, aluno)

    assert not Aluno.objects.filter(pk=aluno.pk).exists()
    assert asaas_falso.chamadas == []


def test_nao_da_para_apagar_varios_alunos_de_uma_vez(painel, aluno, asaas_falso):
    """Um por vez: se o Asaas falhar, fica claro qual aluno continuou."""
    dados = {"action": "delete_selected", "_selected_action": [aluno.pk], "post": "yes"}

    painel.post(LISTA, dados)

    assert Aluno.objects.filter(pk=aluno.pk).exists()


# Desativar: o aluno deixa de entrar no app, então também deixa de pagar


def salvar(painel, aluno, **mudancas):
    dados = {"email": aluno.email, "nome": aluno.nome, "telefone": "", "is_active": "on"}
    dados = {nome: valor for nome, valor in {**dados, **mudancas}.items() if valor is not None}
    endereco = reverse("admin:contas_aluno_change", args=[aluno.pk])
    resposta = painel.post(endereco, dados, follow=True)
    aluno.refresh_from_db()
    return resposta


def test_desativar_cancela_no_asaas(painel, aluno, plano_basico, criar_assinatura, asaas_falso):
    criar_assinatura(plano_basico, asaas_id="sub_123")

    salvar(painel, aluno, is_active=None)

    assert aluno.is_active is False
    assert asaas_falso.chamadas_de("DELETE", "/subscriptions/sub_123")


def test_se_o_asaas_falhar_o_aluno_continua_ativo(
    painel, aluno, plano_basico, criar_assinatura, asaas_falso
):
    criar_assinatura(plano_basico)
    asaas_falso.falhar = True

    resposta = salvar(painel, aluno, is_active=None, nome="Outro Nome")

    assert (aluno.is_active, aluno.nome) == (True, "Ana Souza")
    assert "Nada foi salvo" in resposta.content.decode()
    assert not LogEntry.objects.exists()


def test_mudar_so_o_nome_nao_mexe_na_cobranca(
    painel, aluno, plano_basico, criar_assinatura, asaas_falso
):
    criar_assinatura(plano_basico)

    salvar(painel, aluno, nome="Ana Maria Souza")

    assert aluno.nome == "Ana Maria Souza"
    assert asaas_falso.chamadas == []
