"""Check-in semanal: uma resposta por semana, que chega à instrutora pelo chat."""

from datetime import date

import pytest

from cobranca.models import Assinatura
from contas.models import Aluno, Token
from mentoria import checkin, servicos
from mentoria.models import CheckIn, Conversa, MensagemPrivada

pytestmark = pytest.mark.django_db

ROTA = "/api/mentoria/checkin"
SEGUNDA = date(2026, 12, 21)
RESPOSTAS = {
    "treinos_feitos": 3,
    "disposicao": 4,
    "dor": " joelho direito ",
    "comentario": "Semana corrida",
}


@pytest.fixture(autouse=True)
def nesta_semana(monkeypatch):
    monkeypatch.setattr(checkin, "semana_atual", lambda: SEGUNDA)


def responder(client, auth, **mudancas):
    return client.post(ROTA, {**RESPOSTAS, **mudancas}, "application/json", **auth)


def historico(client, conversa_id, auth):
    return client.get(f"/api/mentoria/conversas/{conversa_id}/checkins", **auth)


# A semana


@pytest.mark.parametrize(
    ("hoje", "semana"),
    [
        (date(2026, 12, 25), date(2026, 12, 21)),  # sexta: abre o da semana que está acabando
        (date(2026, 12, 27), date(2026, 12, 21)),
        (date(2026, 12, 28), date(2026, 12, 21)),  # segunda: ainda dá para responder o da passada
        (date(2026, 12, 31), date(2026, 12, 21)),
        (date(2027, 1, 1), date(2026, 12, 28)),  # sexta de novo, atravessando o ano
    ],
)
def test_o_checkin_e_sobre_a_semana_que_esta_acabando(hoje, semana):
    """Na segunda, perguntar "quantos treinos você fez?" da semana nova não faria sentido."""
    assert checkin.semana_do_checkin(hoje) == semana


# Responder


def test_responder_o_checkin(client, aluno_premium, auth):
    resposta = responder(client, auth)

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert (corpo["semana"], corpo["treinos_feitos"], corpo["disposicao"]) == ("2026-12-21", 3, 4)
    assert (corpo["dor"], corpo["comentario"]) == ("joelho direito", "Semana corrida")


def test_a_instrutora_recebe_o_resumo_no_chat(client, aluno_premium, auth, auth_instrutora):
    responder(client, auth)

    (linha,) = client.get("/api/mentoria/conversas", **auth_instrutora).json()
    assert linha["nao_lidas"] == 1
    assert MensagemPrivada.objects.get().texto == (
        "📋 Check-in da semana (21/12 a 27/12)\n"
        "Treinos feitos: 3\n"
        "Disposição: 4 de 5\n"
        "Dor: joelho direito\n"
        "Semana corrida"
    )


def test_so_os_numeros_ja_bastam(client, aluno_premium, auth):
    resposta = client.post(ROTA, {"treinos_feitos": 0, "disposicao": 1}, "application/json", **auth)

    assert resposta.status_code == 201
    assert MensagemPrivada.objects.get().texto.endswith("Disposição: 1 de 5\nSem dor")


def test_so_um_por_semana(client, aluno_premium, auth, monkeypatch):
    responder(client, auth)

    repetido = responder(client, auth, treinos_feitos=7)

    assert repetido.status_code == 409
    assert repetido.json()["detail"] == "Você já fez o check-in desta semana."
    assert CheckIn.objects.get().treinos_feitos == 3
    assert MensagemPrivada.objects.count() == 1

    monkeypatch.setattr(checkin, "semana_atual", lambda: date(2026, 12, 28))
    assert responder(client, auth).status_code == 201


def test_se_o_chat_falhar_o_checkin_tambem_nao_fica(aluno_premium, monkeypatch):
    """Tudo ou nada: senão o aluno acharia que a instrutora recebeu."""

    def falhar(*_, **__):
        raise RuntimeError("banco caiu")

    monkeypatch.setattr(servicos, "enviar_mensagem", falhar)

    with pytest.raises(RuntimeError):
        checkin.responder(aluno_premium, treinos_feitos=3, disposicao=4, dor="", comentario="")

    assert not CheckIn.objects.exists()


@pytest.mark.parametrize(
    "mudanca",
    [
        {"treinos_feitos": -1},
        {"treinos_feitos": 8},
        {"disposicao": 0},
        {"disposicao": 6},
        {"disposicao": None},
        {"dor": "a" * 301},
        {"comentario": "a" * 1001},
        {"comentario": "a\x00b"},
    ],
)
def test_resposta_invalida(client, aluno_premium, auth, mudanca):
    assert responder(client, auth, **mudanca).status_code == 422
    assert not CheckIn.objects.exists()


# Ver


def test_o_app_sabe_se_ja_foi_feito(client, aluno_premium, auth):
    antes = client.get(ROTA, **auth).json()
    responder(client, auth)
    depois = client.get(ROTA, **auth).json()

    conversa = Conversa.objects.get(aluno=aluno_premium)
    assert antes == {"semana": "2026-12-21", "feito": False, "conversa_id": conversa.pk}
    assert depois["feito"] is True


def test_historico_do_mais_novo_para_o_mais_antigo(
    client, aluno_premium, auth, auth_instrutora, monkeypatch
):
    responder(client, auth)
    monkeypatch.setattr(checkin, "semana_atual", lambda: date(2026, 12, 28))
    responder(client, auth, treinos_feitos=5)
    conversa = Conversa.objects.get()

    do_aluno = historico(client, conversa.pk, auth)
    da_instrutora = historico(client, conversa.pk, auth_instrutora)

    assert [c["treinos_feitos"] for c in do_aluno.json()] == [5, 3]
    assert da_instrutora.json() == do_aluno.json()


def test_outro_aluno_nao_ve(client, aluno_premium, auth, plano_premium):
    responder(client, auth)
    beto = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto")
    Assinatura.objects.create(
        aluno=beto, plano=plano_premium, status=Assinatura.Status.ATIVA, asaas_id="sub_beto"
    )
    do_beto = {"HTTP_AUTHORIZATION": f"Bearer {Token.objects.emitir(beto)}"}

    assert historico(client, Conversa.objects.get().pk, do_beto).status_code == 404


def test_sem_login_sem_plano_e_instrutora(client, aluno_basico, auth, auth_instrutora):
    assert responder(client, {}).status_code == 401
    for quem in (auth, auth_instrutora):  # Básico não tem chat; a instrutora não responde
        assert client.get(ROTA, **quem).status_code == 403
        assert responder(client, quem).status_code == 403
    assert not CheckIn.objects.exists()


def test_apagar_a_conta_apaga_os_checkins(client, aluno_premium, auth):
    responder(client, auth)

    aluno_premium.delete()

    assert not CheckIn.objects.exists()


def test_painel_mostra_mas_nao_deixa_alterar(client, aluno_premium, auth, admin_client):
    responder(client, auth)
    pagina = f"/admin/mentoria/checkin/{CheckIn.objects.get().pk}/change/"

    assert "joelho direito" in admin_client.get(pagina).content.decode()
    assert admin_client.post(pagina, {"dor": "nada"}).status_code == 403
    assert admin_client.get("/admin/mentoria/checkin/add/").status_code == 403
