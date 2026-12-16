"""Formatos de entrada e saída da API de cobrança."""

from datetime import date

from ninja import Field, Schema
from pydantic import field_validator

from cobranca.cpf import cpf_valido, so_digitos


class PlanoSaida(Schema):
    id: int
    nome: str
    nivel: str
    # Texto ("49.90") para não perder centavos com números quebrados.
    preco_mensal: str

    @staticmethod
    def resolve_preco_mensal(plano) -> str:
        return f"{plano.preco_mensal:.2f}"


class AssinarEntrada(Schema):
    plano_id: int
    # Vai direto para o Asaas; não é guardado no nosso banco.
    cpf: str = Field(max_length=14)

    @field_validator("cpf")
    @classmethod
    def validar_cpf(cls, valor: str) -> str:
        if not cpf_valido(valor):
            raise ValueError("CPF inválido.")
        return so_digitos(valor)


class AssinaturaSaida(Schema):
    id: int
    plano: PlanoSaida
    status: str
    proximo_vencimento: date | None
    link_pagamento: str | None

    @staticmethod
    def resolve_link_pagamento(assinatura) -> str | None:
        return assinatura.link_pagamento or None


class MensagemSaida(Schema):
    detail: str


class EventoAsaas(Schema):
    """Formato mínimo que exigimos de um webhook; campos extras são ignorados."""

    id: str = Field(min_length=1, max_length=100)
    event: str = Field(min_length=1, max_length=60)
    payment: dict | None = None
    subscription: dict | None = None
