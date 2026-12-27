"""O que dá para fazer com as mentorias ao vivo: ver a agenda, se inscrever e entrar.

Quem decide se a pessoa pode usar as mentorias é `pode_acessar`, na API. Aqui ficam
as regras de horário: até quando dá para desistir e quando o link aparece.
"""

from datetime import timedelta

from django.db.models import Exists, OuterRef, QuerySet
from django.utils import timezone

from contas.models import Aluno
from conteudo import lembretes
from conteudo.models import Inscricao, Mentoria

MAXIMO_DE_GRAVACOES = 30
JA_ACABOU = "Esta mentoria já acabou."


class ForaDeHora(Exception):
    """O pedido chegou cedo ou tarde demais. `str(erro)` é a mensagem para o aluno."""


def agenda(aluno: Aluno) -> dict:
    minhas = Inscricao.objects.filter(aluno=aluno, mentoria=OuterRef("pk"))
    mentorias = Mentoria.objects.annotate(inscrito=Exists(minhas))
    return {"proximas": _proximas(mentorias), "gravacoes": _gravacoes(mentorias)}


def _proximas(mentorias: QuerySet[Mentoria]) -> list[Mentoria]:
    """As que ainda não acabaram. Cada uma tem a própria duração, então o banco traz
    também as que começaram há pouco e o fim é conferido aqui."""
    mais_antiga_possivel = timezone.now() - timedelta(minutes=Mentoria.DURACAO_MAXIMA_MINUTOS)
    recentes = mentorias.filter(inicio__gt=mais_antiga_possivel).order_by("inicio")
    return [mentoria for mentoria in recentes if not mentoria.terminou]


def _gravacoes(mentorias: QuerySet[Mentoria]) -> list[Mentoria]:
    gravadas = mentorias.filter(inicio__lt=timezone.now()).exclude(gravacao="")
    encontradas = gravadas.order_by("-inicio")[:MAXIMO_DE_GRAVACOES]
    return [mentoria for mentoria in encontradas if mentoria.terminou]


def inscrever(aluno: Aluno, mentoria: Mentoria) -> None:
    """Tocar duas vezes no botão não é erro: a pessoa continua inscrita uma vez só."""
    if mentoria.terminou:
        raise ForaDeHora(JA_ACABOU)
    # Quem se inscreve na véspera ou na última hora não precisa ser lembrado em seguida.
    Inscricao.objects.get_or_create(
        aluno=aluno, mentoria=mentoria, defaults=lembretes.ja_dispensados(mentoria)
    )


def desistir(aluno: Aluno, mentoria: Mentoria) -> None:
    """Só antes do início: depois, a inscrição guarda também a presença."""
    if mentoria.comecou:
        raise ForaDeHora("Esta mentoria já começou.")
    Inscricao.objects.filter(aluno=aluno, mentoria=mentoria).delete()


def link_para(mentoria: Mentoria) -> str | None:
    """O link da sala, só para quem se inscreveu e só perto da hora."""
    return mentoria.link_ou_sala if mentoria.inscrito and mentoria.sala_aberta else None


def marcar_presenca(aluno: Aluno, mentoria: Mentoria) -> None:
    if mentoria.terminou:
        raise ForaDeHora(JA_ACABOU)
    if not mentoria.sala_aberta:
        raise ForaDeHora("A sala abre 15 minutos antes do início.")
    if not Inscricao.objects.filter(aluno=aluno, mentoria=mentoria).update(presenca=True):
        raise ForaDeHora("Inscreva-se antes de entrar.")
