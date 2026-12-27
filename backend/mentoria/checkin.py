"""Check-in semanal: como foi a semana do aluno, em quatro respostas curtas.

O registro serve para ver a evolução. O resumo também vai para o chat, onde a
instrutora já é avisada na hora e já responde: não precisa de outro lugar para isso.
"""

from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from contas.models import Aluno
from mentoria import servicos
from mentoria.models import CheckIn, Conversa

SEMANAS_NO_HISTORICO = 12
SEXTA_FEIRA = 4  # em Python, segunda é 0


class JaRespondido(Exception):
    """O aluno já fez o check-in desta semana."""


def semana_do_checkin(hoje: date) -> date:
    """A segunda-feira da semana sobre a qual o app pergunta.

    O check-in abre na sexta e aceita resposta até a quinta seguinte: de segunda a
    quinta, a pergunta ainda é sobre a semana passada, já que a nova mal começou.
    """
    na_semana_certa = hoje - timedelta(days=SEXTA_FEIRA)
    return na_semana_certa - timedelta(days=na_semana_certa.weekday())


def semana_atual() -> date:
    return semana_do_checkin(timezone.localdate())  # no horário do Brasil


def situacao(aluno: Aluno) -> dict:
    semana = semana_atual()
    return {
        "semana": semana,
        "feito": aluno.checkins.filter(semana=semana).exists(),
        "conversa_id": servicos.conversa_do_aluno(aluno).pk,
    }


def historico(conversa: Conversa) -> QuerySet[CheckIn]:
    return conversa.aluno.checkins.all()[:SEMANAS_NO_HISTORICO]


@transaction.atomic
def responder(aluno: Aluno, **respostas) -> CheckIn:
    """Grava e manda o resumo no chat: os dois ou nenhum."""
    try:
        with transaction.atomic():
            # Quem garante "um por semana" é o banco: dois toques rápidos no botão
            # passariam juntos por uma checagem feita aqui.
            checkin = CheckIn.objects.create(aluno=aluno, semana=semana_atual(), **respostas)
    except IntegrityError as erro:
        raise JaRespondido from erro
    servicos.enviar_mensagem(servicos.conversa_do_aluno(aluno), aluno, resumo(checkin))
    return checkin


def resumo(checkin: CheckIn) -> str:
    domingo = checkin.semana + timedelta(days=6)
    linhas = [
        f"📋 Check-in da semana ({checkin.semana:%d/%m} a {domingo:%d/%m})",
        f"Treinos feitos: {checkin.treinos_feitos}",
        f"Disposição: {checkin.disposicao} de {CheckIn.DISPOSICAO_MAXIMA}",
        f"Dor: {checkin.dor}" if checkin.dor else "Sem dor",
        checkin.comentario,
    ]
    return "\n".join(linha for linha in linhas if linha)
