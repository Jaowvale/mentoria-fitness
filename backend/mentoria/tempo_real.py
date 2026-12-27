"""WebSocket do chat: uma ligação que fica aberta para o servidor avisar na hora.

É só de ida (servidor -> app). Enviar mensagem continua pela API, que já tem
validação, limite e regra de acesso; assim, nada disso é escrito duas vezes.

O token vem no cabeçalho `Authorization`, igual à API. No endereço, ele ficaria
guardado em registros de servidor. De quebra, um site malicioso não consegue
abrir esta ligação em nome do aluno: navegador não deixa site pôr esse cabeçalho.
"""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from cobranca.acesso import Recurso
from contas.models import Token
from mentoria.servicos import GRUPO_DAS_INSTRUTORAS, grupo_do_aluno

SEM_ACESSO = 4403  # código de encerramento nosso (4000 a 4999 são livres)


class ChatAoVivo(AsyncJsonWebsocketConsumer):
    async def connect(self):
        grupo = await self._grupo_permitido()
        if grupo is None:
            await self.close()  # antes do accept: o app recebe 403
            return
        self.groups.append(grupo)  # o Channels tira do grupo sozinho ao desconectar
        await self.channel_layer.group_add(grupo, self.channel_name)
        await self.accept()

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        """Ignora o que vier do app: enviar é pela API."""

    async def avisar(self, evento):
        """Confere o acesso de novo: o plano ou o login podem ter acabado há pouco."""
        if await self._grupo_permitido() is None:
            await self.close(code=SEM_ACESSO)
            return
        await self.send_json(evento["aviso"])

    @database_sync_to_async
    def _grupo_permitido(self) -> str | None:
        """O grupo que esta pessoa pode ouvir, ou None se não puder nenhum."""
        cabecalho = dict(self.scope["headers"]).get(b"authorization", b"").decode("latin-1")
        tipo, _, chave = cabecalho.partition(" ")
        if tipo.lower() != "bearer":
            return None
        pessoa = Token.objects.aluno_do_token(chave)
        if pessoa is None or not pessoa.pode_acessar(Recurso.CHAT_PRIVADO):
            return None
        return GRUPO_DAS_INSTRUTORAS if pessoa.is_staff else grupo_do_aluno(pessoa.pk)
