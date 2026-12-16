from ninja.security import HttpBearer

from contas.models import Token


class TokenAluno(HttpBearer):
    """Lê o cabeçalho 'Authorization: Bearer <token>' e acha o aluno."""

    def authenticate(self, request, token):
        aluno = Token.objects.aluno_do_token(token)
        if aluno is None:
            return None
        request.user = aluno
        return aluno
