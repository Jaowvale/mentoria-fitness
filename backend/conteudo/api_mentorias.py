"""Rotas das mentorias ao vivo (encontros em grupo no Google Meet).

- GET    /api/mentorias                  próximas e gravações
- POST   /api/mentorias/{id}/inscricao   participar
- DELETE /api/mentorias/{id}/inscricao   desistir
- POST   /api/mentorias/{id}/entrar      marca a presença ao abrir o link

Marcar a mentoria, colar o link e a gravação são pelo painel.
"""

from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status

from cobranca.acesso import Recurso
from contas.auth import TokenAluno, exigir_acesso
from contas.limites import LimitePorPessoa
from contas.models import Aluno
from conteudo import mentorias
from conteudo.models import Mentoria
from conteudo.schemas_mentorias import Agenda

router = Router(tags=["Mentorias ao vivo"], auth=TokenAluno())

SEM_MENTORIAS = "Seu plano não inclui as mentorias ao vivo."
LIMITE = [LimitePorPessoa("30/m", "mentorias")]


def _exigir(pessoa: Aluno) -> None:
    exigir_acesso(pessoa, Recurso.MENTORIAS_AO_VIVO, SEM_MENTORIAS)


def _fazer(acao, pessoa: Aluno, mentoria_id: int) -> Status:
    """Confere o plano, acha a mentoria e faz a ação. Fora de hora vira 409."""
    _exigir(pessoa)
    mentoria = Mentoria.objects.filter(pk=mentoria_id).first()
    if mentoria is None:
        raise HttpError(404, "Mentoria não encontrada.")
    try:
        acao(pessoa, mentoria)
    except mentorias.ForaDeHora as erro:
        raise HttpError(409, str(erro)) from erro
    return Status(204, None)


@router.get("", response=Agenda)
def ver_agenda(request):
    _exigir(request.auth)
    return mentorias.agenda(request.auth)


@router.post("/{mentoria_id}/inscricao", response={204: None}, throttle=LIMITE)
def participar(request, mentoria_id: int):
    return _fazer(mentorias.inscrever, request.auth, mentoria_id)


@router.delete("/{mentoria_id}/inscricao", response={204: None}, throttle=LIMITE)
def desistir(request, mentoria_id: int):
    return _fazer(mentorias.desistir, request.auth, mentoria_id)


@router.post("/{mentoria_id}/entrar", response={204: None}, throttle=LIMITE)
def entrar(request, mentoria_id: int):
    return _fazer(mentorias.marcar_presenca, request.auth, mentoria_id)
