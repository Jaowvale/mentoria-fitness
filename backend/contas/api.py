"""Rotas (endereços) de cadastro, login, saída e exclusão de conta.

Como funciona uma rota no Django Ninja:

    @router.post("/login", response={200: TokenSaida, 401: Erro})
    def entrar(request, dados: LoginEntrada): ...

- `@router.post("/login")`: quando o app enviar um POST para /api/contas/login,
  o Ninja chama a função `entrar`.
- `dados: LoginEntrada`: o Ninja lê o JSON enviado e confere se ele tem o
  formato de `LoginEntrada` (veja schemas.py). Se não tiver, responde 422
  sozinho, sem nem chamar a função.
- `response={200: ..., 401: ...}`: formato da resposta para cada código HTTP.

Códigos HTTP usados aqui: 200 ok, 201 criado, 204 ok sem conteúdo,
400 dado inválido, 401 não autenticado, 409 conflito (já existe),
422 formato errado, 429 tentativas demais.
"""

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from ninja import Router
from ninja.errors import HttpError
from ninja.responses import Status
from ninja.throttling import AnonRateThrottle

from cobranca.asaas import ErroAsaas
from cobranca.servicos import assinatura_em_andamento, cancelar_no_asaas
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

# Um Router agrupa rotas; em config/api.py ele é montado em /api/contas.
router = Router(tags=["Contas"])

# Limite por IP para dificultar tentativa e erro de senha ("10 por minuto").
LIMITE_TENTATIVAS = "10/m"
MENSAGEM_LOGIN_INVALIDO = "E-mail ou senha incorretos."


@router.post(
    "/cadastro",
    response={201: CadastroSaida, 400: Erro, 409: Erro},
    throttle=[AnonRateThrottle(LIMITE_TENTATIVAS)],
)
def cadastrar(request, dados: CadastroEntrada):
    """Cria a conta do aluno e já devolve um token (ele entra direto)."""
    # As checagens vêm antes de gravar: se algo falhar, nada vai para o banco.
    if not dados.aceita_termos:
        return Status(
            400, {"detail": "É preciso aceitar os termos de uso e a política de privacidade."}
        )

    # iexact = igual, ignorando maiúsculas e minúsculas
    if Aluno.objects.filter(email__iexact=dados.email).exists():
        return Status(409, {"detail": "Já existe uma conta com esse e-mail."})

    # Regras de senha do Django (settings.AUTH_PASSWORD_VALIDATORS): mínimo de
    # 8 caracteres, não pode ser muito comum, só números, nem parecida com o nome.
    try:
        validate_password(dados.senha, user=Aluno(nome=dados.nome, email=dados.email))
    except ValidationError as erro:
        return Status(400, {"detail": list(erro.messages)})

    # transaction.atomic: ou grava aluno E token, ou não grava nenhum dos dois.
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
    """Confere e-mail e senha e devolve um token novo."""
    # authenticate compara o hash da senha digitada com o hash guardado.
    aluno = authenticate(request, username=dados.email, password=dados.senha)
    if aluno is None:
        # Mesma mensagem para e-mail inexistente e senha errada: assim ninguém
        # descobre pelo login quais e-mails têm conta.
        raise HttpError(401, MENSAGEM_LOGIN_INVALIDO)
    return {"token": Token.objects.emitir(aluno)}


# auth=TokenAluno(): só entra quem mandar um token válido (veja auth.py).
# Sem token ou com token inválido, o Ninja responde 401 sozinho.
@router.get("/eu", response=AlunoSaida, auth=TokenAluno())
def meus_dados(request):
    """Dados do aluno logado. `request.auth` é o aluno que o TokenAluno achou."""
    return request.auth


@router.post("/sair", response={204: None}, auth=TokenAluno())
def sair(request):
    """Invalida o token usado nesta requisição (só neste aparelho)."""
    # Cabeçalho "Authorization: Bearer abc123" -> pega a parte depois do espaço.
    token = request.headers["Authorization"].split(" ", 1)[1]
    Token.objects.revogar(token)
    return Status(204, None)


@router.delete(
    "/eu",
    response={204: None, 401: Erro, 502: Erro},
    auth=TokenAluno(),
)
def apagar_conta(request, dados: SenhaEntrada):
    """LGPD: o aluno pode apagar a própria conta e todos os dados ligados a ela.

    Pede a senha de novo para evitar que alguém com o celular destravado
    apague a conta sem querer. O `delete()` leva junto (CASCADE) tokens,
    assinaturas, mensagens e treinos do aluno.
    """
    aluno = request.auth
    if not aluno.check_password(dados.senha):
        raise HttpError(401, "Senha incorreta.")

    # Antes de apagar, encerra a cobrança no Asaas. Se o Asaas falhar, a conta
    # NÃO é apagada: senão o aluno seguiria pagando sem ter mais conta.
    assinatura = assinatura_em_andamento(aluno)
    if assinatura is not None:
        try:
            cancelar_no_asaas(assinatura)
        except ErroAsaas:
            return Status(
                502,
                {"detail": "Não foi possível cancelar sua assinatura agora. Tente de novo."},
            )
    aluno.delete()
    return Status(204, None)
