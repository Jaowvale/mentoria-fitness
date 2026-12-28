"""Testes da API de contas.

Como ler um teste (padrão "prepara, age, confere"):

    def test_login_com_senha_errada_e_recusado(client, aluno):   # prepara
        resposta = client.post(LOGIN, {...})                      # age
        assert resposta.status_code == 401                        # confere

- O nome da função já diz o que está sendo garantido.
- `client` e `aluno` são *fixtures*: o pytest cria antes do teste e entrega
  pronto. `client` (do pytest-django) faz requisições como se fosse o app;
  `aluno` e `auth` estão em backend/conftest.py.
- `assert` = "isto precisa ser verdade". Se não for, o teste fica vermelho.
- Cada teste roda num banco de teste separado, que é zerado no fim:
  um teste nunca enxerga os dados do outro nem os seus dados reais.

Rodar só este arquivo:  python -m pytest contas/tests/test_api.py -v
"""

import pytest
from django.db import IntegrityError

from conftest import SENHA_PADRAO
from contas.models import Aluno, Token

# Libera o acesso ao banco de teste para todos os testes do arquivo.
pytestmark = pytest.mark.django_db

CADASTRO = "/api/contas/cadastro"
LOGIN = "/api/contas/login"
EU = "/api/contas/eu"
SAIR = "/api/contas/sair"


def dados_cadastro(**extra):
    dados = {
        "nome": "Carla Lima",
        "email": "carla@exemplo.com",
        "senha": SENHA_PADRAO,
        "telefone": "11999990000",
        "aceita_termos": True,
    }
    return {**dados, **extra}


# Cadastro


def test_cadastro_cria_aluno_e_devolve_token(client):
    resposta = client.post(CADASTRO, dados_cadastro(), content_type="application/json")

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["aluno"]["email"] == "carla@exemplo.com"
    assert Token.objects.aluno_do_token(corpo["token"]).nome == "Carla Lima"


def test_cadastro_registra_aceite_dos_termos(client):
    client.post(CADASTRO, dados_cadastro(), content_type="application/json")

    assert Aluno.objects.get(email="carla@exemplo.com").aceitou_termos_em is not None


def test_cadastro_sem_aceitar_termos_e_recusado(client):
    resposta = client.post(
        CADASTRO, dados_cadastro(aceita_termos=False), content_type="application/json"
    )

    assert resposta.status_code == 400
    assert not Aluno.objects.exists()


def test_cadastro_com_email_repetido_e_recusado(client, aluno):
    resposta = client.post(
        CADASTRO, dados_cadastro(email="ANA@exemplo.com"), content_type="application/json"
    )

    assert resposta.status_code == 409


def test_cadastro_com_senha_fraca_e_recusado(client):
    resposta = client.post(CADASTRO, dados_cadastro(senha="123"), content_type="application/json")

    assert resposta.status_code == 400
    assert not Aluno.objects.exists()


def test_cadastro_com_email_invalido_e_recusado(client):
    resposta = client.post(
        CADASTRO, dados_cadastro(email="nao-e-email"), content_type="application/json"
    )

    assert resposta.status_code == 422


# Login


def test_login_com_senha_certa_devolve_token(client, aluno):
    resposta = client.post(
        LOGIN, {"email": "ana@exemplo.com", "senha": SENHA_PADRAO}, content_type="application/json"
    )

    assert resposta.status_code == 200
    assert Token.objects.aluno_do_token(resposta.json()["token"]) == aluno


def test_login_ignora_maiusculas_no_email(client, aluno):
    resposta = client.post(
        LOGIN, {"email": "Ana@Exemplo.com", "senha": SENHA_PADRAO}, content_type="application/json"
    )

    assert resposta.status_code == 200


def test_login_com_senha_errada_e_recusado(client, aluno):
    resposta = client.post(
        LOGIN, {"email": "ana@exemplo.com", "senha": "errada"}, content_type="application/json"
    )

    assert resposta.status_code == 401
    assert resposta.json()["detail"] == "E-mail ou senha incorretos."


def test_login_de_email_inexistente_da_a_mesma_mensagem(client):
    resposta = client.post(
        LOGIN, {"email": "ninguem@exemplo.com", "senha": "x"}, content_type="application/json"
    )

    assert resposta.status_code == 401
    assert resposta.json()["detail"] == "E-mail ou senha incorretos."


