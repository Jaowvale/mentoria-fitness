"""Modelos do app "contas": quem usa o sistema e como o app prova quem é.

Um *modelo* do Django é uma classe Python que vira uma tabela no banco.
Cada atributo do tipo `models.AlgumaCoisaField` vira uma coluna.
Depois de mudar um modelo, rode `python manage.py makemigrations` (gera o
"roteiro" da mudança) e `python manage.py migrate` (aplica no banco).
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


def _email_normalizado(email: str) -> str:
    """Tudo em minúsculas e sem espaços: "Ana@X.com " e "ana@x.com" são a mesma pessoa."""
    return (email or "").strip().lower()


class AlunoManager(BaseUserManager):
    """Fábrica de usuários: é ela que roda em `Aluno.objects.create_user(...)`.

    Precisamos de uma própria porque o Django, por padrão, faz login com
    "username". Aqui o login é o e-mail.
    """

    use_in_migrations = True

    def _criar(self, email: str, password: str | None, **campos) -> "Aluno":
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        aluno = self.model(email=_email_normalizado(self.normalize_email(email)), **campos)
        # set_password nunca guarda a senha: guarda um hash (impressão digital
        # irreversível). Nem a instrutora nem quem invadir o banco vê a senha.
        aluno.set_password(password)
        aluno.save(using=self._db)
        return aluno

    def create_user(self, email: str, password: str | None = None, **campos) -> "Aluno":
        """Aluno comum: sem acesso ao painel."""
        campos.setdefault("is_staff", False)
        campos.setdefault("is_superuser", False)
        return self._criar(email, password, **campos)

    def create_superuser(self, email: str, password: str | None = None, **campos) -> "Aluno":
        """Usado pelo comando `createsuperuser`: a conta da instrutora."""
        campos["is_staff"] = True
        campos["is_superuser"] = True
        return self._criar(email, password, **campos)


class Aluno(AbstractBaseUser, PermissionsMixin):
    """Usuário do sistema (tabela `contas_aluno`).

    A instrutora também é um Aluno, com `is_staff=True`. Herdar de
    `AbstractBaseUser` traz senha e último login prontos; `PermissionsMixin`
    traz grupos e permissões do painel.
    """

    nome = models.CharField("nome", max_length=150)
    email = models.EmailField("e-mail", unique=True)  # unique: não repete no banco
    telefone = models.CharField("telefone para contato", max_length=20, blank=True)
    # LGPD: guarda quando o aluno aceitou o termo de consentimento.
    aceitou_termos_em = models.DateTimeField("aceitou os termos em", null=True, blank=True)
    # ID do aluno como pagador no Asaas. O CPF fica só lá, não aqui (LGPD).
    asaas_cliente_id = models.CharField("ID de cliente no Asaas", max_length=50, blank=True)
    is_active = models.BooleanField("ativo", default=True)
    is_staff = models.BooleanField("acesso ao painel", default=False)
    criado_em = models.DateTimeField("criado em", auto_now_add=True)

    # `Aluno.objects` passa a usar a fábrica acima.
    objects = AlunoManager()

    USERNAME_FIELD = "email"  # campo usado no login
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["nome"]  # pedido pelo createsuperuser além de e-mail e senha

    class Meta:
        verbose_name = "aluno"  # nome que aparece no painel
        verbose_name_plural = "alunos"
        constraints = [
            # Última barreira no próprio banco: "Ana@X.com" e "ana@x.com" não
            # podem existir juntos, venha o cadastro de onde vier.
            models.UniqueConstraint(
                Lower("email"),
                name="email_unico_sem_diferenciar_maiusculas",
                violation_error_message="Já existe um aluno com este e-mail.",
            ),
        ]

    def __str__(self) -> str:
        """Como o aluno aparece em listas do painel."""
        return f"{self.nome} <{self.email}>"

    @property
    def nome_curto(self) -> str:
        """ "Ana Paula Souza" vira "Ana S.": é o que os colegas de turma veem."""
        # Só palavras que começam com letra: "Ana Lima (Aninha)" vira "Ana L.".
        palavras = [palavra for palavra in self.nome.split() if palavra[0].isalpha()]
        primeiro, *outros = palavras or ["Aluno"]
        return f"{primeiro} {outros[-1][0]}." if outros else primeiro

    def clean(self) -> None:
        """Roda nos formulários (painel) ANTES de checar se o e-mail já existe.

        Por isso o e-mail é convertido aqui: assim a checagem de repetido já
        compara a versão em minúsculas e mostra o erro no formulário.
        """
        super().clean()
        self.email = _email_normalizado(self.email)

    def save(self, *args, **kwargs) -> None:
        """Garante minúsculas também em quem salva sem passar por formulário."""
        self.email = _email_normalizado(self.email)
        super().save(*args, **kwargs)

    def set_password(self, raw_password: str | None) -> None:
        """Trocar a senha desconecta o app em todos os aparelhos.

        `super()` chama a versão original do Django (que gera o hash) e,
        depois, apagamos os tokens. `self.pk` é vazio quando o aluno ainda
        nem foi salvo, e aí não há tokens para apagar.
        """
        super().set_password(raw_password)
        if self.pk:
            self.tokens.all().delete()

    def pode_acessar(self, recurso) -> bool:
        """Única porta de decisão de acesso. `recurso` é um `Recurso` ou uma `Sala`.

        A regra mora em cobranca/acesso.py. O import fica aqui dentro para
        evitar import circular: os modelos de cobranca dependem do Aluno.
        """
        from cobranca.acesso import pode_acessar

        return pode_acessar(self, recurso)


def _hash_token(chave: str) -> str:
    """SHA-256 da chave: o mesmo texto sempre gera o mesmo hash, mas o hash
    não pode ser revertido para a chave."""
    return hashlib.sha256(chave.encode()).hexdigest()


class TokenManager(models.Manager):
    """Operações com tokens: emitir, conferir e revogar."""

    def emitir(self, aluno: Aluno) -> str:
        """Cria um token novo e devolve a chave em texto.

        A chave vai para o app e nunca mais é vista pelo servidor: no banco
        fica só o hash. É como a senha: se o banco vazar, os tokens não servem.
        """
        chave = secrets.token_urlsafe(32)  # 32 bytes aleatórios e seguros
        validade = timezone.now() + timedelta(days=settings.TOKEN_VALIDADE_DIAS)
        self.create(aluno=aluno, chave_hash=_hash_token(chave), expira_em=validade)
        return chave

    def aluno_do_token(self, chave: str) -> Aluno | None:
        """Devolve o aluno dono de um token válido, ou None.

        Válido = o hash existe, não venceu e o aluno está ativo.
        `select_related` busca o aluno na mesma consulta ao banco.
        `expira_em__gt` significa "expira_em maior que" (gt = greater than).
        """
        token = (
            self.select_related("aluno")
            .filter(
                chave_hash=_hash_token(chave),
                expira_em__gt=timezone.now(),
                aluno__is_active=True,
            )
            .first()
        )
        return token.aluno if token else None

    def revogar(self, chave: str) -> None:
        """Apaga o token (usado ao sair da conta)."""
        self.filter(chave_hash=_hash_token(chave)).delete()


class Token(models.Model):
    """Token de login do app (tabela `contas_token`).

    Um aluno pode ter vários: um por aparelho em que entrou.
    """

    # ForeignKey = "pertence a". CASCADE: apagou o aluno, apaga os tokens dele.
    # related_name permite fazer `aluno.tokens.all()`.
    aluno = models.ForeignKey(Aluno, on_delete=models.CASCADE, related_name="tokens")
    chave_hash = models.CharField(max_length=64, unique=True)
    criado_em = models.DateTimeField(auto_now_add=True)  # preenchido sozinho ao criar
    expira_em = models.DateTimeField()

    objects = TokenManager()

    class Meta:
        verbose_name = "token de acesso"
        verbose_name_plural = "tokens de acesso"

    def __str__(self) -> str:
        return f"Token de {self.aluno.email}"
