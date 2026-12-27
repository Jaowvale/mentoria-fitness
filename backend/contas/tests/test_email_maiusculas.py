"""E-mail com letras maiúsculas: "Bia@X.com" e "bia@x.com" são a mesma pessoa.

Achado 2 da revisão de 15/12: quem era criado pelo painel com maiúscula no
e-mail não conseguia entrar no app, e o painel aceitava o mesmo e-mail duas vezes.
"""

import pytest
from django.db import IntegrityError

from conftest import SENHA_PADRAO
from contas.admin import AlunoCriacaoForm
from contas.models import Aluno

pytestmark = pytest.mark.django_db

LOGIN = "/api/contas/login"


def formulario_do_painel(email):
    return AlunoCriacaoForm(
        data={
            "email": email,
            "nome": "Bia",
            "telefone": "",
            "password1": SENHA_PADRAO,
            "password2": SENHA_PADRAO,
        }
    )


def test_painel_grava_email_em_minusculas():
    formulario = formulario_do_painel("Bia.Teste@Exemplo.com")
    assert formulario.is_valid(), formulario.errors

    aluno = formulario.save()

    assert aluno.email == "bia.teste@exemplo.com"


def test_aluno_criado_pelo_painel_consegue_entrar_no_app(client):
    formulario_do_painel("Bia.Teste@Exemplo.com").save()

    resposta = client.post(
        LOGIN,
        {"email": "bia.teste@exemplo.com", "senha": SENHA_PADRAO},
        content_type="application/json",
    )

    assert resposta.status_code == 200


def test_painel_recusa_mesmo_email_com_maiusculas_diferentes(aluno):
    # A fixture `aluno` já existe como ana@exemplo.com.
    formulario = formulario_do_painel("ANA@Exemplo.com")

    assert not formulario.is_valid()
    assert "email" in formulario.errors


def test_banco_recusa_email_repetido_mesmo_sem_passar_pelo_formulario(aluno):
    # Última barreira: mesmo que algum código esqueça de converter, o banco recusa.
    with pytest.raises(IntegrityError):
        Aluno.objects.bulk_create([Aluno(email="Ana@Exemplo.com", nome="Outra Ana")])
