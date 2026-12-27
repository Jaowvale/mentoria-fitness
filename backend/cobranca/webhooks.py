"""Processamento dos avisos (webhooks) do Asaas.

Regra do projeto: o status da assinatura SÓ muda aqui, a partir do Asaas.
Nem o app nem o painel mudam status à mão.

Eventos tratados (nomes da documentação do Asaas):
- PAYMENT_CREATED / PAYMENT_UPDATED   -> registra a cobrança e o link de pagamento
- PAYMENT_CONFIRMED / PAYMENT_RECEIVED -> pagamento confirmado; assinatura ativa
- PAYMENT_OVERDUE                     -> pagamento vencido; assinatura vencida
- PAYMENT_REFUNDED                    -> pagamento estornado
- SUBSCRIPTION_DELETED / _INACTIVATED -> assinatura cancelada
Qualquer outro evento é registrado e ignorado.

Avisos fora de ordem (ex.: OVERDUE chegando depois do RECEIVED da mesma
cobrança) são ignorados: veja VOLTAS_PROIBIDAS.
"""

import logging
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction

from cobranca.models import Assinatura, EventoWebhook, Pagamento

logger = logging.getLogger(__name__)

EVENTOS_DE_COBRANCA_CRIADA = {"PAYMENT_CREATED", "PAYMENT_UPDATED"}
EVENTOS_DE_PAGAMENTO_CONFIRMADO = {"PAYMENT_CONFIRMED", "PAYMENT_RECEIVED"}
EVENTOS_DE_ASSINATURA_ENCERRADA = {"SUBSCRIPTION_DELETED", "SUBSCRIPTION_INACTIVATED"}

# Status que cada aviso de pagamento quer gravar.
STATUS_POR_EVENTO = {
    "PAYMENT_CREATED": Pagamento.Status.PENDENTE,
    "PAYMENT_UPDATED": Pagamento.Status.PENDENTE,
    "PAYMENT_CONFIRMED": Pagamento.Status.CONFIRMADO,
    "PAYMENT_RECEIVED": Pagamento.Status.CONFIRMADO,
    "PAYMENT_OVERDUE": Pagamento.Status.VENCIDO,
    "PAYMENT_REFUNDED": Pagamento.Status.ESTORNADO,
}

# Mudanças proibidas: o Asaas pode reenviar avisos antigos depois dos novos.
# Confirmado só pode virar estornado; estornado não muda mais.
VOLTAS_PROIBIDAS = {
    Pagamento.Status.CONFIRMADO: {Pagamento.Status.PENDENTE, Pagamento.Status.VENCIDO},
    Pagamento.Status.ESTORNADO: {
        Pagamento.Status.PENDENTE,
        Pagamento.Status.VENCIDO,
        Pagamento.Status.CONFIRMADO,
    },
}

# Erros que indicam evento malformado (campo faltando, data ou valor inválido).
DADOS_INVALIDOS = (KeyError, TypeError, ValueError, InvalidOperation)


def processar_evento(evento_id: str, tipo: str, pagamento: dict | None, assinatura: dict | None):
    """Processa um evento uma única vez. Devolve um texto curto para o log."""
    try:
        # atomic: o registro do evento e as mudanças entram juntos ou nada entra.
        with transaction.atomic():
            EventoWebhook.objects.create(evento_id=evento_id, tipo=tipo)
            resultado = _aplicar(tipo, pagamento, assinatura)
    except IntegrityError:
        # evento_id já existe: o Asaas reenviou um evento que já processamos.
        return "repetido"
    except DADOS_INVALIDOS:
        # Campo faltando ou em formato estranho. Responder erro faria o Asaas
        # reenviar sem parar até pausar a fila; então registra no log e segue.
        # O atomic desfez tudo, inclusive o registro do evento.
        logger.exception("Webhook %s (%s) com dados inválidos; ignorado.", tipo, evento_id)
        return "erro: dados inválidos"
    logger.info("Webhook %s (%s): %s", tipo, evento_id, resultado)
    return resultado


