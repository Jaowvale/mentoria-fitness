"""Foto no chat: escolher, conferir antes de enviar e ver."""

import asyncio
import os
from types import SimpleNamespace

import httpx
import pytest

from mentoria_app.telas import sala, seletor_de_foto
from mentoria_app.telas.seletor_de_foto import SeletorDeFoto
from tests.test_api import cliente_com
from tests.test_conversa import MENSAGEM, abrir
from tests.test_sala import app_do_aluno, turma
from tests.test_sessao import app_com

BYTES = b"bytes-da-foto"


# Cliente da API


def test_enviar_foto_vai_como_arquivo_com_o_login():
    pedidos = []

    def responder(requisicao):
        pedidos.append(requisicao)
        return httpx.Response(201, json={"id": 1})

    cliente_com(responder, token="abc").enviar_foto(4, "Meu treino", BYTES)

    (pedido,) = pedidos
    assert (pedido.method, pedido.url.path) == ("POST", "/api/mentoria/conversas/4/fotos")
    assert pedido.headers["Authorization"] == "Bearer abc"
    assert pedido.headers["Content-Type"].startswith("multipart/form-data")
    assert BYTES in pedido.content and b"Meu treino" in pedido.content


def test_baixar_foto_devolve_os_bytes():
    cliente = cliente_com(lambda _: httpx.Response(200, content=BYTES), token="abc")

    assert cliente.foto(9) == BYTES


# Seletor


def arquivo(tamanho=100, conteudo=None):
    return SimpleNamespace(id=1, name="IMG_001.jpg", size=tamanho, bytes=conteudo)


def seletor(web=False):
    """Devolve (seletor, escolhidas, falhas)."""
    app = app_com(turma)
    app.page.web = web
    app.page.get_upload_url = lambda nome, segundos: f"/upload?f={nome}"
    escolhidas, falhas = [], []

    async def ao_escolher(foto):
        escolhidas.append(foto)

    return SeletorDeFoto(app, ao_escolher, falhas.append), escolhidas, falhas


def selecionar(s, *arquivos):
    asyncio.run(s.ao_selecionar(SimpleNamespace(files=list(arquivos))))


def test_no_celular_a_foto_ja_vem_pronta():
    s, escolhidas, falhas = seletor()

    selecionar(s, arquivo(conteudo=BYTES))

    assert (escolhidas, falhas) == ([BYTES], [])


def test_desistir_de_escolher_nao_faz_nada():
    s, escolhidas, falhas = seletor()

    selecionar(s)

    assert (escolhidas, falhas) == ([], [])


@pytest.mark.parametrize("web", [True, False])
def test_foto_pesada_e_recusada_antes_de_subir(web):
    s, escolhidas, falhas = seletor(web)

    selecionar(s, arquivo(tamanho=11 * 1024 * 1024, conteudo=None if web else BYTES))

    assert escolhidas == []
    assert falhas == ["A foto é grande demais. O limite é 10 MB."]


def test_no_navegador_sobe_para_a_pasta_temporaria_e_some_de_la(tmp_path, monkeypatch):
    monkeypatch.setattr(seletor_de_foto, "PASTA_DE_ENVIOS", tmp_path)
    s, escolhidas, falhas = seletor(web=True)
    envios = []

    async def upload(arquivos):
        envios.extend(arquivos)

    s.picker.upload = upload
    selecionar(s, arquivo())
    nome = envios[0].upload_url.removeprefix("/upload?f=")
    assert "IMG_001" not in nome  # sorteado: duas pessoas enviam IMG_001 ao mesmo tempo
    (tmp_path / nome).write_bytes(BYTES)

    asyncio.run(s.ao_subir(SimpleNamespace(progress=0.5, error=None)))
    assert escolhidas == []
    asyncio.run(s.ao_subir(SimpleNamespace(progress=1.0, error=None)))

    assert (escolhidas, falhas) == ([BYTES], [])
    assert list(tmp_path.iterdir()) == []


def test_se_a_subida_falhar_avisa_e_limpa(tmp_path, monkeypatch):
    monkeypatch.setattr(seletor_de_foto, "PASTA_DE_ENVIOS", tmp_path)
    s, escolhidas, falhas = seletor(web=True)

    async def upload(arquivos):
        (tmp_path / arquivos[0].upload_url.removeprefix("/upload?f=")).write_bytes(b"metade")

    s.picker.upload = upload
    selecionar(s, arquivo())
    asyncio.run(s.ao_subir(SimpleNamespace(progress=None, error="caiu")))

    assert escolhidas == []
    assert falhas == ["Não deu para carregar a foto. Tente de novo."]
    assert list(tmp_path.iterdir()) == []


# Tela do chat


