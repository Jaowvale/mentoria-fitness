"""Celery: executa tarefas fora das requisições, como os lembretes por e-mail.

O que roda e quando fica em CELERY_BEAT_SCHEDULE (settings.py).
As funções ficam no arquivo tasks.py de cada app.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("mentoria")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
