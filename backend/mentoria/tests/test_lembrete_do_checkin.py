"""E-mail de domingo para quem ainda não fez o check-in da semana."""

from datetime import date

import pytest

from mentoria import checkin, lembretes

pytestmark = pytest.mark.django_db

RESPOSTAS = {"treinos_feitos": 3, "disposicao": 4, "dor": "", "comentario": ""}


@pytest.fixture(autouse=True)
def domingo(monkeypatch):
    monkeypatch.setattr(checkin.timezone, "localdate", lambda: date(2026, 12, 27))


def test_lembra_quem_ainda_nao_respondeu(aluno_premium, mailoutbox):
    assert lembretes.lembrar_do_checkin() == 1
    (mensagem,) = mailoutbox
    assert mensagem.to == [aluno_premium.email]
    assert "check-in" in mensagem.subject


def test_nao_lembra_quem_ja_respondeu(aluno_premium, mailoutbox):
    checkin.responder(aluno_premium, **RESPOSTAS)
    assert lembretes.lembrar_do_checkin() == 0


def test_nao_lembra_quem_nao_tem_o_chat_nem_a_instrutora(aluno_basico, instrutora, mailoutbox):
    assert lembretes.lembrar_do_checkin() == 0


def test_falha_no_envio_nao_derruba_a_tarefa_nem_expoe_o_email(aluno_premium, monkeypatch, caplog):
    def falhar(aluno, *_):
        raise OSError(f"recusado: {aluno.email}")

    monkeypatch.setattr(lembretes, "enviar_email", falhar)

    assert lembretes.lembrar_do_checkin() == 0
    assert "OSError" in caplog.text
    assert aluno_premium.email not in caplog.text
