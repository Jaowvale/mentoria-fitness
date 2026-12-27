"""Assistir um vídeo (link assinado só para quem pode) e o aviso do Bunny.

Regra do projeto: vídeos só por link assinado de validade curta, gerado
DEPOIS de conferir `pode_acessar`.
"""

import hashlib
import hmac
import json
import time

import pytest

from contas.models import Aluno
from contas.models import Token as TokenDoAluno
from conteudo.models import Exercicio, Video

pytestmark = pytest.mark.django_db

WEBHOOK = "/api/conteudo/webhook/bunny"


def assistir(client, video_id, auth=None):
    return client.get(f"/api/conteudo/videos/{video_id}/assistir", **(auth or {}))


@pytest.fixture
def exercicio():
    return Exercicio.objects.create(nome="Agachamento livre", grupo_muscular="Pernas")


@pytest.fixture
def video(exercicio):
    return Video.objects.create(
        exercicio=exercicio,
        titulo="Agachamento: postura",
        bunny_video_id="vid-1",
        status=Video.Status.PRONTO,
    )


# Assistir


def test_sem_login_nao_assiste(client, video):
    assert assistir(client, video.pk).status_code == 401


def test_sem_plano_nao_recebe_link(client, auth, video, bunny_falso):
    resposta = assistir(client, video.pk, auth)

    assert resposta.status_code == 403
    assert "url" not in resposta.json()


def test_com_plano_recebe_link_assinado_de_validade_curta(
    client, auth, aluno_basico, video, bunny_falso, settings
):
    resposta = assistir(client, video.pk, auth)

    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["url"].startswith("https://player.mediadelivery.net/embed/123/vid-1?token=")
    expira = int(dados["url"].split("expires=")[1])
    assert expira <= time.time() + settings.VALIDADE_LINK_VIDEO_SEGUNDOS


def test_video_ainda_processando_avisa_o_aluno(client, auth, aluno_basico, video, bunny_falso):
    Video.objects.filter(pk=video.pk).update(status=Video.Status.PROCESSANDO)

    resposta = assistir(client, video.pk, auth)

    assert resposta.status_code == 409
    assert "processado" in resposta.json()["detail"]


def test_video_inexistente(client, auth, aluno_basico, bunny_falso):
    resposta = assistir(client, 9999, auth)

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Vídeo não encontrado."


def test_instrutora_assiste_sem_plano(client, video, bunny_falso):
    instrutora = Aluno.objects.create_superuser(
        email="instrutora@exemplo.com", password="x", nome="Instrutora"
    )
    token = TokenDoAluno.objects.emitir(instrutora)

    resposta = assistir(client, video.pk, {"HTTP_AUTHORIZATION": f"Bearer {token}"})

    assert resposta.status_code == 200


# Aviso (webhook) do Bunny: o vídeo terminou de ser convertido


def aviso(guid="vid-1", status=3, biblioteca=123):
    return json.dumps(
        {"VideoLibraryId": biblioteca, "VideoGuid": guid, "Status": status, "EventId": "e1"}
    ).encode()


def enviar_aviso(client, corpo, chave="chave-somente-leitura-teste"):
    assinatura = hmac.new(chave.encode(), corpo, hashlib.sha256).hexdigest()
    return client.post(
        WEBHOOK,
        corpo,
        content_type="application/json",
        HTTP_X_BUNNYSTREAM_SIGNATURE=assinatura,
    )


@pytest.fixture
def video_processando(video):
    Video.objects.filter(pk=video.pk).update(status=Video.Status.PROCESSANDO, duracao=0)
    return video


def test_aviso_com_assinatura_errada_e_recusado(client, video_processando, bunny_falso):
    resposta = enviar_aviso(client, aviso(), chave="chave-falsa")

    assert resposta.status_code == 401
    video_processando.refresh_from_db()
    assert video_processando.status == Video.Status.PROCESSANDO


def test_aviso_sem_assinatura_e_recusado(client, video_processando, bunny_falso):
    resposta = client.post(WEBHOOK, aviso(), content_type="application/json")

    assert resposta.status_code == 401


def test_aviso_valido_confere_no_bunny_e_marca_pronto(client, video_processando, bunny_falso):
    bunny_falso.status_do_video = 4  # 4 = pronto, na numeração da API
    bunny_falso.duracao = 95

    resposta = enviar_aviso(client, aviso())

    assert resposta.status_code == 200
    video_processando.refresh_from_db()
    assert video_processando.status == Video.Status.PRONTO
    assert video_processando.duracao == 95
    # Não confia só no aviso: pergunta ao Bunny o estado real do vídeo.
    assert bunny_falso.chamadas_de("GET", "/library/123/videos/vid-1")


def test_guarda_a_proporcao_do_video_em_pe(client, video_processando, bunny_falso):
    # Vídeo gravado com o celular em pé: o app precisa saber para não mostrar pequenininho.
    bunny_falso.largura, bunny_falso.altura = 1080, 1920

    enviar_aviso(client, aviso())

    video_processando.refresh_from_db()
    assert video_processando.proporcao == pytest.approx(0.5625)


def test_sem_medidas_do_bunny_fica_a_proporcao_deitada(client, video_processando, bunny_falso):
    bunny_falso.largura, bunny_falso.altura = 0, 0

    enviar_aviso(client, aviso())

    video_processando.refresh_from_db()
    assert video_processando.proporcao == pytest.approx(16 / 9)


def test_falha_na_conversao_marca_erro(client, video_processando, bunny_falso):
    bunny_falso.status_do_video = 5

    enviar_aviso(client, aviso(status=5))

    video_processando.refresh_from_db()
    assert video_processando.status == Video.Status.ERRO


def test_aviso_de_video_desconhecido_e_ignorado(client, bunny_falso):
    resposta = enviar_aviso(client, aviso(guid="nao-existe"))

    assert resposta.status_code == 200
    assert not bunny_falso.chamadas_de("GET", "/library/")


def test_aviso_de_outra_biblioteca_e_ignorado(client, video_processando, bunny_falso):
    resposta = enviar_aviso(client, aviso(biblioteca=999))

    assert resposta.status_code == 200
    video_processando.refresh_from_db()
    assert video_processando.status == Video.Status.PROCESSANDO


def test_bunny_fora_do_ar_pede_para_tentar_de_novo(client, video_processando, bunny_falso):
    # 503 faz o Bunny reenviar o aviso mais tarde.
    bunny_falso.falhar = True

    resposta = enviar_aviso(client, aviso())

    assert resposta.status_code == 503
