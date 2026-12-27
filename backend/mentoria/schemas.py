"""Formatos do JSON do chat privado."""

from datetime import datetime

from django.utils import timezone
from ninja import Field, Schema
from pydantic import field_validator

from config.validacao import SEM_CARACTERE_NULO

TAMANHO_MAXIMO_DO_TEXTO = 2000


class MensagemEntrada(Schema):
    texto: str = Field(max_length=TAMANHO_MAXIMO_DO_TEXTO, pattern=SEM_CARACTERE_NULO)

    @field_validator("texto")
    @classmethod
    def sem_espacos_sobrando(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("Escreva uma mensagem.")
        return valor.strip()


class MensagemSaida(Schema):
    id: int
    texto: str
    da_instrutora: bool
    lida: bool
    criada_em: datetime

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
    def resolve_ultima_mensagem(conversa) -> datetime:
        return timezone.localtime(conversa.ultima_mensagem)
