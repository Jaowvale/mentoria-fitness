"""Meus treinos: a ficha do aluno e os treinos modelo, sem vazar ficha de outra pessoa."""

import pytest

from contas.models import Aluno
from conteudo.models import Exercicio, GrupoMuscular, ItemTreino, Treino, Video

pytestmark = pytest.mark.django_db

LISTA = "/api/conteudo/treinos"


@pytest.fixture
def agachamento():
    exercicio = Exercicio.objects.create(
        nome="Agachamento livre", grupo_muscular=GrupoMuscular.PERNAS
    )
    Video.objects.create(
        exercicio=exercicio, titulo="Postura", bunny_video_id="v1", status=Video.Status.PRONTO
    )
    return exercicio


@pytest.fixture
def leg_press():
    return Exercicio.objects.create(nome="Leg press", grupo_muscular=GrupoMuscular.PERNAS)


@pytest.fixture
def ficha(aluno, agachamento, leg_press):
    treino = Treino.objects.create(nome="Treino A", objetivo="Força", aluno=aluno)
    ItemTreino.objects.create(treino=treino, exercicio=leg_press, ordem=2, repeticoes="8-12")
    ItemTreino.objects.create(treino=treino, exercicio=agachamento, ordem=1, series=4)
    return treino


@pytest.fixture
def ficha_de_outra_pessoa(db):
    outra = Aluno.objects.create_user(email="bia@exemplo.com", password="x", nome="Bia")
    return Treino.objects.create(nome="Ficha da Bia", aluno=outra)


@pytest.mark.parametrize("rota", [LISTA, f"{LISTA}/1"])
def test_sem_login_nao_ve(client, rota):
    assert client.get(rota).status_code == 401


def test_sem_plano_nao_ve(client, auth, ficha):
    assert client.get(LISTA, **auth).status_code == 403
    assert client.get(f"{LISTA}/{ficha.pk}", **auth).status_code == 403


def test_lista_a_ficha_do_aluno_antes_dos_modelos(client, auth, aluno_basico, ficha):
    Treino.objects.create(nome="Aquecimento", objetivo="Antes de tudo")

    dados = client.get(LISTA, **auth).json()

    assert dados == [
        {
            "id": ficha.pk,
            "nome": "Treino A",
            "objetivo": "Força",
            "personalizado": True,
            "total_exercicios": 2,
        },
        {
            "id": Treino.objects.get(nome="Aquecimento").pk,
            "nome": "Aquecimento",
            "objetivo": "Antes de tudo",
            "personalizado": False,
            "total_exercicios": 0,
        },
    ]


def test_ficha_de_outra_pessoa_nao_aparece(client, auth, aluno_basico, ficha_de_outra_pessoa):
    assert client.get(LISTA, **auth).json() == []


def test_ficha_de_outra_pessoa_responde_como_se_nao_existisse(
    client, auth, aluno_basico, ficha_de_outra_pessoa
):
    # 404, e não 403: nem confirma que a ficha existe.
    assert client.get(f"{LISTA}/{ficha_de_outra_pessoa.pk}", **auth).status_code == 404


def test_abre_a_ficha_com_os_itens_em_ordem(client, auth, aluno_basico, ficha, agachamento):
    dados = client.get(f"{LISTA}/{ficha.pk}", **auth).json()

    assert dados["nome"] == "Treino A"
    assert [item["exercicio"] for item in dados["itens"]] == ["Agachamento livre", "Leg press"]
    assert dados["itens"][0] == {
        "exercicio_id": agachamento.pk,
        "exercicio": "Agachamento livre",
        "series": 4,
        "repeticoes": "10",
        "descanso": 60,
        "tem_video": True,
    }
    assert dados["itens"][1]["tem_video"] is False


def test_abre_treino_modelo(client, auth, aluno_basico):
    modelo = Treino.objects.create(nome="Aquecimento")

    assert client.get(f"{LISTA}/{modelo.pk}", **auth).json()["personalizado"] is False


def test_numero_de_consultas_nao_cresce_com_a_ficha(
    client, auth, aluno_basico, ficha, agachamento, django_assert_max_num_queries
):
    for ordem in range(3, 13):
        ItemTreino.objects.create(treino=ficha, exercicio=agachamento, ordem=ordem)

    with django_assert_max_num_queries(6):
        client.get(f"{LISTA}/{ficha.pk}", **auth)
