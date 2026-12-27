"""Biblioteca: lista com busca e filtros, e a página de cada exercício."""

import pytest

from conteudo.models import Dificuldade, Exercicio, GrupoMuscular, Video

pytestmark = pytest.mark.django_db

LISTA = "/api/conteudo/exercicios"
FILTROS = "/api/conteudo/exercicios/filtros"


def criar_exercicio(nome, grupo, nivel=Dificuldade.INICIANTE, status=Video.Status.PRONTO):
    exercicio = Exercicio.objects.create(nome=nome, grupo_muscular=grupo, nivel=nivel)
    Video.objects.create(
        exercicio=exercicio,
        titulo=f"{nome}: postura",
        bunny_video_id=f"vid-{exercicio.pk}",
        status=status,
        duracao=95,
        erros_comuns="Joelho para dentro.",
    )
    return exercicio


@pytest.fixture
def exercicios():
    return [
        criar_exercicio("Agachamento livre", GrupoMuscular.PERNAS),
        criar_exercicio("Tríceps na polia", GrupoMuscular.TRICEPS, Dificuldade.INTERMEDIARIO),
        criar_exercicio("Leg press", GrupoMuscular.PERNAS, Dificuldade.INTERMEDIARIO),
    ]


def nomes(resposta):
    assert resposta.status_code == 200, resposta.content
    return [item["nome"] for item in resposta.json()]


# Quem pode ver


@pytest.mark.parametrize("rota", [LISTA, FILTROS, f"{LISTA}/1"])
def test_sem_login_nao_ve(client, rota):
    assert client.get(rota).status_code == 401


@pytest.mark.parametrize("rota", [LISTA, FILTROS, f"{LISTA}/1"])
def test_sem_plano_nao_ve(client, auth, exercicios, rota):
    resposta = client.get(rota, **auth)

    assert resposta.status_code == 403
    assert "plano" in resposta.json()["detail"]


# Lista, busca e filtros


def test_lista_em_ordem_alfabetica(client, auth, aluno_basico, exercicios):
    assert nomes(client.get(LISTA, **auth)) == [
        "Agachamento livre",
        "Leg press",
        "Tríceps na polia",
    ]


def test_cada_item_traz_o_que_a_tela_precisa(client, auth, aluno_basico, exercicios):
    item = client.get(LISTA, **auth).json()[0]

    assert item == {
        "id": exercicios[0].pk,
        "nome": "Agachamento livre",
        "grupo_muscular": "Pernas",
        "nivel": "Iniciante",
        "duracao": 95,
    }


@pytest.mark.parametrize("busca", ["triceps", "TRÍCEPS", "polia", "  tríceps  "])
def test_busca_ignora_acentos_e_maiusculas(client, auth, aluno_basico, exercicios, busca):
    assert nomes(client.get(LISTA, {"busca": busca}, **auth)) == ["Tríceps na polia"]


def test_filtra_por_grupo_e_nivel_juntos(client, auth, aluno_basico, exercicios):
    filtro = {"grupo": "pernas", "nivel": "intermediario"}

    assert nomes(client.get(LISTA, filtro, **auth)) == ["Leg press"]


def test_filtro_que_nao_existe_e_recusado(client, auth, aluno_basico, exercicios):
    assert client.get(LISTA, {"grupo": "asa"}, **auth).status_code == 422


def test_so_mostra_exercicio_com_video_pronto(client, auth, aluno_basico):
    criar_exercicio("Ainda convertendo", GrupoMuscular.PEITO, status=Video.Status.PROCESSANDO)
    Exercicio.objects.create(nome="Sem vídeo", grupo_muscular=GrupoMuscular.PEITO)

    assert nomes(client.get(LISTA, **auth)) == []


def test_dois_videos_nao_repetem_o_exercicio(client, auth, aluno_basico, exercicios):
    Video.objects.create(
        exercicio=exercicios[0], titulo="Outro", bunny_video_id="x", status=Video.Status.PRONTO
    )

    assert nomes(client.get(LISTA, {"busca": "agachamento"}, **auth)) == ["Agachamento livre"]


def test_numero_de_consultas_nao_cresce_com_a_lista(
    client, auth, aluno_basico, exercicios, django_assert_max_num_queries
):
    for numero in range(10):
        criar_exercicio(f"Exercício {numero}", GrupoMuscular.COSTAS)

    with django_assert_max_num_queries(6):
        client.get(LISTA, **auth)


def test_filtros_so_oferecem_grupos_que_tem_video(client, auth, aluno_basico, exercicios):
    Exercicio.objects.create(nome="Sem vídeo", grupo_muscular=GrupoMuscular.PEITO)

    dados = client.get(FILTROS, **auth).json()

    assert dados["grupos"] == [
        {"valor": "triceps", "nome": "Tríceps"},
        {"valor": "pernas", "nome": "Pernas"},
    ]
    assert [nivel["nome"] for nivel in dados["niveis"]] == [
        "Iniciante",
        "Intermediário",
        "Avançado",
    ]


# Página do exercício


def test_pagina_do_exercicio_traz_os_videos_prontos(client, auth, aluno_basico, exercicios):
    exercicio = exercicios[0]
    Video.objects.create(exercicio=exercicio, titulo="Convertendo", bunny_video_id="y")

    dados = client.get(f"{LISTA}/{exercicio.pk}", **auth).json()

    assert dados["nome"] == "Agachamento livre"
    assert dados["videos"] == [
        {
            "id": exercicio.videos.first().pk,
            "titulo": "Agachamento livre: postura",
            "duracao": 95,
            "erros_comuns": "Joelho para dentro.",
            "proporcao": pytest.approx(16 / 9),
        }
    ]


def test_o_id_do_bunny_nunca_sai_na_api(client, auth, aluno_basico, exercicios):
    # Com o ID, alguém tentaria montar o link do vídeo sem passar por pode_acessar.
    lista = client.get(LISTA, **auth).content
    pagina = client.get(f"{LISTA}/{exercicios[0].pk}", **auth).content

    assert b"vid-" not in lista + pagina


def test_exercicio_inexistente(client, auth, aluno_basico):
    assert client.get(f"{LISTA}/9999", **auth).status_code == 404


def test_busca_com_caractere_nulo_e_recusada_sem_derrubar(client, aluno_basico, auth):
    """O Postgres não aceita o caractere nulo: sem a checagem, viraria erro 500."""
    resposta = client.get(LISTA, {"busca": "leg\x00"}, **auth)

    assert resposta.status_code == 422
