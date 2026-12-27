"""Rotas da comunidade: salas de grupo por plano.

- GET  /api/comunidade/salas                 as salas do plano
- GET  /api/comunidade/salas/{id}/mensagens  histórico, em páginas, e os avisos fixados
- POST /api/comunidade/salas/{id}/mensagens  enviar
- GET  /api/comunidade/avisos                avisos fixados de todas as salas (tela Início)

Criar sala, fixar aviso e apagar mensagem são pelo painel.
"""

from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status

from cobranca.acesso import Recurso
from config.validacao import MensagemEntrada
from contas.auth import TokenAluno, exigir_acesso
from contas.limites import LimitePorPessoa
from contas.models import Aluno
from conteudo import salas
from conteudo.models import Sala
from conteudo.schemas_salas import AvisoFixado, MensagemDaSala, PaginaDaSala, SalaNaLista

router = Router(tags=["Comunidade"], auth=TokenAluno())

SEM_COMUNIDADE = "Seu plano não inclui a comunidade."


def _abrir(pessoa: Aluno, sala_id: int) -> Sala:
    """A sala, se o plano incluir. A de outro plano responde 404, como se não existisse."""
    exigir_acesso(pessoa, Recurso.COMUNIDADE, SEM_COMUNIDADE)
    sala = Sala.objects.filter(pk=sala_id).first()
    if sala is None or not pessoa.pode_acessar(sala):
        raise HttpError(404, "Sala não encontrada.")
    return sala


@router.get("/salas", response=list[SalaNaLista])
def listar_salas(request):
    exigir_acesso(request.auth, Recurso.COMUNIDADE, SEM_COMUNIDADE)
    return [salas.resumo(sala) for sala in salas.salas_de(request.auth)]


@router.get("/avisos", response=list[AvisoFixado])
def listar_avisos(request):
    exigir_acesso(request.auth, Recurso.COMUNIDADE, SEM_COMUNIDADE)
    return salas.avisos_fixados(salas.salas_de(request.auth))


@router.get("/salas/{sala_id}/mensagens", response=PaginaDaSala)
def ver_mensagens(request, sala_id: int, antes_de: int | None = None):
    return salas.pagina_de_mensagens(_abrir(request.auth, sala_id), antes_de)


@router.post(
    "/salas/{sala_id}/mensagens",
    response={201: MensagemDaSala},
    throttle=[LimitePorPessoa("30/m", "mensagens_de_sala")],
)
def enviar(request, sala_id: int, dados: MensagemEntrada):
    sala = _abrir(request.auth, sala_id)
    return Status(201, salas.enviar_mensagem(sala, request.auth, dados.texto))
