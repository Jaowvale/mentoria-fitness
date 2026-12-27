"""Formatos do JSON das mentorias ao vivo."""

from datetime import datetime

from django.utils import timezone
from ninja import Schema

from conteudo import mentorias


class MentoriaNaAgenda(Schema):
    id: int
    titulo: str
    inicio: datetime
    duracao_minutos: int
    inscrito: bool
    link: str | None  # None até a sala abrir, ou para quem não se inscreveu

    @staticmethod
    def resolve_inicio(mentoria) -> datetime:
        """No horário do Brasil: o app só mostra, sem fazer conta de fuso."""
        return timezone.localtime(mentoria.inicio)

    @staticmethod
    def resolve_link(mentoria) -> str | None:
        return mentorias.link_para(mentoria)


class Gravacao(Schema):
    id: int
    titulo: str
    inicio: datetime
    gravacao: str

    @staticmethod
    def resolve_inicio(mentoria) -> datetime:
        return timezone.localtime(mentoria.inicio)


class Agenda(Schema):
    proximas: list[MentoriaNaAgenda]
    gravacoes: list[Gravacao]
