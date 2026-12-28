"""Formatos de entrada e saída da API de contas.

Um *Schema* descreve o formato de um JSON. Exemplo: `LoginEntrada` diz que o
app precisa mandar {"email": "...", "senha": "..."}. Quem confere é o
Pydantic (biblioteca que o Ninja usa): campo faltando, tipo errado ou texto
grande demais vira erro 422 antes de chegar na nossa função.

Os de saída (`...Saida`) fazem o contrário: escolhem o que vai na resposta.
`AlunoSaida` não tem o campo de senha, então o hash nunca sai da API.

`nome: str = Field(min_length=2)` se lê: "nome é texto, com pelo menos 2 letras".
"""

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from ninja import Field, Schema
from pydantic import field_validator

from config.validacao import SEM_CARACTERE_NULO


def _email_valido(valor: str) -> str:
    """Tira espaços, põe em minúsculas e confere o formato com o validador do Django.

    Ligado aos schemas com `field_validator("email")`: roda sozinho a cada requisição.
    """
    valor = valor.strip().lower()
    try:
        validate_email(valor)
    except ValidationError as erro:
        raise ValueError("Informe um e-mail válido.") from erro
    return valor


class CadastroEntrada(Schema):
    nome: str = Field(min_length=2, max_length=150, pattern=SEM_CARACTERE_NULO)
    email: str = Field(max_length=254)
    senha: str = Field(max_length=128)
    telefone: str = Field(default="", max_length=20, pattern=SEM_CARACTERE_NULO)
    aceita_termos: bool

    _validar_email = field_validator("email")(_email_valido)


class LoginEntrada(Schema):
    email: str = Field(max_length=254)
    senha: str = Field(max_length=128)

    _validar_email = field_validator("email")(_email_valido)


class EmailEntrada(Schema):
    email: str = Field(max_length=254)

    _validar_email = field_validator("email")(_email_valido)


class SenhaNovaEntrada(EmailEntrada):
    codigo: str = Field(pattern=r"^[0-9]{6}$")
    senha: str = Field(max_length=128)


class SenhaEntrada(Schema):
    senha: str = Field(max_length=128)


class AlunoSaida(Schema):
    id: int
    nome: str
    email: str
    telefone: str
    instrutora: bool = Field(alias="is_staff")  # o app mostra telas diferentes para ela


class TokenSaida(Schema):
    token: str


class CadastroSaida(Schema):
    token: str
    aluno: AlunoSaida


class Erro(Schema):
    detail: str | list[str]
