"""Rotas do app: qual tela mostrar e para onde o "voltar" leva."""

import pytest

from mentoria_app import rotas


@pytest.mark.parametrize(
    ("rota", "modelo", "parametros"),
    [
        ("/biblioteca", "/biblioteca", {}),
        ("/biblioteca/7", "/biblioteca/{exercicio_id}", {"exercicio_id": 7}),
        (
            "/treinos/5/exercicio/3",
            "/treinos/{treino_id}/exercicio/{exercicio_id}",
            {"treino_id": 5, "exercicio_id": 3},
        ),
    ],
)
def test_acha_a_tela_e_os_numeros_da_rota(rota, modelo, parametros):
    assert rotas.encontrar(rota) == (modelo, parametros)


@pytest.mark.parametrize("rota", ["/nada", "/biblioteca/abc", "/treinos/5/exercicio", "", "/"])
def test_rota_desconhecida(rota):
    assert rotas.encontrar(rota) is None
    assert rotas.cadeia(rota) == []


@pytest.mark.parametrize(
    ("rota", "esperado"),
    [
        ("/inicio", ["/inicio"]),
        ("/biblioteca/7", ["/biblioteca", "/biblioteca/7"]),
        # Vídeo aberto pela ficha: "voltar" cai na ficha, e não na biblioteca.
        ("/treinos/5/exercicio/3", ["/treinos", "/treinos/5", "/treinos/5/exercicio/3"]),
    ],
)
def test_cadeia_diz_para_onde_voltar(rota, esperado):
    assert rotas.cadeia(rota) == esperado
