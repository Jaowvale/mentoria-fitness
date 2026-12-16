"""Formatos de entrada e saída da API de contas (validados pelo Pydantic)."""

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ninja import Field, Schema
from pydantic import field_validator


def _email_valido(valor: str) -> str:
    valor = valor.strip().lower()
    try:
        validate_email(valor)
    except ValidationError as erro:
        raise ValueError("Informe um e-mail válido.") from erro
    return valor


class CadastroEntrada(Schema):
    nome: str = Field(min_length=2, max_length=150)
    email: str = Field(max_length=254)
    senha: str = Field(max_length=128)
    telefone: str = Field(default="", max_length=20)
    aceita_termos: bool

    _validar_email = field_validator("email")(_email_valido)


class LoginEntrada(Schema):
    email: str = Field(max_length=254)
    senha: str = Field(max_length=128)

    _validar_email = field_validator("email")(_email_valido)


class SenhaEntrada(Schema):
    senha: str = Field(max_length=128)


class AlunoSaida(Schema):
    id: int
    nome: str
    email: str
    telefone: str


class TokenSaida(Schema):
    token: str


class CadastroSaida(Schema):
    token: str
    aluno: AlunoSaida


class Erro(Schema):
    detail: str | list[str]
