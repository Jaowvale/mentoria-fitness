"""A instrutora envia o vídeo pelo painel e ele vai direto para o Bunny."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from contas.models import Aluno
from conteudo.models import Exercicio, Video

pytestmark = pytest.mark.django_db

ADICIONAR = "admin:conteudo_video_add"


@pytest.fixture
def instrutora(client):
    usuaria = Aluno.objects.create_superuser(
        email="instrutora@exemplo.com", password="x", nome="Instrutora"
    )
    client.force_login(usuaria)
    return usuaria


@pytest.fixture
def exercicio():
    return Exercicio.objects.create(nome="Agachamento livre", grupo_muscular="Pernas")


def enviar(client, exercicio, arquivo):
    return client.post(
        reverse(ADICIONAR),
        {
            "exercicio": exercicio.pk,
            "titulo": "Agachamento: postura",
            "erros_comuns": "Joelho para dentro.",
            "arquivo": arquivo,
        },
    )


def arquivo_de_video(nome="agachamento.mp4", conteudo=b"bytes-do-video"):
    return SimpleUploadedFile(nome, conteudo, content_type="video/mp4")


def test_enviar_pelo_painel_cria_no_bunny_e_guarda_o_id(client, instrutora, exercicio, bunny_falso):
    resposta = enviar(client, exercicio, arquivo_de_video())

    assert resposta.status_code == 302  # o painel redireciona quando salva
    video = Video.objects.get()
    assert video.bunny_video_id == "vid-novo"
    assert video.status == Video.Status.PROCESSANDO
    assert bunny_falso.recebido == b"bytes-do-video"


def test_arquivo_que_nao_e_video_e_recusado(client, instrutora, exercicio, bunny_falso):
    arquivo = SimpleUploadedFile("planilha.exe", b"MZ...", content_type="application/x-msdownload")

    resposta = enviar(client, exercicio, arquivo)

    assert resposta.status_code == 200  # volta para o formulário, com erro
    assert "vídeo" in resposta.content.decode()
    assert not Video.objects.exists()
    assert not bunny_falso.chamadas


def test_bunny_fora_do_ar_mostra_erro_e_nao_salva(client, instrutora, exercicio, bunny_falso):
    bunny_falso.falhar = True

    resposta = enviar(client, exercicio, arquivo_de_video())

    assert resposta.status_code == 200
    assert "Bunny" in resposta.content.decode()
    assert not Video.objects.exists()


def test_editar_sem_novo_arquivo_nao_chama_o_bunny(client, instrutora, exercicio, bunny_falso):
    video = Video.objects.create(exercicio=exercicio, titulo="Antigo", bunny_video_id="vid-1")

    resposta = client.post(
        reverse("admin:conteudo_video_change", args=[video.pk]),
        {"exercicio": exercicio.pk, "titulo": "Novo título", "erros_comuns": ""},
    )

    assert resposta.status_code == 302
    video.refresh_from_db()
    assert video.titulo == "Novo título"
    assert not bunny_falso.chamadas
