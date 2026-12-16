"""Rotas de cadastro, login, saída e exclusão de conta."""

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status
from ninja.throttling import AnonRateThrottle

from contas.auth import TokenAluno
from contas.models import Aluno, Token
from contas.schemas import (
    AlunoSaida,
    CadastroEntrada,
    CadastroSaida,
    Erro,
    LoginEntrada,
    SenhaEntrada,
    TokenSaida,
)

router = Router(tags=["Contas"])

# Limite por IP para dificultar tentativa e erro de senha.
LIMITE_TENTATIVAS = "10/m"
MENSAGEM_LOGIN_INVALIDO = "E-mail ou senha incorretos."


@router.post(
    "/cadastro",
    response={201: CadastroSaida, 400: Erro, 409: Erro},
    throttle=[AnonRateThrottle(LIMITE_TENTATIVAS)],
)
def cadastrar(request, dados: CadastroEntrada):
    if not dados.aceita_termos:
        return Status(
            400, {"detail": "É preciso aceitar os termos de uso e a política de privacidade."}
        )

    if Aluno.objects.filter(email__iexact=dados.email).exists():
        return Status(409, {"detail": "Já existe uma conta com esse e-mail."})

    try:
        validate_password(dados.senha, user=Aluno(nome=dados.nome, email=dados.email))
    except ValidationError as erro:
        return Status(400, {"detail": list(erro.messages)})

    with transaction.atomic():
        aluno = Aluno.objects.create_user(
            email=dados.email,
            password=dados.senha,
            nome=dados.nome,
            telefone=dados.telefone,
            aceitou_termos_em=timezone.now(),
        )
        token = Token.objects.emitir(aluno)
    return Status(201, {"token": token, "aluno": aluno})


@router.post(
    "/login",
    response={200: TokenSaida, 401: Erro},
    throttle=[AnonRateThrottle(LIMITE_TENTATIVAS)],
)
def entrar(request, dados: LoginEntrada):
    aluno = authenticate(request, username=dados.email, password=dados.senha)
    if aluno is None:
        # Mesma mensagem para e-mail inexistente e senha errada.
        raise HttpError(401, MENSAGEM_LOGIN_INVALIDO)
    return {"token": Token.objects.emitir(aluno)}


@router.get("/eu", response=AlunoSaida, auth=TokenAluno())
def meus_dados(request):
    return request.auth


@router.post("/sair", response={204: None}, auth=TokenAluno())
def sair(request):
    token = request.headers["Authorization"].split(" ", 1)[1]
    Token.objects.revogar(token)
    return Status(204, None)


@router.delete(
    "/eu",
    response={204: None, 401: Erro},
    auth=TokenAluno(),
)
def apagar_conta(request, dados: SenhaEntrada):
    """LGPD: o aluno pode apagar a própria conta e todos os dados ligados a ela."""
    aluno = request.auth
    if not aluno.check_password(dados.senha):
        raise HttpError(401, "Senha incorreta.")
    aluno.delete()
    return Status(204, None)
