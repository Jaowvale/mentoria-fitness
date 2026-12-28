"""Esqueci minha senha: um código de 6 números chega por e-mail e vale por 15 minutos."""

import re

import pytest
from kombu.exceptions import OperationalError

from conftest import SENHA_PADRAO
from contas import codigos, tasks
from contas.models import Aluno, Token

pytestmark = pytest.mark.django_db

PEDIR = "/api/contas/senha/codigo"
TROCAR = "/api/contas/senha"
LOGIN = "/api/contas/login"
EMAIL = "ana@exemplo.com"
SENHA_NOVA = "Agachamento#2027"


@pytest.fixture(autouse=True)
def tarefa_na_hora(monkeypatch):
    """Sem fila nos testes: a tarefa roda ali mesmo."""
    monkeypatch.setattr(
        tasks.enviar_codigo_de_senha, "delay", lambda email: codigos.enviar_codigo(email)
    )


def mandar(client, rota, **dados):
    return client.post(rota, dados, content_type="application/json")


def pedir_codigo(client, mailoutbox, email=EMAIL) -> str:
    assert mandar(client, PEDIR, email=email).status_code == 202
    return re.search(r"\b\d{6}\b", mailoutbox[-1].body)[0]


def trocar(client, codigo, email=EMAIL, senha=SENHA_NOVA):
    return mandar(client, TROCAR, email=email, codigo=codigo, senha=senha)


def outro(codigo: str) -> str:
    """Um código errado com certeza."""
    return f"{(int(codigo) + 1) % 1_000_000:06d}"


# Pedir o código


def test_codigo_chega_no_email_do_aluno(client, aluno, mailoutbox):
    codigo = pedir_codigo(client, mailoutbox)

    assert mailoutbox[0].to == [EMAIL]
    assert len(codigo) == 6
    assert codigo not in mailoutbox[0].subject  # não aparece na tela bloqueada do celular


def test_email_sem_conta_recebe_a_mesma_resposta(client, aluno, mailoutbox):
    """Se a resposta mudasse, daria para descobrir quem é aluno."""
    com_conta = mandar(client, PEDIR, email=EMAIL)
    sem_conta = mandar(client, PEDIR, email="ninguem@exemplo.com")

    assert (com_conta.status_code, com_conta.json()) == (sem_conta.status_code, sem_conta.json())
    assert len(mailoutbox) == 1


def test_conta_desativada_nao_recebe_codigo(client, aluno, mailoutbox):
    Aluno.objects.update(is_active=False)

    assert mandar(client, PEDIR, email=EMAIL).status_code == 202
    assert mailoutbox == []


def test_no_maximo_tres_codigos_por_hora(client, aluno, mailoutbox):
    """Para ninguém encher a caixa de entrada de outra pessoa."""
    codigos_http = [mandar(client, PEDIR, email=EMAIL).status_code for _ in range(4)]

    assert codigos_http == [202] * 3 + [429]
    assert len(mailoutbox) == 3


def test_fila_fora_do_ar_avisa_o_aluno(client, aluno, monkeypatch):
    def sem_fila(_):
        raise OperationalError("sem Redis")

    monkeypatch.setattr(tasks.enviar_codigo_de_senha, "delay", sem_fila)

    assert mandar(client, PEDIR, email=EMAIL).status_code == 503


def test_falha_no_envio_nao_expoe_o_email_no_log(aluno, monkeypatch, caplog):
    def servidor_recusa(*_):
        raise OSError(f"recusado: {EMAIL}")

    monkeypatch.setattr("contas.codigos.enviar_email", servidor_recusa)

    codigos.enviar_codigo(EMAIL)

    assert "OSError" in caplog.text
    assert EMAIL not in caplog.text


# Trocar a senha


def test_codigo_certo_troca_a_senha_e_ja_entra(client, aluno, mailoutbox):
    antigo = Token.objects.emitir(aluno)
    codigo = pedir_codigo(client, mailoutbox)

    resposta = trocar(client, codigo)

    assert resposta.status_code == 200
    assert Token.objects.aluno_do_token(resposta.json()["token"]) == aluno
    assert Token.objects.aluno_do_token(antigo) is None  # os outros aparelhos saem
    assert mandar(client, LOGIN, email=EMAIL, senha=SENHA_NOVA).status_code == 200
    assert mandar(client, LOGIN, email=EMAIL, senha=SENHA_PADRAO).status_code == 401


def test_codigo_serve_uma_vez_so(client, aluno, mailoutbox):
    codigo = pedir_codigo(client, mailoutbox)
    trocar(client, codigo)

    assert trocar(client, codigo, senha="Outra#Senha2028").status_code == 400


def test_codigo_novo_cancela_o_anterior(client, aluno, mailoutbox, monkeypatch):
    sorteio = iter([111111, 222222])
    monkeypatch.setattr("contas.codigos.secrets.randbelow", lambda _: next(sorteio))
    primeiro = pedir_codigo(client, mailoutbox)
    pedir_codigo(client, mailoutbox)

    assert trocar(client, primeiro).status_code == 400


def test_codigo_vencido_nao_serve(client, aluno, mailoutbox, monkeypatch):
    monkeypatch.setattr("contas.codigos.VALIDADE_SEGUNDOS", 0)
    codigo = pedir_codigo(client, mailoutbox)

    assert trocar(client, codigo).status_code == 400


def test_codigo_de_um_aluno_nao_serve_para_outro(client, aluno, mailoutbox):
    Aluno.objects.create_user(email="bia@exemplo.com", password=SENHA_PADRAO, nome="Bia Lima")
    codigo = pedir_codigo(client, mailoutbox)

    assert trocar(client, codigo, email="bia@exemplo.com").status_code == 400


def test_erro_e_igual_com_e_sem_conta(client, aluno, mailoutbox):
    codigo = pedir_codigo(client, mailoutbox)
    errado = trocar(client, outro(codigo))
    sem_conta = trocar(client, "123456", email="ninguem@exemplo.com")

    assert (errado.status_code, errado.json()) == (sem_conta.status_code, sem_conta.json())


def test_cinco_erros_bloqueiam_ate_o_codigo_certo(client, aluno, mailoutbox):
    """São 1 milhão de códigos: com 5 chances, adivinhar é quase impossível."""
    codigo = pedir_codigo(client, mailoutbox)

    assert [trocar(client, outro(codigo)).status_code for _ in range(5)] == [400] * 5
    assert trocar(client, codigo).status_code == 429


def test_senha_fraca_nao_gasta_o_codigo_nem_as_tentativas(client, aluno, mailoutbox):
    codigo = pedir_codigo(client, mailoutbox)
    for _ in range(6):
        fraca = trocar(client, codigo, senha="12345678")
        assert fraca.status_code == 400
        assert isinstance(fraca.json()["detail"], list)

    assert trocar(client, codigo).status_code == 200


def test_quem_estava_bloqueado_por_errar_a_senha_volta_a_entrar(client, aluno, mailoutbox):
    for _ in range(11):
        mandar(client, LOGIN, email=EMAIL, senha="errada")
    trocar(client, pedir_codigo(client, mailoutbox))

    assert mandar(client, LOGIN, email=EMAIL, senha=SENHA_NOVA).status_code == 200


@pytest.mark.parametrize("codigo", ["12345", "abcdef", "1234567", ""])
def test_codigo_com_formato_errado(client, aluno, codigo):
    assert trocar(client, codigo).status_code == 422
