"""Textos que o aluno vê: preço, data e status em português."""

import pytest

from mentoria_app.formatacao import data_curta, preco, status_da_assinatura


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [("49.90", "R$ 49,90"), ("99.9", "R$ 99,90"), ("1200.00", "R$ 1.200,00")],
)
def test_preco_em_reais(valor, esperado):
    assert preco(valor) == esperado


def test_data_curta_no_formato_brasileiro():
    assert data_curta("2027-01-15") == "15/01/2027"


def test_data_vazia_vira_traco():
    assert data_curta(None) == "—"


@pytest.mark.parametrize(
    ("status", "esperado"),
    [
        ("pendente", "Aguardando pagamento"),
        ("ativa", "Ativa"),
        ("vencida", "Pagamento atrasado"),
        ("cancelada", "Cancelada"),
        ("outro", "outro"),
    ],
)
def test_status_da_assinatura(status, esperado):
    assert status_da_assinatura(status) == esperado
