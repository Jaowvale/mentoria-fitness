"""Falhas na conversa com o Asaas viram ErroAsaas, com mensagem clara."""

import httpx
import pytest

from cobranca import servicos
from cobranca.asaas import ClienteAsaas, ErroAsaas
from cobranca.models import Assinatura

pytestmark = pytest.mark.django_db


def test_sem_chave_configurada_da_erro_claro(settings):
    settings.ASAAS_API_KEY = ""

    with pytest.raises(ErroAsaas, match="ASAAS_API_KEY"):
        servicos.cliente_asaas()


def test_internet_caindo_vira_erro_asaas():
    def sem_conexao(requisicao):
        raise httpx.ConnectError("sem rede", request=requisicao)

    cliente = ClienteAsaas(
        api_key="chave", base_url="https://x/v3", transport=httpx.MockTransport(sem_conexao)
    )

    with pytest.raises(ErroAsaas, match="conectar"):
        cliente.remover_assinatura("sub_1")


def test_erro_do_asaas_nao_vai_para_o_log_com_dados_pessoais(caplog):
    def recusa(requisicao):
        erro = {"code": "invalid_cpfCnpj", "description": "O CPF 52998224725 é inválido."}
        return httpx.Response(400, json={"errors": [erro]})

    cliente = ClienteAsaas(
        api_key="chave", base_url="https://x/v3", transport=httpx.MockTransport(recusa)
    )

    with pytest.raises(ErroAsaas):
        cliente.criar_cliente(
            nome="Ana", cpf="52998224725", email="a@x.com", telefone="", referencia="aluno-1"
        )

    assert "invalid_cpfCnpj" in caplog.text
    assert "52998224725" not in caplog.text


def test_falha_ao_buscar_link_nao_perde_a_assinatura(aluno, plano_basico, asaas_falso):
    respostas_originais = asaas_falso.responder

    def link_com_erro(requisicao):
        if requisicao.url.path.endswith("/payments"):
            return httpx.Response(500, json={})
        return respostas_originais(requisicao)

    asaas_falso.responder = link_com_erro

    assinatura = servicos.assinar(aluno, plano_basico, "52998224725")

    assert assinatura.asaas_id == "sub_novo"
    assert assinatura.link_pagamento == ""
    assert Assinatura.objects.count() == 1


# Cancelar o que o Asaas já não tem


@pytest.mark.parametrize("situacao", ["inexistentes", "apagadas"])
def test_assinatura_que_ja_nao_existe_no_asaas_conta_como_cancelada(
    plano_basico, criar_assinatura, asaas_falso, situacao
):
    """Sem isso, a conta nunca poderia ser apagada: o Asaas daria erro para sempre."""
    assinatura = criar_assinatura(plano_basico, asaas_id="sub_123")
    getattr(asaas_falso, situacao).add("sub_123")

    servicos.cancelar_no_asaas(assinatura)

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.CANCELADA


def test_se_nem_o_cliente_existe_a_chave_pode_ser_de_outra_conta(
    aluno, plano_basico, criar_assinatura, asaas_falso
):
    """Com a chave de outra conta do Asaas, tudo parece não existir. Na dúvida, não cancela."""
    aluno.asaas_cliente_id = "cus_1"
    aluno.save()
    assinatura = criar_assinatura(plano_basico, asaas_id="sub_123")
    asaas_falso.inexistentes |= {"sub_123", "cus_1"}

    with pytest.raises(ErroAsaas):
        servicos.cancelar_no_asaas(assinatura)

    assinatura.refresh_from_db()
    assert assinatura.status == Assinatura.Status.ATIVA


def test_recusa_do_asaas_com_a_assinatura_viva_continua_sendo_erro(
    plano_basico, criar_assinatura, asaas_falso
):
    assinatura = criar_assinatura(plano_basico, asaas_id="sub_123")
    original = asaas_falso.responder

    def recusar_a_remocao(requisicao):
        if requisicao.method == "DELETE":
            return httpx.Response(400, json={"errors": [{"code": "invalid_action"}]})
        return original(requisicao)

    asaas_falso.responder = recusar_a_remocao

    with pytest.raises(ErroAsaas):
        servicos.cancelar_no_asaas(assinatura)
