"""Rotas de conteúdo: biblioteca, treinos, assistir vídeo e o aviso (webhook) do Bunny.

- GET  /api/conteudo/exercicios            biblioteca, com busca e filtros
- GET  /api/conteudo/exercicios/filtros    opções dos filtros
- GET  /api/conteudo/exercicios/{id}       um exercício e os vídeos dele
- GET  /api/conteudo/treinos               fichas do aluno e treinos modelo
- GET  /api/conteudo/treinos/{id}          uma ficha com os exercícios
- GET  /api/conteudo/videos/{id}/assistir  link assinado (precisa de login e de plano)
- POST /api/conteudo/webhook/bunny         o Bunny avisa que um vídeo mudou de estado
"""

import json
import logging

from django.conf import settings
from ninja import Query, Router
from ninja.errors import HttpError
from ninja.responses import Status
from ninja.throttling import AnonRateThrottle

from cobranca.acesso import Recurso
from config.validacao import SEM_CARACTERE_NULO
from contas.auth import TokenAluno
from conteudo import consultas, servicos
from conteudo.bunny import ErroBunny, assinatura_valida
from conteudo.models import Dificuldade, GrupoMuscular, Video
from conteudo.schemas import (
    ExercicioComVideos,
    ExercicioNaLista,
    Filtros,
    LinkDoVideo,
    Mensagem,
    TreinoComItens,
    TreinoNaLista,
)

logger = logging.getLogger(__name__)
router = Router(tags=["Conteúdo"])

SEM_BIBLIOTECA = "Seu plano não inclui a biblioteca de vídeos."
SEM_TREINOS = "Seu plano não inclui os treinos."
TAMANHO_MAXIMO_DA_BUSCA = 100


def _exigir(aluno, recurso: Recurso, mensagem: str) -> None:
    """Para tudo com 403 se o plano não der acesso. Quem decide é `pode_acessar`."""
    if not aluno.pode_acessar(recurso):
        raise HttpError(403, mensagem)


# Biblioteca (o {int:...} só aceita números, então não se confunde com "/filtros")


@router.get("/exercicios", response=list[ExercicioNaLista], auth=TokenAluno())
def listar_exercicios(
    request,
    busca: str = Query("", max_length=TAMANHO_MAXIMO_DA_BUSCA, pattern=SEM_CARACTERE_NULO),
    grupo: GrupoMuscular | None = None,
    nivel: Dificuldade | None = None,
):
    _exigir(request.user, Recurso.BIBLIOTECA, SEM_BIBLIOTECA)
    return consultas.buscar_exercicios(busca, grupo, nivel)


@router.get("/exercicios/filtros", response=Filtros, auth=TokenAluno())
def filtros_da_biblioteca(request):
    _exigir(request.user, Recurso.BIBLIOTECA, SEM_BIBLIOTECA)
    return {
        "grupos": [_opcao(grupo) for grupo in consultas.grupos_com_video()],
        "niveis": [_opcao(nivel) for nivel in Dificuldade],
    }


def _opcao(escolha) -> dict:
    return {"valor": escolha.value, "nome": escolha.label}


@router.get("/exercicios/{int:exercicio_id}", response=ExercicioComVideos, auth=TokenAluno())
def ver_exercicio(request, exercicio_id: int):
    _exigir(request.user, Recurso.BIBLIOTECA, SEM_BIBLIOTECA)
    exercicio = consultas.exercicio_com_videos(exercicio_id)
    if exercicio is None:
        raise HttpError(404, "Exercício não encontrado.")
    return exercicio


# Meus treinos


@router.get("/treinos", response=list[TreinoNaLista], auth=TokenAluno())
def listar_treinos(request):
    _exigir(request.user, Recurso.TREINOS, SEM_TREINOS)
    return consultas.treinos_do_aluno(request.user)


@router.get("/treinos/{treino_id}", response=TreinoComItens, auth=TokenAluno())
def ver_treino(request, treino_id: int):
    """Ficha de outra pessoa responde 404, como se não existisse."""
    _exigir(request.user, Recurso.TREINOS, SEM_TREINOS)
    treino = consultas.treino_com_itens(request.user, treino_id)
    if treino is None:
        raise HttpError(404, "Treino não encontrado.")
    return treino


# Vídeo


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
        return Status(403, {"detail": SEM_BIBLIOTECA})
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
