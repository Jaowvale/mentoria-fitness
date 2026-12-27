"""Conversa com o Bunny Stream: guardar, converter e tocar os vídeos.

Documentação: https://bunny.net/docs/ (Stream API, Embed token authentication,
Stream webhook). Só o backend usa este arquivo; o app nunca vê as chaves.
"""

import hashlib
import hmac
import logging
import time
from collections.abc import Iterable

import httpx

logger = logging.getLogger(__name__)

URL_DA_API = "https://video.bunnycdn.com"
URL_DO_PLAYER = "https://player.mediadelivery.net/embed"
# Envio de vídeo pode demorar: sem limite para mandar os bytes, 30 s para o resto.
TEMPO_LIMITE = httpx.Timeout(30, write=None)


class ErroBunny(Exception):
    """Falha ao falar com o Bunny. A mensagem não traz dados sensíveis."""


class ClienteBunny:
    def __init__(self, api_key: str, library_id: str, transport: httpx.BaseTransport | None = None):
        if not api_key or not library_id:
            raise ErroBunny("Bunny não configurado: confira BUNNY_API_KEY e BUNNY_LIBRARY_ID.")
        self._cabecalhos = {"AccessKey": api_key, "Accept": "application/json"}
        self._base = f"{URL_DA_API}/library/{library_id}/videos"
        self._transport = transport  # os testes passam um Bunny falso aqui

    def criar_video(self, titulo: str) -> str:
        """Reserva um vídeo vazio no Bunny e devolve o ID (guid)."""
        return self._requisitar("POST", self._base, json={"title": titulo})["guid"]

    def enviar_arquivo(self, guid: str, partes: Iterable[bytes]) -> None:
        """Manda os bytes do vídeo aos pedaços, sem carregar tudo na memória."""
        self._requisitar(
            "PUT",
            f"{self._base}/{guid}",
            content=partes,
            headers={"Content-Type": "application/octet-stream"},
        )

    def consultar(self, guid: str) -> dict:
        """Estado atual do vídeo. `status` usa a numeração da API (4 = pronto)."""
        dados = self._requisitar("GET", f"{self._base}/{guid}")
        return {
            "status": dados["status"],
            "duracao": dados.get("length") or 0,
            "largura": dados.get("width") or 0,
            "altura": dados.get("height") or 0,
        }

    def _requisitar(self, metodo: str, url: str, headers: dict | None = None, **kwargs) -> dict:
        try:
            with httpx.Client(transport=self._transport, timeout=TEMPO_LIMITE) as http:
                resposta = http.request(
                    metodo, url, headers={**self._cabecalhos, **(headers or {})}, **kwargs
                )
        except httpx.HTTPError as erro:
            logger.warning("Bunny inacessível (%s %s).", metodo, type(erro).__name__)
            raise ErroBunny("Não foi possível falar com o Bunny.") from erro
        if resposta.is_error:
            # Só o código no log: o corpo da resposta pode trazer dados da conta.
            logger.warning("Bunny respondeu %s em %s.", resposta.status_code, metodo)
            raise ErroBunny(f"O Bunny recusou o pedido (código {resposta.status_code}).")
        return resposta.json() if resposta.content else {}


def link_assinado(
    library_id: str, video_id: str, token_key: str, validade: int, agora: float | None = None
) -> str:
    """Link do player que só funciona até `agora + validade` segundos.

    Fórmula do Bunny: token = SHA256_HEX(chave_de_token + id_do_video + expira).
    Quem tentar mudar o vídeo ou a data no link quebra o token.
    """
    if not token_key:
        raise ErroBunny("Bunny não configurado: confira BUNNY_TOKEN_KEY.")
    expira = int(agora if agora is not None else time.time()) + validade
    token = hashlib.sha256(f"{token_key}{video_id}{expira}".encode()).hexdigest()
    return f"{URL_DO_PLAYER}/{library_id}/{video_id}?token={token}&expires={expira}"


def assinatura_valida(corpo: bytes, assinatura: str, chave: str | None) -> bool:
    """Confere o cabeçalho X-BunnyStream-Signature (HMAC-SHA256 do corpo exato).

    `compare_digest` compara em tempo constante (não dá para adivinhar medindo tempo).
    """
    if not chave or not assinatura:
        return False
    esperada = hmac.new(chave.encode(), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada, assinatura.strip().lower())
