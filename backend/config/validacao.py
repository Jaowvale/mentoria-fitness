"""Regras de validação usadas por mais de um app."""

from ninja import Field, Schema
from pydantic import field_validator

# O Postgres não guarda o caractere nulo (\x00). Sem esta regra, um texto com ele
# passaria pelo schema e só quebraria no banco, com erro 500.
SEM_CARACTERE_NULO = r"^[^\x00]*$"

TAMANHO_MAXIMO_DO_TEXTO = 2000


class LegendaEntrada(Schema):
    """O texto que acompanha uma foto: pode faltar."""

    texto: str = Field("", max_length=TAMANHO_MAXIMO_DO_TEXTO, pattern=SEM_CARACTERE_NULO)

    @field_validator("texto")
    @classmethod
    def sem_espacos_sobrando(cls, valor: str) -> str:
        return valor.strip()


class MensagemEntrada(Schema):
    """O texto que chega num envio: no chat privado e nas salas."""

    texto: str = Field(max_length=TAMANHO_MAXIMO_DO_TEXTO, pattern=SEM_CARACTERE_NULO)

    @field_validator("texto")
    @classmethod
    def sem_espacos_sobrando(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("Escreva uma mensagem.")
        return valor.strip()
