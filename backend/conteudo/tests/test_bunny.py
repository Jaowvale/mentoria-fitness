"""Cliente do Bunny Stream, link assinado e assinatura do webhook.

Bunny Stream guarda, converte e toca os vídeos de postura. O backend é o
único que fala com ele: o app nunca vê as chaves.
"""

import hashlib
import hmac
import time

import pytest

from conteudo.bunny import ClienteBunny, ErroBunny, assinatura_valida, link_assinado


def test_criar_video_envia_titulo_com_a_chave_e_devolve_o_guid(bunny_falso):
    guid = bunny_falso.cliente().criar_video("Agachamento livre")

    assert guid == "vid-novo"
    chamada = bunny_falso.chamadas_de("POST", "/library/123/videos")[0]
    assert chamada["chave"] == "chave-bunny-teste"


def test_enviar_arquivo_manda_os_bytes_do_video(bunny_falso):
    bunny_falso.cliente().enviar_arquivo("vid-novo", [b"parte-1-", b"parte-2"])

    assert bunny_falso.recebido == b"parte-1-parte-2"


def test_consultar_devolve_status_duracao_e_medidas(bunny_falso):
    bunny_falso.status_do_video = 3
    bunny_falso.duracao = 42

    assert bunny_falso.cliente().consultar("vid-1") == {
        "status": 3,
        "duracao": 42,
        "largura": 1920,
        "altura": 1080,
    }


def test_erro_do_bunny_vira_erro_bunny(bunny_falso):
    bunny_falso.falhar = True

    with pytest.raises(ErroBunny):
        bunny_falso.cliente().consultar("vid-1")


def test_sem_chave_nao_tenta_chamar_o_bunny():
    with pytest.raises(ErroBunny):
        ClienteBunny(api_key="", library_id="123")


# Link assinado: só funciona por pouco tempo e só para aquele vídeo


def test_link_assinado_segue_a_formula_do_bunny():
    agora = 1_800_000_000
    url = link_assinado(
        library_id="123", video_id="vid-1", token_key="segredo", validade=600, agora=agora
    )

    expira = agora + 600
    token = hashlib.sha256(f"segredovid-1{expira}".encode()).hexdigest()
    assert url == (
        f"https://player.mediadelivery.net/embed/123/vid-1?token={token}&expires={expira}"
    )


def test_link_assinado_usa_a_hora_atual_por_padrao():
    url = link_assinado(library_id="123", video_id="vid-1", token_key="segredo", validade=600)

    expira = int(url.split("expires=")[1])
    assert time.time() + 590 < expira <= time.time() + 600


def test_link_sem_chave_de_token_e_recusado():
    with pytest.raises(ErroBunny):
        link_assinado(library_id="123", video_id="vid-1", token_key="", validade=600)


# Assinatura do webhook: prova que o aviso veio mesmo do Bunny


def assinar(corpo: bytes, chave: str) -> str:
    return hmac.new(chave.encode(), corpo, hashlib.sha256).hexdigest()


def test_assinatura_certa_e_aceita():
    corpo = b'{"VideoGuid": "vid-1", "Status": 3}'

    assert assinatura_valida(corpo, assinar(corpo, "chave"), "chave")


def test_corpo_alterado_e_recusado():
    corpo = b'{"VideoGuid": "vid-1", "Status": 3}'
    assinatura = assinar(corpo, "chave")

    assert not assinatura_valida(b'{"VideoGuid": "vid-2", "Status": 3}', assinatura, "chave")


@pytest.mark.parametrize("chave_configurada", ["", None])
def test_sem_chave_configurada_nada_e_aceito(chave_configurada):
    corpo = b"{}"

    assert not assinatura_valida(corpo, assinar(corpo, ""), chave_configurada)
