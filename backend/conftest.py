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
def limpar_cache(settings):
    # O limite de tentativas usa o cache; cada teste começa do zero. Na memória, e não no
    # Redis: o clear() apagaria a fila de tarefas e o chat do ambiente de desenvolvimento.
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def senha_rapida(settings):
    """Só nos testes: embaralhar senha do jeito rápido (e fraco).

    O jeito de produção é lento de propósito, para atrapalhar quem tenta adivinhar
    senhas. Em centenas de testes, essa lentidão só faz esperar.
    """
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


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
        return Assinatura.objects.create(aluno=aluno, plano=plano, status=status, asaas_id=asaas_id)

    return _criar


@pytest.fixture
def aluno_basico(aluno, plano_basico, criar_assinatura):
    """O mesmo `aluno`, agora com o plano Básico ativo."""
    criar_assinatura(plano_basico, status=Assinatura.Status.ATIVA)
    return aluno


@pytest.fixture
def aluno_premium(aluno, plano_premium, criar_assinatura):
    """O mesmo `aluno`, agora com o plano Premium ativo (o que inclui o chat)."""
    criar_assinatura(plano_premium, status=Assinatura.Status.ATIVA)
    return aluno


@pytest.fixture
def instrutora(db):
    return Aluno.objects.create_user(
        email="instrutora@exemplo.com", password=SENHA_PADRAO, nome="Carla Lima", is_staff=True
    )


@pytest.fixture
def auth_instrutora(instrutora):
    return {"HTTP_AUTHORIZATION": f"Bearer {Token.objects.emitir(instrutora)}"}


@pytest.fixture(autouse=True)
def fotos_em_pasta_temporaria(settings, tmp_path):
    """Nenhum teste escreve na pasta de fotos de verdade."""
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture(autouse=True)
def canais_na_memoria(settings):
    """Avisos em tempo real sem precisar do Redis ligado."""
    settings.CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


@pytest.fixture(autouse=True)
def manter_conexao_do_teste(monkeypatch):
    """O Channels fecha conexões "velhas" do banco a cada uso, o que desfaria o
    isolamento do teste (cada teste roda dentro de uma transação aberta)."""
    monkeypatch.setattr("channels.db.close_old_connections", lambda **_: None)


class AsaasFalso:
    """Imita a API do Asaas nos testes: nada sai do computador.

    Guarda cada chamada em `self.chamadas` para o teste conferir o que foi
    enviado. Com `falhar = True`, responde erro 500 como se o Asaas caísse.
    `inexistentes` guarda os IDs que ele não conhece (404) e `apagadas`, as assinaturas
    que já foram encerradas por lá.
    """

    def __init__(self):
        self.chamadas = []
        self.falhar = False
        self.inexistentes = set()
        self.apagadas = set()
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
        _, tipo, identificador, *_ = [*caminho.split("/"), ""]
        if identificador in self.inexistentes:
            return httpx.Response(404, json={})
        if requisicao.method == "GET" and caminho == f"/{tipo}/{identificador}":
            apagada = identificador in self.apagadas
            return httpx.Response(200, json={"id": identificador, "deleted": apagada})
        if requisicao.method == "DELETE" and identificador in self.apagadas:
            return httpx.Response(400, json={"errors": [{"code": "invalid_action"}]})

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


class BunnyFalso:
    """Imita a API do Bunny Stream nos testes: nada sai do computador.

    `status_do_video` é o que o GET devolve (4 = pronto, na numeração da API).
    `recebido` guarda os bytes que chegaram no upload, para o teste conferir.
    """

    def __init__(self):
        self.chamadas = []
        self.falhar = False
        self.status_do_video = 4
        self.duracao = 95
        self.largura, self.altura = 1920, 1080
        self.recebido = b""

    def responder(self, requisicao: httpx.Request) -> httpx.Response:
        caminho = requisicao.url.path
        self.chamadas.append(
            {
                "metodo": requisicao.method,
                "caminho": caminho,
                "chave": requisicao.headers.get("AccessKey"),
            }
        )
        if self.falhar:
            return httpx.Response(500, json={"message": "Erro interno"})
        if requisicao.method == "POST" and caminho == "/library/123/videos":
            titulo = json.loads(requisicao.content)["title"]
            return httpx.Response(200, json={"guid": "vid-novo", "title": titulo})
        if requisicao.method == "PUT" and caminho.startswith("/library/123/videos/"):
            self.recebido = requisicao.read()
            return httpx.Response(200, json={"success": True})
        if requisicao.method == "GET" and caminho.startswith("/library/123/videos/"):
            guid = caminho.split("/")[-1]
            return httpx.Response(
                200,
                json={
                    "guid": guid,
                    "status": self.status_do_video,
                    "length": self.duracao,
                    "width": self.largura,
                    "height": self.altura,
                },
            )
        return httpx.Response(404, json={"message": "Não encontrado"})

    def cliente(self):
        from conteudo.bunny import ClienteBunny

        return ClienteBunny(
            api_key="chave-bunny-teste",
            library_id="123",
            transport=httpx.MockTransport(self.responder),
        )

    def chamadas_de(self, metodo, prefixo):
        return [
            c for c in self.chamadas if c["metodo"] == metodo and c["caminho"].startswith(prefixo)
        ]


@pytest.fixture
def bunny_falso(monkeypatch, settings):
    """Troca o cliente real do Bunny pelo falso e preenche as chaves de teste."""
    falso = BunnyFalso()
    monkeypatch.setattr("conteudo.servicos.cliente_bunny", falso.cliente)
    settings.BUNNY_LIBRARY_ID = "123"
    settings.BUNNY_TOKEN_KEY = "chave-de-token-teste"
    settings.BUNNY_WEBHOOK_KEY = "chave-somente-leitura-teste"
    return falso
