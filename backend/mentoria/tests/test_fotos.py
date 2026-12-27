"""Fotos no chat privado: o que entra, o que é guardado e quem pode ver."""

import io
from pathlib import Path

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from cobranca.models import Assinatura
from contas.models import Aluno, Token
from mentoria import fotos, servicos
from mentoria.models import Conversa, MensagemPrivada

pytestmark = pytest.mark.django_db

LISTA = "/api/mentoria/conversas"
MODELO_DO_CELULAR, ORIENTACAO, GPS = 0x0110, 0x0112, 0x8825


def imagem(formato="JPEG", tamanho=(80, 40), modo="RGB", **opcoes) -> bytes:
    saida = io.BytesIO()
    Image.new(modo, tamanho, "red").save(saida, formato, **opcoes)
    return saida.getvalue()


def foto_de_celular() -> bytes:
    """Deitada nos bytes, mas com "gire 90 graus" e localização nos dados escondidos."""
    dados = Image.Exif()
    dados[MODELO_DO_CELULAR] = "Celular da Ana"
    dados[ORIENTACAO] = 6
    dados.get_ifd(GPS)[1] = "S"
    return imagem(exif=dados)


@pytest.fixture
def conversa(aluno_premium):
    return Conversa.objects.create(aluno=aluno_premium)


def enviar(client, conversa, conteudo, auth, texto="", nome="foto.jpg"):
    return client.post(
        f"{LISTA}/{conversa.pk}/fotos",
        {"foto": SimpleUploadedFile(nome, conteudo, "image/jpeg"), "texto": texto},
        **auth,
    )


def ver(client, mensagem_id, auth):
    return client.get(f"/api/mentoria/mensagens/{mensagem_id}/foto", **auth)


def arquivos_guardados(settings) -> list[Path]:
    return [p for p in Path(settings.MEDIA_ROOT).rglob("*") if p.is_file()]


# Enviar


def test_enviar_foto_com_legenda(client, conversa, auth):
    resposta = enviar(client, conversa, imagem(), auth, texto="  Meu agachamento ")

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert (corpo["texto"], corpo["tem_foto"], corpo["da_instrutora"]) == (
        "Meu agachamento",
        True,
        False,
    )


def test_foto_sem_legenda_aparece_na_lista_da_instrutora(client, conversa, auth, auth_instrutora):
    enviar(client, conversa, imagem(), auth)

    (linha,) = client.get(LISTA, **auth_instrutora).json()
    assert (linha["previa"], linha["nao_lidas"]) == ("📷 Foto", 1)


def test_mensagem_de_texto_nao_tem_foto(client, conversa, auth):
    corpo = client.post(
        f"{LISTA}/{conversa.pk}/mensagens", {"texto": "Oi"}, "application/json", **auth
    ).json()

    assert corpo["tem_foto"] is False


@pytest.mark.parametrize("formato", ["JPEG", "PNG", "WEBP"])
def test_todo_formato_aceito_vira_jpeg(client, conversa, auth, formato):
    numero = enviar(client, conversa, imagem(formato), auth).json()["id"]

    assert Image.open(io.BytesIO(ver(client, numero, auth).content)).format == "JPEG"


def test_png_transparente_ganha_fundo_branco(client, conversa, auth):
    saida = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(saida, "PNG")
    numero = enviar(client, conversa, saida.getvalue(), auth).json()["id"]

    guardada = Image.open(io.BytesIO(ver(client, numero, auth).content))
    assert guardada.getpixel((5, 5)) == (255, 255, 255)


def test_localizacao_e_dados_do_celular_sao_removidos(client, conversa, auth):
    """LGPD: a foto do celular costuma levar o GPS da casa do aluno."""
    numero = enviar(client, conversa, foto_de_celular(), auth).json()["id"]

    conteudo = ver(client, numero, auth).content
    guardada = Image.open(io.BytesIO(conteudo))
    assert dict(guardada.getexif()) == {}
    assert b"Celular da Ana" not in conteudo
    assert guardada.size == (40, 80)  # e ficou em pé, como a pessoa tirou


def test_foto_grande_e_reduzida(client, conversa, auth):
    numero = enviar(client, conversa, imagem(tamanho=(4000, 3000)), auth).json()["id"]

    assert Image.open(io.BytesIO(ver(client, numero, auth).content)).size == (1600, 1200)


def test_foto_boa_com_dados_escondidos_estragados_entra(client, conversa, auth):
    """Alguns celulares e editores gravam o EXIF torto; a imagem continua boa."""
    modelo, estragado = b"\x01\x10\x00\x02", b"\x01\x02\x00\x02"
    conteudo = foto_de_celular().replace(modelo, estragado, 1)
    assert conteudo != foto_de_celular()

    assert enviar(client, conversa, conteudo, auth).status_code == 201


# O que não entra


