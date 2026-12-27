from datetime import datetime, timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models
from django.utils import timezone

from cobranca.models import Nivel


class Sala(models.Model):
    """Sala de grupo. Só entra quem tem plano igual ou acima do nível mínimo."""

    nome = models.CharField("nome", max_length=100)
    nivel_minimo = models.CharField(
        "plano mínimo", max_length=10, choices=Nivel.choices, default=Nivel.BASICO
    )

    class Meta:
        verbose_name = "sala"
        verbose_name_plural = "salas"

    def __str__(self):
        return self.nome


class Mensagem(models.Model):
    sala = models.ForeignKey(
        Sala, on_delete=models.CASCADE, related_name="mensagens", verbose_name="sala"
    )
    aluno = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mensagens_em_salas",
        verbose_name="autor",
    )
    texto = models.TextField("texto")
    criada_em = models.DateTimeField("criada em", auto_now_add=True)
    fixada = models.BooleanField("fixada (aviso)", default=False)

    class Meta:
        verbose_name = "mensagem de sala"
        verbose_name_plural = "mensagens de sala"
        ordering = ["criada_em"]

    def __str__(self):
        return f"{self.aluno.nome} em {self.sala}: {self.texto[:40]}"


class Dificuldade(models.TextChoices):
    INICIANTE = "iniciante", "Iniciante"
    INTERMEDIARIO = "intermediario", "Intermediário"
    AVANCADO = "avancado", "Avançado"


class GrupoMuscular(models.TextChoices):
    """Lista fixa: com texto livre, "perna" e "Pernas" virariam dois filtros."""

    PEITO = "peito", "Peito"
    COSTAS = "costas", "Costas"
    OMBROS = "ombros", "Ombros"
    BICEPS = "biceps", "Bíceps"
    TRICEPS = "triceps", "Tríceps"
    PERNAS = "pernas", "Pernas"
    GLUTEOS = "gluteos", "Glúteos"
    ABDOMEN = "abdomen", "Abdômen"
    CORPO_TODO = "corpo_todo", "Corpo todo"
    OUTRO = "outro", "Outro"


class Exercicio(models.Model):
    nome = models.CharField("nome", max_length=100)
    grupo_muscular = models.CharField(
        "grupo muscular", max_length=50, choices=GrupoMuscular.choices
    )
    nivel = models.CharField(
        "nível", max_length=15, choices=Dificuldade.choices, default=Dificuldade.INICIANTE
    )

    class Meta:
        verbose_name = "exercício"
        verbose_name_plural = "exercícios"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


PROPORCAO_DEITADA = 16 / 9


class Video(models.Model):
    """Vídeo de postura. O arquivo fica no Bunny; aqui só o ID e os textos."""

    class Status(models.TextChoices):
        PROCESSANDO = "processando", "Processando no Bunny"
        PRONTO = "pronto", "Pronto"
        ERRO = "erro", "Erro na conversão"

    exercicio = models.ForeignKey(
        Exercicio, on_delete=models.CASCADE, related_name="videos", verbose_name="exercício"
    )
    bunny_video_id = models.CharField("ID do vídeo no Bunny", max_length=64, unique=True)
    titulo = models.CharField("título", max_length=150)
    duracao = models.PositiveIntegerField("duração (segundos)", default=0)
    erros_comuns = models.TextField("erros comuns", blank=True)
    # Vem do Bunny. Vídeo em pé (celular) fica perto de 0,56; o app ajusta o player por aqui.
    proporcao = models.FloatField("proporção (largura ÷ altura)", default=PROPORCAO_DEITADA)
    # Muda sozinho pelo aviso (webhook) do Bunny quando a conversão termina.
    status = models.CharField(
        "situação", max_length=12, choices=Status.choices, default=Status.PROCESSANDO
    )

    class Meta:
        verbose_name = "vídeo"
        verbose_name_plural = "vídeos"

    def __str__(self):
        return self.titulo


