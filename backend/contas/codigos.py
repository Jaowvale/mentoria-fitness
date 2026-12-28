"""Esqueci minha senha: um código de 6 números por e-mail, que vale 15 minutos.

Código em vez de link porque funciona igual no navegador e no app de celular.

O código em si não fica guardado em lugar nenhum: no cache vai só uma marca feita com
a chave secreta do servidor. A marca inclui a senha atual, então trocar a senha por
outro caminho também invalida o código.
"""

import hashlib
import logging
import secrets

from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.utils.crypto import constant_time_compare, salted_hmac

from config.emails import enviar_email
from contas.models import Aluno

logger = logging.getLogger(__name__)

VALIDADE_SEGUNDOS = 15 * 60
ASSUNTO = "Seu código para trocar a senha"
TEXTO = (
    "Use este código no app para criar uma senha nova:\n\n    {codigo}\n\n"
    "Ele vale por 15 minutos. Não passe o código para ninguém: a instrutora nunca vai "
    "pedir.\n\nSe não foi você que pediu, ignore este e-mail: sua senha continua a mesma."
)


class CodigoInvalido(Exception):
    """Errado, vencido, já usado, ou de um e-mail sem conta. Quem chama não sabe qual."""


def _chave(email: str) -> str:
    return "codigo_de_senha:" + hashlib.sha256(email.strip().lower().encode()).hexdigest()


def _marca(aluno: Aluno, codigo: str) -> str:
    dados = f"{aluno.pk}:{aluno.password}:{codigo}"
    return salted_hmac("contas.codigos", dados, algorithm="sha256").hexdigest()


def _aluno_ativo(email: str) -> Aluno | None:
    return Aluno.objects.filter(email__iexact=email, is_active=True).first()


def enviar_codigo(email: str) -> bool:
    """Sorteia, guarda e envia. Um código novo substitui o anterior."""
    aluno = _aluno_ativo(email)
    if aluno is None:
        return False
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    cache.set(_chave(email), _marca(aluno, codigo), VALIDADE_SEGUNDOS)
    try:
        enviar_email(aluno, ASSUNTO, TEXTO.format(codigo=codigo))
    except Exception as erro:  # só o tipo do erro: a mensagem pode trazer o e-mail (LGPD)
        logger.error("Código de senha do aluno %s não saiu: %s", aluno.pk, type(erro).__name__)
        return False
    return True


def trocar_senha(email: str, codigo: str, senha: str) -> Aluno:
    """Troca a senha e desconecta os outros aparelhos.

    Pode levantar CodigoInvalido ou ValidationError (senha fraca). A senha é conferida
    por último, e a fraca não gasta o código.
    """
    aluno = _aluno_ativo(email)
    marca = cache.get(_chave(email))
    if aluno is None or not marca or not constant_time_compare(marca, _marca(aluno, codigo)):
        raise CodigoInvalido
    validate_password(senha, user=aluno)
    if not cache.delete(_chave(email)):  # dois pedidos ao mesmo tempo: só um consegue apagar
        raise CodigoInvalido
    aluno.set_password(senha)
    aluno.save(update_fields=["password"])
    return aluno
