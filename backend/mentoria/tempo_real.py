"""WebSocket do app: uma ligação que fica aberta para o servidor avisar na hora.

É uma por aparelho, e serve ao chat privado e às salas de grupo.

É só de ida (servidor -> app). Enviar mensagem continua pela API, que já tem
validação, limite e regra de acesso; assim, nada disso é escrito duas vezes.

O token vem no cabeçalho `Authorization`, igual à API. No endereço, ele ficaria
guardado em registros de servidor. De quebra, um site malicioso não consegue
abrir esta ligação em nome do aluno: navegador não deixa site pôr esse cabeçalho.

O acesso é conferido ao conectar e DE NOVO a cada entrega, porque o plano ou o
login podem ter mudado com o app aberto:
- não tem mais acesso a nada: a ligação fecha;
- só não pode ver aquele aviso (ex.: sala de outro plano): ele não é entregue.
"""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from cobranca.acesso import Recurso
from contas.models import Aluno, Token
from conteudo.models import Sala
from conteudo.salas import GRUPO_DA_COMUNIDADE
from mentoria.servicos import GRUPO_DAS_INSTRUTORAS, grupo_do_aluno

SEM_ACESSO = 4403  # código de encerramento nosso (4000 a 4999 são livres)
RECURSOS_AO_VIVO = (Recurso.COMUNIDADE, Recurso.CHAT_PRIVADO)


class ChatAoVivo(AsyncJsonWebsocketConsumer):
    async def connect(self):
        pessoa = await self._pessoa()
        if pessoa is None:
            await self.close()  # antes do accept: o app recebe 403
            return
        particular = GRUPO_DAS_INSTRUTORAS if pessoa.is_staff else grupo_do_aluno(pessoa.pk)
        for grupo in (particular, GRUPO_DA_COMUNIDADE):
            self.groups.append(grupo)  # o Channels tira do grupo sozinho ao desconectar
            await self.channel_layer.group_add(grupo, self.channel_name)
        await self.accept()

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        """Ignora o que vier do app: enviar é pela API."""

    async def avisar(self, evento):
        """Chat privado."""
        await self._entregar(evento["aviso"], Recurso.CHAT_PRIVADO)

    async def avisar_sala(self, evento):
        sala = await Sala.objects.filter(pk=evento["aviso"]["sala_id"]).afirst()
        if sala is not None:
            await self._entregar(evento["aviso"], sala)

    async def _entregar(self, aviso: dict, recurso) -> None:
        pessoa = await self._pessoa()
        if pessoa is None:
            await self.close(code=SEM_ACESSO)
        elif await database_sync_to_async(pessoa.pode_acessar)(recurso):
            await self.send_json(aviso)

    @database_sync_to_async
    def _pessoa(self) -> Aluno | None:
        """Quem está do outro lado, ou None se não puder ouvir nada."""
        cabecalho = dict(self.scope["headers"]).get(b"authorization", b"").decode("latin-1")
        tipo, _, chave = cabecalho.partition(" ")
        if tipo.lower() != "bearer":
            return None
        pessoa = Token.objects.aluno_do_token(chave)
        if pessoa is None or not any(pessoa.pode_acessar(r) for r in RECURSOS_AO_VIVO):
            return None
        return pessoa