def test_login_tem_limite_de_tentativas(client, aluno):
    errado = {"email": "ana@exemplo.com", "senha": "errada"}
    for _ in range(10):
        client.post(LOGIN, errado, content_type="application/json")

    resposta = client.post(LOGIN, errado, content_type="application/json")

    assert resposta.status_code == 429


def test_dois_cadastros_ao_mesmo_tempo_com_o_mesmo_email(client, db, monkeypatch):
    """O segundo passa pela checagem e só o banco percebe. Sem tratar, viraria erro 500
    e o e-mail iria para o log, dentro da mensagem do Postgres."""

    def banco_recusa(**_):
        raise IntegrityError("Key (lower(email))=(bia@exemplo.com) already exists.")

    monkeypatch.setattr(Aluno.objects, "create_user", banco_recusa)
    dados = {
        "nome": "Bia Lima",
        "email": "bia@exemplo.com",
        "senha": SENHA_PADRAO,
        "aceita_termos": True,
    }

    resposta = client.post("/api/contas/cadastro", dados, content_type="application/json")

    assert resposta.status_code == 409


# Dados do aluno logado


def test_eu_devolve_dados_do_aluno(client, aluno, auth):
    resposta = client.get(EU, **auth)

    assert resposta.status_code == 200
    assert resposta.json() == {
        "id": aluno.id,
        "nome": "Ana Souza",
        "email": "ana@exemplo.com",
        "telefone": "",
        "instrutora": False,
    }


def test_eu_sem_token_e_recusado(client):
    assert client.get(EU).status_code == 401


def test_eu_com_token_invalido_e_recusado(client):
    assert client.get(EU, HTTP_AUTHORIZATION="Bearer inventado").status_code == 401


# Sair e apagar conta


def test_sair_invalida_o_token(client, token, auth):
    resposta = client.post(SAIR, **auth)

    assert resposta.status_code == 204
    assert Token.objects.aluno_do_token(token) is None


def test_apagar_conta_remove_aluno(client, aluno, auth):
    resposta = client.delete(EU, {"senha": SENHA_PADRAO}, content_type="application/json", **auth)

    assert resposta.status_code == 204
    assert not Aluno.objects.filter(pk=aluno.pk).exists()


def test_apagar_conta_cancela_assinatura_no_asaas(
    client, aluno, auth, plano_basico, criar_assinatura, asaas_falso
):
    criar_assinatura(plano_basico, asaas_id="sub_123")

    resposta = client.delete(EU, {"senha": SENHA_PADRAO}, content_type="application/json", **auth)

    assert resposta.status_code == 204
    assert asaas_falso.chamadas_de("DELETE", "/subscriptions/sub_123")


def test_nao_apaga_conta_se_o_asaas_nao_cancelar(
    client, aluno, auth, plano_basico, criar_assinatura, asaas_falso
):
    # Sem cancelar no Asaas, o aluno continuaria sendo cobrado sem ter conta.
    criar_assinatura(plano_basico)
    asaas_falso.falhar = True

    resposta = client.delete(EU, {"senha": SENHA_PADRAO}, content_type="application/json", **auth)

    assert resposta.status_code == 502
    assert Aluno.objects.filter(pk=aluno.pk).exists()


def test_apagar_conta_exige_senha_certa(client, aluno, auth):
    resposta = client.delete(EU, {"senha": "errada"}, content_type="application/json", **auth)

    assert resposta.status_code == 401
    assert Aluno.objects.filter(pk=aluno.pk).exists()


# Entradas estranhas e sessão vencida


@pytest.mark.parametrize("campo", ["nome", "telefone"])
def test_cadastro_com_caractere_nulo_e_recusado(client, db, campo):
    """O Postgres não aceita o caractere nulo: sem a checagem, viraria erro 500."""
    dados = {
        "nome": "Bia Lima",
        "email": "bia@exemplo.com",
        "senha": "Treino#Forte2026",
        "telefone": "",
        "aceita_termos": True,
    }
    estranho = {**dados, campo: "abc\x00"}

    resposta = client.post("/api/contas/cadastro", estranho, content_type="application/json")

    assert resposta.status_code == 422


def test_sessao_vencida_responde_em_portugues(client, db):
    """O app mostra este texto direto para o aluno."""
    resposta = client.get(EU, HTTP_AUTHORIZATION="Bearer inventado")

    assert resposta.status_code == 401
    assert resposta.json() == {"detail": "Sua sessão expirou. Entre de novo."}
