"""Lembretes por e-mail das mentorias: na véspera e uma hora antes."""

from datetime import timedelta
from smtplib import SMTPServerDisconnected

import pytest
from django.utils import timezone

from cobranca.models import Assinatura
from contas.models import Aluno
from conteudo import lembretes, mentorias
from conteudo.models import Inscricao, Mentoria

pytestmark = pytest.mark.django_db

LINK = "https://meet.google.com/abc-defg-hij"


def inscrever(aluno, **quando) -> Mentoria:
    """Inscrição feita com antecedência: nenhum lembrete saiu ainda."""
    mentoria = Mentoria.objects.create(
        titulo="Postura no agachamento",
        inicio=timezone.now() + timedelta(**quando),
        link_ou_sala=LINK,
    )
    Inscricao.objects.create(aluno=aluno, mentoria=mentoria)
    return mentoria


def remarcar(mentoria, **quando):
    mentoria.inicio = timezone.now() + timedelta(**quando)
    mentoria.save()


@pytest.mark.parametrize(
    ("falta", "enviados"),
    [
        ({"hours": 30}, 0),  # ainda é cedo
        ({"hours": 23}, 1),  # véspera
        ({"minutes": 50}, 1),  # uma hora antes
        ({"minutes": -5}, 0),  # já começou
    ],
)
def test_quando_o_lembrete_sai(aluno_premium, mailoutbox, falta, enviados):
    inscrever(aluno_premium, **falta)
    assert lembretes.enviar_pendentes() == enviados
    assert len(mailoutbox) == enviados


def test_cada_lembrete_sai_uma_vez_so(aluno_premium, mailoutbox):
    inscrever(aluno_premium, hours=23)
    for _ in range(3):
        lembretes.enviar_pendentes()
    assert len(mailoutbox) == 1

    # O tempo passa e chega a última hora: sai o segundo, também uma vez só.
    quase_na_hora = timezone.now() + timedelta(hours=22, minutes=30)
    for _ in range(3):
        lembretes.enviar_pendentes(agora=quase_na_hora)
    assert len(mailoutbox) == 2


def test_o_email_tem_o_necessario_e_nao_leva_o_link(aluno_premium, mailoutbox, settings):
    """O link fica só no app, que confere o plano na hora de entrar."""
    settings.APP_URL = "https://app.exemplo.test"
    mentoria = inscrever(aluno_premium, hours=23)

    lembretes.enviar_pendentes()

    (mensagem,) = mailoutbox
    assert mensagem.to == [aluno_premium.email]
    assert "Postura no agachamento" in mensagem.subject
    assert f"{timezone.localtime(mentoria.inicio):%H:%M}" in mensagem.body
    assert "Ana" in mensagem.body
    assert "https://app.exemplo.test" in mensagem.body
    assert "meet.google.com" not in mensagem.body


def test_cada_aluno_recebe_o_seu_sem_ver_os_outros(aluno_premium, plano_premium, mailoutbox):
    mentoria = inscrever(aluno_premium, hours=23)
    beto = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto")
    Assinatura.objects.create(aluno=beto, plano=plano_premium, status="ativa", asaas_id="sub_b")
    Inscricao.objects.create(aluno=beto, mentoria=mentoria)

    lembretes.enviar_pendentes()

    assert sorted(m.to for m in mailoutbox) == [["ana@exemplo.com"], ["beto@exemplo.com"]]


def test_mudou_o_horario_avisa_de_novo(aluno_premium, mailoutbox):
    mentoria = inscrever(aluno_premium, hours=23)
    lembretes.enviar_pendentes()

    remarcar(mentoria, hours=20)
    lembretes.enviar_pendentes()

    assert len(mailoutbox) == 2


@pytest.mark.parametrize("falta", [{"hours": 20}, {"minutes": 40}])
def test_quem_acabou_de_se_inscrever_nao_recebe_lembrete_na_hora(aluno_premium, mailoutbox, falta):
    mentoria = Mentoria.objects.create(
        titulo="X", inicio=timezone.now() + timedelta(**falta), link_ou_sala=LINK
    )
    mentorias.inscrever(aluno_premium, mentoria)

    lembretes.enviar_pendentes()

    assert mailoutbox == []


def test_inscrito_de_ultima_hora_na_vespera_ainda_recebe_o_de_uma_hora(aluno_premium):
    mentoria = Mentoria.objects.create(
        titulo="X", inicio=timezone.now() + timedelta(hours=20), link_ou_sala=LINK
    )
    mentorias.inscrever(aluno_premium, mentoria)

    inscricao = Inscricao.objects.get()
    assert inscricao.vespera_avisada == mentoria.inicio
    assert inscricao.uma_hora_avisada is None


def test_quem_perdeu_o_plano_ou_desativou_a_conta_nao_recebe(aluno_premium, mailoutbox):
    inscrever(aluno_premium, hours=23)
    aluno_premium.assinaturas.update(status=Assinatura.Status.CANCELADA)
    assert lembretes.enviar_pendentes() == 0

    aluno_premium.assinaturas.update(status=Assinatura.Status.ATIVA)
    Aluno.objects.update(is_active=False)
    assert lembretes.enviar_pendentes() == 0
    assert mailoutbox == []


def test_falha_num_email_nao_impede_os_outros_e_tenta_de_novo(
    aluno_premium, plano_premium, mailoutbox, monkeypatch, caplog
):
    mentoria = inscrever(aluno_premium, hours=23)
    beto = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto")
    Assinatura.objects.create(aluno=beto, plano=plano_premium, status="ativa", asaas_id="sub_b")
    Inscricao.objects.create(aluno=beto, mentoria=mentoria)
    enviar_de_verdade = lembretes.enviar_email

    def falha_para_ana(aluno, *resto):
        if aluno == aluno_premium:
            raise SMTPServerDisconnected(f"caiu ao enviar para {aluno.email}")
        enviar_de_verdade(aluno, *resto)

    monkeypatch.setattr(lembretes, "enviar_email", falha_para_ana)
    assert lembretes.enviar_pendentes() == 1
    assert [m.to for m in mailoutbox] == [["beto@exemplo.com"]]
    assert "SMTPServerDisconnected" in caplog.text
    assert "ana@exemplo.com" not in caplog.text  # LGPD: e-mail não vai para o log

    monkeypatch.setattr(lembretes, "enviar_email", enviar_de_verdade)
    assert lembretes.enviar_pendentes() == 1
    assert mailoutbox[-1].to == ["ana@exemplo.com"]
