"""O Celery conhece as tarefas agendadas e elas chamam a função certa."""

import pytest
from django.conf import settings

from config.celery import app


def test_toda_tarefa_da_agenda_existe():
    """Um nome errado na agenda só apareceria no log do worker, e nenhum e-mail sairia."""
    app.loader.import_default_modules()
    agendadas = {item["task"] for item in settings.CELERY_BEAT_SCHEDULE.values()}
    assert agendadas <= set(app.tasks)
    assert len(agendadas) == 2


def test_a_agenda_usa_o_horario_do_brasil():
    assert str(app.conf.timezone) == "America/Sao_Paulo"


@pytest.mark.django_db
def test_as_tarefas_rodam():
    from contas.tasks import enviar_codigo_de_senha
    from conteudo.tasks import lembrar_das_mentorias
    from mentoria.tasks import lembrar_do_checkin

    assert lembrar_das_mentorias() == 0
    assert lembrar_do_checkin() == 0
    assert enviar_codigo_de_senha("ninguem@exemplo.com") is False
