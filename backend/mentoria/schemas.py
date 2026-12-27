"""Formatos do JSON do chat privado."""

from datetime import datetime

from django.utils import timezone
from ninja import Schema


class MensagemSaida(Schema):
    id: int
    texto: str
    tem_foto: bool
    da_instrutora: bool
    lida: bool
    criada_em: datetime

    @staticmethod
    def resolve_tem_foto(mensagem) -> bool:
        return bool(mensagem.anexo)

    @staticmethod
    def resolve_da_instrutora(mensagem) -> bool:
        return mensagem.autor_id != mensagem.conversa.aluno_id

    @staticmethod
    def resolve_criada_em(mensagem) -> datetime:
        """No horário do Brasil: o app só mostra, sem fazer conta de fuso."""
        return timezone.localtime(mensagem.criada_em)


class PaginaDeMensagens(Schema):
    aluno: str
    status: str
    mensagens: list[MensagemSaida]
    tem_mais: bool


class MinhaConversa(Schema):
    id: int
    status: str
    nao_lidas: int


class ConversaNaLista(MinhaConversa):
    aluno: str
    previa: str
    ultima_mensagem: datetime

    @staticmethod
    def resolve_aluno(conversa) -> str:
        return conversa.aluno.nome

    @staticmethod
    def resolve_previa(conversa) -> str:
        return conversa.previa or "📷 Foto"  # só mensagem com foto pode vir sem texto

    @staticmethod
    def resolve_ultima_mensagem(conversa) -> datetime:
        return timezone.localtime(conversa.ultima_mensagem)
