# Carrega o Celery junto com o Django, para as tarefas usarem esta configuração.
from config.celery import app as celery_app

__all__ = ["celery_app"]
