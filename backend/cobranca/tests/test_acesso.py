"""Regra de acesso: `aluno.pode_acessar(recurso)` é o único lugar que decide.

Os testes cobrem cada situação de assinatura que o Asaas pode produzir.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from cobranca.acesso import Recurso
from cobranca.models import Assinatura, Pagamento
from conteudo.models import Sala

pytestmark = pytest.mark.django_db

HOJE = timezone.localdate


def vencer_pagamento(assinatura, dias_atras):
    Pagamento.objects.create(
        assinatura=assinatura,
        valor="49.90",
        status=Pagamento.Status.VENCIDO,
        data=HOJE() - timedelta(days=dias_atras),
        asaas_id=f"pay_vencido_{dias_atras}",
    )


def test_sem_assinatura_nao_acessa_nada(aluno):
    assert not any(aluno.pode_acessar(r) for r in Recurso)


def test_instrutora_acessa_tudo(aluno):
    aluno.is_staff = True

    assert all(aluno.pode_acessar(r) for r in Recurso)


def test_basico_acessa_recursos_basicos(aluno, plano_basico, criar_assinatura):
    criar_assinatura(plano_basico)

    assert aluno.pode_acessar(Recurso.BIBLIOTECA)
    assert aluno.pode_acessar(Recurso.TREINOS)
    assert aluno.pode_acessar(Recurso.COMUNIDADE)


def test_basico_nao_acessa_recursos_premium(aluno, plano_basico, criar_assinatura):
    criar_assinatura(plano_basico)

    assert not aluno.pode_acessar(Recurso.MENTORIAS_AO_VIVO)
    assert not aluno.pode_acessar(Recurso.CHAT_PRIVADO)


def test_premium_acessa_tudo(aluno, plano_premium, criar_assinatura):
    criar_assinatura(plano_premium)

    assert all(aluno.pode_acessar(r) for r in Recurso)


@pytest.mark.parametrize(
    "status", [Assinatura.Status.PENDENTE, Assinatura.Status.CANCELADA]
)
def test_assinatura_pendente_ou_cancelada_nao_acessa(aluno, plano_premium, criar_assinatura, status):
    criar_assinatura(plano_premium, status=status)

    assert not aluno.pode_acessar(Recurso.BIBLIOTECA)


def test_vencida_dentro_da_tolerancia_ainda_acessa(
    aluno, plano_basico, criar_assinatura, settings
):
    settings.DIAS_TOLERANCIA_ATRASO = 3
    assinatura = criar_assinatura(plano_basico, status=Assinatura.Status.VENCIDA)
    vencer_pagamento(assinatura, dias_atras=3)

    assert aluno.pode_acessar(Recurso.BIBLIOTECA)


def test_vencida_alem_da_tolerancia_bloqueia(aluno, plano_basico, criar_assinatura, settings):
    settings.DIAS_TOLERANCIA_ATRASO = 3
    assinatura = criar_assinatura(plano_basico, status=Assinatura.Status.VENCIDA)
    vencer_pagamento(assinatura, dias_atras=4)

    assert not aluno.pode_acessar(Recurso.BIBLIOTECA)
    assert not aluno.pode_acessar(Recurso.COMUNIDADE)


def test_tolerancia_conta_do_pagamento_vencido_mais_antigo(
    aluno, plano_basico, criar_assinatura, settings
):
    settings.DIAS_TOLERANCIA_ATRASO = 3
    assinatura = criar_assinatura(plano_basico, status=Assinatura.Status.VENCIDA)
    vencer_pagamento(assinatura, dias_atras=10)
    vencer_pagamento(assinatura, dias_atras=1)

    assert not aluno.pode_acessar(Recurso.BIBLIOTECA)


def test_sala_premium_bloqueia_plano_basico(aluno, plano_basico, criar_assinatura):
    criar_assinatura(plano_basico)
    sala_premium = Sala.objects.create(nome="Turma Premium", nivel_minimo="premium")
    sala_basica = Sala.objects.create(nome="Turma geral", nivel_minimo="basico")

    assert not aluno.pode_acessar(sala_premium)
    assert aluno.pode_acessar(sala_basica)


def test_cancelar_tira_o_aluno_das_salas(aluno, plano_premium, criar_assinatura):
    assinatura = criar_assinatura(plano_premium)
    sala = Sala.objects.create(nome="Turma Premium", nivel_minimo="premium")
    assert aluno.pode_acessar(sala)

    assinatura.status = Assinatura.Status.CANCELADA
    assinatura.save()

    assert not aluno.pode_acessar(sala)
