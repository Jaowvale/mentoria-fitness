"""Transforma dados da API em textos para a tela (preço, data, status)."""

from datetime import date
from decimal import Decimal

STATUS_PARA_O_ALUNO = {
    "pendente": "Aguardando pagamento",
    "ativa": "Ativa",
    "vencida": "Pagamento atrasado",
    "cancelada": "Cancelada",
}


def preco(valor: str) -> str:
    """'1200.00' -> 'R$ 1.200,00'. Decimal evita erros de arredondamento com dinheiro."""
    numero = Decimal(valor).quantize(Decimal("0.01"))
    # Formata no padrão americano (1,200.00) e troca os separadores.
    texto = f"{numero:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


def data_curta(valor: str | None) -> str:
    """'2027-01-15' -> '15/01/2027'."""
    if not valor:
        return "—"
    return date.fromisoformat(valor).strftime("%d/%m/%Y")


def status_da_assinatura(status: str) -> str:
    return STATUS_PARA_O_ALUNO.get(status, status)