def backend(pedidos, falhar=False, mensagens=()):
    pagina = {"aluno": "Ana", "status": "aberta", "mensagens": list(mensagens), "tem_mais": False}

    def responder(requisicao):
        caminho = requisicao.url.path.removeprefix("/api/mentoria")
        pedidos.append((requisicao.method, caminho))
        if caminho == "/conversa":
            return httpx.Response(200, json={"id": 4, "status": "aberta", "nao_lidas": 0})
        if caminho.endswith("/foto"):
            return httpx.Response(200, content=BYTES)
        if caminho.endswith("/fotos"):
            if falhar:
                return httpx.Response(422, json={"detail": "Envie uma foto em JPG, PNG ou WebP."})
            nova = {**MENSAGEM, "id": 2, "texto": "", "tem_foto": True, "da_instrutora": False}
            return httpx.Response(201, json=nova)
        if requisicao.method == "GET":
            return httpx.Response(200, json=pagina)
        return httpx.Response(204)

    return responder


def test_a_foto_aparece_para_conferir_antes_de_enviar():
    pedidos = []
    tela = abrir(backend(pedidos))

    asyncio.run(tela.ao_escolher_foto(BYTES))

    assert tela.previa_da_foto.visible is True
    assert not any(metodo == "POST" for metodo, _ in pedidos)

    asyncio.run(tela.ao_descartar_foto())
    asyncio.run(tela.ao_enviar())

    assert tela.previa_da_foto.visible is False
    assert not any(metodo == "POST" for metodo, _ in pedidos)


def test_enviar_foto_sem_texto():
    pedidos = []
    tela = abrir(backend(pedidos))
    asyncio.run(tela.ao_escolher_foto(BYTES))

    asyncio.run(tela.ao_enviar())

    assert ("POST", "/conversas/4/fotos") in pedidos
    assert tela.mensagens[-1]["tem_foto"] is True
    assert tela.previa_da_foto.visible is False


def test_se_a_foto_for_recusada_ela_e_o_texto_continuam_la():
    tela = abrir(backend([], falhar=True))
    asyncio.run(tela.ao_escolher_foto(BYTES))
    tela.campo.value = "Olha minha postura"

    asyncio.run(tela.ao_enviar())

    assert tela.previa_da_foto.visible is True
    assert tela.campo.value == "Olha minha postura"
    assert tela.erro.value == "Envie uma foto em JPG, PNG ou WebP."


def test_foto_escolhida_durante_um_envio_nao_se_perde():
    servidor = backend([])

    def responder(requisicao):
        if requisicao.url.path.endswith("/fotos"):
            tela._trocar_foto(b"outra-foto")  # a pessoa já escolheu a próxima
        return servidor(requisicao)

    tela = abrir(responder)
    asyncio.run(tela.ao_escolher_foto(BYTES))

    asyncio.run(tela.ao_enviar())

    assert tela.foto == b"outra-foto"


def test_cada_foto_e_baixada_uma_vez_so():
    """A lista é redesenhada a cada mensagem; a foto não pode vir de novo pela internet."""
    com_foto = {**MENSAGEM, "tem_foto": True, "lida": True}
    pedidos, tarefas = [], []
    tela = abrir(backend(pedidos, mensagens=[com_foto]))
    tela.app.page.run_task = lambda funcao, *dados: tarefas.append((funcao, dados))
    tela.baloes, tela.fotos = {}, {}  # recomeça, agora anotando o que a tela pede

    tela.mostrar([com_foto])
    primeiro = tela.lista.controls[0]
    tela.mostrar([com_foto, {**MENSAGEM, "id": 5, "tem_foto": False}])

    assert len(tarefas) == 1
    assert tela.lista.controls[1] is primeiro
    funcao, dados = tarefas[0]
    asyncio.run(funcao(*dados))
    assert pedidos[-1] == ("GET", "/mensagens/1/foto")


def test_sala_de_grupo_nao_tem_botao_de_foto():
    tela = sala._Sala(app_do_aluno(turma), 3)

    assert tela.escrever.controls == [tela.campo, tela.enviar]


def test_foto_esquecida_por_quem_fechou_a_aba_e_apagada(tmp_path, monkeypatch):
    monkeypatch.setattr(seletor_de_foto, "PASTA_DE_ENVIOS", tmp_path)
    antiga, recente = tmp_path / "a.foto", tmp_path / "b.foto"
    for caminho in (antiga, recente):
        caminho.write_bytes(BYTES)
    os.utime(antiga, (0, 0))

    seletor_de_foto._apagar_esquecidas()

    assert list(tmp_path.iterdir()) == [recente]


def test_se_a_foto_nao_baixar_um_toque_tenta_de_novo_e_outro_amplia():
    com_foto = {**MENSAGEM, "tem_foto": True, "lida": True}
    servidor, fora_do_ar = backend([], mensagens=[com_foto]), [True]

    def responder(requisicao):
        if requisicao.url.path.endswith("/foto") and fora_do_ar:
            fora_do_ar.pop()
            return httpx.Response(500)
        return servidor(requisicao)

    tela = abrir(responder)
    dialogos = []
    tela.app.page.show_dialog = dialogos.append
    quadro = tela._quadro_da_foto(1)
    fora_do_ar[:] = [True]
    asyncio.run(tela._baixar_foto(1))
    assert "O servidor teve um problema" in quadro.content.controls[1].value

    asyncio.run(quadro.on_click(None))
    assert quadro.content.src == BYTES

    asyncio.run(quadro.on_click(None))
    assert dialogos[0].content.content.src == BYTES
