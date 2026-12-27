"""Rotas de conteúdo: assistir vídeo e o aviso (webhook) do Bunny.

- GET  /api/conteudo/videos/{id}/assistir  link assinado (precisa de login e de plano)
- POST /api/conteudo/webhook/bunny         o Bunny avisa que um vídeo mudou de estado
"""

import json
import logging

from django.conf import settings
from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status
from ninja.throttling import AnonRateThrottle

from cobranca.acesso import Recurso
from contas.auth import TokenAluno
from conteudo import servicos
from conteudo.bunny import ErroBunny, assinatura_valida
from conteudo.models import Video
from conteudo.schemas import LinkDoVideo, Mensagem

logger = logging.getLogger(__name__)
router = Router(tags=["Conteúdo"])


@router.get(
    "/videos/{video_id}/assistir",
    response={200: LinkDoVideo, 403: Mensagem, 404: Mensagem, 409: Mensagem, 502: Mensagem},
    auth=TokenAluno(),
)
def assistir(request, video_id: int):
    """Ordem importa: primeiro confere o plano, só depois gera o link."""
    video = Video.objects.filter(pk=video_id).first()
    if video is None:
        return Status(404, {"detail": "Vídeo não encontrado."})
    if not request.user.pode_acessar(Recurso.BIBLIOTECA):
        return Status(403, {"detail": "Seu plano não inclui a biblioteca de vídeos."})
    if video.status != Video.Status.PRONTO:
        return Status(409, {"detail": "Este vídeo ainda está sendo processado. Volte em breve."})
    try:
        url = servicos.link_para_assistir(video)
    except ErroBunny:
        logger.error("Não deu para gerar o link do vídeo %s: Bunny sem configuração.", video.pk)
        return Status(502, {"detail": "Os vídeos estão indisponíveis agora. Tente mais tarde."})
    return {"url": url, "expira_em_segundos": settings.VALIDADE_LINK_VIDEO_SEGUNDOS}


@router.post(
    "/webhook/bunny",
    response={200: Mensagem},
    throttle=[AnonRateThrottle("600/m")],
)
def webhook_bunny(request):
    """Só aceita avisos assinados pelo Bunny e, mesmo assim, confere no Bunny.

    Responder 503 faz o Bunny tentar de novo mais tarde (ex.: Bunny instável).
    """
    assinatura = request.headers.get("X-BunnyStream-Signature", "")
    if not assinatura_valida(request.body, assinatura, settings.BUNNY_WEBHOOK_KEY):
        logger.warning("Webhook do Bunny recusado: assinatura inválida.")
        raise HttpError(401, "Não autorizado.")

    aviso = _ler_aviso(request.body)
    if str(aviso.get("VideoLibraryId")) != str(settings.BUNNY_LIBRARY_ID):
        return {"detail": "ignorado: outra biblioteca"}
    video = Video.objects.filter(bunny_video_id=str(aviso.get("VideoGuid", ""))).first()
    if video is None:
        return {"detail": "ignorado: vídeo desconhecido"}

    try:
        servicos.atualizar_do_bunny(video)
    except ErroBunny as erro:
        raise HttpError(503, "Tente de novo mais tarde.") from erro
    return {"detail": f"vídeo {video.status}"}


def _ler_aviso(corpo: bytes) -> dict:
    try:
        dados = json.loads(corpo)
    except ValueError as erro:
        raise HttpError(400, "JSON inválido.") from erro
    if not isinstance(dados, dict):
        raise HttpError(400, "JSON inválido.")
    return dados
