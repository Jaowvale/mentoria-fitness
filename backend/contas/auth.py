"""Como a API descobre quem está chamando.

O app guarda o token que recebeu no login e manda em toda requisição, num
cabeçalho HTTP assim:

    Authorization: Bearer abc123...

"Bearer" quer dizer "portador": quem porta o token é tratado como dono dele.
"""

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
