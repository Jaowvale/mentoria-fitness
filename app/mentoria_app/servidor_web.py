"""Ajuste do servidor web do Flet para o vídeo do Bunny tocar dentro do app.

O servidor do Flet manda em toda resposta o cabeçalho
`Cross-Origin-Embedder-Policy: require-corp`. Com ele, o navegador só mostra
páginas de outros sites que mandem uma autorização especial, e o player do
Bunny não manda: o vídeo fica em branco. Aqui o cabeçalho é retirado.

O que se perde: só a versão com várias threads do motor gráfico do Flutter.
Vale apenas para a versão web; no Android e no iOS isso não existe.
"""

CABECALHO_BLOQUEADOR = b"cross-origin-embedder-policy"


def permitir_player_externo(app):
    """Embrulha um app ASGI e devolve outro, igual, sem o cabeçalho bloqueador."""

    async def app_ajustado(scope, receive, send):
        async def enviar(mensagem):
            if mensagem["type"] == "http.response.start":
                cabecalhos = [
                    (nome, valor)
                    for nome, valor in mensagem.get("headers", [])
                    if nome.lower() != CABECALHO_BLOQUEADOR
                ]
                mensagem = {**mensagem, "headers": cabecalhos}
            await send(mensagem)

        await app(scope, receive, enviar)

    return app_ajustado
