"""E-mails para os alunos: um por pessoa, em texto simples."""

from django.conf import settings
from django.core.mail import send_mail

from contas.models import Aluno


def enviar_email(aluno: Aluno, assunto: str, texto: str) -> None:
    primeiro_nome = aluno.nome.split()[0] if aluno.nome.strip() else "aluno"
    corpo = f"Olá, {primeiro_nome}!\n\n{texto}\n\nAbra o app: {settings.APP_URL}\n"
    send_mail(assunto, corpo, settings.DEFAULT_FROM_EMAIL, [aluno.email])
