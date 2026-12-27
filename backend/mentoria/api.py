"""Rotas do chat privado entre o aluno e a instrutora e do check-in semanal.

- GET  /api/mentoria/conversa                  a conversa do aluno logado
- GET  /api/mentoria/conversas                 todas as conversas (só a instrutora)
- GET  /api/mentoria/conversas/{id}/mensagens  histórico, em páginas
- POST /api/mentoria/conversas/{id}/mensagens  enviar
- POST /api/mentoria/conversas/{id}/fotos      enviar foto, com ou sem legenda
- GET  /api/mentoria/mensagens/{id}/foto       a foto de uma mensagem
- POST /api/mentoria/conversas/{id}/lida       marcar as recebidas como lidas
- POST /api/mentoria/conversas/{id}/resolver   encerrar o assunto (só a instrutora)
- GET  /api/mentoria/conversas/{id}/checkins   os últimos check-ins do aluno
- GET  /api/mentoria/checkin                   o aluno já respondeu esta semana?
- POST /api/mentoria/checkin                   responder (uma vez por semana)

Enviar é por aqui; receber na hora é pelo WebSocket (veja tempo_real.py).
"""

from django.db.models import QuerySet
from django.http import HttpResponse
from ninja import File, Form, Router, UploadedFile
from ninja.errors import HttpError
from ninja.responses import Status

from cobranca.acesso import Recurso
from config.validacao import LegendaEntrada, MensagemEntrada
from contas.auth import TokenAluno, exigir_acesso
from contas.limites import LimitePorPessoa
from contas.models import Aluno
from mentoria import checkin, fotos, servicos
from mentoria.models import Conversa, MensagemPrivada
from mentoria.schemas import (
    CheckInEntrada,
    CheckInSaida,
    ConversaNaLista,
    MensagemSaida,
    MinhaConversa,
    PaginaDeMensagens,
    SituacaoDoCheckIn,
)

router = Router(tags=["Mentoria"], auth=TokenAluno())

SEM_CHAT = "Seu plano não inclui o chat com a instrutora."
SO_INSTRUTORA = "Só a instrutora pode fazer isso."


def _exigir_instrutora(pessoa: Aluno) -> None:
    if not pessoa.is_staff:
        raise HttpError(403, SO_INSTRUTORA)


def _conversas_de(pessoa: Aluno) -> QuerySet[Conversa]:
    """As que a pessoa pode ver: a instrutora, todas; o aluno, só a dele."""
    exigir_acesso(pessoa, Recurso.CHAT_PRIVADO, SEM_CHAT)
    return Conversa.objects.all() if pessoa.is_staff else Conversa.objects.filter(aluno=pessoa)


def _abrir(pessoa: Aluno, conversa_id: int) -> Conversa:
    """A conversa, se a pessoa puder vê-la. A de outro aluno responde 404."""
    conversa = _conversas_de(pessoa).filter(pk=conversa_id).first()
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
    throttle=[LimitePorPessoa("30/m", "mensagens_privadas")],
)
def enviar(request, conversa_id: int, dados: MensagemEntrada):
    conversa = _abrir(request.auth, conversa_id)
    return Status(201, servicos.enviar_mensagem(conversa, request.auth, dados.texto))


@router.post(
    "/conversas/{conversa_id}/fotos",
    response={201: MensagemSaida},
    throttle=[LimitePorPessoa("10/m", "fotos_enviadas")],
)
def enviar_foto(request, conversa_id: int, foto: File[UploadedFile], legenda: Form[LegendaEntrada]):
    conversa = _abrir(request.auth, conversa_id)
    try:
        pronta = fotos.preparar(foto)
    except fotos.FotoInvalida as erro:
        raise HttpError(422, str(erro)) from erro
    return Status(201, servicos.enviar_mensagem(conversa, request.auth, legenda.texto, pronta))


# Limite próprio, mais folgado que o geral: abrir uma conversa pode pedir 30 fotos.
@router.get("/mensagens/{mensagem_id}/foto", throttle=[LimitePorPessoa("300/m", "fotos_vistas")])
def ver_foto(request, mensagem_id: int):
    """Única saída das fotos: não existe endereço público para elas."""
    visiveis = MensagemPrivada.objects.filter(conversa__in=_conversas_de(request.auth))
    mensagem = visiveis.filter(pk=mensagem_id).exclude(anexo="").first()
    if mensagem is None:
        raise HttpError(404, "Foto não encontrada.")
    try:
        conteudo = mensagem.anexo.read()
    except FileNotFoundError as erro:
        raise HttpError(404, "Foto não encontrada.") from erro
    resposta = HttpResponse(conteudo, content_type="image/jpeg")
    resposta["Cache-Control"] = "private, no-store"  # ninguém no caminho guarda cópia
    return resposta


@router.post("/conversas/{conversa_id}/lida", response={204: None})
def marcar_como_lida(request, conversa_id: int):
    servicos.marcar_como_lida(_abrir(request.auth, conversa_id), request.auth)
    return Status(204, None)


@router.post("/conversas/{conversa_id}/resolver", response={204: None})
def resolver(request, conversa_id: int):
    _exigir_instrutora(request.auth)
    servicos.resolver(_abrir(request.auth, conversa_id))
    return Status(204, None)


# Check-in semanal


def _exigir_aluno_com_chat(pessoa: Aluno) -> None:
    if pessoa.is_staff:
        raise HttpError(403, "O check-in é respondido pelos alunos.")
    exigir_acesso(pessoa, Recurso.CHAT_PRIVADO, SEM_CHAT)


@router.get("/checkin", response=SituacaoDoCheckIn)
def ver_checkin_da_semana(request):
    _exigir_aluno_com_chat(request.auth)
    return checkin.situacao(request.auth)


@router.post("/checkin", response={201: CheckInSaida})
def responder_checkin(request, dados: CheckInEntrada):
    _exigir_aluno_com_chat(request.auth)
    try:
        return Status(201, checkin.responder(request.auth, **dados.model_dump()))
    except checkin.JaRespondido as erro:
        raise HttpError(409, "Você já fez o check-in desta semana.") from erro


@router.get("/conversas/{conversa_id}/checkins", response=list[CheckInSaida])
def ver_checkins(request, conversa_id: int):
    return checkin.historico(_abrir(request.auth, conversa_id))
