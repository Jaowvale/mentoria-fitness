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


@pytest.mark.parametrize(
    ("rota", "instrutora", "esperado"),
    [
        ("/mentoria", False, ["/mentoria"]),
        ("/conversas/4", True, ["/conversas", "/conversas/4"]),
        ("/treinos/5", True, ["/treinos", "/treinos/5"]),
        ("/comunidade/3", False, ["/comunidade", "/comunidade/3"]),
        ("/comunidade/3", True, ["/comunidade", "/comunidade/3"]),
        ("/planos", False, ["/inicio", "/planos"]),  # fora do menu: "voltar" cai no Início
        ("/mentoria/checkin", False, ["/mentoria", "/mentoria/checkin"]),
        ("/mentorias", False, ["/inicio", "/mentorias"]),
        ("/mentorias", True, ["/conversas"]),
        ("/conta", False, ["/inicio", "/conta"]),
        ("/conta", True, ["/conversas"]),
        ("/conversas/4/checkins", True, ["/conversas", "/conversas/4", "/conversas/4/checkins"]),
        ("/mentoria/checkin", True, ["/conversas"]),
        ("/conversas/4/checkins", False, ["/inicio"]),
        # Tela do outro perfil ou inexistente: cai na tela inicial de quem entrou.
        ("/conversas/4", False, ["/inicio"]),
        ("/inicio", True, ["/conversas"]),
        ("/nada", False, ["/inicio"]),
        ("/nada", True, ["/conversas"]),
    ],
)
def test_cada_perfil_tem_as_suas_telas(rota, instrutora, esperado):
    assert rotas.telas_para(rota, instrutora) == esperado
