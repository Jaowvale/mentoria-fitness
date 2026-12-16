from ninja import NinjaAPI
from ninja.throttling import AnonRateThrottle, AuthRateThrottle

from contas.api import router as contas_router

# Limite geral de requisições; login e cadastro têm um limite mais baixo.
LIMITE_GERAL_ANONIMO = "60/m"
LIMITE_GERAL_LOGADO = "120/m"

api = NinjaAPI(
    title="Mentoria Fitness",
    version="0.1.0",
    description="API usada pelo app do aluno.",
    throttle=[
        AnonRateThrottle(LIMITE_GERAL_ANONIMO),
        AuthRateThrottle(LIMITE_GERAL_LOGADO),
    ],
)

api.add_router("/contas", contas_router)
