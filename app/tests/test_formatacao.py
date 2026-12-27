"""Textos que o aluno vê: preço, data e status em português."""

import pytest

from mentoria_app import formatacao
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


@pytest.mark.parametrize(
    ("segundos", "texto"), [(0, "0:00"), (8, "0:08"), (95, "1:35"), (3600, "60:00")]
)
def test_duracao_do_video(segundos, texto):
    assert formatacao.duracao(segundos) == texto


@pytest.mark.parametrize(
    ("segundos", "texto"),
    [(0, "sem descanso"), (45, "45 s de descanso"), (60, "1 min de descanso")]
    + [(90, "1 min 30 s de descanso")],
)
def test_descanso(segundos, texto):
    assert formatacao.descanso(segundos) == texto


@pytest.mark.parametrize(
    ("series", "repeticoes", "texto"),
    [(4, "10", "4 x 10"), (3, "até a falha", "3 x até a falha")],
)
def test_series(series, repeticoes, texto):
    assert formatacao.series(series, repeticoes) == texto


@pytest.mark.parametrize(
    ("total", "texto"), [(0, "sem exercícios"), (1, "1 exercício"), (6, "6 exercícios")]
)
def test_total_de_exercicios(total, texto):
    assert formatacao.total_de_exercicios(total) == texto
