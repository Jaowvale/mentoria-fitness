from datetime import timedelta

import pytest
from django.utils import timezone

from contas.models import Aluno, Token

pytestmark = pytest.mark.django_db


def test_cria_aluno_com_email_como_login():
    aluno = Aluno.objects.create_user(email="Bia@Exemplo.COM", password="x", nome="Bia")

    assert aluno.email == "bia@exemplo.com"
    assert aluno.check_password("x")
    assert not aluno.is_staff


def test_email_obrigatorio():
    with pytest.raises(ValueError):
        Aluno.objects.create_user(email="", password="x", nome="Sem e-mail")


def test_superusuario_tem_acesso_ao_painel():
    admin = Aluno.objects.create_superuser(email="inst@exemplo.com", password="x", nome="Inst")

    assert admin.is_staff
    assert admin.is_superuser


def test_token_guarda_so_o_hash(aluno):
    chave = Token.objects.emitir(aluno)

    assert not Token.objects.filter(chave_hash=chave).exists()
    assert Token.objects.aluno_do_token(chave) == aluno


def test_token_expirado_nao_vale(aluno):
    chave = Token.objects.emitir(aluno)
    Token.objects.update(expira_em=timezone.now() - timedelta(seconds=1))

    assert Token.objects.aluno_do_token(chave) is None


def test_token_de_aluno_inativo_nao_vale(aluno):
    chave = Token.objects.emitir(aluno)
    Aluno.objects.filter(pk=aluno.pk).update(is_active=False)

    assert Token.objects.aluno_do_token(chave) is None


def test_trocar_senha_derruba_tokens_antigos(aluno):
    chave = Token.objects.emitir(aluno)

    aluno.set_password("NovaSenha#2026")
    aluno.save()

    assert Token.objects.aluno_do_token(chave) is None


def test_token_inventado_nao_vale(aluno):
    assert Token.objects.aluno_do_token("chave-que-nao-existe") is None
