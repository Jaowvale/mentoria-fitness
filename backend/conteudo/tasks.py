"""Tarefas do Celery deste app. A agenda está em CELERY_BEAT_SCHEDULE (settings.py)."""

from celery import shared_task

from conteudo import lembretes


@shared_task
def lembrar_das_mentorias() -> int:
    return lembretes.enviar_pendentes()
