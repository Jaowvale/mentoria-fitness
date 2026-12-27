"""Rotas do chat privado entre o aluno e a instrutora.

- GET  /api/mentoria/conversa                  a conversa do aluno logado
- GET  /api/mentoria/conversas                 todas as conversas (só a instrutora)
- GET  /api/mentoria/conversas/{id}/mensagens  histórico, em páginas
- POST /api/mentoria/conversas/{id}/mensagens  enviar
- POST /api/mentoria/conversas/{id}/lida       marcar as recebidas como lidas
- POST /api/mentoria/conversas/{id}/resolver   encerrar o assunto (só a instrutora)

Enviar é por aqui; receber na hora é pelo WebSocket (veja tempo_real.py).
"""

from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status
from ninja.throttling import AuthRateThrottle

from cobranca.acesso import Recurso
from contas.auth import TokenAluno, exigir_acesso
from contas.models import Aluno
from mentoria import servicos
from mentoria.models import Conversa
from mentoria.schemas import (
    ConversaNaLista,
    MensagemEntrada,
    MensagemSaida,
    MinhaConversa,
    PaginaDeMensagens,
)

router = Router(tags=["Mentoria"], auth=TokenAluno())

SEM_CHAT = "Seu plano não inclui o chat com a instrutora."
SO_INSTRUTORA = "Só a instrutora pode fazer isso."


class LimiteDeMensagens(AuthRateThrottle):
    """Contagem separada da geral e por pessoa, para ninguém inundar o chat."""

    scope = "mensagens_privadas"

    def get_cache_key(self, request) -> str:
        return self.cache_format % {"scope": self.scope, "ident": request.auth.pk}


def _exigir_instrutora(pessoa: Aluno) -> None:
    if not pessoa.is_staff:
        raise HttpError(403, SO_INSTRUTORA)


def _abrir(pessoa: Aluno, conversa_id: int) -> Conversa:
    """A conversa, se a pessoa puder vê-la. A de outro aluno responde 404."""
    exigir_acesso(pessoa, Recurso.CHAT_PRIVADO, SEM_CHAT)
    conversas = Conversa.objects.all() if pessoa.is_staff else Conversa.objects.filter(aluno=pessoa)
    conversa = conversas.filter(pk=conversa_id).first()
    if conversa is None:
        raise HttpError(404, "Conversa não encontrada.")
    return conversa


@router.get("/conversa", response=MinhaConversa)
def minha_conversa(request):
    if request.auth.is_staff:
        raise HttpError(403, "A instrutora responde pela lista de conversas.")
    exigir_acesso(request.auth, Recurso.CHAT_PRIVADO, SEM_CHAT)
    conversa = servicos.conversa_do_aluno(request.auth)
    nao_lidas = servicos.recebidas_nao_lidas(conversa, request.auth).count()
    return {"id": conversa.pk, "status": conversa.status, "nao_lidas": nao_lidas}


@router.get("/conversas", response=list[ConversaNaLista])
def listar_conversas(request):
    _exigir_instrutora(request.auth)
    return servicos.conversas_com_mensagens()


@router.get("/conversas/{conversa_id}/mensagens", response=PaginaDeMensagens)
def ver_mensagens(request, conversa_id: int, antes_de: int | None = None):
    return servicos.pagina_de_mensagens(_abrir(request.auth, conversa_id), antes_de)


@router.post(
    "/conversas/{conversa_id}/mensagens",
    response={201: MensagemSaida},
    throttle=[LimiteDeMensagens("30/m")],
)
def enviar(request, conversa_id: int, dados: MensagemEntrada):
    conversa = _abrir(request.auth, conversa_id)
    return Status(201, servicos.enviar_mensagem(conversa, request.auth, dados.texto))


@router.post("/conversas/{conversa_id}/lida", response={204: None})
def marcar_como_lida(request, conversa_id: int):
    servicos.marcar_como_lida(_abrir(request.auth, conversa_id), request.auth)
    return Status(204, None)


@router.post("/conversas/{conversa_id}/resolver", response={204: None})
def resolver(request, conversa_id: int):
    _exigir_instrutora(request.auth)
    servicos.resolver(_abrir(request.auth, conversa_id))
    return Status(204, None)