class Treino(models.Model):
    """Treino modelo (sem aluno) ou ficha personalizada de um aluno."""

    nome = models.CharField("nome", max_length=100)
    objetivo = models.CharField("objetivo", max_length=150, blank=True)
    aluno = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="treinos",
        null=True,
        blank=True,
        verbose_name="aluno (vazio = treino modelo)",
    )

    class Meta:
        verbose_name = "treino"
        verbose_name_plural = "treinos"

    def __str__(self):
        return self.nome


class ItemTreino(models.Model):
    treino = models.ForeignKey(
        Treino, on_delete=models.CASCADE, related_name="itens", verbose_name="treino"
    )
    exercicio = models.ForeignKey(
        Exercicio, on_delete=models.PROTECT, related_name="itens", verbose_name="exercício"
    )
    ordem = models.PositiveSmallIntegerField("ordem", default=1)
    series = models.PositiveSmallIntegerField("séries", default=3)
    # Texto para aceitar faixas como "8-12" ou "até a falha".
    repeticoes = models.CharField("repetições", max_length=20, default="10")
    descanso = models.PositiveSmallIntegerField("descanso (segundos)", default=60)

    class Meta:
        verbose_name = "item do treino"
        verbose_name_plural = "itens do treino"
        ordering = ["treino", "ordem"]

    def __str__(self):
        return f"{self.ordem}. {self.exercicio} - {self.series}x{self.repeticoes}"


class Mentoria(models.Model):
    """Encontro ao vivo. No MVP, o link é do Google Meet."""

    ABRE_ANTES = timedelta(minutes=15)
    DURACAO_MAXIMA_MINUTOS = 8 * 60

    titulo = models.CharField("título", max_length=150)
    inicio = models.DateTimeField("início")
    duracao_minutos = models.PositiveSmallIntegerField(
        "duração (minutos)",
        default=60,
        validators=[MinValueValidator(5), MaxValueValidator(DURACAO_MAXIMA_MINUTOS)],
    )
    # O app abre este endereço no celular do aluno: só https, nada de "javascript:".
    link_ou_sala = models.CharField(
        "link do Google Meet",
        max_length=300,
        validators=[URLValidator(schemes=["https"], message="Cole o link que começa com https://")],
        help_text="Crie a reunião em meet.google.com e cole o link aqui. O aluno inscrito "
        "só vê o link 15 minutos antes do início.",
    )
    gravacao = models.URLField("link da gravação", blank=True)

    class Meta:
        verbose_name = "mentoria ao vivo"
        verbose_name_plural = "mentorias ao vivo"
        ordering = ["-inicio"]

    def __str__(self):
        return f"{self.titulo} ({timezone.localtime(self.inicio):%d/%m/%Y %H:%M})"

    @property
    def fim(self) -> datetime:
        return self.inicio + timedelta(minutes=self.duracao_minutos)

    @property
    def comecou(self) -> bool:
        return timezone.now() >= self.inicio

    @property
    def terminou(self) -> bool:
        return timezone.now() >= self.fim

    @property
    def sala_aberta(self) -> bool:
        """De 15 minutos antes do início até o fim."""
        return self.inicio - self.ABRE_ANTES <= timezone.now() < self.fim


class Inscricao(models.Model):
    mentoria = models.ForeignKey(
        Mentoria, on_delete=models.CASCADE, related_name="inscricoes", verbose_name="mentoria"
    )
    aluno = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="inscricoes",
        verbose_name="aluno",
    )
    presenca = models.BooleanField("compareceu", default=False)
    # Para qual horário cada lembrete já saiu. Guardar o horário, e não um "sim/não",
    # faz o aviso sair de novo sozinho quando a instrutora muda a data.
    vespera_avisada = models.DateTimeField(null=True, editable=False)
    uma_hora_avisada = models.DateTimeField(null=True, editable=False)

    class Meta:
        verbose_name = "inscrição"
        verbose_name_plural = "inscrições"
        constraints = [
            models.UniqueConstraint(fields=["mentoria", "aluno"], name="inscricao_unica")
        ]

    def __str__(self):
        return f"{self.aluno} em {self.mentoria.titulo}"