@pytest.mark.parametrize(
    "conteudo",
    [
        b"",
        b"isto nao e uma imagem",
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        imagem("GIF", modo="P"),
        imagem(tamanho=(300, 300))[:200],  # cortada no meio
    ],
)
def test_arquivo_que_nao_e_foto_e_recusado(client, conversa, auth, conteudo, settings):
    resposta = enviar(client, conversa, conteudo, auth)

    assert resposta.status_code == 422
    assert resposta.json()["detail"] == "Envie uma foto em JPG, PNG ou WebP."
    assert not MensagemPrivada.objects.exists()
    assert arquivos_guardados(settings) == []


def test_arquivo_pesado_e_recusado(client, conversa, auth, monkeypatch):
    monkeypatch.setattr(fotos, "TAMANHO_MAXIMO", 100)

    resposta = enviar(client, conversa, imagem(), auth)

    assert resposta.status_code == 422
    assert "10 MB" in resposta.json()["detail"]


def test_imagem_bomba_e_recusada_antes_de_abrir(client, conversa, auth, monkeypatch):
    """Poucos bytes que viram gigabytes na memória ao abrir."""
    monkeypatch.setattr(fotos, "MAXIMO_DE_PIXELS", 1000)

    assert enviar(client, conversa, imagem(tamanho=(100, 100)), auth).status_code == 422


@pytest.mark.parametrize("texto", ["a" * 2001, "a\x00b"])
def test_legenda_invalida(client, conversa, auth, texto):
    assert enviar(client, conversa, imagem(), auth, texto=texto).status_code == 422


def test_limite_de_fotos_por_minuto(client, conversa, auth):
    respostas = [enviar(client, conversa, imagem(), auth).status_code for _ in range(11)]

    assert respostas == [201] * 10 + [429]


# Quem pode ver


@pytest.fixture
def foto(client, conversa, auth):
    return enviar(client, conversa, imagem(), auth).json()["id"]


def test_a_instrutora_ve_e_nada_fica_guardado_no_caminho(client, foto, auth_instrutora):
    resposta = ver(client, foto, auth_instrutora)

    assert resposta.status_code == 200
    assert resposta["Content-Type"] == "image/jpeg"
    assert resposta["Cache-Control"] == "private, no-store"
    assert resposta["X-Content-Type-Options"] == "nosniff"


def test_sem_login_nao_ve(client, foto):
    assert ver(client, foto, {}).status_code == 401


def test_outro_aluno_nao_ve_nem_envia(client, foto, conversa, plano_premium):
    beto = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto")
    Assinatura.objects.create(
        aluno=beto, plano=plano_premium, status=Assinatura.Status.ATIVA, asaas_id="sub_beto"
    )
    do_beto = {"HTTP_AUTHORIZATION": f"Bearer {Token.objects.emitir(beto)}"}

    assert ver(client, foto, do_beto).status_code == 404
    # A resposta não conta nem que a foto existe.
    assert ver(client, foto, do_beto).json() == ver(client, 999_999, do_beto).json()
    assert enviar(client, conversa, imagem(), do_beto).status_code == 404


def test_quem_perdeu_o_plano_nao_ve(client, foto, conversa, auth):
    conversa.aluno.assinaturas.update(status=Assinatura.Status.CANCELADA)

    assert ver(client, foto, auth).status_code == 403


def test_mensagem_sem_foto_responde_404(client, conversa, auth):
    so_texto = MensagemPrivada.objects.create(conversa=conversa, autor=conversa.aluno, texto="Oi")

    assert ver(client, so_texto.pk, auth).status_code == 404


def test_o_arquivo_nao_abre_pelo_endereco_nem_pelo_painel(client, foto, admin_client, conversa):
    caminho = MensagemPrivada.objects.get(pk=foto).anexo.name
    assert "foto" not in Path(caminho).name  # nome sorteado, e não o do celular

    assert admin_client.get(f"/media/{caminho}").status_code == 404
    pagina = admin_client.get(f"/admin/mentoria/conversa/{conversa.pk}/change/").content.decode()
    assert caminho not in pagina


# Apagar


def test_se_o_banco_recusar_a_mensagem_a_foto_nao_fica_perdida_no_disco(
    conversa, settings, monkeypatch
):
    def falhar(*_, **__):
        raise RuntimeError("banco caiu")

    monkeypatch.setattr(servicos, "_avisar", falhar)
    foto = fotos.preparar(ContentFile(imagem()))

    with pytest.raises(RuntimeError):
        servicos.enviar_mensagem(conversa, conversa.aluno, "", foto)

    assert not MensagemPrivada.objects.exists()
    assert arquivos_guardados(settings) == []


def test_apagar_a_conta_apaga_o_arquivo(
    foto, conversa, settings, django_capture_on_commit_callbacks
):
    """LGPD: o Django apaga a linha do banco, mas deixaria a foto no disco."""
    assert len(arquivos_guardados(settings)) == 1

    with django_capture_on_commit_callbacks(execute=True):
        conversa.aluno.delete()

    assert arquivos_guardados(settings) == []
