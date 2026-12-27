"""Dois toques em "Assinar" ao mesmo tempo (achado 4 da revisão de 15/12).

Sem trava, as duas requisições passam pela checagem "já tem assinatura?" antes
de qualquer uma gravar, e o Asaas cria DUAS assinaturas: cobrança em dobro.

Aqui duas *threads* (duas tarefas rodando ao mesmo tempo) chamam `assinar`.
Uma "barreira" segura cada uma logo depois da checagem, para forçar o pior caso.
"""

import threading

import pytest
from django.db import IntegrityError, connection

from cobranca import servicos
from cobranca.models import Assinatura
from contas.models import Aluno

CPF_VALIDO = "52998224725"
ESPERA_MAXIMA_SEGUNDOS = 2


@pytest.mark.django_db(transaction=True)
def test_dois_pedidos_simultaneos_criam_uma_assinatura_so(
    aluno, plano_basico, asaas_falso, monkeypatch
):
    checagem_original = servicos.assinatura_em_andamento
    barreira = threading.Barrier(2, timeout=ESPERA_MAXIMA_SEGUNDOS)

    def checagem_lenta(quem):
        resultado = checagem_original(quem)
        try:
            barreira.wait()  # espera a outra thread chegar aqui também
        except threading.BrokenBarrierError:
            pass  # a outra está travada esperando: segue sozinha
        return resultado

    monkeypatch.setattr(servicos, "assinatura_em_andamento", checagem_lenta)
    resultados = []

    def pedir():
        try:
            servicos.assinar(Aluno.objects.get(pk=aluno.pk), plano_basico, CPF_VALIDO)
            resultados.append("criou")
        except servicos.JaTemAssinatura:
            resultados.append("recusou")
        except Exception as erro:  # qualquer outro erro aparece no resultado do teste
            resultados.append(type(erro).__name__)
        finally:
            connection.close()  # cada thread abre a própria conexão com o banco

    tarefas = [threading.Thread(target=pedir) for _ in range(2)]
    for tarefa in tarefas:
        tarefa.start()
    for tarefa in tarefas:
        tarefa.join()

    assert sorted(resultados) == ["criou", "recusou"]
    assert len(asaas_falso.chamadas_de("POST", "/subscriptions")) == 1
    assert Assinatura.objects.filter(aluno=aluno).count() == 1


@pytest.mark.django_db
def test_banco_recusa_duas_assinaturas_em_andamento(aluno, plano_basico, criar_assinatura):
    # Última barreira: mesmo que alguém esqueça a trava, o banco recusa.
    criar_assinatura(plano_basico, status=Assinatura.Status.PENDENTE, asaas_id="sub_1")

    with pytest.raises(IntegrityError):
        criar_assinatura(plano_basico, status=Assinatura.Status.ATIVA, asaas_id="sub_2")


@pytest.mark.django_db
def test_assinatura_cancelada_nao_impede_assinar_de_novo(aluno, plano_basico, criar_assinatura):
    criar_assinatura(plano_basico, status=Assinatura.Status.CANCELADA, asaas_id="sub_velha")

    criar_assinatura(plano_basico, status=Assinatura.Status.PENDENTE, asaas_id="sub_nova")

    assert Assinatura.objects.filter(aluno=aluno).count() == 2


@pytest.mark.django_db
def test_se_falhar_ao_salvar_desfaz_a_assinatura_no_asaas(
    aluno, plano_basico, asaas_falso, monkeypatch
):
    # Se o Asaas criou mas o nosso banco falhou, não pode sobrar assinatura cobrando lá.
    def falhar(**campos):
        raise IntegrityError("falha simulada")

    monkeypatch.setattr(Assinatura.objects, "create", falhar)

    with pytest.raises(IntegrityError):
        servicos.assinar(aluno, plano_basico, CPF_VALIDO)

    assert len(asaas_falso.chamadas_de("DELETE", "/subscriptions/sub_novo")) == 1
