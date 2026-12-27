"""Lembrete do check-in semanal por e-mail, no domingo à noite."""

import logging

from cobranca.acesso import STATUS_COM_ACESSO_POSSIVEL, Recurso
from config.emails import enviar_email
from contas.models import Aluno
from mentoria import checkin

logger = logging.getLogger(__name__)

ASSUNTO = "Falta o seu check-in da semana"
TEXTO = (
    "Conte para a instrutora como foi a sua semana de treinos: são quatro perguntas "
    "rápidas.\n\nVocê pode responder até quinta-feira. Se já respondeu, ignore este e-mail."
)


def lembrar_do_checkin() -> int:
    """Devolve quantos e-mails saíram. Quem falhar não é tentado de novo: é só um lembrete."""
    return sum(_tentar(aluno) for aluno in _quem_falta())


def _quem_falta() -> list[Aluno]:
    # Cada aluno tem no máximo uma assinatura em andamento (regra do banco): ninguém repete.
    com_assinatura = Aluno.objects.filter(
        is_active=True, is_staff=False, assinaturas__status__in=STATUS_COM_ACESSO_POSSIVEL
    ).exclude(checkins__semana=checkin.semana_atual())
    return [aluno for aluno in com_assinatura if aluno.pode_acessar(Recurso.CHAT_PRIVADO)]


def _tentar(aluno: Aluno) -> bool:
    try:
        enviar_email(aluno, ASSUNTO, TEXTO)
    except Exception as erro:  # um endereço com problema não impede os outros
        logger.error("Lembrete de check-in do aluno %s não saiu: %s", aluno.pk, type(erro).__name__)
        return False
    return True
