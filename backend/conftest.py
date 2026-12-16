"""Fixtures compartilhadas por todos os testes.

Fixture = algo que o pytest prepara e entrega ao teste que pede pelo nome.
Ex.: `def test_x(aluno):` recebe um Aluno já salvo no banco de teste.
"""

import json

import httpx
import pytest
from django.core.cache import cache

from cobranca.asaas import ClienteAsaas
from cobranca.models import Assinatura, Nivel, Plano
from contas.models import Aluno, Token

SENHA_PADRAO = "Treino#Forte2026"
TOKEN_WEBHOOK_TESTE = "token-do-webhook-de-teste"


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


@pytest.fixture
def plano_basico(db):
    return Plano.objects.create(nome="Básico", preco_mensal="49.90", nivel=Nivel.BASICO)


@pytest.fixture
def plano_premium(db):
    return Plano.objects.create(nome="Premium", preco_mensal="99.90", nivel=Nivel.PREMIUM)


@pytest.fixture
def criar_assinatura(aluno):
    """Fábrica: criar_assinatura(plano, status) devolve uma Assinatura do aluno."""

    def _criar(plano, status=Assinatura.Status.ATIVA, asaas_id="sub_teste"):
        return Assinatura.objects.create(
            aluno=aluno, plano=plano, status=status, asaas_id=asaas_id
        )

    return _criar


class AsaasFalso:
    """Imita a API do Asaas nos testes: nada sai do computador.

    Guarda cada chamada em `self.chamadas` para o teste conferir o que foi
    enviado. Com `falhar = True`, responde erro 500 como se o Asaas caísse.
    """

    def __init__(self):
        self.chamadas = []
        self.falhar = False
        self.cobrancas = [{"id": "pay_1", "invoiceUrl": "https://sandbox.asaas.com/i/pay_1"}]

    def responder(self, requisicao: httpx.Request) -> httpx.Response:
        corpo = json.loads(requisicao.content) if requisicao.content else None
        caminho = requisicao.url.path.removeprefix("/v3")
        self.chamadas.append(
            {
                "metodo": requisicao.method,
                "caminho": caminho,
                "corpo": corpo,
                "chave": requisicao.headers.get("access_token"),
            }
        )
        if self.falhar:
            return httpx.Response(500, json={"errors": [{"description": "Erro interno"}]})

        rotas = {
            ("POST", "/customers"): {"id": "cus_novo"},
            ("POST", "/subscriptions"): {"id": "sub_novo", "status": "ACTIVE"},
            ("GET", "/subscriptions/sub_novo/payments"): {"data": self.cobrancas},
        }
        if (requisicao.method, caminho) in rotas:
            return httpx.Response(200, json=rotas[(requisicao.method, caminho)])
        if requisicao.method == "DELETE" and caminho.startswith("/subscriptions/"):
            return httpx.Response(200, json={"deleted": True, "id": caminho.split("/")[-1]})
        return httpx.Response(404, json={"errors": [{"description": "Não encontrado"}]})

    def cliente(self) -> ClienteAsaas:
        return ClienteAsaas(
            api_key="chave-de-teste",
            base_url="https://api-sandbox.asaas.com/v3",
            transport=httpx.MockTransport(self.responder),
        )

    def chamadas_de(self, metodo, caminho):
        return [c for c in self.chamadas if c["metodo"] == metodo and c["caminho"] == caminho]


@pytest.fixture
def asaas_falso(monkeypatch):
    """Troca o cliente real do Asaas pelo falso durante o teste."""
    falso = AsaasFalso()
    monkeypatch.setattr("cobranca.servicos.cliente_asaas", falso.cliente)
    return falso


@pytest.fixture
def webhook_configurado(settings):
    settings.ASAAS_WEBHOOK_TOKEN = TOKEN_WEBHOOK_TESTE
    return {"HTTP_ASAAS_ACCESS_TOKEN": TOKEN_WEBHOOK_TESTE}
