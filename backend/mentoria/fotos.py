"""Prepara a foto do chat antes de guardar.

O arquivo que chega nunca é guardado como veio: a imagem é aberta e desenhada de
novo num JPEG. Isso resolve três coisas de uma vez:
- arquivo disfarçado (ex.: um script com nome de foto) não passa;
- os dados escondidos somem: localização (GPS), modelo do celular, data;
- a foto fica leve para abrir no 4G.
"""

import io

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

TAMANHO_MAXIMO = 10 * 1024 * 1024  # bytes
MAXIMO_DE_PIXELS = 50_000_000  # celulares de hoje tiram fotos de 12 a 50 milhões
MAIOR_LADO = 1600
QUALIDADE = 82
FORMATOS = ("JPEG", "PNG", "WEBP")

FORMATO_RECUSADO = "Envie uma foto em JPG, PNG ou WebP."
MUITO_GRANDE = "A foto é grande demais. O limite é 10 MB."


class FotoInvalida(Exception):
    """O arquivo não serve. A mensagem pode ser mostrada para a pessoa."""


def preparar(arquivo) -> ContentFile:
    if arquivo.size > TAMANHO_MAXIMO:
        raise FotoInvalida(MUITO_GRANDE)
    try:
        return ContentFile(_refazer(arquivo), name="foto.jpg")
    # O Pillow usa vários tipos de erro para arquivo estranho ou cortado.
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as erro:
        raise FotoInvalida(FORMATO_RECUSADO) from erro


def _refazer(arquivo) -> bytes:
    with Image.open(arquivo, formats=FORMATOS) as original:
        # `open` lê só o começo do arquivo; os pixels ainda não foram para a memória.
        if original.width * original.height > MAXIMO_DE_PIXELS:
            raise FotoInvalida(MUITO_GRANDE)
        original.draft("RGB", (MAIOR_LADO, MAIOR_LADO))  # JPEG enorme já abre reduzido
        em_pe = ImageOps.exif_transpose(original)  # aplica o "gire" antes de descartá-lo
        foto = _com_fundo_branco(em_pe)
    foto.thumbnail((MAIOR_LADO, MAIOR_LADO))
    saida = io.BytesIO()
    foto.save(saida, "JPEG", quality=QUALIDADE, optimize=True)
    return saida.getvalue()


def _com_fundo_branco(imagem: Image.Image) -> Image.Image:
    """JPEG não tem transparência: sem isto, o fundo de um PNG ficaria preto.

    Colar numa imagem nova também deixa para trás todos os dados escondidos.
    """
    com_transparencia = imagem.convert("RGBA")
    foto = Image.new("RGB", imagem.size, "white")
    foto.paste(com_transparencia, mask=com_transparencia)
    return foto
