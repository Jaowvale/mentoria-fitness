"""Salas em tempo real: a mensagem chega na hora, e só para quem pode ver a sala."""

import pytest
from asgiref.sync import async_to_sync, sync_to_async

from cobranca.models import Assinatura
from contas.models import Aluno, Token
from conteudo import salas
from conteudo.models import Sala
from mentoria.tests.aparelho import Aparelho

pytestmark = pytest.mark.django_db


@pytest.fixture
def escrever(django_capture_on_commit_callbacks):
    def _escrever(sala, autor, texto):
        with django_capture_on_commit_callbacks(execute=True):
            return salas.enviar_mensagem(sala, autor, texto)

    return sync_to_async(_escrever)


@pytest.fixture
def token_do_beto(plano_premium):
    beto = Aluno.objects.create_user(email="beto@exemplo.com", password="x", nome="Beto Lima")
    Assinatura.objects.create(
        aluno=beto, plano=plano_premium, status=Assinatura.Status.ATIVA, asaas_id="sub_beto"
    )
    return Token.objects.emitir(beto)


def test_mensagem_chega_para_a_turma_toda(aluno_basico, token, token_do_beto, instrutora, escrever):
    sala = Sala.objects.create(nome="Geral", nivel_minimo="basico")
    token_dela = Token.objects.emitir(instrutora)

    async def cenario():
        aparelhos = [Aparelho(t) for t in (token, token_do_beto, token_dela)]
        for aparelho in aparelhos:
            assert await aparelho.conectar()

        await escrever(sala, aluno_basico, "Bora?")

        for aparelho in aparelhos:
            aviso = await aparelho.proximo_aviso()
            assert (aviso["tipo"], aviso["sala_id"]) == ("mensagem_sala", sala.pk)
            assert aviso["mensagem"]["texto"] == "Bora?"
            assert aviso["mensagem"]["autor"] == "Ana S."
            await aparelho.desconectar()

    async_to_sync(cenario)()


def test_sala_premium_nao_chega_no_basico(aluno_basico, token, token_do_beto, instrutora, escrever):
    sala = Sala.objects.create(nome="Premium", nivel_minimo="premium")

    async def cenario():
        do_basico, do_premium = Aparelho(token), Aparelho(token_do_beto)
        assert await do_basico.conectar() and await do_premium.conectar()

        await escrever(sala, instrutora, "Só para vocês")

        assert (await do_premium.proximo_aviso())["sala_id"] == sala.pk
        assert await do_basico.receive_nothing()
        await do_basico.desconectar()
        await do_premium.desconectar()

    async_to_sync(cenario)()


def test_cancelou_com_a_sala_aberta_para_de_receber(aluno_basico, token, instrutora, escrever):
    sala = Sala.objects.create(nome="Geral", nivel_minimo="basico")

    async def cenario():
        do_aluno = Aparelho(token)
        assert await do_aluno.conectar()

        await sync_to_async(aluno_basico.assinaturas.update)(status=Assinatura.Status.CANCELADA)
        await escrever(sala, instrutora, "Não era para chegar")

        assert (await do_aluno.receive_output())["type"] == "websocket.close"

    async_to_sync(cenario)()
