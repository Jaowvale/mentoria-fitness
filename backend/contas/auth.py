"""Como a API descobre quem está chamando.

O app guarda o token que recebeu no login e manda em toda requisição, num
cabeçalho HTTP assim:

    Authorization: Bearer abc123...

"Bearer" quer dizer "portador": quem porta o token é tratado como dono dele.
"""

from ninja.errors import HttpError
from ninja.security import HttpBearer

from contas.models import Aluno, Token


class TokenAluno(HttpBearer):
    """O Ninja chama `authenticate` em toda rota marcada com `auth=TokenAluno()`."""

    def authenticate(self, request, token: str) -> Aluno | None:
        aluno = Token.objects.aluno_do_token(token)
        if aluno is None:
            # Devolver None faz o Ninja responder 401 (não autenticado).
            return None
        # Deixa o aluno disponível também em request.user, como no resto do Django.
        request.user = aluno
        return aluno


def exigir_acesso(aluno: Aluno, recurso, mensagem: str) -> None:
    """Para tudo com 403 se o plano não der acesso. Quem decide é `pode_acessar`."""
    if not aluno.pode_acessar(recurso):
        raise HttpError(403, mensagem)
