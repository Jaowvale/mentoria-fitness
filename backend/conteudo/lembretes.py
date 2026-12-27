"""Lembretes das mentorias por e-mail: na véspera e uma hora antes.

O Celery chama `enviar_pendentes` a cada 5 minutos. Ela não guarda "quando enviar":
pergunta ao banco quem está na janela de cada lembrete e ainda não foi avisado. Assim,
se o servidor ficar desligado um tempo, os lembretes saem quando ele voltar.
"""

import logging
from datetime import datetime, timedelta
from typing import NamedTuple

from django.db import transaction
from django.db.models import F, QuerySet
from django.utils import timezone

from cobranca.acesso import Recurso
from config.emails import enviar_email
from conteudo.models import Inscricao, Mentoria

logger = logging.getLogger(__name__)


class Lembrete(NamedTuple):
    campo: str  # onde a inscrição anota que este lembrete já saiu
    de: timedelta  # sai quando faltar mais do que isto...
    ate: timedelta  # ...e no máximo isto


UMA_HORA = Lembrete("uma_hora_avisada", timedelta(0), timedelta(hours=1))
VESPERA = Lembrete("vespera_avisada", timedelta(hours=1), timedelta(hours=24))
LEMBRETES = (UMA_HORA, VESPERA)


def ja_dispensados(mentoria: Mentoria) -> dict[str, datetime]:
    """Os lembretes que perderam o sentido para quem se inscreve agora."""
    falta = mentoria.inicio - timezone.now()
    return {lembrete.campo: mentoria.inicio for lembrete in LEMBRETES if falta <= lembrete.ate}


def enviar_pendentes(agora: datetime | None = None) -> int:
    """Devolve quantos e-mails saíram. A falha de um não impede os outros."""
    agora = agora or timezone.now()
    return sum(
        _tentar(lembrete, pk, agora)
        for lembrete in LEMBRETES
        for pk in list(_pendentes(lembrete, agora).values_list("pk", flat=True))
    )


def _pendentes(lembrete: Lembrete, agora: datetime) -> QuerySet[Inscricao]:
    return Inscricao.objects.filter(
        aluno__is_active=True,
        mentoria__inicio__gt=agora + lembrete.de,
        mentoria__inicio__lte=agora + lembrete.ate,
    ).exclude(**{lembrete.campo: F("mentoria__inicio")})


def _tentar(lembrete: Lembrete, pk: int, agora: datetime) -> bool:
    try:
        return _enviar(lembrete, pk, agora)
    except Exception as erro:
        # Continua pendente: a próxima rodada tenta de novo. Só o tipo do erro vai para o
        # log, porque a mensagem do servidor de e-mail traz o endereço do aluno (LGPD).
        logger.error("Lembrete da inscrição %s não saiu: %s", pk, type(erro).__name__)
        return False


@transaction.atomic
def _enviar(lembrete: Lembrete, pk: int, agora: datetime) -> bool:
    """Tranca a inscrição enquanto envia: duas rodadas juntas não mandam repetido."""
    inscricao = (
        _pendentes(lembrete, agora)
        .select_for_update(skip_locked=True, of=("self",))
        .select_related("aluno", "mentoria")
        .filter(pk=pk)
        .first()
    )
    if inscricao is None or not inscricao.aluno.pode_acessar(Recurso.MENTORIAS_AO_VIVO):
        return False
    enviar_email(inscricao.aluno, *_mensagem(inscricao.mentoria, agora))
    setattr(inscricao, lembrete.campo, inscricao.mentoria.inicio)
    inscricao.save(update_fields=[lembrete.campo])
    return True


def _mensagem(mentoria: Mentoria, agora: datetime) -> tuple[str, str]:
    """(assunto, texto). O link não vai no e-mail: o app confere o plano antes de mostrar."""
    inicio = timezone.localtime(mentoria.inicio)
    dia = "hoje" if inicio.date() == timezone.localtime(agora).date() else "amanhã"
    quando = f"{dia} às {inicio:%H:%M}"
    texto = (
        f'A mentoria ao vivo "{mentoria.titulo}" é {quando}.\n\n'
        "O botão para entrar aparece no app, em Mentorias ao vivo, 15 minutos antes. "
        "Se não puder participar, cancele a inscrição por lá."
    )
    return f"Mentoria {quando}: {mentoria.titulo}", texto
