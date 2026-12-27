import uuid

from django.conf import settings
from django.db import models


class Conversa(models.Model):
    """Chat privado entre um aluno e a instrutora. Cada aluno tem uma só."""

    class Status(models.TextChoices):
        ABERTA = "aberta", "Aberta"
        RESOLVIDA = "resolvida", "Resolvida"

    aluno = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversas",
        verbose_name="aluno",
    )
    status = models.CharField(
        "status", max_length=10, choices=Status.choices, default=Status.ABERTA
    )
    ultima_mensagem = models.DateTimeField("última mensagem", null=True, blank=True)

    class Meta:
        verbose_name = "conversa"
        verbose_name_plural = "conversas"
        ordering = ["-ultima_mensagem"]
        constraints = [
            models.UniqueConstraint(fields=["aluno"], name="uma_conversa_por_aluno"),
        ]

    def __str__(self):
        return f"Conversa com {self.aluno.nome} ({self.get_status_display()})"


def caminho_da_foto(mensagem, nome_original: str) -> str:
    """Nome sorteado: o original pode dizer demais ("exame-da-ana.jpg")."""
    return f"mentoria/fotos/{uuid.uuid4().hex}.jpg"


class MensagemPrivada(models.Model):
    conversa = models.ForeignKey(
        Conversa, on_delete=models.CASCADE, related_name="mensagens", verbose_name="conversa"
    )
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mensagens_privadas",
        verbose_name="autor",
    )
    texto = models.TextField("texto", blank=True)
    # Só foto no MVP; vídeo do aluno fica para a V2. Sai apenas pela API, com login.
    anexo = models.ImageField("foto", upload_to=caminho_da_foto, blank=True)
    lida = models.BooleanField("lida", default=False)
    criada_em = models.DateTimeField("enviada em", auto_now_add=True)

    class Meta:
        verbose_name = "mensagem privada"
        verbose_name_plural = "mensagens privadas"
        ordering = ["criada_em"]

    def __str__(self):
        return f"{self.autor.nome}: {self.texto[:40]}"
