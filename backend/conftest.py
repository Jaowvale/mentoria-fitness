import pytest
from django.core.cache import cache

from contas.models import Aluno, Token

SENHA_PADRAO = "Treino#Forte2026"


@pytest.fixture(autouse=True)
def limpar_cache():
    # O limite de tentativas (throttle) usa o cache; cada teste começa do zero.
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def aluno(db):
    return Aluno.objects.create_user(
        email="ana@exemplo.com", password=SENHA_PADRAO, nome="Ana Souza"
    )


@pytest.fixture
def token(aluno):
    return Token.objects.emitir(aluno)


@pytest.fixture
def auth(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}
