"""Ponto de encontro da API: junta os routers de cada app.

Caminho de uma requisição do app até a função certa:
  /api/contas/login
  -> config/urls.py manda tudo que começa com "api/" para este `api`
  -> `add_router("/contas", ...)` manda "/contas/..." para contas/api.py
  -> lá, `@router.post("/login")` chama a função `entrar`.

A documentação interativa fica em /api/docs (gerada sozinha a partir dos schemas).
"""

from ninja import NinjaAPI
from ninja.errors import AuthenticationError
from ninja.throttling import AnonRateThrottle, AuthRateThrottle

from cobranca.api import router as cobranca_router
from contas.api import router as contas_router
from conteudo.api import router as conteudo_router
from conteudo.api_mentorias import router as mentorias_router
from conteudo.api_salas import router as comunidade_router
from mentoria.api import router as mentoria_router

# Limite geral de requisições; login e cadastro têm um limite mais baixo.
LIMITE_GERAL_ANONIMO = "60/m"
LIMITE_GERAL_LOGADO = "120/m"

SESSAO_EXPIRADA = "Sua sessão expirou. Entre de novo."

api = NinjaAPI(
    title="Mentoria Fitness",
    version="0.1.0",
    description="API usada pelo app do aluno.",
    throttle=[
        AnonRateThrottle(LIMITE_GERAL_ANONIMO),
        AuthRateThrottle(LIMITE_GERAL_LOGADO),
    ],
)


@api.exception_handler(AuthenticationError)
def sem_login(request, erro):
    """Token ausente, vencido ou inventado. O padrão do Ninja é "Unauthorized", em inglês."""
    return api.create_response(request, {"detail": SESSAO_EXPIRADA}, status=401)


api.add_router("/contas", contas_router)
api.add_router("/cobranca", cobranca_router)
api.add_router("/conteudo", conteudo_router)
api.add_router("/comunidade", comunidade_router)
api.add_router("/mentoria", mentoria_router)  # chat privado e check-in
api.add_router("/mentorias", mentorias_router)  # encontros ao vivo
