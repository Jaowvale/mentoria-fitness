"""Rotas de planos, assinatura e o endereço que recebe os webhooks do Asaas."""

import hmac
import logging

from django.conf import settings
from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status
from ninja.throttling import AnonRateThrottle

from cobranca import servicos
from cobranca.asaas import ErroAsaas
from cobranca.models import Plano
from cobranca.schemas import (
    AssinarEntrada,
    AssinaturaSaida,
    EventoAsaas,
    MensagemSaida,
    PlanoSaida,
)
from cobranca.webhooks import processar_evento
from contas.auth import TokenAluno

logger = logging.getLogger(__name__)

router = Router(tags=["Cobrança"])

MENSAGEM_ASAAS_FORA = (
    "Não foi possível falar com o sistema de pagamento. Tente de novo em instantes."
)
# O Asaas pode mandar muitos avisos seguidos; limite maior que o geral.
LIMITE_WEBHOOK = "600/m"


@router.get("/planos", response=list[PlanoSaida])
def listar_planos(request):
    """Tela "Planos": Básico x Premium (não precisa de login)."""
    return Plano.objects.order_by("preco_mensal")


@router.post(
    "/assinar",
    response={201: AssinaturaSaida, 404: MensagemSaida, 409: MensagemSaida, 502: MensagemSaida},
    auth=TokenAluno(),
)
def assinar(request, dados: AssinarEntrada):
    """Cria a assinatura no Asaas e devolve o link da página de pagamento.

    O pagamento acontece fora do app (regra das lojas de apps): o app só abre o link.
    """
    plano = Plano.objects.filter(pk=dados.plano_id).first()
    if plano is None:
        return Status(404, {"detail": "Plano não encontrado."})
    try:
        assinatura = servicos.assinar(request.auth, plano, dados.cpf)
    except servicos.JaTemAssinatura:
        return Status(409, {"detail": "Você já tem uma assinatura. Veja em Minha assinatura."})
    except ErroAsaas:
        return Status(502, {"detail": MENSAGEM_ASAAS_FORA})
    return Status(201, assinatura)


@router.get(
    "/minha-assinatura",
    response={200: AssinaturaSaida, 404: MensagemSaida},
    auth=TokenAluno(),
)
def minha_assinatura(request):
    assinatura = servicos.assinatura_em_andamento(request.auth)
    if assinatura is None:
        return Status(404, {"detail": "Você ainda não tem assinatura."})
    return assinatura


@router.post(
    "/cancelar",
    response={202: MensagemSaida, 404: MensagemSaida, 502: MensagemSaida},
    auth=TokenAluno(),
)
def cancelar(request):
    """Pede o cancelamento. 202 = "pedido aceito": o status muda quando o Asaas confirmar."""
    assinatura = servicos.assinatura_em_andamento(request.auth)
    if assinatura is None:
        return Status(404, {"detail": "Você não tem assinatura para cancelar."})
    try:
        servicos.cancelar_no_asaas(assinatura)
    except ErroAsaas:
        return Status(502, {"detail": MENSAGEM_ASAAS_FORA})
    return Status(202, {"detail": "Cancelamento solicitado."})


@router.post(
    "/webhook/asaas",
    response={200: dict},
    throttle=[AnonRateThrottle(LIMITE_WEBHOOK)],
)
def webhook_asaas(request, evento: EventoAsaas):
    """Endereço que o Asaas chama a cada novidade de pagamento ou assinatura."""
    _conferir_token_do_asaas(request)
    resultado = processar_evento(evento.id, evento.event, evento.payment, evento.subscription)
    # Responder 200 rápido: se o Asaas recebe erro muitas vezes, ele pausa a fila.
    return {"ok": True, "resultado": resultado}


def _conferir_token_do_asaas(request) -> None:
    """Só aceita avisos que trazem o token combinado com o Asaas.

    Sem isso, qualquer pessoa poderia mandar "pagamento confirmado" e ganhar acesso.
    `hmac.compare_digest` compara em tempo constante: não dá para descobrir o
    token medindo quanto tempo a comparação demora.
    """
    esperado = settings.ASAAS_WEBHOOK_TOKEN
    recebido = request.headers.get("asaas-access-token", "")
    if not esperado:
        logger.error("Webhook recusado: ASAAS_WEBHOOK_TOKEN não está configurado no .env.")
        raise HttpError(401, "Não autorizado.")
    if not hmac.compare_digest(recebido.encode(), esperado.encode()):
        logger.warning("Webhook recusado: token inválido.")
        raise HttpError(401, "Não autorizado.")
