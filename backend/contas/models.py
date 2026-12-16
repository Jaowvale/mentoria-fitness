import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.utils import timezone


class AlunoManager(BaseUserManager):
    """Cria usuários usando o e-mail como login (não existe 'username')."""

    use_in_migrations = True

    def _criar(self, email, password, **campos):
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        aluno = self.model(email=self.normalize_email(email).lower(), **campos)
        aluno.set_password(password)
        aluno.save(using=self._db)
        return aluno

    def create_user(self, email, password=None, **campos):
        campos.setdefault("is_staff", False)
        campos.setdefault("is_superuser", False)
        return self._criar(email, password, **campos)

    def create_superuser(self, email, password=None, **campos):
        campos["is_staff"] = True
        campos["is_superuser"] = True
        return self._criar(email, password, **campos)


class Aluno(AbstractBaseUser, PermissionsMixin):
    """Usuário do sistema. A instrutora também é um Aluno, com is_staff=True."""

    nome = models.CharField("nome", max_length=150)
    email = models.EmailField("e-mail", unique=True)
    telefone = models.CharField("telefone para contato", max_length=20, blank=True)
    # LGPD: guarda quando o aluno aceitou o termo de consentimento.
    aceitou_termos_em = models.DateTimeField("aceitou os termos em", null=True, blank=True)
    is_active = models.BooleanField("ativo", default=True)
    is_staff = models.BooleanField("acesso ao painel", default=False)
    criado_em = models.DateTimeField("criado em", auto_now_add=True)

    objects = AlunoManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["nome"]

    class Meta:
        verbose_name = "aluno"
        verbose_name_plural = "alunos"

    def __str__(self):
        return f"{self.nome} <{self.email}>"

    def set_password(self, raw_password):
        """Trocar a senha desconecta o app em todos os aparelhos."""
        super().set_password(raw_password)
        if self.pk:
            self.tokens.all().delete()


def _hash_token(chave):
    return hashlib.sha256(chave.encode()).hexdigest()


class TokenManager(models.Manager):
    def emitir(self, aluno):
        """Cria um token novo e devolve a chave em texto (só aparece uma vez)."""
        chave = secrets.token_urlsafe(32)
        validade = timezone.now() + timedelta(days=settings.TOKEN_VALIDADE_DIAS)
        self.create(aluno=aluno, chave_hash=_hash_token(chave), expira_em=validade)
        return chave

    def aluno_do_token(self, chave):
        """Devolve o aluno dono de um token válido, ou None."""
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

    def revogar(self, chave):
        """Apaga o token (usado ao sair da conta)."""
        self.filter(chave_hash=_hash_token(chave)).delete()


class Token(models.Model):
    """Token de login do app. No banco fica só o hash, nunca a chave."""

    aluno = models.ForeignKey(Aluno, on_delete=models.CASCADE, related_name="tokens")
    chave_hash = models.CharField(max_length=64, unique=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()

    objects = TokenManager()

    class Meta:
        verbose_name = "token de acesso"
        verbose_name_plural = "tokens de acesso"

    def __str__(self):
        return f"Token de {self.aluno.email}"