def _aplicar(tipo: str, pagamento: dict | None, assinatura: dict | None) -> str:
    if tipo in EVENTOS_DE_ASSINATURA_ENCERRADA and assinatura:
        return _encerrar_assinatura(assinatura["id"])
    if not tipo.startswith("PAYMENT_") or not pagamento:
        return "ignorado"

    local = _assinatura_do_pagamento(pagamento)
    if local is None:
        return "ignorado: assinatura desconhecida"
    if _seria_uma_volta(pagamento, tipo):
        return "ignorado: aviso fora de ordem"

    if tipo in EVENTOS_DE_COBRANCA_CRIADA:
        return _registrar_cobranca(local, pagamento)
    if tipo in EVENTOS_DE_PAGAMENTO_CONFIRMADO:
        return _confirmar(local, pagamento)
    if tipo == "PAYMENT_OVERDUE":
        return _vencer(local, pagamento)
    if tipo == "PAYMENT_REFUNDED":
        _salvar_pagamento(local, pagamento, Pagamento.Status.ESTORNADO)
        return "estornado"
    return "ignorado"


def _assinatura_do_pagamento(pagamento: dict) -> Assinatura | None:
    """Cobranças avulsas não têm `subscription`; e só tratamos as nossas."""
    asaas_id = pagamento.get("subscription")
    if not asaas_id:
        return None
    # select_for_update trava a linha até o fim da transação (dois avisos ao mesmo tempo).
    return Assinatura.objects.select_for_update().filter(asaas_id=asaas_id).first()


def _seria_uma_volta(pagamento: dict, tipo: str) -> bool:
    """True se o aviso tentaria "desfazer" um pagamento já confirmado ou estornado.

    Não precisa de trava extra: a linha da assinatura já está travada
    (select_for_update), então avisos da mesma assinatura rodam um por vez.
    """
    novo_status = STATUS_POR_EVENTO.get(tipo)
    atual = (
        Pagamento.objects.filter(asaas_id=pagamento["id"]).values_list("status", flat=True).first()
    )
    return novo_status in VOLTAS_PROIBIDAS.get(atual, set())


def _salvar_pagamento(assinatura: Assinatura, pagamento: dict, status: str) -> Pagamento:
    """Cria ou atualiza o Pagamento local a partir dos dados do Asaas."""
    registro, _ = Pagamento.objects.update_or_create(
        asaas_id=pagamento["id"],
        defaults={
            "assinatura": assinatura,
            "valor": Decimal(str(pagamento["value"])),
            "data": date.fromisoformat(pagamento["dueDate"]),
            "status": status,
        },
    )
    return registro


def _registrar_cobranca(assinatura: Assinatura, pagamento: dict) -> str:
    _salvar_pagamento(assinatura, pagamento, Pagamento.Status.PENDENTE)
    assinatura.link_pagamento = pagamento.get("invoiceUrl") or assinatura.link_pagamento
    assinatura.proximo_vencimento = date.fromisoformat(pagamento["dueDate"])
    assinatura.save(update_fields=["link_pagamento", "proximo_vencimento"])
    return "cobrança registrada"


def _confirmar(assinatura: Assinatura, pagamento: dict) -> str:
    _salvar_pagamento(assinatura, pagamento, Pagamento.Status.CONFIRMADO)
    if assinatura.status == Assinatura.Status.CANCELADA:
        return "pagamento registrado; assinatura continua cancelada"
    if assinatura.pagamentos.filter(status=Pagamento.Status.VENCIDO).exists():
        return "pagamento registrado; ainda há cobrança vencida"
    _mudar_status(assinatura, Assinatura.Status.ATIVA)
    return "assinatura ativa"


def _vencer(assinatura: Assinatura, pagamento: dict) -> str:
    _salvar_pagamento(assinatura, pagamento, Pagamento.Status.VENCIDO)
    if assinatura.status == Assinatura.Status.CANCELADA:
        return "vencido registrado; assinatura continua cancelada"
    _mudar_status(assinatura, Assinatura.Status.VENCIDA)
    return "assinatura vencida"


def _encerrar_assinatura(asaas_id: str) -> str:
    assinatura = Assinatura.objects.select_for_update().filter(asaas_id=asaas_id).first()
    if assinatura is None:
        return "ignorado: assinatura desconhecida"
    _mudar_status(assinatura, Assinatura.Status.CANCELADA)
    return "assinatura cancelada"


def _mudar_status(assinatura: Assinatura, status: str) -> None:
    assinatura.status = status
    assinatura.save(update_fields=["status"])
