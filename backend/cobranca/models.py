"""Modelos de cobrança: Plano -> Assinatura -> Pagamento.

Relações (ForeignKey = "pertence a"):
- uma Assinatura pertence a um Aluno e a um Plano;
- um Pagamento pertence a uma Assinatura (uma por mês).

`on_delete` diz o que acontece quando o "dono" é apagado:
- CASCADE: apaga junto (apagou o aluno, some a assinatura dele);
- PROTECT: impede (não dá para apagar um Plano que tem assinantes).

`settings.AUTH_USER_MODEL` é o jeito recomendado de apontar para o Aluno
sem importar o modelo diretamente.
"""

from django.conf import settings
from django.db import models


class Nivel(models.TextChoices):
    """Lista fechada de opções: o banco guarda "basico", a tela mostra "Básico".

    Também usado para dizer o plano mínimo de uma sala.
    """

    BASICO = "basico", "Básico"
    PREMIUM = "premium", "Premium"


class Plano(models.Model):
    nome = models.CharField("nome", max_length=80)
    preco_mensal = models.DecimalField("preço mensal (R$)", max_digits=8, decimal_places=2)
    nivel = models.CharField("nível", max_length=10, choices=Nivel.choices, unique=True)

    class Meta:
        verbose_name = "plano"
        verbose_name_plural = "planos"

    def __str__(self):
        return f"{self.nome} (R$ {self.preco_mensal})"


class Assinatura(models.Model):
    """O status só muda pelos webhooks do Asaas (etapa 2), nunca à mão no app."""

    class Status(models.TextChoices):
        PENDENTE = "pendente", "Aguardando pagamento"
        ATIVA = "ativa", "Ativa"
        VENCIDA = "vencida", "Vencida"
        CANCELADA = "cancelada", "Cancelada"

    aluno = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assinaturas",
        verbose_name="aluno",
    )
    plano = models.ForeignKey(
        Plano, on_delete=models.PROTECT, related_name="assinaturas", verbose_name="plano"
    )
    status = models.CharField(
        "status", max_length=10, choices=Status.choices, default=Status.PENDENTE
    )
    asaas_id = models.CharField("ID no Asaas", max_length=50, unique=True, null=True, blank=True)
    proximo_vencimento = models.DateField("próximo vencimento", null=True, blank=True)
    # Página do Asaas onde o aluno paga (Pix, boleto ou cartão).
    link_pagamento = models.URLField("link de pagamento", blank=True)
    criada_em = models.DateTimeField("criada em", auto_now_add=True)

    class Meta:
        verbose_name = "assinatura"
        verbose_name_plural = "assinaturas"
        constraints = [
            # No máximo uma assinatura "em andamento" por aluno. Canceladas não
            # contam: quem cancelou pode assinar de novo.
            models.UniqueConstraint(
                fields=["aluno"],
                condition=models.Q(status__in=["pendente", "ativa", "vencida"]),
                name="uma_assinatura_em_andamento_por_aluno",
                violation_error_message="Este aluno já tem uma assinatura em andamento.",
            ),
        ]

    def __str__(self):
        return f"{self.aluno} - {self.plano.nome} ({self.get_status_display()})"


class EventoWebhook(models.Model):
    """Registro de cada aviso do Asaas já processado.

    O Asaas pode mandar o mesmo evento mais de uma vez ("pelo menos uma vez").
    Como `evento_id` é único, um evento repetido é reconhecido e ignorado.
    Isso se chama *idempotência*: processar duas vezes dá o mesmo resultado
    que processar uma.
    """

    evento_id = models.CharField("ID do evento no Asaas", max_length=100, unique=True)
    tipo = models.CharField("tipo", max_length=60)
    recebido_em = models.DateTimeField("recebido em", auto_now_add=True)

    class Meta:
        verbose_name = "evento do Asaas"
        verbose_name_plural = "eventos do Asaas"
        ordering = ["-recebido_em"]

    def __str__(self):
        return f"{self.tipo} ({self.evento_id})"


class Pagamento(models.Model):
    class Status(models.TextChoices):
        PENDENTE = "pendente", "Pendente"
        CONFIRMADO = "confirmado", "Confirmado"
        VENCIDO = "vencido", "Vencido"
        ESTORNADO = "estornado", "Estornado"

    assinatura = models.ForeignKey(
        Assinatura,
        on_delete=models.CASCADE,
        related_name="pagamentos",
        verbose_name="assinatura",
    )
    valor = models.DecimalField("valor (R$)", max_digits=8, decimal_places=2)
    status = models.CharField(
        "status", max_length=10, choices=Status.choices, default=Status.PENDENTE
    )
    data = models.DateField("data de vencimento")
    asaas_id = models.CharField("ID no Asaas", max_length=50, unique=True)

    class Meta:
        verbose_name = "pagamento"
        verbose_name_plural = "pagamentos"
        ordering = ["-data"]

    def __str__(self):
        return f"R$ {self.valor} em {self.data:%d/%m/%Y} ({self.get_status_display()})"
