"""Tarefas do Celery deste app. A agenda está em CELERY_BEAT_SCHEDULE (settings.py)."""

from celery import shared_task

from mentoria import lembretes


@shared_task
def lembrar_do_checkin() -> int:
    return lembretes.lembrar_do_checkin()
