import pytest
from django.contrib import admin
from django.urls import reverse

from contas.models import Aluno

pytestmark = pytest.mark.django_db

MODELOS_DO_PAINEL = [
    "contas.aluno",
    "cobranca.plano",
    "cobranca.assinatura",
    "cobranca.pagamento",
    "cobranca.eventowebhook",
    "conteudo.sala",
    "conteudo.mensagem",
    "conteudo.exercicio",
    "conteudo.video",
    "conteudo.treino",
    "conteudo.mentoria",
    "mentoria.conversa",
]


@pytest.fixture
def instrutora(client):
    usuaria = Aluno.objects.create_superuser(
        email="instrutora@exemplo.com", password="x", nome="Instrutora"
    )
    client.force_login(usuaria)
    return usuaria


@pytest.mark.parametrize("modelo", MODELOS_DO_PAINEL)
def test_modelo_aparece_no_painel(modelo):
    registrados = {m._meta.label_lower for m in admin.site._registry}

    assert modelo in registrados


@pytest.mark.parametrize("modelo", MODELOS_DO_PAINEL)
def test_listas_do_painel_abrem(client, instrutora, modelo):
    app, nome = modelo.split(".")

    resposta = client.get(reverse(f"admin:{app}_{nome}_changelist"))

    assert resposta.status_code == 200


def test_tela_de_novo_aluno_abre(client, instrutora):
    assert client.get(reverse("admin:contas_aluno_add")).status_code == 200


def test_painel_exige_login(client):
    resposta = client.get(reverse("admin:index"))

    assert resposta.status_code == 302
