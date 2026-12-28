"""Ações de cobrança que envolvem o Asaas: assinar e cancelar.

Ficam separadas das rotas (api.py) para serem usadas também por outras
partes, como o "apagar conta" em contas/api.py.
"""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from cobranca.asaas import ClienteAsaas, ErroAsaas
from cobranca.models import Assinatura, Plano

logger = logging.getLogger(__name__)

STATUS_EM_ANDAMENTO = [
    Assinatura.Status.PENDENTE,
    Assinatura.Status.ATIVA,
    Assinatura.Status.VENCIDA,
]


# Respostas em que vale perguntar "essa assinatura ainda existe?" antes de desistir.
RECUSAS_A_CONFERIR = {400, 404}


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

    Tudo roda com a linha do aluno travada (select_for_update): se ele tocar
    duas vezes em "Assinar", o segundo pedido espera o primeiro terminar e aí
    já encontra a assinatura criada. Sem isso, o Asaas cobraria em dobro.
    """
    with transaction.atomic():
        get_user_model().objects.select_for_update().filter(pk=aluno.pk).first()
        # Relê do banco: outro pedido pode ter acabado de gravar o cliente do Asaas.
        aluno.refresh_from_db(fields=["asaas_cliente_id"])
        if assinatura_em_andamento(aluno):
            raise JaTemAssinatura
        return _criar_no_asaas_e_aqui(aluno, plano, cpf)


def _criar_no_asaas_e_aqui(aluno, plano: Plano, cpf: str) -> Assinatura:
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
    try:
        return Assinatura.objects.create(
            aluno=aluno,
            plano=plano,
            asaas_id=asaas_id,
            link_pagamento=_buscar_link(asaas, asaas_id),
        )
    except Exception:
        # O Asaas criou, mas o nosso banco falhou: desfaz lá para não cobrar
        # alguém que o app não conhece. Depois deixa o erro seguir.
        logger.error("Assinatura %s não foi salva aqui; removendo no Asaas.", asaas_id)
        _remover_sem_travar(asaas, asaas_id)
        raise


def _remover_sem_travar(asaas: ClienteAsaas, asaas_id: str) -> None:
    try:
        asaas.remover_assinatura(asaas_id)
    except ErroAsaas:
        logger.error("Não deu para remover a assinatura %s no Asaas; remova à mão.", asaas_id)


def _buscar_link(asaas: ClienteAsaas, asaas_id: str) -> str:
    """O link pode ainda não existir; aí ele chega depois pelo webhook PAYMENT_CREATED."""
    try:
        return asaas.link_da_primeira_cobranca(asaas_id) or ""
    except ErroAsaas:
        logger.warning("Assinatura %s criada, mas o link ainda não veio.", asaas_id)
        return ""


def encerrar_cobranca(aluno) -> None:
    """Chame antes de apagar um aluno: sem isso, o Asaas seguiria cobrando.

    Pode levantar ErroAsaas; nesse caso, NÃO apague o aluno.
    """
    assinatura = assinatura_em_andamento(aluno)
    if assinatura is not None:
        cancelar_no_asaas(assinatura)


def cancelar_no_asaas(assinatura: Assinatura) -> None:
    """Pede ao Asaas para encerrar. O status local muda pelo webhook SUBSCRIPTION_DELETED.

    Exceção: se o Asaas diz que ela já não existe, nenhum webhook vai chegar. Aí a
    cópia local vira CANCELADA aqui mesmo, porque quem informou foi o próprio Asaas.

    Pode levantar ErroAsaas.
    """
    if not assinatura.asaas_id:
        return
    asaas = cliente_asaas()
    try:
        asaas.remover_assinatura(assinatura.asaas_id)
    except ErroAsaas as erro:
        if erro.status not in RECUSAS_A_CONFERIR or not _ja_encerrada(asaas, assinatura):
            raise
        logger.warning("Assinatura %s já não existe no Asaas.", assinatura.asaas_id)
        assinatura.status = Assinatura.Status.CANCELADA
        assinatura.save(update_fields=["status"])


def _ja_encerrada(asaas: ClienteAsaas, assinatura: Assinatura) -> bool:
    """Se nem o cliente existe, a chave pode ser de outra conta do Asaas: na dúvida, não."""
    if asaas.existe("subscriptions", assinatura.asaas_id):
        return False
    cliente_id = assinatura.aluno.asaas_cliente_id
    return not cliente_id or asaas.existe("customers", cliente_id)
