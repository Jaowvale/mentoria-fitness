"""Tarefas do Celery deste app: rodam no worker, fora do pedido do aluno."""

from celery import shared_task

from contas import codigos


@shared_task(expires=codigos.VALIDADE_SEGUNDOS)
def enviar_codigo_de_senha(email: str) -> bool:
    """O código nasce aqui, e não na rota: assim ele nunca passa pela fila."""
    return codigos.enviar_codigo(email)
