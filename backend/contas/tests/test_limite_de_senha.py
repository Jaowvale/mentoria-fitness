"""Limite de tentativas de senha: por e-mail e por endereço de rede, no app e no painel."""

import pytest
from django.urls import reverse

from conftest import SENHA_PADRAO
from contas.models import Aluno

pytestmark = pytest.mark.django_db

LOGIN = "/api/contas/login"
EU = "/api/contas/eu"
PAINEL = reverse("admin:login")
EMAIL = "ana@exemplo.com"


def entrar(client, email=EMAIL, senha="errada", **extra):
    dados = {"email": email, "senha": senha}
    return client.post(LOGIN, dados, content_type="application/json", **extra)


def entrar_no_painel(client, email, senha="errada", **extra):
    return client.post(PAINEL, {"username": email, "password": senha}, **extra)


@pytest.fixture
def dona(db):
    return Aluno.objects.create_superuser(
        email="dona@exemplo.com", password=SENHA_PADRAO, nome="Dona"
    )


# App


def test_trocar_de_endereco_de_rede_nao_fura_o_limite(client, aluno):
    """Quem usa vários computadores continua preso ao limite do e-mail."""
    codigos = [entrar(client, REMOTE_ADDR=f"203.0.113.{i}").status_code for i in range(12)]

    assert codigos == [401] * 10 + [429] * 2


def test_bloqueado_nao_entra_nem_com_a_senha_certa(client, aluno):
    """Se entrasse, o bloqueio não atrapalharia quem está adivinhando."""
    for _ in range(10):
        entrar(client)

    resposta = entrar(client, senha=SENHA_PADRAO)

    assert resposta.status_code == 429
    assert "Muitas tentativas" in resposta.json()["detail"]


def test_maiusculas_no_email_contam_como_o_mesmo_email(client, aluno):
    for _ in range(10):
        entrar(client)

    assert entrar(client, email="ANA@Exemplo.com").status_code == 429


def test_entrar_com_a_senha_certa_zera_a_contagem(client, aluno):
    for _ in range(9):
        entrar(client)
    entrar(client, senha=SENHA_PADRAO)

    assert [entrar(client).status_code for _ in range(9)] == [401] * 9


def test_bloqueio_de_um_aluno_nao_atinge_o_outro(client, aluno):
    """Todos os alunos chegam pelo mesmo endereço: o do servidor do app."""
    Aluno.objects.create_user(email="bia@exemplo.com", password=SENHA_PADRAO, nome="Bia Lima")
    for _ in range(11):
        entrar(client)

    assert entrar(client, email="bia@exemplo.com", senha=SENHA_PADRAO).status_code == 200


def test_bloqueio_acaba_depois_de_quinze_minutos(client, aluno, monkeypatch):
    agora = 1_800_000_000
    monkeypatch.setattr("contas.tentativas.time.time", lambda: agora)
    for _ in range(11):
        entrar(client)
    monkeypatch.setattr("contas.tentativas.time.time", lambda: agora + 15 * 60)

    assert entrar(client, senha=SENHA_PADRAO).status_code == 200


def test_cabecalho_inventado_nao_fura_o_limite_por_endereco(client):
    """X-Forwarded-For é um texto que qualquer um escreve; sem proxy, é ignorado."""
    codigos = [
        entrar(client, f"pessoa{i}@exemplo.com", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}").status_code
        for i in range(31)
    ]

    assert codigos == [401] * 30 + [429]


def test_atras_do_nosso_proxy_vale_o_endereco_que_ele_anotou(client, settings):
    """O proxy escreve no fim da lista; o que vem antes pode ser invenção."""
    settings.NINJA_NUM_PROXIES = 1
    codigos = [
        entrar(
            client, f"pessoa{i}@exemplo.com", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}, 203.0.113.9"
        ).status_code
        for i in range(31)
    ]

    assert codigos == [401] * 30 + [429]
    assert entrar(client, "x@exemplo.com", HTTP_X_FORWARDED_FOR="203.0.113.10").status_code == 401


def test_apagar_conta_tambem_limita_a_senha(client, aluno, auth):
    def tentar(senha):
        return client.delete(EU, {"senha": senha}, content_type="application/json", **auth)

    assert [tentar("errada").status_code for _ in range(11)] == [401] * 10 + [429]
    assert tentar(SENHA_PADRAO).status_code == 429
    assert Aluno.objects.filter(pk=aluno.pk).exists()


def test_contagem_que_some_no_meio_nao_vira_erro(client, aluno, monkeypatch):
    """Outro login certo pode zerar a contagem entre o "criar" e o "somar"."""

    class CacheSemContagem:
        def add(self, *_):
            return True

        def incr(self, chave):
            raise ValueError(chave)

        def delete(self, _):
            return False

    monkeypatch.setattr("contas.tentativas.cache", CacheSemContagem())

    assert entrar(client, senha=SENHA_PADRAO).status_code == 200


# Painel


def test_painel_entra_com_a_senha_certa(client, dona):
    assert entrar_no_painel(client, dona.email, SENHA_PADRAO).status_code == 302


def test_painel_bloqueia_depois_de_dez_erros(client, dona):
    for i in range(10):
        entrar_no_painel(client, dona.email, REMOTE_ADDR=f"203.0.113.{i}")

    resposta = entrar_no_painel(client, dona.email, SENHA_PADRAO)

    assert resposta.status_code == 200  # continua na tela de login
    assert "Muitas tentativas" in resposta.content.decode()


def test_mandar_sem_senha_nao_zera_a_contagem_do_painel(client, dona):
    for _ in range(10):
        entrar_no_painel(client, dona.email)
    entrar_no_painel(client, dona.email, senha="")

    assert entrar_no_painel(client, dona.email, SENHA_PADRAO).status_code == 200


def test_painel_tem_limite_por_endereco(client, dona):
    for i in range(30):
        entrar_no_painel(client, f"pessoa{i}@exemplo.com")

    resposta = entrar_no_painel(client, dona.email, SENHA_PADRAO)

    assert "Muitas tentativas" in resposta.content.decode()


def test_app_e_painel_dividem_a_mesma_contagem(client, dona):
    for _ in range(5):
        entrar(client, dona.email)
        entrar_no_painel(client, dona.email)

    assert entrar(client, dona.email).status_code == 429
