"""Formatos do JSON das salas de grupo."""

from datetime import datetime

from django.utils import timezone
from ninja import Schema


class MensagemDaSala(Schema):
    """Vai igual para a turma toda; o app compara `autor_id` para saber qual é a sua."""

    id: int
    autor_id: int
    autor: str
    da_instrutora: bool
    texto: str
    criada_em: datetime

    @staticmethod
    def resolve_autor_id(mensagem) -> int:
        return mensagem.aluno_id

    @staticmethod
    def resolve_autor(mensagem) -> str:
        return mensagem.aluno.nome_curto  # LGPD: nada de nome completo ou e-mail

    @staticmethod
    def resolve_da_instrutora(mensagem) -> bool:
        return mensagem.aluno.is_staff

    @staticmethod
    def resolve_criada_em(mensagem) -> datetime:
        """No horário do Brasil: o app só mostra, sem fazer conta de fuso."""
        return timezone.localtime(mensagem.criada_em)


class PaginaDaSala(Schema):
    sala: str
    fixadas: list[MensagemDaSala]
    mensagens: list[MensagemDaSala]
    tem_mais: bool


class SalaNaLista(Schema):
    id: int
    nome: str
    previa: str
    ultima_mensagem: datetime | None

    @staticmethod
    def resolve_ultima_mensagem(sala) -> datetime | None:
        return sala["ultima_mensagem"] and timezone.localtime(sala["ultima_mensagem"])


class AvisoFixado(Schema):
    id: int
    sala_id: int
    sala: str
    texto: str

    @staticmethod
    def resolve_sala(mensagem) -> str:
        return mensagem.sala.nome
