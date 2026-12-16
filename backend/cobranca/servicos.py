"""Ações de cobrança que envolvem o Asaas: assinar e cancelar.

Ficam separadas das rotas (api.py) para serem usadas também por outras
partes, como o "apagar conta" em contas/api.py.
"""

import logging

from django.conf import settings
from django.utils import timezone

from cobranca.asaas import ClienteAsaas, ErroAsaas
from cobranca.models import Assinatura, Plano

logger = logging.getLogger(__name__)

STATUS_EM_ANDAMENTO = [
    Assinatura.Status.PENDENTE,
    Assinatura.Status.ATIVA,
    Assinatura.Status.VENCIDA,
]


class JaTemAssinatura(Exception):
    """O aluno já tem uma assinatura pendente, ativa ou vencida."""


def cliente_asaas() -> ClienteAsaas:
    """Cliente real, com a chave do .env. Os testes trocam por um falso."""
    return ClienteAsaas(api_key=settings.ASAAS_API_KEY, base_url=settings.ASAAS_BASE_URL)


def assinatura_em_andamento(aluno) -> Assinatura | None:
    return (
        aluno.assinaturas.filter(status__in=STATUS_EM_ANDAMENTO)
        .select_related("plano")
        .order_by("-criada_em")
        .first()
    )


def assinar(aluno, plano: Plano, cpf: str) -> Assinatura:
    """Cria a assinatura no Asaas e guarda uma cópia local como PENDENTE.

    Só vira ATIVA quando o webhook de pagamento confirmado chegar.
    Pode levantar JaTemAssinatura ou ErroAsaas.
    """
    if assinatura_em_andamento(aluno):
        raise JaTemAssinatura

    asaas = cliente_asaas()
    if not aluno.asaas_cliente_id:
        aluno.asaas_cliente_id = asaas.criar_cliente(
            nome=aluno.nome,
            cpf=cpf,
            email=aluno.email,
            telefone=aluno.telefone,
            referencia=f"aluno-{aluno.pk}",
        )
        aluno.save(update_fields=["asaas_cliente_id"])

    asaas_id = asaas.criar_assinatura(
        cliente_id=aluno.asaas_cliente_id,
        valor=plano.preco_mensal,
        primeiro_vencimento=timezone.localdate(),
        descricao=f"Plano {plano.nome} - Mentoria Fitness",
        referencia=f"aluno-{aluno.pk}",
    )
    return Assinatura.objects.create(
        aluno=aluno,
        plano=plano,
        asaas_id=asaas_id,
        link_pagamento=_buscar_link(asaas, asaas_id),
    )


def _buscar_link(asaas: ClienteAsaas, asaas_id: str) -> str:
    """O link pode ainda não existir; aí ele chega depois pelo webhook PAYMENT_CREATED."""
    try:
        return asaas.link_da_primeira_cobranca(asaas_id) or ""
    except ErroAsaas:
        logger.warning("Assinatura %s criada, mas o link ainda não veio.", asaas_id)
        return ""


def cancelar_no_asaas(assinatura: Assinatura) -> None:
    """Pede ao Asaas para encerrar. O status local muda pelo webhook SUBSCRIPTION_DELETED.

    Pode levantar ErroAsaas.
    """
    if assinatura.asaas_id:
        cliente_asaas().remover_assinatura(assinatura.asaas_id)
