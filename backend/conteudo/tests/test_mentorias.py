"""Mentorias ao vivo pela API: agenda, inscrição e quem recebe o link da sala."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from cobranca.models import Assinatura
from conteudo.models import Inscricao, Mentoria

pytestmark = pytest.mark.django_db

AGENDA = "/api/mentorias"
LINK = "https://meet.google.com/abc-defg-hij"


def marcar(titulo="Postura no agachamento", **quando) -> Mentoria:
    """`marcar(hours=2)` = começa daqui a 2 horas; `marcar(minutes=-10)` = começou há 10 min."""
    return Mentoria.objects.create(
        titulo=titulo, inicio=timezone.now() + timedelta(**quando), link_ou_sala=LINK
    )


def inscricao_de(mentoria):
    return f"{AGENDA}/{mentoria.pk}/inscricao"


def proximas(client, auth):
    return client.get(AGENDA, **auth).json()["proximas"]


# Quem entra


def test_sem_login(client):
    mentoria = marcar(hours=2)
    assert client.get(AGENDA).status_code == 401
    assert client.post(inscricao_de(mentoria)).status_code == 401
    assert client.post(f"{AGENDA}/{mentoria.pk}/entrar").status_code == 401


def test_plano_basico_recebe_o_motivo(client, aluno_basico, auth):
    mentoria = marcar(hours=2)
    respostas = [
        client.get(AGENDA, **auth),
        client.post(inscricao_de(mentoria), **auth),
        client.delete(inscricao_de(mentoria), **auth),
        client.post(f"{AGENDA}/{mentoria.pk}/entrar", **auth),
    ]
    for resposta in respostas:
        assert resposta.status_code == 403
        assert resposta.json()["detail"] == "Seu plano não inclui as mentorias ao vivo."
    assert not Inscricao.objects.exists()


# Agenda


def test_agenda_mostra_as_proximas_da_mais_perto_para_a_mais_longe(client, aluno_premium, auth):
    marcar("Mês que vem", days=30)
    marcar("Amanhã", days=1)
    marcar("Acontecendo agora", minutes=-10)
    marcar("Já acabou", hours=-3)

    assert [m["titulo"] for m in proximas(client, auth)] == [
        "Acontecendo agora",
        "Amanhã",
        "Mês que vem",
    ]


def test_gravacoes_so_das_que_ja_acabaram_e_da_mais_nova_para_a_mais_antiga(
    client, aluno_premium, auth
):
    for titulo, dias in (("Antiga", -20), ("Recente", -2), ("Sem gravação", -1), ("Futura", 5)):
        mentoria = marcar(titulo, days=dias)
        if titulo != "Sem gravação":
            mentoria.gravacao = f"https://drive.google.com/{dias}"
            mentoria.save()

    gravacoes = client.get(AGENDA, **auth).json()["gravacoes"]

    assert [g["titulo"] for g in gravacoes] == ["Recente", "Antiga"]
    assert gravacoes[0]["gravacao"] == "https://drive.google.com/-2"


def test_horario_sai_no_fuso_do_brasil(client, aluno_premium, auth):
    marcar(days=1)
    assert proximas(client, auth)[0]["inicio"].endswith("-03:00")


# Inscrição


def test_inscrever_e_desistir(client, aluno_premium, auth):
    mentoria = marcar(days=2)

    assert client.post(inscricao_de(mentoria), **auth).status_code == 204
    assert proximas(client, auth)[0]["inscrito"] is True

    assert client.delete(inscricao_de(mentoria), **auth).status_code == 204
    assert proximas(client, auth)[0]["inscrito"] is False


def test_tocar_duas_vezes_em_participar_nao_repete(client, aluno_premium, auth):
    mentoria = marcar(days=2)
    for _ in range(2):
        assert client.post(inscricao_de(mentoria), **auth).status_code == 204
    assert Inscricao.objects.count() == 1


def test_inscricao_de_colega_nao_conta_como_minha(client, aluno_premium, auth, instrutora):
    Inscricao.objects.create(mentoria=marcar(days=2), aluno=instrutora)
    assert proximas(client, auth)[0]["inscrito"] is False


def test_nao_da_para_se_inscrever_no_que_acabou_ou_nao_existe(client, aluno_premium, auth):
    assert client.post(inscricao_de(marcar(hours=-3)), **auth).status_code == 409
    assert client.post(f"{AGENDA}/999/inscricao", **auth).status_code == 404


def test_depois_que_comecou_nao_da_para_desistir(client, aluno_premium, auth):
    """Senão, sair da lista apagaria também o registro de que a pessoa compareceu."""
    mentoria = marcar(minutes=-5)
    Inscricao.objects.create(mentoria=mentoria, aluno=aluno_premium, presenca=True)

    assert client.delete(inscricao_de(mentoria), **auth).status_code == 409
    assert Inscricao.objects.get().presenca is True


# O link da sala


@pytest.mark.parametrize(
    ("comeca_em", "tem_link"),
    [(20, False), (14, True), (-30, True)],
)
def test_link_so_aparece_perto_da_hora(client, aluno_premium, auth, comeca_em, tem_link):
    Inscricao.objects.create(mentoria=marcar(minutes=comeca_em), aluno=aluno_premium)
    assert proximas(client, auth)[0]["link"] == (LINK if tem_link else None)


def test_quem_nao_se_inscreveu_nao_recebe_o_link(client, aluno_premium, auth):
    marcar(minutes=5)
    resposta = client.get(AGENDA, **auth)
    assert resposta.json()["proximas"][0]["link"] is None
    assert LINK not in resposta.text


def test_entrar_marca_a_presenca(client, aluno_premium, auth):
    mentoria = marcar(minutes=5)
    client.post(inscricao_de(mentoria), **auth)

    assert client.post(f"{AGENDA}/{mentoria.pk}/entrar", **auth).status_code == 204
    assert Inscricao.objects.get().presenca is True


def test_entrar_fora_de_hora_ou_sem_inscricao_nao_marca(client, aluno_premium, auth):
    longe = marcar(hours=5)
    client.post(inscricao_de(longe), **auth)
    sem_inscricao = marcar(minutes=5)

    for mentoria in (longe, sem_inscricao):
        assert client.post(f"{AGENDA}/{mentoria.pk}/entrar", **auth).status_code == 409
    assert not Inscricao.objects.filter(presenca=True).exists()


def test_cancelou_a_assinatura_perde_a_agenda_e_o_link(client, aluno_premium, auth):
    Inscricao.objects.create(mentoria=marcar(minutes=5), aluno=aluno_premium)
    aluno_premium.assinaturas.update(status=Assinatura.Status.CANCELADA)

    resposta = client.get(AGENDA, **auth)

    assert resposta.status_code == 403
    assert LINK not in resposta.text


# Painel


@pytest.mark.parametrize("link", ["javascript:alert(1)", "http://meet.google.com/a", "sala-1"])
def test_link_estranho_nao_passa_no_painel(link):
    """O app abre este link no celular do aluno: só endereço https."""
    mentoria = Mentoria(titulo="X", inicio=timezone.now(), link_ou_sala=link)
    with pytest.raises(ValidationError) as erro:
        mentoria.full_clean()
    assert set(erro.value.message_dict) == {"link_ou_sala"}


def test_painel_mostra_quantos_se_inscreveram(client, instrutora, aluno):
    instrutora.is_superuser = True
    instrutora.save()
    Inscricao.objects.create(mentoria=marcar(days=1), aluno=aluno)
    client.force_login(instrutora)

    resposta = client.get("/admin/conteudo/mentoria/")

    assert resposta.status_code == 200
    assert '<td class="field-inscritos">1</td>' in resposta.text


def test_painel_cria_uma_mentoria(client, instrutora):
    instrutora.is_superuser = True
    instrutora.save()
    client.force_login(instrutora)
    formulario = {
        "titulo": "Mobilidade",
        "inicio_0": "10/01/2027",
        "inicio_1": "19:00",
        "duracao_minutos": "45",
        "link_ou_sala": LINK,
        "gravacao": "",
        "inscricoes-TOTAL_FORMS": "0",
        "inscricoes-INITIAL_FORMS": "0",
    }

    resposta = client.post("/admin/conteudo/mentoria/add/", formulario)

    assert resposta.status_code == 302
    criada = Mentoria.objects.get()
    assert (criada.duracao_minutos, timezone.localtime(criada.inicio).hour) == (45, 19)
