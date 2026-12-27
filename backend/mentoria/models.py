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


class CheckIn(models.Model):
    """Como foi a semana do aluno. Traz dado de saúde (dor): só ele e a instrutora veem."""

    TREINOS_NO_MAXIMO = 7
    DISPOSICAO_MAXIMA = 5
    TAMANHO_DA_DOR = 300
    TAMANHO_DO_COMENTARIO = 1000

    aluno = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="checkins",
        verbose_name="aluno",
    )
    semana = models.DateField("semana", help_text="A segunda-feira da semana.")
    treinos_feitos = models.PositiveSmallIntegerField("treinos feitos")
    disposicao = models.PositiveSmallIntegerField("disposição (1 a 5)")
    dor = models.CharField("dor", max_length=TAMANHO_DA_DOR, blank=True)
    comentario = models.TextField("comentário", blank=True)
    criado_em = models.DateTimeField("respondido em", auto_now_add=True)

    class Meta:
        verbose_name = "check-in"
        verbose_name_plural = "check-ins"
        ordering = ["-semana"]
        constraints = [
            models.UniqueConstraint(fields=["aluno", "semana"], name="um_checkin_por_semana"),
        ]

    def __str__(self):
        return f"Check-in de {self.aluno.nome} ({self.semana:%d/%m/%Y})"
