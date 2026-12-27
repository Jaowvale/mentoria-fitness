"""Botão que escolhe uma foto (galeria ou câmera) e entrega os bytes para a tela.

No Android e no iOS, a foto já chega lida do aparelho.

No navegador, ela primeiro sobe para o servidor do próprio app, numa pasta
temporária, com um link assinado que vale 2 minutos (veja servidor.py). Assim que
chega, o app lê e apaga o arquivo. Mandar a foto pela ligação do Flet seria mais
simples, mas acima de 16 MB, ou com internet lenta, a sessão inteira cairia.
"""

import asyncio
import time
import uuid

import flet as ft

from mentoria_app.config import PASTA_DE_ENVIOS, TAMANHO_MAXIMO_DA_FOTO

VALIDADE_DO_LINK = 120  # segundos
ESQUECIDA_DEPOIS_DE = 600  # segundos
MUITO_GRANDE = "A foto é grande demais. O limite é 10 MB."
NAO_CARREGOU = "Não deu para carregar a foto. Tente de novo."


class SeletorDeFoto:
    """`ao_escolher(bytes)` é assíncrona; `ao_falhar(mensagem)` só mostra o erro."""

    def __init__(self, app, ao_escolher, ao_falhar):
        self.app, self.ao_escolher, self.ao_falhar = app, ao_escolher, ao_falhar
        self._nome: str | None = None  # arquivo que está subindo agora
        self.picker = ft.FilePicker(on_result=self.ao_selecionar, on_upload=self.ao_subir)
        self.botao = ft.IconButton(
            ft.Icons.ADD_A_PHOTO_OUTLINED,
            tooltip="Enviar foto",
            # `action` abre o seletor no próprio toque. Se passasse antes pelo Python,
            # o Safari do iPhone bloquearia.
            action=ft.PickFiles(
                self.picker,
                file_type=ft.FilePickerFileType.IMAGE,
                with_data=not app.page.web,
                cancel_upload_on_window_blur=False,
            ),
        )

    async def ao_selecionar(self, evento) -> None:
        if not evento.files:
            return  # a pessoa desistiu
        arquivo = evento.files[0]
        if arquivo.size > TAMANHO_MAXIMO_DA_FOTO:
            self.ao_falhar(MUITO_GRANDE)
        elif arquivo.bytes:
            await self.ao_escolher(arquivo.bytes)
        else:
            await self._subir(arquivo)

    async def _subir(self, arquivo) -> None:
        await asyncio.to_thread(_apagar_esquecidas)
        self._nome = f"{uuid.uuid4().hex}.foto"
        self._carregando(True)
        self.app.page.update()
        url = self.app.page.get_upload_url(self._nome, VALIDADE_DO_LINK)
        await self.picker.upload(
            [ft.FilePickerUploadFile(upload_url=url, id=arquivo.id, name=arquivo.name)]
        )

    async def ao_subir(self, evento) -> None:
        """O Flet chama várias vezes: 10%, 20%... até 100%, ou com um erro."""
        if self._nome is None or (not evento.error and (evento.progress or 0) < 1):
            return
        nome, self._nome = self._nome, None
        self._carregando(False)
        conteudo = await asyncio.to_thread(_ler_e_apagar, nome)
        if evento.error or not conteudo:
            self.ao_falhar(NAO_CARREGOU)
        else:
            await self.ao_escolher(conteudo)

    def _carregando(self, sim: bool) -> None:
        self.botao.disabled = sim
        self.botao.icon = ft.Icons.HOURGLASS_TOP if sim else ft.Icons.ADD_A_PHOTO_OUTLINED


def _ler_e_apagar(nome: str) -> bytes | None:
    caminho = PASTA_DE_ENVIOS / nome
    try:
        return caminho.read_bytes()
    except FileNotFoundError:
        return None
    finally:
        caminho.unlink(missing_ok=True)


def _apagar_esquecidas() -> None:
    """Fotos de quem fechou a aba no meio do envio: não podem ficar no servidor (LGPD)."""
    limite = time.time() - ESQUECIDA_DEPOIS_DE
    for caminho in PASTA_DE_ENVIOS.glob("*.foto"):
        try:
            if caminho.stat().st_mtime < limite:
                caminho.unlink(missing_ok=True)
        except FileNotFoundError:
            continue  # outra pessoa enviando acabou de limpar
