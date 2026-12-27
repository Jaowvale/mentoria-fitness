"""Ações com vídeos que envolvem o Bunny: enviar, atualizar e gerar link."""

import logging

from django.conf import settings

from conteudo.bunny import ClienteBunny, link_assinado
from conteudo.models import Video

logger = logging.getLogger(__name__)

# Numeração do campo `status` na API do Bunny (não é a mesma do webhook).
STATUS_PRONTO_NO_BUNNY = 4
STATUS_DE_ERRO_NO_BUNNY = {5, 6}  # 5 = erro na conversão, 6 = falha no envio


def cliente_bunny() -> ClienteBunny:
    """Cliente real, com as chaves do .env. Os testes trocam por um falso."""
    return ClienteBunny(api_key=settings.BUNNY_API_KEY, library_id=settings.BUNNY_LIBRARY_ID)


def enviar_video(titulo: str, arquivo) -> str:
    """Cria o vídeo no Bunny e envia o arquivo. Devolve o ID. Pode levantar ErroBunny."""
    bunny = cliente_bunny()
    guid = bunny.criar_video(titulo)
    bunny.enviar_arquivo(guid, arquivo.chunks())  # chunks(): o arquivo aos pedaços
    return guid


def atualizar_do_bunny(video: Video) -> Video:
    """Pergunta ao Bunny o estado real do vídeo e grava. Pode levantar ErroBunny."""
    dados = cliente_bunny().consultar(video.bunny_video_id)
    video.status = _status_local(dados["status"])
    video.duracao = dados["duracao"]
    if dados["largura"] and dados["altura"]:  # zero enquanto o Bunny não mediu
        video.proporcao = dados["largura"] / dados["altura"]
    video.save(update_fields=["status", "duracao", "proporcao"])
    return video


def _status_local(status_no_bunny: int) -> str:
    if status_no_bunny == STATUS_PRONTO_NO_BUNNY:
        return Video.Status.PRONTO
    if status_no_bunny in STATUS_DE_ERRO_NO_BUNNY:
        return Video.Status.ERRO
    return Video.Status.PROCESSANDO


def link_para_assistir(video: Video) -> str:
    """Link assinado de validade curta. Chame só DEPOIS de conferir pode_acessar."""
    return link_assinado(
        library_id=settings.BUNNY_LIBRARY_ID,
        video_id=video.bunny_video_id,
        token_key=settings.BUNNY_TOKEN_KEY,
        validade=settings.VALIDADE_LINK_VIDEO_SEGUNDOS,
    )
