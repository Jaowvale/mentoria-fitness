"""Tempo real: quem consegue ouvir e o que chega para cada um."""

import pytest
from asgiref.sync import async_to_sync, sync_to_async

from cobranca.models import Assinatura
from contas.models import Aluno, Token
from mentoria import servicos
from mentoria.models import Conversa
from mentoria.tests.aparelho import Aparelho

pytestmark = pytest.mark.django_db


@pytest.fixture
def conversa(aluno_premium):
    return Conversa.objects.create(aluno=aluno_premium)


@pytest.fixture
def escrever(django_capture_on_commit_callbacks):
    """Envia como o app faria; os avisos saem quando o banco confirma."""

    def _escrever(conversa, autor, texto):
        with django_capture_on_commit_callbacks(execute=True):
            return servicos.enviar_mensagem(conversa, autor, texto)

    return sync_to_async(_escrever)


@pytest.mark.parametrize("token", [None, "inventado"])
def test_sem_token_valido_nao_conecta(token):
    async def cenario():
        assert await Aparelho(token).conectar() is False

    async_to_sync(cenario)()


def test_token_na_url_nao_vale(aluno_premium, token):
    """Endereço fica em registros de servidor; o token só vale no cabeçalho."""

    async def cenario():
        assert await Aparelho(na_url=f"token={token}").conectar() is False

    async_to_sync(cenario)()


def test_sem_plano_nenhum_nao_conecta(aluno, token):
    async def cenario():
        assert await Aparelho(token).conectar() is False

    async_to_sync(cenario)()


def test_plano_basico_conecta_pelas_salas_mas_nao_recebe_o_chat_privado(
    aluno_basico, instrutora, token, escrever
):
    """Ex.: era Premium, conversou com a instrutora e baixou para o Básico."""
    antiga = Conversa.objects.create(aluno=aluno_basico)

    async def cenario():
        do_aluno = Aparelho(token)
        assert await do_aluno.conectar()

        await escrever(antiga, instrutora, "Só para o Premium")

        assert await do_aluno.receive_nothing()
        await do_aluno.desconectar()

    async_to_sync(cenario)()


def test_quem_vira_premium_com_o_app_aberto_ja_recebe_o_chat(
    aluno_basico, plano_premium, instrutora, token, escrever
):
    conversa = Conversa.objects.create(aluno=aluno_basico)

    async def cenario():
        do_aluno = Aparelho(token)
        assert await do_aluno.conectar()

        await sync_to_async(aluno_basico.assinaturas.update)(plano=plano_premium)
        await escrever(conversa, instrutora, "Bem-vinda ao Premium")

        assert (await do_aluno.proximo_aviso())["mensagem"]["texto"] == "Bem-vinda ao Premium"
        await do_aluno.desconectar()

    async_to_sync(cenario)()


def test_mensagem_chega_para_os_dois_lados(conversa, instrutora, token, escrever):
    token_dela = Token.objects.emitir(instrutora)

    async def cenario():
        do_aluno, da_instrutora = Aparelho(token), Aparelho(token_dela)
        assert await do_aluno.conectar() and await da_instrutora.conectar()

        await escrever(conversa, instrutora, "Vamos treinar?")

        for tela in (do_aluno, da_instrutora):
            aviso = await tela.proximo_aviso()
            assert aviso["tipo"] == "mensagem"
            assert aviso["conversa_id"] == conversa.pk
            assert aviso["mensagem"]["texto"] == "Vamos treinar?"
            assert aviso["mensagem"]["da_instrutora"] is True
            await tela.desconectar()

    async_to_sync(cenario)()


def test_outro_aluno_nao_recebe_nada(conversa, plano_premium, escrever):
    beto = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto")
    Assinatura.objects.create(
        aluno=beto, plano=plano_premium, status=Assinatura.Status.ATIVA, asaas_id="sub_beto"
    )
    token_do_beto = Token.objects.emitir(beto)

    async def cenario():
        do_beto = Aparelho(token_do_beto)
        assert await do_beto.conectar()

        await escrever(conversa, conversa.aluno, "Segredo da Ana")

        assert await do_beto.receive_nothing()
        await do_beto.desconectar()

    async_to_sync(cenario)()


def perder_plano(aluno):
    aluno.assinaturas.update(status=Assinatura.Status.CANCELADA)


def sair_da_conta(aluno):
    aluno.tokens.all().delete()


@pytest.mark.parametrize("acontecimento", [perder_plano, sair_da_conta])
def test_quem_perde_o_acesso_com_a_tela_aberta_para_de_receber(
    conversa, instrutora, token, escrever, acontecimento
):
    async def cenario():
        do_aluno = Aparelho(token)
        assert await do_aluno.conectar()

        await sync_to_async(acontecimento)(conversa.aluno)
        await escrever(conversa, instrutora, "Não era para chegar")

        assert (await do_aluno.receive_output())["type"] == "websocket.close"

    async_to_sync(cenario)()


def test_o_outro_lado_sabe_que_foi_lida(
    conversa, instrutora, token, escrever, django_capture_on_commit_callbacks
):
    token_dela = Token.objects.emitir(instrutora)

    def ler():
        with django_capture_on_commit_callbacks(execute=True):
            servicos.marcar_como_lida(conversa, conversa.aluno)

    async def cenario():
        await escrever(conversa, instrutora, "Leu?")
        da_instrutora = Aparelho(token_dela)
        assert await da_instrutora.conectar()

        await sync_to_async(ler)()

        aviso = await da_instrutora.proximo_aviso()
        assert aviso == {"tipo": "lida", "conversa_id": conversa.pk, "da_instrutora": True}
        await da_instrutora.desconectar()

    async_to_sync(cenario)()


def test_mensagem_e_salva_mesmo_com_o_aviso_fora_do_ar(
    client, conversa, auth, settings, django_capture_on_commit_callbacks
):
    """Redis desligado: a conversa continua, só perde o "na hora"."""
    settings.CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": ["redis://127.0.0.1:1/0"]},
        }
    }
    with django_capture_on_commit_callbacks(execute=True):
        resposta = client.post(
            f"/api/mentoria/conversas/{conversa.pk}/mensagens",
            {"texto": "Oi"},
            "application/json",
            **auth,
        )

    assert resposta.status_code == 201
    assert conversa.mensagens.count() == 1


def test_conversa_parada_nao_derruba_a_ligacao():
    """O Channels espera avisos em rodadas de alguns segundos. Se o Redis desistir
    antes do fim da rodada, a ligação cai a cada silêncio."""
    from channels_redis.core import RedisChannelLayer

    from config import settings as configuracao_real

    (servidor,) = configuracao_real.CHANNEL_LAYERS["default"]["CONFIG"]["hosts"]

    assert servidor["socket_timeout"] > RedisChannelLayer.brpop_timeout
